import unittest
from datetime import date, datetime

from src.planner_store import DEFAULT_SETTINGS
from src.scheduling import free_intervals, generate_weekly_plans


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.courses = [{"id": 1, "name": "线性代数", "weekday": 1, "start": "10:00", "end": "12:00"}]

    def test_free_intervals_subtract_courses_and_plans(self):
        plans = [{"date": "2026-11-30", "start": "18:00", "end": "19:00"}]
        slots = free_intervals(date(2026, 11, 30), self.courses, plans, self.settings)
        self.assertEqual([(slot["start"], slot["end"]) for slot in slots], [
            ("08:00", "10:00"), ("12:00", "18:00"), ("19:00", "22:00"),
        ])

    def test_subjects_get_custom_tasks_without_mistakes(self):
        plans = generate_weekly_plans(
            self.courses, [], self.settings, ["数学分析", "几何"], date(2026, 11, 30),
            subject_minutes={"数学分析": 60, "几何": 30},
        )
        self.assertEqual([plan["course"] for plan in plans], ["数学分析", "几何"])
        self.assertEqual([(plan["start"], plan["end"]) for plan in plans], [
            ("08:00", "09:00"), ("09:10", "09:40"),
        ])
        self.assertTrue(all(plan["mistake_ids"] == [] for plan in plans))

    def test_total_duration_splits_into_multiple_blocks(self):
        plans = generate_weekly_plans(
            self.courses, [], self.settings, ["数学分析"], date(2026, 11, 30),
            subject_minutes={"数学分析": 60}, subject_blocks={"数学分析": 3},
        )
        self.assertEqual([(plan["start"], plan["end"]) for plan in plans], [
            ("08:00", "08:20"), ("08:30", "08:50"), ("09:00", "09:20"),
        ])
        self.assertEqual(sum(
            int(plan["end"][3:]) - int(plan["start"][3:]) for plan in plans
        ), 60)

    def test_split_rejects_blocks_below_ten_minutes(self):
        with self.assertRaises(ValueError):
            generate_weekly_plans(
                [], [], self.settings, ["数学分析"], date(2026, 11, 30),
                subject_minutes={"数学分析": 20}, subject_blocks={"数学分析": 3},
            )

    def test_same_subject_class_reduces_duration(self):
        courses = [{"id": 1, "name": "数学分析", "weekday": 1, "start": "10:00", "end": "12:00"}]
        plans = generate_weekly_plans(
            courses, [], self.settings, ["数学分析"], date(2026, 11, 30),
            subject_minutes={"数学分析": 60},
        )
        self.assertEqual((plans[0]["start"], plans[0]["end"]), ("08:00", "08:45"))

    def test_existing_subject_task_prevents_duplicate(self):
        existing = [{
            "mistake_ids": [], "course": "几何", "date": "2026-11-30",
            "start": "08:00", "end": "09:00", "source": "manual", "adjusted": True,
        }]
        plans = generate_weekly_plans(
            [], existing, self.settings, ["几何"], date(2026, 11, 30),
        )
        self.assertEqual(plans, [])

    def test_today_does_not_schedule_in_past(self):
        plans = generate_weekly_plans(
            [], [], self.settings, ["数学分析"], date(2026, 11, 30),
            now=datetime(2026, 11, 30, 21, 30),
        )
        self.assertEqual(plans[0]["date"], "2026-12-01")
        self.assertEqual(plans[0]["start"], "08:00")


if __name__ == "__main__":
    unittest.main()
