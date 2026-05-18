from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from todo_widget.autostart import AutostartManager, build_launch_command


class AutostartManagerTests(unittest.TestCase):
    def test_build_launch_command_for_source_mode_uses_main_script(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            command = build_launch_command(project_root)
            self.assertIn("main.py", command)

    def test_enabling_and_disabling_autostart_writes_startup_script(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            startup_script = Path(temp_dir) / "Todo.cmd"
            manager = AutostartManager(startup_script, Path(temp_dir))

            manager.set_enabled(True)
            self.assertTrue(startup_script.exists())
            self.assertIn("start", startup_script.read_text(encoding="utf-8"))

            manager.set_enabled(False)
            self.assertFalse(startup_script.exists())

    def test_build_launch_command_for_frozen_mode_uses_executable(self) -> None:
        with mock.patch("todo_widget.autostart.sys.frozen", True, create=True):
            with mock.patch("todo_widget.autostart.sys.executable", "C:/Apps/TodoWidget.exe"):
                command = build_launch_command(Path.cwd())
        self.assertEqual(command, '"C:\\Apps\\TodoWidget.exe"')


if __name__ == "__main__":
    unittest.main()

