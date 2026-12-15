import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.security import hash_password
from app.models.entities import (
    ComparisonOperator,
    DataSource,
    InspectionRule,
    InspectionTask,
    InspectionTemplate,
    RuleSeverity,
    User,
    UserRole,
)
from app.services.integration_configs import ensure_integration_configs
from app.services.scheduling import next_cron_time

logger = logging.getLogger(__name__)


async def seed_database(session: AsyncSession) -> None:
    await ensure_integration_configs(session)
    if not settings.auto_seed:
        await session.commit()
        return
    admin = await session.scalar(
        select(User).where(User.username == settings.initial_admin_username)
    )
    if admin is None:
        if not settings.initial_admin_password:
            raise RuntimeError(
                "INITIAL_ADMIN_PASSWORD is required when creating the initial administrator"
            )
        admin = User(
            username=settings.initial_admin_username,
            password_hash=hash_password(settings.initial_admin_password),
            display_name=settings.initial_admin_display_name,
            role=UserRole.ADMIN,
            is_active=True,
        )
        session.add(admin)
        await session.flush()
        logger.info("Initial administrator created: %s", admin.username)

    template = await session.scalar(
        select(InspectionTemplate)
        .options(selectinload(InspectionTemplate.rules))
        .where(InspectionTemplate.code == "platform-core")
    )
    if template is None:
        template = InspectionTemplate(
            code="platform-core",
            name="Kubernetes 核心平台巡检",
            description="覆盖节点资源、服务可用性、严重告警和错误日志的基线巡检模板。",
            tags=["k8s", "baseline", "production"],
            enabled=True,
            created_by_id=admin.id,
            rules=[
                InspectionRule(
                    name="节点 CPU 使用率过高",
                    category="主机资源",
                    data_source=DataSource.PROMETHEUS,
                    query=(
                        '100 - (avg by (instance) '
                        '(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)'
                    ),
                    comparison_operator=ComparisonOperator.GT,
                    threshold=Decimal("85"),
                    severity=RuleSeverity.WARNING,
                    weight=15,
                    aggregation="max",
                    description="节点 CPU 使用率超过 85% 将持续影响业务响应。",
                    suggestion="检查高 CPU 工作负载、扩缩容策略与节点负载分布。",
                    sort_order=10,
                ),
                InspectionRule(
                    name="节点内存使用率过高",
                    category="主机资源",
                    data_source=DataSource.PROMETHEUS,
                    query=(
                        "100 * (1 - node_memory_MemAvailable_bytes "
                        "/ node_memory_MemTotal_bytes)"
                    ),
                    comparison_operator=ComparisonOperator.GT,
                    threshold=Decimal("90"),
                    severity=RuleSeverity.CRITICAL,
                    weight=25,
                    aggregation="max",
                    description="节点可用内存不足可能触发 OOMKilled 和 Pod 漂移。",
                    suggestion="检查内存泄漏、资源限制、节点内存压力与扩容需求。",
                    sort_order=20,
                ),
                InspectionRule(
                    name="存在 Down 的采集目标",
                    category="服务可用性",
                    data_source=DataSource.PROMETHEUS,
                    query="sum(up == 0)",
                    comparison_operator=ComparisonOperator.GT,
                    threshold=Decimal("0"),
                    severity=RuleSeverity.CRITICAL,
                    weight=30,
                    aggregation="max",
                    description="Prometheus 采集目标不可用会导致观测盲区。",
                    suggestion="检查目标端口、ServiceMonitor、网络策略和 Pod 状态。",
                    sort_order=30,
                ),
                InspectionRule(
                    name="严重告警未恢复",
                    category="业务告警",
                    data_source=DataSource.ALERTMANAGER,
                    query='{"labels":{"severity":"critical"}}',
                    comparison_operator=ComparisonOperator.GT,
                    threshold=Decimal("0"),
                    severity=RuleSeverity.CRITICAL,
                    weight=30,
                    aggregation="max",
                    description="Alertmanager 中存在未静默、未抑制的严重告警。",
                    suggestion="结合告警详情、日志和链路数据定位根因，并完成告警闭环。",
                    sort_order=40,
                ),
                InspectionRule(
                    name="应用错误日志突增",
                    category="应用日志",
                    data_source=DataSource.ELASTICSEARCH,
                    query=(
                        '{"index":"logs-*","query":{"bool":{"filter":['
                        '{"term":{"log.level":"ERROR"}},'
                        '{"range":{"@timestamp":{"gte":"now-5m"}}}]}}}'
                    ),
                    comparison_operator=ComparisonOperator.GT,
                    threshold=Decimal("20"),
                    severity=RuleSeverity.WARNING,
                    weight=20,
                    aggregation="max",
                    description="最近 5 分钟错误日志数量超过基线，可能存在应用异常。",
                    suggestion="按服务聚合错误码和异常堆栈，关联最近发布与依赖故障。",
                    sort_order=50,
                ),
            ],
        )
        session.add(template)
        await session.flush()
        logger.info("Default inspection template created")

    task = await session.scalar(
        select(InspectionTask).where(InspectionTask.name == "核心平台每 6 小时巡检")
    )
    if task is None:
        task = InspectionTask(
            name="核心平台每 6 小时巡检",
            description="默认巡检计划，可按维护窗口调整。",
            template_id=template.id,
            cron_expression="0 */6 * * *",
            schedule_enabled=True,
            timezone="Asia/Shanghai",
            next_run_at=next_cron_time("0 */6 * * *", "Asia/Shanghai"),
            enabled=True,
            created_by_id=admin.id,
        )
        session.add(task)
    await session.commit()

