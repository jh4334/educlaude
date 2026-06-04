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
    item              TEXT,
    unit_price        REAL DEFAULT 0,
    quantity          REAL DEFAULT 0,
    total             REAL DEFAULT 0,
    budget_line       TEXT,
    evidence_required TEXT,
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
    handover_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id        INTEGER,
    purpose        TEXT,
    yearly_timing  TEXT,
    caution_points TEXT,
    related_files  TEXT,
    next_year_tips TEXT,
    created_at     TEXT,
    FOREIGN KEY (task_id) REFERENCES tasks(task_id)
);
"""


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
    """Create all tables if they do not yet exist."""
    with get_connection(db_path) as conn:
        conn.executescript(_SCHEMA)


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
                privacy_warning, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                task.title, task.category, task.due_date, task.owner,
                task.status, task.document_id,
                json.dumps(task.required_outputs, ensure_ascii=False),
                task.risk_level, task.summary, task.confidence,
                task.privacy_warning, task.created_at, task.updated_at,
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
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


# --- Budgets -------------------------------------------------------------
def insert_budget(budget: Budget, db_path: Path | str | None = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO budgets
               (task_id, item, unit_price, quantity, total, budget_line,
                evidence_required)
               VALUES (?,?,?,?,?,?,?)""",
            (
                budget.task_id, budget.item, budget.unit_price, budget.quantity,
                budget.total, budget.budget_line, budget.evidence_required,
            ),
        )
        return int(cur.lastrowid)


def get_budgets_for_task(task_id: int, db_path: Path | str | None = None) -> list[Budget]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM budgets WHERE task_id=?", (task_id,)
        ).fetchall()
    return [
        Budget(
            budget_id=r["budget_id"], task_id=r["task_id"], item=r["item"],
            unit_price=r["unit_price"], quantity=r["quantity"], total=r["total"],
            budget_line=r["budget_line"], evidence_required=r["evidence_required"],
        )
        for r in rows
    ]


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
               (task_id, purpose, yearly_timing, caution_points,
                related_files, next_year_tips, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (note.task_id, note.purpose, note.yearly_timing, note.caution_points,
             note.related_files, note.next_year_tips, note.created_at),
        )
        return int(cur.lastrowid)


def get_handover_notes(db_path: Path | str | None = None) -> list[HandoverNote]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM handover_notes ORDER BY created_at DESC"
        ).fetchall()
    return [
        HandoverNote(
            handover_id=r["handover_id"], task_id=r["task_id"], purpose=r["purpose"],
            yearly_timing=r["yearly_timing"], caution_points=r["caution_points"],
            related_files=r["related_files"], next_year_tips=r["next_year_tips"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


def reset_db(db_path: Path | str | None = None) -> None:
    """Drop all rows (used by the Settings/Safety page and tests)."""
    with get_connection(db_path) as conn:
        for table in ("outputs", "budgets", "handover_notes", "tasks", "documents"):
            conn.execute(f"DELETE FROM {table}")
