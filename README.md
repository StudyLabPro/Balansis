# Balansis

**Controlled floating-point reductions and explicit handling of singular arithmetic.**

[Кратко по-русски](README.ru.md) · [Getting started](docs/getting-started.md) ·
[Choosing the right tool](docs/choosing-balansis.md) · [API reference](docs/reference/index.md)

Balansis is a Python numerical library for developers who need to know what
happens when large terms cancel, products overflow before cancellation, or a
denominator becomes zero. It provides two separately usable capabilities:

- **Numerical kernels:** compensated summation, exact accumulation of finite
  binary64 dot products, and fused Gram entries. A dot product rounds only once,
  after adding the exact products of the represented inputs.
- **Arithmetic models and policies:** signed-magnitude values and explicit
  finite, infinite and indeterminate states. Callers can reject, propagate or
  saturate singular results and inspect the resulting event.

Use the kernels to check cancellation-sensitive reductions in scientific code,
or the policies when an application needs a deliberate response to a singular
operation. Wrapping a number in `B(...)` alone does not increase its precision.

## A concrete benefit

Rounding each product before summation can erase a residual that even an
accurate summation algorithm cannot recover:

```python
import math
from balansis import dot_array

left = [1.0 + 2.0**-27, -1.0]
right = [1.0 - 2.0**-27, 1.0]

assert math.fsum(x * y for x, y in zip(left, right)) == 0.0
assert dot_array(left, right) == -2.0**-54

# Exact products can also exceed float64 range and then cancel.
assert dot_array([1e308, 1e308], [2.0, -2.0]) == 0.0
```

Here the inputs are already representable as floats. `dot_array` preserves
their exact product contributions until the final rounding. It cannot recover
information lost while constructing or converting the inputs.

Python 3.12+ also offers `math.sumprod`, which computes products and sums with
extended precision and handles the first example correctly on typical builds.
Balansis exposes a different contract: exact accumulation of finite binary64
products, including products that overflow binary64 before cancellation.
[Compare the contracts and reproduce the examples](docs/choosing-balansis.md).

## Install from source

These instructions describe the **1.2.0 source checkout** containing this README;
they do not assume that a published package or another branch has the same API.
From that checkout's root, with Python 3.10 or newer:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .
balansis doctor
```

On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell.
The package uses NumPy and Pydantic. The Python implementations work without a
compiler. Compatibility checks cover CPython 3.10–3.15 and NumPy 1.x/2.x as
supported by each interpreter. To build the optional CPython C11 kernels, install a C compiler and run
`python -m pip install ./native`. Array functions select available C kernels
automatically; `backend="python"` selects Python and `backend="native"` requires C.

## A sum and an explicit singular policy

```python
from balansis import B, Operations, SingularPolicy, sum_array

value, diagnostic = sum_array([1e16, 1.0, -1e16])
assert value.to_float() == 1.0

result, factor, event = Operations.compensated_divide_policy(
    B(2), B(0), SingularPolicy.SATURATE, saturation_limit=100.0
)
assert result.numerical_value() == 100.0
assert event.saturated
```

The saturation limit is an application decision, not a mathematical value for
division by zero. The summation diagnostic reports a scaled correction; it is
neither an error bound nor additional precision to add to the returned value.

## When to choose something else

For an ordinary accurate float sum, start with `math.fsum`. Python's built-in
`sum` also improved float summation in 3.12, so old demonstrations of
`sum([1e16, 1.0, -1e16]) == 0.0` are not portable to newer Python versions.
See the official [sum](https://docs.python.org/3.14/library/functions.html#sum)
and [math](https://docs.python.org/3.14/library/math.html#math.sumprod) documentation.

Use NumPy/BLAS for routine high-throughput array and matrix calculations; measure
Balansis on your actual workload before choosing it for speed. Use `Decimal`
for decimal accounting and `Fraction` for exact rational arithmetic. Balansis
scalar magnitudes and kernel outputs are floats, not arbitrary-precision values.

Compensated summation is not guaranteed correctly rounded. Exact dot products do
not make an entire matrix factorization exact. Lean proofs describe mathematical
models; they do not prove the Python or C implementations correct. The
[numerical contracts](docs/numerics.md), [kernel limits](docs/native.md) and
[formal scope](docs/formal.md) make those boundaries explicit.

Matrix factorizations, finite algebra, streams, a decimal ledger and optional
integrations are documented in the [documentation index](docs/index.md).
[Runnable examples](examples/README.md) · [Benchmarks](docs/benchmarks.md) ·
[Changelog](CHANGELOG.md) · [Release](docs/release.md) · [Contributing](CONTRIBUTING.md)

## License

Code is available under AGPL-3.0-only or a separate commercial license.
See [LICENSE](LICENSE), [LICENSING.md](LICENSING.md) and
[COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md).
