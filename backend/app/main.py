import asyncio
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.seed import seed_database
from app.services.scheduler_runner import run_scheduler
from app.services.worker_runner import run_worker

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.auto_create_tables:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        await seed_database(session)

    stop_event = asyncio.Event()
    background_tasks = []
    if settings.embedded_scheduler:
        background_tasks.append(asyncio.create_task(run_scheduler(stop_event)))
    if settings.embedded_worker:
        background_tasks.append(asyncio.create_task(run_worker(stop_event)))
    logger.info(
        "Application started env=%s scheduler=%s worker=%s",
        settings.app_env,
        settings.embedded_scheduler,
        settings.embedded_worker,
    )
    yield
    stop_event.set()
    if background_tasks:
        await asyncio.gather(*background_tasks, return_exceptions=True)
    await engine.dispose()
    logger.info("Application stopped")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "面向 Prometheus、Alertmanager、Elasticsearch 的企业运维巡检平台 API。"
        "支持规则化巡检、定时任务、风险闭环、通知与审计。"
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled request error request_id=%s", request_id)
        return JSONResponse(
            status_code=500,
            content={"detail": "服务内部错误", "request_id": request_id},
            headers={"x-request-id": request_id},
        )
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    response.headers["x-request-id"] = request_id
    logger.info(
        "%s %s %s %sms request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response


app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {"name": settings.app_name, "docs": "/docs"}

