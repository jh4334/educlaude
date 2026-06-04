"""Learning service — remembers teacher corrections and reapplies them.

Fully local and privacy-safe: nothing leaves the device. When a teacher
corrects a task's 담당(owner) or 업무유형(category) on a card, we derive a
trigger keyword from the document title and store a rule. Future documents
containing that keyword get the corrected value applied automatically.

Only owner and category are learned — they recur across years for the same
program (e.g. "디지털 선도학교" → 정보부). Deadlines and titles are document-
specific and are never generalized.
"""
from __future__ import annotations

from .. import database as db
from ..models import Task
from ..utils import text_utils

LEARNABLE_FIELDS = ("owner", "category")

# Generic tokens that make poor triggers (too broad to be distinctive).
_WEAK_TRIGGERS = {
    "안내", "제출", "공문", "요청", "계획", "결과", "보고", "운영", "실시",
    "관련", "사업", "학교", "교육", "2025", "2026", "2027",
}


def _candidate_triggers(title: str, max_triggers: int = 2) -> list[str]:
    """Pick distinctive keywords from a document title to key a rule on.

    Returns an empty list when the title has no distinctive keyword (only
    generic words), so we never learn a noisy rule on something like 공문/안내.
    """
    keywords = text_utils.keyword_set(title)
    triggers = [
        kw for kw in keywords
        if len(kw) >= 2 and kw not in _WEAK_TRIGGERS
    ]
    return triggers[:max_triggers]


def record_correction(
    task: Task, field: str, new_value: str, db_path=None
) -> list[str]:
    """Persist a teacher correction as one or more learned rules.

    Returns the list of trigger keywords the rule was stored under.
    """
    if field not in LEARNABLE_FIELDS or not new_value or not new_value.strip():
        return []
    triggers = _candidate_triggers(task.title)
    for trig in triggers:
        db.upsert_learned_rule(field, trig, new_value.strip(), db_path)
    return triggers


def apply_learned_rules(text: str, title: str = "", db_path=None) -> dict[str, str]:
    """Return {field: value} for learned rules whose trigger appears in the doc.

    When several rules match the same field, the one with the most hits wins.
    """
    haystack = f"{title}\n{text}"
    result: dict[str, tuple[str, int]] = {}
    for field in LEARNABLE_FIELDS:
        for rule in db.get_learned_rules(field, db_path):  # ordered by hits desc
            trig = rule["trigger"]
            if trig and trig in haystack:
                prev = result.get(field)
                if prev is None or rule["hits"] > prev[1]:
                    result[field] = (rule["value"], rule["hits"])
    return {f: v for f, (v, _) in result.items()}


def learned_summary(db_path=None) -> list[dict]:
    """Human-readable list of learned rules for the Settings page."""
    return db.get_learned_rules(db_path=db_path)
