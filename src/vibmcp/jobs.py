"""短连接 SQLite 存储。每次请求独立事务，避免跨线程共享连接。"""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    path = Path(os.getenv("VIBMCP_OUT", "output")) / "jobs.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
            verdict TEXT NOT NULL, confidence REAL NOT NULL, report TEXT NOT NULL
        )""")
        yield db


def save(report: dict) -> None:
    with connection() as db:
        db.execute(
            "INSERT INTO jobs(job_id,created_at,verdict,confidence,report) VALUES(?,?,?,?,?)",
            (
                report["job_id"],
                report["created_at"],
                report["verdict"],
                report["confidence"],
                json.dumps(report, ensure_ascii=False, allow_nan=False),
            ),
        )


def get(job_id: str) -> dict | None:
    with connection() as db:
        row = db.execute("SELECT report FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return json.loads(row["report"]) if row else None


def recent(limit: int, offset: int) -> list[dict]:
    with connection() as db:
        rows = db.execute(
            "SELECT job_id,created_at,verdict,confidence FROM jobs "
            "ORDER BY rowid DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        return [dict(row) for row in rows]
