from fastapi import APIRouter

from app.api.endpoints import (
    audits,
    auth,
    dashboard,
    health,
    integrations,
    issues,
    runs,
    tasks,
    templates,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(templates.router)
api_router.include_router(tasks.router)
api_router.include_router(runs.router)
api_router.include_router(issues.router)
api_router.include_router(integrations.router)
api_router.include_router(users.router)
api_router.include_router(audits.router)

