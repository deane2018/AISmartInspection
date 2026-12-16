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

PLATFORM_EXTRA_RULES = [
    {
        "name": "节点磁盘使用率过高",
        "category": "Node 主机",
        "data_source": DataSource.PROMETHEUS,
        "query": (
            '100 * (1 - node_filesystem_avail_bytes{mountpoint="/",'
            'fstype!~"tmpfs|overlay"} / node_filesystem_size_bytes{mountpoint="/",'
            'fstype!~"tmpfs|overlay"})'
        ),
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("90"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 25,
        "aggregation": "max",
        "description": "节点根文件系统可用空间低于 10%，可能导致写入失败或服务不可用。",
        "suggestion": "检查磁盘占用目录、容器日志、镜像缓存和卷使用量，清理或扩容节点磁盘。",
        "sort_order": 60,
    },
    {
        "name": "节点 inode 使用率过高",
        "category": "Node 主机",
        "data_source": DataSource.PROMETHEUS,
        "query": (
            "100 * (1 - node_filesystem_files_free{mountpoint=\"/\","
            "fstype!~\"tmpfs|overlay\"} / node_filesystem_files{mountpoint=\"/\","
            "fstype!~\"tmpfs|overlay\"})"
        ),
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("85"),
        "severity": RuleSeverity.WARNING,
        "weight": 15,
        "aggregation": "max",
        "description": "节点文件系统 inode 接近耗尽时会阻止创建新文件。",
        "suggestion": "查找大量小文件和已删除但仍被进程占用的文件，清理或迁移数据。",
        "sort_order": 70,
    },
    {
        "name": "Kubernetes Pod 未就绪",
        "category": "Kubernetes Pod",
        "data_source": DataSource.PROMETHEUS,
        "query": (
            '(kube_pod_status_ready{condition="true"} == bool 0) '
            'and on(namespace,pod) '
            '(kube_pod_status_phase{phase!~"Succeeded|Failed"} == 1)'
        ),
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("0"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 30,
        "aggregation": "max",
        "description": "存在尚未进入 Ready 状态的运行中 Pod。",
        "suggestion": "查看 Pod 描述、容器状态、事件、探针和调度约束，确认无法就绪的原因。",
        "sort_order": 100,
    },
    {
        "name": "Kubernetes Pod 处于 Failed 或 Unknown",
        "category": "Kubernetes Pod",
        "data_source": DataSource.PROMETHEUS,
        "query": 'kube_pod_status_phase{phase=~"Failed|Unknown"} == 1',
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("0"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 30,
        "aggregation": "max",
        "description": "存在 Failed 或 Unknown 状态的 Pod，可能已经无法运行或失去状态上报。",
        "suggestion": "结合 Pod 事件、容器退出码和节点状态定位原因，并确认控制器是否完成重建。",
        "sort_order": 110,
    },
    {
        "name": "Kubernetes 容器频繁重启",
        "category": "Kubernetes Pod",
        "data_source": DataSource.PROMETHEUS,
        "query": "increase(kube_pod_container_status_restarts_total[15m])",
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("3"),
        "severity": RuleSeverity.WARNING,
        "weight": 20,
        "aggregation": "max",
        "description": "容器在 15 分钟内重启超过 3 次，可能影响服务稳定性。",
        "suggestion": "检查终止原因、OOMKilled、启动探针、依赖连接和最近配置变更。",
        "sort_order": 120,
    },
    {
        "name": "MySQL 实例不可用",
        "category": "数据中间件",
        "data_source": DataSource.PROMETHEUS,
        "query": "mysql_up == bool 0",
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("0"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 30,
        "aggregation": "max",
        "description": "MySQL Exporter 报告一个或多个 MySQL 实例不可采集。",
        "suggestion": "检查 MySQL 实例进程、连接数、账号权限、网络和 Exporter 日志。",
        "sort_order": 300,
    },
    {
        "name": "Redis 实例不可用",
        "category": "数据中间件",
        "data_source": DataSource.PROMETHEUS,
        "query": "redis_up == bool 0",
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("0"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 30,
        "aggregation": "max",
        "description": "Redis Exporter 报告一个或多个 Redis 实例不可用。",
        "suggestion": "检查 Redis 主从状态、内存上限、认证配置、网络和 Exporter 日志。",
        "sort_order": 310,
    },
    {
        "name": "Kafka Broker 数量异常",
        "category": "数据中间件",
        "data_source": DataSource.PROMETHEUS,
        "query": "kafka_brokers",
        "comparison_operator": ComparisonOperator.LT,
        "threshold": Decimal("1"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 35,
        "aggregation": "max",
        "description": "Kafka Exporter 未发现可用 Broker，集群可能不可用。",
        "suggestion": "检查 Broker 进程、集群注册状态、网络连通性和 Kafka Exporter 配置。",
        "sort_order": 320,
    },
    {
        "name": "Kafka 分区副本不足",
        "category": "数据中间件",
        "data_source": DataSource.PROMETHEUS,
        "query": "kafka_topic_partition_under_replicated_partition",
        "comparison_operator": ComparisonOperator.GT,
        "threshold": Decimal("0"),
        "severity": RuleSeverity.CRITICAL,
        "weight": 25,
        "aggregation": "max",
        "description": "Kafka 存在副本数不足的分区，数据可用性和写入可靠性下降。",
        "suggestion": "检查离线 Broker、ISR 收缩原因、Controller 状态和副本恢复进度。",
        "sort_order": 330,
    },
]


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
            name="核心平台综合巡检",
            description=(
                "覆盖 Node 主机、Kubernetes Pod、数据中间件、服务可用性、"
                "严重告警和错误日志的综合基线巡检模板。"
            ),
            tags=["k8s", "baseline", "production"],
            enabled=True,
            created_by_id=admin.id,
            rules=[
                InspectionRule(
                    name="节点 CPU 使用率过高",
                    category="Node 主机",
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
                    category="Node 主机",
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
                    query="up == bool 0",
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
    elif template.name == "Kubernetes 核心平台巡检":
        template.name = "核心平台综合巡检"
        template.description = (
            "覆盖 Node 主机、Kubernetes Pod、数据中间件、服务可用性、"
            "严重告警和错误日志的综合基线巡检模板。"
        )

    existing_rule_names = {rule.name for rule in template.rules}
    for definition in PLATFORM_EXTRA_RULES:
        if definition["name"] in existing_rule_names:
            continue
        session.add(InspectionRule(template_id=template.id, **definition))
    await session.flush()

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

