from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from todo_widget.models import RecurrenceRuleDraft, TaskDraft
from todo_widget.storage import TaskRepository


class TaskRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "todo_widget.db"
        self.repository = TaskRepository(self.database_path)

    def tearDown(self) -> None:
        self.repository.close()
        self.temp_dir.cleanup()

    def test_add_and_list_tasks(self) -> None:
        due_at = datetime.now().replace(microsecond=0) + timedelta(hours=2)
        created = self.repository.add_task("write tests", due_at)

        tasks = self.repository.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].title, "write tests")
        self.assertEqual(tasks[0].id, created.id)

    def test_due_tasks_only_returns_pending_unnotified_items(self) -> None:
        due_at = datetime.now().replace(microsecond=0) - timedelta(minutes=2)
        task = self.repository.add_task("notify now", due_at)

        due_tasks = self.repository.due_tasks()
        self.assertEqual([item.id for item in due_tasks], [task.id])

        self.repository.mark_notified(task.id)
        self.assertEqual(self.repository.due_tasks(), [])

    def test_snooze_task_delays_future_reminder(self) -> None:
        task = self.repository.add_task("delay reminder", datetime.now().replace(microsecond=0) - timedelta(minutes=1))
        self.repository.snooze_task(task.id, datetime.now().replace(microsecond=0) + timedelta(minutes=10))

        due_tasks = self.repository.due_tasks()
        self.assertEqual(due_tasks, [])

    def test_export_json_includes_version_tags_and_rules(self) -> None:
        self.repository.save_task(
            TaskDraft(
                title="export one",
                due_at=datetime.now().replace(microsecond=0) + timedelta(hours=1),
                tag_names=("work", "focus"),
                recurrence=RecurrenceRuleDraft(frequency="daily", occurrence_limit=3, end_kind="count"),
            )
        )
        export_path = Path(self.temp_dir.name) / "backup" / "tasks.json"

        exported = self.repository.export_json(export_path)
        payload = json.loads(exported.read_text(encoding="utf-8"))

        self.assertEqual(exported, export_path)
        self.assertEqual(payload["version"], 2)
        self.assertEqual(len(payload["tasks"]), 1)
        self.assertEqual(len(payload["tags"]), 2)
        self.assertEqual(len(payload["recurrence_rules"]), 1)
        self.assertIn("task_tags", payload)

    def test_recurring_task_generates_successor_and_undo_rolls_back(self) -> None:
        task = self.repository.save_task(
            TaskDraft(
                title="daily standup",
                due_at=datetime(2026, 5, 18, 9, 0),
                tag_names=("work", "team"),
                recurrence=RecurrenceRuleDraft(
                    frequency="daily",
                    interval_value=1,
                    end_kind="count",
                    occurrence_limit=3,
                ),
            )
        )

        completed = self.repository.set_task_done(task.id, True)
        tasks = self.repository.list_tasks()
        successor = next(item for item in tasks if item.spawned_from_task_id == task.id)

        self.assertIsNotNone(completed)
        self.assertEqual(len(tasks), 2)
        self.assertTrue(successor.is_auto_generated)
        self.assertEqual(successor.due_at, datetime(2026, 5, 19, 9, 0))
        self.assertEqual(set(successor.tag_names), {"work", "team"})

        self.repository.set_task_done(task.id, False)
        remaining = self.repository.list_tasks()

        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].id, task.id)
        self.assertFalse(remaining[0].is_done)

    def test_tag_filter_uses_or_semantics(self) -> None:
        self.repository.save_task(TaskDraft(title="work item", due_at=datetime(2026, 5, 18, 9, 0), tag_names=("work",)))
        self.repository.save_task(TaskDraft(title="home item", due_at=datetime(2026, 5, 18, 10, 0), tag_names=("home",)))
        self.repository.save_task(
            TaskDraft(title="mixed item", due_at=datetime(2026, 5, 18, 11, 0), tag_names=("work", "home"))
        )

        tags = {tag.name: tag.id for tag in self.repository.list_tags()}
        filtered = self.repository.list_tasks(tag_ids=(tags["work"], tags["home"]))
        work_only = self.repository.list_tasks(tag_ids=(tags["work"],))

        self.assertEqual(len(filtered), 3)
        self.assertEqual(len(work_only), 2)

    def test_migrates_legacy_database_without_losing_tasks(self) -> None:
        self.repository.close()
        legacy_db = Path(self.temp_dir.name) / "legacy.db"
        connection = sqlite3.connect(legacy_db)
        connection.executescript(
            """
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                snooze_until TEXT,
                last_notified_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        connection.execute(
            """
            INSERT INTO tasks (title, due_at, status, snooze_until, last_notified_at, created_at, updated_at)
            VALUES (?, ?, 'pending', NULL, NULL, ?, ?)
            """,
            ("legacy task", "2026-05-18 09:00:00", "2026-05-17 09:00:00", "2026-05-17 09:00:00"),
        )
        connection.commit()
        connection.close()

        self.repository = TaskRepository(legacy_db)
        tasks = self.repository.list_tasks()
        columns = {row["name"] for row in self.repository.connection.execute("PRAGMA table_info(tasks)").fetchall()}

        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].title, "legacy task")
        self.assertIn("recurrence_rule_id", columns)
        self.assertIn("generated_successor_task_id", columns)


if __name__ == "__main__":
    unittest.main()
