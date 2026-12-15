import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select

from app.core.config import settings
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.entities import (
    InspectionRun,
    InspectionTask,
    InspectionTemplate,
    RunStatus,
    TriggerType,
)
from app.services.scheduling import new_run_no, next_cron_time

logger = logging.getLogger(__name__)


async def schedule_due_tasks(limit: int = 20) -> int:
    created = 0
    now = utcnow()
    async with SessionLocal() as session:
        task_ids = (
            await session.scalars(
                select(InspectionTask.id)
                .where(
                    InspectionTask.enabled,
                    InspectionTask.schedule_enabled,
                    InspectionTask.next_run_at.is_not(None),
                    InspectionTask.next_run_at <= now,
                )
                .order_by(InspectionTask.next_run_at)
                .limit(limit)
            )
        ).all()
        for task_id in task_ids:
            task = await session.scalar(
                select(InspectionTask)
                .where(InspectionTask.id == task_id)
                .with_for_update(skip_locked=True)
            )
            if (
                task is None
                or not task.enabled
                or not task.schedule_enabled
                or task.next_run_at is None
                or task.next_run_at > now
                or not task.cron_expression
            ):
                continue
            template = await session.get(InspectionTemplate, task.template_id)
            if template is None or not template.enabled:
                if task.cron_expression:
                    task.next_run_at = next_cron_time(
                        task.cron_expression, task.timezone, base_utc=now
                    )
                await session.commit()
                logger.warning(
                    "Skipping task %s because template %s is disabled",
                    task.id,
                    task.template_id,
                )
                continue
            session.add(
                InspectionRun(
                    run_no=new_run_no(),
                    task_id=task.id,
                    template_id=task.template_id,
                    trigger_type=TriggerType.SCHEDULED,
                    status=RunStatus.PENDING,
                )
            )
            task.last_run_at = now
            try:
                task.next_run_at = next_cron_time(
                    task.cron_expression, task.timezone, base_utc=now
                )
            except ValueError:
                task.schedule_enabled = False
                task.next_run_at = None
                logger.exception("Disabling invalid schedule for task %s", task.id)
            created += 1
            await session.commit()
    return created


async def run_scheduler(stop_event: asyncio.Event) -> None:
    logger.info("Scheduler started")
    while not stop_event.is_set():
        try:
            count = await schedule_due_tasks()
            if count:
                logger.info("Queued %s scheduled inspections", count)
        except Exception:
            logger.exception("Scheduler loop failed")
        try:
            await asyncio.wait_for(
                stop_event.wait(), timeout=settings.scheduler_poll_seconds
            )
        except TimeoutError:
            continue
    logger.info("Scheduler stopped")


async def recover_stale_runs() -> int:
    cutoff = utcnow() - timedelta(minutes=settings.worker_stale_minutes)
    async with SessionLocal() as session:
        runs = (
            await session.scalars(
                select(InspectionRun).where(
                    InspectionRun.status == RunStatus.RUNNING,
                    InspectionRun.heartbeat_at < cutoff,
                )
            )
        ).all()
        for run in runs:
            run.status = RunStatus.PENDING
            run.worker_id = None
            run.heartbeat_at = None
        await session.commit()
        return len(runs)

