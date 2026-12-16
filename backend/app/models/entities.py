from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK, TimestampMixin


def enum_type(enum_cls: type[enum.Enum], length: int) -> Enum:
    return Enum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class DataSource(str, enum.Enum):
    PROMETHEUS = "prometheus"
    ALERTMANAGER = "alertmanager"
    ELASTICSEARCH = "elasticsearch"


class IntegrationAuthType(str, enum.Enum):
    NONE = "none"
    BEARER = "bearer"
    BASIC = "basic"
    API_KEY = "api_key"


class ComparisonOperator(str, enum.Enum):
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    EQ = "eq"
    NE = "ne"


class RuleSeverity(str, enum.Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class TriggerType(str, enum.Enum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    RETRY = "retry"


class RunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    WARNING = "warning"
    CRITICAL = "critical"
    PARTIAL = "partial"
    FAILED = "failed"


class ResultStatus(str, enum.Enum):
    PASS = "pass"
    WARNING = "warning"
    CRITICAL = "critical"
    ERROR = "error"
    SKIPPED = "skipped"


class IssueStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    IGNORED = "ignored"


class NotificationType(str, enum.Enum):
    WECOM = "wecom"
    DINGTALK = "dingtalk"


class DeliveryStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class User(Base, TimestampMixin):
    __tablename__ = "sys_user"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        enum_type(UserRole, 20), default=UserRole.VIEWER, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InspectionTemplate(Base, TimestampMixin):
    __tablename__ = "inspection_template"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL")
    )

    rules: Mapped[list[InspectionRule]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="InspectionRule.sort_order",
    )
    tasks: Mapped[list[InspectionTask]] = relationship(back_populates="template")


class InspectionRule(Base, TimestampMixin):
    __tablename__ = "inspection_rule"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("inspection_template.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    data_source: Mapped[DataSource] = mapped_column(
        enum_type(DataSource, 32), nullable=False
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    comparison_operator: Mapped[ComparisonOperator] = mapped_column(
        enum_type(ComparisonOperator, 8),
        default=ComparisonOperator.GT,
        nullable=False,
    )
    threshold: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    severity: Mapped[RuleSeverity] = mapped_column(
        enum_type(RuleSeverity, 16),
        default=RuleSeverity.WARNING,
        nullable=False,
    )
    weight: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    evaluation_window_seconds: Mapped[int] = mapped_column(
        Integer, default=300, nullable=False
    )
    aggregation: Mapped[str] = mapped_column(String(16), default="max", nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    suggestion: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    template: Mapped[InspectionTemplate] = relationship(back_populates="rules")


class InspectionTask(Base, TimestampMixin):
    __tablename__ = "inspection_task"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("inspection_template.id", ondelete="RESTRICT"), nullable=False
    )
    cron_expression: Mapped[str | None] = mapped_column(String(100))
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai", nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL")
    )

    template: Mapped[InspectionTemplate] = relationship(back_populates="tasks")


class InspectionRun(Base, TimestampMixin):
    __tablename__ = "inspection_run"
    __table_args__ = (
        Index("ix_run_status_created", "status", "created_at"),
        Index("ix_run_task_created", "task_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    run_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspection_task.id", ondelete="SET NULL")
    )
    template_id: Mapped[int] = mapped_column(
        ForeignKey("inspection_template.id", ondelete="RESTRICT"), nullable=False
    )
    trigger_type: Mapped[TriggerType] = mapped_column(
        enum_type(TriggerType, 16), nullable=False
    )
    status: Mapped[RunStatus] = mapped_column(
        enum_type(RunStatus, 16),
        default=RunStatus.PENDING,
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warning_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    critical_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    requested_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL")
    )
    worker_id: Mapped[str | None] = mapped_column(String(100))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped[InspectionTask | None] = relationship()
    template: Mapped[InspectionTemplate] = relationship()
    results: Mapped[list[InspectionResult]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="InspectionResult.id",
    )


class InspectionResult(Base, TimestampMixin):
    __tablename__ = "inspection_result"
    __table_args__ = (Index("ix_result_run_status", "run_id", "status"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("inspection_run.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspection_rule.id", ondelete="SET NULL")
    )
    rule_name: Mapped[str] = mapped_column(String(160), nullable=False)
    data_source: Mapped[DataSource] = mapped_column(
        enum_type(DataSource, 32), nullable=False
    )
    status: Mapped[ResultStatus] = mapped_column(
        enum_type(ResultStatus, 16), nullable=False
    )
    actual_value: Mapped[str | None] = mapped_column(String(255))
    expected_value: Mapped[str | None] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    raw_data: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    run: Mapped[InspectionRun] = relationship(back_populates="results")

    @property
    def resource_values(self) -> list[dict[str, Any]]:
        if not isinstance(self.raw_data, dict):
            return []
        resources = self.raw_data.get("resources")
        return resources if isinstance(resources, list) else []


class InspectionIssue(Base, TimestampMixin):
    __tablename__ = "inspection_issue"
    __table_args__ = (
        Index("ix_issue_status_severity", "status", "severity"),
        Index("ix_issue_last_seen", "last_seen_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    fingerprint: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspection_rule.id", ondelete="SET NULL")
    )
    first_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspection_run.id", ondelete="SET NULL")
    )
    last_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspection_run.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[RuleSeverity] = mapped_column(
        enum_type(RuleSeverity, 16), nullable=False
    )
    status: Mapped[IssueStatus] = mapped_column(
        enum_type(IssueStatus, 16),
        default=IssueStatus.OPEN,
        nullable=False,
    )
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    assigned_to_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL")
    )
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IntegrationConfig(Base, TimestampMixin):
    __tablename__ = "integration_config"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    source: Mapped[DataSource] = mapped_column(
        enum_type(DataSource, 32), unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    base_url: Mapped[str] = mapped_column(String(2048), default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auth_type: Mapped[IntegrationAuthType] = mapped_column(
        enum_type(IntegrationAuthType, 16),
        default=IntegrationAuthType.NONE,
        nullable=False,
    )
    username: Mapped[str | None] = mapped_column(String(255))
    credential_ciphertext: Mapped[str | None] = mapped_column(Text)
    verify_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_test_latency_ms: Mapped[int | None] = mapped_column(Integer)
    last_test_message: Mapped[str | None] = mapped_column(Text)
    updated_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL")
    )


class NotificationChannel(Base, TimestampMixin):
    __tablename__ = "notification_channel"
    __table_args__ = (UniqueConstraint("name", name="uq_notification_channel_name"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[NotificationType] = mapped_column(
        enum_type(NotificationType, 16), nullable=False
    )
    webhook_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    secret_ciphertext: Mapped[str | None] = mapped_column(Text)
    dingtalk_keyword: Mapped[str | None] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_warning: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notify_on_critical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_on_failed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class NotificationDelivery(Base, TimestampMixin):
    __tablename__ = "notification_delivery"
    __table_args__ = (Index("ix_delivery_status_retry", "status", "next_retry_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("inspection_run.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[int] = mapped_column(
        ForeignKey("notification_channel.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[DeliveryStatus] = mapped_column(
        enum_type(DeliveryStatus, 16),
        default=DeliveryStatus.PENDING,
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_created", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("sys_user.id", ondelete="SET NULL")
    )
    username: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(64))
