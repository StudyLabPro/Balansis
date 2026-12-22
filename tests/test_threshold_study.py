"""Frozen controls, paired sampling and the strict decision rule."""

import math
from collections import Counter
from fractions import Fraction

import pytest

from benchmarks.threshold_study import (
    BANDS,
    LENGTHS,
    centred,
    corpus,
    direct,
    gate,
    measure,
    partner_study,
    reference,
    series,
)


def test_seeded_groups_are_disjoint_and_balanced():
    groups = Counter()
    seeds = set()
    for attrs, values in corpus():
        n, b = attrs["length"], attrs["band"]
        assert len(values) == n
        assert attrs["seed"] not in seeds
        seeds.add(attrs["seed"])
        assert (min(values) > 0) == (attrs["family"] == "positive")
        ratio = max(map(abs, values)) / min(map(abs, values))
        assert 2 ** (b - 1) <= ratio <= 2 ** (b + 2)
        groups[attrs["split"], n, b, attrs["family"]] += 1
    assert len(seeds) == 360
    for n in LENGTHS:
        for b in BANDS:
            for family in ("positive", "cancellation"):
                assert groups["development", n, b, family] == 10
                assert groups["held_out", n, b, family] == 5


def test_independent_oracles_cover_subnormals_and_strict_tie():
    tiny = math.ulp(0.0)
    assert reference((1e308, tiny, -1e308, -0.0)) == Fraction(1, 2**1074)
    assert reference((1.0, -1.0)) == 0
    for r, offset in zip((3, 5, 7), (-(2**-53), 0, 2**-54)):
        data = series(32, 72, r, 45)
        exact = reference(data)
        assert exact == reference(data[::-1]) == 1 + Fraction(offset)
        assert centred(data, 1.0)[1] == (offset > 0)
        assert direct(data, 1.0)[1] is False


def test_gate_requires_strict_gain_over_every_eligible_control_at_all_lengths():
    def row(n, delayed=None):
        methods = {
            name: dict(
                ns=[12 if name == delayed else 10],
                abs_error=0.0,
                decision=name != "fsum",
            )
            for name in ("balansis", "fsum", "fsum_centred")
        }
        return dict(length=n, expected=True, methods=methods)

    assert not gate([row(32)], 10)["strict_win"]
    assert not gate([row(32)], 9)["strict_win"]
    eligible = gate([row(32), row(512, "fsum_centred")], 10)
    assert eligible["strict_win"]
    assert eligible["controls"] == ["fsum"]
    assert eligible["overall"]["methods"]["fsum"]["misses"] == 2
    assert not gate([row(32, "balansis"), row(512, "fsum_centred")], 10)["strict_win"]


def test_partner_cannot_run_with_incomplete_window_or_missing_inputs():
    options = dict(window=2, threshold=1.0, budget_ns=200, incumbent=direct)
    for change in (
        dict(window=3),
        dict(window=0),
        dict(incumbent=None),
        dict(threshold=math.inf),
        dict(budget_ns=-1),
    ):
        with pytest.raises(ValueError):
            partner_study((0.4, 0.7), **(options | change))
    with pytest.raises(ValueError):
        partner_study((0.4, math.nan), **options)


def test_unstable_outputs_cannot_be_scored():
    outputs = iter([(0.0, False), (1.0, True)])
    with pytest.raises(ArithmeticError, match="unstable"):
        measure((0.0,), 0.0, {"unstable": lambda *_: next(outputs)}, 1)
