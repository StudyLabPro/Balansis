"""Signed balance of two nonnegative counts."""

from numbers import Integral
from typing import Literal, TypedDict


class EvidenceBalance(TypedDict):
    positive: int
    negative: int
    total: int
    balance: float | None
    status: Literal["empty", "balanced", "positive", "negative"]


def _count(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer count")
    # Widen fixed-width integer scalars before summing or subtracting.
    count = int(value)
    if count < 0:
        raise ValueError(f"{name} must be nonnegative")
    return count


def evidence_balance(positive: int, negative: int) -> EvidenceBalance:
    """Compute (positive - negative) / total, or None for an empty sample.

    Status uses the exact counts even if the final quotient rounds to zero.
    """
    positive = _count(positive, "positive")
    negative = _count(negative, "negative")
    total = positive + negative
    difference = positive - negative
    result: EvidenceBalance = {
        "positive": positive,
        "negative": negative,
        "total": total,
        "balance": difference / total if total else None,
        "status": "balanced" if total else "empty",
    }
    if difference:
        result["status"] = "positive" if difference > 0 else "negative"
    return result
