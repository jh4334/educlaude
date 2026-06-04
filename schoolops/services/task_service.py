"""Task-centric queries and dashboard aggregates."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass

from .. import database as db
from ..generators import calendar_generator
from ..models import RISK_HIGH, STATUS_DONE, STATUS_REVIEW, Task
from ..utils import date_utils


@dataclass
class DashboardStats:
    total_documents: int
    total_tasks: int
    due_this_week: int
    high_risk: int
    needs_review: int


def get_dashboard_stats(reference: _dt.date | None = None) -> DashboardStats:
    docs = db.get_documents()
    tasks = db.get_tasks()
    due_week = calendar_generator.tasks_due_within(tasks, 7, reference)
    high = [t for t in tasks if t.risk_level == RISK_HIGH]
    review = [t for t in tasks if t.status == STATUS_REVIEW or t.privacy_warning
              or (t.due_date is None and t.required_outputs)]
    return DashboardStats(
        total_documents=len(docs),
        total_tasks=len(tasks),
        due_this_week=len(due_week),
        high_risk=len(high),
        needs_review=len(review),
    )


def all_tasks() -> list[Task]:
    return db.get_tasks()


def high_risk_tasks() -> list[Task]:
    return [t for t in db.get_tasks() if t.risk_level == RISK_HIGH]


def due_this_week(reference: _dt.date | None = None) -> list[Task]:
    return calendar_generator.tasks_due_within(db.get_tasks(), 7, reference)


def completed_tasks() -> list[Task]:
    return [t for t in db.get_tasks() if t.status == STATUS_DONE]


def mark_status(task_id: int, status: str) -> None:
    db.update_task_status(task_id, status)


def d_day_label(task: Task, reference: _dt.date | None = None) -> str:
    days = date_utils.days_until(date_utils.parse_iso(task.due_date), reference)
    return date_utils.format_d_day(days)
