# Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro). All rights reserved.
#
# This file is part of Balansis.
# Balansis is dual-licensed under:
#   1. GNU Affero General Public License v3.0 (AGPLv3) for open-source use.
#   2. A Commercial License for proprietary and corporate use.
#
# See LICENSING.md in the project root for license selection details.
# For commercial licensing: andrew@xteam.pro
"""Framework-neutral wrappers over the correctly rounded reductions.

``CompensatedSum``, ``StableSoftmax`` and ``CompensatedMatMul`` accept NumPy
arrays (or nested sequences) and Torch tensors. For both they compute the
correctly rounded binary64 result through the exact kernels; for Torch the
values go through host float64 NumPy arrays (a device round trip on GPU) and
gradients are the exact analytic ones evaluated by Torch. Up to 1.2 the
NumPy matmul and every Torch path returned the plain BLAS/Torch result; that
is no longer the case, and the price is the cost of exact dot products.
"""

from __future__ import annotations

import warnings
from typing import Any, Dict

import numpy as np

from balansis.array import exact_matmul, exact_sum
from balansis.linalg.gemm import matmul
from balansis.numpy_integration import compensated_softmax


def _torch() -> Any:
    import sys

    return sys.modules.get("torch")


_TORCH_FUNCTIONS: Dict[str, Any] = {}


def _torch_functions(torch: Any) -> Dict[str, Any]:
    """Build the autograd Functions once per process (Torch is optional)."""
    if _TORCH_FUNCTIONS:
        return _TORCH_FUNCTIONS

    def to_numpy(tensor: Any) -> np.ndarray:
        return np.asarray(tensor.detach().to("cpu", torch.float64).numpy())

    class _ExactSum(torch.autograd.Function):  # type: ignore[misc]
        @staticmethod
        def forward(ctx: Any, values: Any) -> Any:  # type: ignore[override]
            ctx.shape = values.shape
            ctx.dtype = values.dtype
            total = exact_sum(to_numpy(values))
            return torch.tensor(total, dtype=torch.float64, device=values.device)

        @staticmethod
        def backward(ctx: Any, grad: Any) -> Any:  # type: ignore[override]
            return grad.to(ctx.dtype).expand(ctx.shape)

    class _Softmax(torch.autograd.Function):  # type: ignore[misc]
        @staticmethod
        def forward(ctx: Any, logits: Any, dim: int) -> Any:  # type: ignore[override]
            probs = compensated_softmax(to_numpy(logits), axis=dim)
            out = torch.from_numpy(probs).to(device=logits.device, dtype=logits.dtype)
            ctx.save_for_backward(out)
            ctx.dim = dim
            return out

        @staticmethod
        def backward(ctx: Any, grad: Any) -> Any:  # type: ignore[override]
            (probs,) = ctx.saved_tensors
            inner = (grad * probs).sum(dim=ctx.dim, keepdim=True)
            return probs * (grad - inner), None

    class _MatMul(torch.autograd.Function):  # type: ignore[misc]
        @staticmethod
        def forward(ctx: Any, left: Any, right: Any) -> Any:  # type: ignore[override]
            product = exact_matmul(to_numpy(left), to_numpy(right))
            ctx.save_for_backward(left, right)
            dtype = torch.promote_types(left.dtype, right.dtype)
            return torch.from_numpy(np.ascontiguousarray(product)).to(
                device=left.device, dtype=dtype
            )

        @staticmethod
        def backward(ctx: Any, grad: Any) -> Any:  # type: ignore[override]
            left, right = ctx.saved_tensors
            lhs = (left.unsqueeze(0) if left.dim() == 1 else left).to(grad.dtype)
            rhs = (right.unsqueeze(1) if right.dim() == 1 else right).to(grad.dtype)
            grad2 = grad.reshape(lhs.shape[0], rhs.shape[1])
            grad_left = (grad2 @ rhs.T).reshape(left.shape).to(left.dtype)
            grad_right = (lhs.T @ grad2).reshape(right.shape).to(right.dtype)
            return grad_left, grad_right

    _TORCH_FUNCTIONS.update(sum=_ExactSum, softmax=_Softmax, matmul=_MatMul)
    return _TORCH_FUNCTIONS


class CompensatedSum:
    """Correctly rounded sum of all elements of a NumPy array or Torch tensor.

    NaN/infinity raise ValueError; a finite sum that rounds outside binary64
    raises OverflowError. Torch inputs return a 0-d float64 tensor on the input
    device whose gradient is ``ones_like(values)``. ``tolerance`` is accepted
    for backward compatibility and unused: the result is always the correctly
    rounded one.
    """

    def __init__(self, tolerance: float = 1e-12) -> None:
        self.tolerance = tolerance

    def __call__(self, values: Any) -> Any:
        torch = _torch()
        if torch is not None and isinstance(values, torch.Tensor):
            if not torch.isfinite(values).all():
                raise ValueError("CompensatedSum requires finite values")
            return _torch_functions(torch)["sum"].apply(values)
        array = np.asarray(values, dtype=np.float64).reshape(-1)
        if not np.isfinite(array).all():
            raise ValueError("CompensatedSum requires finite values")
        return exact_sum(array)


class StableSoftmax:
    """Softmax along ``dim`` with a correctly rounded denominator.

    Delegates to :func:`balansis.numpy_integration.compensated_softmax`. Torch
    tensors are evaluated in host float64 and returned in the input dtype and
    device; the backward pass is the analytic softmax Jacobian product.
    """

    def __init__(self, dim: int = -1) -> None:
        self.dim = dim

    def __call__(self, logits: Any) -> Any:
        torch = _torch()
        if torch is not None and isinstance(logits, torch.Tensor):
            return _torch_functions(torch)["softmax"].apply(logits, self.dim)
        return compensated_softmax(np.asarray(logits, dtype=np.float64), axis=self.dim)


class CompensatedMatMul:
    """Matrix product whose entries are correctly rounded exact dot products.

    Real NumPy inputs use :func:`balansis.array.exact_matmul` (NumPy matmul
    shape rules; every entry rounded once). The honest price is m*p exact dot
    products of length k instead of one BLAS GEMM. Torch 1-D/2-D tensors use
    the same kernel in host float64 and return the promoted input dtype; the
    gradients are the usual ``grad @ B.T`` and ``A.T @ grad`` evaluated by
    Torch. Batched Torch tensors (more than two dimensions) still fall back to
    ``torch.matmul`` with a DeprecationWarning. Nested lists of
    ``AbsoluteValue`` use :func:`balansis.linalg.gemm.matmul`.
    """

    def __call__(self, left: Any, right: Any) -> Any:
        torch = _torch()
        if torch is not None and isinstance(left, torch.Tensor):
            if left.dim() > 2 or right.dim() > 2:
                warnings.warn(
                    "CompensatedMatMul on batched Torch tensors delegates to "
                    "torch.matmul and is not correctly rounded; this fallback "
                    "will be removed",
                    DeprecationWarning,
                    stacklevel=2,
                )
                return torch.matmul(left, right)
            return _torch_functions(torch)["matmul"].apply(left, right)

        left_arr = np.asarray(left)
        right_arr = np.asarray(right)
        if left_arr.dtype.kind in "biuf" and right_arr.dtype.kind in "biuf":
            return exact_matmul(left_arr, right_arr)

        # AbsoluteValue inputs: the ACT matrix multiply (also correctly rounded).
        product, _ = matmul(left, right)
        return product
