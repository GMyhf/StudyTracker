from __future__ import annotations

from datetime import date, timedelta


def week_start(value: date) -> date:
    return value - timedelta(days=value.weekday())


def week_dates(start: date) -> list[date]:
    start = week_start(start)
    return [start + timedelta(days=offset) for offset in range(7)]
