from fastapi import APIRouter

from backend.app.api import assistant, dashboard, logs, orders, reship, webhooks


api_router = APIRouter(prefix="/api/v1")
api_router.include_router(orders.router)
api_router.include_router(reship.router)
api_router.include_router(assistant.router)
api_router.include_router(logs.router)
api_router.include_router(dashboard.router)
api_router.include_router(webhooks.router)
