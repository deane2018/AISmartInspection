from datetime import datetime

from pydantic import BaseModel

from app.models.entities import IssueStatus, RuleSeverity, RunStatus
from app.schemas.common import ORMModel
from app.schemas.inspection import IssueOut, RunOut
from app.schemas.integration import IntegrationStatus


class CountItem(BaseModel):
    key: str
    count: int


class TrendItem(BaseModel):
    date: str
    success: int
    warning: int
    critical: int
    failed: int


class ComponentHealth(BaseModel):
    name: str
    scope: str
    status: str
    active_alerts: int
    critical_rule_count: int


class DashboardOut(BaseModel):
    generated_at: datetime
    overall_status: str
    risk_score: int
    active_issues: int
    critical_issues: int
    today_runs: int
    failed_runs_24h: int
    schedule_enabled: int
    integration_status: list[IntegrationStatus]
    issue_severity: list[CountItem]
    recent_runs: list[RunOut]
    top_issues: list[IssueOut]
    run_trend: list[TrendItem]
    components: list[ComponentHealth]


class AuditOut(ORMModel):
    id: int
    username: str | None
    action: str
    resource_type: str
    resource_id: str | None
    request_id: str | None
    detail: dict | None
    ip_address: str | None
    created_at: datetime


class RunStatusSummary(BaseModel):
    status: RunStatus
    count: int


class IssueSummary(BaseModel):
    status: IssueStatus
    severity: RuleSeverity | None
    count: int
