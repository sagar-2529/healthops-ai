"""Stable, human-readable citations for retrieved PDF chunks."""

from typing import Any


def format_pdf_citation(metadata: dict[str, Any]) -> str:
    source = metadata.get("source", "unknown")
    page = metadata.get("page")
    chunk_index = metadata.get("chunk_index")
    label = f"{source} (page {page + 1})" if isinstance(page, int) else str(source)
    return f"{label}, chunk {chunk_index + 1}" if isinstance(chunk_index, int) else label
