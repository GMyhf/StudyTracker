from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .models import Mistake


class MistakeStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> list[Mistake]:
        if not self.path.exists():
            return []
        text = self.path.read_text(encoding="utf-8")
        if not text.strip():
            return []
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise ValueError("数据文件无法解析，请检查 JSON 格式") from exc
        if not isinstance(data, list):
            raise ValueError("数据文件顶层必须是数组")
        return [Mistake.from_dict(item) for item in data]

    def _save(self, items: list[Mistake]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps([item.to_dict() for item in items], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)

    def list(self, query: str = "") -> list[Mistake]:
        items = self._load()
        keyword = query.strip().casefold()
        if keyword:
            items = [
                item for item in items
                if keyword in " ".join((
                    item.problem, item.course, item.knowledge_point, item.error_reason,
                )).casefold()
            ]
        return sorted(items, key=lambda item: item.id, reverse=True)

    def add(
        self,
        problem: str,
        course: str,
        knowledge_point: str,
        error_reason: str,
        today: date,
    ) -> Mistake:
        record = {
            "problem": problem,
            "course": course,
            "knowledge_point": knowledge_point,
            "error_reason": error_reason,
        }
        return self.add_many([record], today)[0]

    def add_many(self, records: list[dict], today: date) -> list[Mistake]:
        if not isinstance(records, list) or not records:
            raise ValueError("请至少选择一道需要添加的错题")
        if len(records) > 200:
            raise ValueError("单次最多添加 200 道错题")
        cleaned = []
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("错题记录格式无效")
            problem = record.get("problem", "")
            course = record.get("course", "")
            knowledge_point = record.get("knowledge_point", "")
            error_reason = record.get("error_reason", "")
            if not isinstance(problem, str) or not problem.strip():
                raise ValueError("选中的题目内容不能为空")
            if not all(isinstance(value, str) for value in (course, knowledge_point, error_reason)):
                raise ValueError("课程、知识点和错误原因必须是文本")
            cleaned.append((problem.strip(), course.strip(), knowledge_point.strip(), error_reason.strip()))

        items = self._load()
        next_id = max((existing.id for existing in items), default=0) + 1
        added = []
        for offset, (problem, course, knowledge_point, error_reason) in enumerate(cleaned):
            item = Mistake(
                id=next_id + offset,
                problem=problem,
                course=course,
                knowledge_point=knowledge_point,
                error_reason=error_reason,
                created_date=today.isoformat(),
            )
            items.append(item)
            added.append(item)
        self._save(items)
        return added

    def update(self, item_id: int, record: dict) -> Mistake:
        if not isinstance(record, dict):
            raise ValueError("错题信息格式无效")
        course = record.get("course", "")
        knowledge_point = record.get("knowledge_point", "")
        error_reason = record.get("error_reason", "")
        if not all(isinstance(value, str) for value in (course, knowledge_point, error_reason)):
            raise ValueError("课程、知识点和错误原因必须是文本")
        items = self._load()
        for item in items:
            if item.id == item_id:
                item.course = course.strip()
                item.knowledge_point = knowledge_point.strip()
                item.error_reason = error_reason.strip()
                self._save(items)
                return item
        raise KeyError("未找到这道错题")

    def delete(self, item_id: int) -> None:
        items = self._load()
        remaining = [item for item in items if item.id != item_id]
        if len(remaining) == len(items):
            raise KeyError("未找到这道错题")
        self._save(remaining)

    def stats(self) -> dict:
        items = self._load()
        return {
            "total": len(items),
            "reviews": sum(len(item.reviews) for item in items),
        }
