"""Similar past-year document search.

A dependency-free TF-IDF-style cosine similarity over tokenized Korean
text, with a keyword-overlap fallback. Returns the most similar previous
documents plus the shared keywords and likely changes a teacher must make
(date change, owner change, budget change, submission destination, privacy).
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from ..extractors import folder_loader
from ..utils import text_utils

# Hints that map shared keywords to "what probably changed this year".
_CHANGE_HINTS = {
    "날짜 변경 확인": ("기한", "마감", "제출", "기간", "일정", "월", "일"),
    "담당자 변경 확인": ("담당", "부장", "행정실", "교무부", "연구부"),
    "예산·단가 변경 확인": ("예산", "단가", "금액", "집행", "정산", "원"),
    "제출처 변경 확인": ("제출", "보고", "교육청", "에듀파인", "접수"),
    "개인정보 처리 주의": ("명단", "동의서", "연락처", "보호자", "학부모"),
}


@dataclass
class SimilarDocument:
    name: str
    score: float
    shared_keywords: list[str]
    likely_changes: list[str]
    file_path: str = ""
    snippet: str = ""


@dataclass
class SimilarityIndex:
    """In-memory TF-IDF index over a corpus of past documents."""

    names: list[str] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    _tfidf: list[dict[str, float]] = field(default_factory=list)
    _idf: dict[str, float] = field(default_factory=dict)

    def build(self, docs: list[tuple[str, str, str]]) -> "SimilarityIndex":
        """docs = list of (name, path, text)."""
        self.names = [d[0] for d in docs]
        self.paths = [d[1] for d in docs]
        self.texts = [d[2] for d in docs]

        token_lists = [text_utils.tokenize(t) for t in self.texts]
        n_docs = len(token_lists) or 1
        df: Counter = Counter()
        for tokens in token_lists:
            for term in set(tokens):
                df[term] += 1
        self._idf = {
            term: math.log((1 + n_docs) / (1 + freq)) + 1.0
            for term, freq in df.items()
        }

        self._tfidf = []
        for tokens in token_lists:
            counts = Counter(tokens)
            total = sum(counts.values()) or 1
            vec = {
                term: (cnt / total) * self._idf.get(term, 1.0)
                for term, cnt in counts.items()
            }
            self._tfidf.append(vec)
        return self

    def _vectorize_query(self, text: str) -> dict[str, float]:
        counts = Counter(text_utils.tokenize(text))
        total = sum(counts.values()) or 1
        return {
            term: (cnt / total) * self._idf.get(term, 1.0)
            for term, cnt in counts.items()
        }

    def search(self, query_text: str, top_k: int = 3) -> list[SimilarDocument]:
        if not self._tfidf:
            return []
        q = self._vectorize_query(query_text)
        q_norm = math.sqrt(sum(v * v for v in q.values())) or 1.0
        q_keywords = set(text_utils.keyword_set(query_text, top_k=40))

        results: list[SimilarDocument] = []
        for i, vec in enumerate(self._tfidf):
            d_norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            dot = sum(q.get(t, 0.0) * w for t, w in vec.items())
            score = dot / (q_norm * d_norm)
            if score <= 0:
                continue
            doc_keywords = set(text_utils.keyword_set(self.texts[i], top_k=40))
            shared = sorted(q_keywords & doc_keywords)
            results.append(
                SimilarDocument(
                    name=self.names[i],
                    score=round(score, 3),
                    shared_keywords=shared[:12],
                    likely_changes=_infer_changes(shared),
                    file_path=self.paths[i],
                    snippet=text_utils.normalize_whitespace(self.texts[i][:160]),
                )
            )
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]


def _infer_changes(shared_keywords: list[str]) -> list[str]:
    changes: list[str] = []
    kw_set = set(shared_keywords)
    for change, triggers in _CHANGE_HINTS.items():
        if any(any(t in kw for t in triggers) for kw in kw_set):
            changes.append(change)
    if not changes:
        changes.append("세부 항목 비교 후 갱신")
    return changes


def build_index_from_folder(folder: str | Path) -> SimilarityIndex:
    """Build an index from a folder of previous-year documents."""
    results = folder_loader.load_folder(folder)
    docs = [(r.name, str(r.path), r.text) for r in results if r.ok]
    return SimilarityIndex().build(docs)


def build_index_from_sample() -> SimilarityIndex:
    results = folder_loader.load_sample_data()
    docs = [(r.name, str(r.path), r.text) for r in results if r.ok]
    return SimilarityIndex().build(docs)
