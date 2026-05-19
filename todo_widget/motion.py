from __future__ import annotations

import tkinter as tk
from collections.abc import Callable


class MotionController:
    def __init__(self, host: tk.Misc, enabled: bool = True) -> None:
        self.host = host
        self.enabled = enabled
        self._job_ids: list[str] = []
        self._jobs_by_key: dict[str, list[str]] = {}

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def cancel(self, key: str) -> None:
        jobs = self._jobs_by_key.pop(key, [])
        while jobs:
            job = jobs.pop()
            try:
                self.host.after_cancel(job)
            except Exception:
                continue

    def cancel_all(self) -> None:
        for key in list(self._jobs_by_key):
            self.cancel(key)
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
        key: str | None = None,
    ) -> None:
        if key is not None:
            self.cancel(key)

        if not self.enabled or duration_ms <= 0:
            update(1.0)
            if complete is not None:
                complete()
            return

        frame_count = steps or max(2, duration_ms // 16)
        interval_ms = max(8, duration_ms // frame_count)
        job_ids: list[str] = []
        if key is not None:
            self._jobs_by_key[key] = job_ids

        def tick(index: int) -> None:
            progress = index / frame_count
            update(progress)
            if index >= frame_count:
                if key is not None and self._jobs_by_key.get(key) is job_ids:
                    self._jobs_by_key.pop(key, None)
                if complete is not None:
                    complete()
                return
            job = self.host.after(interval_ms, tick, index + 1)
            job_ids.append(job)
            if key is None:
                self._job_ids.append(job)

        tick(0)
