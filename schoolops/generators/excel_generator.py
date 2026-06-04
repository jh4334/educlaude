"""Excel generators (openpyxl) for calendars, monthly tables, D-Day
checklists, and a risk list.

Outputs written to the project output/ directory:
  연간업무캘린더.xlsx, 월별업무표.xlsx, D-Day체크리스트.xlsx, 업무위험도목록.xlsx

Every row carries task title, deadline, D-Day, owner, outputs, risk,
status, source file, and review notes. Tasks without a deadline are
marked '날짜 확인 필요'.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from ..config import OUTPUT_DIR
from ..models import Budget, Task
from ..utils import date_utils

_HEADERS = [
    "업무명", "마감일", "D-Day", "담당", "제출물", "위험도",
    "상태", "출처 파일", "검토 메모",
]

# D-Day checklist offsets (days before deadline).
_DDAY_OFFSETS = [30, 14, 7, 3, 1, 0]


def _styled_header(ws):
    from openpyxl.styles import Alignment, Font, PatternFill

    fill = PatternFill("solid", fgColor="30302E")
    font = Font(bold=True, color="FAF9F5", name="Malgun Gothic")
    for col, title in enumerate(_HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = "A2"


def _autosize(ws, widths: list[int]):
    from openpyxl.utils import get_column_letter

    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _task_row(task: Task, source_name: str = "") -> list:
    due = date_utils.parse_iso(task.due_date)
    if due:
        days = date_utils.days_until(due)
        dday = date_utils.format_d_day(days)
        due_label = due.isoformat()
    else:
        dday = "날짜 확인 필요"
        due_label = "날짜 확인 필요"
    return [
        task.title, due_label, dday, task.owner or "미지정",
        task.outputs_text() or "-", task.risk_level, task.status,
        source_name or (task.document_id and f"문서 #{task.document_id}") or "-",
        "교사 검토 필요",
    ]


def _new_workbook():
    from openpyxl import Workbook

    wb = Workbook()
    return wb


def generate_annual_calendar(
    tasks: list[Task], source_map: dict[int, str] | None = None,
    output_dir: Path | None = None,
) -> Path:
    """연간업무캘린더.xlsx — all tasks sorted by month then date."""
    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    source_map = source_map or {}

    wb = _new_workbook()
    ws = wb.active
    ws.title = "연간업무캘린더"
    _styled_header(ws)

    def sort_key(t: Task):
        d = date_utils.parse_iso(t.due_date)
        return (d is None, d or _dt.date.max)

    for task in sorted(tasks, key=sort_key):
        ws.append(_task_row(task, source_map.get(task.document_id or -1, "")))

    _autosize(ws, [34, 14, 10, 12, 30, 8, 8, 22, 14])
    path = out_dir / "연간업무캘린더.xlsx"
    wb.save(path)
    return path


def generate_monthly_table(
    tasks: list[Task], source_map: dict[int, str] | None = None,
    output_dir: Path | None = None,
) -> Path:
    """월별업무표.xlsx — one sheet per month containing that month's tasks."""
    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    source_map = source_map or {}

    wb = _new_workbook()
    default = wb.active
    default.title = "월별요약"
    _styled_header(default)

    buckets: dict[str, list[Task]] = {}
    undated: list[Task] = []
    for task in tasks:
        d = date_utils.parse_iso(task.due_date)
        if d:
            buckets.setdefault(f"{d.month:02d}월", []).append(task)
        else:
            undated.append(task)

    # Summary sheet lists everything.
    for task in tasks:
        default.append(_task_row(task, source_map.get(task.document_id or -1, "")))
    _autosize(default, [34, 14, 10, 12, 30, 8, 8, 22, 14])

    for month in sorted(buckets):
        ws = wb.create_sheet(title=month)
        _styled_header(ws)
        for task in sorted(buckets[month], key=lambda t: t.due_date or ""):
            ws.append(_task_row(task, source_map.get(task.document_id or -1, "")))
        _autosize(ws, [34, 14, 10, 12, 30, 8, 8, 22, 14])

    if undated:
        ws = wb.create_sheet(title="날짜확인필요")
        _styled_header(ws)
        for task in undated:
            ws.append(_task_row(task, source_map.get(task.document_id or -1, "")))
        _autosize(ws, [34, 14, 10, 12, 30, 8, 8, 22, 14])

    path = out_dir / "월별업무표.xlsx"
    wb.save(path)
    return path


def generate_dday_checklist(
    tasks: list[Task], source_map: dict[int, str] | None = None,
    output_dir: Path | None = None,
) -> Path:
    """D-Day체크리스트.xlsx — D-30/14/7/3/1/D-Day reminder rows per task."""
    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    source_map = source_map or {}

    from openpyxl.styles import Font, PatternFill

    wb = _new_workbook()
    ws = wb.active
    ws.title = "D-Day체크리스트"

    headers = ["업무명", "알림 시점", "알림 날짜", "마감일", "담당", "제출물", "위험도", "체크", "검토 메모"]
    fill = PatternFill("solid", fgColor="30302E")
    font = Font(bold=True, color="FAF9F5", name="Malgun Gothic")
    for col, title in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.fill = fill
        cell.font = font
    ws.freeze_panes = "A2"

    for task in tasks:
        due = date_utils.parse_iso(task.due_date)
        outputs = task.outputs_text() or "-"
        owner = task.owner or "미지정"
        if due is None:
            ws.append([task.title, "날짜 확인 필요", "날짜 확인 필요", "날짜 확인 필요",
                       owner, outputs, task.risk_level, "☐", "마감일 원문 확인 필요"])
            continue
        for offset in _DDAY_OFFSETS:
            remind = due - _dt.timedelta(days=offset)
            label = "D-DAY" if offset == 0 else f"D-{offset}"
            ws.append([
                task.title, label, remind.isoformat(), due.isoformat(),
                owner, outputs, task.risk_level, "☐", "교사 검토 필요",
            ])

    _autosize(ws, [30, 10, 14, 14, 12, 26, 8, 6, 18])
    path = out_dir / "D-Day체크리스트.xlsx"
    wb.save(path)
    return path


def generate_risk_list(
    tasks: list[Task], source_map: dict[int, str] | None = None,
    output_dir: Path | None = None,
) -> Path:
    """업무위험도목록.xlsx — tasks ordered high → low risk."""
    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    source_map = source_map or {}

    wb = _new_workbook()
    ws = wb.active
    ws.title = "업무위험도목록"
    _styled_header(ws)

    order = {"high": 0, "medium": 1, "low": 2}
    for task in sorted(tasks, key=lambda t: order.get(t.risk_level, 3)):
        ws.append(_task_row(task, source_map.get(task.document_id or -1, "")))

    _autosize(ws, [34, 14, 10, 12, 30, 8, 8, 22, 14])
    path = out_dir / "업무위험도목록.xlsx"
    wb.save(path)
    return path


def generate_budget_sheet(
    budgets: list[Budget],
    task_map: dict[int, str] | None = None,
    output_dir: Path | None = None,
) -> Path:
    """예산집행내역.xlsx — all parsed budget lines, with evidence status."""
    from openpyxl.styles import Alignment, Font, PatternFill

    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    task_map = task_map or {}

    wb = _new_workbook()
    ws = wb.active
    ws.title = "예산집행내역"

    headers = ["업무명", "품목", "단가(원)", "수량", "합계(원)", "산출내역", "증빙 요구사항", "증빙 상태"]
    fill = PatternFill("solid", fgColor="30302E")
    font = Font(bold=True, color="FAF9F5", name="Malgun Gothic")
    for col, title in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"

    total_sum = 0.0
    for b in budgets:
        ws.append([
            task_map.get(b.task_id or -1, f"업무 #{b.task_id}"),
            b.item, b.unit_price, b.quantity, b.total,
            b.budget_line or "-", b.evidence_required or "확인 필요",
            b.evidence_status or "미확인",
        ])
        total_sum += b.total or 0.0

    # Summary row
    ws.append(["", "합계", "", "", total_sum, "", "", ""])
    from openpyxl.utils import get_column_letter
    for col in [3, 4, 5]:
        ws.column_dimensions[get_column_letter(col)].number_format = "#,##0"

    widths = [28, 22, 14, 10, 16, 34, 22, 10]
    from openpyxl.utils import get_column_letter as gcl
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[gcl(i)].width = w

    path = out_dir / "예산집행내역.xlsx"
    wb.save(path)
    return path


def generate_all(
    tasks: list[Task], source_map: dict[int, str] | None = None,
    output_dir: Path | None = None,
    budgets: list[Budget] | None = None,
    task_map: dict[int, str] | None = None,
) -> list[Path]:
    """Generate all Excel artifacts and return their paths."""
    paths = [
        generate_annual_calendar(tasks, source_map, output_dir),
        generate_monthly_table(tasks, source_map, output_dir),
        generate_dday_checklist(tasks, source_map, output_dir),
        generate_risk_list(tasks, source_map, output_dir),
    ]
    if budgets:
        paths.append(generate_budget_sheet(budgets, task_map, output_dir))
    return paths
