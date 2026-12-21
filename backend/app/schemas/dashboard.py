from pydantic import BaseModel, Field


class ChannelBreakdownItem(BaseModel):
    channel: str
    total_orders: int
    exception_orders: int


class ExceptionBreakdownItem(BaseModel):
    exception_type: str
    label: str
    count: int


class AgentUsageItem(BaseModel):
    agent_name: str
    calls: int
    avg_duration_ms: float


class AgentMetricsSummary(BaseModel):
    total_tasks: int
    total_tool_calls: int
    success_rate: float
    avg_duration_ms: float
    by_agent: list[AgentUsageItem] = Field(default_factory=list)


class DashboardMetricsResponse(BaseModel):
    total_orders: int
    exception_orders: int
    pending_approvals: int
    approved_reships: int
    rejected_reships: int
    channel_breakdown: list[ChannelBreakdownItem] = Field(default_factory=list)
    exception_breakdown: list[ExceptionBreakdownItem] = Field(default_factory=list)
    agent_metrics: AgentMetricsSummary
