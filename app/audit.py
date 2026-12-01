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


def list_events(limit: int = 100) -> list[dict[str, Any]]:
    """Return the newest audit events for an authorized governance view."""
    safe_limit = max(1, min(int(limit), 500))
    conn = _connect()
    try:
        rows = conn.execute(
            """SELECT id, occurred_at, actor, event_type, payload
            FROM audit_events
            ORDER BY id DESC
            LIMIT ?""",
            (safe_limit,),
        ).fetchall()
    finally:
        conn.close()

    events: list[dict[str, Any]] = []
    for event_id, occurred_at, actor, event_type, payload in rows:
        try:
            decoded_payload = json.loads(payload)
        except json.JSONDecodeError:
            decoded_payload = {"unavailable": True}
        events.append(
            {
                "id": event_id,
                "occurred_at": occurred_at,
                "actor": actor,
                "event_type": event_type,
                "payload": decoded_payload,
            }
        )
    return events


def event_type_counts() -> list[dict[str, Any]]:
    """Return compact event counts for the audit dashboard."""
    conn = _connect()
    try:
        rows = conn.execute(
            """SELECT event_type, COUNT(*) AS event_count
            FROM audit_events
            GROUP BY event_type
            ORDER BY event_count DESC, event_type ASC"""
        ).fetchall()
        return [
            {"event_type": event_type, "event_count": event_count}
            for event_type, event_count in rows
        ]
    finally:
        conn.close()
