"""Deterministic fallback routing when the model router is unavailable."""

DATA_HINTS = ("how many", "count", "percentage", "percent", "total", "average", "sum", "top", "highest", "lowest", "rate", "claims by", "providers by")
DOCUMENT_HINTS = ("policy", "document", "procedure", "resubmission", "missing documentation", "authorization", "duplicate claim")


def fallback_route(query: str) -> tuple[str, str]:
    normalized = query.lower()
    if any(hint in normalized for hint in DATA_HINTS):
        return "data", "Matched an analytics phrase."
    if any(hint in normalized for hint in DOCUMENT_HINTS):
        return "document", "Matched a policy/document phrase."
    return "general", "No data or document phrase matched."
