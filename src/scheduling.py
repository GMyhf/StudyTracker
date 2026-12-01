from __future__ import annotations

import math
from datetime import date, datetime

from .scheduler import week_dates


def time_to_minutes(value: str) -> int:
    if not isinstance(value, str):
        raise ValueError("时间格式无效")
    try:
        hour, minute = value.split(":")
        hour, minute = int(hour), int(minute)
    except (ValueError, TypeError) as exc:
        raise ValueError("时间应使用 HH:MM 格式") from exc
    if not 0 <= hour <= 23 and hour != 24:
        raise ValueError("时间小时无效")
    if not 0 <= minute <= 59 or (hour == 24 and minute != 0):
        raise ValueError("时间分钟无效")
    return hour * 60 + minute


def minutes_to_time(value: int) -> str:
    return f"{value // 60:02d}:{value % 60:02d}"


def _overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    return start_a < end_b and start_b < end_a


def free_intervals(
    day: date,
    courses: list[dict],
    plans: list[dict],
    settings: dict,
    plan_padding: int = 0,
) -> list[dict]:
    start = time_to_minutes(settings["day_start"])
    end = time_to_minutes(settings["day_end"])
    busy = []
    for course in courses:
        if course["weekday"] == day.isoweekday():
            busy.append((time_to_minutes(course["start"]), time_to_minutes(course["end"])))
    day_text = day.isoformat()
    for plan in plans:
        if plan["date"] == day_text:
            busy.append((time_to_minutes(plan["start"]), time_to_minutes(plan["end"]) + plan_padding))
    intervals = [(start, end)]
    for busy_start, busy_end in sorted(busy):
        remaining = []
        for free_start, free_end in intervals:
            if not _overlaps(free_start, free_end, busy_start, busy_end):
                remaining.append((free_start, free_end))
                continue
            if free_start < busy_start:
                remaining.append((free_start, min(free_end, busy_start)))
            if busy_end < free_end:
                remaining.append((max(free_start, busy_end), free_end))
        intervals = remaining
    return [
        {"date": day_text, "start": minutes_to_time(start), "end": minutes_to_time(end)}
        for start, end in intervals if end > start
    ]


def _duration_for(day: date, subject: str, base_minutes: int, courses: list[dict]) -> int:
    has_same_subject_class = any(
        course["name"] == subject and course["weekday"] == day.isoweekday()
        for course in courses
    )
    if not has_same_subject_class:
        return base_minutes
    return max(10, math.ceil(base_minutes * 0.75 / 5) * 5)


def _split_duration(total: int, blocks: int) -> list[int]:
    if total < blocks * 10:
        raise ValueError("拆分后的每个时间块至少需要 10 分钟")
    base, remainder = divmod(total, blocks)
    return [base + (1 if index < remainder else 0) for index in range(blocks)]


def generate_weekly_plans(
    courses: list[dict],
    existing_plans: list[dict],
    settings: dict,
    subjects: list[str],
    start_day: date,
    now: datetime | None = None,
    subject_minutes: dict[str, int] | None = None,
    subject_blocks: dict[str, int] | None = None,
) -> list[dict]:
    days = week_dates(start_day)
    day_texts = {day.isoformat() for day in days}
    week_plans = [plan for plan in existing_plans if plan["date"] in day_texts]
    planned_subjects = {plan.get("course") for plan in week_plans if plan.get("course")}
    durations = subject_minutes or {}
    block_counts = subject_blocks or {}
    generated = []
    occupied = list(week_plans)
    pause = settings["break_minutes"]
    for subject in dict.fromkeys(subjects):
        if subject in planned_subjects:
            continue
        blocks = block_counts.get(subject, 1)
        base_total = durations.get(subject, settings["session_minutes"])
        if base_total < blocks * 10:
            raise ValueError(f"{subject}拆分后的每个时间块至少需要 10 分钟")
        scheduled = False
        for day in days:
            total = _duration_for(day, subject, base_total, courses)
            if total < blocks * 10:
                continue
            parts = _split_duration(total, blocks)
            required = sum(parts) + pause * (blocks - 1)
            intervals = free_intervals(day, courses, occupied, settings, plan_padding=pause)
            for interval in intervals:
                start = time_to_minutes(interval["start"])
                interval_end = time_to_minutes(interval["end"])
                if now and day == now.date():
                    current = now.hour * 60 + now.minute
                    start = max(start, (current + 4) // 5 * 5)
                if start + required > interval_end:
                    continue
                cursor = start
                for index, part in enumerate(parts):
                    plan = {
                        "mistake_ids": [],
                        "course": subject,
                        "problem": f"自主复习（第 {index + 1}/{blocks} 块，点击任务可修改内容或关联错题）",
                        "date": day.isoformat(),
                        "start": minutes_to_time(cursor),
                        "end": minutes_to_time(cursor + part),
                        "source": "auto",
                        "adjusted": False,
                    }
                    generated.append(plan)
                    occupied.append(plan)
                    cursor += part + pause
                scheduled = True
                break
            if scheduled:
                break
    return generated
