# Installation and first calculations

Use Python 3.10 or newer. These commands install the source checkout containing
this document; a published package or another branch may have different APIs.
Run from the repository root:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .
balansis --version
balansis doctor
balansis add 2 -1 --json
```

On Windows PowerShell, use `.venv\Scripts\Activate.ps1` to activate the environment.
Installation resolves NumPy and Pydantic versions for the selected interpreter.
The core and Python array implementations require no compiler.

## First reduction

```python
import math
from balansis import sum_array, dot_array

value, diagnostic = sum_array([1e16, 1.0, -1e16])
assert value.to_float() == math.fsum([1e16, 1.0, -1e16]) == 1.0
assert dot_array([1e308, 1e308], [2.0, -2.0]) == 0.0
```

The sum uses Neumaier compensation. Its diagnostic is a scaled correction, not
an error estimate or a value to add to the result. The dot product exactly
accumulates products of the represented float64 inputs, then rounds once. The
two functions have different guarantees. [Contracts and alternatives](choosing-balansis.md).

## Values and ratios

```python
from balansis import AbsoluteValue, EternalRatio, Operations

left = AbsoluteValue(magnitude=6.0, direction=1)
right = AbsoluteValue.from_float(2.0)
ratio, factor = Operations.compensated_divide(left, right)
assert ratio.numerical_value() == 3.0
assert EternalRatio.from_values(-6.0, 2.0).numerical_value() == -3.0
```

Use named fields with Pydantic models. `to_float()` converts an `AbsoluteValue`;
`numerical_value()` evaluates an `EternalRatio`. `B(6)` is a short form of
`AbsoluteValue.from_float(6)`. These objects use float magnitudes; their names do
not imply extra precision or exact rational arithmetic.

## Decide how to handle division by zero

```python
from balansis import B, Operations, SingularPolicy

result, factor, event = Operations.compensated_divide_policy(
    B(2), B(0), SingularPolicy.SATURATE, saturation_limit=100.0
)
assert result.numerical_value() == 100.0
assert event.saturated
```

Here `100.0` is an application-selected limit. Use `RAISE` to reject singular
results or `PROPAGATE` to keep an explicit infinite or indeterminate state.
Saturation does not turn `0/0` into a finite number.
[Singular-state behavior](numerics.md).

## Optional components

To use C kernels, install a C11 compiler and run:

```bash
python -m pip install ./native
python -c 'from balansis.array import native_available, native_dot_available, native_gram_available; print(native_available(), native_dot_available(), native_gram_available())'
```

All three capability checks should be `True` for the kernels in this checkout.
`backend="native"` requires an available C entry point and fails if it is missing;
`backend="python"` selects the Python implementation. The default `"auto"`
selects an available C entry point and otherwise uses Python. See [kernel
requirements](native.md). The C package has its own version, independent of the
Python library.

Install only the integrations you need, for example
`python -m pip install '.[pandas,arrow]'` or `python -m pip install '.[plot]'`.
Notebooks use `.[notebook]`; PyTorch uses `.[torch]`. Optional packages have their
own interpreter and platform availability, so core support does not imply that
every extra has wheels for every platform.

[Executable examples](../examples/README.md) · [API reference](reference/index.md) ·
[Development checks](development.md)
