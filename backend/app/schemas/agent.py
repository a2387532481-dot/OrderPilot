from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


EngineMode = Literal["real_llm", "mock_fallback"]


class HealthResponse(BaseModel):
    status: str = "ok"
    database: str = "connected"
    llm_mode: Literal["auto", "real", "mock"]
    engine_mode: EngineMode
    model_name: str
    loaded_skills: list[str] = Field(default_factory=list)


class AgentTaskItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: str
    parent_task_id: str | None = None
    session_id: str
    agent_name: str
    task_type: str
    input_payload: str
    output_payload: str | None = None
    status: str
    duration_ms: int | None = None
    created_at: datetime
    completed_at: datetime | None = None


class AgentTaskListResponse(BaseModel):
    items: list[AgentTaskItem]
    total: int


class AgentLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str | None = None
    agent_name: str
    tool_name: str
    status: str
    duration_ms: int
    input_summary: str | None = None
    output_summary: str | None = None
    error_summary: str | None = None
    created_at: datetime


class AgentLogListResponse(BaseModel):
    items: list[AgentLogItem]
    total: int


class AgentStepSummary(BaseModel):
    task_id: str
    agent_name: str
    task_type: str
    tool_name: str | None = None
    status: str
    duration_ms: int
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)


class CreatedReshipSummary(BaseModel):
    id: int
    request_no: str
    order_no: str
    status: str
    risk_level: str
    reason: str
    created_at: datetime


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000, description="用户自然语言提问")
    session_id: str | None = Field(default=None, max_length=64)
    allow_reship_proposal: bool = Field(default=True, description="是否允许在满足条件时创建待审批补发单")


class ChatResponse(BaseModel):
    session_id: str
    root_task_id: str
    engine_mode: EngineMode
    model_name: str
    intent: str
    applied_skills: list[str] = Field(default_factory=list)
    reply: str
    steps: list[AgentStepSummary] = Field(default_factory=list)
    created_reship_request: CreatedReshipSummary | None = None
    recommendations: list[str] = Field(default_factory=list)
