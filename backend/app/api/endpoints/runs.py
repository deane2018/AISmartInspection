from datetime import datetime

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
from app.schemas.inspection import RunCreate, RunDetail, RunOut
from app.services.audit import add_audit_log
from app.services.scheduling import new_run_no

router = APIRouter(prefix="/runs", tags=["巡检记录"])


@router.get("", response_model=Page[RunOut])
async def list_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: RunStatus | None = None,
    template_id: int | None = None,
    task_id: int | None = None,
    started_after: datetime | None = None,
    started_before: datetime | None = None,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Page[RunOut]:
    conditions = []
    if status:
        conditions.append(InspectionRun.status == status)
    if template_id:
        conditions.append(InspectionRun.template_id == template_id)
    if task_id:
        conditions.append(InspectionRun.task_id == task_id)
    if started_after:
        conditions.append(InspectionRun.created_at >= started_after)
    if started_before:
        conditions.append(InspectionRun.created_at <= started_before)
    total = await session.scalar(select(func.count(InspectionRun.id)).where(*conditions))
    runs = (
        await session.scalars(
            select(InspectionRun)
            .options(selectinload(InspectionRun.template))
            .where(*conditions)
            .order_by(InspectionRun.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[RunOut.model_validate(item) for item in runs],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{run_id}", response_model=RunDetail)
async def get_run(
    run_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionRun:
    run = await session.scalar(
        select(InspectionRun)
        .options(
            selectinload(InspectionRun.template),
            selectinload(InspectionRun.results),
        )
        .where(InspectionRun.id == run_id)
    )
    if run is None:
        raise HTTPException(status_code=404, detail="巡检记录不存在")
    return run


@router.post("", response_model=RunOut, status_code=202)
async def create_run(
    payload: RunCreate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionRun:
    template = await session.get(InspectionTemplate, payload.template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="巡检模板不存在")
    if not template.enabled:
        raise HTTPException(status_code=409, detail="巡检模板已停用")
    task = None
    if payload.task_id is not None:
        task = await session.get(InspectionTask, payload.task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="巡检任务不存在")
        if task.template_id != template.id:
            raise HTTPException(status_code=422, detail="任务与巡检模板不匹配")
        if not task.enabled:
            raise HTTPException(status_code=409, detail="巡检任务已停用")
        task.last_run_at = utcnow()
    run = InspectionRun(
        run_no=new_run_no(),
        task_id=task.id if task else None,
        template_id=template.id,
        trigger_type=TriggerType.MANUAL,
        status=RunStatus.PENDING,
        requested_by_id=current_user.id,
    )
    session.add(run)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "run",
        "inspection_template",
        template.id,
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


@router.post("/{run_id}/retry", response_model=RunOut, status_code=202)
async def retry_run(
    run_id: int,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionRun:
    source = await session.get(InspectionRun, run_id)
    if source is None:
        raise HTTPException(status_code=404, detail="巡检记录不存在")
    if source.status not in {RunStatus.FAILED, RunStatus.PARTIAL}:
        raise HTTPException(status_code=409, detail="仅失败或部分完成的巡检可重试")
    run = InspectionRun(
        run_no=new_run_no(),
        task_id=source.task_id,
        template_id=source.template_id,
        trigger_type=TriggerType.RETRY,
        status=RunStatus.PENDING,
        requested_by_id=current_user.id,
    )
    session.add(run)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "retry",
        "inspection_run",
        source.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"new_run_id": run.id},
    )
    await session.commit()
    return await session.scalar(
        select(InspectionRun)
        .options(selectinload(InspectionRun.template))
        .where(InspectionRun.id == run.id)
    )

