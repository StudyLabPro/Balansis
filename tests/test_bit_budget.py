"""Controls for the predeclared 72-bit retransmission comparison."""

from fractions import Fraction
from random import Random

import pytest

from benchmarks.bit_budget import (
    POLICIES,
    certify,
    evaluate,
    exchange,
    genesis_windows,
    packet_plan,
    power_windows,
    summarize,
)


def test_frames_reconstruct_exactly_the_purchased_prefixes():
    rng = Random(123)
    for seq in range(64):
        source = [0, 255] + [rng.randrange(256) for _ in range(22)]
        holes = sorted(rng.sample(range(24), 6))
        initial = [None if i in holes else (x >> 2, 6) for i, x in enumerate(source)]
        for policy in POLICIES:
            result, size = exchange(initial, source, policy, seq)
            assert size == 72
            for i, x in enumerate(source):
                if i in holes:
                    sent = policy == "retry" or (policy == "mixed" and i in holes[:3])
                    expected = (x >> 2, 6) if sent else None
                else:
                    width = {"precision": 8, "retry": 6, "mixed": 7}[policy]
                    expected = (x >> (8 - width), width)
                assert result[i] == expected


def test_missing_slots_and_strict_equality_are_different_outcomes():
    # The upper bound equals the threshold, so the complete decision is negative.
    low = list(evaluate("sample", "low", [Fraction(3, 4)] * 24, 1))
    assert low[0]["initial"]["decision"] is False
    assert low[0]["bits"] == 0
    stats = summarize(low[1:])
    assert stats["initial"]["abstentions"] == 3
    assert stats["retry_only"] == 3
    assert stats["retry"]["certificate_errors"] == 0
    assert stats["extra_bits_per_arm"] == 216
    assert stats["mixed"]["abstentions"] == 3
    # The lower bound equals the strict threshold, which requires abstaining.
    equal = list(evaluate("sample", "equal", [Fraction(1)] * 24, 1))
    assert equal[0]["initial"]["decision"] is None
    assert not equal[0]["positive"]
    assert summarize(equal[1:])["retry"]["resolved"] == 0


def test_certified_partial_cases_never_spend_again():
    high = list(evaluate("sample", "high", [Fraction(32)] * 24, 1))
    assert all(r["initial"]["decision"] is True and r["bits"] == 0 for r in high)
    assert summarize(high[1:])["extra_bits_per_arm"] == 0


def test_precision_can_pay_off_with_missing_data():
    # Eighteen observed coarse lower bounds total 18 and refined lower bounds
    # total 24.75. Retry at coarse precision reaches exactly the threshold.
    near = list(evaluate("sample", "near", [Fraction(11, 8)] * 24, 1))
    stats = summarize(near[1:])
    assert stats["precision_only"] == 3
    assert stats["retry"]["abstentions"] == 3


def test_bad_inputs_invalidate_the_experiment(tmp_path):
    with pytest.raises(ValueError, match="invalid losses"):
        packet_plan(set(range(7)), "precision")
    with pytest.raises(ValueError, match="invalid policy"):
        packet_plan(set(range(6)), "predict")
    with pytest.raises(ValueError, match="sensor bounds"):
        list(evaluate("sample", "bad", [Fraction(33)] * 24, 1))
    with pytest.raises(ValueError, match="decoded bin"):
        certify([(0, 6)], [Fraction(1)], Fraction(1), 1)
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"")
    with pytest.raises(ValueError, match="ZIP digest"):
        power_windows(bad)
    with pytest.raises(ValueError, match="missing seeds"):
        list(genesis_windows([]))
