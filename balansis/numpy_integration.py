# Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro). All rights reserved.
#
# This file is part of Balansis.
# Balansis is dual-licensed under:
#   1. GNU Affero General Public License v3.0 (AGPLv3) for open-source use.
#   2. A Commercial License for proprietary and corporate use.
#
# See LICENSING.md in the project root for license selection details.
# For commercial licensing: andrew@xteam.pro
"""NumPy entry points for correctly rounded and IEEE-exact array arithmetic.

Every ``compensated_*`` function here is one of two kinds:

* correctly rounded: the result is the binary64 value nearest to the exact
  result on the given float64 inputs (element-wise IEEE-754 ``+``/``*`` and the
  exact reductions ``compensated_sum``, ``compensated_axis_sum``,
  ``compensated_dot_product`` and ``compensated_matmul``);
* never worse than the naive formula in its error bound:
  ``compensated_softmax`` uses the same exponentials as the naive max-shifted
  softmax, but divides by the correctly rounded sum of them.

No function flushes small values, saturates large ones or rescales operands.
Nonfinite inputs follow NumPy propagation; a finite exact result that rounds
outside binary64 raises OverflowError in the exact reductions.
"""

from typing import List, Literal, Tuple, cast

import numpy as np

from balansis.array import _lanes, exact_matmul, exact_sum
from balansis.core._eft import dot2 as _dot2
from balansis.core.absolute import AbsoluteValue

absolute_struct_dtype = np.dtype([("magnitude", np.float64), ("direction", np.int8)])


def to_numpy(values: List[AbsoluteValue]) -> np.ndarray:
    arr = np.empty(len(values), dtype=absolute_struct_dtype)
    for i, v in enumerate(values):
        arr[i] = (v.magnitude, v.direction)
    return arr


def from_numpy(arr: np.ndarray) -> List[AbsoluteValue]:
    out: List[AbsoluteValue] = []
    for i in range(arr.shape[0]):
        m = float(arr["magnitude"][i])
        d = int(arr["direction"][i])
        out.append(AbsoluteValue(magnitude=m, direction=cast(Literal[-1, 1], d)))
    return out


ufunc_add = np.frompyfunc(lambda a, b: a + b, 2, 1)
ufunc_sub = np.frompyfunc(lambda a, b: a - b, 2, 1)
ufunc_mul_scalar = np.frompyfunc(lambda a, s: a * float(s), 2, 1)
ufunc_log = np.frompyfunc(lambda a: a.log(), 1, 1)
ufunc_exp = np.frompyfunc(lambda a: a.exp(), 1, 1)
ufunc_sin = np.frompyfunc(lambda a: a.sin(), 1, 1)
ufunc_cos = np.frompyfunc(lambda a: a.cos(), 1, 1)
ufunc_tan = np.frompyfunc(lambda a: a.tan(), 1, 1)


def add_arrays(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ao = a.astype(object)
    bo = b.astype(object)
    return ufunc_add(ao, bo)  # type: ignore[no-any-return]


def compensated_array_add(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Element-wise sum, correctly rounded.

    A single IEEE-754 addition already returns the binary64 value nearest to
    the exact sum (round to nearest, ties to even), so no correction term can
    improve it: the former "Kahan correction" ``result + ((a - result) + b)``
    could only move a correctly rounded value away from the exact sum.
    Inputs are cast to float64 and broadcast like ``numpy.add``.
    """
    return np.add(np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64))


def compensated_array_multiply(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Element-wise product, correctly rounded.

    An IEEE-754 multiplication is correctly rounded, including gradual
    underflow; a product beyond binary64 range is +-inf, which is the
    round-to-nearest image of a value that large. The former log-space path
    ``exp(log|a| + log|b|)`` above 1e100 lost up to ~1e-13 relative accuracy
    and is removed. Inputs are cast to float64 and broadcast like
    ``numpy.multiply``.
    """
    return np.multiply(np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64))


def compensated_dot_product(a: np.ndarray, b: np.ndarray) -> float:
    """Exact finite-input dot product, rounded once to binary64.

    Inputs are cast to float64 and flattened; flattened lengths must match.
    Finite products accumulate exactly using the optional C kernel or integer
    Python reference. Individual products may overflow or underflow float64
    without losing their contribution. Final rounded overflow raises
    OverflowError. Nonfinite inputs retain NumPy propagation via ``dot2``.
    """
    return _dot2(a, b)


def compensated_outer_product(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Outer product of flattened inputs; every entry is one correctly rounded product.

    Equal to ``numpy.outer`` on float64 inputs; the former log-space path for
    entries above 1e100 was less accurate than the plain product and is removed.
    """
    a64 = np.asarray(a, dtype=np.float64).ravel()
    b64 = np.asarray(b, dtype=np.float64).ravel()
    return np.outer(a64, b64)


def _rows_cr_sum(rows: np.ndarray) -> np.ndarray:
    """Correctly rounded sum of each finite row; IEEE propagation otherwise."""
    finite = np.isfinite(rows).all(axis=-1)
    if finite.all():
        return cast(np.ndarray, exact_sum(rows, axis=-1))
    out = np.empty(rows.shape[0], dtype=np.float64)
    with np.errstate(invalid="ignore", over="ignore"):
        out[~finite] = np.sum(rows[~finite], axis=-1)
    if finite.any():
        out[finite] = exact_sum(rows[finite], axis=-1)
    return out


def compensated_axis_sum(
    values: np.ndarray, axis: int = -1
) -> Tuple[np.ndarray, np.ndarray]:
    """Correctly rounded sums along ``axis`` (default: the last axis).

    Returns ``(sums, compensations)`` with the reduced shape. ``sums`` is the
    exact sum of each lane rounded once to nearest-even; ``compensations`` is
    the diagnostic ``|sums - numpy.sum(values, axis)|``, i.e. how far the naive
    pairwise sum was from the correctly rounded one. Lanes containing NaN or
    infinity follow ``numpy.sum`` propagation. A finite lane whose exact sum
    rounds outside binary64 raises OverflowError.
    """
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim == 0:
        raise ValueError("compensated_axis_sum requires at least one dimension")
    moved = np.moveaxis(arr, axis, -1)
    lead = moved.shape[:-1]
    rows = np.ascontiguousarray(moved.reshape(_lanes(moved.shape), moved.shape[-1]))
    sums = _rows_cr_sum(rows).reshape(lead)
    with np.errstate(invalid="ignore", over="ignore"):
        naive = np.sum(moved, axis=-1)
        comps = np.abs(sums - naive)
    return sums, comps


def compensated_sum(values: np.ndarray) -> float:
    """Correctly rounded sum of all elements (flattened, cast to float64).

    Equal to ``math.fsum`` whenever that does not raise, and also exact when
    partial sums would overflow. NaN/infinity follow ``numpy.sum``
    propagation; a finite exact sum that rounds outside binary64 raises
    OverflowError. The empty sum is 0.0.
    """
    x = np.asarray(values, dtype=np.float64).reshape(1, -1)
    return float(_rows_cr_sum(x)[0])


def compensated_sum_c(values: np.ndarray) -> Tuple[float, float]:
    """``(compensated_sum(values), |compensated_sum(values) - numpy.sum(values)|)``.

    The second value is a diagnostic of how much the naive pairwise sum
    deviated; it is not an error bound of the first, which is correctly rounded.
    """
    x = np.asarray(values, dtype=np.float64).ravel()
    total = compensated_sum(x)
    with np.errstate(invalid="ignore", over="ignore"):
        naive = float(np.sum(x))
        return total, abs(total - naive)


def compensated_matmul(a: np.ndarray, b: np.ndarray) -> Tuple[np.ndarray, float]:
    """Matrix product with every entry correctly rounded.

    Shapes follow ``numpy.matmul``. Each entry is the exact dot product of a
    row and a column rounded once, computed by the exact kernels instead of
    BLAS; expect the cost of m*p exact dot products of length k, typically
    several times a BLAS GEMM. Returns ``(C, compensation)`` where
    ``compensation`` is the diagnostic ``max |C - numpy.matmul(a, b)|`` over
    entries (0.0 when BLAS was already correctly rounded everywhere; inf when
    BLAS overflowed an entry that is finite). Entries whose row or column holds
    NaN or infinity follow ``numpy.matmul`` propagation. A finite entry whose
    rounded value overflows binary64 raises OverflowError.
    """
    a64 = np.asarray(a, dtype=np.float64)
    b64 = np.asarray(b, dtype=np.float64)
    with np.errstate(invalid="ignore", over="ignore"):
        naive = np.matmul(a64, b64)
    if np.isfinite(a64).all() and np.isfinite(b64).all():
        result = exact_matmul(a64, b64)
    else:
        result = _matmul_with_nonfinite(a64, b64, naive)
    with np.errstate(invalid="ignore", over="ignore"):
        delta = np.abs(np.asarray(result) - naive)
    finite_delta = delta[~np.isnan(delta)]
    compensation = float(finite_delta.max()) if finite_delta.size else 0.0
    return np.asarray(result), compensation


def _matmul_with_nonfinite(
    a64: np.ndarray, b64: np.ndarray, naive: np.ndarray
) -> np.ndarray:
    """Exact entries for finite row/column pairs, NumPy propagation elsewhere."""
    left = a64[np.newaxis, :] if a64.ndim == 1 else a64
    right = b64[:, np.newaxis] if b64.ndim == 1 else b64
    if left.ndim != 2 or right.ndim != 2:
        raise ValueError(
            "compensated_matmul supports nonfinite values only for 1-D/2-D operands"
        )
    out = np.array(naive, dtype=np.float64, copy=True).reshape(
        left.shape[0], right.shape[1]
    )
    row_ok = np.isfinite(left).all(axis=1)
    col_ok = np.isfinite(right).all(axis=0)
    if row_ok.any() and col_ok.any():
        exact = exact_matmul(left[row_ok], right[:, col_ok])
        out[np.ix_(row_ok, col_ok)] = exact
    return out.reshape(np.shape(naive))


def compensated_softmax(logits: np.ndarray, axis: int = -1) -> np.ndarray:
    """Softmax along ``axis`` (default: last) with a correctly rounded denominator.

    ``exp(x - max(x))`` is computed as in the naive stable softmax; each lane's
    denominator is the correctly rounded sum of those exponentials, so for the
    same exponentials every probability carries a relative error of at most
    ``2u + O(u^2)`` (u = 2^-53) from the normalisation, against
    ``u + (n-1)u + O(u^2)`` for a recursive sum of n terms and about
    ``u + log2(n)u`` for NumPy's pairwise sum. Fully vectorised; no Python
    loop over elements. A 0-d input is treated as a single lane. Lanes holding
    NaN or +inf produce NaN, as in the naive formula.
    """
    x = np.asarray(logits, dtype=np.float64)
    if x.ndim == 0:
        x = x.reshape(1)
        return compensated_softmax(x)[0]  # type: ignore[no-any-return]
    shift = np.max(x, axis=axis, keepdims=True)
    with np.errstate(invalid="ignore"):
        exp_vals = np.exp(x - shift)
    moved = np.moveaxis(exp_vals, axis, -1)
    rows = np.ascontiguousarray(moved.reshape(_lanes(moved.shape), moved.shape[-1]))
    denom = _rows_cr_sum(rows).reshape(moved.shape[:-1])
    denom = np.expand_dims(denom, axis=axis)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.asarray(exp_vals / denom, dtype=np.float64)
