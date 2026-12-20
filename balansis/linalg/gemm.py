# Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro). All rights reserved.
#
# This file is part of Balansis.
# Balansis is dual-licensed under:
#   1. GNU Affero General Public License v3.0 (AGPLv3) for open-source use.
#   2. A Commercial License for proprietary and corporate use.
#
# See LICENSING.md in the project root for license selection details.
# For commercial licensing: andrew@xteam.pro
"""ACT-compensated GEMM (general matrix multiply).

``matmul`` multiplies two matrices whose entries are :class:`AbsoluteValue`.
With compensation (the default) every output entry is the exact dot product of
a row and a column rounded once to binary64 (:func:`balansis.array.exact_matmul`),
so products that underflow or overflow individually keep their contribution.
Without compensation it is the naive left-to-right float loop, kept as the
uncompensated reference. Neither path flushes, saturates or rescales values.
"""

from __future__ import annotations

from typing import List, Tuple

import numpy as np

from balansis.core.absolute import AbsoluteValue

Matrix = List[List[AbsoluteValue]]


def _validate_rectangular(name: str, mat: Matrix) -> int:
    if not mat:
        return 0
    width = len(mat[0])
    for row in mat:
        if len(row) != width:
            raise ValueError(f"Invalid shape for matrix {name}")
    return width


def _to_float_matrix(mat: Matrix, width: int) -> np.ndarray:
    out = np.empty((len(mat), width), dtype=np.float64)
    for i, row in enumerate(mat):
        for j, value in enumerate(row):
            out[i, j] = value.to_float()
    return out


def matmul(
    a: Matrix,
    b: Matrix,
    use_compensation: bool = True,
) -> Tuple[Matrix, float]:
    """Compute C = A · B for AbsoluteValue matrices.

    Args:
        a: Left operand, list of rows of AbsoluteValue (shape m×k).
        b: Right operand, list of rows of AbsoluteValue (shape k×n).
        use_compensation: When True (default), every entry is the correctly
            rounded exact dot product; otherwise a plain running float sum.

    Returns:
        ``(C, total_compensation)``. ``C`` is the m×n product (entries are
        :class:`AbsoluteValue`). ``total_compensation`` is 1.0: no operand or
        result is rescaled, and the value carries no further diagnostic.

    Raises:
        ValueError: For inconsistent matrix shapes or mismatched inner
            dimensions.
        OverflowError: If an entry's rounded value overflows binary64 (with
            compensation) or a running sum overflows (without).
    """
    if not a and not b:
        return [], 1.0
    if not a or not b:
        raise ValueError("Both matrices must be non-empty for matrix multiplication")

    a_cols = _validate_rectangular("a", a)
    if len(b) != a_cols:
        raise ValueError("Inner dimensions must match")
    n = _validate_rectangular("b", b)

    left = _to_float_matrix(a, a_cols)
    right = _to_float_matrix(b, n)
    if use_compensation:
        from balansis.array import exact_matmul

        product = exact_matmul(left, right)
    else:
        product = np.empty((left.shape[0], n), dtype=np.float64)
        for i in range(left.shape[0]):
            for j in range(n):
                total = 0.0
                for k in range(a_cols):
                    total += float(left[i, k]) * float(right[k, j])
                product[i, j] = total
        if not np.isfinite(product).all():
            raise OverflowError("uncompensated matmul overflowed binary64")

    result: Matrix = [
        [AbsoluteValue.from_float(float(value)) for value in row] for row in product
    ]
    return result, 1.0
