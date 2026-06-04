"""Privacy detection for Korean school documents.

Detects phone numbers, resident-registration-number-like patterns,
emails, and privacy-related Korean keywords. This is a *defensive*
heuristic so the UI can warn teachers before they accidentally process
or export personal data. It never transmits anything externally.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# 010-1234-5678 / 010 1234 5678 / 01012345678 / 02-123-4567
_PHONE_RE = re.compile(r"(?<!\d)(01[016789]|0\d{1,2})[-.\s]?\d{3,4}[-.\s]?\d{4}(?!\d)")
# Resident registration number-like: 6 digits - 7 digits (YYMMDD-XXXXXXX)
_RRN_RE = re.compile(r"(?<!\d)\d{6}\s*[-]\s*[1-4]\d{6}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

PRIVACY_KEYWORDS = (
    "주민등록번호", "주민번호", "연락처", "휴대전화", "휴대폰", "전화번호",
    "주소", "보호자", "학부모", "생년월일", "개인정보", "가족관계",
)


@dataclass
class PrivacyFinding:
    has_privacy: bool = False
    phone_count: int = 0
    rrn_count: int = 0
    email_count: int = 0
    keywords: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def severity(self) -> str:
        if self.rrn_count or self.phone_count >= 2:
            return "high"
        if self.has_privacy:
            return "medium"
        return "none"

    def summary(self) -> str:
        if not self.has_privacy:
            return "개인정보 의심 패턴이 발견되지 않았습니다."
        return " · ".join(self.reasons)


def scan(text: str) -> PrivacyFinding:
    """Scan *text* for privacy-sensitive patterns and keywords."""
    finding = PrivacyFinding()
    if not text:
        return finding

    phones = _PHONE_RE.findall(text)
    rrns = _RRN_RE.findall(text)
    emails = _EMAIL_RE.findall(text)
    found_keywords = [kw for kw in PRIVACY_KEYWORDS if kw in text]

    finding.phone_count = len(phones)
    finding.rrn_count = len(rrns)
    finding.email_count = len(emails)
    finding.keywords = found_keywords

    if finding.rrn_count:
        finding.reasons.append(f"주민등록번호 형식 {finding.rrn_count}건 의심")
    if finding.phone_count:
        finding.reasons.append(f"전화번호 형식 {finding.phone_count}건 의심")
    if finding.email_count:
        finding.reasons.append(f"이메일 주소 {finding.email_count}건 포함")
    if found_keywords:
        finding.reasons.append("개인정보 키워드: " + ", ".join(found_keywords))

    finding.has_privacy = bool(
        finding.rrn_count or finding.phone_count or finding.email_count or found_keywords
    )
    return finding


def redact(text: str) -> str:
    """Return *text* with detected personal patterns masked.

    Used only for safe on-screen previews; the stored original is never
    altered, and nothing is sent off-device.
    """
    if not text:
        return ""
    text = _RRN_RE.sub("******-*******", text)
    text = _PHONE_RE.sub("010-****-****", text)
    text = _EMAIL_RE.sub("****@****", text)
    return text
