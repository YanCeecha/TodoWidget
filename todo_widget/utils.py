from __future__ import annotations

from datetime import date, datetime, time, timedelta

INPUT_DATETIME_FORMAT = "%Y-%m-%d %H:%M"
STORAGE_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DISPLAY_DATETIME_FORMAT = "%m-%d %H:%M"
TIME_ONLY_FORMAT = "%H:%M"


def parse_user_datetime(value: str) -> datetime:
    return datetime.strptime(value.strip(), INPUT_DATETIME_FORMAT)


def parse_time_string(value: str) -> time:
    return datetime.strptime(value.strip(), TIME_ONLY_FORMAT).time()


def format_input_datetime(value: datetime) -> str:
    return value.strftime(INPUT_DATETIME_FORMAT)


def format_display_datetime(value: datetime) -> str:
    return value.strftime(DISPLAY_DATETIME_FORMAT)


def format_time_string(value: str | time) -> str:
    if isinstance(value, str):
        return parse_time_string(value).strftime(TIME_ONLY_FORMAT)
    return value.strftime(TIME_ONLY_FORMAT)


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
    if rounded.minute == 0:
        return rounded
    if rounded.minute <= 30:
        return rounded.replace(minute=30)
    return rounded.replace(minute=0) + timedelta(hours=1)


def format_timedelta(delta: timedelta) -> str:
    total_minutes = max(1, int(delta.total_seconds() // 60))
    if total_minutes < 60:
        return f"{total_minutes} 分钟"

    hours, minutes = divmod(total_minutes, 60)
    if minutes == 0:
        return f"{hours} 小时"
    return f"{hours} 小时 {minutes} 分钟"


def blend_hex(start: str, end: str, progress: float) -> str:
    start = start.lstrip("#")
    end = end.lstrip("#")
    sr, sg, sb = int(start[0:2], 16), int(start[2:4], 16), int(start[4:6], 16)
    er, eg, eb = int(end[0:2], 16), int(end[2:4], 16), int(end[4:6], 16)
    ratio = max(0.0, min(1.0, progress))
    red = int(sr + (er - sr) * ratio)
    green = int(sg + (eg - sg) * ratio)
    blue = int(sb + (eb - sb) * ratio)
    return f"#{red:02X}{green:02X}{blue:02X}"


def normalize_names(values: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in values:
        name = raw.strip()
        if not name:
            continue
        lowered = name.casefold()
        if lowered in seen:
            continue
        seen.add(lowered)
        ordered.append(name)
    return tuple(ordered)


def is_same_day(left: datetime, right: datetime) -> bool:
    return left.date() == right.date()


def combine_date_and_time(day: date, clock: time) -> datetime:
    return datetime.combine(day, clock)
