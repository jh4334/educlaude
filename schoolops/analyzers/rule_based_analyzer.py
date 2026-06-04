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
# 수신: ... / 수신처: ...
_RECIPIENT_RE = re.compile(r"수\s*신\s*처?\s*[:：]\s*([^\n]+)")
# 문서번호: ... / 문서 번호: ...
_DOCNUM_RE = re.compile(r"문\s*서\s*번\s*호\s*[:：]\s*([^\n]+)")
# 관련: ...호 / 관련 공문: ...
_RELATED_RE = re.compile(r"관\s*련\s*(?:공문)?\s*[:：]\s*([^\n]+)")

# Context hints used to label each detected date by its purpose.
_SUBMISSION_HINTS = ("제출 기한", "제출기한", "제출일", "마감", "까지", "제출", "기한")
_APPLICATION_HINTS = ("신청 기간", "신청기간", "신청", "접수")
_EVENT_HINTS = ("행사일", "행사", "실시", "개최", "일시")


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
    # --- B: richer extraction -------------------------------------------
    recipient: str | None = None       # 수신처
    doc_number: str | None = None      # 문서번호
    related_doc: str | None = None     # 관련 공문
    deadline_label: str = ""           # submission / application / event / general
    labeled_deadlines: list = field(default_factory=list)  # [(label, date)]
    low_confidence_fields: list[str] = field(default_factory=list)
    # field name → original-text snippet showing where the value came from
    evidence: dict = field(default_factory=dict)


def _classify_date_context(context: str) -> str:
    """Label a date by the keywords surrounding it."""
    if any(h in context for h in _SUBMISSION_HINTS):
        return "submission"
    if any(h in context for h in _APPLICATION_HINTS):
        return "application"
    if any(h in context for h in _EVENT_HINTS):
        return "event"
    return "general"


# Korean label for each date purpose, for display.
_LABEL_KO = {
    "submission": "제출 마감", "application": "신청/접수",
    "event": "행사/실시", "general": "기타 일자",
}

# Preference order when choosing the single due_date.
_LABEL_PRIORITY = {"submission": 0, "application": 1, "general": 2, "event": 3}


def _select_deadline(text: str, ref: _dt.date) -> tuple[_dt.date | None, str, list, str]:
    """Pick the best submission deadline from all dates, with labels.

    Returns (chosen_date, chosen_label, [(label, date), ...], evidence_line).
    A submission-type date wins over an earlier application/event date —
    this fixes picking 신청 시작일 instead of the real 제출 마감.
    """
    dates = date_utils.extract_dates(text, ref)
    if not dates:
        return None, "", [], ""

    labeled: list[tuple[str, _dt.date]] = []
    starts: dict[_dt.date, int] = {}
    for pd in dates:
        if pd.start >= 0:
            window = text[max(0, pd.start - 30): pd.start + len(pd.raw)]
        else:
            window = ""
        labeled.append((_classify_date_context(window), pd.date))
        starts.setdefault(pd.date, pd.start)

    # Choose by (label priority, earliest date) so the earliest submission
    # deadline wins; falls back gracefully when no submission date exists.
    chosen_label, chosen_date = min(
        labeled, key=lambda ld: (_LABEL_PRIORITY.get(ld[0], 9), ld[1])
    )
    evidence = _line_at(text, starts.get(chosen_date, -1))
    return chosen_date, chosen_label, labeled, evidence


def _line_at(text: str, pos: int, max_len: int = 90) -> str:
    """Return the trimmed source line that contains char offset *pos*."""
    if pos < 0 or pos >= len(text):
        return ""
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    if end == -1:
        end = len(text)
    line = text[start:end].strip()
    return line[:max_len]


def _line_containing(text: str, needle: str | None, max_len: int = 90) -> str:
    """Return the first source line that contains *needle*."""
    if not needle:
        return ""
    idx = text.find(needle)
    return _line_at(text, idx, max_len) if idx != -1 else ""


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


def _extract_owner(text: str) -> tuple[str | None, str]:
    """Return (owner, evidence_line)."""
    m = _OWNER_LINE_RE.search(text)
    if m:
        return m.group(1), _line_at(text, m.start())
    # Fall back to any department keyword mention.
    for kw in ("행정실", "교무부", "연구부", "정보부", "학년부"):
        idx = text.find(kw)
        if idx != -1:
            return kw, _line_at(text, idx)
    return None, ""


def _extract_issuer(text: str) -> str | None:
    m = _ISSUER_RE.search(text)
    return m.group(1) if m else None


def _first_group(pattern: re.Pattern, text: str, max_len: int = 60) -> str | None:
    m = pattern.search(text)
    if not m:
        return None
    return m.group(1).strip()[:max_len] or None


def _build_summary(
    title: str, due: _dt.date | None, owner: str | None,
    outputs: list[str], category: str,
    recipient: str | None = None, related_doc: str | None = None,
    labeled_deadlines: list | None = None,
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
    if recipient:
        parts.append(f"수신 {recipient}")
    if related_doc:
        parts.append(f"관련 {related_doc}")
    # When multiple distinct dates exist, list the others for awareness.
    if labeled_deadlines and len(labeled_deadlines) > 1:
        others = [
            f"{_LABEL_KO.get(lbl, '기타')} {d.isoformat()}"
            for lbl, d in labeled_deadlines if d != due
        ]
        if others:
            parts.append("기타 일정: " + ", ".join(others[:3]))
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

    # B: pick the submission-type deadline (not merely the earliest date).
    due_date, deadline_label, labeled_deadlines, due_evidence = _select_deadline(text, ref)
    parsed = date_utils.extract_dates(text, ref)
    due_raw = next((p.raw for p in parsed if p.date == due_date), None)

    owner, owner_evidence = _extract_owner(text)
    issuer = _extract_issuer(text)
    recipient = _first_group(_RECIPIENT_RE, text)
    doc_number = _first_group(_DOCNUM_RE, text)
    related_doc = _first_group(_RELATED_RE, text)
    privacy = privacy_utils.scan(text)

    # --- Field-level source evidence (why the system extracted each value) ---
    evidence: dict[str, str] = {}
    if due_date and due_evidence:
        evidence["마감일"] = due_evidence
    if owner and owner_evidence:
        evidence["담당"] = owner_evidence
    if recipient:
        evidence["수신처"] = _line_containing(text, recipient)
    if doc_number:
        evidence["문서번호"] = _line_containing(text, doc_number)
    if related_doc:
        evidence["관련공문"] = _line_containing(text, related_doc)
    if required_outputs:
        out_line = _line_containing(text, "제출 서류") or _line_containing(text, "붙임")
        if out_line:
            evidence["제출물"] = out_line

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

    # B: flag fields that need a teacher's eye.
    low_conf: list[str] = []
    if due_date is not None and deadline_label != "submission":
        low_conf.append(
            f"마감일 확인 필요 — 자동 인식 일자가 '{_LABEL_KO.get(deadline_label, '기타')}' 성격입니다"
        )
    if needs_submission and due_date is None:
        low_conf.append("제출 요구 정황은 있으나 마감일 미인식")
    if owner is None and needs_submission:
        low_conf.append("담당 미인식 — 확인 필요")

    summary = _build_summary(
        title, due_date, owner, required_outputs, category,
        recipient, related_doc, labeled_deadlines,
    )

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
        recipient=recipient,
        doc_number=doc_number,
        related_doc=related_doc,
        deadline_label=deadline_label,
        labeled_deadlines=labeled_deadlines,
        low_confidence_fields=low_conf,
        evidence=evidence,
    )
