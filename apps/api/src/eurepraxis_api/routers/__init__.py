"""HTTP routers included by the application."""

from fastapi import APIRouter

from eurepraxis_api.routers.auth import router as auth_router
from eurepraxis_api.routers.billing import router as billing_router
from eurepraxis_api.routers.research import router as research_router
from eurepraxis_api.routers.workspaces import router as workspaces_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(billing_router)
api_router.include_router(research_router)
api_router.include_router(workspaces_router)
