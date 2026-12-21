import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.core.exceptions import AppException
from backend.app.schemas.agent import AgentStepSummary
from backend.app.services.log_service import LogService
from backend.app.services.order_service import OrderService


class OrderAgent:
    """负责查询单笔订单详情或检索多渠道异常订单列表，只读不改写业务状态。"""

    agent_name = "OrderAgent"

    def __init__(self, db: Session, settings: Settings, log_service: LogService) -> None:
        self.order_service = OrderService(db, settings=settings)
        self.log_service = log_service

    def query_order(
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
            task_type="order_lookup",
            input_payload={"order_no": order_no},
        )
        try:
            detail = self.order_service.get_order_detail(order_no)
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            payload = detail.model_dump(mode="json")
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="query_order",
                status="success",
                duration_ms=elapsed,
                input_data={"order_no": order_no},
                output_data={
                    "order_no": detail.order_no,
                    "channel": detail.channel,
                    "status": detail.status,
                    "total_amount": str(detail.total_amount),
                    "currency": detail.currency,
                },
            )
            self.log_service.finish_task(task_id, status="completed", output_payload=payload, duration_ms=elapsed)
            status_cn = {
                "paid": "已支付",
                "pending_shipment": "待发货",
                "shipped": "已发货",
                "delivered": "已签收",
                "cancelled": "已取消",
                "after_sales": "售后中",
            }.get(detail.status, detail.status)
            channel_cn = {
                "Tmall": "天猫",
                "JD": "京东",
                "Amazon": "亚马逊",
                "TikTok": "抖音海外",
                "Shopify": "独立站",
            }.get(detail.channel, detail.channel)
            item_names = "、".join(f"{item.product_name}×{item.quantity}" for item in detail.items)
            summary = (
                f"已核对订单 {detail.order_no}（{channel_cn} · {status_cn}，"
                f"金额 {detail.total_amount} {detail.currency}，商品：{item_names}）。"
            )
            step = AgentStepSummary(
                task_id=task_id,
                agent_name=self.agent_name,
                task_type="order_lookup",
                tool_name="query_order",
                status="completed",
                duration_ms=elapsed,
                summary=summary,
                data={
                    "order_no": detail.order_no,
                    "channel": detail.channel,
                    "status": detail.status,
                    "total_amount": str(detail.total_amount),
                    "currency": detail.currency,
                    "items_count": len(detail.items),
                },
            )
            return step, payload
        except AppException as exc:
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            self.log_service.record_tool_log(
                task_id=task_id,
                agent_name=self.agent_name,
                tool_name="query_order",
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
                task_type="order_lookup",
                tool_name="query_order",
                status="failed",
                duration_ms=elapsed,
                summary=exc.message,
                data={"error_code": exc.code},
            )
            return step, None

    def list_exception_orders(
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
            task_type="exception_overview",
            input_payload={"exception_only": True, "limit": limit},
        )
        res = self.order_service.list_orders(exception_only=True, limit=limit)
        elapsed = max(1, int((time.perf_counter() - t0) * 1000))
        payload = {
            "total_exceptions": res.total,
            "samples": [
                {
                    "order_no": item.order_no,
                    "channel": item.channel,
                    "exception_type": item.exception_type,
                    "risk_level": item.risk_level,
                    "total_amount": str(item.total_amount),
                    "currency": item.currency,
                    "has_active_reship": item.has_active_reship,
                }
                for item in res.items
            ],
        }
        self.log_service.record_tool_log(
            task_id=task_id,
            agent_name=self.agent_name,
            tool_name="list_orders",
            status="success",
            duration_ms=elapsed,
            input_data={"exception_only": True, "limit": limit},
            output_data={"total_exceptions": res.total},
        )
        self.log_service.finish_task(task_id, status="completed", output_payload=payload, duration_ms=elapsed)
        step = AgentStepSummary(
            task_id=task_id,
            agent_name=self.agent_name,
            task_type="exception_overview",
            tool_name="list_orders",
            status="completed",
            duration_ms=elapsed,
            summary=f"全量巡检完成：当前共有 {res.total} 笔异常订单（展示前 {len(res.items)} 笔）。",
            data=payload,
        )
        return step, payload
