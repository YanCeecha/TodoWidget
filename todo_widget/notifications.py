from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs

import winreg
from PIL import Image, ImageDraw
from windows_toasts import InteractableWindowsToaster, Toast, ToastActivatedEventArgs, ToastButton

from .constants import APP_ID, APP_NAME
from .models import Task
from .paths import AppPaths
from .recurrence import describe_recurrence
from .utils import format_display_datetime

ToastActionHandler = Callable[[str, int | None], None]


def _ensure_notification_icon(icon_path: Path) -> None:
    if icon_path.exists():
        return

    icon_path.parent.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGBA", (256, 256), (28, 120, 255, 255))
    drawer = ImageDraw.Draw(canvas)
    drawer.rounded_rectangle((24, 24, 232, 232), radius=48, fill=(17, 77, 178, 255))
    drawer.rectangle((78, 74, 178, 190), fill=(255, 255, 255, 255))
    drawer.rectangle((96, 42, 112, 84), fill=(255, 255, 255, 255))
    drawer.rectangle((144, 42, 160, 84), fill=(255, 255, 255, 255))
    drawer.line((94, 118, 160, 118), fill=(17, 77, 178, 255), width=10)
    drawer.line((94, 150, 160, 150), fill=(17, 77, 178, 255), width=10)
    drawer.line((94, 182, 142, 182), fill=(17, 77, 178, 255), width=10)
    canvas.save(icon_path, format="ICO")


def _register_aumid(app_id: str, app_name: str, icon_path: Path) -> None:
    winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
    key_path = f"SOFTWARE\\Classes\\AppUserModelId\\{app_id}"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path) as master_key:
        winreg.SetValueEx(master_key, "DisplayName", 0, winreg.REG_SZ, app_name)
        winreg.SetValueEx(master_key, "IconUri", 0, winreg.REG_SZ, str(icon_path.resolve()))


class WindowsNotifier:
    def __init__(self, paths: AppPaths, action_handler: ToastActionHandler) -> None:
        self.paths = paths
        self.action_handler = action_handler
        _ensure_notification_icon(paths.icon_path)
        _register_aumid(APP_ID, APP_NAME, paths.icon_path)
        self.toaster = InteractableWindowsToaster(APP_NAME, notifierAUMID=APP_ID)

    def show_task_due(self, task: Task, snooze_minutes: int = 10) -> bool:
        trigger_time = task.snooze_until or task.due_at
        subtitle = f"提醒时间：{format_display_datetime(trigger_time)}"
        title = task.title
        description = f"原截止：{format_display_datetime(task.due_at)}"
        if task.recurrence_rule is not None:
            description = f"{description} · {describe_recurrence(task.recurrence_rule)}"

        toast = Toast(
            [title, subtitle, description],
            attribution_text=APP_NAME,
            expiration_time=datetime.now() + timedelta(hours=1),
            on_activated=self._handle_activation,
        )
        toast.AddAction(ToastButton("完成", self._build_arguments("complete", task.id)))
        toast.AddAction(ToastButton(f"贪睡 {snooze_minutes} 分钟", self._build_arguments("snooze", task.id)))
        toast.AddAction(ToastButton("打开应用", self._build_arguments("open", task.id)))

        try:
            self.toaster.show_toast(toast)
        except Exception:
            return False
        return True

    def shutdown(self) -> None:
        try:
            if hasattr(self.toaster, "clear_scheduled_toasts"):
                self.toaster.clear_scheduled_toasts()
            self.toaster.clear_toasts()
        except Exception:
            pass

    def _build_arguments(self, action: str, task_id: int) -> str:
        return f"action={action}&task_id={task_id}"

    def _handle_activation(self, event: ToastActivatedEventArgs) -> None:
        if not event.arguments:
            self.action_handler("open", None)
            return

        values = parse_qs(event.arguments)
        action = values.get("action", ["open"])[0]
        task_value = values.get("task_id", [None])[0]
        task_id = int(task_value) if task_value is not None else None
        self.action_handler(action, task_id)
