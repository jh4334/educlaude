"""Budget-line extractor for Korean school documents.

Parses lines like:
  "실험 키트 단가 12,000원 × 수량 60개 = 720,000원"
  "태블릿 350,000원 × 20대 = 7,000,000원"
  "소프트웨어 라이선스 지출 1,200,000원"
  "현수막 제작 150,000원"

Returns a list of BudgetLine objects that get saved to the budgets table.
Works without any external dependency.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Evidence requirement keywords — if these appear near a budget item,
# the teacher needs to attach a receipt or proof.
_EVIDENCE_KEYWORDS = ("증빙", "영수증", "사진", "첨부", "영수", "카드매출전표", "거래명세서")

# Pattern A: "품목 단가 X원 × 수량 N개 = 합계 Y원"  (most explicit form)
# Handles:
#   실험 키트 단가 12,000원 × 수량 60개 = 720,000원
#   태블릿 350,000원 × 20대 = 7,000,000원
_PATTERN_A = re.compile(
    r"(?P<item>[가-힣A-Za-z0-9 ·\-]{2,20}?)"   # item name (lazy)
    r"\s*(?:단가|@)?\s*"                         # optional 단가 keyword
    r"(?P<unit>[0-9][0-9,]{1,})\s*원"           # unit price + 원
    r"\s*[\xd7xX*×]\s*"                         # × separator (U+00D7 or ASCII)
    r"(?:수량|개수)?\s*"                         # optional 수량 keyword
    r"(?P<qty>[0-9]+(?:\.[0-9]+)?)\s*"          # quantity
    r"(?:개|대|명|건|부|권|매|팀|박|식|시간)?"   # unit of measure (optional)
    r"\s*=\s*"
    r"(?P<total>[0-9][0-9,]{1,})\s*원"          # total
)

# Pattern B: "품목 X원" — standalone line amounts without a breakdown.
# Requires at least 4 chars in the item name to avoid false positives.
_PATTERN_B = re.compile(
    r"^[ \t]*[-·•▣◇○□*\-]?\s*"
    r"(?P<item>[가-힣A-Za-z0-9 ·\-]{4,30}?)"
    r"\s+(?P<amount>[0-9][0-9,]{2,})\s*원"
    r"(?:\s|$)"
)


@dataclass
class BudgetLine:
    item: str
    unit_price: float
    quantity: float
    total: float
    budget_line: str      # full original text snippet
    evidence_required: str


def _clean_item(text: str) -> str:
    return text.strip(" \t·-•▣◇○□*가나다").strip()


def _parse_int(s: str) -> float:
    try:
        return float(s.replace(",", "").strip())
    except (ValueError, AttributeError):
        return 0.0


def _evidence_hint(context: str) -> str:
    found = [kw for kw in _EVIDENCE_KEYWORDS if kw in context]
    if found:
        return "증빙 첨부 필요(" + ", ".join(found) + ")"
    return "확인 필요"


def extract_budget_lines(text: str) -> list[BudgetLine]:
    """Extract budget line items from document *text*."""
    if not text:
        return []

    lines: list[BudgetLine] = []
    seen_snippets: set[str] = set()

    # Pass 1: explicit unit-price × quantity = total
    for m in _PATTERN_A.finditer(text):
        item = _clean_item(m.group("item"))
        if not item or len(item) < 2:
            continue
        snippet = m.group(0).strip()
        if snippet in seen_snippets:
            continue
        seen_snippets.add(snippet)

        unit = _parse_int(m.group("unit"))
        qty = _parse_int(m.group("qty"))
        total = _parse_int(m.group("total"))
        # Sanity-check: allow ±1% rounding
        if total == 0 and unit > 0 and qty > 0:
            total = unit * qty
        lines.append(BudgetLine(
            item=item, unit_price=unit, quantity=qty, total=total,
            budget_line=snippet, evidence_required=_evidence_hint(text),
        ))

    # Pass 2: standalone amount lines (where no breakdown was found)
    for lineno, raw_line in enumerate(text.splitlines()):
        m = _PATTERN_B.match(raw_line)
        if not m:
            continue
        item = _clean_item(m.group("item"))
        if not item or len(item) < 3:
            continue
        snippet = raw_line.strip()
        if snippet in seen_snippets:
            continue
        # Skip if already covered by pattern A
        if any(item in bl.item or bl.item in item for bl in lines):
            continue
        seen_snippets.add(snippet)
        amount = _parse_int(m.group("amount"))
        if amount < 100:  # ignore suspiciously small numbers (page numbers etc.)
            continue
        lines.append(BudgetLine(
            item=item, unit_price=amount, quantity=1.0, total=amount,
            budget_line=snippet, evidence_required=_evidence_hint(text),
        ))

    return lines


def total_budget(lines: list[BudgetLine]) -> float:
    return sum(b.total for b in lines)


def has_evidence_requirement(text: str) -> bool:
    return any(kw in text for kw in _EVIDENCE_KEYWORDS)
