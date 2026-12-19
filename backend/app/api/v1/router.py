from fastapi import APIRouter

from app.api.v1 import (
    agents,
    approvals,
    assistant,
    audit,
    auth,
    cloud_accounts,
    cloud_data,
    org,
    portal,
    reports,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(org.router)
api_router.include_router(cloud_accounts.router)
api_router.include_router(reports.router)
api_router.include_router(audit.router)
api_router.include_router(assistant.router)
api_router.include_router(cloud_data.router)
api_router.include_router(agents.router)
api_router.include_router(approvals.router)
api_router.include_router(portal.router)
