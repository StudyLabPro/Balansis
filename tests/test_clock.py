from fractions import Fraction

import pytest

from balansis.clock import ClockCalibration


def test_affine_calibration_and_integer_precision():
    origin = 2**90
    clock = ClockCalibration(origin, origin + 30, -10, 10, 1, 1)
    assert clock.match(origin, 10) == (-10, 2, -1)
    assert clock.match(origin + 30, 10) == (10, 2, 1)
    assert clock.match(origin + 13, 10) == (Fraction(-4, 3), 2, 0)


def test_closed_endpoints_and_ambiguity():
    assert ClockCalibration(0, 10, 0, 10, 1, 1).match(2, 10).slot == 0
    # Two points and zero points both withhold a sample.
    assert ClockCalibration(0, 10, 0, 10, 1, 4).match(5, 10).slot is None
    assert ClockCalibration(0, 10, 0, 10, 1, 3).match(5, 10).slot is None


@pytest.mark.parametrize(
    "args",
    [(5, 5, 0, 1, 0, 0), (0, 5, 1, 0, 0, 0), (0, 5, 0, 1, -1, 0), (0, 5, 0, 1, 0, -1)],
)
def test_invalid_calibration(args):
    with pytest.raises(ValueError):
        ClockCalibration(*args)


def test_rejects_extrapolation_and_implicit_conversion():
    clock = ClockCalibration(0, 30, 0, 20, 0, 0)
    for stamp, period in ((-1, 1), (31, 1), (5, 0)):
        with pytest.raises(ValueError):
            clock.match(stamp, period)
    with pytest.raises(TypeError):
        clock.match(True, 1)
    with pytest.raises(TypeError):
        clock.match(1, 1.0)


def test_against_exhaustive_integer_grid():
    for radius in range(12):
        clock = ClockCalibration(0, 100, -27, 25, radius, 0)
        for stamp in range(101):
            truth = Fraction(52 * stamp - 2700, 100)
            slots = [i for i in range(-10, 11) if abs(5 * i - truth) <= radius]
            sample = clock.match(stamp, 5)
            assert sample.time == truth
            assert sample.slot == (slots[0] if len(slots) == 1 else None)
