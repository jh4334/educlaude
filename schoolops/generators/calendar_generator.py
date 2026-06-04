"""Calendar / D-Day data builders (pure Python, UI-agnostic).

These produce in-memory structures the Streamlit pages render and the
Excel generator persists. Keeping the logic here makes it testable.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass

from ..models import Task
from ..utils import date_utils

_DDAY_OFFSETS = [30, 14, 7, 3, 1, 0]


@dataclass
class CalendarEntry:
    task_id: int | None
    title: str
    due_date: _dt.date | None
    d_day: str
    days_left: int | None
    owner: str
    outputs: str
    risk: str
    status: str
    needs_date_check: bool


def build_calendar(tasks: list[Task], reference: _dt.date | None = None) -> list[CalendarEntry]:
    """Build sorted calendar entries; undated tasks pushed to the end."""
    ref = reference or _dt.date.today()
    entries: list[CalendarEntry] = []
    for task in tasks:
        due = date_utils.parse_iso(task.due_date)
        days = date_utils.days_until(due, ref)
        entries.append(
            CalendarEntry(
                task_id=task.task_id,
                title=task.title,
                due_date=due,
                d_day=date_utils.format_d_day(days),
                days_left=days,
                owner=task.owner or "미지정",
                outputs=task.outputs_text() or "-",
                risk=task.risk_level,
                status=task.status,
                needs_date_check=due is None,
            )
        )
    entries.sort(key=lambda e: (e.due_date is None, e.due_date or _dt.date.max))
    return entries


def tasks_due_within(tasks: list[Task], days: int, reference: _dt.date | None = None) -> list[Task]:
    """Tasks whose deadline falls within the next *days* days (inclusive)."""
    ref = reference or _dt.date.today()
    out: list[Task] = []
    for task in tasks:
        d = date_utils.days_until(date_utils.parse_iso(task.due_date), ref)
        if d is not None and 0 <= d <= days:
            out.append(task)
    return out


def build_dday_rows(task: Task, reference: _dt.date | None = None) -> list[dict]:
    """Return D-30/14/7/3/1/D-Day reminder rows for one task."""
    due = date_utils.parse_iso(task.due_date)
    if due is None:
        return [{
            "업무명": task.title, "알림시점": "날짜 확인 필요",
            "알림날짜": "날짜 확인 필요", "마감일": "날짜 확인 필요",
            "담당": task.owner or "미지정", "위험도": task.risk_level,
        }]
    rows: list[dict] = []
    for offset in _DDAY_OFFSETS:
        remind = due - _dt.timedelta(days=offset)
        rows.append({
            "업무명": task.title,
            "알림시점": "D-DAY" if offset == 0 else f"D-{offset}",
            "알림날짜": remind.isoformat(),
            "마감일": due.isoformat(),
            "담당": task.owner or "미지정",
            "위험도": task.risk_level,
        })
    return rows
