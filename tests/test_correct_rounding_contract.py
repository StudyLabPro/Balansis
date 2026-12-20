"""Correct-rounding contract of the NumPy integration layer (TECH-907).

Every ``compensated_*`` function is checked against an exact rational oracle
(``fractions.Fraction``; ``float(Fraction)`` is correctly rounded) or, for
softmax, against the rigorous error bound of its normalisation. The tests also
pin the removal of the former value-altering rules (flush, saturation,
averaging, clamping) from the default behaviour.
"""

import math
from fractions import Fraction

import numpy as np
import pytest

from balansis import B, CompensatedMatMul, CompensatedSum, Operations, StableSoftmax
from balansis.array import exact_matmul, exact_sum
from balansis.core.operations import RangePolicy
from balansis.linalg import matmul
from balansis.logic.compensator import CompensationStrategy, Compensator
from balansis.numpy_integration import (
    compensated_array_add,
    compensated_array_multiply,
    compensated_axis_sum,
    compensated_dot_product,
    compensated_matmul,
    compensated_outer_product,
    compensated_softmax,
    compensated_sum,
    compensated_sum_c,
)

U = 2.0**-53


def _wide(rng, size, lo=-300, hi=300):
    """Random signed values spread over many binades."""
    return rng.normal(size=size) * np.exp2(rng.integers(lo, hi, size=size))


def _exact_sum(values):
    return float(sum((Fraction(float(v)) for v in np.ravel(values)), Fraction(0)))


def _exact_dot(x, y):
    return float(
        sum(
            (Fraction(float(a)) * Fraction(float(b)) for a, b in zip(x, y)), Fraction(0)
        )
    )


class TestElementwiseIsCorrectlyRounded:
    def test_add_matches_rational_oracle_and_never_loses_to_naive(self):
        rng = np.random.default_rng(907)
        a = rng.normal(size=4000) * 10.0 ** rng.integers(-20, 20, size=4000)
        b = rng.normal(size=4000) * 10.0 ** rng.integers(-20, 20, size=4000)
        got = compensated_array_add(a, b)
        exact = [float(Fraction(x) + Fraction(y)) for x, y in zip(a, b)]
        np.testing.assert_array_equal(got, exact)
        np.testing.assert_array_equal(got, a + b)

    def test_add_broadcasts_like_numpy(self):
        got = compensated_array_add([[1.0], [2.0]], [10.0, 20.0])
        np.testing.assert_array_equal(got, [[11.0, 21.0], [12.0, 22.0]])

    def test_multiply_above_1e100_is_exact_rounding_not_log_space(self):
        rng = np.random.default_rng(1)
        x = 10.0 ** rng.uniform(50, 154, size=2000)
        y = 10.0 ** rng.uniform(50, 154, size=2000)
        got = compensated_array_multiply(x, y)
        exact = [float(Fraction(p) * Fraction(q)) for p, q in zip(x, y)]
        np.testing.assert_array_equal(got, exact)

    def test_multiply_keeps_gradual_underflow(self):
        x = np.array([1e-200, 3e-160, -2.5e-170])
        y = np.array([1e-120, 7e-160, 4e-150])
        got = compensated_array_multiply(x, y)
        exact = [float(Fraction(p) * Fraction(q)) for p, q in zip(x, y)]
        np.testing.assert_array_equal(got, exact)
        assert got[0] != 0.0  # subnormal, not flushed

    def test_outer_product_matches_oracle(self):
        rng = np.random.default_rng(2)
        a, b = _wide(rng, 7, -150, 150), _wide(rng, 5, -150, 150)
        got = compensated_outer_product(a, b)
        exact = [[float(Fraction(p) * Fraction(q)) for q in b] for p in a]
        np.testing.assert_array_equal(got, exact)


class TestExactReductions:
    @pytest.mark.parametrize("seed", range(5))
    def test_sum_and_axis_sum_match_oracle(self, seed):
        rng = np.random.default_rng(seed)
        values = _wide(rng, (6, 33), -60, 60)
        values[:, -1] = -values[:, :-1].sum(axis=1)  # force cancellation
        sums, comps = compensated_axis_sum(values)
        exact = [_exact_sum(row) for row in values]
        np.testing.assert_array_equal(sums, exact)
        np.testing.assert_array_equal(comps, np.abs(sums - values.sum(axis=1)))
        assert compensated_sum(values) == _exact_sum(values)
        total, comp = compensated_sum_c(values)
        assert total == _exact_sum(values)
        assert comp == abs(total - float(np.sum(values)))

    def test_axis_argument_and_shapes(self):
        rng = np.random.default_rng(3)
        values = _wide(rng, (3, 4, 5), -40, 40)
        sums, _ = compensated_axis_sum(values, axis=1)
        assert sums.shape == (3, 5)
        for i in range(3):
            for k in range(5):
                assert sums[i, k] == _exact_sum(values[i, :, k])
        expected = [[_exact_sum(values[:, j, k]) for k in range(5)] for j in range(4)]
        np.testing.assert_array_equal(exact_sum(values, axis=0), expected)

    def test_partial_overflow_cancels_exactly(self):
        assert compensated_sum([1e308, 1e308, -1e308]) == 1e308
        assert exact_sum(np.array([1e308, 1e308, -1e308, -1e308])) == 0.0

    def test_nonfinite_lanes_follow_numpy_and_overflow_raises(self):
        sums, _ = compensated_axis_sum(
            np.array([[1.0, np.inf], [1e16, 1.0], [np.nan, 0]])
        )
        assert sums[0] == np.inf and sums[1] == 1e16 + 1.0 and np.isnan(sums[2])
        assert compensated_sum([]) == 0.0
        with pytest.raises(OverflowError):
            compensated_sum([1e308, 1e308])
        with pytest.raises(ValueError):
            exact_sum([1.0, np.nan])

    def test_dot_product_matches_oracle_with_extreme_products(self):
        x = np.array([1e300, 1e-300, -1e300, 3.0])
        y = np.array([1e10, 1e-30, 1e10, 2.0**-1070])
        assert compensated_dot_product(x, y) == _exact_dot(x, y)


class TestMatmul:
    def test_every_entry_is_the_rounded_exact_dot(self):
        rng = np.random.default_rng(4)
        a = _wide(rng, (5, 9), -30, 30)
        b = _wide(rng, (9, 4), -30, 30)
        a[:, 0] = 2.0**60
        b[0, :] = 1.0
        a[:, 1] = -(2.0**60)
        b[1, :] = 1.0  # cancellation that BLAS cannot resolve
        got, comp = compensated_matmul(a, b)
        exact = [[_exact_dot(a[i], b[:, j]) for j in range(4)] for i in range(5)]
        np.testing.assert_array_equal(got, exact)
        assert comp == float(np.max(np.abs(got - a @ b)))
        np.testing.assert_array_equal(exact_matmul(a, b), exact)
        np.testing.assert_array_equal(CompensatedMatMul()(a, b), exact)

    def test_numpy_shape_rules(self):
        a = np.arange(6.0).reshape(2, 3)
        v = np.array([1.0, -2.0, 0.5])
        np.testing.assert_array_equal(exact_matmul(a, v), a @ v)
        np.testing.assert_array_equal(exact_matmul(v, a.T), v @ a.T)
        assert float(exact_matmul(v, v)) == v @ v
        batch = np.stack([a, 2 * a])
        np.testing.assert_array_equal(exact_matmul(batch, a.T), batch @ a.T)
        with pytest.raises(ValueError, match="inner dimensions"):
            exact_matmul(a, a)
        with pytest.raises(ValueError, match="scalars"):
            exact_matmul(2.0, a)
        assert exact_matmul(np.zeros((2, 0)), np.zeros((0, 3))).shape == (2, 3)

    def test_nonfinite_rows_follow_numpy(self):
        a = np.array([[1.0, np.inf], [1e16, 1.0]])
        b = np.array([[1.0, 0.5], [1.0, -1e16]])
        got, _ = compensated_matmul(a, b)
        assert got[0, 0] == np.inf and got[0, 1] == -np.inf
        assert got[1, 0] == 1e16 + 1.0
        assert got[1, 1] == _exact_dot([1e16, 1.0], [0.5, -1e16])

    def test_act_matmul_is_exact_without_flush_or_saturation(self):
        assert matmul([[B(1e-8)]], [[B(1e-8)]])[0][0][0].to_float() == 1e-8 * 1e-8
        assert matmul([[B(1e60)]], [[B(1e60)]])[0][0][0].to_float() == 1e60 * 1e60
        big = [[B(1e300), B(-1e300), B(1.0)]]
        col = [[B(1e10)], [B(1e10)], [B(1.0)]]
        result, factor = matmul(big, col)
        assert result[0][0].to_float() == 1.0 and factor == 1.0
        naive, _ = matmul(
            [[B(1e16), B(1.0), B(-1e16)]], [[B(1.0)], [B(1.0)], [B(1.0)]], False
        )
        assert naive[0][0].to_float() == 0.0  # the uncompensated reference loses it


class TestSoftmax:
    def test_rows_are_normalised_separately(self):
        rng = np.random.default_rng(11)
        logits = rng.normal(size=(4, 8))
        probs = compensated_softmax(logits)
        ref = np.exp(logits - logits.max(axis=-1, keepdims=True))
        ref /= ref.sum(axis=-1, keepdims=True)
        np.testing.assert_allclose(probs, ref, rtol=4 * U, atol=0)
        np.testing.assert_allclose(probs.sum(axis=-1), 1.0, rtol=8 * 8 * U)
        cols = compensated_softmax(logits, axis=0)
        np.testing.assert_allclose(cols.sum(axis=0), 1.0, rtol=8 * 4 * U)
        np.testing.assert_array_equal(StableSoftmax()(logits), probs)
        np.testing.assert_array_equal(StableSoftmax(dim=0)(logits), cols)

    def test_normalisation_error_is_within_the_rigorous_bound(self):
        rng = np.random.default_rng(12)
        logits = rng.normal(scale=6.0, size=(3, 300))
        probs = compensated_softmax(logits)
        exps = np.exp(logits - logits.max(axis=-1, keepdims=True))
        bound = 2 * U * (1 + 4 * U)
        for row in range(3):
            total = sum((Fraction(float(e)) for e in exps[row]), Fraction(0))
            for e, p in zip(exps[row], probs[row]):
                exact = Fraction(float(e)) / total
                assert abs(Fraction(float(p)) - exact) <= Fraction(bound) * exact

    def test_scalar_and_nonfinite_lanes(self):
        assert compensated_softmax(np.float64(3.0)) == 1.0
        out = compensated_softmax(np.array([[0.0, np.nan], [0.0, 0.0]]))
        assert np.isnan(out[0]).all()
        np.testing.assert_array_equal(out[1], [0.5, 0.5])


class TestNoValueAlteringDefaults:
    def test_operations_strict_results_are_exact_roundings(self):
        assert (
            Operations.compensated_add(B(3e-16), B(4e-16))[0].to_float()
            == 3e-16 + 4e-16
        )
        assert (
            Operations.compensated_multiply(B(1e-8), B(1e-8))[0].to_float()
            == 1e-8 * 1e-8
        )
        assert (
            Operations.compensated_multiply(B(1e60), B(1e60))[0].to_float()
            == 1e60 * 1e60
        )
        assert (
            Operations.compensated_power(B(10.0), 150.0)[0].to_float() == 10.0**150.0
        )
        assert Operations.compensated_exp(B(200.0))[0].to_float() == math.exp(200.0)
        product, _ = Operations.sequence_product([B(1e60), B(1e60), B(1e-300)])
        assert product.to_float() == (1e60 * 1e60) * 1e-300

    def test_operations_strict_overflow_and_domain_errors(self):
        with pytest.raises(OverflowError, match="LEGACY"):
            Operations.compensated_multiply(B(1e200), B(1e200))
        with pytest.raises(OverflowError):
            Operations.compensated_add(B(1e308), B(1e308))
        with pytest.raises(OverflowError):
            Operations.compensated_power(B(1e308), 2.0)
        with pytest.raises(OverflowError):
            Operations.compensated_exp(B(1000.0))
        with pytest.raises(ValueError, match="no real result"):
            Operations.compensated_power(B(-4.0), 0.5)
        result, factor = Operations.compensated_multiply(B(1e-200), B(1e-200))
        assert result.is_absolute() and factor == 1.0  # rounds to zero, honestly

    def test_operations_legacy_is_explicit(self):
        legacy = RangePolicy.LEGACY
        result, _ = Operations.compensated_add(
            B(3e-16), B(4e-16), range_policy="legacy"
        )
        assert result.is_absolute()
        result, _ = Operations.compensated_multiply(
            B(1e60), B(1e60), range_policy=legacy
        )
        assert result.to_float() == 1e100

    def test_compensator_preserves_near_cancellation_and_large_sums(self):
        comp = Compensator()
        near = comp.compensate_addition(B(1.0), B(-(1.0 - 1e-13)))
        assert near.to_float() == 1.0 - (1.0 - 1e-13)
        assert comp.history  # the BALANCE need is still recorded as telemetry
        assert comp.compensate_addition(B(1e200), B(1e200)).to_float() == 2e200
        assert comp.compensate_addition(B(1e-14), B(2e-14)).to_float() == 1e-14 + 2e-14
        assert comp.compensate_multiplication(B(1e200), B(1e-100)).to_float() == 1e100
        assert comp.compensate_power(B(1e150), 2.0).to_float() == 1e150**2.0
        kept = comp.compensate_array([B(1.0), B(2.0)], [B(-1.0), B(1.0)])
        assert [v.to_float() for v in kept] == [0.0, 3.0]

    def test_compensator_legacy_reproduces_old_rewrites(self):
        comp = Compensator(CompensationStrategy(range_policy=RangePolicy.LEGACY))
        near = comp.compensate_addition(B(1.0), B(-(1.0 - 1e-13)))
        assert near.to_float() == pytest.approx(1.0, abs=1e-12)
        assert comp.compensate_addition(B(1e200), B(1e200)).to_float() == 2e100
        # The legacy balance rewrite even turns 1 + (-1) into 1.0.
        kept = comp.compensate_array([B(1.0), B(2.0)], [B(-1.0), B(1.0)])
        assert [v.to_float() for v in kept] == [1.0, 3.0]
        # Tiny sums are flushed to Absolute and then dropped from the output.
        assert comp.compensate_array([B(1e-120), B(1.0)], [B(1e-120), B(1.0)]) == [
            B(2.0)
        ]
        strict = Compensator().compensate_array([B(1e-120)], [B(1e-120)])
        assert [v.to_float() for v in strict] == [2e-120]


class TestCompatWrappers:
    def test_compensated_sum_is_correctly_rounded(self):
        rng = np.random.default_rng(5)
        values = _wide(rng, 200, -80, 80)
        assert CompensatedSum()(values) == _exact_sum(values)
        assert CompensatedSum()([1e308, 1e308, -1e308]) == 1e308
        with pytest.raises(ValueError, match="finite"):
            CompensatedSum()([1.0, np.inf])

    def test_matmul_differs_from_blas_where_blas_is_wrong(self):
        a = np.array([[1e16, 1.0, -1e16]])
        b = np.ones((3, 1))
        assert (a @ b)[0, 0] != 1.0
        assert CompensatedMatMul()(a, b)[0, 0] == 1.0


class TestTorchWrappers:
    def test_softmax_and_matmul_forward_and_gradients(self):
        torch = pytest.importorskip("torch")
        logits = torch.tensor(
            [[1.0, 2.0, 3.0], [0.0, -1.0, 5.0]], dtype=torch.float64, requires_grad=True
        )
        probs = StableSoftmax()(logits)
        expected = compensated_softmax(logits.detach().numpy())
        np.testing.assert_array_equal(probs.detach().numpy(), expected)
        weights = torch.tensor(
            [[0.3, -1.0, 2.0], [1.0, 0.5, -0.25]], dtype=torch.float64
        )
        (probs * weights).sum().backward()
        reference = logits.detach().clone().requires_grad_(True)
        (torch.softmax(reference, dim=-1) * weights).sum().backward()
        torch.testing.assert_close(logits.grad, reference.grad)

        left = torch.tensor(
            [[1e16, 1.0, -1e16]], dtype=torch.float64, requires_grad=True
        )
        right = torch.ones((3, 2), dtype=torch.float64, requires_grad=True)
        product = CompensatedMatMul()(left, right)
        assert product.tolist() == [[1.0, 1.0]]
        product.sum().backward()
        torch.testing.assert_close(
            left.grad, torch.full((1, 3), 2.0, dtype=torch.float64)
        )
        torch.testing.assert_close(right.grad, left.detach().T.expand(3, 2))
        vector = torch.tensor([1.0, 2.0], dtype=torch.float64, requires_grad=True)
        matrix = torch.tensor([[1.0, 0.0], [0.0, 3.0]], dtype=torch.float64)
        CompensatedMatMul()(vector, matrix).sum().backward()
        torch.testing.assert_close(vector.grad, matrix.sum(dim=1))
        with pytest.warns(DeprecationWarning):
            CompensatedMatMul()(torch.ones(2, 2, 2), torch.ones(2, 2, 2))
