"""Weekly action brief — the teacher's 'Monday morning' consolidated view.

Pulls together everything that needs attention soon into one structure:
  - 이번 주 마감 (due within the next 7 days)
  - 마감 경과 (overdue, not yet done)
  - 고위험 업무
  - 증빙 미확인 예산 (budget lines still needing evidence)
  - 검토 필요 (privacy warnings / missing-date / low-confidence)

This reuses already-extracted data; nothing leaves the device.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

from .. import database as db
from ..models import RISK_HIGH, STATUS_DONE, Budget, Task
from ..utils import date_utils


@dataclass
class EvidencePending:
    task: Task
    budgets: list[Budget]

    @property
    def total(self) -> float:
        return sum(b.total for b in self.budgets)


@dataclass
class WeeklyBrief:
    reference_date: _dt.date
    due_this_week: list[Task] = field(default_factory=list)
    overdue: list[Task] = field(default_factory=list)
    high_risk: list[Task] = field(default_factory=list)
    evidence_pending: list[EvidencePending] = field(default_factory=list)
    needs_review: list[Task] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not any([
            self.due_this_week, self.overdue, self.high_risk,
            self.evidence_pending, self.needs_review,
        ])

    @property
    def action_count(self) -> int:
        return (len(self.due_this_week) + len(self.overdue)
                + len(self.evidence_pending) + len(self.needs_review))


def _days(task: Task, ref: _dt.date) -> int | None:
    return date_utils.days_until(date_utils.parse_iso(task.due_date), ref)


def build_weekly_brief(reference: _dt.date | None = None) -> WeeklyBrief:
    ref = reference or _dt.date.today()
    tasks = db.get_tasks()
    open_tasks = [t for t in tasks if t.status != STATUS_DONE]

    due_week, overdue = [], []
    for t in open_tasks:
        d = _days(t, ref)
        if d is None:
            continue
        if d < 0:
            overdue.append(t)
        elif d <= 7:
            due_week.append(t)

    due_week.sort(key=lambda t: t.due_date or "")
    overdue.sort(key=lambda t: t.due_date or "")

    high_risk = [t for t in open_tasks if t.risk_level == RISK_HIGH]

    evidence_pending: list[EvidencePending] = []
    for t in open_tasks:
        if t.task_id is None:
            continue
        pending = [b for b in db.get_budgets_for_task(t.task_id)
                   if b.evidence_status == "미확인"]
        if pending:
            evidence_pending.append(EvidencePending(task=t, budgets=pending))

    needs_review = [
        t for t in open_tasks
        if t.privacy_warning or (t.due_date is None and t.required_outputs)
        or "검토필요" in (t.summary or "")
    ]

    return WeeklyBrief(
        reference_date=ref,
        due_this_week=due_week,
        overdue=overdue,
        high_risk=high_risk,
        evidence_pending=evidence_pending,
        needs_review=needs_review,
    )
