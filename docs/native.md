# Array functions and C kernels

`sum_array(values, backend="auto")` returns `(AbsoluteValue, diagnostic)`.
`dot_array(a, b, backend="auto")` returns a float.
`gram_pair(a, b, backend="auto")` returns `(a·a, b·b, a·b)`.

Inputs are one-dimensional real numeric arrays. Paired inputs must have equal
lengths. They are converted to contiguous native float64 buffers. Nonfinite
values raise `ValueError`; overflow raises `OverflowError`.

Conversion to float64 can round large integers or wider floating-point inputs
before a kernel runs. Exact accumulation cannot undo that conversion. Already
contiguous native float64 arrays need no input copy. The public array functions
do not accept complex arrays or arbitrary Python iterators directly.

`sum_array` uses sequential Neumaier accumulation. `dot_array` accumulates exact
products of the represented binary64 inputs and rounds once to nearest-even.
`exact_sum(values, axis=None)` does the same for sums and `exact_matmul(a, b)`
for every entry of a matrix product. `gram_pair` computes three independently
rounded entries in one input pass. Overflow of any Gram entry raises an error
for the operation.

For `sum_array`, intermediate overflow raises even if later terms would cancel;
the corrected result is not guaranteed correctly rounded. Its diagnostic is
`abs(correction) / Operations.COMPENSATION_THRESHOLD`, not a remaining error
bound. For `dot_array`, exact intermediate products may exceed float64 range;
only overflow of the final rounded result raises. These are different contracts.

The primary C kernel (v2) multiplies the 53-bit integer significands of each
pair into a 128-bit bin selected by exponent sum and sign; two bin copies take
even and odd elements. At most 2^21 products reach a bin per block of 2^22
elements, so bins stay below 2^127. After each block the used bins are folded
into positive and negative 4352-bit fixed-point accumulators, which are rounded
once at the end. Bins are thread-local and cleared by the fold. Compilers
without 128-bit integers use the v1 reference kernel, which adds every product
to the long accumulators directly; `exact_dot_v1` and `exact_sum_v1` expose it
and `EXACT_KERNEL` names the primary kernel. Python uses arbitrary-size
integers for the same contract. The sum kernel requires nearest-even
floating-point rounding with gradual underflow. The build disables fast-math
and floating-point contraction.

`auto` selects an available C entry point. `native` requires that entry point;
`python` selects the reference implementation. Kernel capabilities are reported
by `native_available`, `native_dot_available` and `native_gram_available` in
`balansis.array`.

```python
from balansis import dot_array

assert dot_array([1e308, 1e308], [2., -2.], backend="python") == 0.0
```

The low-level `_balansis_kernels` interface accepts contiguous native float64
buffers, including read-only and unaligned buffers. Calls on 2048 or more
elements release the GIL; the buffers stay exported, so they cannot be freed or
resized, but a concurrent writer makes the result unspecified. Kernels index
only by position and exponent, so such a race cannot cause out-of-bounds
access. C source: [native/src](../native/src). Build: `python -m pip install ./native`.
