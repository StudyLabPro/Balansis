"""Batch compensated arithmetic on real, one-dimensional arrays."""

import importlib
import math
from types import ModuleType
from typing import Literal, NamedTuple

import numpy as np
from numpy.typing import ArrayLike, NDArray

from balansis.core._eft import two_sum
from balansis.core.absolute import AbsoluteValue
from balansis.core.operations import Operations

_kernels: ModuleType | None
try:
    _kernels = importlib.import_module("_balansis_kernels")
except ModuleNotFoundError as exc:
    if exc.name != "_balansis_kernels":
        raise
    _kernels = None


def native_available() -> bool:
    """Whether the optional C extension implements the expected kernel API."""
    return _kernels is not None and getattr(_kernels, "API_VERSION", None) == 1


def native_dot_available() -> bool:
    """Whether the installed optional extension supports exact dot products."""
    return native_available() and callable(getattr(_kernels, "exact_dot", None))


def native_gram_available() -> bool:
    """Whether the extension supports the fused three-product kernel."""
    return native_available() and callable(getattr(_kernels, "gram_pair", None))


def pairwise_differences(
    values: ArrayLike,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return the rounded differences x[j] - x[i] and their signed residuals.

    Each pair of entries represents the exact difference of the two binary64
    inputs. Keep the residual separate for threshold tests. Converting the
    inputs to binary64 may already have rounded them. Both matrices require
    quadratic space. Nonfinite inputs raise ValueError and a difference
    outside the finite rounding range raises OverflowError.
    """
    array = np.asarray(values)
    if array.ndim != 1:
        raise ValueError("pairwise_differences requires a one-dimensional array")
    if array.dtype.kind not in "iuf":
        raise TypeError("pairwise_differences requires real numeric values")
    offsets = np.asarray(array, dtype=np.float64)
    if not np.isfinite(offsets).all():
        raise ValueError("pairwise_differences requires finite values")

    high = np.zeros((offsets.size, offsets.size), dtype=np.float64)
    low = np.zeros_like(high)
    for i, start in enumerate(offsets):
        for j in range(i + 1, offsets.size):
            a, b = float(offsets[j]), -float(start)
            # Keep TwoSum's intermediate subtraction in range near DBL_MAX.
            if abs(a) < abs(b):
                a, b = b, a
            delta, error = two_sum(a, b)
            if not math.isfinite(delta):
                raise OverflowError("pairwise difference exceeds binary64 range")
            high[i, j], high[j, i] = delta, -delta
            low[i, j], low[j, i] = error, -error
    return high, low


def gram_pair(
    a: ArrayLike,
    b: ArrayLike,
    *,
    backend: Literal["auto", "python", "native"] = "auto",
) -> tuple[float, float, float]:
    """Return exact (dot(a,a), dot(b,b), dot(a,b)), each rounded once.

    Finite real 1-D inputs must have equal lengths. Any rounded entry overflowing
    binary64 raises OverflowError. ``native`` requires the fused kernel; ``auto``
    also supports older extensions via three exact dots, or the Python reference.
    Contiguous native float64 buffers need no input copy.
    """
    if backend not in ("auto", "python", "native"):
        raise ValueError("backend must be 'auto', 'python', or 'native'")
    use_native = backend != "python" and native_gram_available()
    if backend == "native" and not use_native:
        raise RuntimeError(
            "native Gram backend unavailable; install ./native from source"
        )
    left, right = np.asarray(a), np.asarray(b)
    if left.ndim != 1 or right.ndim != 1:
        raise ValueError("gram_pair requires one-dimensional arrays")
    if left.size != right.size:
        raise ValueError("gram_pair requires equal lengths")
    if left.dtype.kind not in "biuf" or right.dtype.kind not in "biuf":
        raise TypeError("gram_pair requires real numeric values")
    left = np.ascontiguousarray(left, dtype=np.float64)
    right = np.ascontiguousarray(right, dtype=np.float64)
    if use_native and _kernels is not None:
        aa, bb, ab = _kernels.gram_pair(left, right)
        return float(aa), float(bb), float(ab)
    # Prevalidate both vectors, including with older kernels, so a nonfinite
    # input takes precedence over a norm overflow in the fallback as well.
    if not np.isfinite(left).all() or not np.isfinite(right).all():
        raise ValueError("gram_pair requires finite values")
    if backend != "python" and native_dot_available() and _kernels is not None:
        return (
            float(_kernels.exact_dot(left, left)),
            float(_kernels.exact_dot(right, right)),
            float(_kernels.exact_dot(left, right)),
        )
    return _python_dot(left, left), _python_dot(right, right), _python_dot(left, right)


def _dot_integer(a: NDArray[np.float64], b: NDArray[np.float64]) -> int:
    """Integer reference: all finite binary64 products are multiples of 2^-2148."""
    total = 0
    for left, right in zip(a, b):
        x, y = float(left), float(right)
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("dot_array requires finite values")
        nx, dx = x.as_integer_ratio()
        ny, dy = y.as_integer_ratio()
        shift = 2148 - (dx.bit_length() - 1) - (dy.bit_length() - 1)
        total += (nx * ny) << shift
    return total


def _python_dot(a: NDArray[np.float64], b: NDArray[np.float64]) -> float:
    # Integer true division rounds once, preserving negative underflow to -0.0.
    return _dot_integer(a, b) / (1 << 2148)


def _units(x: float) -> int:
    # Every finite binary64 value is an integer multiple of 2**-1074.
    mantissa, divisor = x.as_integer_ratio()
    return mantissa << (1075 - divisor.bit_length())


def sum_sign(
    values: ArrayLike, *, backend: Literal["auto", "python", "native"] = "auto"
) -> int:
    """Sign of an exact sum of finite binary64 values, even beyond float range.

    Supply the negated threshold as an additional input to compare before
    rounding. Inputs are converted to binary64 first. An empty sum is zero.
    """
    a = _real_float64(values, "sum_sign")
    if a.ndim != 1:
        raise ValueError("sum_sign requires a one-dimensional array")
    kernel = getattr(_kernels, "sum_sign", None)
    if _check_backend(backend, native_available() and callable(kernel), "sum_sign"):
        assert callable(kernel)
        return int(kernel(np.ascontiguousarray(a)))
    total = 0
    for item in a:
        x = float(item)
        if not math.isfinite(x):
            raise ValueError("sum_sign requires finite values")
        total += _units(x)
    return (total > 0) - (total < 0)


def _finite_scalar(x: float) -> float:
    if isinstance(x, (bool, np.bool_)) or not isinstance(
        x, (int, float, np.integer, np.floating)
    ):
        raise TypeError("expected a real scalar")
    value = float(x)
    if not math.isfinite(value):
        raise ValueError("expected a finite scalar")
    return value


class SumBounds(NamedTuple):
    """Rounded observed sum and outward bounds on the full signal."""

    observed_sum: float
    lower: float
    upper: float
    missing: int

    def exceeds(self, threshold: float) -> bool | None:
        """Return the strict decision if certified, or None if inconclusive."""
        limit = _finite_scalar(threshold)
        if self.lower > limit:
            return True
        if self.upper <= limit:
            return False
        return None


def _outward(total: int, *, upper: bool) -> float:
    # Division rounds to nearest. One adjacent float is sufficient when
    # the rounded candidate lies on the wrong side of the exact endpoint.
    value = total / (1 << 1074)
    rounded = _units(value)
    if upper and rounded < total:
        value = math.nextafter(value, math.inf)
    elif not upper and rounded > total:
        value = math.nextafter(value, -math.inf)
    if not math.isfinite(value):
        raise OverflowError("bounded_sum requires finite binary64 bounds")
    return value


def bounded_sum(
    values: ArrayLike, *, minimum: float, maximum: float, absolute_error: float = 0.0
) -> SumBounds:
    """Bound the full sum of a one-dimensional array with NaN gaps.

    Every true value must lie in [minimum, maximum]. A nonmissing reading
    additionally constrains it to the reading plus or minus absolute_error.
    These assumptions apply after conversion of all inputs to binary64.
    The reported sum covers only the received readings. It may lie outside
    the full interval, for example when missing contributions are positive.

    Accumulate exact endpoints in integer units, rounding outwards once.
    Reject infinite readings, inconsistent constraints and masked arrays.
    Raise OverflowError if finite binary64 outputs are impossible.
    """
    lo = _units(_finite_scalar(minimum))
    hi = _units(_finite_scalar(maximum))
    error = _units(_finite_scalar(absolute_error))
    if lo > hi or error < 0:
        raise ValueError("invalid sensor limits or negative absolute_error")
    if np.ma.isMaskedArray(values):
        raise TypeError("encode missing readings with NaN instead of a masked array")
    readings = _real_float64(values, "bounded_sum")
    if readings.ndim != 1:
        raise ValueError("bounded_sum requires a one-dimensional array")
    observed = lower = upper = missing = 0
    for i, item in enumerate(readings):
        x = float(item)
        if math.isnan(x):
            missing += 1
            lower += lo
            upper += hi
            continue
        if not math.isfinite(x):
            raise ValueError(f"infinite reading at index {i}")
        reading = _units(x)
        a, b = max(lo, reading - error), min(hi, reading + error)
        if a > b:
            raise ValueError(f"infeasible reading at index {i}")
        observed += reading
        lower += a
        upper += b
    return SumBounds(
        observed / (1 << 1074),
        _outward(lower, upper=False),
        _outward(upper, upper=True),
        missing,
    )


def dot_sign(
    a: ArrayLike, b: ArrayLike, *, backend: Literal["auto", "python", "native"] = "auto"
) -> int:
    """Sign before any product or sum rounding, including underflow to zero."""
    left, right = _real_float64(a, "dot_sign"), _real_float64(b, "dot_sign")
    if left.ndim != 1 or right.ndim != 1 or left.size != right.size:
        raise ValueError("dot_sign requires equal length one-dimensional arrays")
    kernel = getattr(_kernels, "dot_sign", None)
    if _check_backend(backend, native_available() and callable(kernel), "dot_sign"):
        assert callable(kernel)
        return int(kernel(np.ascontiguousarray(left), np.ascontiguousarray(right)))
    total = _dot_integer(left, right)
    return (total > 0) - (total < 0)


def dot_array(
    a: ArrayLike,
    b: ArrayLike,
    *,
    backend: Literal["auto", "python", "native"] = "auto",
) -> float:
    """Exact sum of represented float64 products, rounded once to nearest-even.

    Real 1-D inputs must have equal lengths. Conversion to float64 may round
    the inputs first. NaN/infinity raise ValueError; final rounded overflow
    raises OverflowError. Products may exceed float64 range and cancel later.
    The optional C kernel and integer Python reference use the same contract.
    Contiguous native float64 inputs need no input copy. Exact zero is +0.0;
    negative nonzero values rounding to zero produce -0.0.
    """
    if backend not in ("auto", "python", "native"):
        raise ValueError("backend must be 'auto', 'python', or 'native'")
    use_native = backend != "python" and native_dot_available()
    if backend == "native" and not use_native:
        raise RuntimeError(
            "native dot backend unavailable; install ./native from source"
        )
    left, right = np.asarray(a), np.asarray(b)
    if left.ndim != 1 or right.ndim != 1:
        raise ValueError("dot_array requires one-dimensional arrays")
    if left.size != right.size:
        raise ValueError("dot_array requires equal lengths")
    if left.dtype.kind not in "biuf" or right.dtype.kind not in "biuf":
        raise TypeError("dot_array requires real numeric values")
    left = np.ascontiguousarray(left, dtype=np.float64)
    right = np.ascontiguousarray(right, dtype=np.float64)
    if use_native and _kernels is not None:
        return float(_kernels.exact_dot(left, right))
    return _python_dot(left, right)


def _python_sum(values: NDArray[np.float64]) -> tuple[float, float]:
    """Reference kernel with the same operation order and errors as C."""
    if values.size == 0:
        return 0.0, 0.0
    total = float(values[0])
    if not math.isfinite(total):
        raise ValueError("sum_array requires finite values")
    correction = 0.0
    for item in values[1:]:
        value = float(item)
        if not math.isfinite(value):
            raise ValueError("sum_array requires finite values")
        next_total = total + value
        if not math.isfinite(next_total):
            raise OverflowError("compensated sum overflowed float64")
        if abs(total) >= abs(value):
            correction += (total - next_total) + value
        else:
            correction += (value - next_total) + total
        if not math.isfinite(correction):
            raise OverflowError("compensated sum overflowed float64")
        total = next_total
    result = total + correction
    if not math.isfinite(result):
        raise OverflowError("compensated sum overflowed float64")
    return result, correction


def sum_array(
    values: ArrayLike, *, backend: Literal["auto", "python", "native"] = "auto"
) -> tuple[AbsoluteValue, float]:
    """Sum a 1-D real array with sequential Neumaier compensation.

    Returns the same result shape and diagnostic scaling as
    ``Operations.sequence_sum``. The diagnostic is NOT an error bound.
    A contiguous native float64 ndarray needs no input copy; other real numeric
    arrays are converted. NaN/infinity raise ValueError; intermediate or final
    overflow raises OverflowError even if exact arithmetic would cancel later.
    ``native`` requires the optional balansis-kernels extension; ``auto`` uses
    the Python reference when that extension is absent or has a different API.
    No correctly-rounded or arbitrary-precision guarantee is made.
    """
    if backend not in ("auto", "python", "native"):
        raise ValueError("backend must be 'auto', 'python', or 'native'")
    use_native = backend != "python" and native_available()
    if backend == "native" and not use_native:
        raise RuntimeError("native backend unavailable; install ./native from source")
    array = np.asarray(values)
    if array.ndim != 1:
        raise ValueError("sum_array requires a one-dimensional array")
    if array.dtype.kind not in "biuf":
        raise TypeError("sum_array requires real numeric values")
    array = np.ascontiguousarray(array, dtype=np.float64)
    if use_native and _kernels is not None:
        result, correction = _kernels.neumaier_sum(array)
    else:
        result, correction = _python_sum(array)
    return (
        AbsoluteValue.from_float(result),
        abs(correction) / Operations.COMPENSATION_THRESHOLD,
    )


def _check_backend(backend: str, available: bool, what: str) -> bool:
    if backend not in ("auto", "python", "native"):
        raise ValueError("backend must be 'auto', 'python', or 'native'")
    if backend == "native" and not available:
        raise RuntimeError(
            f"native {what} backend unavailable; install ./native from source"
        )
    return backend != "python" and available


def _real_float64(values: ArrayLike, name: str) -> NDArray[np.float64]:
    array = np.asarray(values)
    if array.dtype.kind not in "biuf":
        raise TypeError(f"{name} requires real numeric values")
    return array.astype(np.float64, copy=False)


def _lanes(shape: tuple[int, ...]) -> int:
    """Number of 1-D lanes along the last axis (well defined for empty shapes)."""
    return math.prod(shape[:-1])


def _sum_rows(rows: NDArray[np.float64], use_native: bool) -> NDArray[np.float64]:
    """Correctly rounded sum of each row of a C-contiguous 2-D float64 array."""
    count, width = rows.shape
    out = np.empty(count, dtype=np.float64)
    if width == 0:
        out.fill(0.0)
        return out
    if not np.isfinite(rows).all():
        raise ValueError("exact_sum requires finite values")
    kernel = getattr(_kernels, "exact_sum", None) if use_native else None
    if kernel is not None:
        for index in range(count):
            out[index] = kernel(rows[index])
        return out
    ones = np.ones(width, dtype=np.float64)
    for index in range(count):
        if use_native and _kernels is not None:
            out[index] = _kernels.exact_dot(rows[index], ones)
        else:
            out[index] = _python_dot(rows[index], ones)
    return out


def exact_sum(
    values: ArrayLike,
    *,
    axis: int | None = None,
    backend: Literal["auto", "python", "native"] = "auto",
) -> float | NDArray[np.float64]:
    """Exact sum of float64 values, rounded once to nearest-even.

    ``axis=None`` sums all elements and returns a float; an integer axis
    returns an array with that axis removed. The result is the correctly
    rounded value of the exact sum, independent of order. An empty sum is
    +0.0; an exact zero is +0.0. NaN/infinity raise ValueError and a rounded
    result outside binary64 raises OverflowError, even if partial sums would
    have overflowed in a naive loop only. Conversion to float64 may round
    integer inputs first.
    """
    use_native = _check_backend(backend, native_dot_available(), "dot")
    array = _real_float64(values, "exact_sum")
    if axis is None:
        rows = np.ascontiguousarray(array.reshape(1, -1))
        return float(_sum_rows(rows, use_native)[0])
    moved = np.moveaxis(array, axis, -1)
    rows = np.ascontiguousarray(moved.reshape(_lanes(moved.shape), moved.shape[-1]))
    return _sum_rows(rows, use_native).reshape(moved.shape[:-1])


def _matmul_2d(
    left: NDArray[np.float64], right: NDArray[np.float64], use_native: bool
) -> NDArray[np.float64]:
    rows, inner = left.shape
    cols = right.shape[1]
    out = np.zeros((rows, cols), dtype=np.float64)
    if inner == 0 or rows == 0 or cols == 0:
        return out
    if not np.isfinite(left).all() or not np.isfinite(right).all():
        raise ValueError("exact_matmul requires finite values")
    lhs = np.ascontiguousarray(left)
    rhs_t = np.ascontiguousarray(right.T)
    for i in range(rows):
        for j in range(cols):
            if use_native and _kernels is not None:
                out[i, j] = _kernels.exact_dot(lhs[i], rhs_t[j])
            else:
                out[i, j] = _python_dot(lhs[i], rhs_t[j])
    return out


def exact_matmul(
    a: ArrayLike,
    b: ArrayLike,
    *,
    backend: Literal["auto", "python", "native"] = "auto",
) -> NDArray[np.float64]:
    """Matrix product whose every entry is an exact dot product rounded once.

    Shapes follow ``numpy.matmul``: 1-D operands are promoted and the promoted
    axis removed, leading dimensions broadcast. Each output entry equals
    ``dot_array`` of the corresponding row and column, so it is the correctly
    rounded value of the exact sum of products. NaN/infinity raise ValueError;
    an entry whose rounded value overflows raises OverflowError. The cost is
    that of m*p exact dot products of length k, not of a BLAS GEMM.
    """
    use_native = _check_backend(backend, native_dot_available(), "dot")
    left = _real_float64(a, "exact_matmul")
    right = _real_float64(b, "exact_matmul")
    if left.ndim == 0 or right.ndim == 0:
        raise ValueError("exact_matmul does not accept scalars; use multiplication")
    squeeze_left = left.ndim == 1
    squeeze_right = right.ndim == 1
    if squeeze_left:
        left = left[np.newaxis, :]
    if squeeze_right:
        right = right[:, np.newaxis]
    if left.shape[-1] != right.shape[-2]:
        raise ValueError(
            f"exact_matmul: inner dimensions differ ({left.shape[-1]} != "
            f"{right.shape[-2]})"
        )
    batch = np.broadcast_shapes(left.shape[:-2], right.shape[:-2])
    left_b = np.broadcast_to(left, batch + left.shape[-2:])
    right_b = np.broadcast_to(right, batch + right.shape[-2:])
    out = np.empty(batch + (left.shape[-2], right.shape[-1]), dtype=np.float64)
    for index in np.ndindex(*batch):
        out[index] = _matmul_2d(left_b[index], right_b[index], use_native)
    if squeeze_right:
        out = out[..., 0]
    if squeeze_left:
        out = out[..., 0, :] if not squeeze_right else out[..., 0]
    return out
