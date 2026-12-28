"""Consume a finite prefix of paired positive and negative harmonic streams."""

from itertools import islice
from balansis import EternalSet, harmonic_generator, global_compensate

positive = EternalSet(harmonic_generator(1), is_infinite=True)
negative = EternalSet(harmonic_generator(-1), is_infinite=True)
prefix = list(islice(global_compensate(positive, negative), 10))
assert len(prefix) == 10
assert all(v.is_absolute() for v in prefix)
print("First 10 paired sums:", [v.to_float() for v in prefix])
print(
    "Pairwise cancellation does not assign a sum to either divergent harmonic series."
)
