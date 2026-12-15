import asyncio
import logging
import socket
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import or_, select

from app.core.config import settings
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.entities import InspectionRun, RunStatus
from app.services.inspection_engine import execute_inspection_run
from app.services.notifications import process_pending_deliveries

logger = logging.getLogger(__name__)
WORKER_ID = f"{socket.gethostname()}-{uuid4().hex[:8]}"


async def claim_run() -> int | None:
    now = utcnow()
    stale_cutoff = now - timedelta(minutes=settings.worker_stale_minutes)
    async with SessionLocal() as session:
        run_id = await session.scalar(
            select(InspectionRun.id)
            .where(
                or_(
                    InspectionRun.status == RunStatus.PENDING,
                    (
                        (InspectionRun.status == RunStatus.RUNNING)
                        & (
                            InspectionRun.heartbeat_at.is_(None)
                            | (InspectionRun.heartbeat_at < stale_cutoff)
                        )
                    ),
                )
            )
            .order_by(InspectionRun.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if run_id is None:
            return None
        run = await session.get(InspectionRun, run_id)
        if run is None:
            return None
        run.status = RunStatus.RUNNING
        run.worker_id = WORKER_ID
        run.started_at = run.started_at or now
        run.heartbeat_at = now
        await session.commit()
        return run.id


async def run_worker(stop_event: asyncio.Event) -> None:
    logger.info("Worker %s started", WORKER_ID)
    while not stop_event.is_set():
        worked = False
        try:
            run_id = await claim_run()
            if run_id is not None:
                worked = True
                await execute_inspection_run(run_id)
            sent = await process_pending_deliveries()
            worked = worked or sent > 0
        except Exception:
            logger.exception("Worker loop failed")
        if not worked:
            try:
                await asyncio.wait_for(
                    stop_event.wait(), timeout=settings.worker_poll_seconds
                )
            except TimeoutError:
                continue
    logger.info("Worker %s stopped", WORKER_ID)

