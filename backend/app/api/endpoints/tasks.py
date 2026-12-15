from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_request_meta, operator_user
from app.db.base import utcnow
from app.db.session import get_db
from app.models.entities import (
    InspectionRun,
    InspectionTask,
    InspectionTemplate,
    RunStatus,
    TriggerType,
    User,
)
from app.schemas.common import Page
from app.schemas.inspection import RunOut, TaskCreate, TaskOut, TaskUpdate
from app.services.audit import add_audit_log
from app.services.scheduling import new_run_no, next_cron_time, validate_cron

router = APIRouter(prefix="/tasks", tags=["巡检任务"])


async def _task_with_template(session: AsyncSession, task_id: int) -> InspectionTask:
    task = await session.scalar(
        select(InspectionTask)
        .options(selectinload(InspectionTask.template))
        .where(InspectionTask.id == task_id)
    )
    if task is None:
        raise HTTPException(status_code=404, detail="巡检任务不存在")
    return task


async def _ensure_template(session: AsyncSession, template_id: int) -> InspectionTemplate:
    template = await session.get(InspectionTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="巡检模板不存在")
    return template


@router.get("", response_model=Page[TaskOut])
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = None,
    enabled: bool | None = None,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Page[TaskOut]:
    conditions = []
    if keyword:
        conditions.append(InspectionTask.name.like(f"%{keyword.strip()}%"))
    if enabled is not None:
        conditions.append(InspectionTask.enabled == enabled)
    total = await session.scalar(
        select(func.count(InspectionTask.id)).where(*conditions)
    )
    tasks = (
        await session.scalars(
            select(InspectionTask)
            .options(selectinload(InspectionTask.template))
            .where(*conditions)
            .order_by(InspectionTask.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[TaskOut.model_validate(item) for item in tasks],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionTask:
    return await _task_with_template(session, task_id)


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(
    payload: TaskCreate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionTask:
    await _ensure_template(session, payload.template_id)
    next_run = None
    if payload.schedule_enabled:
        if not payload.cron_expression:
            raise HTTPException(status_code=422, detail="启用定时任务时必须填写 cron 表达式")
        try:
            validate_cron(payload.cron_expression, payload.timezone)
            next_run = next_cron_time(payload.cron_expression, payload.timezone)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    task = InspectionTask(
        **payload.model_dump(),
        next_run_at=next_run,
        created_by_id=current_user.id,
    )
    session.add(task)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "create",
        "inspection_task",
        task.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"name": task.name, "cron": task.cron_expression},
    )
    await session.commit()
    return await _task_with_template(session, task.id)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionTask:
    task = await _task_with_template(session, task_id)
    data = payload.model_dump(exclude_unset=True)
    if "template_id" in data:
        await _ensure_template(session, data["template_id"])

    schedule_changed = any(
        key in data for key in ("cron_expression", "timezone", "schedule_enabled")
    )
    for key, value in data.items():
        setattr(task, key, value)
    if schedule_changed:
        if task.schedule_enabled:
            if not task.cron_expression:
                raise HTTPException(
                    status_code=422, detail="启用定时任务时必须填写 cron 表达式"
                )
            try:
                task.next_run_at = next_cron_time(task.cron_expression, task.timezone)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        else:
            task.next_run_at = None
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "inspection_task",
        task.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"fields": sorted(data.keys())},
    )
    await session.commit()
    return await _task_with_template(session, task.id)


@router.post("/{task_id}/run", response_model=RunOut, status_code=202)
async def run_task_now(
    task_id: int,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionRun:
    task = await _task_with_template(session, task_id)
    if not task.enabled:
        raise HTTPException(status_code=409, detail="巡检任务已停用")
    if not task.template.enabled:
        raise HTTPException(status_code=409, detail="巡检模板已停用")
    run = InspectionRun(
        run_no=new_run_no(),
        task_id=task.id,
        template_id=task.template_id,
        trigger_type=TriggerType.MANUAL,
        status=RunStatus.PENDING,
        requested_by_id=current_user.id,
    )
    task.last_run_at = utcnow()
    session.add(run)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "run",
        "inspection_task",
        task.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"run_id": run.id, "run_no": run.run_no},
    )
    await session.commit()
    return await session.scalar(
        select(InspectionRun)
        .options(selectinload(InspectionRun.template))
        .where(InspectionRun.id == run.id)
    )

