"""DOCX text extractor using python-docx (optional dependency)."""
from __future__ import annotations

from pathlib import Path


def extract_text(path: str | Path) -> str:
    path = Path(path)
    try:
        import docx  # python-docx
    except ImportError:
        return (
            "[DOCX 추출 라이브러리가 설치되지 않았습니다. "
            "'pip install python-docx' 후 다시 시도하세요.]"
        )

    try:
        document = docx.Document(str(path))
    except Exception as exc:
        return f"[DOCX 텍스트 추출 실패: {exc}]"

    parts: list[str] = [p.text for p in document.paragraphs if p.text.strip()]

    # Include table cells — school notices often carry data in tables.
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    return "\n".join(parts).strip()
