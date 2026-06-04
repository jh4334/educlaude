"""Optional OpenAI-backed analyzer.

DESIGN PRINCIPLE (privacy & trust):
  - The app is fully functional with NO API key using the rule-based path.
  - This module is structured so AI analysis can be layered on later.
  - Original documents are NEVER sent to an external API silently.
    External calls require an explicit `user_consent=True` flag that the
    UI only sets when the teacher clicks an explicit consent control.
  - When consent is given, text is privacy-redacted before transmission.

In this MVP the network call is intentionally left unimplemented; the
function returns a clear status instead of performing a hidden upload.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import CONFIG
from ..utils import privacy_utils


@dataclass
class AIAnalysisStatus:
    available: bool
    used: bool
    message: str


def is_available() -> bool:
    """True only if an API key is configured. Does not enable auto-use."""
    return CONFIG.ai_available


def analyze_with_ai(
    text: str,
    user_consent: bool = False,
    send_redacted: bool = True,
) -> AIAnalysisStatus:
    """Gated entry point for optional AI analysis.

    No external request is made unless *user_consent* is explicitly True.
    Even then, this MVP does not perform a live upload — it documents the
    safe path and returns a status so behavior is transparent.
    """
    if not is_available():
        return AIAnalysisStatus(
            available=False, used=False,
            message="OPENAI_API_KEY가 설정되지 않았습니다. 규칙 기반 분석만 사용합니다.",
        )

    if not user_consent:
        return AIAnalysisStatus(
            available=True, used=False,
            message=(
                "API 키는 감지되었지만, 외부 전송은 교사의 명시적 동의가 필요합니다. "
                "동의 전까지는 규칙 기반 분석만 사용합니다."
            ),
        )

    # Consent given: redact before any hypothetical transmission.
    payload = privacy_utils.redact(text) if send_redacted else text
    _ = payload  # placeholder; live API call intentionally not implemented in MVP

    return AIAnalysisStatus(
        available=True, used=False,
        message=(
            "동의가 확인되었습니다. 본 MVP는 안전을 위해 실제 외부 전송을 "
            "구현하지 않았습니다(개인정보 마스킹 경로만 준비됨). "
            "규칙 기반 결과를 그대로 사용합니다."
        ),
    )
