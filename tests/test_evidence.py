import json
from fractions import Fraction

import numpy as np
import pytest

from balansis import evidence_balance


@pytest.mark.parametrize(
    "positive, negative, balance, status",
    [
        (0, 0, None, "empty"),
        (2, 2, 0.0, "balanced"),
        (4, 0, 1.0, "positive"),
        (0, 4, -1.0, "negative"),
        (3, 1, 0.5, "positive"),
        (1, 3, -0.5, "negative"),
    ],
)
def test_result_contract(positive, negative, balance, status):
    result = evidence_balance(positive, negative)
    assert json.loads(json.dumps(result, allow_nan=False)) == {
        "positive": positive,
        "negative": negative,
        "total": positive + negative,
        "balance": balance,
        "status": status,
    }


def test_cancellation_precedes_conversion_to_binary64():
    n = 2**53
    assert float(n + 1) - float(n) == 0.0
    assert evidence_balance(n + 1, n)["balance"] == float(Fraction(1, 2 * n + 1))


def test_counts_can_exceed_the_binary64_range():
    n = 2**2048
    assert evidence_balance(2 * n, n)["balance"] == float(Fraction(1, 3))
    result = evidence_balance(n, n + 1)
    assert result["total"] == 2 * n + 1
    assert result["balance"] == 0.0
    assert result["status"] == "negative"


def test_fixed_width_counts_are_widened_before_arithmetic():
    result = evidence_balance(np.uint64(3), np.uint64(2**64 - 1))
    assert result["status"] == "negative"
    assert result["total"] == 2**64 + 2
    assert json.loads(json.dumps(result)) == result


@pytest.mark.parametrize("invalid", [True, False, np.bool_(True), None, 2.0, "2", 1j])
def test_requires_integer_counts(invalid):
    with pytest.raises(TypeError, match="positive"):
        evidence_balance(invalid, 0)
    with pytest.raises(TypeError, match="negative"):
        evidence_balance(0, invalid)


def test_rejects_negative_support_even_when_the_total_is_positive():
    with pytest.raises(ValueError, match="positive"):
        evidence_balance(-1, 2)
    with pytest.raises(ValueError, match="negative"):
        evidence_balance(2, -1)
