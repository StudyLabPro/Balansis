# Values and arithmetic

`AbsoluteValue` stores a finite nonnegative magnitude and a direction of `-1` or
`1`. Its numeric value is their product. Instances are immutable. Addition and
subtraction compare magnitudes for opposing signs; exact cancellation returns
positive zero. Scalar multiplication and division return `AbsoluteValue`.
`exp`, `log`, `sin`, `cos` and `tan` evaluate the signed numeric argument.

`EternalRatio` stores an `AbsoluteValue` numerator and a nonzero denominator.
`value()` returns the magnitude ratio, `signed_value()` returns its sign, and
`numerical_value()` returns the signed quotient. Integer powers preserve the
sign according to parity, including negative exponents. Fractional powers of a
negative value raise `ValueError`.

## Directed pairwise differences

`pairwise_differences(values)` returns two square float64 matrices. At row
`i` and column `j`, the rounded difference and its signed residual together
represent the exact difference `values[j] - values[i]` after input conversion
to binary64. Both matrices are antisymmetric and use quadratic space.

```python
from balansis import pairwise_differences

delta, residual = pairwise_differences([-2.0**-54, 1.0])
assert delta[0, 1] == 1.0
assert residual[0, 1] == 2.0**-54
```

The positive residual puts the exact difference just above 1. Adding the
two floats back together in binary64 loses this distinction. A common shift
preserves the differences when the shifted inputs remain exactly representable.
The transform cannot recover information lost before subtraction.

## Compensation operations

`Operations.sequence_sum` applies Neumaier accumulation and returns a value
plus the absolute correction divided by `COMPENSATION_THRESHOLD`. `sum_array`
provides the array entry point for this calculation. `use_compensation=False`
selects sequential ordinary addition.

`Operations.compensated_add`, `compensated_multiply`, `compensated_power` and
`compensated_exp` return the binary64 result of the operation on the
represented operands: tiny results are kept and a result that overflows
binary64 raises `OverflowError`. A negative base with a non-integer exponent
raises `ValueError`. The second return value is a diagnostic; it never changes
the value. `range_policy=RangePolicy.LEGACY` restores the pre-1.3 rules on
request: nonzero results below `1e-15` become zero and results above `1e100`
saturate there. `compensated_divide` constructs a ratio and rejects a zero
denominator.

`Compensator` detects stability, balance, overflow and singularity needs and
records them in a bounded history, but by default computes on the original
operands: `1 + (-(1 - 1e-13))` is `1.000310945187266e-13` and `1e200 + 1e200`
is `2e200`. Division by zero raises `ValueError` after the singularity is
recorded. `CompensationStrategy(range_policy="legacy")` restores the old
operand rewrites (averaging of near-opposite operands, flushing below
`stability_threshold`, clamping at `overflow_threshold`, substituting a zero
denominator, dropping zero results in `compensate_array`).
`get_compensation_summary()` and `get_singular_telemetry()` expose records. The
record timestamp is the operation counter.

## Singular states

`ExtendedRatio` has `finite`, `infinite` and `indeterminate` states. Direct
construction through `from_division` maps nonzero/zero to signed infinity and
zero/zero to indeterminate. Opposing infinities add to indeterminate; zero times
infinity is indeterminate. Inversion of infinity returns zero. The ratio-division
operator maps division by a finite zero ratio to indeterminate.

```python
from balansis import B, Operations, SingularPolicy

result, factor, event = Operations.compensated_divide_policy(
    B(2), B(0), SingularPolicy.SATURATE, saturation_limit=100.0
)
assert result.numerical_value() == 100.0
assert event.saturated
```

`raise` rejects a singular result, `propagate` preserves its state, and `saturate`
replaces infinity with a finite signed limit. An indeterminate result remains
indeterminate under saturation. [Definitions](../balansis/core/eternity.py).
