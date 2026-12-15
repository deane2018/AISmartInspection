from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import admin_user, get_request_meta
from app.core.security import hash_password
from app.db.session import get_db
from app.models.entities import User, UserRole
from app.schemas.auth import UserCreate, UserOut, UserUpdate
from app.schemas.common import Page
from app.services.audit import add_audit_log

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("", response_model=Page[UserOut])
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = None,
    _: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> Page[UserOut]:
    condition = []
    if keyword:
        pattern = f"%{keyword.strip()}%"
        condition.append(User.username.like(pattern) | User.display_name.like(pattern))
    total = await session.scalar(select(func.count(User.id)).where(*condition))
    users = (
        await session.scalars(
            select(User)
            .where(*condition)
            .order_by(User.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[UserOut.model_validate(item) for item in users],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=UserOut, status_code=201)
async def create_user(
    payload: UserCreate,
    request: Request,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> User:
    exists = await session.scalar(select(User.id).where(User.username == payload.username))
    if exists:
        raise HTTPException(status_code=409, detail="用户名已存在")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role=payload.role,
        is_active=payload.is_active,
    )
    session.add(user)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "create",
        "user",
        user.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"username": user.username, "role": user.role.value},
    )
    await session.commit()
    await session.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    data = payload.model_dump(exclude_unset=True)
    if user.id == current_user.id and data.get("is_active") is False:
        raise HTTPException(status_code=400, detail="不能停用当前登录用户")
    if (
        user.role == UserRole.ADMIN
        and data.get("role") not in {None, UserRole.ADMIN}
        or user.role == UserRole.ADMIN
        and data.get("is_active") is False
    ):
        active_admins = await session.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMIN, User.is_active
            )
        )
        if (active_admins or 0) <= 1:
            raise HTTPException(status_code=400, detail="系统至少需要保留一个启用的管理员")
    password = data.pop("password", None)
    if password:
        user.password_hash = hash_password(password)
    for key, value in data.items():
        setattr(user, key, value)
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "user",
        user.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"fields": sorted(data.keys()) + (["password"] if password else [])},
    )
    await session.commit()
    await session.refresh(user)
    return user

