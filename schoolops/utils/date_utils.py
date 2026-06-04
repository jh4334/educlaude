"""Korean school-document date parsing and D-Day helpers.

Supports the messy date formats found in real notices:
  2026. 3. 15.   /   2026-03-15   /   2026.03.15
  3월 15일       /   03.15        /   2026년 3월 15일
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

# Order matters: try the most specific (year-bearing) patterns first.
_DATE_PATTERNS = [
    # 2026년 3월 15일 / 2026 년 3 월 15 일
    re.compile(r"(?P<y>20\d{2})\s*년\s*(?P<m>\d{1,2})\s*월\s*(?P<d>\d{1,2})\s*일"),
    # 2026. 3. 15. / 2026.03.15 / 2026 . 3 . 15
    re.compile(r"(?P<y>20\d{2})\s*[.\-/]\s*(?P<m>\d{1,2})\s*[.\-/]\s*(?P<d>\d{1,2})\s*\.?"),
    # 3월 15일 (no year — resolved against a reference date)
    re.compile(r"(?P<m>\d{1,2})\s*월\s*(?P<d>\d{1,2})\s*일"),
    # 03.15 / 3/15 (no year)
    re.compile(r"(?<!\d)(?P<m>\d{1,2})\s*[./]\s*(?P<d>\d{1,2})(?!\d)"),
]


@dataclass
class ParsedDate:
    date: _dt.date
    raw: str
    had_year: bool
    start: int = -1  # char offset in the source text (-1 if unknown)


def _safe_date(y: int, m: int, d: int) -> _dt.date | None:
    try:
        return _dt.date(y, m, d)
    except ValueError:
        return None


def extract_dates(text: str, reference: _dt.date | None = None) -> list[ParsedDate]:
    """Return all plausible dates found in *text*, de-duplicated, in order.

    Dates without a year are resolved using *reference* (default: today).
    If the resolved month/day already passed this year, roll to next year
    because school deadlines point to the future.
    """
    if not text:
        return []
    ref = reference or _dt.date.today()
    found: list[ParsedDate] = []
    seen: set[_dt.date] = set()

    for pat in _DATE_PATTERNS:
        for match in pat.finditer(text):
            gd = match.groupdict()
            had_year = "y" in gd and gd.get("y") is not None
            m = int(gd["m"])
            d = int(gd["d"])
            if not (1 <= m <= 12 and 1 <= d <= 31):
                continue
            if had_year:
                date = _safe_date(int(gd["y"]), m, d)
            else:
                date = _safe_date(ref.year, m, d)
                if date and date < ref:
                    date = _safe_date(ref.year + 1, m, d)
            if date and date not in seen:
                seen.add(date)
                found.append(ParsedDate(
                    date=date, raw=match.group(0).strip(),
                    had_year=had_year, start=match.start(),
                ))

    found.sort(key=lambda p: p.date)
    return found


def earliest_deadline(text: str, reference: _dt.date | None = None) -> _dt.date | None:
    """Return the earliest future-leaning date, best guess for a deadline."""
    dates = extract_dates(text, reference)
    return dates[0].date if dates else None


def days_until(target: _dt.date | None, reference: _dt.date | None = None) -> int | None:
    """Whole days from *reference* (today) until *target*. None if no date."""
    if target is None:
        return None
    ref = reference or _dt.date.today()
    return (target - ref).days


def format_d_day(days: int | None) -> str:
    """Human D-Day label: D-7, D-DAY, D+3, or '날짜 확인 필요'."""
    if days is None:
        return "날짜 확인 필요"
    if days == 0:
        return "D-DAY"
    if days > 0:
        return f"D-{days}"
    return f"D+{abs(days)}"


def to_iso(date: _dt.date | None) -> str | None:
    return date.isoformat() if date else None


def parse_iso(value: str | None) -> _dt.date | None:
    if not value:
        return None
    try:
        return _dt.date.fromisoformat(value)
    except (ValueError, TypeError):
        return None
