from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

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
        created = self.repository.add_task("写测试", due_at)

        tasks = self.repository.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].title, "写测试")
        self.assertEqual(tasks[0].id, created.id)

    def test_due_tasks_only_returns_pending_unnotified_items(self) -> None:
        due_at = datetime.now().replace(microsecond=0) - timedelta(minutes=2)
        task = self.repository.add_task("立刻提醒", due_at)

        due_tasks = self.repository.due_tasks()
        self.assertEqual([item.id for item in due_tasks], [task.id])

        self.repository.mark_notified(task.id)
        self.assertEqual(self.repository.due_tasks(), [])

    def test_snooze_task_delays_future_reminder(self) -> None:
        task = self.repository.add_task("延后提醒", datetime.now().replace(microsecond=0) - timedelta(minutes=1))
        self.repository.snooze_task(task.id, datetime.now().replace(microsecond=0) + timedelta(minutes=10))

        due_tasks = self.repository.due_tasks()
        self.assertEqual(due_tasks, [])

    def test_export_json_includes_tasks_and_settings(self) -> None:
        self.repository.add_task("导出一条", datetime.now().replace(microsecond=0) + timedelta(hours=1))
        export_path = Path(self.temp_dir.name) / "backup" / "tasks.json"

        exported = self.repository.export_json(export_path)
        payload = json.loads(exported.read_text(encoding="utf-8"))

        self.assertEqual(exported, export_path)
        self.assertEqual(len(payload["tasks"]), 1)
        self.assertIn("settings", payload)


if __name__ == "__main__":
    unittest.main()
