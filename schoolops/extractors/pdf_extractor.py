"""PDF text extractor with automatic OCR fallback for scanned PDFs.

Order of operations:
  1. Try PyMuPDF (fitz) to pull the embedded text layer.
  2. Fall back to pypdf if PyMuPDF is unavailable.
  3. If the extracted text looks empty/minimal (i.e. an image-only / scanned
     PDF) AND local OCR is available, OCR the pages on-device.

All backends are optional; missing libraries yield a clear message instead
of crashing. OCR runs locally — nothing is sent to an external service.
"""
from __future__ import annotations

from pathlib import Path

from . import ocr_extractor

# Below this many meaningful characters, a PDF is treated as "likely scanned"
# and becomes an OCR candidate.
_MIN_TEXT_CHARS = 24


def _looks_scanned(text: str) -> bool:
    """True if *text* is too sparse to be a real text layer."""
    if not text:
        return True
    # Count letters/digits/Hangul, ignoring whitespace and punctuation noise.
    meaningful = sum(1 for c in text if c.isalnum())
    return meaningful < _MIN_TEXT_CHARS


def _extract_text_layer(path: Path) -> tuple[str, bool]:
    """Return (text, backend_ok). backend_ok is False if no backend exists."""
    # Preferred backend: PyMuPDF
    try:
        import fitz  # type: ignore

        parts: list[str] = []
        with fitz.open(str(path)) as doc:
            for page in doc:
                parts.append(page.get_text())
        return "\n".join(parts).strip(), True
    except ImportError:
        pass
    except Exception as exc:  # corrupt PDF, encrypted, etc.
        return f"[PDF 텍스트 추출 실패: {exc}]", True

    # Fallback backend: pypdf
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        parts = [(page.extract_text() or "") for page in reader.pages]
        return "\n".join(parts).strip(), True
    except ImportError:
        return "", False
    except Exception as exc:
        return f"[PDF 텍스트 추출 실패: {exc}]", True


def extract_text(path: str | Path, allow_ocr: bool = True) -> str:
    """Extract text from *path*, OCR-ing scanned PDFs when possible.

    *allow_ocr* lets callers disable the (slower) OCR fallback.
    """
    path = Path(path)

    text, backend_ok = _extract_text_layer(path)

    # If a real text layer came back, use it.
    if text and not text.startswith("[") and not _looks_scanned(text):
        return text

    # No text backend available at all.
    if not backend_ok and not text:
        if allow_ocr and ocr_extractor.is_available():
            return ocr_extractor.extract_text(path)
        return (
            "[PDF 추출 라이브러리가 설치되지 않았습니다. "
            "'pip install pymupdf' 또는 'pip install pypdf' 후 다시 시도하세요.]"
        )

    # An explicit extraction error from a backend — surface it.
    if text.startswith("["):
        return text

    # Text layer was empty/minimal → likely a scanned PDF. Try OCR.
    if allow_ocr and ocr_extractor.is_available():
        ocr_text = ocr_extractor.extract_text(path)
        if ocr_text and not ocr_text.startswith("["):
            return ocr_text
        # OCR attempted but produced nothing useful — return its message so
        # the loader marks this file as review-required.
        return ocr_text or text

    # No OCR available; return whatever sparse text we found, or a hint.
    if text:
        return text
    return (
        "[텍스트가 없는 스캔본 PDF로 보입니다. 로컬 OCR을 설치하면 인식할 수 있습니다: "
        "'pip install pymupdf pytesseract pillow' + Tesseract(kor) 설치.]"
    )
