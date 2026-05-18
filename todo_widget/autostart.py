from __future__ import annotations

import sys
from pathlib import Path


def build_launch_command(project_root: Path) -> str:
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        return f'"{executable}"'

    python_executable = Path(sys.executable).resolve()
    pythonw_executable = python_executable.with_name("pythonw.exe")
    interpreter = pythonw_executable if pythonw_executable.exists() else python_executable
    main_script = (project_root / "main.py").resolve()
    return f'"{interpreter}" "{main_script}"'


class AutostartManager:
    def __init__(self, startup_script_path: Path, project_root: Path) -> None:
        self.startup_script_path = startup_script_path
        self.project_root = project_root

    def is_enabled(self) -> bool:
        return self.startup_script_path.exists()

    def set_enabled(self, enabled: bool) -> None:
        if enabled:
            self._write_script()
            return

        if self.startup_script_path.exists():
            self.startup_script_path.unlink()

    def _write_script(self) -> None:
        self.startup_script_path.parent.mkdir(parents=True, exist_ok=True)
        launch_command = build_launch_command(self.project_root)
        script = "\n".join(
            [
                "@echo off",
                f"start \"\" {launch_command}",
            ]
        )
        self.startup_script_path.write_text(script, encoding="utf-8")

