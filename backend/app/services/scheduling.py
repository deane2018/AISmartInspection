import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from croniter import CroniterBadCronError, croniter

from app.db.base import utcnow


def validate_cron(expression: str, timezone_name: str) -> None:
    try:
        zone = ZoneInfo(timezone_name)
    except (KeyError, ValueError) as exc:
        raise ValueError("无效的时区名称") from exc
    try:
        croniter(expression, datetime.now(zone))
    except (CroniterBadCronError, ValueError) as exc:
        raise ValueError("无效的 cron 表达式") from exc


def next_cron_time(
    expression: str, timezone_name: str, base_utc: datetime | None = None
) -> datetime:
    validate_cron(expression, timezone_name)
    zone = ZoneInfo(timezone_name)
    base = (base_utc or utcnow()).replace(tzinfo=ZoneInfo("UTC")).astimezone(zone)
    next_local = croniter(expression, base).get_next(datetime)
    return next_local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def new_run_no() -> str:
    return f"INS-{utcnow():%Y%m%d%H%M%S}-{secrets.token_hex(3).upper()}"

