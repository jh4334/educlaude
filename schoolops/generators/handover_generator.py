"""Handover note builder.

Turns a completed (or any) task into a draft HandoverNote with purpose,
yearly timing, procedure, related files, caution points, common mistakes,
and next-year tips. The teacher edits before persisting.
"""
from __future__ import annotations

from ..models import HandoverNote, Task
from ..utils import date_utils

# Category-specific caution and tip templates.
_CATEGORY_CAUTIONS = {
    "예산": "예산 과목·산출내역 확인, 원인행위 시점 준수, 정산·증빙(영수증/사진) 누락 주의",
    "연수": "출장 처리, 연수비 정산, 참석자 명단 개인정보 처리(동의) 주의",
    "행사": "안전 계획, 사진·결과보고 자료 확보, 예산 집행 시기 주의",
    "보고": "제출처·서식 변경 여부, 마감일 엄수, 전년도 대비 항목 변경 확인",
    "일반": "제출처·기한 변경 여부 확인, 관련 부서 협조 라인 점검",
}

_COMMON_MISTAKES = (
    "마감일을 전년도 기준으로 착각",
    "제출처(교육청/에듀파인/접수처) 변경 미확인",
    "예산 과목 혼동 및 증빙 누락",
    "명단·동의서 등 개인정보 서류 보안 처리 누락",
)


def build_handover_note(task: Task, related_files: str = "") -> HandoverNote:
    due = date_utils.parse_iso(task.due_date)
    timing = (
        f"{due.month}월경 (마감 {due.isoformat()})" if due
        else "연중 시기 확인 필요"
    )
    caution = _CATEGORY_CAUTIONS.get(task.category, _CATEGORY_CAUTIONS["일반"])
    caution_full = caution + " / 자주 하는 실수: " + "; ".join(_COMMON_MISTAKES)

    next_year_tips = (
        "전년도 문서를 먼저 비교한 뒤 날짜·담당·예산·제출처를 우선 갱신하세요. "
        f"제출물({task.outputs_text() or '확인 필요'})을 체크리스트로 만들면 누락을 줄일 수 있습니다."
    )

    return HandoverNote(
        task_id=task.task_id or 0,
        purpose=task.summary or task.title,
        yearly_timing=timing,
        caution_points=caution_full,
        related_files=related_files or "관련 공문 원본 및 생성 산출물",
        next_year_tips=next_year_tips,
    )
