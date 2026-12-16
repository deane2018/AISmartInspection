from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.db.session import mysql_connect_args
from app.models.entities import (
    ComparisonOperator,
    DataSource,
    InspectionResult,
    InspectionRule,
    IntegrationAuthType,
    IntegrationConfig,
    NotificationChannel,
    NotificationType,
    ResultStatus,
)
from app.schemas.inspection import ResultOut
from app.services.connectors import (
    check_integration,
    encrypt_secret,
    query_elasticsearch,
    query_prometheus,
)
from app.services.inspection_engine import comparison_matches
from app.services.notifications import _markdown_message, send_test_message
from app.services.scheduling import next_cron_time, validate_cron


def test_comparison_operators() -> None:
    assert comparison_matches(91, ComparisonOperator.GT, 90)
    assert not comparison_matches(90, ComparisonOperator.GT, 90)
    assert comparison_matches(90, ComparisonOperator.GTE, 90)
    assert comparison_matches(0, ComparisonOperator.EQ, 0)


def test_mysql_connections_force_utc_session_timezone() -> None:
    assert mysql_connect_args(
        "mysql+aiomysql://user:password@localhost:3306/inspection"
    ) == {"init_command": "SET time_zone = '+00:00'"}
    assert mysql_connect_args("sqlite+aiosqlite:///./inspection.db") == {}


def test_cron_validation() -> None:
    validate_cron("0 */6 * * *", "Asia/Shanghai")
    next_run = next_cron_time("0 */6 * * *", "Asia/Shanghai")
    assert next_run.minute == 0
    local_hour = next_run.replace(tzinfo=ZoneInfo("UTC")).astimezone(
        ZoneInfo("Asia/Shanghai")
    ).hour
    assert local_hour % 6 == 0


def test_production_rejects_placeholder_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret="REPLACE_WITH_AT_LEAST_32_RANDOM_CHARACTERS",
            webhook_encryption_key="REPLACE_WITH_AN_INDEPENDENT_RANDOM_SECRET",
            initial_admin_password="REPLACE_WITH_STRONG_INITIAL_PASSWORD",
        )


def test_result_schema_exposes_resource_values() -> None:
    result = InspectionResult(
        id=1,
        rule_name="CPU high",
        data_source=DataSource.PROMETHEUS,
        status=ResultStatus.WARNING,
        actual_value="91.5",
        expected_value="max(prometheus) > 80",
        message="triggered",
        duration_ms=12,
        raw_data={
            "resources": [
                {
                    "name": "node-a",
                    "labels": {"instance": "node-a"},
                    "actual_value": "91.5",
                }
            ]
        },
    )

    output = ResultOut.model_validate(result)

    assert output.resource_values[0].name == "node-a"
    assert output.resource_values[0].actual_value == "91.5"


def test_inspection_markdown_is_scannable_and_lists_abnormal_rules() -> None:
    run = SimpleNamespace(
        status=type("Status", (), {"value": "critical"})(),
        run_no="INS-20261216021050-9F35C4",
        template=SimpleNamespace(name="核心平台综合巡检"),
        risk_score=17,
        critical_rules=2,
        warning_rules=0,
        error_rules=5,
        passed_rules=7,
        total_rules=14,
        summary="共 14 项检查，通过 7 项，风险 0 项，严重 2 项，执行失败 5 项",
        results=[
            SimpleNamespace(status=ResultStatus.CRITICAL, rule_name="节点内存使用率过高"),
            SimpleNamespace(status=ResultStatus.ERROR, rule_name="MySQL 实例不可用"),
            SimpleNamespace(status=ResultStatus.WARNING, rule_name="节点磁盘使用率过高"),
        ],
    )

    message = _markdown_message(run, "http://localhost:5173/runs/10")

    assert message.startswith("### 运维巡检严重通知")
    assert "\n\n**巡检编号**\n\n`INS-20261216021050-9F35C4`" in message
    assert "- 严重：**2**" in message
    assert "- 执行失败：**5**" in message
    assert "\n\n**异常规则**\n\n- **严重** 节点内存使用率过高" in message
    assert "\n\n**巡检结论**\n\n共 14 项检查" in message
    assert message.endswith("[查看巡检详情](http://localhost:5173/runs/10)")


async def test_integration_checks_bypass_system_proxy(monkeypatch) -> None:
    captured = {}

    class DummyResponse:
        def raise_for_status(self) -> None:
            return None

    class DummyClient:
        def __init__(self, *args, **kwargs) -> None:
            captured["trust_env"] = kwargs.get("trust_env", True)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def get(self, *args, **kwargs):
            return DummyResponse()

    monkeypatch.setattr(settings, "integration_mock_mode", False)
    monkeypatch.setattr("app.services.connectors.httpx.AsyncClient", DummyClient)
    config = IntegrationConfig(
        source=DataSource.PROMETHEUS,
        name="Prometheus",
        base_url="http://127.0.0.1:9090",
        enabled=True,
        auth_type=IntegrationAuthType.NONE,
        verify_tls=True,
        timeout_seconds=8,
    )
    result = await check_integration(config, force=True)

    assert result["reachable"] is True
    assert captured["trust_env"] is False


async def test_dingtalk_message_contains_configured_keyword(monkeypatch) -> None:
    captured = {}

    class DummyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {"errcode": 0, "errmsg": "ok"}

    class DummyClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def post(self, *args, **kwargs):
            captured["json"] = kwargs["json"]
            return DummyResponse()

    monkeypatch.setattr(
        "app.services.notifications.httpx.AsyncClient", DummyClient
    )
    channel = NotificationChannel(
        name="DingTalk",
        type=NotificationType.DINGTALK,
        webhook_ciphertext=encrypt_secret("https://oapi.dingtalk.com/robot/send"),
        enabled=True,
        notify_on_warning=False,
        notify_on_critical=True,
        notify_on_failed=True,
        dingtalk_keyword="巡检通知",
    )

    await send_test_message(channel)

    assert "巡检通知" in captured["json"]["markdown"]["title"]
    assert "巡检通知" in captured["json"]["markdown"]["text"]


async def test_prometheus_keeps_resource_labels_and_values(monkeypatch) -> None:
    class DummyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {
                "status": "success",
                "data": {
                    "resultType": "vector",
                    "result": [
                        {
                            "metric": {"instance": "node-a", "job": "node"},
                            "value": [1, "91.5"],
                        },
                        {
                            "metric": {"instance": "node-b", "job": "node"},
                            "value": [1, "42"],
                        },
                    ],
                },
            }

    class DummyClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def get(self, *args, **kwargs):
            return DummyResponse()

    monkeypatch.setattr(settings, "integration_mock_mode", False)
    monkeypatch.setattr("app.services.connectors.httpx.AsyncClient", DummyClient)
    rule = InspectionRule(
        name="CPU high",
        data_source=DataSource.PROMETHEUS,
        query="node_cpu_usage",
        comparison_operator=ComparisonOperator.GT,
        threshold=80,
        aggregation="max",
    )
    config = IntegrationConfig(
        source=DataSource.PROMETHEUS,
        name="Prometheus",
        base_url="http://127.0.0.1:9090",
        enabled=True,
        auth_type=IntegrationAuthType.NONE,
        verify_tls=True,
        timeout_seconds=8,
    )

    result = await query_prometheus(rule, config)

    resources = result.raw_data["resources"]
    assert resources[0]["name"] == "node-a / node"
    assert resources[0]["actual_value"] == "91.5"
    assert resources[1]["actual_value"] == "42"


async def test_elasticsearch_returns_resource_metadata(monkeypatch) -> None:
    captured = {}

    class DummyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {
                "hits": {
                    "total": {"value": 45},
                    "hits": [
                        {
                            "_index": "logs-2026",
                            "_id": "abc",
                            "_source": {
                                "service.name": "orders-api",
                                "kubernetes.pod.name": "orders-7d9f",
                                "log.level": "ERROR",
                                "@timestamp": "2026-12-15T02:00:00Z",
                            },
                        }
                    ],
                }
            }

    class DummyClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def post(self, *args, **kwargs):
            captured["json"] = kwargs["json"]
            return DummyResponse()

    monkeypatch.setattr(settings, "integration_mock_mode", False)
    monkeypatch.setattr("app.services.connectors.httpx.AsyncClient", DummyClient)
    rule = InspectionRule(
        name="Error logs",
        data_source=DataSource.ELASTICSEARCH,
        query='{"index":"logs-*"}',
        aggregation="max",
    )
    config = IntegrationConfig(
        source=DataSource.ELASTICSEARCH,
        name="Elasticsearch",
        base_url="http://127.0.0.1:9200",
        enabled=True,
        auth_type=IntegrationAuthType.NONE,
        verify_tls=True,
        timeout_seconds=8,
    )

    result = await query_elasticsearch(rule, config)

    assert captured["json"]["size"] == 20
    assert "message" not in captured["json"]["_source"]
    resource = result.raw_data["resources"][0]
    assert resource["name"] == "orders-api"
    assert resource["actual_value"] == "ERROR"
    assert resource["labels"]["kubernetes.pod.name"] == "orders-7d9f"
