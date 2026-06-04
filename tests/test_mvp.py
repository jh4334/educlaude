"""Tests for the SchoolOps Copilot MVP.

Run with:  python3 -m pytest -q   (or  python3 tests/test_mvp.py)

Covers:
  - Sample extraction, deadline, required-output, privacy, risk
  - Budget auto-extraction (new)
  - SQLite DB roundtrip (new)
  - Handover note generation with year/procedure (new)
  - Excel (incl. budget sheet) and DOCX generation
"""
from __future__ import annotations

import datetime as _dt
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from schoolops.analyzers import budget_extractor, rule_based_analyzer, risk_detector  # noqa: E402
from schoolops.extractors import folder_loader  # noqa: E402
from schoolops.extractors import (  # noqa: E402
    folder_loader as fl_mod,
    hwp_extractor,
    hwpx_extractor,
    ocr_extractor,
    pdf_extractor,
)
from schoolops.generators import (  # noqa: E402
    brief_generator,
    docx_generator,
    excel_generator,
    handover_generator,
)
from schoolops.models import Budget, HandoverNote, Task  # noqa: E402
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


# ── New tests: budget extraction ─────────────────────────────────────────

def test_budget_extraction_pattern_a():
    """Explicit unit × quantity = total pattern."""
    text = "실험 키트 단가 12,000원 × 수량 60개 = 720,000원"
    lines = budget_extractor.extract_budget_lines(text)
    assert len(lines) == 1
    b = lines[0]
    assert b.item.strip()
    assert b.unit_price == 12000.0
    assert b.quantity == 60.0
    assert b.total == 720000.0


def test_budget_extraction_pattern_b():
    """Standalone amount line."""
    text = "- 현수막 제작 150,000원\n- 소프트웨어 라이선스 지출 1,200,000원"
    lines = budget_extractor.extract_budget_lines(text)
    assert len(lines) == 2
    totals = {b.item.strip(): b.total for b in lines}
    assert any(v == 150000.0 for v in totals.values()), totals
    assert any(v == 1200000.0 for v in totals.values()), totals


def test_budget_extraction_evidence_hint():
    text = "태블릿 350,000원 × 20대 = 7,000,000원. 증빙 영수증 반드시 첨부."
    lines = budget_extractor.extract_budget_lines(text)
    assert lines
    assert "증빙" in lines[0].evidence_required


def test_budget_extraction_sample_notice():
    """Run against the actual sample notice with budget lines."""
    results = folder_loader.load_sample_data()
    budget_results = []
    for r in results:
        if r.ok:
            budget_results.extend(budget_extractor.extract_budget_lines(r.text))
    # Samples 01 and 02 both have budget lines.
    assert len(budget_results) >= 2, f"Got {len(budget_results)} budget lines"
    assert any(b.total > 0 for b in budget_results)


def test_budget_excel_generation(tmp_path):
    budgets = [
        Budget(task_id=1, item="실험 키트", unit_price=12000, quantity=60, total=720000,
               budget_line="실험 키트 단가 12,000원 × 60개", evidence_required="증빙 필요"),
        Budget(task_id=1, item="현수막", unit_price=150000, quantity=1, total=150000,
               budget_line="현수막 제작 150,000원", evidence_required="확인 필요"),
    ]
    path = excel_generator.generate_budget_sheet(
        budgets, {1: "과학의 날 행사"}, output_dir=tmp_path
    )
    assert path.exists() and path.stat().st_size > 0
    assert path.name == "예산집행내역.xlsx"


# ── New tests: SQLite DB roundtrip ────────────────────────────────────────

def test_db_roundtrip(tmp_path):
    """Insert document + task + budget, retrieve, and verify."""
    from schoolops import database as db
    from schoolops.models import Document

    db_file = tmp_path / "test.db"
    db.init_db(db_file)

    doc = Document(title="테스트 공문", source_type="txt", text="내용")
    doc_id = db.insert_document(doc, db_file)
    assert doc_id > 0

    task = Task(title="테스트 업무", category="행사", document_id=doc_id,
                due_date="2026-05-01", owner="연구부",
                required_outputs=["계획서", "사진"], risk_level="medium")
    task_id = db.insert_task(task, db_file)
    assert task_id > 0

    retrieved = db.get_task(task_id, db_file)
    assert retrieved.title == "테스트 업무"
    assert retrieved.required_outputs == ["계획서", "사진"]
    assert retrieved.owner == "연구부"

    budget = Budget(task_id=task_id, document_id=doc_id, item="실험 키트",
                    unit_price=12000, quantity=60, total=720000)
    bid = db.insert_budget(budget, db_file)
    assert bid > 0

    budgets = db.get_budgets_for_task(task_id, db_file)
    assert len(budgets) == 1
    assert budgets[0].total == 720000.0

    db.update_task_status(task_id, "완료", db_file)
    updated = db.get_task(task_id, db_file)
    assert updated.status == "완료"


def test_db_budget_evidence_update(tmp_path):
    """Evidence status toggle roundtrip."""
    from schoolops import database as db
    from schoolops.models import Document

    db_file = tmp_path / "ev_test.db"
    db.init_db(db_file)
    doc_id = db.insert_document(Document(title="공문", source_type="txt", text=""), db_file)
    task_id = db.insert_task(Task(title="업무", category="예산", document_id=doc_id), db_file)
    bid = db.insert_budget(Budget(task_id=task_id, item="품목", total=100000), db_file)

    budgets = db.get_budgets_for_task(task_id, db_file)
    assert budgets[0].evidence_status == "미확인"

    db.update_budget_evidence(bid, "확인됨", db_file)
    budgets2 = db.get_budgets_for_task(task_id, db_file)
    assert budgets2[0].evidence_status == "확인됨"


# ── New tests: handover note generation ──────────────────────────────────

def test_handover_note_has_year_and_procedure():
    task = Task(title="과학의 날", category="행사", due_date="2026-04-21",
                task_id=1, owner="정보부", required_outputs=["결과보고서", "사진"])
    note = handover_generator.build_handover_note(task)
    assert note.year == 2026, f"year={note.year}"
    assert note.procedure and "①" in note.procedure
    assert "전년도" in note.next_year_tips


def test_handover_db_roundtrip_with_year(tmp_path):
    from schoolops import database as db
    from schoolops.models import Document

    db_file = tmp_path / "ho_test.db"
    db.init_db(db_file)
    doc_id = db.insert_document(Document(title="공문", source_type="txt", text=""), db_file)
    task = Task(title="과학의 날", category="행사", due_date="2026-04-21", document_id=doc_id)
    task.task_id = db.insert_task(task, db_file)
    note = handover_generator.build_handover_note(task)
    note_id = db.insert_handover(note, db_file)
    assert note_id > 0

    # Retrieve by year
    notes_2026 = db.get_handover_notes(year=2026, db_path=db_file)
    assert any(n.year == 2026 for n in notes_2026)
    # Keyword search
    notes_kw = db.get_handover_notes(keyword="과학", db_path=db_file)
    assert len(notes_kw) >= 1


def test_handover_years_list(tmp_path):
    from schoolops import database as db
    from schoolops.models import Document

    db_file = tmp_path / "years_test.db"
    db.init_db(db_file)
    doc_id = db.insert_document(Document(title="공문", source_type="txt", text=""), db_file)

    for year, due in [(2025, "2025-04-20"), (2026, "2026-04-21")]:
        t = Task(title=f"{year} 행사", category="행사", due_date=due, document_id=doc_id)
        t.task_id = db.insert_task(t, db_file)
        n = handover_generator.build_handover_note(t)
        db.insert_handover(n, db_file)

    years = db.get_handover_years(db_file)
    assert 2026 in years and 2025 in years
    assert years == sorted(years, reverse=True)


# ── New tests: OCR fallback for scanned PDFs ──────────────────────────────

def test_ocr_availability_returns_tuple():
    """ocr_availability() never raises and reports a clear status."""
    available, message = ocr_extractor.ocr_availability()
    assert isinstance(available, bool)
    assert isinstance(message, str) and message
    # is_available() must agree with the tuple form.
    assert ocr_extractor.is_available() == available


def test_ocr_graceful_when_unavailable():
    """When OCR libs are missing, extract_text returns a sentinel, not a crash."""
    if ocr_extractor.is_available():
        return  # environment has OCR; degradation path not exercised
    out = ocr_extractor.extract_text("/nonexistent/scan.pdf")
    assert out.startswith("[OCR")  # bracketed sentinel → loader marks as review


def test_scanned_detection_heuristic():
    """_looks_scanned flags empty/sparse text but not real notices."""
    assert pdf_extractor._looks_scanned("") is True
    assert pdf_extractor._looks_scanned("   \n  ") is True
    assert pdf_extractor._looks_scanned("...") is True  # punctuation only
    real = "2026 과학의 날 행사 운영 계획 제출 안내 담당 정보부 마감 2026-03-27"
    assert pdf_extractor._looks_scanned(real) is False


def test_pdf_extractor_allow_ocr_flag_no_crash(tmp_path):
    """A bogus PDF path must not raise, with OCR on or off."""
    fake = tmp_path / "fake.pdf"
    fake.write_text("not a real pdf")
    out_with = pdf_extractor.extract_text(fake, allow_ocr=True)
    out_without = pdf_extractor.extract_text(fake, allow_ocr=False)
    assert isinstance(out_with, str) and isinstance(out_without, str)


def test_ocr_sentinel_marks_failure_in_loader(tmp_path):
    """OCR-style sentinel strings are surfaced as review-required failures."""
    from schoolops.extractors import folder_loader as fl

    # Simulate an extractor returning an OCR sentinel by monkeypatching dispatch.
    fake = tmp_path / "scan.pdf"
    fake.write_text("x")
    original = fl._DISPATCH[".pdf"]
    fl._DISPATCH[".pdf"] = lambda p: "[텍스트가 없는 스캔본 PDF로 보입니다.]"
    try:
        result = fl.extract_file(fake)
    finally:
        fl._DISPATCH[".pdf"] = original
    assert result.ok is False
    assert "스캔본" in (result.error or "")


# ── New tests: B — extraction quality ────────────────────────────────────

def test_labeled_deadline_prefers_submission():
    """신청 시작일이 아니라 제출 마감을 due_date로 선택해야 한다."""
    text = (
        "교원 직무연수 신청 안내. "
        "신청 기간: 2026. 5. 7. ~ 2026. 5. 14. "
        "참석자 명단 제출일: 2026. 5. 16."
    )
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    assert result.due_date == _dt.date(2026, 5, 16), result.due_date
    assert result.deadline_label == "submission"
    # All three dates should be detected and labeled.
    labels = {lbl for lbl, _ in result.labeled_deadlines}
    assert "application" in labels and "submission" in labels


def test_recipient_docnum_related_extraction():
    text = (
        "문서번호: 한빛중-연구-2026-0501\n"
        "수신: 전 교직원\n"
        "관련: 한빛교육지원청 2026-미래교육-118호\n"
        "제목: 교원 직무연수 신청 안내"
    )
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    assert result.recipient == "전 교직원"
    assert "0501" in (result.doc_number or "")
    assert "118호" in (result.related_doc or "")


def test_low_confidence_flag_when_no_submission_date():
    """행사일만 있고 제출 마감이 없으면 확인 필요 플래그가 떠야 한다."""
    text = "체육대회 행사일: 2026. 6. 1. 실시 예정."
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    # The only date is an event date → flagged for review.
    assert result.deadline_label in ("event", "general")
    assert any("확인 필요" in f for f in result.low_confidence_fields)


# ── New tests: A — learned extraction rules ──────────────────────────────

def test_learning_record_and_apply(tmp_path):
    from schoolops import database as db
    from schoolops.services import learning_service

    db_file = tmp_path / "learn.db"
    db.init_db(db_file)

    task = Task(title="2026 디지털 선도학교 운영 계획", category="일반",
                owner="발신", task_id=1)
    triggers = learning_service.record_correction(task, "owner", "정보부", db_path=db_file)
    assert triggers, "should derive at least one trigger"
    learning_service.record_correction(task, "category", "예산", db_path=db_file)

    # A new document mentioning the trigger keyword gets the learned values.
    new_text = "2027 디지털 선도학교 사업 추진 안내"
    applied = learning_service.apply_learned_rules(new_text, new_text, db_path=db_file)
    assert applied.get("owner") == "정보부", applied
    assert applied.get("category") == "예산", applied


def test_learning_reinforcement_increments_hits(tmp_path):
    from schoolops import database as db
    from schoolops.services import learning_service

    db_file = tmp_path / "reinf.db"
    db.init_db(db_file)
    task = Task(title="디지털 선도학교 정산", category="일반", task_id=1)
    learning_service.record_correction(task, "owner", "정보부", db_path=db_file)
    learning_service.record_correction(task, "owner", "정보부", db_path=db_file)
    rules = db.get_learned_rules("owner", db_file)
    assert rules and rules[0]["hits"] >= 2


def test_update_task_fields_roundtrip(tmp_path):
    from schoolops import database as db
    from schoolops.models import Document

    db_file = tmp_path / "edit.db"
    db.init_db(db_file)
    doc_id = db.insert_document(Document(title="공문", source_type="txt", text=""), db_file)
    task = Task(title="원래 제목", category="일반", document_id=doc_id, owner="미지정")
    task.task_id = db.insert_task(task, db_file)

    db.update_task_fields(task.task_id, title="수정 제목", category="예산",
                          due_date="2026-07-01", owner="행정실", db_path=db_file)
    updated = db.get_task(task.task_id, db_file)
    assert updated.title == "수정 제목"
    assert updated.category == "예산"
    assert updated.due_date == "2026-07-01"
    assert updated.owner == "행정실"


def test_weak_triggers_excluded(tmp_path):
    """Generic words like 안내/제출 should not become triggers."""
    from schoolops import database as db
    from schoolops.services import learning_service

    db_file = tmp_path / "weak.db"
    db.init_db(db_file)
    task = Task(title="제출 안내 공문 요청", category="일반", task_id=1)
    triggers = learning_service.record_correction(task, "owner", "교무부", db_path=db_file)
    # None of the weak generic tokens should be stored as a trigger.
    assert all(t not in {"안내", "제출", "공문", "요청"} for t in triggers), triggers


# ── New tests: HWP / HWPX (한글) support ──────────────────────────────────

def _make_hwpx(path: Path, paragraphs: list[str]) -> None:
    """Write a minimal valid HWPX (OWPML) file for testing."""
    import zipfile

    ns = "http://www.hancom.co.kr/hwpml/2011/paragraph"
    body = "".join(
        f"<hp:p><hp:run><hp:t>{p}</hp:t></hp:run></hp:p>" for p in paragraphs
    )
    section = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        f'xmlns:hp="{ns}">{body}</hs:sec>'
    )
    with zipfile.ZipFile(str(path), "w") as zf:
        zf.writestr("mimetype", "application/hwp+zip")
        zf.writestr("Contents/section0.xml", section)


def test_hwpx_extraction(tmp_path):
    path = tmp_path / "notice.hwpx"
    _make_hwpx(path, [
        "제목: 2026 과학의 날 행사 운영 계획 제출 안내",
        "제출 기한: 2026. 3. 27.까지",
        "담당: 정보부 김과학 부장",
    ])
    text = hwpx_extractor.extract_text(path)
    assert "과학의 날" in text
    assert "2026. 3. 27" in text
    assert "정보부" in text


def test_hwpx_via_folder_loader(tmp_path):
    path = tmp_path / "n.hwpx"
    _make_hwpx(path, ["제목: 테스트", "제출 기한: 2026. 9. 1.까지"])
    result = fl_mod.extract_file(path)
    assert result.ok is True
    assert result.source_type == "hwpx"
    assert "테스트" in result.text


def test_hwpx_analysis_pipeline(tmp_path):
    path = tmp_path / "n.hwpx"
    _make_hwpx(path, [
        "제목: 교원 연수 신청 안내",
        "신청 기간: 2026. 5. 7. ~ 2026. 5. 14.",
        "명단 제출일: 2026. 5. 16.",
        "담당: 연구부",
    ])
    text = hwpx_extractor.extract_text(path)
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    assert result.due_date == _dt.date(2026, 5, 16)
    assert result.owner == "연구부"


def test_hwpx_bad_zip_graceful(tmp_path):
    path = tmp_path / "broken.hwpx"
    path.write_bytes(b"not a zip file")
    out = hwpx_extractor.extract_text(path)
    assert out.startswith("[")  # sentinel, not a crash


def test_hwp_decode_section_logic():
    """zlib + UTF-16LE recovery works on a synthetic HWP section payload."""
    import zlib

    text = "제출 기한: 2026. 3. 27.까지"
    payload = b"\x00\x00" + text.encode("utf-16-le") + b"\x01\x00"
    raw_deflate = zlib.compress(payload)[2:]  # strip 2-byte zlib header
    decoded = hwp_extractor._decode_section(raw_deflate)
    assert "제출 기한" in decoded


def test_hwp_graceful_on_non_ole(tmp_path):
    path = tmp_path / "fake.hwp"
    path.write_bytes(b"not an OLE file")
    out = hwp_extractor.extract_text(path)
    assert out.startswith("[")  # sentinel (missing lib or not-OLE), no crash


def test_hwp_sentinel_marks_failure_in_loader(tmp_path):
    path = tmp_path / "fake.hwp"
    path.write_bytes(b"not an OLE file")
    result = fl_mod.extract_file(path)
    assert result.ok is False


# ── New tests: field-level source evidence ───────────────────────────────

def test_evidence_capture():
    text = (
        "문서번호: 한빛중-연구-2026-0501\n"
        "수신: 전 교직원\n"
        "관련: 한빛교육지원청 2026-118호\n"
        "제목: 교원 직무연수 신청 안내\n"
        "참석자 명단 제출일: 2026. 5. 16.\n"
        "제출 서류: 신청서, 명단\n"
        "담당: 연구부 이연수 부장\n"
    )
    result = rule_based_analyzer.analyze_document(text, reference=REF)
    ev = result.evidence
    assert "마감일" in ev and "2026. 5. 16" in ev["마감일"]
    assert "담당" in ev and "연구부" in ev["담당"]
    assert "수신처" in ev and "전 교직원" in ev["수신처"]
    assert "문서번호" in ev and "0501" in ev["문서번호"]


def test_evidence_persisted_on_task(tmp_path):
    from schoolops import database as db
    from schoolops.models import Document

    db_file = tmp_path / "ev_task.db"
    db.init_db(db_file)
    doc_id = db.insert_document(Document(title="공문", source_type="txt", text=""), db_file)
    task = Task(title="업무", category="연수", document_id=doc_id,
                evidence={"마감일": "제출일: 2026. 5. 16.", "담당": "담당: 연구부"})
    task.task_id = db.insert_task(task, db_file)
    loaded = db.get_task(task.task_id, db_file)
    assert loaded.evidence.get("마감일") == "제출일: 2026. 5. 16."
    assert loaded.evidence.get("담당") == "담당: 연구부"


# ── New tests: weekly action brief ───────────────────────────────────────

def _seed_brief_db(db_file):
    from schoolops import database as db
    from schoolops.models import Document

    db.init_db(db_file)
    doc_id = db.insert_document(Document(title="공문", source_type="txt", text=""), db_file)
    # overdue task
    t1 = Task(title="지난 마감 보고", category="보고", document_id=doc_id,
              due_date="2026-03-10", owner="교무부", risk_level="high")
    t1.task_id = db.insert_task(t1, db_file)
    # due-this-week task with a pending-evidence budget
    t2 = Task(title="예산 정산", category="예산", document_id=doc_id,
              due_date="2026-03-22", owner="행정실", risk_level="high",
              required_outputs=["정산서"])
    t2.task_id = db.insert_task(t2, db_file)
    db.insert_budget(Budget(task_id=t2.task_id, item="비품", total=50000,
                            evidence_required="영수증 필요"), db_file)
    # privacy review task, no date
    t3 = Task(title="명단 제출", category="연수", document_id=doc_id,
              due_date=None, owner="연구부", required_outputs=["명단"],
              privacy_warning="개인정보 키워드: 명단")
    t3.task_id = db.insert_task(t3, db_file)
    return db_file


def test_weekly_brief_buckets(tmp_path):
    from schoolops import database as db
    from schoolops.services import brief_service

    db_file = _seed_brief_db(tmp_path / "brief.db")
    # Point queries at the seeded DB.
    orig = db.DB_PATH
    db.DB_PATH = db_file
    try:
        brief = brief_service.build_weekly_brief(_dt.date(2026, 3, 20))
    finally:
        db.DB_PATH = orig

    assert any(t.title == "지난 마감 보고" for t in brief.overdue)
    assert any(t.title == "예산 정산" for t in brief.due_this_week)
    assert len(brief.high_risk) == 2
    assert len(brief.evidence_pending) == 1
    assert brief.evidence_pending[0].total == 50000
    assert any(t.title == "명단 제출" for t in brief.needs_review)
    assert brief.action_count >= 3


def test_weekly_brief_exports(tmp_path):
    from schoolops.services.brief_service import EvidencePending, WeeklyBrief

    brief = WeeklyBrief(
        reference_date=_dt.date(2026, 3, 20),
        due_this_week=[Task(title="이번주 업무", category="보고", due_date="2026-03-22",
                            owner="교무부", task_id=1)],
        overdue=[Task(title="경과 업무", category="보고", due_date="2026-03-10", task_id=2)],
        high_risk=[],
        evidence_pending=[EvidencePending(
            task=Task(title="예산 업무", category="예산", task_id=3),
            budgets=[Budget(task_id=3, item="비품", total=50000,
                            evidence_required="영수증")],
        )],
        needs_review=[Task(title="검토 업무", category="연수", task_id=4,
                           privacy_warning="개인정보")],
    )
    docx_path = brief_generator.generate_brief_docx(brief, output_dir=tmp_path)
    xlsx_path = brief_generator.generate_brief_excel(brief, output_dir=tmp_path)
    assert docx_path.exists() and docx_path.stat().st_size > 0
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 0

    import docx
    full = "\n".join(p.text for p in docx.Document(str(docx_path)).paragraphs)
    assert "주간 업무 브리핑" in full
    assert "교사" in full  # teacher-review note present


def test_weekly_brief_empty(tmp_path):
    from schoolops import database as db
    from schoolops.services import brief_service

    db_file = tmp_path / "empty_brief.db"
    db.init_db(db_file)
    orig = db.DB_PATH
    db.DB_PATH = db_file
    try:
        brief = brief_service.build_weekly_brief(_dt.date(2026, 3, 20))
    finally:
        db.DB_PATH = orig
    assert brief.is_empty
    assert brief.action_count == 0


if __name__ == "__main__":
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
