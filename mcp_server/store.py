"""Two small databases next to the process data: results for the evidence check, and proposals.

A proposal can only be saved with an approval that a person gave for exactly that text. Approvals
are written by the app, never by a tool, so no language model can create one.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
    result_id TEXT PRIMARY KEY, created TEXT NOT NULL, tool TEXT NOT NULL,
    arguments TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY, created TEXT NOT NULL, person TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    text_hash TEXT NOT NULL, comment TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proposals (
    proposal_id TEXT PRIMARY KEY, created TEXT NOT NULL, title TEXT NOT NULL,
    body TEXT NOT NULL, approval_id TEXT NOT NULL UNIQUE REFERENCES approvals);
CREATE TABLE IF NOT EXISTS waiting (
    thread_id TEXT PRIMARY KEY, created TEXT NOT NULL, question TEXT NOT NULL,
    title TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, questions INTEGER NOT NULL);
"""


class NotApproved(ValueError):
    """There is no matching approval by a person."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _hash(title: str, body: str) -> str:
    return hashlib.sha256(json.dumps([title, body]).encode()).hexdigest()


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._open()) as db, db:
            db.executescript(SCHEMA)

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys = ON")
        db.row_factory = sqlite3.Row
        return db

    def add_result(self, prefix: str, tool: str, arguments: dict, content: dict) -> str:
        result_id = f"{prefix}-{secrets.token_hex(3)}"
        row = (result_id, _now(), tool, json.dumps(arguments), json.dumps(content, default=str))
        with closing(self._open()) as db, db:
            db.execute("INSERT INTO results VALUES (?, ?, ?, ?, ?)", row)
        return result_id

    def result(self, result_id: str) -> dict[str, Any] | None:
        with closing(self._open()) as db:
            row = db.execute("SELECT * FROM results WHERE result_id = ?", [result_id]).fetchone()
        if row is None:
            return None
        return dict(row) | {
            "arguments": json.loads(row["arguments"]),
            "content": json.loads(row["content"]),
        }

    def decide(self, title: str, body: str, person: str, approved: bool, comment: str = "") -> str:
        """Record what a person decided about this exact text. Called by the app only."""
        if not person.strip():
            raise ValueError("an approval needs the name of a person")
        approval_id = f"approval-{secrets.token_hex(8)}"
        decision = "approved" if approved else "rejected"
        row = (approval_id, _now(), person.strip(), decision, _hash(title, body), comment)
        with closing(self._open()) as db, db:
            db.execute("INSERT INTO approvals VALUES (?, ?, ?, ?, ?, ?)", row)
        return approval_id

    def save_proposal(self, title: str, body: str, approval_id: str) -> str:
        with closing(self._open()) as db, db:
            row = db.execute(
                "SELECT decision, text_hash FROM approvals WHERE approval_id = ?", [approval_id]
            ).fetchone()
            if row is None or row["decision"] != "approved":
                raise NotApproved("a person has to approve the proposal first")
            if row["text_hash"] != _hash(title, body):
                raise NotApproved("the text changed after it was approved")
            proposal_id = f"proposal-{secrets.token_hex(4)}"
            try:
                db.execute(
                    "INSERT INTO proposals VALUES (?, ?, ?, ?, ?)",
                    (proposal_id, _now(), title, body, approval_id),
                )
            except sqlite3.IntegrityError as error:
                raise NotApproved("this approval was already used") from error
        return proposal_id

    def wait(self, thread_id: str, question: str, title: str, body: str) -> None:
        """Remember a draft until a person decides, also after a restart."""
        with closing(self._open()) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO waiting VALUES (?, ?, ?, ?, ?)",
                (thread_id, _now(), question, title, body),
            )

    def claim(self, thread_id: str) -> dict[str, Any] | None:
        """Take a waiting draft. Only one of two simultaneous decisions can get it."""
        with closing(self._open()) as db, db:
            row = db.execute(
                "DELETE FROM waiting WHERE thread_id = ? RETURNING *", [thread_id]
            ).fetchone()
        return dict(row) if row else None

    def waiting(self) -> list[dict[str, Any]]:
        with closing(self._open()) as db:
            rows = db.execute("SELECT * FROM waiting ORDER BY created").fetchall()
        return [dict(row) for row in rows]

    def used_today(self) -> int:
        with closing(self._open()) as db:
            row = db.execute("SELECT questions FROM usage WHERE day = ?", [_now()[:10]]).fetchone()
        return row["questions"] if row else 0

    def count_question(self, limit: int) -> bool:
        """Count one question. False if today's limit is already reached."""
        if limit < 1:
            return False
        with closing(self._open()) as db, db:
            row = db.execute(
                """INSERT INTO usage VALUES (?, 1) ON CONFLICT (day)
                DO UPDATE SET questions = questions + 1 WHERE questions < ? RETURNING questions""",
                [_now()[:10], limit],
            ).fetchone()
        return row is not None

    def proposals(self) -> list[dict[str, Any]]:
        with closing(self._open()) as db:
            rows = db.execute(
                """SELECT p.*, a.person, a.created AS approved_at, a.comment
                FROM proposals p JOIN approvals a USING (approval_id) ORDER BY p.created DESC"""
            ).fetchall()
        return [dict(row) for row in rows]
