"""Weekly action brief generators (DOCX + Excel).

Turns a WeeklyBrief into a printable one-page DOCX and a multi-section
Excel the teacher can keep on their desk. Reuses the warm Korean
school-admin style; the DOCX carries the same teacher-review note.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from ..config import DRAFT_WARNING_KO, OUTPUT_DIR, PRODUCT_NAME
from ..services.brief_service import WeeklyBrief
from ..utils import date_utils

_RISK_KO = {"high": "높음", "medium": "중간", "low": "낮음"}


def _d_day(task, ref) -> str:
    days = date_utils.days_until(date_utils.parse_iso(task.due_date), ref)
    return date_utils.format_d_day(days)


# --- DOCX ----------------------------------------------------------------
def generate_brief_docx(brief: WeeklyBrief, output_dir: Path | None = None) -> Path:
    import docx
    from docx.shared import Pt, RGBColor

    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    document = docx.Document()
    style = document.styles["Normal"]
    style.font.name = "Malgun Gothic"
    style.font.size = Pt(11)

    title = document.add_heading("주간 업무 브리핑", level=0)
    for r in title.runs:
        r.font.color.rgb = RGBColor(0x14, 0x14, 0x13)

    meta = document.add_paragraph()
    meta.add_run(
        f"기준일: {brief.reference_date.isoformat()} · "
        f"생성도구: {PRODUCT_NAME} · 처리할 항목 {brief.action_count}건"
    ).italic = True

    note = document.add_paragraph()
    nr = note.add_run("※ " + DRAFT_WARNING_KO + " 마감·담당·제출처는 원문으로 재확인하세요.")
    nr.italic = True
    nr.font.color.rgb = RGBColor(0xB5, 0x33, 0x33)

    ref = brief.reference_date

    def _task_section(heading: str, tasks: list, empty_msg: str) -> None:
        document.add_heading(heading, level=1)
        if not tasks:
            document.add_paragraph(empty_msg)
            return
        table = document.add_table(rows=1, cols=4)
        table.style = "Light Grid Accent 1"
        hdr = table.rows[0].cells
        for i, h in enumerate(["업무명", "마감(D-Day)", "담당", "제출물"]):
            hdr[i].text = h
        for t in tasks:
            due = t.due_date or "날짜 확인 필요"
            cells = table.add_row().cells
            cells[0].text = t.title
            cells[1].text = f"{due} ({_d_day(t, ref)})"
            cells[2].text = t.owner or "미지정"
            cells[3].text = t.outputs_text() or "-"

    if brief.overdue:
        _task_section("① 마감 경과 — 즉시 확인", brief.overdue, "없음")
    _task_section("② 이번 주 마감", brief.due_this_week, "이번 주 마감 업무가 없습니다.")
    _task_section("③ 고위험 업무", brief.high_risk, "고위험으로 분류된 업무가 없습니다.")

    document.add_heading("④ 증빙 미확인 예산", level=1)
    if not brief.evidence_pending:
        document.add_paragraph("증빙 확인이 필요한 예산 항목이 없습니다.")
    else:
        for ep in brief.evidence_pending:
            p = document.add_paragraph()
            p.add_run(f"{ep.task.title} — 합계 {ep.total:,.0f}원").bold = True
            for b in ep.budgets:
                document.add_paragraph(
                    f"  · {b.item}: {b.total:,.0f}원 ({b.evidence_required})",
                    style="List Bullet",
                )

    document.add_heading("⑤ 검토 필요", level=1)
    if not brief.needs_review:
        document.add_paragraph("검토가 필요한 업무가 없습니다.")
    else:
        for t in brief.needs_review:
            flag = "개인정보 주의" if t.privacy_warning else "확인 필요"
            document.add_paragraph(f"  · [{flag}] {t.title}", style="List Bullet")

    path = out_dir / f"주간업무브리핑_{ref.isoformat()}.docx"
    document.save(path)
    return path


# --- Excel ---------------------------------------------------------------
def generate_brief_excel(brief: WeeklyBrief, output_dir: Path | None = None) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ref = brief.reference_date

    wb = Workbook()
    fill = PatternFill("solid", fgColor="30302E")
    font = Font(bold=True, color="FAF9F5", name="Malgun Gothic")

    def _sheet(ws, headers: list[str]):
        for col, h in enumerate(headers, start=1):
            c = ws.cell(row=1, column=col, value=h)
            c.fill = fill
            c.font = font
        ws.freeze_panes = "A2"

    def _task_rows(ws, tasks: list):
        for t in tasks:
            ws.append([
                t.title, t.due_date or "날짜 확인 필요", _d_day(t, ref),
                t.owner or "미지정", t.outputs_text() or "-",
                _RISK_KO.get(t.risk_level, t.risk_level), t.status,
            ])
        for i, w in enumerate([34, 14, 10, 12, 28, 8, 8], start=1):
            ws.column_dimensions[get_column_letter(i)].width = w

    headers = ["업무명", "마감일", "D-Day", "담당", "제출물", "위험도", "상태"]

    ws1 = wb.active
    ws1.title = "이번주마감"
    _sheet(ws1, headers)
    _task_rows(ws1, brief.due_this_week)

    ws2 = wb.create_sheet("마감경과")
    _sheet(ws2, headers)
    _task_rows(ws2, brief.overdue)

    ws3 = wb.create_sheet("고위험")
    _sheet(ws3, headers)
    _task_rows(ws3, brief.high_risk)

    ws4 = wb.create_sheet("증빙미확인예산")
    _sheet(ws4, ["업무명", "품목", "금액(원)", "증빙 요구사항", "증빙 상태"])
    for ep in brief.evidence_pending:
        for b in ep.budgets:
            ws4.append([ep.task.title, b.item, b.total,
                        b.evidence_required or "확인 필요", b.evidence_status])
    for i, w in enumerate([30, 22, 16, 24, 10], start=1):
        ws4.column_dimensions[get_column_letter(i)].width = w

    ws5 = wb.create_sheet("검토필요")
    _sheet(ws5, ["업무명", "사유", "마감일", "담당"])
    for t in brief.needs_review:
        reason = "개인정보 주의" if t.privacy_warning else "확인 필요"
        ws5.append([t.title, reason, t.due_date or "날짜 확인 필요", t.owner or "미지정"])
    for i, w in enumerate([34, 16, 14, 12], start=1):
        ws5.column_dimensions[get_column_letter(i)].width = w

    path = out_dir / f"주간업무브리핑_{ref.isoformat()}.xlsx"
    wb.save(path)
    return path
