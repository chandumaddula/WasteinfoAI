from fastapi import APIRouter

from app.api.v1 import assistant, auth, health, reports, sync

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(assistant.router, prefix="/assistant", tags=["assistant"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(sync.router, prefix="/sync", tags=["sync"])
