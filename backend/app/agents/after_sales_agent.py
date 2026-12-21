import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.core.exceptions import AppException
from backend.app.schemas.agent import AgentStepSummary, CreatedReshipSummary
from backend.app.services.log_service import LogService
from backend.app.services.reship_service import ReshipService


class AfterSalesAgent:
    """
    依据 reship-risk-control Skill 校验补发条件并创建待审批补发单。
    硬边界：仅允许创建 status='pending' 补发申请，严禁绕过人工审批或改写订单核心状态。
    """

    agent_name = "AfterSalesAgent"

    def __init__(self, db: Session, settings: Settings, log_service: LogService) -> None:
        self.reship_service = ReshipService(db, settings=settings)
        self.log_service = log_service

    def propose_reship(
        self,
        *,
        order_no: str,
        reason: str,
        is_exception: bool,
        session_id: str,
        parent_task_id: str,
    ) -> tuple[AgentStepSummary, CreatedReshipSummary | None, dict[str, Any]]:
        task_id = f"task-{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()
        self.log_service.create_task(
            task_id=task_id,
            parent_task_id=parent_task_id,
            session_id=session_id,
            agent_name=self.agent_name,
            task_type="reship_proposal",
            input_payload={"order_no": order_no, "is_exception": is_exception, "reason": reason},
        )

        # 未触发异常规则时不自动创建补发申请，避免滥用补发
        if not is_exception:
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            block_msg = f"订单 {order_no} 当前未触发履约/物流异常规则，依据售后风控规范暂不创建补发申请。"
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="create_reship_request",
                status="blocked",
                duration_ms=elapsed,
                input_data={"order_no": order_no},
                error_summary=block_msg,
            )
            self.log_service.finish_task(
                task_id,
                status="skipped",
                output_payload={"blocked": True, "reason": block_msg},
                duration_ms=elapsed,
            )
            step = AgentStepSummary(
                task_id=task_id,
                agent_name=self.agent_name,
                task_type="reship_proposal",
                tool_name="create_reship_request",
                status="skipped",
                duration_ms=elapsed,
                summary=block_msg,
                data={"blocked": True, "reason": "no_exception_detected"},
            )
            return step, None, {"blocked": True, "message": block_msg}

        try:
            detail = self.reship_service.create_reship_request(
                order_no=order_no,
                reason=reason,
                requested_by="after_sales_agent",
            )
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            created = CreatedReshipSummary(
                id=detail.id,
                request_no=detail.request_no,
                order_no=detail.order_no,
                status=detail.status,
                risk_level=detail.risk_level,
                reason=detail.reason,
                created_at=detail.created_at,
            )
            payload = created.model_dump(mode="json")
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="create_reship_request",
                status="success",
                duration_ms=elapsed,
                input_data={"order_no": order_no, "reason": reason},
                output_data=payload,
            )
            self.log_service.finish_task(task_id, status="completed", output_payload=payload, duration_ms=elapsed)
            risk_cn = {"high": "高风险", "medium": "中风险", "low": "低风险"}.get(
                detail.risk_level, detail.risk_level
            )
            step = AgentStepSummary(
                task_id=task_id,
                agent_name=self.agent_name,
                task_type="reship_proposal",
                tool_name="create_reship_request",
                status="completed",
                duration_ms=elapsed,
                summary=(
                    f"已提交待审批补发单 {detail.request_no}（{risk_cn}），"
                    "需审批主管人工确认后才会安排出库。"
                ),
                data=payload,
            )
            return step, created, {"created": True, "reship": payload}
        except AppException as exc:
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="create_reship_request",
                status="blocked",
                duration_ms=elapsed,
                input_data={"order_no": order_no},
                error_summary=exc.message,
            )
            self.log_service.finish_task(
                task_id,
                status="skipped",
                output_payload={"blocked": True, "code": exc.code, "message": exc.message},
                duration_ms=elapsed,
            )
            step = AgentStepSummary(
                task_id=task_id,
                agent_name=self.agent_name,
                task_type="reship_proposal",
                tool_name="create_reship_request",
                status="skipped",
                duration_ms=elapsed,
                summary=f"风控拦截：{exc.message}",
                data={"blocked": True, "error_code": exc.code, "details": exc.details},
            )
            return step, None, {"blocked": True, "error_code": exc.code, "message": exc.message}

    def list_pending_approvals(
        self,
        *,
        session_id: str,
        parent_task_id: str,
        limit: int = 10,
    ) -> tuple[AgentStepSummary, dict[str, Any]]:
        task_id = f"task-{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()
        self.log_service.create_task(
            task_id=task_id,
            parent_task_id=parent_task_id,
            session_id=session_id,
            agent_name=self.agent_name,
            task_type="approval_lookup",
            input_payload={"status": "pending", "limit": limit},
        )
        res = self.reship_service.list_requests(status="pending", limit=limit)
        elapsed = max(1, int((time.perf_counter() - t0) * 1000))
        payload = {
            "pending_total": res.total,
            "items": [
                {
                    "request_no": r.request_no,
                    "order_no": r.order_no,
                    "risk_level": r.risk_level,
                    "requested_by": r.requested_by,
                    "reason": r.reason,
                }
                for r in res.items
            ],
        }
        self.log_service.record_tool_log(
            task_id=task_id,
            agent_name=self.agent_name,
            tool_name="list_reship_requests",
            status="success",
            duration_ms=elapsed,
            input_data={"status": "pending", "limit": limit},
            output_data={"pending_total": res.total},
        )
        self.log_service.finish_task(task_id, status="completed", output_payload=payload, duration_ms=elapsed)
        step = AgentStepSummary(
            task_id=task_id,
            agent_name=self.agent_name,
            task_type="approval_lookup",
            tool_name="list_reship_requests",
            status="completed",
            duration_ms=elapsed,
            summary=f"当前共有 {res.total} 条待人工审批的补发申请。",
            data=payload,
        )
        return step, payload
