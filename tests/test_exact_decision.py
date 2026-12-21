"""Reference comparison uses rational inputs and no intermediate floats."""

from fractions import Fraction
from random import Random
from sys import float_info

import numpy as np
import pytest

from balansis import dot_sign, sum_sign
from balansis import array as ba


def available():
    result = ["auto", "python"]
    if hasattr(ba._kernels, "sum_sign") and hasattr(ba._kernels, "dot_sign"):
        result.append("native")
    return result


@pytest.mark.parametrize("backend", available())
def test_pre_rounding_and_empty(backend):
    big, tiny = float_info.max, float.fromhex("0x1p-1074")
    for sign in (1, -1):
        assert sum_sign([sign * big] * 3, backend=backend) == sign
        assert sum_sign([1, sign * tiny, -1], backend=backend) == sign
        assert dot_sign([tiny], [sign * tiny], backend=backend) == sign
        assert dot_sign([big, big], [sign * big, big * sign], backend=backend) == sign
        assert (
            dot_sign([big, tiny, big], [big, sign * tiny, -big], backend=backend)
            == sign
        )
    assert dot_sign([big, big], [big, -big], backend=backend) == 0
    assert sum_sign([], backend=backend) == dot_sign([], [], backend=backend) == 0
    assert sum_sign([-0.0], backend=backend) == 0
    assert sum_sign(np.array([1.0, 3.0, -1.0])[::2], backend=backend) == 0


@pytest.mark.parametrize("backend", available())
def test_rational_oracle(backend):
    rng = Random(31509)
    for _ in range(120):
        values = [
            float.fromhex(
                f"{rng.choice(['-', ''])}0x1.{rng.getrandbits(52):013x}p{rng.randint(-1074, 1023)}"
            )
            for _ in range(24)
        ]
        a, b = values[::2], values[1::2]
        s = sum(map(Fraction, a))
        d = sum(Fraction(x) * Fraction(y) for x, y in zip(a, b))
        assert sum_sign(a, backend=backend) == (s > 0) - (s < 0)
        assert dot_sign(a, b, backend=backend) == (d > 0) - (d < 0)


@pytest.mark.parametrize("backend", available())
def test_nonfinite_and_inputs(backend):
    for bad in [float("nan"), float("inf"), -float("inf")]:
        with pytest.raises(ValueError):
            sum_sign([bad], backend=backend)
        with pytest.raises(ValueError):
            dot_sign([0], [bad], backend=backend)
    with pytest.raises(ValueError):
        sum_sign([[1]], backend=backend)
    with pytest.raises(ValueError):
        dot_sign([1], [], backend=backend)
    with pytest.raises(TypeError):
        sum_sign(["1"], backend=backend)
