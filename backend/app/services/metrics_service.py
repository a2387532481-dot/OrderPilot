from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.app.config import Settings, get_settings
from backend.app.database.models import AgentLog, AgentTask, Order, ReshipRequest
from backend.app.schemas.dashboard import (
    AgentMetricsSummary,
    AgentUsageItem,
    ChannelBreakdownItem,
    DashboardMetricsResponse,
    ExceptionBreakdownItem,
)
from backend.app.services.order_service import EXCEPTION_LABELS, evaluate_order_exception


EXCEPTION_ORDER = [
    "unshipped_timeout",
    "transit_stalled",
    "customs_hold",
    "carrier_exception",
    "package_lost",
]


class MetricsService:
    """基于数据库真实记录聚合运营异常与 Agent 效能看板指标。"""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    def get_dashboard_metrics(self) -> DashboardMetricsResponse:
        orders = list(
            self.db.execute(select(Order).options(selectinload(Order.logistics))).scalars().all()
        )
        channel_total: dict[str, int] = defaultdict(int)
        channel_exc: dict[str, int] = defaultdict(int)
        exc_counts: dict[str, int] = {k: 0 for k in EXCEPTION_ORDER}
        exception_orders = 0

        for order in orders:
            channel_total[order.channel] += 1
            exc = evaluate_order_exception(order, settings=self.settings)
            if exc.is_exception and exc.exception_type:
                exception_orders += 1
                channel_exc[order.channel] += 1
                exc_counts[exc.exception_type] = exc_counts.get(exc.exception_type, 0) + 1

        pending_approvals = int(
            self.db.execute(
                select(func.count(ReshipRequest.id)).where(ReshipRequest.status == "pending")
            ).scalar_one()
        )
        approved_reships = int(
            self.db.execute(
                select(func.count(ReshipRequest.id)).where(ReshipRequest.status == "approved")
            ).scalar_one()
        )
        rejected_reships = int(
            self.db.execute(
                select(func.count(ReshipRequest.id)).where(ReshipRequest.status == "rejected")
            ).scalar_one()
        )

        total_tasks = int(self.db.execute(select(func.count(AgentTask.task_id))).scalar_one())
        logs = list(self.db.execute(select(AgentLog)).scalars().all())
        total_tool_calls = len(logs)
        success_calls = sum(1 for log in logs if log.status == "success")
        success_rate = round((success_calls / total_tool_calls) * 100, 1) if total_tool_calls else 100.0
        avg_duration_ms = (
            round(sum(log.duration_ms for log in logs) / total_tool_calls, 1) if total_tool_calls else 0.0
        )

        agent_groups: dict[str, list[int]] = defaultdict(list)
        for log in logs:
            agent_groups[log.agent_name].append(log.duration_ms)

        by_agent = [
            AgentUsageItem(
                agent_name=name,
                calls=len(durations),
                avg_duration_ms=round(sum(durations) / len(durations), 1),
            )
            for name, durations in sorted(agent_groups.items(), key=lambda kv: len(kv[1]), reverse=True)
        ]

        channel_breakdown = [
            ChannelBreakdownItem(
                channel=ch,
                total_orders=count,
                exception_orders=channel_exc.get(ch, 0),
            )
            for ch, count in sorted(channel_total.items(), key=lambda kv: kv[1], reverse=True)
        ]

        exception_breakdown = [
            ExceptionBreakdownItem(
                exception_type=exc_type,
                label=EXCEPTION_LABELS[exc_type],
                count=exc_counts.get(exc_type, 0),
            )
            for exc_type in EXCEPTION_ORDER
        ]

        return DashboardMetricsResponse(
            total_orders=len(orders),
            exception_orders=exception_orders,
            pending_approvals=pending_approvals,
            approved_reships=approved_reships,
            rejected_reships=rejected_reships,
            channel_breakdown=channel_breakdown,
            exception_breakdown=exception_breakdown,
            agent_metrics=AgentMetricsSummary(
                total_tasks=total_tasks,
                total_tool_calls=total_tool_calls,
                success_rate=success_rate,
                avg_duration_ms=avg_duration_ms,
                by_agent=by_agent,
            ),
        )
