"""Plain-text extractor with tolerant encoding handling."""
from __future__ import annotations

from pathlib import Path


def extract_text(path: str | Path) -> str:
    """Read a text file, trying common Korean encodings in order."""
    path = Path(path)
    for encoding in ("utf-8", "utf-8-sig", "cp949", "euc-kr"):
        try:
            return path.read_text(encoding=encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    # Last resort: never crash, replace undecodable bytes.
    return path.read_text(encoding="utf-8", errors="replace")
