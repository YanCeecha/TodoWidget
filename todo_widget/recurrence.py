from __future__ import annotations

from calendar import monthrange
from datetime import datetime, timedelta

from .models import RecurrenceRule, RecurrenceRuleDraft

WEEKDAY_LABELS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def recurrence_to_csv(weekdays: tuple[int, ...]) -> str:
    return ",".join(str(value) for value in sorted(set(weekdays)))


def describe_recurrence(rule: RecurrenceRule | RecurrenceRuleDraft | None) -> str:
    if rule is None:
        return "不重复"

    interval = max(1, rule.interval_value)
    if rule.frequency == "daily":
        return "每天" if interval == 1 else f"每 {interval} 天"

    if rule.frequency == "weekly":
        weekdays = getattr(rule, "weekdays", ()) or ()
        labels = "、".join(WEEKDAY_LABELS[index] for index in weekdays) if weekdays else "每周"
        return labels if interval == 1 else f"每 {interval} 周 · {labels}"

    if rule.frequency == "monthly":
        if rule.month_mode == "nth_weekday" and rule.week_of_month is not None and rule.weekday is not None:
            week_label = "最后一周" if rule.week_of_month == -1 else f"第 {rule.week_of_month} 周"
            return f"每月 · {week_label}{WEEKDAY_LABELS[rule.weekday]}"
        if rule.month_day is not None:
            return f"每月 {rule.month_day} 号"
        return "每月"

    return "不重复"


def next_due_at(current_due_at: datetime, rule: RecurrenceRule) -> datetime | None:
    candidate: datetime | None
    if rule.frequency == "daily":
        candidate = current_due_at + timedelta(days=max(1, rule.interval_value))
    elif rule.frequency == "weekly":
        candidate = _next_weekly_due_at(current_due_at, rule)
    elif rule.frequency == "monthly":
        candidate = _next_monthly_due_at(current_due_at, rule)
    else:
        return None

    if candidate is None:
        return None

    if rule.end_kind == "count" and rule.occurrence_limit is not None:
        if rule.generated_occurrence_count >= rule.occurrence_limit:
            return None

    if rule.end_kind == "until" and rule.until_at is not None:
        if candidate > rule.until_at:
            return None

    return candidate


def _next_weekly_due_at(current_due_at: datetime, rule: RecurrenceRule) -> datetime | None:
    weekdays = rule.weekdays or (current_due_at.weekday(),)
    interval = max(1, rule.interval_value)
    anchor = rule.anchor_due_at or current_due_at
    anchor_week_start = anchor.date() - timedelta(days=anchor.weekday())

    for offset in range(1, 370):
        candidate = current_due_at + timedelta(days=offset)
        if candidate.weekday() not in weekdays:
            continue
        candidate_week_start = candidate.date() - timedelta(days=candidate.weekday())
        week_span = (candidate_week_start - anchor_week_start).days // 7
        if week_span % interval == 0:
            return candidate
    return None


def _next_monthly_due_at(current_due_at: datetime, rule: RecurrenceRule) -> datetime | None:
    interval = max(1, rule.interval_value)
    target_year, target_month = _shift_month(current_due_at.year, current_due_at.month, interval)

    if rule.month_mode == "nth_weekday" and rule.week_of_month is not None and rule.weekday is not None:
        candidate_day = _nth_weekday_in_month(target_year, target_month, rule.weekday, rule.week_of_month)
        return current_due_at.replace(year=target_year, month=target_month, day=candidate_day)

    target_day = rule.month_day or current_due_at.day
    last_day = monthrange(target_year, target_month)[1]
    return current_due_at.replace(year=target_year, month=target_month, day=min(target_day, last_day))


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    zero_based = (year * 12 + (month - 1)) + delta
    next_year, month_index = divmod(zero_based, 12)
    return next_year, month_index + 1


def _nth_weekday_in_month(year: int, month: int, weekday: int, week_of_month: int) -> int:
    days = [
        day
        for day in range(1, monthrange(year, month)[1] + 1)
        if datetime(year, month, day).weekday() == weekday
    ]
    if week_of_month == -1:
        return days[-1]
    index = max(0, min(len(days) - 1, week_of_month - 1))
    return days[index]
