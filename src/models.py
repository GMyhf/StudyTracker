from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date


@dataclass
class Mistake:
    id: int
    problem: str
    course: str
    knowledge_point: str
    error_reason: str
    created_date: str
    reviews: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Mistake":
        if not isinstance(data, dict):
            raise ValueError("错题记录必须是对象")
        try:
            item = cls(
                id=data["id"],
                problem=data["problem"],
                course=data.get("course", ""),
                knowledge_point=data.get("knowledge_point", ""),
                error_reason=data.get("error_reason", ""),
                created_date=data["created_date"],
                reviews=data.get("reviews", []),
            )
        except KeyError as exc:
            raise ValueError(f"错题记录缺少字段：{exc.args[0]}") from exc
        if type(item.id) is not int or item.id <= 0:
            raise ValueError("错题编号无效")
        if not all(isinstance(value, str) for value in (
            item.problem, item.course, item.knowledge_point,
            item.error_reason, item.created_date,
        )):
            raise ValueError("错题记录包含无效文本字段")
        if not item.problem.strip():
            raise ValueError("题目内容不能为空")
        if not isinstance(item.reviews, list):
            raise ValueError("复习历史格式无效")
        try:
            date.fromisoformat(item.created_date)
        except ValueError as exc:
            raise ValueError("错题记录包含无效日期") from exc
        return item
