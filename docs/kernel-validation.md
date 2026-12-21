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
