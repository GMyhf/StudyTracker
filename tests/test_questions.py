import unittest

from src.questions import split_questions


class QuestionSplitTests(unittest.TestCase):
    def test_common_number_formats(self):
        questions, warnings = split_questions([
            "1. 求矩阵的特征值\n2、证明数列收敛\n（3）计算下列积分\n第4题 求矩阵的秩",
        ])
        self.assertEqual(len(questions), 4)
        self.assertTrue(questions[0].startswith("1."))
        self.assertTrue(questions[1].startswith("2、"))
        self.assertTrue(questions[2].startswith("（3）"))
        self.assertTrue(questions[3].startswith("第4题"))
        self.assertEqual(warnings, [])

    def test_decimal_is_not_question_number(self):
        questions, warnings = split_questions(["1.25 是一个小数\n这一段没有题号"])
        self.assertEqual(len(questions), 1)
        self.assertIn("1.25", questions[0])
        self.assertIn("未检测到明确题号", warnings[0])

    def test_question_can_continue_on_next_page(self):
        questions, _ = split_questions([
            "1. 第一题\n第一问",
            "这是上一题的续页\n2. 第二题",
        ])
        self.assertEqual(len(questions), 2)
        self.assertIn("这是上一题的续页", questions[0])
        self.assertEqual(questions[1], "2. 第二题")

    def test_prefix_is_preserved_with_warning(self):
        questions, warnings = split_questions(["线性代数练习\n1. 求特征值"])
        self.assertEqual(len(questions), 1)
        self.assertIn("线性代数练习", questions[0])
        self.assertTrue(any("未编号内容" in warning for warning in warnings))

    def test_empty_input(self):
        self.assertEqual(split_questions(["", "\n"]), ([], []))


if __name__ == "__main__":
    unittest.main()
