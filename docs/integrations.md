# Integrations

## NumPy

`to_numpy` and `from_numpy` convert between values and a structured array with
`magnitude: float64` and `direction: int8` fields. Object ufuncs dispatch scalar
operations.

Every `compensated_*` function in `balansis.numpy_integration` is correctly
rounded or, for softmax, never worse than the naive formula in its error bound:

- `compensated_array_add`, `compensated_array_multiply` and
  `compensated_outer_product` are the IEEE-754 operations, which are already
  correctly rounded; no correction term or log-space path is applied.
- `compensated_sum`, `compensated_sum_c` and `compensated_axis_sum(values,
  axis=-1)` return exact sums rounded once; `compensated_dot_product` and
  `compensated_matmul` return exact dot products rounded once per entry. The
  `_c` variants and `compensated_matmul` also return the diagnostic distance to
  the naive NumPy result.
- `compensated_softmax(logits, axis=-1)` normalises each lane separately with a
  correctly rounded denominator.

Nonfinite lanes follow NumPy propagation; a finite exact result that rounds
outside binary64 raises `OverflowError`. The array primitives are
`balansis.array.exact_sum(values, axis=None)` and `exact_matmul(a, b)`.

`CompensatedSum`, `StableSoftmax(dim=-1)` and `CompensatedMatMul` accept NumPy
arrays and tensors and compute the same correctly rounded results; tensors are
evaluated in host float64, keep their autograd graph and use analytic
gradients. Batched (more than 2-D) tensors in `CompensatedMatMul` still fall
back to `torch.matmul` with a `DeprecationWarning`. Value matrices go to
`balansis.linalg.matmul`, whose entries are exact dot products rounded once.

## Pandas and Arrow

Install `.[pandas,arrow]`. `AbsoluteArray._from_sequence` constructs the Pandas
extension array; `AbsoluteValueDtype` registers the `absolute` dtype. Slices,
concatenation, missing values and `take` follow the extension-array interface.
`to_numpy(dtype=float)` converts values and missing entries to floats.

Arrow conversions are `to_record_batch`, `to_table` and `from_table` in
`balansis.arrow_integration`. Columns are named `magnitude` and `direction`.

## PyTorch optimizers

Install `.[torch]`. `EternalOptimizer` normalizes each parameter's update by its
gradient norm and supports momentum and weight decay. `EternalTorchOptimizer`
provides the `torch.optim.Optimizer` interface. `AdaptiveEternalOptimizer` uses
bias-corrected first and second moments, per-parameter gradient clipping, warmup
and optional cosine decay. Singular scale events are exposed on the optimizer.

## Plotting

Install `.[plot,pandas]`. `PlotUtils` supports Matplotlib and Plotly backends,
value and ratio plots, compensation records and sequence animation.
`export_plot_data` writes typed records as JSON, CSV or Excel. Excel export uses
an installed Pandas Excel writer.

## Batch and allocation helpers

`batch_add` requires equally sized lists, `batch_mul_scalar` applies a scalar,
and `batch_to_float` returns a NumPy array. `AbsoluteArena` reuses immutable
values keyed by magnitude and direction. `balansis.native.add_absolute` selects
the optional Rust scalar extension when available.

[API signatures](reference/index.md).
