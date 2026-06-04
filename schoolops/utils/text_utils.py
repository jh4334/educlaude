"""Lightweight Korean-aware text utilities (no heavy NLP dependencies)."""
from __future__ import annotations

import re

_WS_RE = re.compile(r"[ \t ]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")
# Korean syllables, alphanumerics; used for keyword tokenization.
_TOKEN_RE = re.compile(r"[가-힣]{2,}|[A-Za-z]{2,}|\d+")

# Very small Korean stopword set tuned for school administrative text.
_STOPWORDS = {
    "그리고", "또한", "관련", "대한", "위한", "있는", "있습니다", "합니다",
    "하여", "통해", "경우", "내용", "사항", "다음", "아래", "참고", "안내",
    "바랍니다", "드립니다", "협조", "요청", "제출", "확인", "기준", "각급",
}


def normalize_whitespace(text: str) -> str:
    """Collapse runs of spaces/tabs and excessive blank lines."""
    if not text:
        return ""
    text = _WS_RE.sub(" ", text)
    text = _MULTI_NL_RE.sub("\n\n", text)
    return text.strip()


def first_nonempty_line(text: str, max_len: int = 80) -> str:
    """Best-effort title: first meaningful line, trimmed."""
    for line in (text or "").splitlines():
        line = line.strip(" \t-·•▣◇○□*#").strip()
        if len(line) >= 4:
            return line[:max_len]
    return (text or "").strip()[:max_len] or "제목 미상"


def tokenize(text: str) -> list[str]:
    """Return content tokens (length>=2), lowercased, stopwords removed."""
    if not text:
        return []
    tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
    return [t for t in tokens if t not in _STOPWORDS]


def keyword_set(text: str, top_k: int | None = None) -> list[str]:
    """Frequency-ranked unique keywords for similarity/overlap features."""
    from collections import Counter

    counts = Counter(tokenize(text))
    ranked = [w for w, _ in counts.most_common()]
    return ranked[:top_k] if top_k else ranked


def snippet(text: str, query: str, width: int = 120) -> str:
    """Return a short window of *text* around the first hit of *query*."""
    if not text:
        return ""
    idx = text.find(query)
    if idx == -1:
        return normalize_whitespace(text[:width])
    start = max(0, idx - width // 2)
    end = min(len(text), idx + len(query) + width // 2)
    return normalize_whitespace(text[start:end])


def contains_any(text: str, keywords: list[str] | tuple[str, ...]) -> list[str]:
    """Return the subset of *keywords* present in *text*."""
    if not text:
        return []
    return [kw for kw in keywords if kw in text]
