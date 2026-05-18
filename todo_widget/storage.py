from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .constants import DEFAULT_POLL_INTERVAL_SECONDS, DEFAULT_SNOOZE_MINUTES, EXPORT_VERSION, TAG_COLOR_TOKENS
from .models import AppSettings, RecurrenceRule, RecurrenceRuleDraft, Tag, Task, TaskDraft
from .recurrence import next_due_at, recurrence_to_csv
from .utils import deserialize_datetime, is_same_day, normalize_names, serialize_datetime


class TaskRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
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

            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                color_token TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS recurrence_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                frequency TEXT NOT NULL,
                interval_value INTEGER NOT NULL DEFAULT 1,
                weekdays_csv TEXT NOT NULL DEFAULT '',
                month_mode TEXT NOT NULL DEFAULT 'day_of_month',
                month_day INTEGER,
                week_of_month INTEGER,
                weekday INTEGER,
                end_kind TEXT NOT NULL DEFAULT 'never',
                until_at TEXT,
                occurrence_limit INTEGER,
                anchor_due_at TEXT,
                generated_occurrence_count INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS task_tags (
                task_id INTEGER NOT NULL,
                tag_id INTEGER NOT NULL,
                PRIMARY KEY (task_id, tag_id),
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE,
                FOREIGN KEY(tag_id) REFERENCES tags(id) ON DELETE CASCADE
            );
            """
        )
        self._add_missing_task_columns()
        self.connection.commit()

    def _add_missing_task_columns(self) -> None:
        columns = {row["name"] for row in self.connection.execute("PRAGMA table_info(tasks)").fetchall()}
        expected = {
            "recurrence_rule_id": "INTEGER",
            "generated_successor_task_id": "INTEGER",
            "spawned_from_task_id": "INTEGER",
            "is_auto_generated": "INTEGER NOT NULL DEFAULT 0",
            "user_modified_after_generation": "INTEGER NOT NULL DEFAULT 0",
        }
        for column, definition in expected.items():
            if column not in columns:
                self.connection.execute(f"ALTER TABLE tasks ADD COLUMN {column} {definition}")

    def close(self) -> None:
        self.connection.close()

    def _now(self) -> datetime:
        return datetime.now().replace(microsecond=0)

    def _task_from_row(
        self,
        row: sqlite3.Row,
        tags_by_task: dict[int, tuple[Tag, ...]],
        rules_by_id: dict[int, RecurrenceRule],
    ) -> Task:
        recurrence_rule_id = row["recurrence_rule_id"]
        return Task(
            id=row["id"],
            title=row["title"],
            due_at=deserialize_datetime(row["due_at"]),
            status=row["status"],
            snooze_until=deserialize_datetime(row["snooze_until"]),
            last_notified_at=deserialize_datetime(row["last_notified_at"]),
            recurrence_rule_id=recurrence_rule_id,
            generated_successor_task_id=row["generated_successor_task_id"],
            spawned_from_task_id=row["spawned_from_task_id"],
            is_auto_generated=bool(row["is_auto_generated"]),
            user_modified_after_generation=bool(row["user_modified_after_generation"]),
            created_at=deserialize_datetime(row["created_at"]),
            updated_at=deserialize_datetime(row["updated_at"]),
            tags=tags_by_task.get(row["id"], ()),
            recurrence_rule=rules_by_id.get(recurrence_rule_id) if recurrence_rule_id is not None else None,
        )

    def _hydrate_tasks(self, rows: list[sqlite3.Row]) -> list[Task]:
        if not rows:
            return []

        task_ids = [row["id"] for row in rows]
        rule_ids = sorted({row["recurrence_rule_id"] for row in rows if row["recurrence_rule_id"] is not None})
        tags_by_task = self._load_tags_for_tasks(task_ids)
        rules_by_id = self._load_recurrence_rules(rule_ids)
        return [self._task_from_row(row, tags_by_task, rules_by_id) for row in rows]

    def _load_tags_for_tasks(self, task_ids: list[int]) -> dict[int, tuple[Tag, ...]]:
        placeholders = ",".join("?" for _ in task_ids)
        rows = self.connection.execute(
            f"""
            SELECT tt.task_id, tags.*
            FROM task_tags tt
            JOIN tags ON tags.id = tt.tag_id
            WHERE tt.task_id IN ({placeholders})
            ORDER BY tags.name COLLATE NOCASE
            """,
            task_ids,
        ).fetchall()
        result: dict[int, list[Tag]] = {task_id: [] for task_id in task_ids}
        for row in rows:
            result[row["task_id"]].append(
                Tag(
                    id=row["id"],
                    name=row["name"],
                    color_token=row["color_token"],
                    created_at=deserialize_datetime(row["created_at"]),
                    updated_at=deserialize_datetime(row["updated_at"]),
                )
            )
        return {task_id: tuple(tags) for task_id, tags in result.items()}

    def _load_recurrence_rules(self, rule_ids: list[int]) -> dict[int, RecurrenceRule]:
        if not rule_ids:
            return {}
        placeholders = ",".join("?" for _ in rule_ids)
        rows = self.connection.execute(
            f"SELECT * FROM recurrence_rules WHERE id IN ({placeholders})",
            rule_ids,
        ).fetchall()
        return {
            row["id"]: RecurrenceRule(
                id=row["id"],
                frequency=row["frequency"],
                interval_value=row["interval_value"],
                weekdays_csv=row["weekdays_csv"],
                month_mode=row["month_mode"],
                month_day=row["month_day"],
                week_of_month=row["week_of_month"],
                weekday=row["weekday"],
                end_kind=row["end_kind"],
                until_at=deserialize_datetime(row["until_at"]),
                occurrence_limit=row["occurrence_limit"],
                anchor_due_at=deserialize_datetime(row["anchor_due_at"]),
                generated_occurrence_count=row["generated_occurrence_count"],
                created_at=deserialize_datetime(row["created_at"]),
                updated_at=deserialize_datetime(row["updated_at"]),
            )
            for row in rows
        }

    def list_tasks(self, status_filter: str = "all", tag_ids: tuple[int, ...] = ()) -> list[Task]:
        where_clauses: list[str] = []
        params: list[object] = []
        now = self._now()

        if status_filter == "done":
            where_clauses.append("status = 'done'")
        elif status_filter == "today":
            where_clauses.append("status = 'pending'")
            where_clauses.append("date(due_at) = date(?)")
            params.append(serialize_datetime(now))
        elif status_filter == "overdue":
            where_clauses.append("status = 'pending'")
            where_clauses.append("due_at < ?")
            params.append(serialize_datetime(now))

        if tag_ids:
            placeholders = ",".join("?" for _ in tag_ids)
            where_clauses.append(
                f"""
                EXISTS (
                    SELECT 1
                    FROM task_tags tt
                    WHERE tt.task_id = tasks.id
                      AND tt.tag_id IN ({placeholders})
                )
                """
            )
            params.extend(tag_ids)

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        rows = self.connection.execute(
            f"""
            SELECT *
            FROM tasks
            {where_sql}
            ORDER BY
                CASE WHEN status = 'done' THEN 1 ELSE 0 END ASC,
                CASE WHEN due_at < ? AND status = 'pending' THEN 0 ELSE 1 END ASC,
                COALESCE(snooze_until, due_at) ASC,
                created_at ASC
            """,
            [*params, serialize_datetime(now)],
        ).fetchall()
        return self._hydrate_tasks(rows)

    def get_task(self, task_id: int) -> Task | None:
        row = self.connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        tasks = self._hydrate_tasks([row])
        return tasks[0]

    def add_task(self, title: str, due_at: datetime) -> Task:
        return self.save_task(TaskDraft(title=title, due_at=due_at))

    def update_task(self, task_id: int, title: str, due_at: datetime) -> Task | None:
        task = self.get_task(task_id)
        if task is None:
            return None

        recurrence = None
        if task.recurrence_rule is not None:
            recurrence = RecurrenceRuleDraft(
                frequency=task.recurrence_rule.frequency,
                interval_value=task.recurrence_rule.interval_value,
                weekdays=task.recurrence_rule.weekdays,
                month_mode=task.recurrence_rule.month_mode,
                month_day=task.recurrence_rule.month_day,
                week_of_month=task.recurrence_rule.week_of_month,
                weekday=task.recurrence_rule.weekday,
                end_kind=task.recurrence_rule.end_kind,
                until_at=task.recurrence_rule.until_at,
                occurrence_limit=task.recurrence_rule.occurrence_limit,
            )

        return self.save_task(
            TaskDraft(
                title=title,
                due_at=due_at,
                tag_names=task.tag_names,
                recurrence=recurrence,
            ),
            task_id,
        )

    def list_tags(self) -> list[Tag]:
        rows = self.connection.execute(
            "SELECT * FROM tags ORDER BY name COLLATE NOCASE ASC"
        ).fetchall()
        return [
            Tag(
                id=row["id"],
                name=row["name"],
                color_token=row["color_token"],
                created_at=deserialize_datetime(row["created_at"]),
                updated_at=deserialize_datetime(row["updated_at"]),
            )
            for row in rows
        ]

    def create_or_get_tag(self, name: str) -> Tag:
        cleaned = normalize_names([name])
        if not cleaned:
            raise ValueError("标签名称不能为空")

        existing = self.connection.execute(
            "SELECT * FROM tags WHERE lower(name) = lower(?)",
            (cleaned[0],),
        ).fetchone()
        if existing is not None:
            return Tag(
                id=existing["id"],
                name=existing["name"],
                color_token=existing["color_token"],
                created_at=deserialize_datetime(existing["created_at"]),
                updated_at=deserialize_datetime(existing["updated_at"]),
            )

        now = self._now()
        color_token = self._next_tag_color_token()
        cursor = self.connection.execute(
            """
            INSERT INTO tags (name, color_token, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                cleaned[0],
                color_token,
                serialize_datetime(now),
                serialize_datetime(now),
            ),
        )
        self.connection.commit()
        if cursor.lastrowid is None:
            return self.list_tags()[-1]
        return self.get_tag(cursor.lastrowid)

    def get_tag(self, tag_id: int) -> Tag | None:
        row = self.connection.execute("SELECT * FROM tags WHERE id = ?", (tag_id,)).fetchone()
        if row is None:
            return None
        return Tag(
            id=row["id"],
            name=row["name"],
            color_token=row["color_token"],
            created_at=deserialize_datetime(row["created_at"]),
            updated_at=deserialize_datetime(row["updated_at"]),
        )

    def delete_tag(self, tag_id: int) -> None:
        self.connection.execute("DELETE FROM task_tags WHERE tag_id = ?", (tag_id,))
        self.connection.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        self.connection.commit()

    def save_task(self, draft: TaskDraft, task_id: int | None = None) -> Task:
        now = self._now()
        with self.connection:
            existing = self.get_task(task_id) if task_id is not None else None
            recurrence_rule_id = self._save_recurrence_rule(
                existing.recurrence_rule_id if existing is not None else None,
                draft.recurrence,
                draft.due_at,
                now,
            )

            if existing is None:
                cursor = self.connection.execute(
                    """
                    INSERT INTO tasks (
                        title, due_at, status, snooze_until, last_notified_at,
                        recurrence_rule_id, generated_successor_task_id, spawned_from_task_id,
                        is_auto_generated, user_modified_after_generation, created_at, updated_at
                    )
                    VALUES (?, ?, 'pending', NULL, NULL, ?, NULL, NULL, 0, 0, ?, ?)
                    """,
                    (
                        draft.title.strip(),
                        serialize_datetime(draft.due_at),
                        recurrence_rule_id,
                        serialize_datetime(now),
                        serialize_datetime(now),
                    ),
                )
                task_id = cursor.lastrowid
            else:
                self.connection.execute(
                    """
                    UPDATE tasks
                    SET title = ?, due_at = ?, snooze_until = NULL, last_notified_at = NULL,
                        recurrence_rule_id = ?, user_modified_after_generation = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        draft.title.strip(),
                        serialize_datetime(draft.due_at),
                        recurrence_rule_id,
                        1 if existing.is_auto_generated else existing.user_modified_after_generation,
                        serialize_datetime(now),
                        task_id,
                    ),
                )

            tag_ids = self._resolve_tag_ids(draft.tag_names, now)
            self._assign_task_tags(task_id, tag_ids)

        return self.get_task(task_id)

    def set_task_done(self, task_id: int, done: bool) -> Task | None:
        task = self.get_task(task_id)
        if task is None:
            return None

        now = self._now()
        with self.connection:
            successor_id = task.generated_successor_task_id

            if done:
                if not task.is_done and task.recurrence_rule is not None and successor_id is None:
                    successor_id = self._generate_successor(task, now)

                self.connection.execute(
                    """
                    UPDATE tasks
                    SET status = 'done', snooze_until = NULL, last_notified_at = NULL,
                        generated_successor_task_id = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (successor_id, serialize_datetime(now), task_id),
                )
            else:
                if successor_id is not None:
                    successor = self.get_task(successor_id)
                    if (
                        successor is not None
                        and successor.spawned_from_task_id == task_id
                        and successor.is_auto_generated
                        and not successor.is_done
                        and not successor.user_modified_after_generation
                    ):
                        self._delete_task_internal(successor.id, adjust_parent=False, adjust_recurrence=True)
                        successor_id = None

                self.connection.execute(
                    """
                    UPDATE tasks
                    SET status = 'pending', snooze_until = NULL, last_notified_at = NULL,
                        generated_successor_task_id = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (successor_id, serialize_datetime(now), task_id),
                )

        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> None:
        with self.connection:
            self._delete_task_internal(task_id, adjust_parent=True, adjust_recurrence=False)

    def _delete_task_internal(self, task_id: int, adjust_parent: bool, adjust_recurrence: bool) -> None:
        task = self.get_task(task_id)
        if task is None:
            return

        if adjust_parent and task.spawned_from_task_id is not None:
            self.connection.execute(
                """
                UPDATE tasks
                SET generated_successor_task_id = NULL, updated_at = ?
                WHERE id = ?
                """,
                (serialize_datetime(self._now()), task.spawned_from_task_id),
            )

        if adjust_recurrence and task.recurrence_rule_id is not None:
            self.connection.execute(
                """
                UPDATE recurrence_rules
                SET generated_occurrence_count = CASE
                    WHEN generated_occurrence_count > 1 THEN generated_occurrence_count - 1
                    ELSE 1
                END,
                    updated_at = ?
                WHERE id = ?
                """,
                (serialize_datetime(self._now()), task.recurrence_rule_id),
            )

        self.connection.execute("DELETE FROM task_tags WHERE task_id = ?", (task_id,))
        self.connection.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def snooze_task(self, task_id: int, snooze_until: datetime) -> Task | None:
        now = self._now()
        self.connection.execute(
            """
            UPDATE tasks
            SET snooze_until = ?, last_notified_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (serialize_datetime(snooze_until), serialize_datetime(now), task_id),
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
            (serialize_datetime(stamp), serialize_datetime(stamp), task_id),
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
        return self._hydrate_tasks(rows)

    def load_settings(self) -> AppSettings:
        rows = self.connection.execute("SELECT key, value FROM settings").fetchall()
        data = {row["key"]: row["value"] for row in rows}
        return AppSettings(
            autostart_enabled=data.get("autostart_enabled", "true") == "true",
            always_on_top=data.get("always_on_top", "true") == "true",
            default_snooze_minutes=int(data.get("default_snooze_minutes", DEFAULT_SNOOZE_MINUTES)),
            poll_interval_seconds=int(data.get("poll_interval_seconds", DEFAULT_POLL_INTERVAL_SECONDS)),
            window_position=data.get("window_position") or None,
            theme_mode=data.get("theme_mode", "auto"),
            manual_theme_phase=data.get("manual_theme_phase", "day"),
            sunrise_start=data.get("sunrise_start", "06:00"),
            day_start=data.get("day_start", "08:00"),
            sunset_start=data.get("sunset_start", "17:30"),
            night_start=data.get("night_start", "20:00"),
            reduce_motion_enabled=data.get("reduce_motion_enabled", "false") == "true",
        )

    def save_settings(self, settings: AppSettings) -> None:
        items = {
            "autostart_enabled": "true" if settings.autostart_enabled else "false",
            "always_on_top": "true" if settings.always_on_top else "false",
            "default_snooze_minutes": str(settings.default_snooze_minutes),
            "poll_interval_seconds": str(settings.poll_interval_seconds),
            "window_position": settings.window_position or "",
            "theme_mode": settings.theme_mode,
            "manual_theme_phase": settings.manual_theme_phase,
            "sunrise_start": settings.sunrise_start,
            "day_start": settings.day_start,
            "sunset_start": settings.sunset_start,
            "night_start": settings.night_start,
            "reduce_motion_enabled": "true" if settings.reduce_motion_enabled else "false",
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
        tasks = self.list_tasks()
        payload = {
            "version": EXPORT_VERSION,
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
                    "recurrence_rule_id": task.recurrence_rule_id,
                    "generated_successor_task_id": task.generated_successor_task_id,
                    "spawned_from_task_id": task.spawned_from_task_id,
                    "is_auto_generated": task.is_auto_generated,
                    "user_modified_after_generation": task.user_modified_after_generation,
                    "created_at": serialize_datetime(task.created_at),
                    "updated_at": serialize_datetime(task.updated_at),
                }
                for task in tasks
            ],
            "tags": [asdict(tag) | {"created_at": serialize_datetime(tag.created_at), "updated_at": serialize_datetime(tag.updated_at)} for tag in self.list_tags()],
            "task_tags": self._export_task_tags(),
            "recurrence_rules": self._export_recurrence_rules(),
        }
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return target_path

    def _export_task_tags(self) -> list[dict[str, int]]:
        rows = self.connection.execute(
            "SELECT task_id, tag_id FROM task_tags ORDER BY task_id ASC, tag_id ASC"
        ).fetchall()
        return [{"task_id": row["task_id"], "tag_id": row["tag_id"]} for row in rows]

    def _export_recurrence_rules(self) -> list[dict[str, object]]:
        rows = self.connection.execute("SELECT * FROM recurrence_rules ORDER BY id ASC").fetchall()
        exported: list[dict[str, object]] = []
        for row in rows:
            exported.append(
                {
                    "id": row["id"],
                    "frequency": row["frequency"],
                    "interval_value": row["interval_value"],
                    "weekdays_csv": row["weekdays_csv"],
                    "month_mode": row["month_mode"],
                    "month_day": row["month_day"],
                    "week_of_month": row["week_of_month"],
                    "weekday": row["weekday"],
                    "end_kind": row["end_kind"],
                    "until_at": row["until_at"],
                    "occurrence_limit": row["occurrence_limit"],
                    "anchor_due_at": row["anchor_due_at"],
                    "generated_occurrence_count": row["generated_occurrence_count"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
        return exported

    def _save_recurrence_rule(
        self,
        existing_rule_id: int | None,
        draft: RecurrenceRuleDraft | None,
        due_at: datetime,
        now: datetime,
    ) -> int | None:
        if draft is None:
            return None

        payload = (
            draft.frequency,
            max(1, draft.interval_value),
            recurrence_to_csv(draft.weekdays),
            draft.month_mode,
            draft.month_day,
            draft.week_of_month,
            draft.weekday,
            draft.end_kind,
            serialize_datetime(draft.until_at),
            draft.occurrence_limit,
            serialize_datetime(due_at),
            serialize_datetime(now),
        )

        if existing_rule_id is None:
            cursor = self.connection.execute(
                """
                INSERT INTO recurrence_rules (
                    frequency, interval_value, weekdays_csv, month_mode, month_day,
                    week_of_month, weekday, end_kind, until_at, occurrence_limit,
                    anchor_due_at, generated_occurrence_count, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (*payload[:-1], serialize_datetime(now), payload[-1]),
            )
            return cursor.lastrowid

        self.connection.execute(
            """
            UPDATE recurrence_rules
            SET frequency = ?, interval_value = ?, weekdays_csv = ?, month_mode = ?, month_day = ?,
                week_of_month = ?, weekday = ?, end_kind = ?, until_at = ?, occurrence_limit = ?,
                anchor_due_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (*payload, existing_rule_id),
        )
        return existing_rule_id

    def _resolve_tag_ids(self, tag_names: tuple[str, ...], now: datetime) -> tuple[int, ...]:
        names = normalize_names(list(tag_names))
        if not names:
            return ()

        resolved: list[int] = []
        for name in names:
            row = self.connection.execute(
                "SELECT id FROM tags WHERE lower(name) = lower(?)",
                (name,),
            ).fetchone()
            if row is not None:
                resolved.append(row["id"])
                continue

            color_token = self._next_tag_color_token()
            cursor = self.connection.execute(
                """
                INSERT INTO tags (name, color_token, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    color_token,
                    serialize_datetime(now),
                    serialize_datetime(now),
                ),
            )
            resolved.append(cursor.lastrowid)
        return tuple(resolved)

    def _next_tag_color_token(self) -> str:
        count = self.connection.execute("SELECT COUNT(*) AS total FROM tags").fetchone()["total"]
        return TAG_COLOR_TOKENS[count % len(TAG_COLOR_TOKENS)]

    def _assign_task_tags(self, task_id: int, tag_ids: tuple[int, ...]) -> None:
        self.connection.execute("DELETE FROM task_tags WHERE task_id = ?", (task_id,))
        if tag_ids:
            self.connection.executemany(
                "INSERT INTO task_tags (task_id, tag_id) VALUES (?, ?)",
                [(task_id, tag_id) for tag_id in tag_ids],
            )

    def _generate_successor(self, task: Task, now: datetime) -> int | None:
        if task.recurrence_rule is None or task.recurrence_rule_id is None:
            return None

        candidate = next_due_at(task.due_at, task.recurrence_rule)
        if candidate is None:
            return None

        cursor = self.connection.execute(
            """
            INSERT INTO tasks (
                title, due_at, status, snooze_until, last_notified_at,
                recurrence_rule_id, generated_successor_task_id, spawned_from_task_id,
                is_auto_generated, user_modified_after_generation, created_at, updated_at
            )
            VALUES (?, ?, 'pending', NULL, NULL, ?, NULL, ?, 1, 0, ?, ?)
            """,
            (
                task.title,
                serialize_datetime(candidate),
                task.recurrence_rule_id,
                task.id,
                serialize_datetime(now),
                serialize_datetime(now),
            ),
        )
        successor_id = cursor.lastrowid
        if task.tags:
            self.connection.executemany(
                "INSERT INTO task_tags (task_id, tag_id) VALUES (?, ?)",
                [(successor_id, tag.id) for tag in task.tags],
            )
        self.connection.execute(
            """
            UPDATE recurrence_rules
            SET generated_occurrence_count = generated_occurrence_count + 1,
                updated_at = ?
            WHERE id = ?
            """,
            (serialize_datetime(now), task.recurrence_rule_id),
        )
        return successor_id
