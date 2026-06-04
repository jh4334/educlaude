"""Minimal tests for the SchoolOps Copilot MVP.

Run with:  python3 -m pytest -q   (or  python3 tests/test_mvp.py)
Tests cover: sample extraction, deadline extraction, required-output
extraction, privacy detection, Excel generation, and DOCX generation.
"""
from __future__ import annotations

import datetime as _dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from schoolops.analyzers import rule_based_analyzer, risk_detector  # noqa: E402
from schoolops.extractors import folder_loader  # noqa: E402
from schoolops.generators import docx_generator, excel_generator  # noqa: E402
from schoolops.models import Task  # noqa: E402
from schoolops.utils import date_utils, privacy_utils  # noqa: E402

REF = _dt.date(2026, 3, 1)


def test_sample_extraction_loads_all():
    results = folder_loader.load_sample_data()
    assert len(results) >= 4
    assert all(r.ok for r in results), [r.error for r in results if not r.ok]
    assert any("과학의 날" in r.text for r in results)


def test_deadline_extraction_formats():
    assert date_utils.earliest_deadline("제출 기한: 2026. 3. 27.까지", REF) == _dt.date(2026, 3, 27)
    assert date_utils.earliest_deadline("제출기한 2026-06-10", REF) == _dt.date(2026, 6, 10)
    # No-year format resolves into the future relative to REF.
    d = date_utils.earliest_deadline("5월 16일 제출", REF)
    assert d == _dt.date(2026, 5, 16)


def test_required_output_extraction():
    text = "제출 서류: 운영 계획서, 예산집행계획, 참가 학생 명단. 결과보고서 및 사진 제출 예정"
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    for kw in ("계획서", "예산집행계획", "명단", "보고서", "사진"):
        assert kw in result.required_outputs, (kw, result.required_outputs)


def test_owner_and_category_and_confidence():
    text = "제목: 과학의 날 운영 계획. 담당: 정보부 김과학 부장. 제출 기한 2026. 3. 27.까지"
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    assert result.owner is not None
    assert result.category in {"행사", "보고", "일반", "예산"}
    assert 0 < result.confidence <= 0.99


def test_risk_high_for_budget_and_outputs():
    text = ("디지털 선도학교 예산 집행 결과보고서, 정산서, 산출내역, 증빙 사진 제출. "
            "지출 단가 350,000원. 제출기한 2026-06-10")
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    risk = risk_detector.assess_risk(result, reference=REF)
    assert risk.level == "high"
    assert result.budget_terms


def test_privacy_detection():
    finding = privacy_utils.scan("보호자 연락처 010-1234-5678, 주민등록번호 900101-1234567")
    assert finding.has_privacy
    assert finding.phone_count >= 1
    assert finding.rrn_count >= 1
    assert "보호자" in finding.keywords
    clean = privacy_utils.scan("2026 과학의 날 운영 계획 안내")
    assert not clean.has_privacy


def _sample_tasks():
    return [
        Task(title="과학의 날 운영", category="행사", due_date="2026-03-27",
             owner="정보부", required_outputs=["계획서", "명단"], risk_level="high"),
        Task(title="마감없는 안내", category="일반", due_date=None,
             owner=None, required_outputs=["첨부파일"], risk_level="medium"),
    ]


def test_excel_generation(tmp_path):
    paths = excel_generator.generate_all(_sample_tasks(), {}, output_dir=tmp_path)
    assert len(paths) == 4
    for p in paths:
        assert p.exists() and p.stat().st_size > 0
    names = {p.name for p in paths}
    assert "연간업무캘린더.xlsx" in names
    assert "D-Day체크리스트.xlsx" in names


def test_docx_generation(tmp_path):
    task = _sample_tasks()[0]
    task.task_id = 1
    task.summary = "과학의 날 운영 계획"
    for dtype in ("approval", "memo", "report", "notice"):
        _, fn = docx_generator.DRAFT_GENERATORS[dtype]
        path = fn(task, source_name="sample.txt", output_dir=tmp_path)
        assert path.exists() and path.stat().st_size > 0

    # Verify the mandatory warning is embedded in the report draft.
    import docx
    _, fn = docx_generator.DRAFT_GENERATORS["report"]
    path = fn(task, source_name="sample.txt", output_dir=tmp_path)
    full = "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    assert "AI-generated draft" in full
    assert "교사" in full


if __name__ == "__main__":
    import tempfile

    failures = 0
    tmp = Path(tempfile.mkdtemp())
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                if "tmp_path" in fn.__code__.co_varnames[: fn.__code__.co_argcount]:
                    fn(tmp)
                else:
                    fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc}")
    print("=" * 40)
    print("ALL PASSED" if not failures else f"{failures} FAILED")
    sys.exit(1 if failures else 0)
