from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.core.security import ActorContext, get_current_actor, require_approver
from backend.app.database.session import get_db
from backend.app.schemas.reship import (
    ApprovalActionRequest,
    ReshipRequestCreate,
    ReshipRequestDetail,
    ReshipRequestListResponse,
)
from backend.app.services.reship_service import ReshipService


router = APIRouter(prefix="/reship-requests", tags=["reship-requests"])


@router.get("", response_model=ReshipRequestListResponse)
def list_reship_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    order_no: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReshipRequestListResponse:
    return ReshipService(db, settings=settings).list_requests(
        status=status_filter,
        order_no=order_no,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ReshipRequestDetail, status_code=status.HTTP_201_CREATED)
def create_reship_request(
    payload: ReshipRequestCreate,
    actor: ActorContext = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReshipRequestDetail:
    # 强制使用服务端鉴权通过的 X-User-Id，杜绝客户端伪造 requested_by
    return ReshipService(db, settings=settings).create_reship_request(
        order_no=payload.order_no,
        reason=payload.reason,
        requested_by=actor.user_id,
    )


@router.post("/{request_id}/approve", response_model=ReshipRequestDetail)
def approve_reship_request(
    request_id: int,
    payload: ApprovalActionRequest,
    actor: ActorContext = Depends(require_approver),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReshipRequestDetail:
    return ReshipService(db, settings=settings).approve_request(
        request_id=request_id,
        approver=actor.user_id,
        comment=payload.comment,
    )


@router.post("/{request_id}/reject", response_model=ReshipRequestDetail)
def reject_reship_request(
    request_id: int,
    payload: ApprovalActionRequest,
    actor: ActorContext = Depends(require_approver),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReshipRequestDetail:
    return ReshipService(db, settings=settings).reject_request(
        request_id=request_id,
        approver=actor.user_id,
        comment=payload.comment,
    )
