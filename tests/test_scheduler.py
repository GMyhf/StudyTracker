import unittest
from datetime import date

from src.scheduler import week_dates, week_start


class WeekTests(unittest.TestCase):
    def test_week_start_is_monday(self):
        self.assertEqual(week_start(date(2026, 11, 30)), date(2026, 11, 30))
        self.assertEqual(week_start(date(2026, 12, 6)), date(2026, 11, 30))

    def test_week_dates_cover_monday_to_sunday(self):
        days = week_dates(date(2026, 12, 2))
        self.assertEqual(days[0], date(2026, 11, 30))
        self.assertEqual(days[-1], date(2026, 12, 6))
        self.assertEqual(len(days), 7)


if __name__ == "__main__":
    unittest.main()
