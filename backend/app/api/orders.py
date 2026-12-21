from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.order import (
    LogisticsWithExceptionResponse,
    OrderDetailSchema,
    OrderExceptionResult,
    OrderListResponse,
)
from backend.app.services.logistics_service import LogisticsService
from backend.app.services.order_service import OrderService


router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", response_model=OrderListResponse)
def list_orders(
    status: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    exception_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderListResponse:
    return OrderService(db, settings=settings).list_orders(
        status=status,
        channel=channel,
        exception_only=exception_only,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/{order_no}", response_model=OrderDetailSchema)
def get_order_detail(
    order_no: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderDetailSchema:
    return OrderService(db, settings=settings).get_order_detail(order_no)


@router.get("/{order_no}/logistics", response_model=LogisticsWithExceptionResponse)
def get_order_logistics(
    order_no: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LogisticsWithExceptionResponse:
    return LogisticsService(db, settings=settings).get_order_logistics(order_no)


@router.get("/{order_no}/exception", response_model=OrderExceptionResult)
def get_order_exception(
    order_no: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrderExceptionResult:
    return OrderService(db, settings=settings).check_order_exception(order_no)
