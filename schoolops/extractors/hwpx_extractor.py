"""HWPX (한글 2014+) text extractor.

HWPX is the open OWPML format: a ZIP container holding XML. The document
body lives in `Contents/section0.xml`, `section1.xml`, ... where text runs
are `<hp:t>` elements inside paragraphs `<hp:p>`.

This parser uses only the standard library (zipfile + ElementTree), so it
adds no dependencies and runs fully offline.
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def _local(tag: str) -> str:
    """Strip an XML namespace, returning the local element name."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _walk(element, parts: list[str]) -> None:
    """Depth-first collect text, inserting newlines at paragraph boundaries."""
    name = _local(element.tag)
    if name == "t":  # text run
        if element.text:
            parts.append(element.text)
    for child in element:
        _walk(child, parts)
    if name == "p":  # paragraph end
        parts.append("\n")
    # Tail text (rare in OWPML, but be safe).
    if element.tail and element.tail.strip():
        parts.append(element.tail)


def extract_text(path: str | Path) -> str:
    path = Path(path)
    try:
        with zipfile.ZipFile(str(path)) as zf:
            names = zf.namelist()
            # Section files in document order: section0.xml, section1.xml, ...
            sections = sorted(
                n for n in names
                if n.lower().startswith("contents/section") and n.lower().endswith(".xml")
            )
            if not sections:
                # Some producers place sections at the archive root.
                sections = sorted(
                    n for n in names
                    if "section" in n.lower() and n.lower().endswith(".xml")
                )
            if not sections:
                return "[HWPX 본문(section*.xml)을 찾지 못했습니다.]"

            parts: list[str] = []
            for section in sections:
                try:
                    raw = zf.read(section)
                    root = ET.fromstring(raw)
                except (ET.ParseError, KeyError):
                    continue
                _walk(root, parts)
                parts.append("\n")
        text = "".join(parts)
        # Normalize excessive blank lines.
        lines = [ln.rstrip() for ln in text.splitlines()]
        cleaned = "\n".join(ln for ln in lines if ln != "" or True).strip()
        return cleaned
    except zipfile.BadZipFile:
        return "[HWPX 파일이 손상되었거나 올바른 형식이 아닙니다.]"
    except Exception as exc:
        return f"[HWPX 텍스트 추출 실패: {exc}]"
