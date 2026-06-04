"""SQLite persistence layer for SchoolOps Copilot.

A thin, dependency-free wrapper around sqlite3. The database file lives in
the project root (local-first). All access goes through a single
connection helper with row factory set to sqlite3.Row.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import DB_PATH
from .models import (
    Budget,
    Document,
    HandoverNote,
    Output,
    Task,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    source_type   TEXT,
    received_date TEXT,
    issuer        TEXT,
    text          TEXT,
    file_path     TEXT,
    confidence    REAL DEFAULT 0,
    created_at    TEXT
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title              TEXT NOT NULL,
    category           TEXT,
    due_date           TEXT,
    owner              TEXT,
    status             TEXT,
    source_document_id INTEGER,
    required_outputs   TEXT,
    risk_level         TEXT,
    summary            TEXT,
    confidence         REAL DEFAULT 0,
    privacy_warning    TEXT,
    created_at         TEXT,
    updated_at         TEXT,
    FOREIGN KEY (source_document_id) REFERENCES documents(document_id)
);

CREATE TABLE IF NOT EXISTS budgets (
    budget_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id           INTEGER,
    document_id       INTEGER,
    item              TEXT,
    unit_price        REAL DEFAULT 0,
    quantity          REAL DEFAULT 0,
    total             REAL DEFAULT 0,
    budget_line       TEXT,
    evidence_required TEXT,
    evidence_status   TEXT DEFAULT '미확인',
    FOREIGN KEY (task_id) REFERENCES tasks(task_id)
);

CREATE TABLE IF NOT EXISTS outputs (
    output_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id       INTEGER,
    output_type   TEXT,
    file_path     TEXT,
    review_status TEXT,
    created_at    TEXT,
    FOREIGN KEY (task_id) REFERENCES tasks(task_id)
);

CREATE TABLE IF NOT EXISTS handover_notes (
    handover_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id          INTEGER,
    year             INTEGER,
    purpose          TEXT,
    yearly_timing    TEXT,
    caution_points   TEXT,
    related_files    TEXT,
    next_year_tips   TEXT,
    procedure        TEXT,
    created_at       TEXT,
    FOREIGN KEY (task_id) REFERENCES tasks(task_id)
);

CREATE TABLE IF NOT EXISTS learned_rules (
    rule_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    field      TEXT,          -- 'owner' | 'category'
    trigger    TEXT,          -- keyword that must appear in the document
    value      TEXT,          -- corrected value to apply
    hits       INTEGER DEFAULT 1,
    created_at TEXT,
    updated_at TEXT,
    UNIQUE(field, trigger)
);
"""

# Columns added after initial release — migrated via ALTER TABLE so existing
# databases are upgraded transparently.
_MIGRATIONS = [
    ("budgets",        "document_id",     "INTEGER"),
    ("budgets",        "evidence_status",  "TEXT DEFAULT '미확인'"),
    ("handover_notes", "year",             "INTEGER"),
    ("handover_notes", "procedure",        "TEXT"),
    ("tasks",          "evidence",         "TEXT"),
]


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection (committed on success)."""
    path = str(db_path or DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    """Create all tables and apply column migrations."""
    with get_connection(db_path) as conn:
        conn.executescript(_SCHEMA)
        _apply_migrations(conn)


def _apply_migrations(conn: sqlite3.Connection) -> None:
    """Add new columns to existing tables without losing data."""
    for table, column, col_type in _MIGRATIONS:
        existing = {
            row[1]
            for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


# --- Documents -----------------------------------------------------------
def insert_document(doc: Document, db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO documents
               (title, source_type, received_date, issuer, text, file_path,
                confidence, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                doc.title, doc.source_type, doc.received_date, doc.issuer,
                doc.text, doc.file_path, doc.confidence, doc.created_at,
            ),
        )
        return int(cur.lastrowid)


def get_documents(db_path: Path | str | None = None) -> list[Document]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM documents ORDER BY created_at DESC"
        ).fetchall()
    return [_row_to_document(r) for r in rows]


def get_document(document_id: int, db_path: Path | str | None = None) -> Document | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE document_id=?", (document_id,)
        ).fetchone()
    return _row_to_document(row) if row else None


def _row_to_document(row: sqlite3.Row) -> Document:
    return Document(
        document_id=row["document_id"],
        title=row["title"],
        source_type=row["source_type"],
        received_date=row["received_date"],
        issuer=row["issuer"],
        text=row["text"],
        file_path=row["file_path"],
        confidence=row["confidence"] or 0.0,
        created_at=row["created_at"],
    )


# --- Tasks ---------------------------------------------------------------
def insert_task(task: Task, db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO tasks
               (title, category, due_date, owner, status, source_document_id,
                required_outputs, risk_level, summary, confidence,
                privacy_warning, evidence, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                task.title, task.category, task.due_date, task.owner,
                task.status, task.document_id,
                json.dumps(task.required_outputs, ensure_ascii=False),
                task.risk_level, task.summary, task.confidence,
                task.privacy_warning,
                json.dumps(task.evidence, ensure_ascii=False),
                task.created_at, task.updated_at,
            ),
        )
        return int(cur.lastrowid)


def update_task_status(task_id: int, status: str, db_path: Path | str | None = None) -> None:
    import datetime as _dt

    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE tasks SET status=?, updated_at=? WHERE task_id=?",
            (status, _dt.datetime.now().isoformat(timespec="seconds"), task_id),
        )


def update_task_fields(
    task_id: int,
    title: str | None = None,
    category: str | None = None,
    due_date: str | None = None,
    owner: str | None = None,
    db_path: Path | str | None = None,
) -> None:
    """Update editable task fields (used by teacher corrections)."""
    import datetime as _dt

    sets: list[str] = []
    params: list = []
    for col, val in (("title", title), ("category", category),
                     ("due_date", due_date), ("owner", owner)):
        if val is not None:
            sets.append(f"{col}=?")
            params.append(val)
    if not sets:
        return
    sets.append("updated_at=?")
    params.append(_dt.datetime.now().isoformat(timespec="seconds"))
    params.append(task_id)
    with get_connection(db_path) as conn:
        conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE task_id=?", params)


def get_tasks(db_path: Path | str | None = None) -> list[Task]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM tasks ORDER BY (due_date IS NULL), due_date ASC"
        ).fetchall()
    return [_row_to_task(r) for r in rows]


def get_task(task_id: int, db_path: Path | str | None = None) -> Task | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM tasks WHERE task_id=?", (task_id,)
        ).fetchone()
    return _row_to_task(row) if row else None


def _row_to_task(row: sqlite3.Row) -> Task:
    try:
        outputs = json.loads(row["required_outputs"]) if row["required_outputs"] else []
    except (json.JSONDecodeError, TypeError):
        outputs = []
    keys = row.keys()
    evidence: dict = {}
    if "evidence" in keys and row["evidence"]:
        try:
            evidence = json.loads(row["evidence"])
        except (json.JSONDecodeError, TypeError):
            evidence = {}
    return Task(
        task_id=row["task_id"],
        title=row["title"],
        category=row["category"],
        due_date=row["due_date"],
        owner=row["owner"],
        status=row["status"],
        document_id=row["source_document_id"],
        required_outputs=outputs,
        risk_level=row["risk_level"],
        summary=row["summary"] or "",
        confidence=row["confidence"] or 0.0,
        privacy_warning=row["privacy_warning"] or "",
        evidence=evidence,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


# --- Budgets -------------------------------------------------------------
def insert_budget(budget: Budget, db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO budgets
               (task_id, document_id, item, unit_price, quantity, total,
                budget_line, evidence_required, evidence_status)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                budget.task_id, budget.document_id, budget.item,
                budget.unit_price, budget.quantity, budget.total,
                budget.budget_line, budget.evidence_required,
                budget.evidence_status,
            ),
        )
        return int(cur.lastrowid)


def update_budget_evidence(budget_id: int, status: str, db_path: Path | str | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE budgets SET evidence_status=? WHERE budget_id=?",
            (status, budget_id),
        )


def get_budgets_for_task(task_id: int, db_path: Path | str | None = None) -> list[Budget]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM budgets WHERE task_id=? ORDER BY budget_id", (task_id,)
        ).fetchall()
    return [_row_to_budget(r) for r in rows]


def get_all_budgets(db_path: Path | str | None = None) -> list[Budget]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM budgets ORDER BY task_id, budget_id"
        ).fetchall()
    return [_row_to_budget(r) for r in rows]


def _row_to_budget(r: sqlite3.Row) -> Budget:
    return Budget(
        budget_id=r["budget_id"], task_id=r["task_id"],
        document_id=r["document_id"] if "document_id" in r.keys() else None,
        item=r["item"],
        unit_price=r["unit_price"] or 0.0, quantity=r["quantity"] or 0.0,
        total=r["total"] or 0.0, budget_line=r["budget_line"] or "",
        evidence_required=r["evidence_required"] or "",
        evidence_status=r["evidence_status"] if "evidence_status" in r.keys() else "미확인",
    )


# --- Outputs -------------------------------------------------------------
def insert_output(output: Output, db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO outputs
               (task_id, output_type, file_path, review_status, created_at)
               VALUES (?,?,?,?,?)""",
            (output.task_id, output.output_type, output.file_path,
             output.review_status, output.created_at),
        )
        return int(cur.lastrowid)


def get_outputs(db_path: Path | str | None = None) -> list[Output]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM outputs ORDER BY created_at DESC"
        ).fetchall()
    return [
        Output(
            output_id=r["output_id"], task_id=r["task_id"],
            output_type=r["output_type"], file_path=r["file_path"],
            review_status=r["review_status"], created_at=r["created_at"],
        )
        for r in rows
    ]


# --- Handover ------------------------------------------------------------
def insert_handover(note: HandoverNote, db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO handover_notes
               (task_id, year, purpose, yearly_timing, caution_points,
                related_files, next_year_tips, procedure, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                note.task_id, note.year, note.purpose, note.yearly_timing,
                note.caution_points, note.related_files, note.next_year_tips,
                note.procedure, note.created_at,
            ),
        )
        return int(cur.lastrowid)


def get_handover_notes(
    year: int | None = None,
    keyword: str | None = None,
    db_path: Path | str | None = None,
) -> list[HandoverNote]:
    """Retrieve handover notes with optional year and keyword filters."""
    with get_connection(db_path) as conn:
        clauses: list[str] = []
        params: list = []
        if year is not None:
            clauses.append("year = ?")
            params.append(year)
        if keyword:
            kw = f"%{keyword}%"
            clauses.append(
                "(purpose LIKE ? OR caution_points LIKE ? OR next_year_tips LIKE ? OR yearly_timing LIKE ?)"
            )
            params.extend([kw, kw, kw, kw])
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM handover_notes {where} ORDER BY year DESC, created_at DESC",
            params,
        ).fetchall()
    return [_row_to_handover(r) for r in rows]


def get_handover_years(db_path: Path | str | None = None) -> list[int]:
    """Distinct years for which handover notes exist, descending."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT year FROM handover_notes WHERE year IS NOT NULL ORDER BY year DESC"
        ).fetchall()
    return [r[0] for r in rows]


def _row_to_handover(r: sqlite3.Row) -> HandoverNote:
    keys = r.keys()
    return HandoverNote(
        handover_id=r["handover_id"], task_id=r["task_id"],
        year=r["year"] if "year" in keys else None,
        purpose=r["purpose"] or "",
        yearly_timing=r["yearly_timing"] or "",
        caution_points=r["caution_points"] or "",
        related_files=r["related_files"] or "",
        next_year_tips=r["next_year_tips"] or "",
        procedure=r["procedure"] if "procedure" in keys else "",
        created_at=r["created_at"] or "",
    )


# --- Learned rules (local, privacy-safe extraction learning) -------------
def upsert_learned_rule(
    field: str, trigger: str, value: str, db_path: Path | str | None = None
) -> None:
    """Insert or reinforce a learned (field, trigger) → value rule.

    Re-correcting the same trigger increments its hit count and refreshes the
    value, so the most recent teacher decision wins.
    """
    import datetime as _dt

    now = _dt.datetime.now().isoformat(timespec="seconds")
    with get_connection(db_path) as conn:
        conn.execute(
            """INSERT INTO learned_rules (field, trigger, value, hits, created_at, updated_at)
               VALUES (?,?,?,1,?,?)
               ON CONFLICT(field, trigger) DO UPDATE SET
                 value=excluded.value,
                 hits=hits+1,
                 updated_at=excluded.updated_at""",
            (field, trigger, value, now, now),
        )


def get_learned_rules(
    field: str | None = None, db_path: Path | str | None = None
) -> list[dict]:
    with get_connection(db_path) as conn:
        if field:
            rows = conn.execute(
                "SELECT * FROM learned_rules WHERE field=? ORDER BY hits DESC", (field,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM learned_rules ORDER BY hits DESC, updated_at DESC"
            ).fetchall()
    return [dict(r) for r in rows]


def count_learned_rules(db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        return int(conn.execute("SELECT COUNT(*) FROM learned_rules").fetchone()[0])


def reset_learned_rules(db_path: Path | str | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM learned_rules")


def reset_db(db_path: Path | str | None = None) -> None:
    """Drop all rows (used by the Settings/Safety page and tests).

    Learned rules are preserved by default so the system keeps what it has
    learned across re-analysis; use reset_learned_rules() to clear them.
    """
    with get_connection(db_path) as conn:
        for table in ("outputs", "budgets", "handover_notes", "tasks", "documents"):
            conn.execute(f"DELETE FROM {table}")
