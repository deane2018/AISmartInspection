from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import admin_user
from app.db.session import get_db
from app.models.entities import AuditLog, User
from app.schemas.common import Page
from app.schemas.dashboard import AuditOut

router = APIRouter(prefix="/audits", tags=["审计日志"])


@router.get("", response_model=Page[AuditOut])
async def list_audits(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    action: str | None = None,
    resource_type: str | None = None,
    _: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> Page[AuditOut]:
    conditions = []
    if action:
        conditions.append(AuditLog.action == action)
    if resource_type:
        conditions.append(AuditLog.resource_type == resource_type)
    total = await session.scalar(select(func.count(AuditLog.id)).where(*conditions))
    logs = (
        await session.scalars(
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[AuditOut.model_validate(item) for item in logs],
        total=total or 0,
        page=page,
        page_size=page_size,
    )

