import io
import unittest

import openpyxl

from src.timetable import parse_excel, parse_grid, parse_period_label, parse_time_range


class TimetableTests(unittest.TestCase):
    def test_time_range(self):
        self.assertEqual(parse_time_range("08:00—09:50"), ("08:00", "09:50"))
        self.assertEqual(parse_time_range("1-2节"), ("", ""))

    def test_chinese_period_labels(self):
        self.assertEqual(parse_period_label("第一节"), (1, 1))
        self.assertEqual(parse_period_label("第十二节"), (12, 12))
        self.assertEqual(parse_period_label("1-2节"), (1, 2))

    def test_consecutive_courses_merge_and_remove_location(self):
        rows = [
            ["节数", "星期一", "星期二"],
            ["第一节", "数分（I）理教107", "英语 二教412"],
            ["第二节", "数分（1）理教107", "英语 二教412"],
        ]
        courses, warnings = parse_grid(rows)
        self.assertEqual(len(courses), 2)
        self.assertEqual(courses[0]["name"], "数分（I）")
        self.assertEqual(courses[0]["period_start"], 1)
        self.assertEqual(courses[0]["period_end"], 2)
        self.assertEqual(courses[1]["name"], "英语")
        self.assertTrue(any("手动补充" in warning for warning in warnings))

    def test_standard_grid(self):
        rows = [
            ["时间", "星期一", "星期二", "星期三"],
            ["08:00-09:50", "数学分析\n张老师", "", "线性代数"],
            ["1-2节", "", "程序设计", ""],
        ]
        courses, warnings = parse_grid(rows)
        self.assertEqual(len(courses), 3)
        self.assertEqual(courses[0], {
            "name": "数学分析", "weekday": 1, "start": "08:00", "end": "09:50",
        })
        self.assertTrue(any("手动补充" in warning for warning in warnings))

    def test_xlsx_and_merged_cells(self):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["时间", "星期一", "星期二"])
        sheet.append(["08:00-09:50", "数学分析", None])
        sheet.merge_cells("B2:C2")
        output = io.BytesIO()
        workbook.save(output)
        workbook.close()
        courses, _ = parse_excel(output.getvalue())
        self.assertEqual([(course["name"], course["weekday"]) for course in courses], [
            ("数学分析", 1), ("数学分析", 2),
        ])


if __name__ == "__main__":
    unittest.main()
