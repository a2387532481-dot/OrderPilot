from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database.session import get_db
from backend.app.schemas.agent import AgentLogListResponse, AgentTaskListResponse
from backend.app.services.log_service import LogService


router = APIRouter(tags=["agent-observability"])


@router.get("/agent-tasks", response_model=AgentTaskListResponse)
def list_agent_tasks(
    session_id: str | None = Query(default=None),
    agent_name: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AgentTaskListResponse:
    return LogService(db).list_tasks(
        session_id=session_id,
        agent_name=agent_name,
        limit=limit,
        offset=offset,
    )


@router.get("/agent-logs", response_model=AgentLogListResponse)
def list_agent_logs(
    agent_name: str | None = Query(default=None),
    tool_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
    task_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AgentLogListResponse:
    return LogService(db).list_logs(
        agent_name=agent_name,
        tool_name=tool_name,
        status=status,
        task_id=task_id,
        limit=limit,
        offset=offset,
    )
