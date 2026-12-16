import asyncio

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.cli import reset_password
from app.db.session import SessionLocal
from app.services.inspection_engine import execute_inspection_run
from app.services.worker_runner import claim_run


def test_login_and_dashboard(client: TestClient, admin_headers: dict[str, str]) -> None:
    me = client.get("/api/v1/auth/me", headers=admin_headers)
    assert me.status_code == 200
    assert me.json()["role"] == "admin"

    dashboard = client.get("/api/v1/dashboard", headers=admin_headers)
    assert dashboard.status_code == 200
    assert len(dashboard.json()["integration_status"]) == 3


def test_dashboard_uses_integration_snapshot_without_live_checks(
    client: TestClient,
    admin_headers: dict[str, str],
    monkeypatch,
) -> None:
    async def fail_if_called(*args, **kwargs):
        raise AssertionError("dashboard must not run live integration checks")

    monkeypatch.setattr(
        "app.services.integration_health.check_integration", fail_if_called
    )
    response = client.get("/api/v1/dashboard", headers=admin_headers)

    assert response.status_code == 200
    assert all(
        "tested_at" in item for item in response.json()["integration_status"]
    )


def test_database_enums_use_api_values() -> None:
    async def read_values() -> tuple[str, str]:
        async with SessionLocal() as session:
            role = await session.scalar(text("SELECT role FROM sys_user LIMIT 1"))
            source = await session.scalar(
                text("SELECT data_source FROM inspection_rule LIMIT 1")
            )
            return str(role), str(source)

    role, source = asyncio.run(read_values())
    assert role in {"admin", "operator", "viewer"}
    assert source in {"prometheus", "alertmanager", "elasticsearch"}


def test_admin_users_and_audits(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    users = client.get("/api/v1/users", headers=admin_headers)
    audits = client.get("/api/v1/audits", headers=admin_headers)

    assert users.status_code == 200
    assert audits.status_code == 200
    assert audits.json()["total"] >= 1


def test_integration_config_update_and_connectivity_test(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    configs = client.get("/api/v1/integrations/configs", headers=admin_headers)
    assert configs.status_code == 200
    assert len(configs.json()) == 3

    invalid = client.put(
        "/api/v1/integrations/configs/prometheus",
        headers=admin_headers,
        json={
            "base_url": "http://prometheus.example:9090",
            "enabled": True,
            "auth_type": "basic",
            "username": "invalid",
            "credential": "not-allowed",
            "verify_tls": True,
            "timeout_seconds": 8,
        },
    )
    assert invalid.status_code == 422

    updated = client.put(
        "/api/v1/integrations/configs/prometheus",
        headers=admin_headers,
        json={
            "base_url": "http://prometheus.example:9090",
            "enabled": True,
            "auth_type": "bearer",
            "credential": "test-token",
            "verify_tls": True,
            "timeout_seconds": 8,
        },
    )
    assert updated.status_code == 200
    saved = updated.json()
    assert saved["credential_configured"] is True
    assert "credential" not in saved
    assert "test-token" not in str(saved)

    tested = client.post(
        "/api/v1/integrations/configs/prometheus/test",
        headers=admin_headers,
    )
    assert tested.status_code == 200
    assert tested.json()["reachable"] is True

    statuses = client.get("/api/v1/integrations/status", headers=admin_headers)
    assert statuses.status_code == 200
    prometheus = next(
        item for item in statuses.json() if item["source"] == "prometheus"
    )
    assert prometheus["enabled"] is True
    assert prometheus["reachable"] is True


def test_dingtalk_channel_keyword_configuration(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    created = client.post(
        "/api/v1/integrations/channels",
        headers=admin_headers,
        json={
            "name": "DingTalk keyword test",
            "type": "dingtalk",
            "webhook_url": "https://oapi.dingtalk.com/robot/send?access_token=test",
            "dingtalk_keyword": "巡检通知",
            "enabled": True,
            "notify_on_warning": False,
            "notify_on_critical": True,
            "notify_on_failed": True,
        },
    )
    assert created.status_code == 201
    channel = created.json()
    assert channel["dingtalk_keyword"] == "巡检通知"

    updated = client.patch(
        f"/api/v1/integrations/channels/{channel['id']}",
        headers=admin_headers,
        json={"dingtalk_keyword": "运维巡检"},
    )
    assert updated.status_code == 200
    assert updated.json()["dingtalk_keyword"] == "运维巡检"


def test_alertmanager_sync_and_triage(
    client: TestClient,
    admin_headers: dict[str, str],
    monkeypatch,
) -> None:
    configured = client.put(
        "/api/v1/integrations/configs/alertmanager",
        headers=admin_headers,
        json={
            "base_url": "http://alertmanager.example:9093",
            "enabled": True,
            "auth_type": "none",
            "username": None,
            "verify_tls": True,
            "timeout_seconds": 8,
        },
    )
    assert configured.status_code == 200

    synced = client.post("/api/v1/alerts/sync", headers=admin_headers)
    assert synced.status_code == 200
    assert synced.json()["fetched"] == 2
    assert synced.json()["created"] == 2

    alerts = client.get("/api/v1/alerts", headers=admin_headers)
    assert alerts.status_code == 200
    payload = alerts.json()
    assert payload["total"] == 2
    assert payload["summary"]["p1_count"] == 1
    assert payload["summary"]["suppressed_count"] == 1
    first = payload["items"][0]
    assert first["priority"] == "P1"
    assert first["category"] == "应用服务"

    triaged = client.patch(
        f"/api/v1/alerts/{first['id']}",
        headers=admin_headers,
        json={"triage_status": "confirmed", "note": "已确认影响订单查询"},
    )
    assert triaged.status_code == 200
    assert triaged.json()["triage_status"] == "confirmed"

    resynced = client.post("/api/v1/alerts/sync", headers=admin_headers)
    assert resynced.status_code == 200
    assert resynced.json()["updated"] == 2
    refreshed = client.get("/api/v1/alerts", headers=admin_headers).json()
    confirmed = next(item for item in refreshed["items"] if item["id"] == first["id"])
    assert confirmed["triage_status"] == "confirmed"
    assert confirmed["triage_note"] == "已确认影响订单查询"

    async def no_alerts(config):
        return []

    monkeypatch.setattr(
        "app.services.alert_triage.fetch_alertmanager_alerts", no_alerts
    )
    resolved = client.post("/api/v1/alerts/sync", headers=admin_headers)
    assert resolved.status_code == 200
    assert resolved.json()["resolved"] == 2

    async def returning_alert(config):
        return [
            {
                "fingerprint": first["fingerprint"],
                "labels": first["labels"],
                "annotations": first["annotations"],
                "startsAt": first["starts_at"],
                "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
            }
        ]

    monkeypatch.setattr(
        "app.services.alert_triage.fetch_alertmanager_alerts", returning_alert
    )
    reactivated = client.post("/api/v1/alerts/sync", headers=admin_headers)
    assert reactivated.status_code == 200
    assert reactivated.json()["created"] == 0
    assert reactivated.json()["updated"] == 1
    active_again = client.get("/api/v1/alerts", headers=admin_headers).json()
    assert active_again["total"] == 1
    assert active_again["items"][0]["id"] == first["id"]
    assert active_again["items"][0]["triage_status"] == "confirmed"


def test_manual_inspection_execution(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    templates = client.get("/api/v1/templates", headers=admin_headers).json()
    template = templates["items"][0]
    assert len(template["rules"]) == 14
    categories = {rule["category"] for rule in template["rules"]}
    assert {"Node 主机", "Kubernetes Pod", "数据中间件"}.issubset(categories)
    created = client.post(
        "/api/v1/runs",
        headers=admin_headers,
        json={"template_id": template["id"]},
    )
    assert created.status_code == 202
    run_id = created.json()["id"]

    claimed_id = asyncio.run(claim_run())
    assert claimed_id == run_id
    asyncio.run(execute_inspection_run(run_id))

    detail = client.get(f"/api/v1/runs/{run_id}", headers=admin_headers)
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["status"] == "success"
    assert payload["total_rules"] == 14
    assert len(payload["results"]) == 14
    assert all(item["status"] == "pass" for item in payload["results"])

    report = client.post(
        "/api/v1/reports",
        headers=admin_headers,
        json={"run_id": run_id},
    )
    assert report.status_code == 201
    report_payload = report.json()
    assert report_payload["run_no"] == payload["run_no"]
    assert report_payload["total_rules"] == 14
    assert report_payload["status"] == "success"
    assert "所有启用规则均通过" in report_payload["conclusion"]

    report_detail = client.get(
        f"/api/v1/reports/{report_payload['id']}", headers=admin_headers
    )
    assert report_detail.status_code == 200
    assert report_detail.json()["recommendations"] == []

    report_list = client.get("/api/v1/reports", headers=admin_headers)
    assert report_list.status_code == 200
    assert report_list.json()["total"] >= 1

    regenerated = client.post(
        "/api/v1/reports",
        headers=admin_headers,
        json={"run_id": run_id},
    )
    assert regenerated.status_code == 201
    assert regenerated.json()["id"] == report_payload["id"]
    assert regenerated.json()["report_no"] == report_payload["report_no"]


def test_viewer_cannot_start_inspection(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    created = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "viewer1",
            "password": "ViewerPass123!",
            "display_name": "只读用户",
            "role": "viewer",
            "is_active": True,
        },
    )
    assert created.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "viewer1", "password": "ViewerPass123!"},
    )
    viewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    template = client.get("/api/v1/templates", headers=viewer_headers).json()["items"][0]
    response = client.post(
        "/api/v1/runs",
        headers=viewer_headers,
        json={"template_id": template["id"]},
    )
    assert response.status_code == 403


def test_password_reset_cli(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    created = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "reset-user",
            "password": "InitialPass123!",
            "display_name": "密码重置用户",
            "role": "viewer",
            "is_active": True,
        },
    )
    assert created.status_code == 201
    assert asyncio.run(
        reset_password(
            "reset-user", "ResetPass456!", from_env=False
        )
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "reset-user", "password": "ResetPass456!"},
    )
    assert login.status_code == 200


def test_issue_aggregation_and_auto_recovery(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    template = client.post(
        "/api/v1/templates",
        headers=admin_headers,
        json={
            "code": "issue-lifecycle-test",
            "name": "问题闭环测试",
            "description": "验证同类问题归并与自动恢复",
            "tags": ["test"],
            "enabled": True,
            "rules": [
                {
                    "name": "测试服务不可用",
                    "category": "服务可用性",
                    "data_source": "prometheus",
                    "query": "sum(up == 0)",
                    "comparison_operator": "gt",
                    "threshold": -1,
                    "severity": "critical",
                    "weight": 30,
                    "evaluation_window_seconds": 300,
                    "aggregation": "max",
                    "enabled": True,
                    "sort_order": 10,
                }
            ],
        },
    )
    assert template.status_code == 201
    template_id = template.json()["id"]
    rule_id = template.json()["rules"][0]["id"]

    for _ in range(2):
        created = client.post(
            "/api/v1/runs", headers=admin_headers, json={"template_id": template_id}
        )
        run_id = created.json()["id"]
        assert asyncio.run(claim_run()) == run_id
        asyncio.run(execute_inspection_run(run_id))

    issues = client.get(
        "/api/v1/issues",
        headers=admin_headers,
        params={"keyword": "测试服务不可用"},
    ).json()
    assert issues["total"] == 1
    assert issues["items"][0]["occurrence_count"] == 2
    assert issues["items"][0]["status"] == "open"

    updated = client.patch(
        f"/api/v1/templates/rules/{rule_id}",
        headers=admin_headers,
        json={"threshold": 1},
    )
    assert updated.status_code == 200
    created = client.post(
        "/api/v1/runs", headers=admin_headers, json={"template_id": template_id}
    )
    run_id = created.json()["id"]
    assert asyncio.run(claim_run()) == run_id
    asyncio.run(execute_inspection_run(run_id))

    issues = client.get(
        "/api/v1/issues",
        headers=admin_headers,
        params={"keyword": "测试服务不可用"},
    ).json()
    assert issues["items"][0]["status"] == "resolved"
    assert "自动恢复" in issues["items"][0]["resolution"]

