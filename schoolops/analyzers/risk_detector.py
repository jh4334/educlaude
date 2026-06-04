"""Risk scoring for analyzed school tasks.

Rules (from the product spec):
  HIGH if any of:
    - deadline within 7 days
    - privacy-like content detected
    - budget / evidence terms appear
    - 3+ required outputs
    - seems to require submission but no date detected
  MEDIUM if a deadline, output, or owner is detected
  LOW otherwise (likely a simple notice)
"""
from __future__ import annotations

from dataclasses import dataclass

from ..models import RISK_HIGH, RISK_LOW, RISK_MEDIUM
from ..utils import date_utils
from .rule_based_analyzer import AnalysisResult


@dataclass
class RiskAssessment:
    level: str
    reasons: list[str]

    @property
    def is_high(self) -> bool:
        return self.level == RISK_HIGH


def assess_risk(result: AnalysisResult, reference=None) -> RiskAssessment:
    reasons: list[str] = []
    high = False

    days = date_utils.days_until(result.due_date, reference)
    if days is not None and 0 <= days <= 7:
        high = True
        reasons.append(f"마감 임박(D-{days}) — 7일 이내")
    elif days is not None and days < 0:
        high = True
        reasons.append(f"마감 경과(D+{abs(days)}) — 즉시 확인 필요")

    if result.privacy.has_privacy:
        high = True
        reasons.append("개인정보 의심 내용 포함")

    if result.budget_terms:
        high = True
        reasons.append("예산·증빙 관련 업무 — 정산/증빙 확인 필요")

    if len(result.required_outputs) >= 3:
        high = True
        reasons.append(f"제출물 {len(result.required_outputs)}건 — 누락 위험")

    if result.needs_submission and result.due_date is None:
        high = True
        reasons.append("제출 요구 정황은 있으나 마감일 미확인")

    if high:
        return RiskAssessment(RISK_HIGH, reasons)

    # Medium: at least one actionable signal present.
    if result.due_date or result.required_outputs or result.owner:
        if result.due_date:
            reasons.append(f"마감일 확인됨(D-{days})" if days is not None else "마감일 확인됨")
        if result.required_outputs:
            reasons.append(f"제출물 {len(result.required_outputs)}건")
        if result.owner:
            reasons.append(f"담당 식별: {result.owner}")
        return RiskAssessment(RISK_MEDIUM, reasons)

    reasons.append("단순 안내성 공문으로 추정")
    return RiskAssessment(RISK_LOW, reasons)
