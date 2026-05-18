from __future__ import annotations

from typing import Callable

import pystray
from PIL import Image, ImageDraw

from .constants import APP_NAME

TrayCallback = Callable[[str], None]


def _build_tray_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    drawer = ImageDraw.Draw(image)
    drawer.rounded_rectangle((6, 6, 58, 58), radius=16, fill=(31, 111, 235, 255))
    drawer.rectangle((20, 14, 44, 22), fill=(255, 255, 255, 255))
    drawer.rectangle((18, 28, 46, 34), fill=(255, 255, 255, 255))
    drawer.rectangle((18, 40, 38, 46), fill=(255, 255, 255, 255))
    return image


class TrayController:
    def __init__(self, callback: TrayCallback) -> None:
        self.callback = callback
        self.icon = pystray.Icon(
            "todo_widget",
            _build_tray_image(),
            APP_NAME,
            menu=pystray.Menu(
                pystray.MenuItem("显示 / 隐藏", self._wrap("toggle")),
                pystray.MenuItem("导出数据", self._wrap("export")),
                pystray.MenuItem("退出应用", self._wrap("quit")),
            ),
        )

    def _wrap(self, action: str):
        def handler(icon: pystray.Icon, item: pystray.MenuItem) -> None:
            _ = (icon, item)
            self.callback(action)

        return handler

    def run(self) -> None:
        self.icon.run_detached()

    def stop(self) -> None:
        self.icon.stop()

