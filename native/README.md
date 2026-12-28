# Balansis C kernels

`balansis-kernels` 0.4.0 provides optional CPython C11 kernels for Balansis:
Neumaier summation, exact binary64 sums and dot products and fused Gram
entries.

The exact sum and dot kernels (v2) multiply 53-bit significands into 128-bit
bins keyed by exponent and sign and fold the bins into a 4352-bit fixed-point
accumulator every 2^22 elements; the result is rounded once to nearest-even.
Compilers without 128-bit integers use the v1 reference kernel, which updates
the long accumulator once per element; `exact_dot_v1` and `exact_sum_v1`
expose it for differential tests. `EXACT_KERNEL` names the primary kernel.
Calls on 2048 or more elements run without the GIL.

From this directory, run `python -m pip install .`. From the Balansis repository
root, run `python -m pip install ./native`. The extension module is named
`_balansis_kernels`; its backward-compatible API version is 1.

The public Python entry points are `sum_array`, `dot_array` and `gram_pair` in
`balansis.array`. They select installed C kernels automatically. For example,
`gram_pair([1., 2.], [3., 4.], backend="native")` returns `(5., 25., 11.)`.

C entry points accept one-dimensional contiguous native float64 buffers.
The compiler must support C11 and IEEE-754 binary64. Strict floating-point flags
are applied by `setup.py`. Source files and sanitizer harnesses ship in the sdist.
`tests/test_exact_dot_v2.c [cases] [seed]` compares the primary kernels with the
v1 reference bit for bit.

AGPL-3.0-only or separate commercial license; see the included licensing files.
