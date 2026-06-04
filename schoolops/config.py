"""Central configuration for SchoolOps Copilot.

All paths are resolved relative to the project root so the app stays
local-first and portable. No secrets are hard-coded here; the optional
OpenAI key is read from the environment only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is optional at runtime
    pass


# --- Project paths -------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_DIR = PROJECT_ROOT / "sample_data"
OUTPUT_DIR = PROJECT_ROOT / "output"
DOCS_DIR = PROJECT_ROOT / "docs"
DB_PATH = PROJECT_ROOT / "schoolops.db"

# Ensure the output directory always exists for exports.
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# --- Design tokens (Claude/Anthropic-inspired administrative OS) ----------
@dataclass(frozen=True)
class DesignTokens:
    """Warm, editorial design tokens used by the Streamlit CSS layer."""

    page_bg: str = "#f5f4ed"
    card_surface: str = "#faf9f5"
    text_primary: str = "#141413"
    text_secondary: str = "#5e5d59"
    text_tertiary: str = "#87867f"
    accent_primary: str = "#c96442"  # terracotta
    accent_secondary: str = "#d97757"
    warning: str = "#b53333"
    border_warm: str = "#e8e6dc"
    border_warm_soft: str = "#f0eee6"
    dark_section: str = "#30302e"
    dark_section_deep: str = "#141413"
    focus_state: str = "#3b6ea5"  # limited cold accent for a11y focus only


DESIGN = DesignTokens()


@dataclass
class AppConfig:
    """Runtime configuration resolved from the environment."""

    openai_api_key: str | None = field(default=None)
    use_ai: bool = field(default=False)
    supported_extensions: tuple[str, ...] = field(
        default=(".pdf", ".docx", ".xlsx", ".txt", ".hwp", ".hwpx")
    )

    @classmethod
    def load(cls) -> "AppConfig":
        key = os.getenv("OPENAI_API_KEY") or None
        # Presence of a key only ENABLES the option. External calls still
        # require explicit user intent in the UI — never silent uploads.
        return cls(openai_api_key=key, use_ai=False)

    @property
    def ai_available(self) -> bool:
        return bool(self.openai_api_key)


CONFIG = AppConfig.load()

# --- Product copy --------------------------------------------------------
PRODUCT_NAME = "공문비서 1.0"
PRODUCT_SUBTITLE = "SchoolOps Copilot MVP"
SUPERPOWER_LINE = "공문 한 장을 '업무 데이터'로 바꿉니다."

PRIVACY_BANNER = (
    "This is a sample/local MVP. Do not enter real student personal data, "
    "sensitive information, or confidential school documents. "
    "All generated documents require final teacher review."
)
PRIVACY_BANNER_KO = (
    "본 도구는 샘플·로컬 MVP입니다. 실제 학생 개인정보, 민감정보, 비공개 교내 문서를 "
    "입력하지 마세요. 생성된 모든 문서는 교사의 최종 검토가 필요합니다."
)

DRAFT_WARNING = (
    "This document is an AI-generated draft. "
    "A teacher must review it before use."
)
DRAFT_WARNING_KO = (
    "본 문서는 AI가 생성한 초안입니다. 사용 전 반드시 교사가 검토해야 합니다."
)
