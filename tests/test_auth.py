import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.auth import AccountStore, SessionStore
from src.planner_store import PlannerStore
from src.storage import MistakeStore


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.mistakes_path = self.root / "data" / "mistakes.json"
        self.planner_path = self.root / "data" / "planner.json"
        self.accounts = AccountStore(
            self.root / "data" / "accounts.json",
            self.root / "data" / "users",
            self.mistakes_path,
            self.planner_path,
        )

    def tearDown(self):
        self.temporary.cleanup()

    def test_register_authenticate_and_duplicate(self):
        user = self.accounts.register("Linji", "secret1")
        self.assertEqual(self.accounts.authenticate(" linji ", "secret1"), user)
        with self.assertRaisesRegex(ValueError, "用户名或密码错误"):
            self.accounts.authenticate("linji", "wrong-password")
        with self.assertRaisesRegex(ValueError, "已被注册"):
            self.accounts.register("LINJI", "another-password")

    def test_password_is_not_saved_as_plain_text(self):
        self.accounts.register("student", "private-password")
        content = (self.root / "data" / "accounts.json").read_text(encoding="utf-8")
        self.assertNotIn("private-password", content)
        self.assertIn("password_hash", content)
        self.assertIn("salt", content)

    def test_registration_validation(self):
        with self.assertRaisesRegex(ValueError, "用户名"):
            self.accounts.register(" ", "secret1")
        with self.assertRaisesRegex(ValueError, "密码"):
            self.accounts.register("student", "12345")

    def test_first_user_inherits_legacy_data_and_second_starts_empty(self):
        legacy_mistakes = MistakeStore(self.mistakes_path)
        legacy_mistakes.add("旧错题", "数学分析", "极限", "概念不清", date(2026, 12, 1))
        legacy_planner = PlannerStore(self.planner_path)
        legacy_planner.update_subject_minutes({"数学分析": 60})

        first = self.accounts.register("first", "secret1")
        second = self.accounts.register("second", "secret2")
        first_mistakes, first_planner = self.accounts.stores(first["id"])
        second_mistakes, second_planner = self.accounts.stores(second["id"])

        self.assertEqual(first_mistakes.list()[0].problem, "旧错题")
        self.assertEqual(first_planner.subject_minutes(), {"数学分析": 60})
        self.assertEqual(second_mistakes.list(), [])
        self.assertEqual(second_planner.subject_minutes(), {})

    def test_user_changes_are_isolated(self):
        first = self.accounts.register("first", "secret1")
        second = self.accounts.register("second", "secret2")
        first_mistakes, _ = self.accounts.stores(first["id"])
        second_mistakes, _ = self.accounts.stores(second["id"])
        first_mistakes.add("第一位用户的题", "数学分析", "极限", "", date(2026, 12, 1))
        second_mistakes.add("第二位用户的题", "线性代数", "矩阵", "", date(2026, 12, 1))

        self.assertEqual([item.problem for item in first_mistakes.list()], ["第一位用户的题"])
        self.assertEqual([item.problem for item in second_mistakes.list()], ["第二位用户的题"])
        self.assertNotEqual(first_mistakes.path, second_mistakes.path)

    def test_corrupt_account_file_is_not_overwritten(self):
        path = self.root / "data" / "accounts.json"
        path.parent.mkdir(parents=True)
        path.write_text("not json", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "无法解析"):
            self.accounts.register("student", "secret1")
        self.assertEqual(path.read_text(encoding="utf-8"), "not json")


class SessionTests(unittest.TestCase):
    def test_create_lookup_logout_and_expiry(self):
        sessions = SessionStore()
        token = sessions.create(7)
        self.assertEqual(sessions.user_id(token), 7)
        sessions.delete(token)
        self.assertIsNone(sessions.user_id(token))

        expired = SessionStore(ttl_seconds=-1)
        expired_token = expired.create(7)
        self.assertIsNone(expired.user_id(expired_token))


if __name__ == "__main__":
    unittest.main()
