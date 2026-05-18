from __future__ import annotations

import unittest
from datetime import datetime

from todo_widget.models import RecurrenceRule
from todo_widget.recurrence import describe_recurrence, next_due_at


class RecurrenceTests(unittest.TestCase):
    def test_weekly_recurrence_respects_selected_weekdays(self) -> None:
        rule = RecurrenceRule(
            id=1,
            frequency="weekly",
            interval_value=1,
            weekdays_csv="0,2",
            anchor_due_at=datetime(2026, 5, 18, 9, 0),
        )

        result = next_due_at(datetime(2026, 5, 18, 9, 0), rule)
        self.assertEqual(result, datetime(2026, 5, 20, 9, 0))

    def test_monthly_last_weekday_rule_calculates_next_month(self) -> None:
        rule = RecurrenceRule(
            id=2,
            frequency="monthly",
            interval_value=1,
            month_mode="nth_weekday",
            week_of_month=-1,
            weekday=0,
            anchor_due_at=datetime(2026, 1, 26, 9, 0),
        )

        result = next_due_at(datetime(2026, 1, 26, 9, 0), rule)
        self.assertEqual(result, datetime(2026, 2, 23, 9, 0))

    def test_describe_recurrence_generates_human_readable_text(self) -> None:
        rule = RecurrenceRule(
            id=3,
            frequency="monthly",
            interval_value=1,
            month_mode="day_of_month",
            month_day=15,
        )

        self.assertEqual(describe_recurrence(rule), "每月 15 号")


if __name__ == "__main__":
    unittest.main()
