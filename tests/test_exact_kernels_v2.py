"""The binned (v2) exact kernels against the v1 reference and a rational oracle."""

import struct
import threading
from fractions import Fraction

import numpy as np
import pytest

import balansis.array as batch
from balansis.array import exact_sum

kernels = pytest.importorskip("_balansis_kernels")
if not hasattr(kernels, "exact_dot_v1"):  # pragma: no cover - older extension
    pytest.skip("extension predates the v2 kernel", allow_module_level=True)


def bits(value):
    return struct.pack("d", value)


def wide(rng, size, lo, hi):
    return rng.normal(size=size) * np.exp2(rng.integers(lo, hi, size=size))


def test_primary_kernel_is_named():
    assert kernels.EXACT_KERNEL in ("v1", "v2")


@pytest.mark.parametrize("seed", range(40))
def test_v2_matches_v1_bitwise_on_wide_and_cancelling_inputs(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 3000))
    x = wide(rng, n, -1074, 1023)
    y = wide(rng, n, -1074, 1023)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        x[np.isinf(x)] = 1.0
        y[np.isinf(y)] = 1.0
    half = n // 2
    x[half : 2 * half] = -x[:half]
    y[half : 2 * half] = y[:half]
    for a, b in ((x, y), (x, np.ones(n))):
        try:
            expected = kernels.exact_dot_v1(a, b)
        except OverflowError:
            with pytest.raises(OverflowError):
                kernels.exact_dot(a, b)
            continue
        assert bits(kernels.exact_dot(a, b)) == bits(expected)
    try:
        expected = kernels.exact_sum_v1(x)
    except OverflowError:
        with pytest.raises(OverflowError):
            kernels.exact_sum(x)
    else:
        assert bits(kernels.exact_sum(x)) == bits(expected)


def test_sum_matches_fraction_and_python_reference():
    rng = np.random.default_rng(907)
    values = wide(rng, 500, -200, 200)
    values[-1] = -values[:-1].sum()
    exact = float(sum((Fraction(float(v)) for v in values), Fraction(0)))
    assert bits(kernels.exact_sum(values)) == bits(exact)
    assert bits(exact_sum(values, backend="python")) == bits(exact)
    assert bits(exact_sum(values, backend="native")) == bits(exact)


def test_status_errors_and_scratch_reset():
    with pytest.raises(ValueError, match="finite"):
        kernels.exact_sum(np.array([1.0, np.nan]))
    with pytest.raises(OverflowError):
        kernels.exact_sum(np.array([1e308, 1e308]))
    assert kernels.exact_sum(np.array([1.0, 2.0, 3.0])) == 6.0
    assert kernels.exact_sum(np.array([])) == 0.0
    with pytest.raises(ValueError, match="one-dimensional"):
        kernels.exact_sum(np.ones((2, 2)))


def test_kernels_are_thread_safe_without_the_gil():
    rng = np.random.default_rng(5)
    jobs = []
    for _ in range(6):
        x = wide(rng, 50_000, -300, 300)
        y = wide(rng, 50_000, -300, 300)
        jobs.append((x, y, kernels.exact_dot_v1(x, y), kernels.exact_sum_v1(x)))
    errors = []

    def work(job):
        x, y, dot, total = job
        for _ in range(5):
            if bits(kernels.exact_dot(x, y)) != bits(dot):
                errors.append("dot")
            if bits(kernels.exact_sum(x)) != bits(total):
                errors.append("sum")

    threads = [threading.Thread(target=work, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


def test_exact_sum_axis_uses_native_kernel(monkeypatch):
    if not batch.native_dot_available():  # pragma: no cover
        pytest.skip("native kernels not installed")
    calls = []
    real = kernels.exact_sum
    monkeypatch.setattr(kernels, "exact_sum", lambda row: calls.append(1) or real(row))
    rows = np.arange(12.0).reshape(3, 4)
    np.testing.assert_array_equal(exact_sum(rows, axis=1), rows.sum(axis=1))
    assert len(calls) == 3
