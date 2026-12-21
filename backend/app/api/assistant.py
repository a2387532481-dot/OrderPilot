from collections.abc import Iterator
import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.app.agents.supervisor import SupervisorAgent
from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import AppException
from backend.app.database.session import get_db
from backend.app.schemas.agent import ChatRequest, ChatResponse


router = APIRouter(prefix="/assistant", tags=["assistant"])


def _format_sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


@router.post("/chat", response_model=ChatResponse)
def chat_sync(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    supervisor = SupervisorAgent(db, settings=settings)
    return supervisor.run(payload)


@router.post("/chat/stream")
def chat_stream(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    supervisor = SupervisorAgent(db, settings=settings)
    # 先验证 LLM_MODE=real 无密钥等前置错误，使错误能返回标准 HTTP 状态码而非空流
    if settings.llm_mode == "real" and not settings.has_llm_api_key:
        raise AppException(
            code="LLM_UNAVAILABLE",
            message="当前配置为 LLM_MODE=real，但未检测到 LLM_API_KEY，请在本地 .env 中配置后重试。",
            status_code=503,
        )

    def event_generator() -> Iterator[str]:
        try:
            for event_name, data in supervisor.run_stream(payload):
                yield _format_sse(event_name, data)
        except AppException as exc:
            yield _format_sse(
                "error",
                {"code": exc.code, "message": exc.message, "details": exc.details},
            )
        except Exception as exc:  # noqa: BLE001
            yield _format_sse(
                "error",
                {"code": "ORCHESTRATION_ERROR", "message": f"编排执行异常：{type(exc).__name__}", "details": {}},
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
