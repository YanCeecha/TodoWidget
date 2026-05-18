from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class Task:
    id: int
    title: str
    due_at: datetime
    status: str
    snooze_until: datetime | None = None
    last_notified_at: datetime | None = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    @property
    def is_done(self) -> bool:
        return self.status == "done"

    @property
    def reminder_at(self) -> datetime:
        return self.snooze_until or self.due_at


@dataclass(slots=True)
class AppSettings:
    autostart_enabled: bool = True
    always_on_top: bool = True
    default_snooze_minutes: int = 10
    poll_interval_seconds: int = 30
    window_position: str | None = None

