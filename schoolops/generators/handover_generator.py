"""Handover note builder.

Turns a completed (or any) task into a draft HandoverNote with purpose,
yearly timing, step-by-step procedure, related files, caution points,
common mistakes, and next-year tips. The teacher edits before persisting.

Year is inferred from the task's due_date (or today's year) so handover
notes can be grouped and compared across academic years.
"""
from __future__ import annotations

import datetime as _dt

from ..models import HandoverNote, Task
from ..utils import date_utils

# Category-specific caution and tip templates.
_CATEGORY_CAUTIONS = {
    "예산": "예산 과목·산출내역 확인, 원인행위 시점 준수, 정산·증빙(영수증/사진) 누락 주의",
    "연수": "출장 처리, 연수비 정산, 참석자 명단 개인정보 처리(동의) 주의",
    "행사": "안전 계획, 사진·결과보고 자료 확보, 예산 집행 시기 주의",
    "보고": "제출처·서식 변경 여부, 마감일 엄수, 전년도 대비 항목 변경 확인",
    "공모": "선발 기준 공정성, 공모 서식·증빙 변경 여부 확인",
    "일반": "제출처·기한 변경 여부 확인, 관련 부서 협조 라인 점검",
}

_CATEGORY_PROCEDURES = {
    "예산": (
        "① 공문 접수 및 사업 목적 파악\n"
        "② 예산 과목·산출내역 확인 및 품의서 작성\n"
        "③ 결재(내부결재) → 원인행위 발생\n"
        "④ 집행 후 증빙(영수증·사진) 확보\n"
        "⑤ 정산서 작성 및 에듀파인 입력\n"
        "⑥ 결과보고서 + 정산서 제출"
    ),
    "연수": (
        "① 연수 공문 접수 및 대상자 선정\n"
        "② 신청서·명단(개인정보 동의 포함) 제출\n"
        "③ 출장 처리(필요시 출장계획서 결재)\n"
        "④ 연수 이수 후 이수증 확보\n"
        "⑤ 연수비 정산(해당 시)"
    ),
    "행사": (
        "① 행사 공문 접수 및 운영 계획서 작성\n"
        "② 결재 → 예산 품의(필요시)\n"
        "③ 행사 준비 및 안전 계획 수립\n"
        "④ 행사 운영 → 사진 촬영·기록\n"
        "⑤ 결과보고서 + 정산서 제출"
    ),
    "보고": (
        "① 공문 접수 및 제출 서식·기한 확인\n"
        "② 담당 부서 데이터 취합\n"
        "③ 보고서 작성 및 검토\n"
        "④ 결재 후 기한 내 제출"
    ),
    "일반": (
        "① 공문 접수 및 내용 파악\n"
        "② 담당 부서 배분 또는 공지\n"
        "③ 이행 사항 확인 및 회신(필요시)"
    ),
}

_COMMON_MISTAKES = (
    "마감일을 전년도 기준으로 착각",
    "제출처(교육청/에듀파인/접수처) 변경 미확인",
    "예산 과목 혼동 및 증빙 누락",
    "명단·동의서 등 개인정보 서류 보안 처리 누락",
)


def _infer_year(task: Task) -> int:
    due = date_utils.parse_iso(task.due_date)
    return due.year if due else _dt.date.today().year


def build_handover_note(task: Task, related_files: str = "") -> HandoverNote:
    due = date_utils.parse_iso(task.due_date)
    year = _infer_year(task)
    timing = (
        f"{due.month}월경 (마감 {due.isoformat()})" if due
        else "연중 시기 확인 필요"
    )
    caution = _CATEGORY_CAUTIONS.get(task.category, _CATEGORY_CAUTIONS["일반"])
    caution_full = caution + "\n자주 하는 실수: " + "; ".join(_COMMON_MISTAKES)

    procedure = _CATEGORY_PROCEDURES.get(task.category, _CATEGORY_PROCEDURES["일반"])

    next_year_tips = (
        "전년도 문서를 먼저 비교한 뒤 날짜·담당·예산·제출처를 우선 갱신하세요. "
        f"제출물({task.outputs_text() or '확인 필요'})을 체크리스트로 만들면 누락을 줄일 수 있습니다."
    )

    return HandoverNote(
        task_id=task.task_id or 0,
        year=year,
        purpose=task.summary or task.title,
        yearly_timing=timing,
        procedure=procedure,
        caution_points=caution_full,
        related_files=related_files or "관련 공문 원본 및 생성 산출물",
        next_year_tips=next_year_tips,
    )
