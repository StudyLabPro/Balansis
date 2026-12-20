from fractions import Fraction
from math import inf, nan, nextafter
from sys import float_info

import numpy as np
import pytest

from balansis import pairwise_differences


def test_directed_differences_are_independent_of_a_representable_shift():
    offsets = np.array([-1, 0, 1, 4])
    high, low = pairwise_differences(offsets)
    shifted, shifted_low = pairwise_differences(offsets + 2**50)
    np.testing.assert_array_equal(high, offsets[None, :] - offsets[:, None])
    np.testing.assert_array_equal(low, 0)
    np.testing.assert_array_equal(shifted, high)
    np.testing.assert_array_equal(shifted_low, low)


def test_residuals_preserve_exact_differences_of_binary64_inputs():
    offsets = [1e16, 1.0, nextafter(0, 1), -2.0, float_info.max, 0.0]
    high, low = pairwise_differences(offsets)
    assert high[0, 1] == -1e16
    assert low[0, 1] == 1
    for i, start in enumerate(offsets):
        for j, end in enumerate(offsets):
            exact = Fraction(end) - Fraction(start)
            assert high[i, j] == float(exact)
            assert Fraction(high[i, j]) + Fraction(low[i, j]) == exact


@pytest.mark.parametrize("offsets", [[], [1], [0, 0]])
def test_degenerate_inputs(offsets):
    for matrix in pairwise_differences(offsets):
        assert matrix.shape == (len(offsets), len(offsets))
        np.testing.assert_array_equal(matrix, 0)


@pytest.mark.parametrize("offsets", [1, [[1]], [nan], [1, inf], [-inf]])
def test_requires_finite_vector(offsets):
    with pytest.raises(ValueError):
        pairwise_differences(offsets)


@pytest.mark.parametrize("offsets", [["1"], [1j], [True]])
def test_rejects_nonnumeric_or_nonreal_types(offsets):
    with pytest.raises(TypeError):
        pairwise_differences(offsets)


def test_overflow_is_explicit():
    with pytest.raises(OverflowError):
        pairwise_differences([-float_info.max, float_info.max])
