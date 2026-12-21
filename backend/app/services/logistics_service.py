from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.schemas.order import LogisticsSchema, LogisticsWithExceptionResponse
from backend.app.services.order_service import OrderService, ensure_utc, evaluate_order_exception


class LogisticsService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.order_service = OrderService(db, settings=self.settings)

    def get_order_logistics(self, order_no: str) -> LogisticsWithExceptionResponse:
        order = self.order_service.get_order_model_or_404(order_no)
        exc = evaluate_order_exception(order, settings=self.settings)
        logistics_schema = None
        if order.logistics:
            logistics_schema = LogisticsSchema(
                order_no=order.logistics.order_no,
                tracking_no=order.logistics.tracking_no,
                carrier=order.logistics.carrier,
                status=order.logistics.status,
                last_location=order.logistics.last_location,
                last_event=order.logistics.last_event,
                last_updated_at=ensure_utc(order.logistics.last_updated_at),
            )
        return LogisticsWithExceptionResponse(
            order_no=order.order_no,
            logistics=logistics_schema,
            exception=exc,
        )
