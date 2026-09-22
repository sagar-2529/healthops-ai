"""Provider-independent retrieval quality helpers."""

from typing import TypeVar

T = TypeVar("T")


def keep_relevant(matches: list[tuple[T, float]], threshold: float) -> list[tuple[T, float]]:
    return [(document, score) for document, score in matches if score >= threshold]
