"""Rule-based analyzer for Korean school documents.

This is the heart of the local-first, no-API-key path. It detects:
  - deadlines (제출 기한 / 마감 / 까지 / 신청 기간 ...)
  - task title and category
  - owner (담당 / 부장 / 행정실 ...)
  - required outputs (계획서 / 결과보고서 / 명단 ...)
  - budget-related content (예산 / 품의 / 집행 / 정산 ...)
  - privacy signals (delegated to privacy_utils)

It returns an AnalysisResult that the task_service maps onto a Task.
Confidence reflects how many strong signals were found.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field

from ..utils import date_utils, privacy_utils, text_utils

# --- Keyword dictionaries (from the product spec) ------------------------
DEADLINE_KEYWORDS = (
    "제출 기한", "제출기한", "마감", "신청 기간", "신청기간", "제출일", "기한", "까지",
)
REQUIRED_OUTPUT_KEYWORDS = (
    "계획서", "결과보고서", "보고서", "명단", "신청서", "예산집행계획",
    "정산서", "사진", "회의록", "동의서", "첨부파일", "첨부",
)
BUDGET_KEYWORDS = (
    "예산", "품의", "집행", "정산", "원인행위", "지출", "산출내역",
    "단가", "수량", "금액",
)
OWNER_KEYWORDS = (
    "담당자", "담당", "부장", "행정실", "교무부", "연구부", "정보부",
    "학년부", "업무담당자",
)

# Category inference keyword → label
_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("연수", ("직무연수", "연수", "출장")),
    ("행사", ("과학의 날", "행사", "대회", "체험", "축제", "운영 계획", "운영계획")),
    ("보고", ("결과보고", "실적보고", "보고서 제출")),
    ("공모", ("공모", "모집", "선발", "응모")),
    ("예산", ("예산", "품의", "집행", "정산", "지출", "원인행위", "정산서")),
]

# owner extraction: "담당: 정보부 김과학 부장" / "업무담당자: 홍길동" / "담당(연구부)"
# Require a separator and stay on the same line so we don't capture the next
# line's first word (e.g. 발신/수신) after a bare "담당".
_OWNER_LINE_RE = re.compile(
    r"(?:업무담당자|담당자|담당)[ \t]*[:：(][ \t]*"
    r"(행정실|교무부|연구부|정보부|학년부|[가-힣]+부|[가-힣]{2,4})"
)
# Title preference: an explicit 제목 line.
_TITLE_RE = re.compile(r"제\s*목\s*[:：]\s*(.+)")
# Money like 1,200,000원 or 30,000 원
_MONEY_RE = re.compile(r"([0-9][0-9,]{2,})\s*원")
# issuer like "○○교육청", "○○고등학교", "교육부"
_ISSUER_RE = re.compile(r"([가-힣]{2,}(교육청|교육지원청|교육부|초등학교|중학교|고등학교))")


@dataclass
class AnalysisResult:
    title: str
    category: str
    due_date: _dt.date | None
    due_date_raw: str | None
    owner: str | None
    issuer: str | None
    required_outputs: list[str]
    budget_terms: list[str]
    money_values: list[int]
    deadline_keywords: list[str]
    privacy: privacy_utils.PrivacyFinding
    summary: str
    confidence: float
    needs_submission: bool
    signals: dict = field(default_factory=dict)


def _infer_category(text: str, has_budget: bool, has_outputs: bool) -> str:
    for label, keywords in _CATEGORY_RULES:
        if any(kw in text for kw in keywords):
            return label
    if has_budget:
        return "예산"
    if has_outputs:
        return "보고"
    return "일반"


def _extract_title(text: str, title_hint: str | None) -> str:
    if title_hint:
        return title_hint
    m = _TITLE_RE.search(text)
    if m:
        return m.group(1).strip()[:80]
    return text_utils.first_nonempty_line(text)


def _extract_owner(text: str) -> str | None:
    m = _OWNER_LINE_RE.search(text)
    if m:
        return m.group(1)
    # Fall back to any department keyword mention.
    for kw in ("행정실", "교무부", "연구부", "정보부", "학년부"):
        if kw in text:
            return kw
    return None


def _extract_issuer(text: str) -> str | None:
    m = _ISSUER_RE.search(text)
    return m.group(1) if m else None


def _build_summary(
    title: str, due: _dt.date | None, owner: str | None,
    outputs: list[str], category: str,
) -> str:
    parts = [f"[{category}] {title}"]
    if due:
        d_days = date_utils.days_until(due)
        parts.append(f"마감 {due.isoformat()} ({date_utils.format_d_day(d_days)})")
    else:
        parts.append("마감일 미확인 — 원문 확인 필요")
    if owner:
        parts.append(f"담당 {owner}")
    if outputs:
        parts.append("제출물: " + ", ".join(outputs[:4]))
    return " · ".join(parts)


def analyze_document(
    text: str,
    title_hint: str | None = None,
    reference: _dt.date | None = None,
) -> AnalysisResult:
    """Analyze raw document *text* into a structured AnalysisResult."""
    text = text or ""
    ref = reference or _dt.date.today()

    title = _extract_title(text, title_hint)

    deadline_kw = text_utils.contains_any(text, list(DEADLINE_KEYWORDS))
    output_kw = text_utils.contains_any(text, list(REQUIRED_OUTPUT_KEYWORDS))
    budget_kw = text_utils.contains_any(text, list(BUDGET_KEYWORDS))

    # De-duplicate required outputs while preserving order.
    required_outputs: list[str] = []
    for kw in output_kw:
        canonical = "보고서" if kw == "결과보고서" else kw
        if kw == "첨부":
            canonical = "첨부파일"
        if canonical not in required_outputs:
            required_outputs.append(canonical)

    due_date = date_utils.earliest_deadline(text, ref)
    parsed = date_utils.extract_dates(text, ref)
    due_raw = parsed[0].raw if parsed else None

    owner = _extract_owner(text)
    issuer = _extract_issuer(text)
    privacy = privacy_utils.scan(text)

    money_values = []
    for m in _MONEY_RE.findall(text):
        try:
            money_values.append(int(m.replace(",", "")))
        except ValueError:
            continue

    has_budget = bool(budget_kw)
    has_outputs = bool(required_outputs)
    category = _infer_category(text, has_budget, has_outputs)

    # Does the document seem to demand a submission?
    needs_submission = bool(deadline_kw) or "제출" in text or has_outputs

    # --- Confidence: count strong signals -----------------------------
    signals = {
        "deadline": bool(due_date),
        "deadline_keyword": bool(deadline_kw),
        "outputs": has_outputs,
        "owner": bool(owner),
        "budget": has_budget,
        "issuer": bool(issuer),
    }
    weights = {
        "deadline": 0.30, "deadline_keyword": 0.10, "outputs": 0.25,
        "owner": 0.15, "budget": 0.10, "issuer": 0.10,
    }
    confidence = round(sum(weights[k] for k, v in signals.items() if v), 2)
    confidence = min(confidence, 0.99)

    summary = _build_summary(title, due_date, owner, required_outputs, category)

    return AnalysisResult(
        title=title,
        category=category,
        due_date=due_date,
        due_date_raw=due_raw,
        owner=owner,
        issuer=issuer,
        required_outputs=required_outputs,
        budget_terms=budget_kw,
        money_values=money_values,
        deadline_keywords=deadline_kw,
        privacy=privacy,
        summary=summary,
        confidence=confidence,
        needs_submission=needs_submission,
        signals=signals,
    )
