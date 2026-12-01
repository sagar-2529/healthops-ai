"""Short-lived, server-side SQL approval records for the demo API."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import uuid4


APPROVAL_TTL_MINUTES = 10


@dataclass(frozen=True)
class PendingApproval:
    query: str
    sql_query: str
    created_at: datetime
    actor: str = "unknown"


_pending: dict[str, PendingApproval] = {}
_lock = Lock()


def create_approval(query: str, sql_query: str, actor: str = "unknown") -> str:
    approval_id = str(uuid4())
    with _lock:
        _purge_expired()
        _pending[approval_id] = PendingApproval(
            query, sql_query, datetime.now(timezone.utc), actor
        )
    return approval_id


def consume_approval(approval_id: str) -> PendingApproval | None:
    """Return a pending approval once only; expired IDs are invalid."""
    with _lock:
        _purge_expired()
        return _pending.pop(approval_id, None)


def list_pending_approvals() -> list[dict[str, str]]:
    """List unexpired API approvals without consuming them."""
    with _lock:
        _purge_expired()
        return [
            {
                "approval_id": approval_id,
                "requested_by": approval.actor,
                "created_at": approval.created_at.isoformat(),
                "query": approval.query,
                "sql_query": approval.sql_query,
            }
            for approval_id, approval in _pending.items()
        ]


def _purge_expired() -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=APPROVAL_TTL_MINUTES)
    for approval_id, approval in list(_pending.items()):
        if approval.created_at < cutoff:
            del _pending[approval_id]
