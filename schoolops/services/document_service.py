"""Document ingestion service.

Loads files from a folder (or the bundled samples), runs the rule-based
analyzer, and persists documents + tasks to SQLite. Returns a structured
report so the UI can show successes and review-required failures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .. import database as db
from ..analyzers import budget_extractor, rule_based_analyzer, risk_detector
from ..extractors import folder_loader
from ..models import Budget, Document, Task
from ..utils import date_utils
from . import learning_service


@dataclass
class IngestItem:
    file_name: str
    ok: bool
    document_id: int | None = None
    task_id: int | None = None
    title: str = ""
    risk: str = ""
    confidence: float = 0.0
    error: str | None = None


@dataclass
class IngestReport:
    items: list[IngestItem] = field(default_factory=list)

    @property
    def succeeded(self) -> list[IngestItem]:
        return [i for i in self.items if i.ok]

    @property
    def failed(self) -> list[IngestItem]:
        return [i for i in self.items if not i.ok]

    @property
    def task_count(self) -> int:
        return len([i for i in self.items if i.task_id])


def _ingest_one(result: folder_loader.ExtractResult) -> IngestItem:
    if not result.ok:
        return IngestItem(file_name=result.name, ok=False, error=result.error)

    analysis = rule_based_analyzer.analyze_document(result.text, title_hint=None)

    # A: apply previously learned teacher corrections (owner / category).
    learned = learning_service.apply_learned_rules(result.text, analysis.title)
    owner = learned.get("owner", analysis.owner)
    category = learned.get("category", analysis.category)

    risk = risk_detector.assess_risk(analysis)

    document = Document(
        title=analysis.title,
        source_type=result.source_type,
        text=result.text,
        received_date=date_utils.to_iso(analysis.due_date),
        issuer=analysis.issuer,
        file_path=str(result.path),
        confidence=analysis.confidence,
    )
    document_id = db.insert_document(document)

    privacy_warning = (
        analysis.privacy.summary() if analysis.privacy.has_privacy else ""
    )
    learn_note = " | 학습규칙 적용됨" if learned else ""
    risk_note = (" | 위험요인: " + "; ".join(risk.reasons)) if risk.reasons else ""
    conf_note = (" | 검토필요: " + "; ".join(analysis.low_confidence_fields)) \
        if analysis.low_confidence_fields else ""
    task = Task(
        title=analysis.title,
        category=category,
        document_id=document_id,
        due_date=date_utils.to_iso(analysis.due_date),
        owner=owner,
        required_outputs=analysis.required_outputs,
        risk_level=risk.level,
        summary=analysis.summary + risk_note + conf_note + learn_note,
        confidence=analysis.confidence,
        privacy_warning=privacy_warning,
        evidence=analysis.evidence,
    )
    task_id = db.insert_task(task)

    # Auto-fill budget lines from the document text.
    budget_lines = budget_extractor.extract_budget_lines(result.text)
    for bl in budget_lines:
        db.insert_budget(Budget(
            task_id=task_id,
            document_id=document_id,
            item=bl.item,
            unit_price=bl.unit_price,
            quantity=bl.quantity,
            total=bl.total,
            budget_line=bl.budget_line,
            evidence_required=bl.evidence_required,
            evidence_status="미확인",
        ))

    return IngestItem(
        file_name=result.name, ok=True, document_id=document_id, task_id=task_id,
        title=analysis.title, risk=risk.level, confidence=analysis.confidence,
    )


def ingest_results(results: list[folder_loader.ExtractResult]) -> IngestReport:
    db.init_db()
    report = IngestReport()
    for result in results:
        try:
            report.items.append(_ingest_one(result))
        except Exception as exc:  # never crash on a single bad doc
            report.items.append(IngestItem(file_name=result.name, ok=False, error=str(exc)))
    return report


def analyze_folder(folder: str | Path) -> IngestReport:
    """Extract + analyze + persist every supported file in *folder*."""
    return ingest_results(folder_loader.load_folder(folder))


def analyze_sample_data() -> IngestReport:
    """Extract + analyze + persist the bundled fictional samples."""
    return ingest_results(folder_loader.load_sample_data())


def source_name_map() -> dict[int, str]:
    """document_id → file name, for labeling exports and cards."""
    mapping: dict[int, str] = {}
    for doc in db.get_documents():
        if doc.document_id is not None:
            mapping[doc.document_id] = Path(doc.file_path).name if doc.file_path else doc.title
    return mapping
