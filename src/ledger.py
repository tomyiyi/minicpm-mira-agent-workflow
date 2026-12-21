#!/usr/bin/env python3
"""轻量零依赖 SQLite WAL Task Ledger：原消息绑定、幂等去重、禁止自审、群聊脱敏。"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SECRET_RE = re.compile(r"(?:sk-|ghp_|cli_|xoxb-)[A-Za-z0-9_-]{8,}", re.I)
ABS_PATH_RE = re.compile(r"(?:/Users/|/home/|/root/|/Volumes/)[A-Za-z0-9._/-]+")


def sanitize_for_group(text: str) -> str:
    """群聊脱敏：屏蔽邮箱、Token 前缀与本机绝对路径。"""
    out = EMAIL_RE.sub("[email]", text)
    out = SECRET_RE.sub("[secret]", out)
    out = ABS_PATH_RE.sub("[local-path]", out)
    return out


class LedgerError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


@dataclass
class TaskRecord:
    task_id: str
    idempotency_key: str
    chat_id: str
    message_id: str
    instruction: str
    status: str
    worker_id: str | None
    verifier_id: str | None
    evidence_sha256: str | None
    summary: str | None
    deduplicated: bool = False


class TaskLedger:
    def __init__(self, db_path: str | Path = ":memory:"):
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                idempotency_key TEXT UNIQUE NOT NULL,
                chat_id TEXT NOT NULL,
                message_id TEXT NOT NULL,
                instruction TEXT NOT NULL,
                status TEXT NOT NULL,
                worker_id TEXT,
                lease_token TEXT,
                verifier_id TEXT,
                evidence_sha256 TEXT,
                summary TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )
        self.conn.commit()

    def _row_to_rec(self, row: sqlite3.Row, dedup: bool = False) -> TaskRecord:
        return TaskRecord(
            task_id=row["task_id"],
            idempotency_key=row["idempotency_key"],
            chat_id=row["chat_id"],
            message_id=row["message_id"],
            instruction=row["instruction"],
            status=row["status"],
            worker_id=row["worker_id"],
            verifier_id=row["verifier_id"],
            evidence_sha256=row["evidence_sha256"],
            summary=row["summary"],
            deduplicated=dedup,
        )

    def create_task(self, idempotency_key: str, chat_id: str, message_id: str, instruction: str) -> TaskRecord:
        cur = self.conn.execute("SELECT * FROM tasks WHERE idempotency_key = ?", (idempotency_key,))
        existing = cur.fetchone()
        if existing:
            return self._row_to_rec(existing, dedup=True)
        now = time.time()
        tid = f"tsk_{int(now)}_{secrets.token_hex(3)}"
        self.conn.execute(
            """
            INSERT INTO tasks (task_id, idempotency_key, chat_id, message_id, instruction, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'Queued', ?, ?)
            """,
            (tid, idempotency_key, chat_id, message_id, instruction, now, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (tid,)).fetchone()
        return self._row_to_rec(row, dedup=False)

    def claim(self, task_id: str, worker_id: str) -> str:
        cur = self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
        row = cur.fetchone()
        if not row:
            raise LedgerError(404, "not_found", f"task {task_id} not found")
        if row["status"] != "Queued":
            raise LedgerError(409, "already_claimed", f"task {task_id} status={row['status']}")
        lease = secrets.token_hex(12)
        self.conn.execute(
            "UPDATE tasks SET status='Running', worker_id=?, lease_token=?, updated_at=? WHERE task_id=?",
            (worker_id, lease, time.time(), task_id),
        )
        self.conn.commit()
        return lease

    def submit_for_verify(self, task_id: str, lease_token: str, evidence_payload: dict | str, summary: str) -> TaskRecord:
        row = self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if not row:
            raise LedgerError(404, "not_found", f"task {task_id} not found")
        if row["lease_token"] != lease_token:
            raise LedgerError(403, "invalid_lease", "lease token mismatch")
        raw = evidence_payload if isinstance(evidence_payload, str) else json.dumps(evidence_payload, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        self.conn.execute(
            "UPDATE tasks SET status='Verifying', evidence_sha256=?, summary=?, updated_at=? WHERE task_id=?",
            (digest, summary, time.time(), task_id),
        )
        self.conn.commit()
        return self._row_to_rec(self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone())

    def verify(self, task_id: str, verifier_id: str, approved: bool) -> TaskRecord:
        row = self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if not row:
            raise LedgerError(404, "not_found", f"task {task_id} not found")
        if row["status"] != "Verifying":
            raise LedgerError(409, "invalid_state", f"task {task_id} status={row['status']}")
        if row["worker_id"] == verifier_id:
            raise LedgerError(403, "independent_verifier_required", "worker cannot self-verify its own task")
        new_status = "Done" if approved else "NeedsAction"
        self.conn.execute(
            "UPDATE tasks SET status=?, verifier_id=?, updated_at=? WHERE task_id=?",
            (new_status, verifier_id, time.time(), task_id),
        )
        self.conn.commit()
        return self._row_to_rec(self.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone())
