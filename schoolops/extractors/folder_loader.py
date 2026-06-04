"""Folder loading and dispatch to the correct extractor.

A single failed file must never crash the app — failures are captured in
the ExtractResult and surfaced to the user as review-required notes.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..config import CONFIG, SAMPLE_DATA_DIR
from . import (
    docx_extractor,
    hwp_extractor,
    hwpx_extractor,
    pdf_extractor,
    txt_extractor,
    xlsx_extractor,
)

_DISPATCH = {
    ".pdf": pdf_extractor.extract_text,
    ".docx": docx_extractor.extract_text,
    ".xlsx": xlsx_extractor.extract_text,
    ".txt": txt_extractor.extract_text,
    ".hwpx": hwpx_extractor.extract_text,
    ".hwp": hwp_extractor.extract_text,
}


@dataclass
class ExtractResult:
    path: Path
    source_type: str
    text: str
    ok: bool
    error: str | None = None

    @property
    def name(self) -> str:
        return self.path.name


def extract_file(path: str | Path) -> ExtractResult:
    """Extract text from one file, never raising."""
    path = Path(path)
    ext = path.suffix.lower()
    source_type = ext.lstrip(".") or "unknown"

    if ext not in _DISPATCH:
        return ExtractResult(path, source_type, "", False,
                             f"지원하지 않는 형식입니다: {ext or '확장자 없음'}")
    if not path.exists():
        return ExtractResult(path, source_type, "", False, "파일을 찾을 수 없습니다.")

    try:
        text = _DISPATCH[ext](path)
    except Exception as exc:  # defensive: extractors already guard, but be safe
        return ExtractResult(path, source_type, "", False, f"추출 중 오류: {exc}")

    if not text or not text.strip():
        return ExtractResult(path, source_type, text or "", False,
                             "텍스트가 비어 있습니다(스캔 이미지일 수 있음).")

    # Extractors return a bracketed sentinel (e.g. "[PDF 텍스트 추출 실패: ...]"
    # or "[OCR 사용 불가: ...]") when a backend is missing, a file is corrupt,
    # or a scanned PDF can't be read. Treat these as failures so they surface as
    # review-required notes instead of fake documents.
    stripped = text.strip()
    _sentinels = (
        "실패", "설치되지 않", "라이브러리가 없", "OCR", "스캔본", "비어 있",
        "찾지 못", "올바른", "인식하지 못", "손상",
    )
    if stripped.startswith("[") and any(tok in stripped for tok in _sentinels):
        return ExtractResult(path, source_type, "", False, stripped.strip("[]"))

    return ExtractResult(path, source_type, text, True)


def load_folder(folder: str | Path) -> list[ExtractResult]:
    """Extract every supported file in *folder* (non-recursive)."""
    folder = Path(folder).expanduser()
    if not folder.exists() or not folder.is_dir():
        return []
    results: list[ExtractResult] = []
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix.lower() in CONFIG.supported_extensions:
            results.append(extract_file(path))
    return results


def load_sample_data() -> list[ExtractResult]:
    """Load the bundled fictional sample notices."""
    return load_folder(SAMPLE_DATA_DIR)
