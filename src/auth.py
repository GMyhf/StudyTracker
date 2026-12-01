from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from .planner_store import PlannerStore
from .storage import MistakeStore

PBKDF2_ITERATIONS = 200_000
SESSION_SECONDS = 7 * 24 * 60 * 60


class AuthenticationError(Exception):
    pass


def _password_hash(password: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


class SessionStore:
    def __init__(self, ttl_seconds: int = SESSION_SECONDS):
        self.ttl_seconds = ttl_seconds
        self._sessions: dict[str, tuple[int, float]] = {}

    def create(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        self._sessions[token] = (user_id, time.time() + self.ttl_seconds)
        return token

    def user_id(self, token: str | None) -> int | None:
        if not token or token not in self._sessions:
            return None
        user_id, expires_at = self._sessions[token]
        if expires_at <= time.time():
            self._sessions.pop(token, None)
            return None
        return user_id

    def delete(self, token: str | None) -> None:
        if token:
            self._sessions.pop(token, None)


class AccountStore:
    def __init__(
        self,
        path: str | Path,
        users_dir: str | Path,
        legacy_mistakes: str | Path,
        legacy_planner: str | Path,
    ):
        self.path = Path(path)
        self.users_dir = Path(users_dir)
        self.legacy_mistakes = Path(legacy_mistakes)
        self.legacy_planner = Path(legacy_planner)

    def _load(self) -> dict:
        if not self.path.exists():
            return {"users": []}
        text = self.path.read_text(encoding="utf-8")
        if not text.strip():
            return {"users": []}
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise ValueError("账号数据文件无法解析") from exc
        if not isinstance(data, dict) or not isinstance(data.get("users"), list):
            raise ValueError("账号数据文件格式无效")
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    @staticmethod
    def _public(record: dict) -> dict:
        return {"id": record["id"], "username": record["username"]}

    def get(self, user_id: int | None) -> dict | None:
        if user_id is None:
            return None
        for record in self._load()["users"]:
            if record["id"] == user_id:
                return self._public(record)
        return None

    def register(self, username: str, password: str) -> dict:
        if not isinstance(username, str) or not isinstance(password, str):
            raise ValueError("用户名和密码必须是文本")
        username = username.strip()
        if not 1 <= len(username) <= 24 or any(ord(char) < 32 or ord(char) == 127 for char in username):
            raise ValueError("用户名应为 1 到 24 个有效字符")
        if not 6 <= len(password) <= 128:
            raise ValueError("密码应为 6 到 128 个字符")
        data = self._load()
        username_key = username.casefold()
        if any(record["username_key"] == username_key for record in data["users"]):
            raise ValueError("这个用户名已被注册")
        user_id = max((record["id"] for record in data["users"]), default=0) + 1
        salt = secrets.token_bytes(16)
        record = {
            "id": user_id,
            "username": username,
            "username_key": username_key,
            "salt": salt.hex(),
            "password_hash": _password_hash(password, salt).hex(),
            "iterations": PBKDF2_ITERATIONS,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if not data["users"]:
            self._inherit_legacy_data(user_id)
        data["users"].append(record)
        self._save(data)
        return self._public(record)

    def authenticate(self, username: str, password: str) -> dict:
        if not isinstance(username, str) or not isinstance(password, str):
            raise ValueError("用户名或密码错误")
        username_key = username.strip().casefold()
        record = next(
            (item for item in self._load()["users"] if item["username_key"] == username_key),
            None,
        )
        if record is None:
            _password_hash(password, bytes(16))
            raise ValueError("用户名或密码错误")
        actual = _password_hash(
            password,
            bytes.fromhex(record["salt"]),
            record["iterations"],
        )
        if not hmac.compare_digest(actual, bytes.fromhex(record["password_hash"])):
            raise ValueError("用户名或密码错误")
        return self._public(record)

    def _inherit_legacy_data(self, user_id: int) -> None:
        target_dir = self.users_dir / str(user_id)
        target_dir.mkdir(parents=True, exist_ok=True)
        for source, filename in (
            (self.legacy_mistakes, "mistakes.json"),
            (self.legacy_planner, "planner.json"),
        ):
            target = target_dir / filename
            if source.exists() and not target.exists():
                shutil.copy2(source, target)

    def stores(self, user_id: int) -> tuple[MistakeStore, PlannerStore]:
        user_dir = self.users_dir / str(user_id)
        return MistakeStore(user_dir / "mistakes.json"), PlannerStore(user_dir / "planner.json")
