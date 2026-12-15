from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.models.entities import ComparisonOperator
from app.services.inspection_engine import comparison_matches
from app.services.scheduling import next_cron_time, validate_cron


def test_comparison_operators() -> None:
    assert comparison_matches(91, ComparisonOperator.GT, 90)
    assert not comparison_matches(90, ComparisonOperator.GT, 90)
    assert comparison_matches(90, ComparisonOperator.GTE, 90)
    assert comparison_matches(0, ComparisonOperator.EQ, 0)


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
