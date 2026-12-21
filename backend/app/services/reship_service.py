import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import AppException
from backend.app.database.models import Order, ReshipRequest
from backend.app.schemas.order import OrderExceptionResult
from backend.app.schemas.reship import ReshipRequestDetail, ReshipRequestListResponse
from backend.app.services.order_service import OrderService, ensure_utc, evaluate_order_exception


HIGH_RISK_AMOUNT = Decimal("1000.00")
MEDIUM_RISK_AMOUNT = Decimal("300.00")


def _generate_request_no(now: datetime | None = None) -> str:
    ts = now or datetime.now(timezone.utc)
    return f"RSP-{ts.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"


def _calculate_risk_level(order: Order, exc: OrderExceptionResult) -> str:
    """与 evaluate_order_exception 保持统一风控口径，确保异常诊断与补发单风险等级不矛盾。"""
    amount = Decimal(str(order.total_amount))
    if exc.risk_level == "high" or amount >= HIGH_RISK_AMOUNT:
        return "high"
    if exc.risk_level == "medium":
        return "medium"
    if amount >= MEDIUM_RISK_AMOUNT:
        return "medium"
    return "low"


def _to_detail(req: ReshipRequest) -> ReshipRequestDetail:
    order = req.order
    return ReshipRequestDetail(
        id=req.id,
        request_no=req.request_no,
        order_no=req.order_no,
        reason=req.reason,
        risk_level=req.risk_level,
        requested_by=req.requested_by,
        status=req.status,
        approver=req.approver,
        approval_comment=req.approval_comment,
        approved_at=ensure_utc(req.approved_at) if req.approved_at else None,
        created_at=ensure_utc(req.created_at),
        order_channel=order.channel if order else None,
        order_amount=f"{Decimal(str(order.total_amount)):.2f}" if order else None,
        order_currency=order.currency if order else None,
    )


class ReshipService:
    """
    售后补发与人工审批服务：
    - 严禁绕过人工审批，创建接口仅能生成 status='pending' 的申请
    - 严禁修改 orders.status 核心订单状态
    - 前置查询 + 数据库部分唯一索引 IntegrityError 双重拦截重复补发
    """

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.order_service = OrderService(db, settings=self.settings)

    def list_requests(
        self,
        *,
        status: str | None = None,
        order_no: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> ReshipRequestListResponse:
        base_stmt = select(ReshipRequest).options(selectinload(ReshipRequest.order))
        count_stmt = select(func.count(ReshipRequest.id))

        if status:
            normalized_status = status.strip().lower()
            base_stmt = base_stmt.where(ReshipRequest.status == normalized_status)
            count_stmt = count_stmt.where(ReshipRequest.status == normalized_status)
        if order_no:
            normalized_no = order_no.strip().upper()
            base_stmt = base_stmt.where(ReshipRequest.order_no == normalized_no)
            count_stmt = count_stmt.where(ReshipRequest.order_no == normalized_no)

        total = int(self.db.execute(count_stmt).scalar_one())
        rows = list(
            self.db.execute(
                base_stmt.order_by(ReshipRequest.created_at.desc(), ReshipRequest.id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return ReshipRequestListResponse(items=[_to_detail(r) for r in rows], total=total)

    def create_reship_request(
        self,
        *,
        order_no: str,
        reason: str,
        requested_by: str,
    ) -> ReshipRequestDetail:
        cleaned_reason = reason.strip()
        if len(cleaned_reason) < 4:
            raise AppException(
                code="INVALID_RESHIP_REASON",
                message="补发原因说明过短，请至少填写 4 个字符。",
                status_code=422,
            )

        order = self.order_service.get_order_model_or_404(order_no)
        if order.status == "cancelled":
            raise AppException(
                code="ORDER_CANCELLED",
                message=f"订单 {order.order_no} 已取消，禁止发起补发申请。",
                status_code=400,
            )

        exc = evaluate_order_exception(order, settings=self.settings)
        if order.logistics and order.logistics.status == "delivered" and not exc.is_exception:
            raise AppException(
                code="ORDER_ALREADY_DELIVERED",
                message=f"订单 {order.order_no} 物流显示已正常签收，暂不允许直接创建补发申请，请转人工核实签收凭证。",
                status_code=400,
            )

        # 前置业务防重检查
        active_stmt = select(ReshipRequest).where(
            ReshipRequest.order_no == order.order_no,
            ReshipRequest.status.in_(("pending", "approved")),
        )
        existing = self.db.execute(active_stmt).scalar_one_or_none()
        if existing:
            raise AppException(
                code="DUPLICATE_RESHIP_REQUEST",
                message=f"订单 {order.order_no} 已存在有效补发申请（{existing.request_no}，状态：{existing.status}），禁止重复创建。",
                status_code=409,
                details={"existing_request_no": existing.request_no, "existing_status": existing.status},
            )

        risk_level = _calculate_risk_level(order, exc)
        req = ReshipRequest(
            request_no=_generate_request_no(),
            order_no=order.order_no,
            reason=cleaned_reason,
            risk_level=risk_level,
            requested_by=requested_by.strip(),
            status="pending",
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(req)
        try:
            self.db.commit()
        except IntegrityError as err:
            self.db.rollback()
            raise AppException(
                code="DUPLICATE_RESHIP_REQUEST",
                message=f"订单 {order.order_no} 已存在待审批或已批准的补发申请，禁止重复创建。",
                status_code=409,
                details={"constraint": "uq_active_reship_per_order"},
            ) from err

        self.db.refresh(req)
        req.order = order
        return _to_detail(req)

    def _get_request_or_404(self, request_id: int) -> ReshipRequest:
        stmt = (
            select(ReshipRequest)
            .where(ReshipRequest.id == request_id)
            .options(selectinload(ReshipRequest.order))
        )
        req = self.db.execute(stmt).scalar_one_or_none()
        if not req:
            raise AppException(
                code="RESHIP_REQUEST_NOT_FOUND",
                message=f"未找到 ID 为 {request_id} 的补发申请记录。",
                status_code=404,
            )
        return req

    def approve_request(self, request_id: int, approver: str, comment: str = "") -> ReshipRequestDetail:
        req = self._get_request_or_404(request_id)
        if req.status != "pending":
            raise AppException(
                code="INVALID_RESHIP_STATE",
                message=f"补发申请 {req.request_no} 当前状态为 {req.status}，无法重复审批。",
                status_code=409,
            )
        req.status = "approved"
        req.approver = approver
        req.approval_comment = comment.strip() or "已核实异常情况，批准补发。"
        req.approved_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(req)
        return _to_detail(req)

    def reject_request(self, request_id: int, approver: str, comment: str = "") -> ReshipRequestDetail:
        req = self._get_request_or_404(request_id)
        if req.status != "pending":
            raise AppException(
                code="INVALID_RESHIP_STATE",
                message=f"补发申请 {req.request_no} 当前状态为 {req.status}，无法重复审批。",
                status_code=409,
            )
        req.status = "rejected"
        req.approver = approver
        req.approval_comment = comment.strip() or "暂不符合补发条件，已驳回。"
        req.approved_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(req)
        return _to_detail(req)
