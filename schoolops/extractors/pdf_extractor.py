"""PDF text extractor.

Prefers PyMuPDF (fitz) when installed, otherwise falls back to pypdf.
Both are optional: if neither is available, a clear message is returned
instead of crashing the app.
"""
from __future__ import annotations

from pathlib import Path


def extract_text(path: str | Path) -> str:
    path = Path(path)

    # Preferred backend: PyMuPDF
    try:
        import fitz  # type: ignore

        parts: list[str] = []
        with fitz.open(str(path)) as doc:
            for page in doc:
                parts.append(page.get_text())
        return "\n".join(parts).strip()
    except ImportError:
        pass
    except Exception as exc:  # corrupt PDF, encrypted, etc.
        return f"[PDF 텍스트 추출 실패: {exc}]"

    # Fallback backend: pypdf
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        parts = [(page.extract_text() or "") for page in reader.pages]
        return "\n".join(parts).strip()
    except ImportError:
        return (
            "[PDF 추출 라이브러리가 설치되지 않았습니다. "
            "'pip install pymupdf' 또는 'pip install pypdf' 후 다시 시도하세요.]"
        )
    except Exception as exc:
        return f"[PDF 텍스트 추출 실패: {exc}]"
