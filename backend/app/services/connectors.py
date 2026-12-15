import base64
import hashlib
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.models.entities import (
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


async def query_prometheus(
    rule: InspectionRule, config: IntegrationConfig | None
) -> ConnectorValue:
    if settings.integration_mock_mode:
        return ConnectorValue(
            value=0.0,
            raw_data={"mock": True, "query": rule.query},
            message="Mock 模式：模拟 Prometheus 指标返回 0",
        )
    connection = _validate_query_config(config)
    headers, auth = _auth_options(connection)
    async with httpx.AsyncClient(
        timeout=connection.timeout_seconds,
        headers=headers,
        auth=auth,
        verify=connection.verify_tls,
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
    values: list[float] = []
    if result_type == "scalar":
        values = [float(data["result"][1])]
    elif result_type == "vector":
        values = [float(item["value"][1]) for item in data.get("result", [])]
    else:
        raise ConnectorError(f"不支持的 Prometheus 返回类型: {result_type}")

    value = _aggregate(values, rule.aggregation)
    return ConnectorValue(
        value=value,
        raw_data={"result_type": result_type, "sample_count": len(values)},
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
    ) as client:
        response = await client.get(
            _url(connection.base_url, "/api/v2/alerts"), params=params
        )
        response.raise_for_status()
        alerts = response.json()

    matched = [item for item in alerts if _alert_matches(item, labels)]
    return ConnectorValue(
        value=float(len(matched)),
        raw_data={"matched_alert_count": len(matched), "labels": labels},
        message=f"Alertmanager 当前匹配到 {len(matched)} 条活跃告警",
    )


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
        "size": 0,
        "track_total_hits": True,
        "query": query_body,
    }
    headers, auth = _auth_options(connection)
    async with httpx.AsyncClient(
        timeout=connection.timeout_seconds,
        headers=headers,
        auth=auth,
        verify=connection.verify_tls,
    ) as client:
        response = await client.post(
            _url(connection.base_url, f"/{index}/_search"), json=request_body
        )
        response.raise_for_status()
        payload = response.json()

    total = payload.get("hits", {}).get("total", 0)
    count = total.get("value", 0) if isinstance(total, dict) else int(total)
    return ConnectorValue(
        value=float(count),
        raw_data={"index": index, "hit_count": count},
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
