from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AuditLog, User


def add_audit_log(
    session: AsyncSession,
    user: User | None,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    *,
    request_id: str | None = None,
    detail: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    session.add(
        AuditLog(
            user_id=user.id if user else None,
            username=user.username if user else "system",
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            request_id=request_id,
            detail=detail,
            ip_address=ip_address,
        )
    )

