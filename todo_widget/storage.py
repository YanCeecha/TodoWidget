from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .constants import DEFAULT_POLL_INTERVAL_SECONDS, DEFAULT_SNOOZE_MINUTES
from .models import AppSettings, Task
from .utils import deserialize_datetime, serialize_datetime


class TaskRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                snooze_until TEXT,
                last_notified_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def _now(self) -> datetime:
        return datetime.now().replace(microsecond=0)

    def _task_from_row(self, row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            title=row["title"],
            due_at=deserialize_datetime(row["due_at"]),
            status=row["status"],
            snooze_until=deserialize_datetime(row["snooze_until"]),
            last_notified_at=deserialize_datetime(row["last_notified_at"]),
            created_at=deserialize_datetime(row["created_at"]),
            updated_at=deserialize_datetime(row["updated_at"]),
        )

    def list_tasks(self) -> list[Task]:
        rows = self.connection.execute(
            """
            SELECT *
            FROM tasks
            ORDER BY
                CASE WHEN status = 'done' THEN 1 ELSE 0 END ASC,
                COALESCE(snooze_until, due_at) ASC,
                created_at ASC
            """
        ).fetchall()
        return [self._task_from_row(row) for row in rows]

    def get_task(self, task_id: int) -> Task | None:
        row = self.connection.execute(
            "SELECT * FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if row is None:
            return None
        return self._task_from_row(row)

    def add_task(self, title: str, due_at: datetime) -> Task:
        now = self._now()
        cursor = self.connection.execute(
            """
            INSERT INTO tasks (
                title, due_at, status, snooze_until, last_notified_at, created_at, updated_at
            ) VALUES (?, ?, 'pending', NULL, NULL, ?, ?)
            """,
            (
                title.strip(),
                serialize_datetime(due_at),
                serialize_datetime(now),
                serialize_datetime(now),
            ),
        )
        self.connection.commit()
        return self.get_task(cursor.lastrowid)

    def update_task(self, task_id: int, title: str, due_at: datetime) -> Task | None:
        now = self._now()
        self.connection.execute(
            """
            UPDATE tasks
            SET title = ?, due_at = ?, snooze_until = NULL, last_notified_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (
                title.strip(),
                serialize_datetime(due_at),
                serialize_datetime(now),
                task_id,
            ),
        )
        self.connection.commit()
        return self.get_task(task_id)

    def set_task_done(self, task_id: int, done: bool) -> Task | None:
        now = self._now()
        self.connection.execute(
            """
            UPDATE tasks
            SET status = ?, snooze_until = NULL, last_notified_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (
                "done" if done else "pending",
                serialize_datetime(now),
                task_id,
            ),
        )
        self.connection.commit()
        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> None:
        self.connection.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        self.connection.commit()

    def snooze_task(self, task_id: int, snooze_until: datetime) -> Task | None:
        now = self._now()
        self.connection.execute(
            """
            UPDATE tasks
            SET snooze_until = ?, last_notified_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (
                serialize_datetime(snooze_until),
                serialize_datetime(now),
                task_id,
            ),
        )
        self.connection.commit()
        return self.get_task(task_id)

    def mark_notified(self, task_id: int, notified_at: datetime | None = None) -> Task | None:
        stamp = notified_at or self._now()
        self.connection.execute(
            """
            UPDATE tasks
            SET last_notified_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                serialize_datetime(stamp),
                serialize_datetime(self._now()),
                task_id,
            ),
        )
        self.connection.commit()
        return self.get_task(task_id)

    def due_tasks(self, now: datetime | None = None) -> list[Task]:
        current = serialize_datetime((now or self._now()).replace(microsecond=0))
        rows = self.connection.execute(
            """
            SELECT *
            FROM tasks
            WHERE status = 'pending'
              AND last_notified_at IS NULL
              AND COALESCE(snooze_until, due_at) <= ?
            ORDER BY COALESCE(snooze_until, due_at) ASC
            """,
            (current,),
        ).fetchall()
        return [self._task_from_row(row) for row in rows]

    def load_settings(self) -> AppSettings:
        rows = self.connection.execute("SELECT key, value FROM settings").fetchall()
        data = {row["key"]: row["value"] for row in rows}
        return AppSettings(
            autostart_enabled=data.get("autostart_enabled", "true") == "true",
            always_on_top=data.get("always_on_top", "true") == "true",
            default_snooze_minutes=int(data.get("default_snooze_minutes", DEFAULT_SNOOZE_MINUTES)),
            poll_interval_seconds=int(data.get("poll_interval_seconds", DEFAULT_POLL_INTERVAL_SECONDS)),
            window_position=data.get("window_position") or None,
        )

    def save_settings(self, settings: AppSettings) -> None:
        items = {
            "autostart_enabled": "true" if settings.autostart_enabled else "false",
            "always_on_top": "true" if settings.always_on_top else "false",
            "default_snooze_minutes": str(settings.default_snooze_minutes),
            "poll_interval_seconds": str(settings.poll_interval_seconds),
            "window_position": settings.window_position or "",
        }
        self.connection.executemany(
            """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            list(items.items()),
        )
        self.connection.commit()

    def export_json(self, target_path: Path) -> Path:
        payload = {
            "exported_at": self._now().isoformat(),
            "settings": asdict(self.load_settings()),
            "tasks": [
                {
                    "id": task.id,
                    "title": task.title,
                    "due_at": serialize_datetime(task.due_at),
                    "status": task.status,
                    "snooze_until": serialize_datetime(task.snooze_until),
                    "last_notified_at": serialize_datetime(task.last_notified_at),
                    "created_at": serialize_datetime(task.created_at),
                    "updated_at": serialize_datetime(task.updated_at),
                }
                for task in self.list_tasks()
            ],
        }
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return target_path
