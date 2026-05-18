from __future__ import annotations

import sys
import tkinter as tk

from .theme import ThemePalette

try:
    import pywinstyles
except Exception:  # pragma: no cover - optional dependency
    pywinstyles = None


def supports_system_material() -> bool:
    return sys.platform == "win32" and sys.getwindowsversion().build >= 22000 and pywinstyles is not None


class WindowsSurfaceStyler:
    def __init__(self) -> None:
        self.is_supported = supports_system_material()

    def apply(self, window: tk.Misc, palette: ThemePalette) -> bool:
        if not self.is_supported or pywinstyles is None:
            return False

        try:
            pywinstyles.apply_style(window, "mica" if palette.phase != "night" else "dark")
            pywinstyles.change_header_color(window, palette.shell)
            pywinstyles.change_border_color(window, palette.shell_border)
            pywinstyles.change_title_color(window, palette.text)
            return True
        except Exception:
            return False
