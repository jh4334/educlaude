"""DOCX draft generators (python-docx) in Korean school-admin style.

Produces five draft types:
  - approval draft (내부결재/품의)
  - official memo draft (공문 시행문)
  - result report draft (결과보고서)
  - notice draft (안내장/가정통신문 성격의 안내)
  - handover draft (업무 인수인계서)

Every document begins with the mandatory warning that it is an
AI-generated draft requiring teacher review, plus source document and
extraction confidence.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from ..config import DRAFT_WARNING, DRAFT_WARNING_KO, OUTPUT_DIR, PRODUCT_NAME
from ..models import Task
from ..utils import date_utils


def _safe_name(text: str, max_len: int = 30) -> str:
    keep = "".join(c for c in text if c.isalnum() or c in " _-가-힣")
    cleaned = "_".join(keep.split())[:max_len].strip("_")
    return cleaned or "문서"


def _new_document(doc_type_label: str, task: Task, source_name: str = ""):
    import docx
    from docx.shared import Pt, RGBColor

    document = docx.Document()

    # Base font that renders Korean reasonably across platforms.
    style = document.styles["Normal"]
    style.font.name = "Malgun Gothic"
    style.font.size = Pt(11)

    # --- Mandatory AI-draft warning banner ---------------------------
    warn = document.add_paragraph()
    run = warn.add_run("⚠ " + DRAFT_WARNING)
    run.bold = True
    run.font.color.rgb = RGBColor(0xB5, 0x33, 0x33)
    warn2 = document.add_paragraph()
    run2 = warn2.add_run(DRAFT_WARNING_KO)
    run2.italic = True
    run2.font.color.rgb = RGBColor(0xB5, 0x33, 0x33)

    meta = document.add_paragraph()
    meta.add_run(
        f"[자동 생성 정보] 생성도구: {PRODUCT_NAME} · "
        f"출처 문서: {source_name or '미상'} · "
        f"추출 신뢰도: {int(round(task.confidence * 100))}% · "
        f"생성일: {_dt.date.today().isoformat()}"
    ).italic = True

    document.add_paragraph("─" * 30)

    title = document.add_heading(doc_type_label, level=0)
    for r in title.runs:
        r.font.color.rgb = RGBColor(0x14, 0x14, 0x13)
    return document


def _add_field(document, label: str, value: str):
    p = document.add_paragraph()
    p.add_run(f"{label}: ").bold = True
    p.add_run(value or "(확인 필요)")


def _due_label(task: Task) -> str:
    due = date_utils.parse_iso(task.due_date)
    if not due:
        return "날짜 확인 필요"
    days = date_utils.days_until(due)
    return f"{due.isoformat()} ({date_utils.format_d_day(days)})"


def _footer_review(document):
    from docx.shared import RGBColor

    document.add_paragraph("─" * 30)
    p = document.add_paragraph()
    run = p.add_run("검토 확인: 본 초안은 교사의 최종 검토·수정 후 사용해야 합니다. "
                    "결재선, 금액, 날짜, 제출처, 개인정보 처리 여부를 반드시 확인하세요.")
    run.font.color.rgb = RGBColor(0xB5, 0x33, 0x33)


def _save(document, prefix: str, task: Task, output_dir: Path | None) -> Path:
    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{prefix}_{_safe_name(task.title)}.docx"
    document.save(path)
    return path


# --- Draft types ---------------------------------------------------------
def generate_approval_draft(task: Task, source_name: str = "", output_dir: Path | None = None) -> Path:
    document = _new_document("내부결재(품의) 초안", task, source_name)
    _add_field(document, "제목", task.title)
    _add_field(document, "업무 분류", task.category)
    _add_field(document, "담당", task.owner or "미지정")
    _add_field(document, "마감/시행일", _due_label(task))

    document.add_heading("1. 목적", level=1)
    document.add_paragraph(task.summary or "(요약 확인 필요)")

    document.add_heading("2. 추진 내용", level=1)
    document.add_paragraph("가. 관련 공문에 따른 업무 추진")
    document.add_paragraph("나. 제출/이행 사항: " + (task.outputs_text() or "(확인 필요)"))

    document.add_heading("3. 소요 예산", level=1)
    document.add_paragraph("□ 예산 과목/산출내역: (확인 필요)  □ 증빙: (확인 필요)")

    document.add_heading("4. 행정사항", level=1)
    document.add_paragraph("가. 붙임 문서 검토 후 결재 상신")
    document.add_paragraph("나. 제출처 및 기한 재확인")

    _footer_review(document)
    return _save(document, "내부결재초안", task, output_dir)


def generate_official_memo_draft(task: Task, source_name: str = "", output_dir: Path | None = None) -> Path:
    document = _new_document("공문 시행문 초안", task, source_name)
    _add_field(document, "수신", "(수신처 확인 필요)")
    _add_field(document, "제목", task.title)
    document.add_paragraph()
    document.add_paragraph("1. 관련: (관련 공문 번호 확인 필요)")
    document.add_paragraph(
        f"2. 위 호와 관련하여 「{task.title}」 업무를 다음과 같이 안내하오니 "
        "기한 내 협조하여 주시기 바랍니다."
    )
    document.add_paragraph(f"   가. 제출 기한: {_due_label(task)}")
    document.add_paragraph(f"   나. 제출 서류: {task.outputs_text() or '(확인 필요)'}")
    document.add_paragraph(f"   다. 담당: {task.owner or '(확인 필요)'}")
    document.add_paragraph()
    document.add_paragraph("붙임  관련 서식 1부.  끝.")
    _footer_review(document)
    return _save(document, "공문시행문초안", task, output_dir)


def generate_result_report_draft(task: Task, source_name: str = "", output_dir: Path | None = None) -> Path:
    document = _new_document("결과보고서 초안", task, source_name)
    _add_field(document, "사업/행사명", task.title)
    _add_field(document, "담당", task.owner or "미지정")
    _add_field(document, "기간/일자", _due_label(task))

    document.add_heading("1. 추진 개요", level=1)
    document.add_paragraph(task.summary or "(개요 확인 필요)")
    document.add_heading("2. 추진 실적", level=1)
    document.add_paragraph("가. 주요 활동: (작성 필요)")
    document.add_paragraph("나. 참여 현황: (작성 필요)")
    document.add_heading("3. 예산 집행 결과", level=1)
    document.add_paragraph("□ 편성액 / 집행액 / 잔액: (작성 필요)  □ 정산·증빙 첨부 여부: (확인 필요)")
    document.add_heading("4. 성과 및 개선점", level=1)
    document.add_paragraph("가. 성과: (작성 필요)")
    document.add_paragraph("나. 개선/건의: (작성 필요)")
    document.add_heading("5. 붙임", level=1)
    document.add_paragraph("결과 사진, 명단, 정산서 등 (개인정보 포함 시 별도 보안 처리)")
    _footer_review(document)
    return _save(document, "결과보고서초안", task, output_dir)


def generate_notice_draft(task: Task, source_name: str = "", output_dir: Path | None = None) -> Path:
    document = _new_document("안내문 초안", task, source_name)
    document.add_paragraph(f"제목: {task.title}")
    document.add_paragraph()
    document.add_paragraph("안녕하십니까. 학교 교육활동에 늘 협조해 주셔서 감사합니다.")
    document.add_paragraph(
        f"「{task.title}」와 관련하여 아래와 같이 안내드립니다."
    )
    document.add_paragraph(f"• 일정/기한: {_due_label(task)}")
    document.add_paragraph(f"• 제출/준비 사항: {task.outputs_text() or '(확인 필요)'}")
    document.add_paragraph(f"• 문의: {task.owner or '담당 부서'}")
    document.add_paragraph()
    document.add_paragraph("※ 개인정보가 포함된 회신은 안전한 방법으로 제출하여 주시기 바랍니다.")
    _footer_review(document)
    return _save(document, "안내문초안", task, output_dir)


def generate_handover_draft(task: Task, source_name: str = "", output_dir: Path | None = None,
                            handover=None) -> Path:
    document = _new_document("업무 인수인계서 초안", task, source_name)
    _add_field(document, "업무명", task.title)
    _add_field(document, "업무 분류", task.category)
    _add_field(document, "담당", task.owner or "미지정")

    document.add_heading("1. 업무 목적", level=1)
    document.add_paragraph(getattr(handover, "purpose", "") or task.summary or "(작성 필요)")
    document.add_heading("2. 연간 추진 시기", level=1)
    document.add_paragraph(getattr(handover, "yearly_timing", "") or _due_label(task))
    document.add_heading("3. 추진 절차", level=1)
    document.add_paragraph("공문 접수 → 계획 수립 → 결재 → 시행 → 결과보고/정산 → 인계")
    document.add_heading("4. 관련 파일", level=1)
    document.add_paragraph(getattr(handover, "related_files", "") or (source_name or "(확인 필요)"))
    document.add_heading("5. 유의사항 / 자주 하는 실수", level=1)
    document.add_paragraph(getattr(handover, "caution_points", "")
                           or "마감일·제출처 변경, 예산 과목 혼동, 개인정보 동의서 누락 주의")
    document.add_heading("6. 내년도 담당자 팁", level=1)
    document.add_paragraph(getattr(handover, "next_year_tips", "")
                           or "전년도 문서를 먼저 비교하고, 날짜·담당·예산·제출처를 우선 갱신하세요.")
    _footer_review(document)
    return _save(document, "인수인계서초안", task, output_dir)


# Registry used by the export service / UI buttons.
DRAFT_GENERATORS = {
    "approval": ("내부결재(품의) 초안 생성", generate_approval_draft),
    "memo": ("공문 시행문 초안 생성", generate_official_memo_draft),
    "report": ("결과보고서 초안 생성", generate_result_report_draft),
    "notice": ("안내문 초안 생성", generate_notice_draft),
    "handover": ("인수인계서 초안 생성", generate_handover_draft),
}
