import math
from fractions import Fraction
from itertools import product
from sys import float_info

import numpy as np
import pytest

from balansis import SumBounds, bounded_sum

TINY = math.ulp(0.0)
MAX = float_info.max


def test_observed_sum_excludes_missing_without_imputing_zero():
    result = bounded_sum([2, math.nan], minimum=1, maximum=3, absolute_error=0.25)
    assert result == SumBounds(2, 2.75, 5.25, 1)
    assert result.exceeds(2.5) is True
    assert result.exceeds(2.75) is None
    assert result.exceeds(5.25) is False
    with pytest.raises(ValueError):
        result.exceeds(math.nan)
    assert bounded_sum([], minimum=1, maximum=3) == SumBounds(0, 0, 0, 0)
    assert bounded_sum([math.nan] * 2, minimum=-2, maximum=-1) == (0, -4, -2, 2)


def test_clips_each_reading_and_rejects_infeasible_intersections():
    kwargs = dict(minimum=1, maximum=4, absolute_error=0.5)
    assert bounded_sum([0.5, 4.5], **kwargs) == SumBounds(5, 5, 5, 0)
    assert bounded_sum([1, 4], **kwargs) == (5, 4.5, 5.5, 0)
    with pytest.raises(ValueError, match="index 1"):
        bounded_sum([4.5, math.nextafter(0.5, 0)], **kwargs)


def test_outward_rounding_handles_cancellation_ties_and_subnormals():
    for sign in (-1, 1):
        for delta in (TINY, 2.0**-53, 3 * 2.0**-53, 2.0**-52):
            sample = [sign, sign * delta, MAX, -MAX]
            result = bounded_sum(sample, minimum=-MAX, maximum=MAX)
            truth = sign * (1 + Fraction(delta))
            assert result.observed_sum == float(truth)
            assert result.lower <= truth <= result.upper
            assert math.nextafter(result.lower, math.inf) > truth
            assert math.nextafter(result.upper, -math.inf) < truth
    assert bounded_sum([1.0], minimum=0, maximum=2, absolute_error=TINY) == (
        1.0,
        math.nextafter(1.0, 0.0),
        math.nextafter(1.0, 2.0),
        0,
    )


def test_interval_is_tight_and_overflow_checked_only_at_output():
    assert bounded_sum([MAX, -MAX], minimum=-MAX, maximum=MAX, absolute_error=MAX) == (
        0,
        -MAX,
        MAX,
        0,
    )
    for sign in (-1, 1):
        for term in (MAX, TINY):
            with pytest.raises(OverflowError):
                bounded_sum([sign * MAX, sign * term], minimum=-MAX, maximum=MAX)
    # Feasible extrema from a finite grid, enumerated independently.
    grid = (-1.0, -0.5, 0.0, 0.5, 1.0)
    for data in product((*grid, math.nan), repeat=3):
        allowed = [
            [t for t in grid if math.isnan(x) or abs(x - t) <= 0.5] for x in data
        ]
        totals = [sum(values) for values in product(*allowed)]
        interval = bounded_sum(data, minimum=-1, maximum=1, absolute_error=0.5)
        assert (interval.lower, interval.upper) == (min(totals), max(totals))


@pytest.mark.parametrize(
    "bad",
    [
        dict(minimum=2),
        dict(maximum=math.inf),
        dict(minimum=math.nan),
        dict(absolute_error=-TINY),
        dict(absolute_error=math.inf),
    ],
)
def test_invalid_parameters(bad):
    with pytest.raises(ValueError):
        bounded_sum([], **(dict(minimum=0, maximum=1) | bad))


def test_invalid_inputs():
    for data in ([1j], ["1"], [None], np.ma.array([1], mask=[True])):
        with pytest.raises(TypeError):
            bounded_sum(data, minimum=0, maximum=1)
    for data in ([math.inf], [[1]], 0):
        with pytest.raises(ValueError):
            bounded_sum(data, minimum=0, maximum=1)
    with pytest.raises(TypeError):
        bounded_sum([1.0], minimum=False, maximum=1)
