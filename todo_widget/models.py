from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class Tag:
    id: int
    name: str
    color_token: str
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass(slots=True)
class RecurrenceRule:
    id: int
    frequency: str
    interval_value: int = 1
    weekdays_csv: str = ""
    month_mode: str = "day_of_month"
    month_day: int | None = None
    week_of_month: int | None = None
    weekday: int | None = None
    end_kind: str = "never"
    until_at: datetime | None = None
    occurrence_limit: int | None = None
    anchor_due_at: datetime | None = None
    generated_occurrence_count: int = 1
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    @property
    def weekdays(self) -> tuple[int, ...]:
        if not self.weekdays_csv:
            return ()
        return tuple(int(item) for item in self.weekdays_csv.split(",") if item)


@dataclass(slots=True)
class RecurrenceRuleDraft:
    frequency: str
    interval_value: int = 1
    weekdays: tuple[int, ...] = ()
    month_mode: str = "day_of_month"
    month_day: int | None = None
    week_of_month: int | None = None
    weekday: int | None = None
    end_kind: str = "never"
    until_at: datetime | None = None
    occurrence_limit: int | None = None


@dataclass(slots=True)
class Task:
    id: int
    title: str
    due_at: datetime
    status: str
    snooze_until: datetime | None = None
    last_notified_at: datetime | None = None
    recurrence_rule_id: int | None = None
    generated_successor_task_id: int | None = None
    spawned_from_task_id: int | None = None
    is_auto_generated: bool = False
    user_modified_after_generation: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    tags: tuple[Tag, ...] = field(default_factory=tuple)
    recurrence_rule: RecurrenceRule | None = None

    @property
    def is_done(self) -> bool:
        return self.status == "done"

    @property
    def is_recurring(self) -> bool:
        return self.recurrence_rule_id is not None

    @property
    def reminder_at(self) -> datetime:
        return self.snooze_until or self.due_at

    @property
    def tag_ids(self) -> tuple[int, ...]:
        return tuple(tag.id for tag in self.tags)

    @property
    def tag_names(self) -> tuple[str, ...]:
        return tuple(tag.name for tag in self.tags)


@dataclass(slots=True)
class TaskDraft:
    title: str
    due_at: datetime
    tag_names: tuple[str, ...] = ()
    recurrence: RecurrenceRuleDraft | None = None


@dataclass(slots=True)
class AppSettings:
    autostart_enabled: bool = True
    always_on_top: bool = True
    default_snooze_minutes: int = 10
    poll_interval_seconds: int = 30
    window_position: str | None = None
    theme_mode: str = "auto"
    manual_theme_phase: str = "day"
    sunrise_start: str = "06:00"
    day_start: str = "08:00"
    sunset_start: str = "17:30"
    night_start: str = "20:00"
    reduce_motion_enabled: bool = False
