"""HWP (한글 5.0 binary) best-effort text extractor.

The legacy `.hwp` format is an OLE2 compound file. Body text lives in the
`BodyText/Section0`, `Section1`, ... streams, which are zlib-compressed
(when the FileHeader marks the document as compressed). Inside, text is
stored as UTF-16LE within paragraph-text records.

Proper HWP parsing is complex; this extractor does a robust *best-effort*
pass that recovers readable text for the rule-based analyzer. It depends on
the optional `olefile` package — if missing, a clear message is returned and
the app keeps working. Everything runs locally; nothing is transmitted.
"""
from __future__ import annotations

import re
import zlib
from pathlib import Path

# Control characters that appear as record/inline markers in HWP paragraph
# text; we drop them so only readable content remains.
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _decompress(data: bytes) -> bytes:
    """Try raw-deflate (HWP uses zlib with negative wbits), else passthrough."""
    for wbits in (-15, 15):
        try:
            return zlib.decompress(data, wbits)
        except zlib.error:
            continue
    return data


def _decode_section(raw: bytes) -> str:
    """Recover readable UTF-16LE text from a decompressed section stream."""
    body = _decompress(raw)
    # HWP paragraph text is UTF-16LE. Decode leniently and strip control codes.
    try:
        text = body.decode("utf-16-le", errors="ignore")
    except Exception:
        return ""
    text = _CTRL_RE.sub(" ", text)
    # Collapse runs of spaces produced by removed control codes.
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text


def extract_text(path: str | Path) -> str:
    path = Path(path)
    try:
        import olefile
    except ImportError:
        return (
            "[HWP(구버전) 추출 라이브러리가 없습니다. "
            "'pip install olefile' 설치 후 다시 시도하거나, 한글에서 HWPX로 저장해 주세요.]"
        )

    if not olefile.isOleFile(str(path)):
        return "[올바른 HWP(OLE) 파일이 아닙니다. HWPX로 저장 후 시도해 주세요.]"

    try:
        ole = olefile.OleFileIO(str(path))
    except Exception as exc:
        return f"[HWP 파일 열기 실패: {exc}]"

    try:
        # Collect BodyText sections in numeric order.
        streams = [
            entry for entry in ole.listdir()
            if len(entry) == 2 and entry[0] == "BodyText"
            and entry[1].lower().startswith("section")
        ]

        def _section_no(entry: list[str]) -> int:
            m = re.search(r"(\d+)$", entry[1])
            return int(m.group(1)) if m else 0

        streams.sort(key=_section_no)
        if not streams:
            return "[HWP 본문(BodyText/Section)을 찾지 못했습니다.]"

        parts: list[str] = []
        for entry in streams:
            try:
                raw = ole.openstream(entry).read()
            except Exception:
                continue
            decoded = _decode_section(raw)
            if decoded.strip():
                parts.append(decoded)
        text = "\n".join(parts).strip()
        if not text:
            return "[HWP 텍스트를 인식하지 못했습니다(스캔본 또는 비표준 구조일 수 있음).]"
        return text
    except Exception as exc:
        return f"[HWP 텍스트 추출 실패: {exc}]"
    finally:
        try:
            ole.close()
        except Exception:
            pass
