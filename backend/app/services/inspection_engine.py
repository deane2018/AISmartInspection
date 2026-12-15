import asyncio
import hashlib
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.entities import (
    ComparisonOperator,
    DataSource,
    InspectionIssue,
    InspectionResult,
    InspectionRule,
    InspectionRun,
    InspectionTemplate,
    IntegrationConfig,
    IssueStatus,
    ResultStatus,
    RuleSeverity,
    RunStatus,
)
from app.services.connectors import ConnectorError, ConnectorValue, query_rule
from app.services.integration_configs import enabled_integration_configs
from app.services.notifications import enqueue_run_notifications


@dataclass(slots=True)
class RuleEvaluation:
    rule: InspectionRule
    status: ResultStatus
    actual_value: float | None
    expected_value: str
    message: str
    duration_ms: int
    raw_data: dict[str, Any] | None = None
    error: str | None = None


def comparison_matches(value: float, operator: ComparisonOperator, threshold: float) -> bool:
    if operator == ComparisonOperator.GT:
        return value > threshold
    if operator == ComparisonOperator.GTE:
        return value >= threshold
    if operator == ComparisonOperator.LT:
        return value < threshold
    if operator == ComparisonOperator.LTE:
        return value <= threshold
    if operator == ComparisonOperator.EQ:
        return value == threshold
    if operator == ComparisonOperator.NE:
        return value != threshold
    return False


def expected_text(rule: InspectionRule) -> str:
    operator_text = {
        ComparisonOperator.GT: ">",
        ComparisonOperator.GTE: ">=",
        ComparisonOperator.LT: "<",
        ComparisonOperator.LTE: "<=",
        ComparisonOperator.EQ: "=",
        ComparisonOperator.NE: "!=",
    }[rule.comparison_operator]
    return f"{rule.aggregation}({rule.data_source.value}) {operator_text} {rule.threshold:g}"


async def evaluate_rule(
    rule: InspectionRule,
    integration_configs: dict[DataSource, IntegrationConfig],
) -> RuleEvaluation:
    started = time.perf_counter()
    try:
        connector_value: ConnectorValue = await query_rule(rule, integration_configs)
        threshold = float(rule.threshold or Decimal("0"))
        violated = comparison_matches(
            connector_value.value, rule.comparison_operator, threshold
        )
        if not violated:
            status = ResultStatus.PASS
            message = f"检查通过。{connector_value.message}"
        elif rule.severity == RuleSeverity.CRITICAL:
            status = ResultStatus.CRITICAL
            message = f"触发严重规则。{connector_value.message}"
        else:
            status = ResultStatus.WARNING
            message = f"触发风险规则。{connector_value.message}"
        return RuleEvaluation(
            rule=rule,
            status=status,
            actual_value=connector_value.value,
            expected_value=expected_text(rule),
            message=message,
            duration_ms=int((time.perf_counter() - started) * 1000),
            raw_data=connector_value.raw_data,
        )
    except (ConnectorError, ValueError, KeyError) as exc:
        return RuleEvaluation(
            rule=rule,
            status=ResultStatus.ERROR,
            actual_value=None,
            expected_value=expected_text(rule),
            message=f"检查执行失败：{exc}",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error=str(exc),
        )
    except Exception as exc:
        return RuleEvaluation(
            rule=rule,
            status=ResultStatus.ERROR,
            actual_value=None,
            expected_value=expected_text(rule),
            message=f"检查执行异常：{type(exc).__name__}: {exc}",
            duration_ms=int((time.perf_counter() - started) * 1000),
            error=str(exc),
        )


def issue_fingerprint(rule_id: int) -> str:
    return hashlib.sha256(f"inspection-rule:{rule_id}".encode()).hexdigest()


async def _reconcile_issue(
    session: AsyncSession, run: InspectionRun, evaluation: RuleEvaluation
) -> None:
    fingerprint = issue_fingerprint(evaluation.rule.id)
    issue = await session.scalar(
        select(InspectionIssue).where(InspectionIssue.fingerprint == fingerprint)
    )
    if evaluation.status == ResultStatus.PASS:
        if issue and issue.status in {IssueStatus.OPEN, IssueStatus.ACKNOWLEDGED}:
            issue.status = IssueStatus.RESOLVED
            issue.resolution = "后续巡检规则通过，系统自动恢复"
            issue.resolved_at = utcnow()
            issue.last_run_id = run.id
            issue.last_seen_at = utcnow()
        return
    if evaluation.status == ResultStatus.ERROR:
        return

    severity = evaluation.rule.severity
    description = (
        f"{evaluation.message} 当前值："
        f"{evaluation.actual_value if evaluation.actual_value is not None else '无'}；"
        f"期望：{evaluation.expected_value}"
    )
    if issue is None:
        now = utcnow()
        new_issue = InspectionIssue(
            fingerprint=fingerprint,
            rule_id=evaluation.rule.id,
            first_run_id=run.id,
            last_run_id=run.id,
            title=evaluation.rule.name,
            description=description,
            severity=severity,
            status=IssueStatus.OPEN,
            occurrence_count=1,
            first_seen_at=now,
            last_seen_at=now,
        )
        try:
            async with session.begin_nested():
                session.add(new_issue)
                await session.flush()
            return
        except IntegrityError:
            issue = await session.scalar(
                select(InspectionIssue).where(
                    InspectionIssue.fingerprint == fingerprint
                )
            )
            if issue is None:
                raise
            issue.rule_id = evaluation.rule.id
            issue.last_run_id = run.id
            issue.title = evaluation.rule.name
            issue.description = description
            issue.severity = severity
            issue.status = IssueStatus.OPEN
            issue.occurrence_count += 1
            issue.last_seen_at = utcnow()
            issue.resolution = None
            issue.resolved_at = None
    else:
        issue.rule_id = evaluation.rule.id
        issue.last_run_id = run.id
        issue.title = evaluation.rule.name
        issue.description = description
        issue.severity = severity
        issue.status = IssueStatus.OPEN
        issue.occurrence_count += 1
        issue.last_seen_at = utcnow()
        issue.resolution = None
        issue.resolved_at = None


async def execute_inspection_run(run_id: int) -> None:
    try:
        async with SessionLocal() as session:
            run = await session.scalar(
                select(InspectionRun)
                .options(
                    selectinload(InspectionRun.template).selectinload(
                        InspectionTemplate.rules
                    )
                )
                .where(InspectionRun.id == run_id)
            )
            if run is None:
                return
            if run.status not in {RunStatus.RUNNING, RunStatus.PENDING}:
                return

            run.status = RunStatus.RUNNING
            run.started_at = run.started_at or utcnow()
            run.heartbeat_at = utcnow()
            await session.commit()

            enabled_rules = [rule for rule in run.template.rules if rule.enabled]
            if not enabled_rules:
                run.status = RunStatus.FAILED
                run.finished_at = utcnow()
                run.error_message = "巡检模板没有启用的规则"
                run.summary = "巡检无法执行，请先配置规则"
                await enqueue_run_notifications(session, run.id, run.status)
                await session.commit()
                return

            integration_configs = await enabled_integration_configs(session)
            evaluations = await asyncio.gather(
                *(
                    evaluate_rule(rule, integration_configs)
                    for rule in enabled_rules
                )
            )
            run.heartbeat_at = utcnow()

            for evaluation in evaluations:
                session.add(
                    InspectionResult(
                        run_id=run.id,
                        rule_id=evaluation.rule.id,
                        rule_name=evaluation.rule.name,
                        data_source=evaluation.rule.data_source,
                        status=evaluation.status,
                        actual_value=(
                            f"{evaluation.actual_value:g}"
                            if evaluation.actual_value is not None
                            else None
                        ),
                        expected_value=evaluation.expected_value,
                        message=evaluation.message,
                        suggestion=evaluation.rule.suggestion,
                        duration_ms=evaluation.duration_ms,
                        raw_data=evaluation.raw_data,
                    )
                )
                await _reconcile_issue(session, run, evaluation)

            run.total_rules = len(evaluations)
            run.passed_rules = sum(e.status == ResultStatus.PASS for e in evaluations)
            run.warning_rules = sum(e.status == ResultStatus.WARNING for e in evaluations)
            run.critical_rules = sum(e.status == ResultStatus.CRITICAL for e in evaluations)
            run.error_rules = sum(e.status == ResultStatus.ERROR for e in evaluations)
            total_weight = sum(e.rule.weight for e in evaluations)
            failed_weight = sum(
                e.rule.weight
                for e in evaluations
                if e.status in {ResultStatus.WARNING, ResultStatus.CRITICAL}
            )
            run.risk_score = min(100, round(failed_weight * 100 / max(total_weight, 1)))
            run.finished_at = utcnow()

            if run.critical_rules:
                run.status = RunStatus.CRITICAL
            elif run.warning_rules:
                run.status = RunStatus.WARNING
            elif run.error_rules == run.total_rules:
                run.status = RunStatus.FAILED
            elif run.error_rules:
                run.status = RunStatus.PARTIAL
            else:
                run.status = RunStatus.SUCCESS

            run.summary = (
                f"共 {run.total_rules} 项检查，通过 {run.passed_rules} 项，"
                f"警告 {run.warning_rules} 项，严重 {run.critical_rules} 项，"
                f"执行失败 {run.error_rules} 项"
            )
            if run.error_rules:
                errors = [e.message for e in evaluations if e.error]
                run.error_message = "；".join(errors)[:4000]
            await enqueue_run_notifications(session, run.id, run.status)
            await session.commit()
    except Exception as exc:
        async with SessionLocal() as session:
            run = await session.get(InspectionRun, run_id)
            if run:
                run.status = RunStatus.FAILED
                run.finished_at = utcnow()
                run.error_message = f"{type(exc).__name__}: {exc}"[:4000]
                run.summary = "巡检执行发生未处理异常"
                await enqueue_run_notifications(session, run.id, run.status)
                await session.commit()

