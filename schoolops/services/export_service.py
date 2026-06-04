"""Export orchestration: Excel artifacts and DOCX drafts.

Records every generated artifact in the outputs table with review_status
'검토대기' so the UI can show what still needs teacher review.
"""
from __future__ import annotations

from pathlib import Path

from .. import database as db
from ..generators import docx_generator, excel_generator, handover_generator
from ..models import Output, Task
from . import document_service


def export_all_excel() -> list[Path]:
    """Generate all four Excel files from the current task set."""
    tasks = db.get_tasks()
    source_map = document_service.source_name_map()
    paths = excel_generator.generate_all(tasks, source_map)
    for p in paths:
        db.insert_output(Output(task_id=None, output_type="excel", file_path=str(p)))
    return paths


def export_single_excel(kind: str) -> Path:
    """kind in {calendar, monthly, dday, risk}."""
    tasks = db.get_tasks()
    source_map = document_service.source_name_map()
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


def list_outputs() -> list[Output]:
    return db.get_outputs()


def save_handover(task: Task, source_name: str = "") -> int:
    """Build and persist a handover note for a task; returns handover_id."""
    note = handover_generator.build_handover_note(task, related_files=source_name)
    return db.insert_handover(note)
