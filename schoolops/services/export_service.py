"""Export orchestration: Excel artifacts and DOCX drafts.

Records every generated artifact in the outputs table with review_status
'검토대기' so the UI can show what still needs teacher review.
"""
from __future__ import annotations

from pathlib import Path

from .. import database as db
from ..generators import (
    brief_generator,
    docx_generator,
    excel_generator,
    handover_generator,
)
from ..models import Output, Task
from . import brief_service, document_service


def _task_title_map() -> dict[int, str]:
    return {t.task_id: t.title for t in db.get_tasks() if t.task_id is not None}


def export_all_excel() -> list[Path]:
    """Generate all Excel files (including budget sheet when data exists)."""
    tasks = db.get_tasks()
    source_map = document_service.source_name_map()
    budgets = db.get_all_budgets()
    task_map = _task_title_map()
    paths = excel_generator.generate_all(tasks, source_map, budgets=budgets, task_map=task_map)
    for p in paths:
        db.insert_output(Output(task_id=None, output_type="excel", file_path=str(p)))
    return paths


def export_single_excel(kind: str) -> Path:
    """kind in {calendar, monthly, dday, risk, budget}."""
    tasks = db.get_tasks()
    source_map = document_service.source_name_map()
    if kind == "budget":
        budgets = db.get_all_budgets()
        task_map = _task_title_map()
        path = excel_generator.generate_budget_sheet(budgets, task_map)
    else:
        fn = {
            "calendar": excel_generator.generate_annual_calendar,
            "monthly": excel_generator.generate_monthly_table,
            "dday": excel_generator.generate_dday_checklist,
            "risk": excel_generator.generate_risk_list,
        }[kind]
        path = fn(tasks, source_map)
    db.insert_output(Output(task_id=None, output_type=f"excel:{kind}", file_path=str(path)))
    return path


def generate_draft(task: Task, draft_type: str, source_name: str = "") -> Path:
    """draft_type in {approval, memo, report, notice, handover}."""
    if draft_type == "handover":
        note = handover_generator.build_handover_note(task, related_files=source_name)
        path = docx_generator.generate_handover_draft(task, source_name, handover=note)
    else:
        _, fn = docx_generator.DRAFT_GENERATORS[draft_type]
        path = fn(task, source_name)
    db.insert_output(
        Output(task_id=task.task_id, output_type=f"docx:{draft_type}", file_path=str(path))
    )
    return path


def export_weekly_brief(reference=None) -> tuple[Path, Path]:
    """Build the weekly brief and export both DOCX and Excel. Returns paths."""
    brief = brief_service.build_weekly_brief(reference)
    docx_path = brief_generator.generate_brief_docx(brief)
    xlsx_path = brief_generator.generate_brief_excel(brief)
    db.insert_output(Output(task_id=None, output_type="docx:brief", file_path=str(docx_path)))
    db.insert_output(Output(task_id=None, output_type="excel:brief", file_path=str(xlsx_path)))
    return docx_path, xlsx_path


def list_outputs() -> list[Output]:
    return db.get_outputs()


def save_handover(task: Task, source_name: str = "") -> int:
    """Build and persist a handover note for a task; returns handover_id."""
    note = handover_generator.build_handover_note(task, related_files=source_name)
    return db.insert_handover(note)


def get_budget_summary(task_id: int) -> dict:
    """Return budget summary for a task card panel."""
    budgets = db.get_budgets_for_task(task_id)
    if not budgets:
        return {"count": 0, "total": 0.0, "items": [], "needs_evidence": False}
    return {
        "count": len(budgets),
        "total": sum(b.total for b in budgets),
        "items": budgets,
        "needs_evidence": any(b.evidence_status == "미확인" for b in budgets),
    }
