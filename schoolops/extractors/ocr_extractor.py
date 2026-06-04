"""Local OCR extractor for scanned (image-only) PDFs.

Many school notices arrive as scanned PDFs with no embedded text layer.
This module renders each page to an image with PyMuPDF and runs Tesseract
OCR (Korean + English) on it — entirely on-device, with no external API.

ALL dependencies are OPTIONAL. If PyMuPDF, Pillow, pytesseract, or the
Tesseract binary are missing, a clear, actionable message is returned and
the app keeps working with the regular text path. OCR is never required.

Privacy: OCR runs locally. No image or text leaves the machine.
"""
from __future__ import annotations

from pathlib import Path

# Render resolution for OCR. Higher = more accurate but slower.
_OCR_DPI = 200
# Tesseract languages: Korean first, English fallback.
_OCR_LANGS = "kor+eng"


def ocr_availability() -> tuple[bool, str]:
    """Return (available, message) describing the local OCR stack.

    Checks the three pieces needed for PDF OCR:
      1. PyMuPDF (fitz) — to render PDF pages to images
      2. pytesseract + Pillow — Python OCR bindings
      3. the Tesseract binary itself
    """
    missing: list[str] = []

    try:
        import fitz  # noqa: F401
    except ImportError:
        missing.append("pymupdf")

    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        missing.append("pytesseract / Pillow")

    if not missing:
        # Library imports succeeded; verify the Tesseract binary is reachable.
        try:
            import pytesseract

            pytesseract.get_tesseract_version()
        except Exception:
            return (
                False,
                "Tesseract 실행 파일을 찾을 수 없습니다. "
                "OS에 Tesseract를 설치하세요(예: apt-get install tesseract-ocr "
                "tesseract-ocr-kor / brew install tesseract tesseract-lang).",
            )
        return True, "로컬 OCR 사용 가능(Tesseract, kor+eng)."

    return (
        False,
        "OCR 라이브러리 미설치: " + ", ".join(missing) + ". "
        "'pip install pymupdf pytesseract pillow' 설치 후 사용할 수 있습니다.",
    )


def is_available() -> bool:
    return ocr_availability()[0]


def extract_text(path: str | Path, max_pages: int = 20) -> str:
    """OCR a PDF file page-by-page and return concatenated text.

    Returns a bracketed sentinel string ("[OCR ...]") on any failure so the
    caller/folder loader can treat it as a review-required item.
    """
    path = Path(path)
    available, message = ocr_availability()
    if not available:
        return f"[OCR 사용 불가: {message}]"

    try:
        import fitz
        import pytesseract
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - guarded by ocr_availability
        return f"[OCR 라이브러리 로드 실패: {exc}]"

    try:
        parts: list[str] = []
        with fitz.open(str(path)) as doc:
            page_count = min(len(doc), max_pages)
            zoom = _OCR_DPI / 72.0
            matrix = fitz.Matrix(zoom, zoom)
            for index in range(page_count):
                page = doc[index]
                pix = page.get_pixmap(matrix=matrix)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                try:
                    text = pytesseract.image_to_string(image, lang=_OCR_LANGS)
                except pytesseract.TesseractError:
                    # Korean language pack may be missing — retry English only.
                    text = pytesseract.image_to_string(image, lang="eng")
                if text.strip():
                    parts.append(text.strip())
        joined = "\n".join(parts).strip()
        if not joined:
            return "[OCR 결과가 비어 있습니다(인식 가능한 글자가 없음).]"
        return joined
    except Exception as exc:
        return f"[OCR 처리 실패: {exc}]"
