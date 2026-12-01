import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.storage import MistakeStore


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "mistakes.json"
        self.store = MistakeStore(self.path)

    def tearDown(self):
        self.temporary.cleanup()

    def add(self, problem="求矩阵的特征值", today=date(2026, 11, 30), knowledge="特征值"):
        return self.store.add(problem, "线性代数", knowledge, "计算失误", today)

    def test_add_and_reload(self):
        item = self.add()
        reloaded = MistakeStore(self.path).list()
        self.assertEqual(len(reloaded), 1)
        self.assertEqual(reloaded[0].id, item.id)
        self.assertEqual(reloaded[0].problem, "求矩阵的特征值")
        self.assertEqual(reloaded[0].created_date, "2026-11-30")
        self.assertNotIn("due_date", reloaded[0].to_dict())

    def test_empty_problem_is_rejected(self):
        with self.assertRaises(ValueError):
            self.add("   ")

    def test_search_covers_knowledge_point(self):
        self.add(knowledge="特征值")
        self.add(problem="证明数列收敛", knowledge="数列极限")
        self.assertEqual([item.problem for item in self.store.list("特征值")], ["求矩阵的特征值"])
        self.assertEqual(self.store.list("不存在"), [])

    def test_legacy_history_is_preserved_without_periodic_schedule(self):
        self.path.write_text(json.dumps([{
            "id": 1, "problem": "旧题", "course": "", "knowledge_point": "",
            "error_reason": "", "created_date": "2026-11-01", "stage": 3,
            "due_date": "2026-11-20", "reviews": [{"date": "2026-11-02", "passed": True}],
        }]), encoding="utf-8")
        item = self.store.list()[0]
        self.assertEqual(item.reviews, [{"date": "2026-11-02", "passed": True}])
        self.assertNotIn("stage", item.to_dict())
        self.store.update(item.id, {"course": "几何", "knowledge_point": "交比", "error_reason": "计算失误"})
        saved = json.loads(self.path.read_text(encoding="utf-8"))[0]
        self.assertEqual(len(saved["reviews"]), 1)
        self.assertNotIn("due_date", saved)

    def test_delete(self):
        item = self.add()
        self.store.delete(item.id)
        self.assertEqual(self.store.list(), [])
        with self.assertRaises(KeyError):
            self.store.delete(item.id)

    def test_update_metadata_preserves_problem_and_history(self):
        item = self.add(knowledge="")
        updated = self.store.update(item.id, {
            "course": "高等代数", "knowledge_point": "矩阵", "error_reason": "概念不清",
        })
        self.assertEqual(updated.problem, item.problem)
        self.assertEqual(updated.created_date, item.created_date)
        reloaded = MistakeStore(self.path).list()[0]
        self.assertEqual(reloaded.course, "高等代数")
        self.assertEqual(reloaded.knowledge_point, "矩阵")
        self.assertEqual(reloaded.error_reason, "概念不清")

    def test_update_rejects_invalid_metadata(self):
        item = self.add()
        with self.assertRaises(ValueError):
            self.store.update(item.id, {"course": [], "knowledge_point": "", "error_reason": ""})
        self.assertEqual(self.store.list()[0].course, "线性代数")

    def test_empty_file_is_treated_as_empty_collection(self):
        self.path.write_text("", encoding="utf-8")
        self.assertEqual(self.store.list(), [])

    def test_malformed_json_is_not_overwritten(self):
        self.path.write_text("not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.store.list()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "not json")

    def test_add_many_saves_all_selected_items(self):
        records = [
            {"problem": "第一题", "course": "数学分析", "knowledge_point": "极限", "error_reason": "概念不清"},
            {"problem": "第二题", "course": "数学分析", "knowledge_point": "极限", "error_reason": "计算失误"},
        ]
        added = self.store.add_many(records, date(2026, 11, 30))
        self.assertEqual([item.id for item in added], [1, 2])
        self.assertEqual(len(MistakeStore(self.path).list()), 2)

    def test_add_many_rejects_empty_selection(self):
        with self.assertRaises(ValueError):
            self.store.add_many([], date(2026, 11, 30))

    def test_invalid_batch_does_not_save_partial_results(self):
        self.add()
        records = [
            {"problem": "有效题", "course": "", "knowledge_point": "", "error_reason": ""},
            {"problem": " ", "course": "", "knowledge_point": "", "error_reason": ""},
        ]
        with self.assertRaises(ValueError):
            self.store.add_many(records, date(2026, 11, 30))
        self.assertEqual(len(self.store.list()), 1)

    def test_stats(self):
        self.add(today=date(2026, 11, 29))
        self.add("第二题")
        self.assertEqual(self.store.stats(), {"total": 2, "reviews": 0})


if __name__ == "__main__":
    unittest.main()
