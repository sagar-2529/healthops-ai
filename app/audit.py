"""Minimal durable audit trail. Inputs must already be redacted before logging."""

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from app.config import AUDIT_DB_PATH


def _connect() -> sqlite3.Connection:
    AUDIT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(AUDIT_DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            occurred_at TEXT NOT NULL,
            actor TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload TEXT NOT NULL
        )"""
    )
    return conn


def record_event(actor: str, event_type: str, **payload: Any) -> None:
    """Write an append-only event without secrets or unredacted PII."""
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO audit_events (occurred_at, actor, event_type, payload) VALUES (?, ?, ?, ?)",
            (
                datetime.now(timezone.utc).isoformat(),
                actor,
                event_type,
                json.dumps(payload, default=str, sort_keys=True),
            ),
        )
        conn.commit()
    finally:
        conn.close()
