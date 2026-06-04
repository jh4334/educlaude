"""Domain models for SchoolOps Copilot.

Plain dataclasses keep the MVP dependency-light and make the mapping to
SQLite rows explicit. Each model mirrors one table in database.py.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field, asdict
from typing import Any

RISK_HIGH = "high"
RISK_MEDIUM = "medium"
RISK_LOW = "low"

STATUS_NEW = "신규"
STATUS_IN_PROGRESS = "진행중"
STATUS_REVIEW = "검토필요"
STATUS_DONE = "완료"

REVIEW_PENDING = "검토대기"
REVIEW_DONE = "검토완료"


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


@dataclass
class Document:
    title: str
    source_type: str  # pdf / docx / xlsx / txt
    text: str
    document_id: int | None = None
    received_date: str | None = None
    issuer: str | None = None
    file_path: str | None = None
    confidence: float = 0.0
    created_at: str = field(default_factory=_now)

    def to_row(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("document_id", None)
        return d


@dataclass
class Task:
    title: str
    category: str  # 행사/예산/연수/보고/일반 등
    document_id: int | None = None  # source_document_id
    task_id: int | None = None
    due_date: str | None = None
    owner: str | None = None
    status: str = STATUS_NEW
    required_outputs: list[str] = field(default_factory=list)
    risk_level: str = RISK_LOW
    summary: str = ""
    confidence: float = 0.0
    privacy_warning: str = ""
    evidence: dict = field(default_factory=dict)  # field → source snippet
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def outputs_text(self) -> str:
        return ", ".join(self.required_outputs) if self.required_outputs else ""


@dataclass
class Budget:
    task_id: int
    item: str
    budget_id: int | None = None
    document_id: int | None = None
    unit_price: float = 0.0
    quantity: float = 0.0
    total: float = 0.0
    budget_line: str = ""
    evidence_required: str = ""
    evidence_status: str = "미확인"  # 미확인 / 확인됨 / 제출완료


@dataclass
class Output:
    task_id: int | None  # None for document-set exports (e.g. Excel calendar)
    output_type: str  # excel / docx / approval / report 등
    file_path: str
    output_id: int | None = None
    review_status: str = REVIEW_PENDING
    created_at: str = field(default_factory=_now)


@dataclass
class HandoverNote:
    task_id: int
    purpose: str
    handover_id: int | None = None
    year: int | None = None       # 업무 연도 (for multi-year archive)
    yearly_timing: str = ""
    caution_points: str = ""
    related_files: str = ""
    next_year_tips: str = ""
    procedure: str = ""           # step-by-step procedure text
    created_at: str = field(default_factory=_now)
