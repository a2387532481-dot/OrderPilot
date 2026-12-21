from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.dashboard import DashboardMetricsResponse
from backend.app.services.metrics_service import MetricsService


router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/metrics", response_model=DashboardMetricsResponse)
def get_dashboard_metrics(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DashboardMetricsResponse:
    return MetricsService(db, settings=settings).get_dashboard_metrics()
