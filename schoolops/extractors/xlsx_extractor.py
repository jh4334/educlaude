"""XLSX text extractor using openpyxl (optional dependency).

Flattens every sheet into tab-separated rows so downstream rule-based
analysis can find dates, budgets, and owners regardless of layout.
"""
from __future__ import annotations

from pathlib import Path


def extract_text(path: str | Path) -> str:
    path = Path(path)
    try:
        from openpyxl import load_workbook
    except ImportError:
        return (
            "[XLSX 추출 라이브러리가 설치되지 않았습니다. "
            "'pip install openpyxl' 후 다시 시도하세요.]"
        )

    try:
        wb = load_workbook(str(path), read_only=True, data_only=True)
    except Exception as exc:
        return f"[XLSX 텍스트 추출 실패: {exc}]"

    parts: list[str] = []
    try:
        for ws in wb.worksheets:
            parts.append(f"# 시트: {ws.title}")
            for row in ws.iter_rows(values_only=True):
                cells = [str(c) for c in row if c is not None and str(c).strip()]
                if cells:
                    parts.append("\t".join(cells))
    finally:
        wb.close()

    return "\n".join(parts).strip()
