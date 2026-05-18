from __future__ import annotations

from datetime import datetime, timedelta

INPUT_DATETIME_FORMAT = "%Y-%m-%d %H:%M"
STORAGE_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DISPLAY_DATETIME_FORMAT = "%m-%d %H:%M"


def parse_user_datetime(value: str) -> datetime:
    cleaned = value.strip()
    return datetime.strptime(cleaned, INPUT_DATETIME_FORMAT)


def format_input_datetime(value: datetime) -> str:
    return value.strftime(INPUT_DATETIME_FORMAT)


def format_display_datetime(value: datetime) -> str:
    return value.strftime(DISPLAY_DATETIME_FORMAT)


def serialize_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.strftime(STORAGE_DATETIME_FORMAT)


def deserialize_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.strptime(value, STORAGE_DATETIME_FORMAT)


def default_due_datetime(now: datetime | None = None) -> datetime:
    base = now or datetime.now()
    candidate = base + timedelta(hours=1)
    rounded = candidate.replace(second=0, microsecond=0)
    minute_bucket = 30 if rounded.minute > 0 and rounded.minute <= 30 else 60
    if minute_bucket == 60:
        rounded = rounded.replace(minute=0) + timedelta(hours=1)
    else:
        rounded = rounded.replace(minute=30)
    return rounded


def format_timedelta(delta: timedelta) -> str:
    total_minutes = max(1, int(delta.total_seconds() // 60))
    if total_minutes < 60:
        return f"{total_minutes} 分钟"

    hours, minutes = divmod(total_minutes, 60)
    if minutes == 0:
        return f"{hours} 小时"
    return f"{hours} 小时 {minutes} 分钟"

