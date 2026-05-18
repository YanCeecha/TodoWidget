from __future__ import annotations

import tkinter as tk
from collections.abc import Callable


class MotionController:
    def __init__(self, host: tk.Misc, enabled: bool = True) -> None:
        self.host = host
        self.enabled = enabled
        self._job_ids: list[str] = []

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def cancel_all(self) -> None:
        while self._job_ids:
            job = self._job_ids.pop()
            try:
                self.host.after_cancel(job)
            except Exception:
                continue

    def animate(
        self,
        duration_ms: int,
        update: Callable[[float], None],
        complete: Callable[[], None] | None = None,
        steps: int | None = None,
    ) -> None:
        if not self.enabled or duration_ms <= 0:
            update(1.0)
            if complete is not None:
                complete()
            return

        frame_count = steps or max(2, duration_ms // 16)
        interval_ms = max(8, duration_ms // frame_count)

        def tick(index: int) -> None:
            progress = index / frame_count
            update(progress)
            if index >= frame_count:
                if complete is not None:
                    complete()
                return
            job = self.host.after(interval_ms, tick, index + 1)
            self._job_ids.append(job)

        tick(0)
