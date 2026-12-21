import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.core.exceptions import AppException
from backend.app.schemas.agent import AgentStepSummary
from backend.app.services.log_service import LogService
from backend.app.services.logistics_service import LogisticsService


class LogisticsAgent:
    """负责查询物流轨迹并依据 order-exception-triage Skill 诊断履约异常。"""

    agent_name = "LogisticsAgent"

    def __init__(self, db: Session, settings: Settings, log_service: LogService) -> None:
        self.logistics_service = LogisticsService(db, settings=settings)
        self.log_service = log_service

    def inspect_logistics(
        self,
        *,
        order_no: str,
        session_id: str,
        parent_task_id: str,
    ) -> tuple[AgentStepSummary, dict[str, Any] | None]:
        task_id = f"task-{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()
        self.log_service.create_task(
            task_id=task_id,
            parent_task_id=parent_task_id,
            session_id=session_id,
            agent_name=self.agent_name,
            task_type="logistics_check",
            input_payload={"order_no": order_no},
        )
        try:
            result = self.logistics_service.get_order_logistics(order_no)
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            payload = result.model_dump(mode="json")
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="query_logistics",
                status="success",
                duration_ms=elapsed,
                input_data={"order_no": order_no},
                output_data={
                    "carrier": result.logistics.carrier if result.logistics else None,
                    "logistics_status": result.logistics.status if result.logistics else None,
                    "is_exception": result.exception.is_exception,
                    "exception_type": result.exception.exception_type,
                    "risk_level": result.exception.risk_level,
                },
            )
            self.log_service.finish_task(task_id, status="completed", output_payload=payload, duration_ms=elapsed)
            exc = result.exception
            risk_cn = {"high": "高风险", "medium": "中风险", "low": "低风险", "none": "正常"}.get(
                exc.risk_level, exc.risk_level
            )
            if exc.is_exception:
                summary = (
                    f"识别到【{exc.exception_label}】（{risk_cn}，已停滞 {exc.stalled_hours} 小时）：{exc.reason}"
                )
            else:
                summary = f"物流核验正常：{exc.reason}"
            step = AgentStepSummary(
                task_id=task_id,
                agent_name=self.agent_name,
                task_type="logistics_check",
                tool_name="query_logistics",
                status="completed",
                duration_ms=elapsed,
                summary=summary,
                data={
                    "is_exception": exc.is_exception,
                    "exception_type": exc.exception_type,
                    "exception_label": exc.exception_label,
                    "risk_level": exc.risk_level,
                    "stalled_hours": exc.stalled_hours,
                    "carrier": result.logistics.carrier if result.logistics else None,
                    "logistics_status": result.logistics.status if result.logistics else None,
                    "last_location": result.logistics.last_location if result.logistics else None,
                },
            )
            return step, payload
        except AppException as exc:
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="query_logistics",
                status="failed",
                duration_ms=elapsed,
                input_data={"order_no": order_no},
                error_summary=exc.message,
            )
            self.log_service.finish_task(
                task_id,
                status="failed",
                output_payload={"error": exc.code, "message": exc.message},
                duration_ms=elapsed,
            )
            step = AgentStepSummary(
                task_id=task_id,
                agent_name=self.agent_name,
                task_type="logistics_check",
                tool_name="query_logistics",
                status="failed",
                duration_ms=elapsed,
                summary=exc.message,
                data={"error_code": exc.code},
            )
            return step, None
