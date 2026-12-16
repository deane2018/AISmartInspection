import base64
import hashlib
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import settings
from app.models.entities import (
    ComparisonOperator,
    DataSource,
    InspectionRule,
    IntegrationAuthType,
    IntegrationConfig,
)


class ConnectorError(RuntimeError):
    pass


@dataclass(slots=True)
class ConnectorValue:
    value: float
    raw_data: dict[str, Any]
    message: str


@dataclass(slots=True)
class ConnectorResource:
    name: str
    labels: dict[str, str]
    actual_value: str
    triggered: bool


def _resource_data(resources: list[ConnectorResource]) -> list[dict[str, Any]]:
    return [
        {
            "name": resource.name,
            "labels": resource.labels,
            "actual_value": resource.actual_value,
            "triggered": resource.triggered,
        }
        for resource in resources
    ]


def _safe_labels(labels: dict[str, Any]) -> dict[str, str]:
    return {
        str(key): str(value)[:300]
        for key, value in labels.items()
        if value is not None
    }


def _prometheus_resource_name(labels: dict[str, str], fallback: str) -> str:
    preferred = ("instance", "pod", "service", "node", "job", "name")
    parts = [labels[key] for key in preferred if labels.get(key)]
    return " / ".join(parts[:2]) if parts else fallback


def _url(base: str, path: str) -> str:
    return f"{base.rstrip('/')}/{path.lstrip('/')}"


def _decrypt_credential(config: IntegrationConfig) -> str:
    if not config.credential_ciphertext:
        return ""
    try:
        return decrypt_secret(config.credential_ciphertext)
    except Exception as exc:
        raise ConnectorError(
            "凭据无法解密，请重新保存数据源凭据；若更换过加密密钥，需要重新录入"
        ) from exc


def _auth_options(
    config: IntegrationConfig,
) -> tuple[dict[str, str], tuple[str, str] | None]:
    headers: dict[str, str] = {}
    auth: tuple[str, str] | None = None
    if config.auth_type == IntegrationAuthType.NONE:
        return headers, auth
    credential = _decrypt_credential(config)
    if not credential:
        raise ConnectorError("认证凭据未配置")
    if config.auth_type == IntegrationAuthType.BEARER:
        headers["Authorization"] = f"Bearer {credential}"
    elif config.auth_type == IntegrationAuthType.API_KEY:
        headers["Authorization"] = f"ApiKey {credential}"
    elif config.auth_type == IntegrationAuthType.BASIC:
        if not config.username:
            raise ConnectorError("Basic 认证用户名未配置")
        auth = (config.username, credential)
    else:
        raise ConnectorError(f"不支持的认证方式: {config.auth_type.value}")
    return headers, auth


def _validate_query_config(config: IntegrationConfig | None) -> IntegrationConfig:
    if config is None:
        raise ConnectorError("数据源未配置")
    if not config.enabled:
        raise ConnectorError("数据源已停用")
    if not config.base_url:
        raise ConnectorError("数据源地址未配置")
    return config


def _aggregate(values: list[float], aggregation: str) -> float:
    if not values:
        raise ConnectorError("查询成功，但当前时间窗口内没有数据")
    if aggregation == "min":
        return min(values)
    if aggregation == "avg":
        return sum(values) / len(values)
    if aggregation == "sum":
        return sum(values)
    if aggregation == "count":
        return float(len(values))
    return max(values)


def _sample_triggered(
    value: float, operator: ComparisonOperator, threshold: float
) -> bool:
    return {
        ComparisonOperator.GT: value > threshold,
        ComparisonOperator.GTE: value >= threshold,
        ComparisonOperator.LT: value < threshold,
        ComparisonOperator.LTE: value <= threshold,
        ComparisonOperator.EQ: value == threshold,
        ComparisonOperator.NE: value != threshold,
    }[operator]


async def query_prometheus(
    rule: InspectionRule, config: IntegrationConfig | None
) -> ConnectorValue:
    if settings.integration_mock_mode:
        mock_value = 1.0 if rule.query.strip() == "kafka_brokers" else 0.0
        return ConnectorValue(
            value=mock_value,
            raw_data={"mock": True, "query": rule.query},
            message=f"Mock 模式：模拟 Prometheus 指标返回 {mock_value:g}",
        )
    connection = _validate_query_config(config)
    headers, auth = _auth_options(connection)
    async with httpx.AsyncClient(
        timeout=connection.timeout_seconds,
        headers=headers,
        auth=auth,
        verify=connection.verify_tls,
        trust_env=settings.integration_trust_env,
    ) as client:
        response = await client.get(
            _url(connection.base_url, "/api/v1/query"), params={"query": rule.query}
        )
        response.raise_for_status()
        payload = response.json()
    if payload.get("status") != "success":
        raise ConnectorError(f"Prometheus 查询失败: {payload.get('error', 'unknown error')}")

    data = payload.get("data", {})
    result_type = data.get("resultType")
    resources: list[ConnectorResource] = []
    if result_type == "scalar":
        scalar_value = float(data["result"][1])
        resources = [
            ConnectorResource(
                name="全局查询结果",
                labels={},
                actual_value=f"{scalar_value:g}",
                triggered=_sample_triggered(
                    scalar_value,
                    rule.comparison_operator,
                    float(rule.threshold or 0),
                ),
            )
        ]
    elif result_type == "vector":
        for index, item in enumerate(data.get("result", [])):
            labels = _safe_labels(item.get("metric", {}))
            sample_value = float(item["value"][1])
            resources.append(
                ConnectorResource(
                    name=_prometheus_resource_name(labels, f"时间序列 {index + 1}"),
                    labels=labels,
                    actual_value=f"{sample_value:g}",
                    triggered=_sample_triggered(
                        sample_value,
                        rule.comparison_operator,
                        float(rule.threshold or 0),
                    ),
                )
            )
    else:
        raise ConnectorError(f"不支持的 Prometheus 返回类型: {result_type}")

    values = [float(resource.actual_value) for resource in resources]
    value = _aggregate(values, rule.aggregation)
    reverse = rule.comparison_operator.value not in {"lt", "lte"}
    resources.sort(
        key=lambda resource: (
            not resource.triggered,
            -float(resource.actual_value)
            if reverse
            else float(resource.actual_value),
        )
    )
    resources = resources[:50]
    return ConnectorValue(
        value=value,
        raw_data={
            "result_type": result_type,
            "sample_count": len(values),
            "resources": _resource_data(resources),
            "resources_truncated": len(values) > len(resources),
        },
        message=f"Prometheus 查询返回 {len(values)} 个样本，聚合值为 {value:g}",
    )


def _alert_matches(alert: dict[str, Any], labels: dict[str, str]) -> bool:
    alert_labels = alert.get("labels", {})
    return all(str(alert_labels.get(key)) == str(value) for key, value in labels.items())


async def query_alertmanager(
    rule: InspectionRule, config: IntegrationConfig | None
) -> ConnectorValue:
    if settings.integration_mock_mode:
        return ConnectorValue(
            value=0.0,
            raw_data={"mock": True, "query": rule.query},
            message="Mock 模式：模拟无活跃告警",
        )
    connection = _validate_query_config(config)
    try:
        query_config = json.loads(rule.query)
    except json.JSONDecodeError as exc:
        raise ConnectorError("Alertmanager 查询必须是 JSON 对象") from exc
    if not isinstance(query_config, dict):
        raise ConnectorError("Alertmanager 查询必须是 JSON 对象")
    labels = query_config.get("labels", {})
    if not isinstance(labels, dict):
        raise ConnectorError("Alertmanager 查询 labels 必须是对象")

    headers, auth = _auth_options(connection)
    params = {"active": "true", "silenced": "false", "inhibited": "false"}
    async with httpx.AsyncClient(
        timeout=connection.timeout_seconds,
        headers=headers,
        auth=auth,
        verify=connection.verify_tls,
        trust_env=settings.integration_trust_env,
    ) as client:
        response = await client.get(
            _url(connection.base_url, "/api/v2/alerts"), params=params
        )
        response.raise_for_status()
        alerts = response.json()

    matched = [item for item in alerts if _alert_matches(item, labels)]
    resources = []
    for index, alert in enumerate(matched[:50]):
        alert_labels = _safe_labels(alert.get("labels", {}))
        alert_name = alert_labels.get("alertname") or f"活跃告警 {index + 1}"
        resources.append(
            ConnectorResource(
                name=_prometheus_resource_name(alert_labels, alert_name),
                labels=alert_labels,
                actual_value="1",
                triggered=True,
            )
        )
    return ConnectorValue(
        value=float(len(matched)),
        raw_data={
            "matched_alert_count": len(matched),
            "labels": labels,
            "resources": _resource_data(resources),
            "resources_truncated": len(matched) > len(resources),
        },
        message=f"Alertmanager 当前匹配到 {len(matched)} 条活跃告警",
    )


async def fetch_alertmanager_alerts(
    config: IntegrationConfig | None,
) -> list[dict[str, Any]]:
    if settings.integration_mock_mode:
        now = datetime.now(UTC).isoformat()
        return [
            {
                "fingerprint": "mock-order-api-critical",
                "labels": {
                    "alertname": "HighErrorRate",
                    "severity": "critical",
                    "service": "order-api",
                    "namespace": "production",
                },
                "annotations": {
                    "summary": "订单服务错误率超过阈值",
                    "description": "订单服务最近 5 分钟错误率达到 8.6%",
                },
                "startsAt": now,
                "endsAt": "0001-01-01T00:00:00Z",
                "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
                "receiver": "default",
            },
            {
                "fingerprint": "mock-node-disk-warning",
                "labels": {
                    "alertname": "NodeDiskSpaceHigh",
                    "severity": "warning",
                    "instance": "node-01",
                },
                "annotations": {
                    "summary": "节点磁盘使用率较高",
                    "description": "node-01 根分区使用率达到 86%",
                },
                "startsAt": now,
                "endsAt": "0001-01-01T00:00:00Z",
                "status": {
                    "state": "active",
                    "silencedBy": ["mock-silence"],
                    "inhibitedBy": [],
                },
                "receiver": "default",
            },
        ]

    connection = _validate_query_config(config)
    headers, auth = _auth_options(connection)
    try:
        async with httpx.AsyncClient(
            timeout=connection.timeout_seconds,
            headers=headers,
            auth=auth,
            verify=connection.verify_tls,
            trust_env=settings.integration_trust_env,
        ) as client:
            response = await client.get(
                _url(connection.base_url, "/api/v2/alerts"),
                params={
                    "active": "true",
                    "silenced": "true",
                    "inhibited": "true",
                },
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        raise ConnectorError(
            f"Alertmanager 返回 HTTP {exc.response.status_code}"
        ) from exc
    except httpx.TimeoutException as exc:
        raise ConnectorError("Alertmanager 请求超时") from exc
    except httpx.HTTPError as exc:
        raise ConnectorError(
            f"Alertmanager 网络请求失败: {type(exc).__name__}"
        ) from exc
    if not isinstance(payload, list):
        raise ConnectorError("Alertmanager 返回格式不正确")
    return payload


async def query_elasticsearch(
    rule: InspectionRule, config: IntegrationConfig | None
) -> ConnectorValue:
    if settings.integration_mock_mode:
        return ConnectorValue(
            value=0.0,
            raw_data={"mock": True, "query": rule.query},
            message="Mock 模式：模拟无匹配错误日志",
        )
    connection = _validate_query_config(config)
    try:
        query_config = json.loads(rule.query)
    except json.JSONDecodeError as exc:
        raise ConnectorError("Elasticsearch 查询必须是 JSON 对象") from exc
    if not isinstance(query_config, dict):
        raise ConnectorError("Elasticsearch 查询必须是 JSON 对象")

    index = str(query_config.get("index", "logs-*"))
    if not re.fullmatch(r"[a-zA-Z0-9*_.\-,]+", index):
        raise ConnectorError("Elasticsearch 索引名称包含非法字符")
    query_body = query_config.get(
        "query",
        {
            "bool": {
                "filter": [
                    {
                        "range": {
                            "@timestamp": {
                                "gte": f"now-{rule.evaluation_window_seconds}s"
                            }
                        }
                    }
                ]
            }
        },
    )
    request_body = {
        "size": 20,
        "_source": [
            "@timestamp",
            "service.name",
            "kubernetes.pod.name",
            "kubernetes.container.name",
            "host.name",
            "host.hostname",
            "container.name",
            "log.level",
        ],
        "track_total_hits": True,
        "query": query_body,
    }
    headers, auth = _auth_options(connection)
    async with httpx.AsyncClient(
        timeout=connection.timeout_seconds,
        headers=headers,
        auth=auth,
        verify=connection.verify_tls,
        trust_env=settings.integration_trust_env,
    ) as client:
        response = await client.post(
            _url(connection.base_url, f"/{index}/_search"), json=request_body
        )
        response.raise_for_status()
        payload = response.json()

    total = payload.get("hits", {}).get("total", 0)
    count = total.get("value", 0) if isinstance(total, dict) else int(total)
    resources = []
    for index, hit in enumerate(payload.get("hits", {}).get("hits", [])[:20]):
        source = hit.get("_source") or {}
        safe_labels = {
            key: str(value)[:300]
            for key, value in source.items()
            if value not in (None, "", [])
        }
        safe_labels["_index"] = str(hit.get("_index", index))
        safe_labels["_id"] = str(hit.get("_id", ""))
        name = (
            safe_labels.get("service.name")
            or safe_labels.get("kubernetes.pod.name")
            or safe_labels.get("host.name")
            or f"{safe_labels['_index']} / {safe_labels['_id']}"
        )
        resources.append(
            ConnectorResource(
                name=name,
                labels=safe_labels,
                actual_value=str(safe_labels.get("log.level", "命中")),
                triggered=True,
            )
        )
    return ConnectorValue(
        value=float(count),
        raw_data={
            "index": index,
            "hit_count": count,
            "resources": _resource_data(resources),
            "resources_truncated": count > len(resources),
        },
        message=f"Elasticsearch 索引 {index} 命中 {count} 条日志",
    )


async def query_rule(
    rule: InspectionRule,
    configs: dict[DataSource, IntegrationConfig],
) -> ConnectorValue:
    try:
        config = configs.get(rule.data_source)
        if rule.data_source == DataSource.PROMETHEUS:
            return await query_prometheus(rule, config)
        if rule.data_source == DataSource.ALERTMANAGER:
            return await query_alertmanager(rule, config)
        if rule.data_source == DataSource.ELASTICSEARCH:
            return await query_elasticsearch(rule, config)
    except httpx.HTTPStatusError as exc:
        raise ConnectorError(
            f"观测系统返回 HTTP {exc.response.status_code}"
        ) from exc
    except httpx.TimeoutException as exc:
        raise ConnectorError("观测系统请求超时") from exc
    except httpx.HTTPError as exc:
        raise ConnectorError(f"观测系统网络请求失败: {type(exc).__name__}") from exc
    raise ConnectorError(f"不支持的数据源: {rule.data_source}")


def _health_path(source: DataSource) -> str:
    if source == DataSource.ELASTICSEARCH:
        return "/"
    return "/-/healthy"


async def check_integration(
    config: IntegrationConfig, *, force: bool = False
) -> dict[str, Any]:
    configured = bool(config.base_url)
    if not config.enabled and not force:
        return {
            "source": config.source,
            "name": config.name,
            "enabled": False,
            "configured": configured,
            "reachable": False,
            "latency_ms": None,
            "message": "数据源已停用",
        }
    if not configured:
        return {
            "source": config.source,
            "name": config.name,
            "enabled": True,
            "configured": False,
            "reachable": False,
            "latency_ms": None,
            "message": "数据源地址未配置",
        }
    if settings.integration_mock_mode:
        return {
            "source": config.source,
            "name": config.name,
            "enabled": True,
            "configured": True,
            "reachable": True,
            "latency_ms": 1,
            "message": "Mock 模式：连通性测试通过",
        }

    started = time.perf_counter()
    try:
        headers, auth = _auth_options(config)
        async with httpx.AsyncClient(
            timeout=config.timeout_seconds,
            headers=headers,
            auth=auth,
            verify=config.verify_tls,
            trust_env=settings.integration_trust_env,
        ) as client:
            response = await client.get(
                _url(config.base_url, _health_path(config.source))
            )
            response.raise_for_status()
        return {
            "source": config.source,
            "name": config.name,
            "enabled": True,
            "configured": True,
            "reachable": True,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "message": "连接正常",
        }
    except ConnectorError as exc:
        message = str(exc)
    except httpx.HTTPStatusError as exc:
        message = f"认证或接口异常：HTTP {exc.response.status_code}"
    except httpx.TimeoutException:
        message = "连接超时"
    except httpx.ConnectError:
        message = "无法建立连接，请检查地址、端口和网络策略"
    except httpx.HTTPError as exc:
        message = f"连接失败：{type(exc).__name__}"
    except Exception as exc:
        message = f"连接失败：{type(exc).__name__}"
    return {
        "source": config.source,
        "name": config.name,
        "enabled": True,
        "configured": True,
        "reachable": False,
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "message": message,
    }


def encrypt_secret(value: str) -> str:
    from cryptography.fernet import Fernet

    key_source = settings.webhook_encryption_key or settings.jwt_secret
    key = base64.urlsafe_b64encode(hashlib.sha256(key_source.encode()).digest())
    return Fernet(key).encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    from cryptography.fernet import Fernet

    key_source = settings.webhook_encryption_key or settings.jwt_secret
    key = base64.urlsafe_b64encode(hashlib.sha256(key_source.encode()).digest())
    return Fernet(key).decrypt(value.encode()).decode()
