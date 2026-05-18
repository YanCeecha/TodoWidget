from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import datetime

from todo_widget.models import AppSettings
from todo_widget.theme import ThemeController


class ThemeControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = AppSettings(
            sunrise_start="06:00",
            day_start="08:00",
            sunset_start="17:30",
            night_start="20:00",
        )
        self.controller = ThemeController(self.settings)

    def test_automatic_phase_selection_uses_four_time_ranges(self) -> None:
        self.assertEqual(self.controller.active_phase(datetime(2026, 5, 18, 6, 30)), "sunrise")
        self.assertEqual(self.controller.active_phase(datetime(2026, 5, 18, 8, 10)), "day")
        self.assertEqual(self.controller.active_phase(datetime(2026, 5, 18, 18, 0)), "sunset")
        self.assertEqual(self.controller.active_phase(datetime(2026, 5, 18, 21, 0)), "night")

    def test_next_transition_returns_next_phase_boundary(self) -> None:
        phase, starts_at = self.controller.next_transition(datetime(2026, 5, 18, 7, 0))
        self.assertEqual(phase, "day")
        self.assertEqual(starts_at, datetime(2026, 5, 18, 8, 0))

    def test_manual_theme_mode_returns_manual_label(self) -> None:
        manual_settings = replace(self.settings, theme_mode="manual", manual_theme_phase="sunset")
        manual_controller = ThemeController(manual_settings)

        self.assertEqual(manual_controller.active_phase(datetime(2026, 5, 18, 9, 0)), "sunset")
        self.assertEqual(manual_controller.transition_label(datetime(2026, 5, 18, 9, 0)), "手动主题 · 日落")


if __name__ == "__main__":
    unittest.main()
