from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.entities import (
    ComparisonOperator,
    DataSource,
    IssueStatus,
    ResultStatus,
    RuleSeverity,
    RunStatus,
    TriggerType,
)
from app.schemas.common import ORMModel


class RuleBase(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(default="general", min_length=1, max_length=64)
    data_source: DataSource
    query: str = Field(min_length=1, max_length=10000)
    comparison_operator: ComparisonOperator = ComparisonOperator.GT
    threshold: Decimal
    severity: RuleSeverity = RuleSeverity.WARNING
    weight: int = Field(default=10, ge=1, le=100)
    evaluation_window_seconds: int = Field(default=300, ge=30, le=86400)
    aggregation: str = Field(default="max", pattern=r"^(max|min|avg|sum|count)$")
    description: str | None = None
    suggestion: str | None = None
    enabled: bool = True
    sort_order: int = Field(default=0, ge=0)

    @field_validator("query")
    @classmethod
    def require_query(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query cannot be blank")
        return value.strip()


class RuleCreate(RuleBase):
    pass


class RuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    data_source: DataSource | None = None
    query: str | None = None
    comparison_operator: ComparisonOperator | None = None
    threshold: Decimal | None = None
    severity: RuleSeverity | None = None
    weight: int | None = Field(default=None, ge=1, le=100)
    evaluation_window_seconds: int | None = Field(default=None, ge=30, le=86400)
    aggregation: str | None = Field(default=None, pattern=r"^(max|min|avg|sum|count)$")
    description: str | None = None
    suggestion: str | None = None
    enabled: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)


class RuleOut(RuleBase, ORMModel):
    id: int
    template_id: int
    created_at: datetime
    updated_at: datetime


class TemplateCreate(BaseModel):
    code: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,64}$")
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    tags: list[str] = Field(default_factory=list)
    enabled: bool = True
    rules: list[RuleCreate] = Field(default_factory=list, max_length=200)


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    tags: list[str] | None = None
    enabled: bool | None = None


class TemplateBrief(ORMModel):
    id: int
    code: str
    name: str


class TemplateOut(ORMModel):
    id: int
    code: str
    name: str
    description: str | None
    tags: list[str]
    enabled: bool
    created_by_id: int | None
    rules: list[RuleOut]
    created_at: datetime
    updated_at: datetime


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    template_id: int
    cron_expression: str | None = Field(default=None, max_length=100)
    schedule_enabled: bool = False
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    enabled: bool = True


class TaskUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    template_id: int | None = None
    cron_expression: str | None = Field(default=None, max_length=100)
    schedule_enabled: bool | None = None
    timezone: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None


class TaskOut(ORMModel):
    id: int
    name: str
    description: str | None
    template_id: int
    template: TemplateBrief
    cron_expression: str | None
    schedule_enabled: bool
    timezone: str
    next_run_at: datetime | None
    last_run_at: datetime | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class RunCreate(BaseModel):
    template_id: int
    task_id: int | None = None


class RunOut(ORMModel):
    id: int
    run_no: str
    task_id: int | None
    template_id: int
    template: TemplateBrief
    trigger_type: TriggerType
    status: RunStatus
    started_at: datetime | None
    finished_at: datetime | None
    total_rules: int
    passed_rules: int
    warning_rules: int
    critical_rules: int
    error_rules: int
    risk_score: int
    summary: str | None
    error_message: str | None
    created_at: datetime


class ResourceValueOut(BaseModel):
    name: str
    labels: dict[str, str] = Field(default_factory=dict)
    actual_value: str
    triggered: bool = True


class ResultOut(ORMModel):
    id: int
    rule_id: int | None
    rule_name: str
    data_source: DataSource
    status: ResultStatus
    actual_value: str | None
    expected_value: str | None
    message: str
    suggestion: str | None
    duration_ms: int
    raw_data: dict[str, Any] | None
    resource_values: list[ResourceValueOut] = Field(default_factory=list)


class RunDetail(RunOut):
    results: list[ResultOut]


class IssueOut(ORMModel):
    id: int
    title: str
    description: str
    severity: RuleSeverity
    status: IssueStatus
    rule_id: int | None
    first_run_id: int | None
    last_run_id: int | None
    occurrence_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    assigned_to_id: int | None
    resolution: str | None
    resolved_at: datetime | None


class IssueUpdate(BaseModel):
    status: IssueStatus
    resolution: str | None = Field(default=None, max_length=2000)

