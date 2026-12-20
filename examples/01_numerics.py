"""Compare numerical contracts, then choose a policy for division by zero."""

import math
import platform
from fractions import Fraction

import numpy as np

from balansis import B, Operations, SingularPolicy, dot_array, sum_array

# A left-to-right loop is deliberately different from Python's builtin sum.
# Python 3.12 improved sum(float_values), so it also returns 1.0 here.
values = [1e16, 1.0, -1e16]
left_fold = 0.0
for value in values:
    left_fold += value
compensated_sum, diagnostic = sum_array(values)
assert left_fold == 0.0
assert math.fsum(values) == compensated_sum.to_float() == 1.0
print(f"Python {platform.python_version()}, NumPy {np.__version__}")
print("sum: left fold / builtin / math.fsum / NumPy / Balansis")
print(
    left_fold,
    sum(values),
    math.fsum(values),
    np.sum(values),
    compensated_sum.to_float(),
)

# dot_array sums the exact products of the represented float64 inputs before
# rounding once. fsum cannot recover bits already lost in x * y.
epsilon = 2.0**-27
left = [1.0 + epsilon, -1.0]
right = [1.0 - epsilon, 1.0]
reference = float(
    sum((Fraction(x) * Fraction(y) for x, y in zip(left, right)), Fraction())
)
rounded_products = math.fsum(x * y for x, y in zip(left, right))
exact_product_dot = dot_array(left, right)
assert reference == exact_product_dot == -(2.0**-54)
assert rounded_products == 0.0
print("dot: fsum(rounded products) / NumPy / Balansis / exact-input reference")
print(rounded_products, np.dot(left, right), exact_product_dot, reference)
if hasattr(math, "sumprod"):
    # sumprod (Python 3.12+) uses extended precision; it also gets this case right.
    print("math.sumprod:", math.sumprod(left, right))
print("This input demonstrates a rounding contract, not a universal speed advantage.")

# Saturation is an explicit application policy, not a mathematical value for 2/0.
result, factor, event = Operations.compensated_divide_policy(
    B(2), B(0), SingularPolicy.SATURATE, saturation_limit=100.0
)
assert result.numerical_value() == 100.0
assert event.saturated
print("2/0 with explicit saturation policy:", result.numerical_value())
print("Saturation recorded:", event.saturated)
