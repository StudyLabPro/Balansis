# Values and arithmetic

`AbsoluteValue` stores a finite nonnegative magnitude and a direction of `-1` or
`1`. Its numeric value is their product. Instances are immutable. Addition and
subtraction compare magnitudes for opposing signs; exact cancellation returns
positive zero. Scalar multiplication and division return `AbsoluteValue`.
`exp`, `log`, `sin`, `cos` and `tan` evaluate the signed numeric argument.

The magnitude is a Python float. Construction from a large integer can lose
precision, and wrapping a previously rounded result cannot recover it. Scalar
arithmetic is not an exact or arbitrary-precision alternative to Python's
numeric types. `B(value)` is a convenience constructor for `AbsoluteValue`.

`EternalRatio` stores an `AbsoluteValue` numerator and a nonzero denominator.
`value()` returns the magnitude ratio, `signed_value()` returns its sign, and
`numerical_value()` returns the signed quotient. Integer powers preserve the
sign according to parity, including negative exponents. Fractional powers of a
negative value raise `ValueError`.

`Absolute` names the canonical zero; `Eternity` names the unit ratio. These names
do not mean that finite scalar values contain mathematical infinities.
`ExtendedRatio` supplies the explicit infinite and indeterminate states.

## Evidence for two alternatives

`evidence_balance(positive, negative)` accepts two nonnegative integer
counts. It returns a dictionary with the original counts, their exact
`total`, a signed `balance` in [−1, 1] and a `status`. An empty sample
has no defined quotient. Equal, nonzero support gives a genuine zero.

```python
from balansis import evidence_balance

assert evidence_balance(0, 0)["balance"] is None
assert evidence_balance(2, 2)["status"] == "balanced"
assert evidence_balance(1, 3)["balance"] == -0.5

n = 2**53
assert float(n + 1) == float(n)
assert evidence_balance(n + 1, n)["balance"] > 0
```

Only the final division `(positive - negative) / total` rounds to binary64.
Use `status` to determine the direction of support. It remains `positive`
or `negative` even when an extremely small quotient rounds to zero. The
other statuses are `empty` and `balanced`. Booleans and non-integers raise
`TypeError`. Negative counts raise `ValueError`.

In a memory experiment, count how many candidate patterns predict each
value of an unknown cell. Among equally weighted candidates, a balanced
split minimises the largest group that can remain after a reliable answer.
An empty sample offers no such choice. The quotient describes the candidate
bank alone and gives no estimate of the reliability of a human answer.

## Bounded sums of sensor readings

`bounded_sum` works on a one-dimensional array, with an explicit NaN for
each missing reading. The caller must supply valid finite lower and upper
limits on each true value, plus a nonnegative bound on each reporting
error. For example, when rounding to the nearest multiple of 0.25 the
absolute rounding error is at most 0.125.

```python
from math import nan
from balansis import bounded_sum

s = bounded_sum([2.0, nan], minimum=1.0, maximum=3.0, absolute_error=0.125)
assert s.observed_sum == 2.0 and s.missing == 1
assert (s.lower, s.upper) == (2.875, 5.125)
assert s.exceeds(2.5) is True
assert s.exceeds(4.0) is None
assert s.exceeds(5.125) is False
```

For every received x the interval is the intersection of [x−error,x+error]
with the sensor limits. A missing sample uses the full range. Under these
independent constraints both extreme sums are attainable by selecting
every lower or every upper endpoint. Integer arithmetic in units of
2⁻¹⁰⁷⁴ keeps all operations exact on the represented binary64 inputs.
Each extreme rounds once outwards. The observed sum rounds to nearest
with ties to even. It omits missing values and can lie outside the
interval. Conversion to binary64 may lose information before computation.
Inconsistent intervals and infinite inputs raise ValueError. An output
outside finite binary64 range raises OverflowError.

A strict threshold decision is certified only if the entire enclosure
is above the threshold or entirely at or below it. An inconclusive
result may reflect the width of one binary64 step. Incorrect sensor
limits or an underestimated reporting error invalidate the guarantee.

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

## Sign before rounding

Use `balansis.sum_sign([x, -y, -r])` to compare the exact difference of the
represented inputs with a threshold, or `balansis.dot_sign(x, y)` to decide
the sign of a dot product. Each returns an integer in {-1, 0, 1}. Inputs
are finite real vectors converted to binary64 first. An exact zero gives
zero. Even products smaller than the least subnormal and magnitudes beyond
DBL_MAX retain their signs. Rounding inputs before the call is irreversible.

The companion proof in `formal/BalansisFormal/Decision.lean` concerns a
different, discrete predicate. For every pair of binary templates discard
their equal coordinates, count differing positions h and visible votes c
for the candidate. It wins strictly under every completion and at most e
visible flips iff c > floor(h / 2) + e. A hidden position may independently
take either value. The Lean model proves the worst case is attainable and
relates the count to Boolean masks. It does not establish machine-code
correctness, membership of an unknown object in a bank, or statistical
independence of the observations.

## Clock calibration for a sensor grid

`ClockCalibration` uses two bracketing beacons and accepts Python integer
timestamps. Local and reference timestamps, jitter limits and the grid
period must use the same unit. The grid starts at reference time zero.
Local beacon stamps must be exact and the local clock must be affine in
reference time. Each reference beacon can be wrong by at most
`beacon_error`. The channel adds bounded timestamp jitter
`sample_error` in reference units. Both errors are absolute.

```python
from balansis.clock import ClockCalibration

clock = ClockCalibration(100, 200, 0, 100, beacon_error=1, sample_error=2)
assert clock.match(122, period=10).slot == 2
assert clock.match(125, period=10).slot is None
```

At an interior stamp, linear interpolation uses two nonnegative weights
whose sum is one. The weighted beacon error therefore cannot exceed
`beacon_error`. The reported radius adds the channel jitter bound.
Exact fractions preserve both ends of this closed interval. Only one
compatible index permits assignment. Zero or several possible indices
give no match. The caller must check valid index range, drop duplicates
and ensure the device has actually sampled on this grid. Extrapolation
raises ValueError. Clock jumps and unbounded drift invalidate the model.
