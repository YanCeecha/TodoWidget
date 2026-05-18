from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .constants import APP_NAME

APP_HOME_ENV = "TODO_WIDGET_HOME"
STARTUP_DIR_ENV = "TODO_WIDGET_STARTUP_DIR"


@dataclass(frozen=True, slots=True)
class AppPaths:
    app_home: Path
    db_path: Path
    exports_dir: Path
    startup_script_path: Path
    icon_path: Path


def _default_app_home() -> Path:
    override = os.getenv(APP_HOME_ENV)
    if override:
        return Path(override).expanduser().resolve()

    appdata = Path(os.environ.get("APPDATA", Path.home()))
    return (appdata / "TodoFloatingWidget").resolve()


def _default_startup_dir() -> Path:
    override = os.getenv(STARTUP_DIR_ENV)
    if override:
        return Path(override).expanduser().resolve()

    appdata = Path(os.environ.get("APPDATA", Path.home()))
    return (appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup").resolve()


def get_app_paths() -> AppPaths:
    app_home = _default_app_home()
    exports_dir = app_home / "exports"
    startup_script_path = _default_startup_dir() / f"{APP_NAME}.cmd"
    icon_path = app_home / "app_icon.ico"
    return AppPaths(
        app_home=app_home,
        db_path=app_home / "todo_widget.db",
        exports_dir=exports_dir,
        startup_script_path=startup_script_path,
        icon_path=icon_path,
    )


def ensure_app_paths(paths: AppPaths) -> None:
    paths.app_home.mkdir(parents=True, exist_ok=True)
    paths.exports_dir.mkdir(parents=True, exist_ok=True)
    paths.startup_script_path.parent.mkdir(parents=True, exist_ok=True)

