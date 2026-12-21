import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.security import redact_sensitive_data
from backend.app.database.models import AgentLog, AgentTask
from backend.app.schemas.agent import (
    AgentLogItem,
    AgentLogListResponse,
    AgentTaskItem,
    AgentTaskListResponse,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _safe_json(data: Any, max_len: int = 2000) -> str:
    sanitized = redact_sensitive_data(data)
    text = json.dumps(sanitized, ensure_ascii=False, default=str)
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


class LogService:
    """持久化与查询 Agent 任务编排记录及工具执行追踪日志（写入前强制脱敏）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_task(
        self,
        *,
        task_id: str,
        session_id: str,
        agent_name: str,
        task_type: str,
        input_payload: Any,
        parent_task_id: str | None = None,
        status: str = "running",
    ) -> AgentTask:
        task = AgentTask(
            task_id=task_id,
            parent_task_id=parent_task_id,
            session_id=session_id,
            agent_name=agent_name,
            task_type=task_type,
            input_payload=_safe_json(input_payload),
            status=status,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    def finish_task(
        self,
        task_id: str,
        *,
        status: str,
        output_payload: Any,
        duration_ms: int,
    ) -> AgentTask | None:
        task = self.db.get(AgentTask, task_id)
        if not task:
            return None
        task.status = status
        task.output_payload = _safe_json(output_payload)
        task.duration_ms = max(0, int(duration_ms))
        task.completed_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(task)
        return task

    def record_tool_log(
        self,
        *,
        agent_name: str,
        tool_name: str,
        status: str,
        duration_ms: int,
        task_id: str | None = None,
        input_data: Any = None,
        output_data: Any = None,
        error_summary: str | None = None,
    ) -> AgentLog:
        log = AgentLog(
            task_id=task_id,
            agent_name=agent_name,
            tool_name=tool_name,
            status=status,
            duration_ms=max(0, int(duration_ms)),
            input_summary=_safe_json(input_data, max_len=1000) if input_data is not None else None,
            output_summary=_safe_json(output_data, max_len=1500) if output_data is not None else None,
            error_summary=str(redact_sensitive_data(error_summary))[:500] if error_summary else None,
            created_at=datetime.now(timezone.utc),
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        return log

    def list_tasks(
        self,
        *,
        session_id: str | None = None,
        agent_name: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AgentTaskListResponse:
        stmt = select(AgentTask)
        count_stmt = select(func.count(AgentTask.task_id))
        if session_id:
            stmt = stmt.where(AgentTask.session_id == session_id)
            count_stmt = count_stmt.where(AgentTask.session_id == session_id)
        if agent_name:
            stmt = stmt.where(AgentTask.agent_name == agent_name)
            count_stmt = count_stmt.where(AgentTask.agent_name == agent_name)
        total = int(self.db.execute(count_stmt).scalar_one())
        rows = list(
            self.db.execute(stmt.order_by(AgentTask.created_at.desc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return AgentTaskListResponse(
            items=[
                AgentTaskItem(
                    task_id=r.task_id,
                    parent_task_id=r.parent_task_id,
                    session_id=r.session_id,
                    agent_name=r.agent_name,
                    task_type=r.task_type,
                    input_payload=r.input_payload,
                    output_payload=r.output_payload,
                    status=r.status,
                    duration_ms=r.duration_ms,
                    created_at=_ensure_utc(r.created_at),
                    completed_at=_ensure_utc(r.completed_at) if r.completed_at else None,
                )
                for r in rows
            ],
            total=total,
        )

    def list_logs(
        self,
        *,
        agent_name: str | None = None,
        tool_name: str | None = None,
        status: str | None = None,
        task_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AgentLogListResponse:
        stmt = select(AgentLog)
        count_stmt = select(func.count(AgentLog.id))
        if agent_name:
            stmt = stmt.where(AgentLog.agent_name == agent_name)
            count_stmt = count_stmt.where(AgentLog.agent_name == agent_name)
        if tool_name:
            stmt = stmt.where(AgentLog.tool_name == tool_name)
            count_stmt = count_stmt.where(AgentLog.tool_name == tool_name)
        if status:
            stmt = stmt.where(AgentLog.status == status)
            count_stmt = count_stmt.where(AgentLog.status == status)
        if task_id:
            stmt = stmt.where(AgentLog.task_id == task_id)
            count_stmt = count_stmt.where(AgentLog.task_id == task_id)

        total = int(self.db.execute(count_stmt).scalar_one())
        rows = list(
            self.db.execute(stmt.order_by(AgentLog.created_at.desc(), AgentLog.id.desc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return AgentLogListResponse(
            items=[
                AgentLogItem(
                    id=r.id,
                    task_id=r.task_id,
                    agent_name=r.agent_name,
                    tool_name=r.tool_name,
                    status=r.status,
                    duration_ms=r.duration_ms,
                    input_summary=r.input_summary,
                    output_summary=r.output_summary,
                    error_summary=r.error_summary,
                    created_at=_ensure_utc(r.created_at),
                )
                for r in rows
            ],
            total=total,
        )
