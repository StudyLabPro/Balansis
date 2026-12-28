"""Assign a timestamp to a periodic reference grid with explicit error bounds."""

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import NamedTuple


def _tick(value: int) -> int:
    if type(value) is not int:
        raise TypeError("clock ticks must be Python integers")
    return value


class TimedSample(NamedTuple):
    time: Fraction
    radius: int
    slot: int | None


@dataclass(frozen=True)
class ClockCalibration:
    """Two bracketing beacon pairs in a common integer unit.

    Assumes an affine clock between the beacons, exact local beacon
    timestamps and at most beacon_error on each reference beacon.
    sample_error bounds timestamp jitter in reference units. The grid
    has origin zero. All bounds include equality.
    """

    local_start: int
    local_end: int
    reference_start: int
    reference_end: int
    beacon_error: int
    sample_error: int

    def __post_init__(self) -> None:
        if _tick(self.local_start) >= _tick(self.local_end):
            raise ValueError("local beacons must increase")
        if _tick(self.reference_start) >= _tick(self.reference_end):
            raise ValueError("reference beacons must increase")
        if _tick(self.beacon_error) < 0 or _tick(self.sample_error) < 0:
            raise ValueError("error limits must be nonnegative")

    @property
    def radius(self) -> int:
        """Worst-case distance from corrected time to the nominal grid point."""
        return self.beacon_error + self.sample_error

    def match(self, stamp: int, period: int) -> TimedSample:
        """Return the unique possible index, or None for zero or many."""
        if _tick(period) <= 0:
            raise ValueError("grid period must be positive")
        if not self.local_start <= _tick(stamp) <= self.local_end:
            raise ValueError("timestamp lies outside the calibration interval")
        fraction = Fraction(stamp - self.local_start, self.local_end - self.local_start)
        span = self.reference_end - self.reference_start
        time = self.reference_start + fraction * span
        # Inside the bracket the interpolation weights are nonnegative and
        # sum to one. The two beacon errors contribute at most one bound.
        low = ceil((time - self.radius) / period)
        high = floor((time + self.radius) / period)
        return TimedSample(time, self.radius, low if low == high else None)
