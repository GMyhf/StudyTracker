import io
import unittest
from unittest.mock import patch

import openpyxl
from PIL import Image, ImageDraw

from src.timetable import parse_excel, parse_grid, parse_image, parse_period_label, parse_time_range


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

    def test_dark_color_blocks_with_separate_clock_rows(self):
        image = Image.new("RGB", (900, 650), (10, 10, 15))
        draw = ImageDraw.Draw(image)
        colors = {
            "discrete": (220, 180, 70),
            "math_full": (70, 140, 200),
            "math_empty": (90, 170, 100),
            "ai": (220, 130, 90),
        }
        blocks = [
            (180, 332, 507, colors["discrete"]),
            (280, 165, 335, colors["math_full"]),
            (480, 165, 335, colors["math_empty"]),
            (580, 332, 607, colors["ai"]),
        ]
        for center, top, bottom, color in blocks:
            draw.rectangle((center - 45, top, center + 45, bottom), fill=color)

        def element(text, x, y, x2, y2):
            return {"text": text, "x": x, "y": y, "x2": x2, "y2": y2}

        elements = [
            element(f"周{day}", 180 + (day - 1) * 100 - 25, 100, 180 + (day - 1) * 100 + 25, 130)
            for day in (2, 3, 4, 5, 6, 7)
        ]
        for text, top, bottom in [
            ("07:00", 200, 225), ("07:45", 230, 255),
            ("07:60", 270, 295), ("08:45", 300, 325),
            ("09:00", 370, 395), ("09:45", 400, 425),
            ("10:00", 440, 465), ("10:45", 470, 495),
            ("11:00", 540, 565), ("11:45", 570, 595),
        ]:
            elements.append(element(text, 20, top, 90, bottom))

        lines_by_color = {
            colors["discrete"]: ["示例课", "程01班", "@测试楼101"],
            colors["math_full"]: ["高等数", "学", "(—)", "01班@", "测试楼202"],
            colors["math_empty"]: ["高等数", "学", "()", "01班@", "测试楼202"],
            colors["ai"]: ["拓展课", "程", "01班@", "测试楼303"],
        }

        def read_lines(block):
            color = tuple(int(value) for value in block[block.shape[0] // 2, block.shape[1] // 2])
            return lines_by_color[color]

        output = io.BytesIO()
        image.save(output, format="PNG")
        with patch("src.timetable.recognize_elements", return_value=elements), patch(
            "src.timetable.recognize_light_text_lines", side_effect=read_lines,
        ):
            courses, warnings = parse_image(output.getvalue())

        self.assertEqual([
            (
                course["name"], course["weekday"], course["start"], course["end"],
                course["period_start"], course["period_end"],
            )
            for course in courses
        ], [
            ("示例课程", 1, "09:00", "10:45", 3, 4),
            ("高等数学（一）", 2, "07:00", "08:45", 1, 2),
            ("高等数学（一）", 4, "07:00", "08:45", 1, 2),
            ("拓展课程", 5, "09:00", "11:45", 3, 5),
        ])
        self.assertTrue(any("深色" in warning for warning in warnings))


if __name__ == "__main__":
    unittest.main()
