"""SQLite record of every email, so none is handled twice or lost."""

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .models import IncomingEmail, Result, Status

MAX_RUNS = 3
STALE_SECONDS = 15 * 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS emails (
    email_id   TEXT PRIMARY KEY,
    sender     TEXT NOT NULL,
    subject    TEXT NOT NULL,
    status     TEXT NOT NULL,
    category   TEXT,
    reason     TEXT NOT NULL DEFAULT '',
    draft      TEXT NOT NULL DEFAULT '',
    sources    TEXT NOT NULL DEFAULT '[]',
    draft_id   TEXT NOT NULL DEFAULT '',
    runs       INTEGER NOT NULL DEFAULT 1,
    updated_at REAL NOT NULL
)
"""

# One statement, so two scans running at once can never both take the same email.
CLAIM = """
INSERT INTO emails (email_id, sender, subject, status, updated_at)
VALUES (:id, :sender, :subject, 'processing', :now)
ON CONFLICT (email_id) DO UPDATE
SET status = 'processing', runs = runs + 1, updated_at = :now
WHERE runs < :max_runs
  AND (status = 'failed' OR (status = 'processing' AND updated_at < :stale))
"""


class EmailLog:
    def __init__(self, path: Path):
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(SCHEMA)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(emails)")}
            if "sources" not in columns:  # a log made before replies cited their sources
                db.execute("ALTER TABLE emails ADD COLUMN sources TEXT NOT NULL DEFAULT '[]'")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def claim(self, email: IncomingEmail) -> bool:
        """Reserve an email. False means it is finished, in progress, or out of retries."""
        now = time.time()
        values = {
            "id": email.id, "sender": email.sender, "subject": email.subject,
            "now": now, "stale": now - STALE_SECONDS, "max_runs": MAX_RUNS,
        }
        with self._connect() as db:
            return db.execute(CLAIM, values).rowcount == 1

    def release(self, email: IncomingEmail) -> None:
        """Undo a claim, so this attempt does not count against the email."""
        with self._connect() as db:
            db.execute("DELETE FROM emails WHERE email_id = ? AND runs = 1", (email.id,))
            db.execute(
                "UPDATE emails SET status = 'failed', runs = runs - 1 WHERE email_id = ?", (email.id,)
            )

    def finish(self, result: Result) -> None:
        values = result.model_dump(mode="json") | {"now": time.time(), "sources": json.dumps(result.sources)}
        with self._connect() as db:
            db.execute(
                """UPDATE emails SET status = :status, category = :category, reason = :reason,
                   draft = :draft, sources = :sources, draft_id = :draft_id, updated_at = :now
                   WHERE email_id = :email_id""",
                values,
            )

    def recent(self, limit: int = 50) -> list[Result]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM emails ORDER BY updated_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            Result(**{key: row[key] for key in Result.model_fields} | {"sources": json.loads(row["sources"])})
            for row in rows
        ]

    def counts(self) -> dict[str, int]:
        with self._connect() as db:
            found = dict(db.execute("SELECT status, COUNT(*) FROM emails GROUP BY status").fetchall())
        return {status.value: found.get(status.value, 0) for status in Status}
