from fractions import Fraction

import pytest

from benchmarks.bounded_sum_study import cttc, genesis, masks, stress, study, verify


def test_loss_design_preserves_pairs_and_peak_ties():
    values = [2, 1, 0, 0, 1, 1, 2, 2]
    selected = masks("x", values)
    assert selected["complete"] == set()
    assert selected["all"] == set(range(8))
    assert len(selected["one"]) == 1
    assert selected["one"] < selected["quarter"]
    assert selected["burst"] == {3, 4}
    assert selected["peaks"] == {0, 6}
    assert selected == masks("x", values)


def test_trial_distinguishes_safe_abstention_from_zero_fill():
    data = ("a", "case1", [Fraction(1, 3)] * 8, 1, 16, Fraction(1, 4))
    summary, rows = study([data])
    assert summary["records"] == 1 and summary["samples"] == 8
    assert summary["with_partial_loss"]["cases"] == 4
    assert summary["by_mask"]["all"]["abstentions"] == 1
    assert summary["by_mask"]["all"]["zero_fill_errors"] == 1
    assert summary["all_masks"]["certificate_errors"] == 0
    assert rows[0]["exact_total"] == "8/3"
    assert rows[0]["decision"] is True
    with pytest.raises(ValueError, match="duplicate"):
        study([data, data])


def test_study_rejects_changed_sources_and_wrong_assumptions(tmp_path):
    raw = tmp_path / "wrong.json"
    raw.write_text("{}")
    with pytest.raises(ValueError, match="ANU digest"):
        next(genesis(raw))
    reader = tmp_path / "modeling/src/uwt_modeling/uwb.py"
    reader.parent.mkdir(parents=True)
    reader.write_text("raise RuntimeError")
    with pytest.raises(ValueError, match="UWT reader"):
        next(cttc(tmp_path, tmp_path))
    with pytest.raises(ValueError, match="outside sensor"):
        study([("a", "x", [Fraction(4)] * 8, 1, 16, 1)])
    with pytest.raises(ValueError, match="containment"):
        verify([1.0], 2, 0, Fraction(7, 8), 1)


def test_stress_targets_the_inward_rounding_failure():
    assert stress() == {"cases": 1024, "nearest_misses": 1024, "interval_misses": 0}
