# Binary64 experiment protocol

## Decision rule before measurement

Test an optional vector filter for sums and dot products with a full integer
reduction of the original buffers whenever the filter cannot certify rounding.
Keep the default exact contract, including signed zero on negative underflow.
One status mismatch, one bit mismatch or one incorrectly accepted filter
candidate rejects the implementation. A zero mismatch count is evidence on
this population only. It does not prove the C implementation correct.

Use 10,000,000 seeded vectors (seed 20261221). The existing seven adversarial
families in native/tests/test_exact_dot_v2.c cover the full binary64 range,
cancellation, subnormal products, near ties, intermediate overflow, repeated
exponents and sums. Add an eighth ordinary family with longer vectors to
exercise the filter. Count each vector once. Compare against both v1 and
independent MPFR multiplication and accumulation at 4352 bits, aborting on
any intermediate rounding. Convert only the final result to binary64 with
MPFR_RNDN. Compare nonfinite input and overflow statuses separately. Include
fixed unaligned, empty, tie, special-value, scratch reset and block-boundary
checks outside the random count.

For throughput, use one thread, cyclically rotate method order over nine
rounds for each size and distribution, retain raw nanoseconds, minimum and
median. Compare against the previous binned implementation, v1, NumPy and
xsum on TwoProduct terms in the safe exponent range. Record eligibility,
disagreements and CPU environment. A speed win over v1 alone cannot establish
a lead over other libraries. Report 1,024, 16,384, 100,000 and 1,000,000
elements on independent normal, cancelling and quantised samples. A shared
virtual CPU run qualifies only as a pilot. The broader comparison across
dedicated machines, lengths through 10 million, condition numbers through
10^30 and additional implementations remains open.

## Pilot 1 — integer baseline, 2026-12-21

Protocol commit `5867d1287c174cf2f2087dc302d07b08326db7d7`. Scope for
this first measurement is v2 without the proposed floating-point filter.
This does not discharge the filter validation obligation. Repeat the entire
oracle after changing the reduction or adding a fast path.

Build on a Linux machine with a C11 compiler, MPFR and GMP development files.
Leave assertions enabled. The generator now specifies the order of random
draws, so older seven-family streams are not interchangeable with this one.

```sh
cc -std=c11 -O3 -fno-fast-math -ffp-contract=off -Wall -Wextra -Werror \
  -DBALANSIS_TEST_MPFR -Inative/src native/tests/test_exact_dot_v2.c \
  native/src/exact_dot.c native/src/exact_dot_v2.c -lmpfr -lgmp -lm -o verify
./verify 10000000 20261221
```

The first 80,000 cases are also checked with address and undefined behavior
sanitizers (replace -O3 by -O1 -fsanitize=address,undefined
-fno-sanitize-recover=all). Fixed storage and boundary tests are additional
checks. The standalone harness without BALANSIS_TEST_MPFR is a v1 differential
test only. Nonfinite input is an input status. Overflow means the final rounded
magnitude is infinite despite every input being finite. For finite outcomes,
compare the memory representation of the double, including negative underflow
to zero. An exact zero is always positive. The MPFR branch uses an exact
106-bit multiplication and a 4352-bit sum. Inexact intermediate operations
terminate the run.

[Oracle output](../benchmarks/results/exact-pilot/mpfr.json) for the 10 million
seeded cases, 1.25 million per family, had 8,578,341 finite outputs, 750,455
nonfinite input statuses and 671,204 overflow statuses. Neither v1 nor MPFR
disagreed with the primary kernel. [Sanitizer subset](../benchmarks/results/exact-pilot/sanitized.json)
is not an extra independent sample.

### Single-threaded speed pilot

Use CPython 3.11 and a matching C compiler on Linux. Choose a permitted CPU
index on the target host. Record it with virtualization and contention notes.

```sh
python -m pip install . ./native 'numpy==1.26.4' 'xsum==2.0.0'
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  taskset -c 4 python benchmarks/dot_pilot.py > timing.json
```

The [first run](../benchmarks/results/exact-pilot/performance.json) and
[repeat](../benchmarks/results/exact-pilot/repeat.json) used a shared VMware
guest, Intel Xeon Gold 6458Q, vCPU 4. They used identical input bytes and
returned identical values. Across the two runs the ratio of median elapsed
time for v1 to v2 ranged from 2.10 to 6.57. The ratio for xsum on TwoProduct
terms to v2 was 1.61 to 2.78. These ratios describe this Python interface,
including two-product preparation, scratch traffic and wrapper overhead.
The comparator reuses a preallocated buffer. A fused xsum implementation
may differ. Quantized inputs fit exactly in the tested range. NumPy was faster
in all twelve cells but differed in its last bits or more in eight, including
all four cancellation cases. The 2.5x NumPy goal was not achieved in this
pilot. Independent physical-machine replication is outstanding.

### Integer invariants

Run `lake build` and `lake env lean FormalAudit.lean` from `formal/`.
[ExactBins](../formal/BalansisFormal/ExactBins.lean) bounds the per-lane
number of terms, significand products, per-bin sums and total limb capacity,
and proves the exact folding identity in natural numbers. The model starts
with decoded mantissas and shifts, and assumes correct assignment to lanes.
It does not verify the C decoder, memory handling or rounding procedure.
