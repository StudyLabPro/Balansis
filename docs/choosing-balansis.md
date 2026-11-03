# Choosing Balansis

Balansis is useful when a calculation needs a specific reduction contract or an
explicit singular-state policy. Start by identifying that requirement. A small
rounding error in an example is not enough to justify replacing your numerical
stack.

## Choose the operation, not just the wrapper

| Requirement | Starting point | What Balansis adds |
| --- | --- | --- |
| Accurate sum of ordinary floats | `math.fsum` | `sum_array` exposes Neumaier accumulation, a correction diagnostic and optional C execution over float64 buffers. It does not promise greater accuracy than `fsum`. |
| Dot product on Python 3.12+ | `math.sumprod` | `dot_array` exactly accumulates finite binary64 products and rounds once, even when individual exact products exceed binary64 range. |
| Fast dense arrays and matrices | NumPy/BLAS | Exact dot/Gram primitives and policy-aware factorizations for workloads that need their contracts. Compare complete workloads before choosing for performance. |
| Decimal accounting | `Decimal`, constructed from decimal strings | `Ledger` preserves decimal entries through `decimal_balance`; converting its balance to `AbsoluteValue` loses that decimal representation. |
| Exact rational arithmetic | `Fraction` | `EternalRatio` models signed ratios using float magnitudes; it is not an arbitrary-precision rational replacement. |
| Application-specific response to division by zero | An explicit application policy | Named singular states, `raise`/`propagate`/`saturate` choices and structured events. |

The package's historical ACT (Absolute Compensation Theory) terminology covers
the signed-magnitude and singular arithmetic model. Numerical kernels have their
own contracts. Neumaier summation is an established numerical algorithm; the
existence of an ACT model does not make every operation exact or every algorithm
faster.

## Why old summation examples changed

Python changed float `sum` in 3.12 and added a related complex specialization in
3.14. A hand-written `total += value` loop remains a sequential floating-point
baseline, but must not be labelled as the behavior of every Python `sum`.
[Python's version notes](https://docs.python.org/3.14/library/functions.html#sum).

```python
import math
import sys
from balansis import sum_array

values = [1e16, 1.0, -1e16]
sequential = 0.0
for value in values:
    sequential += value

result, diagnostic = sum_array(values)
assert sequential == 0.0
assert math.fsum(values) == result.to_float() == 1.0
print(sys.version)
print("Sequential loop:", sequential)
print("Built-in sum on this interpreter:", sum(values))
print("Balansis:", result.to_float())
```

This example demonstrates a benefit over sequential addition. It establishes no
accuracy advantage over `math.fsum` or the improved built-in sum.

## Product rounding is a separate issue

`math.fsum(x * y for ...)` receives products that Python has already rounded.
`math.sumprod`, added in 3.12, computes float products and sums with extended
precision. The documented `sumprod` contract is not an exact accumulator for all
finite binary64 inputs. [Python math documentation](https://docs.python.org/3.14/library/math.html#math.sumprod).

```python
import math
from fractions import Fraction
from balansis import dot_array

a = [1.0 + 2.0**-27, -1.0]
b = [1.0 - 2.0**-27, 1.0]
reference = sum(
    (Fraction.from_float(x) * Fraction.from_float(y) for x, y in zip(a, b)),
    Fraction(0),
)
assert reference == -Fraction(1, 2**54)
assert math.fsum(x * y for x, y in zip(a, b)) == 0.0
assert dot_array(a, b) == float(reference)
if hasattr(math, "sumprod"):
    print("math.sumprod on this interpreter:", math.sumprod(a, b))

assert dot_array([1e308, 1e308], [2.0, -2.0]) == 0.0
```

The first example also succeeds with `math.sumprod` on typical builds. The
second illustrates Balansis's explicit handling of out-of-range intermediate
products; only the final rounded dot result must be finite. Check your actual
Python build when comparing alternatives, including their behavior on overflow.

## Where precision still ends

`B(2**53 + 1)` first converts to float, and float64 array conversion can also
round large integers or wider floating-point values. No later compensation
recovers the lost unit. Decimal input spelling is not an exact decimal contract
once converted to binary64.

`sum_array` returns an already corrected `AbsoluteValue` and a nonnegative
diagnostic, `abs(correction) / COMPENSATION_THRESHOLD`. The diagnostic is not a
bound on the remaining error. Neumaier summation can still round, lose information
and overflow during accumulation. It is not the same contract as exact dot
accumulation.

`AbsoluteValue` arithmetic and `EternalRatio` use float magnitudes. Some
`Operations.compensated_*` methods deliberately clamp small results or saturate
large ones. Those policies change the numerical result; they are not extra
precision. Read the [operation-specific rules](numerics.md) before using them.

The [Lean model](formal.md) concerns mathematical semantics. It does not certify
floating-point rounding, the native kernel, a whole matrix decomposition or an
application using the library.

For a decision based on speed, use the [benchmark procedure](benchmarks.md),
record Python/NumPy/backend versions and compare accuracy as well as elapsed time.
