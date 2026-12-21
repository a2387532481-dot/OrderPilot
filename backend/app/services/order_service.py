from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import AppException
from backend.app.database.models import Order
from backend.app.schemas.order import (
    LogisticsSchema,
    OrderDetailSchema,
    OrderExceptionResult,
    OrderItemSchema,
    OrderListResponse,
    OrderSummarySchema,
    ReshipBriefSchema,
)
from backend.app.services.erp_adapter import ERPAdapter, SQLiteMockERPAdapter


EXCEPTION_LABELS: dict[str, str] = {
    "unshipped_timeout": "未发货超时",
    "transit_stalled": "物流在途停滞",
    "customs_hold": "清关滞留",
    "carrier_exception": "承运商异常",
    "package_lost": "确认丢件",
}

HIGH_AMOUNT_THRESHOLD = Decimal("1000.00")


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def evaluate_order_exception(
    order: Order,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> OrderExceptionResult:
    """
    严格依据 skills/order-exception-triage/SKILL.md 判定 5 类异常：
    unshipped_timeout / transit_stalled / customs_hold / carrier_exception / package_lost
    """
    cfg = settings or get_settings()
    current_time = ensure_utc(now or datetime.now(timezone.utc))
    logistics = order.logistics
    amount = Decimal(str(order.total_amount))

    # 取消订单不作为履约异常告警
    if order.status == "cancelled":
        return OrderExceptionResult(
            order_no=order.order_no,
            is_exception=False,
            exception_type=None,
            exception_label="已取消",
            risk_level="none",
            stalled_hours=0.0,
            reason="该订单已取消，无需履约跟踪。",
            suggested_action="无需履约处理，如客户咨询可确认退款进度。",
        )

    # 1. 确认丢件
    if logistics and logistics.status == "lost":
        stalled = max(0.0, (current_time - ensure_utc(logistics.last_updated_at)).total_seconds() / 3600)
        return OrderExceptionResult(
            order_no=order.order_no,
            is_exception=True,
            exception_type="package_lost",
            exception_label=EXCEPTION_LABELS["package_lost"],
            risk_level="high",
            stalled_hours=round(stalled, 1),
            reason=f"承运商 {logistics.carrier} 反馈包裹疑似/确认丢件（最近状态：{logistics.last_event or '丢失'}）。",
            suggested_action="建议立即提交待审批补发申请，并同步向承运商发起理赔核实。",
        )

    # 2. 清关滞留
    if logistics and logistics.status == "customs_hold":
        stalled = max(0.0, (current_time - ensure_utc(logistics.last_updated_at)).total_seconds() / 3600)
        risk = "high" if amount >= HIGH_AMOUNT_THRESHOLD or stalled >= 96 else "medium"
        return OrderExceptionResult(
            order_no=order.order_no,
            is_exception=True,
            exception_type="customs_hold",
            exception_label=EXCEPTION_LABELS["customs_hold"],
            risk_level=risk,
            stalled_hours=round(stalled, 1),
            reason=f"包裹在 {logistics.last_location or '目的国海关'} 处于清关滞留状态，已停滞 {round(stalled, 1)} 小时。",
            suggested_action="建议先核查清关申报资料并联系物流代理；若超期未放行可提报人工审批补发。",
        )

    # 3. 承运商异常
    if logistics and logistics.status == "exception":
        stalled = max(0.0, (current_time - ensure_utc(logistics.last_updated_at)).total_seconds() / 3600)
        risk = "high" if amount >= HIGH_AMOUNT_THRESHOLD else "medium"
        return OrderExceptionResult(
            order_no=order.order_no,
            is_exception=True,
            exception_type="carrier_exception",
            exception_label=EXCEPTION_LABELS["carrier_exception"],
            risk_level=risk,
            stalled_hours=round(stalled, 1),
            reason=f"承运商 {logistics.carrier} 报告派送/转运异常：{logistics.last_event or '轨迹异常'}。",
            suggested_action="建议核实地址或破损情况，符合售后条件时创建待审批补发申请。",
        )

    # 4. 未发货超时
    unshipped_hours = max(0.0, (current_time - ensure_utc(order.created_at)).total_seconds() / 3600)
    if order.status in ("paid", "pending_shipment") or (logistics and logistics.status == "not_shipped"):
        if unshipped_hours >= cfg.unshipped_alert_hours:
            risk = "high" if unshipped_hours >= 96 or amount >= HIGH_AMOUNT_THRESHOLD else "medium"
            return OrderExceptionResult(
                order_no=order.order_no,
                is_exception=True,
                exception_type="unshipped_timeout",
                exception_label=EXCEPTION_LABELS["unshipped_timeout"],
                risk_level=risk,
                stalled_hours=round(unshipped_hours, 1),
                reason=(
                    f"订单已下单 {round(unshipped_hours, 1)} 小时仍未完成发货"
                    f"（超过告警阈值 {cfg.unshipped_alert_hours} 小时）。"
                ),
                suggested_action="建议立即核查仓库库存与拣货队列；若确认缺货或超期，可提交待审批补发申请。",
            )

    # 5. 物流在途停滞
    if logistics and logistics.status == "in_transit":
        stalled = max(0.0, (current_time - ensure_utc(logistics.last_updated_at)).total_seconds() / 3600)
        if stalled >= cfg.transit_stall_alert_hours:
            risk = "high" if amount >= HIGH_AMOUNT_THRESHOLD or stalled >= 120 else "medium"
            return OrderExceptionResult(
                order_no=order.order_no,
                is_exception=True,
                exception_type="transit_stalled",
                exception_label=EXCEPTION_LABELS["transit_stalled"],
                risk_level=risk,
                stalled_hours=round(stalled, 1),
                reason=(
                    f"物流轨迹自 {logistics.last_location or '上一节点'} 起已 {round(stalled, 1)} 小时未更新"
                    f"（超过阈值 {cfg.transit_stall_alert_hours} 小时）。"
                ),
                suggested_action="建议向承运商发起查件工单，同时可视客户诉求准备待审批补发方案。",
            )

    return OrderExceptionResult(
        order_no=order.order_no,
        is_exception=False,
        exception_type=None,
        exception_label="正常",
        risk_level="none",
        stalled_hours=0.0,
        reason="当前订单与物流状态正常，未触发异常告警规则。",
        suggested_action="按常规时效继续观察即可。",
    )


class OrderService:
    def __init__(
        self,
        db: Session,
        erp_adapter: ERPAdapter | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.erp = erp_adapter or SQLiteMockERPAdapter(db)
        self.settings = settings or get_settings()

    def get_order_model_or_404(self, order_no: str) -> Order:
        order = self.erp.get_order_by_no(order_no)
        if not order:
            raise AppException(
                code="ORDER_NOT_FOUND",
                message=f"未找到订单编号为 {order_no.strip().upper()} 的记录",
                status_code=404,
            )
        return order

    def list_orders(
        self,
        *,
        status: str | None = None,
        channel: str | None = None,
        exception_only: bool = False,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> OrderListResponse:
        orders = self.erp.list_orders(status=status, channel=channel, search=search)
        summaries: list[OrderSummarySchema] = []
        for order in orders:
            exc = evaluate_order_exception(order, settings=self.settings)
            if exception_only and not exc.is_exception:
                continue
            has_active_reship = any(req.status in ("pending", "approved") for req in order.reship_requests)
            primary_product = order.items[0].product_name if order.items else "未登记商品"
            summaries.append(
                OrderSummarySchema(
                    order_no=order.order_no,
                    customer_id=order.customer_id,
                    customer_name=order.customer_name,
                    channel=order.channel,
                    total_amount=Decimal(str(order.total_amount)),
                    currency=order.currency,
                    status=order.status,
                    shipping_region=order.shipping_region,
                    created_at=ensure_utc(order.created_at),
                    updated_at=ensure_utc(order.updated_at),
                    item_count=sum(item.quantity for item in order.items),
                    primary_product=primary_product,
                    logistics_status=order.logistics.status if order.logistics else None,
                    is_exception=exc.is_exception,
                    exception_type=exc.exception_type,
                    risk_level=exc.risk_level,
                    has_active_reship=has_active_reship,
                )
            )

        total = len(summaries)
        page_items = summaries[offset : offset + limit]
        return OrderListResponse(items=page_items, total=total)

    def get_order_detail(self, order_no: str) -> OrderDetailSchema:
        order = self.get_order_model_or_404(order_no)
        exc = evaluate_order_exception(order, settings=self.settings)
        reships = sorted(order.reship_requests, key=lambda r: ensure_utc(r.created_at), reverse=True)
        logistics_schema = None
        if order.logistics:
            logistics_schema = LogisticsSchema(
                order_no=order.logistics.order_no,
                tracking_no=order.logistics.tracking_no,
                carrier=order.logistics.carrier,
                status=order.logistics.status,
                last_location=order.logistics.last_location,
                last_event=order.logistics.last_event,
                last_updated_at=ensure_utc(order.logistics.last_updated_at),
            )
        reship_briefs = [
            ReshipBriefSchema(
                id=req.id,
                request_no=req.request_no,
                order_no=req.order_no,
                status=req.status,
                risk_level=req.risk_level,
                reason=req.reason,
                requested_by=req.requested_by,
                approver=req.approver,
                approval_comment=req.approval_comment,
                approved_at=ensure_utc(req.approved_at) if req.approved_at else None,
                created_at=ensure_utc(req.created_at),
            )
            for req in reships
        ]
        return OrderDetailSchema(
            order_no=order.order_no,
            customer_id=order.customer_id,
            customer_name=order.customer_name,
            channel=order.channel,
            total_amount=Decimal(str(order.total_amount)),
            currency=order.currency,
            status=order.status,
            shipping_region=order.shipping_region,
            created_at=ensure_utc(order.created_at),
            updated_at=ensure_utc(order.updated_at),
            items=[OrderItemSchema.model_validate(item) for item in order.items],
            logistics=logistics_schema,
            exception=exc,
            reship_requests=reship_briefs,
        )

    def check_order_exception(self, order_no: str) -> OrderExceptionResult:
        order = self.get_order_model_or_404(order_no)
        return evaluate_order_exception(order, settings=self.settings)
