from fractions import Fraction

import pytest

from benchmarks.bounded_sum_study import trials
from benchmarks.precision_study import (
    counts,
    measure,
    quantize,
    summary,
    sweep,
    tie_control,
)


def test_exact_ties_are_even_and_every_bit_uses_the_original_reading():
    assert quantize([Fraction(j, 8) for j in (1, 3, 5, 7)], 2) == [0, 2, 2, 4]
    # Rounding via halves would first give 0.5 and then zero.
    assert quantize([Fraction(5, 8)], 0) == [1]
    fine, coarse = tie_control().values()
    assert fine["decision"] is True
    assert coarse["observed_sum"] == 2 and coarse["zero_fill_error"]
    assert coarse["decision"] is None


def test_closed_threshold_and_clipping_at_both_limits():
    certified = measure([0, 4], 4, [False, False], 1, Fraction(1), 1.125)
    assert certified["lower"] == 0.875 and certified["upper"] == 1.125
    assert certified["decision"] is False
    missing = measure([0, 4], 4, [True, True], 1, Fraction(1), 0.5)
    assert missing["decision"] is None
    assert missing["zero_fill_error"] and missing["missing"] == 2
    with pytest.raises(ValueError, match="containment"):
        measure([0], 4, [False], 1, Fraction(1), 0.5)


def test_replay_requires_identical_cases_and_keeps_abstentions_separate():
    item = ("rate", "stable", [Fraction(257, 128)] * 8, 32, 64, 2)
    rows = list(sweep(item, trials([item])))
    assert len(rows) == 66
    result = summary(rows)
    assert result["first_wrong_point"]["bits"] == 6
    assert result["first_abstention"]["bits"] == 6
    assert result["first_wrong_certificate"] is None
    level = result["levels"][4]
    assert level["complete"]["abstained"] == 1
    assert level["complete"]["lost"] == 1
    assert level["complete"]["rounding_added_errors"] == 1
    assert level["partial"]["point_misses"] == 4
    assert level["partial"]["rounding_added_errors"] == 0
    with pytest.raises(ValueError, match="stage two replay"):
        list(sweep(item, iter(())))
    with pytest.raises(ValueError, match="duplicate"):
        summary(rows + rows)


def test_count_transitions_gaining_coverage_or_masking_a_zero_fill_error():
    row = {
        "above": True,
        "decision": True,
        "record_sha256": "record",
        "mask": "one",
        "zero_fill_error": False,
        "exact_zero_fill_error": False,
    }
    gained = counts([row], {("record", "one"): None})
    assert gained["regained"] == 1 and gained["lost"] == 0
    masked = counts([dict(row, decision=None, exact_zero_fill_error=True)], None)
    assert masked["rounding_removed_errors"] == 1
