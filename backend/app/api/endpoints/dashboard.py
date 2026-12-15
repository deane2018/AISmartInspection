import asyncio
from collections import Counter, defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.db.base import utcnow
from app.db.session import get_db
from app.models.entities import (
    InspectionIssue,
    InspectionResult,
    InspectionRule,
    InspectionRun,
    InspectionTask,
    IntegrationConfig,
    IssueStatus,
    ResultStatus,
    RuleSeverity,
    RunStatus,
    User,
)
from app.schemas.dashboard import (
    ComponentHealth,
    CountItem,
    DashboardOut,
    TrendItem,
)
from app.schemas.inspection import IssueOut, RunOut
from app.schemas.integration import IntegrationStatus
from app.services.connectors import check_integration
from app.services.integration_configs import list_integration_configs

router = APIRouter(prefix="/dashboard", tags=["运行总览"])


async def get_integration_statuses(
    session: AsyncSession,
) -> list[IntegrationStatus]:
    configs: list[IntegrationConfig] = await list_integration_configs(session)
    checks = await asyncio.gather(*(check_integration(config) for config in configs))
    return [IntegrationStatus(**item) for item in checks]


@router.get("", response_model=DashboardOut)
async def get_dashboard(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> DashboardOut:
    now = utcnow()
    shanghai = ZoneInfo("Asia/Shanghai")
    local_now = now.replace(tzinfo=ZoneInfo("UTC")).astimezone(shanghai)
    today_start = (
        local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(ZoneInfo("UTC"))
        .replace(tzinfo=None)
    )
    active_statuses = [IssueStatus.OPEN, IssueStatus.ACKNOWLEDGED]

    active_issues = await session.scalar(
        select(func.count(InspectionIssue.id)).where(
            InspectionIssue.status.in_(active_statuses)
        )
    )
    critical_issues = await session.scalar(
        select(func.count(InspectionIssue.id)).where(
            InspectionIssue.status.in_(active_statuses),
            InspectionIssue.severity == RuleSeverity.CRITICAL,
        )
    )
    today_runs = await session.scalar(
        select(func.count(InspectionRun.id)).where(InspectionRun.created_at >= today_start)
    )
    failed_runs = await session.scalar(
        select(func.count(InspectionRun.id)).where(
            InspectionRun.status == RunStatus.FAILED,
            InspectionRun.created_at >= now - timedelta(hours=24),
        )
    )
    schedule_enabled = await session.scalar(
        select(func.count(InspectionTask.id)).where(
            InspectionTask.enabled, InspectionTask.schedule_enabled
        )
    )

    severity_rows = (
        await session.execute(
            select(InspectionIssue.severity, func.count(InspectionIssue.id))
            .where(InspectionIssue.status.in_(active_statuses))
            .group_by(InspectionIssue.severity)
        )
    ).all()
    severity_counts = {row[0].value: row[1] for row in severity_rows}

    recent_runs = (
        await session.scalars(
            select(InspectionRun)
            .options(selectinload(InspectionRun.template))
            .order_by(InspectionRun.id.desc())
            .limit(6)
        )
    ).all()

    severity_order = case(
        (InspectionIssue.severity == RuleSeverity.CRITICAL, 0),
        (InspectionIssue.severity == RuleSeverity.WARNING, 1),
        else_=2,
    )
    top_issues = (
        await session.scalars(
            select(InspectionIssue)
            .where(InspectionIssue.status.in_(active_statuses))
            .order_by(severity_order, InspectionIssue.last_seen_at.desc())
            .limit(6)
        )
    ).all()

    trend_start = now - timedelta(days=6)
    trend_rows = (
        await session.execute(
            select(InspectionRun.created_at, InspectionRun.status).where(
                InspectionRun.created_at >= trend_start
            )
        )
    ).all()
    trend_map: dict[str, Counter] = defaultdict(Counter)
    for created_at, status in trend_rows:
        local_day = (
            created_at.replace(tzinfo=ZoneInfo("UTC"))
            .astimezone(shanghai)
            .date()
            .isoformat()
        )
        trend_map[local_day][status.value] += 1
    run_trend = []
    for days_ago in range(6, -1, -1):
        date_key = (local_now.date() - timedelta(days=days_ago)).isoformat()
        counts = trend_map[date_key]
        run_trend.append(
            TrendItem(
                date=date_key,
                success=counts["success"],
                warning=counts["warning"],
                critical=counts["critical"],
                failed=counts["failed"] + counts["partial"],
            )
        )

    latest_run_id = await session.scalar(
        select(InspectionRun.id).order_by(InspectionRun.id.desc()).limit(1)
    )
    components: list[ComponentHealth] = []
    if latest_run_id:
        component_rows = (
            await session.execute(
                select(InspectionResult.status, InspectionRule.category)
                .join(InspectionRule, InspectionResult.rule_id == InspectionRule.id)
                .where(InspectionResult.run_id == latest_run_id)
            )
        ).all()
        grouped: dict[str, list[ResultStatus]] = defaultdict(list)
        for result_status, category in component_rows:
            grouped[category].append(result_status)
        for category, statuses in sorted(grouped.items()):
            if ResultStatus.CRITICAL in statuses:
                status_text = "critical"
            elif ResultStatus.WARNING in statuses:
                status_text = "warning"
            elif ResultStatus.ERROR in statuses:
                status_text = "unknown"
            else:
                status_text = "healthy"
            components.append(
                ComponentHealth(
                    name=category,
                    scope="最新巡检",
                    status=status_text,
                    active_alerts=sum(
                        item in {ResultStatus.WARNING, ResultStatus.CRITICAL}
                        for item in statuses
                    ),
                    critical_rule_count=statuses.count(ResultStatus.CRITICAL),
                )
            )

    integration_status = await get_integration_statuses(session)
    configured_integrations = [
        item for item in integration_status if item.enabled and item.configured
    ]
    integration_unreachable = any(
        item.enabled and item.configured and not item.reachable
        for item in integration_status
    )

    risk_rows = (
        await session.scalars(
            select(InspectionRun.risk_score)
            .where(InspectionRun.created_at >= now - timedelta(hours=24))
            .order_by(InspectionRun.id.desc())
            .limit(10)
        )
    ).all()
    risk_score = max(risk_rows, default=0)

    if critical_issues or (active_issues and severity_counts.get("critical")):
        overall_status = "critical"
    elif active_issues or integration_unreachable or not configured_integrations:
        overall_status = "warning"
    else:
        overall_status = "healthy"

    return DashboardOut(
        generated_at=now,
        overall_status=overall_status,
        risk_score=risk_score,
        active_issues=active_issues or 0,
        critical_issues=critical_issues or 0,
        today_runs=today_runs or 0,
        failed_runs_24h=failed_runs or 0,
        schedule_enabled=schedule_enabled or 0,
        integration_status=integration_status,
        issue_severity=[
            CountItem(key="critical", count=severity_counts.get("critical", 0)),
            CountItem(key="warning", count=severity_counts.get("warning", 0)),
            CountItem(key="info", count=severity_counts.get("info", 0)),
        ],
        recent_runs=[RunOut.model_validate(item) for item in recent_runs],
        top_issues=[IssueOut.model_validate(item) for item in top_issues],
        run_trend=run_trend,
        components=components,
    )

