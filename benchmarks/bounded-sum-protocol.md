# Sensor sums with bounded reporting error and loss

Internal design recorded before scoring. Stage two of the Balansis
roadmap tests set containment under declared limits. There is no
probability model for the loss process. Earlier Genesis totals are
already known. Nothing here estimates partner performance.

## Contract

For a sensor range [a,b], all finite, let a recorded signal x have
a uniform absolute error limit e >= 0. Its feasible true values are
[max(a,x-e), min(b,x+e)]. A missing reading may lie anywhere in [a,b].
Impossible observations invalidate the calculation. Compute the sum of
received readings once rounded to binary64, the number missing, and
the narrowest outward binary64 enclosure of the sum under these box
constraints. All input values and parameters are binary64. No correlation
assumption, imputation, or threshold tuning is allowed.

Use sums of integers on the binary64 lattice in production. Independently
evaluate all feasible endpoints and the original unmasked sum with exact
rational arithmetic. Require that the reported lower and upper endpoints
enclose both exact extrema and the unmasked sum. A step inward from either
finite endpoint must exclude a feasible extremum. Also require the observed
sum and missing count to agree and the output to survive reversal of
the array. Any failure invalidates the check.

## Two fixed sources

Primary workload: ANU Genesis-1 visibility-v1, report
`experiments/genesis-1/visibility-report.json` at
`fb380a9a2e5c8c1967e033736556f1a1a3a0ed76`, digest recorded in
[the prior audit](results/genesis-costs-20261222.json). Use every run and
both cumulative counters (completions and messages). Difference the
counters at successive 25-tick boundaries, starting at zero. Treat each
increment divided by 25 as an exact rate. Each run produces two 24-value
records. The receiver accepts rates from 0 to 32 per tick and reports to
the nearest multiple of 1/64 with ties to even. Use a threshold of 1.9
times the record length for completions and 2 times for messages. Round
the thresholds once to binary64. Fail if a declared limit is violated.

Secondary workload if available: the 62 CTTC DWM1001 captures from
[Ana Moragrega, Zenodo v2](https://doi.org/10.5281/zenodo.5996710),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), pinned by UWT
`papers/notes/uwb/SHA256SUMS` at
`df1775dbece83fe735f514a37e4b8ca1d774e6e3`. Use the UWT reader and
all valid ranges, maintaining file and radio boundaries and input order.
Each file-radio pair is one record. The target here is the sum of
recorded binary64 metre values before additional quantization. Limit the
simulated receiver to [0,64] metres and quantize to the nearest multiple
of 1/16 metre with ties to even. Check a threshold of 5 times the length.
Abort on any limit violation, missing archive or excluded reading. No
surveyed coordinates or partner data enter the test. Any secondary
finding applies to the received ranges, without a claim about true
physical distances or the device's actual error distribution.

## Missingness and decisions

Apply six masks to each record, each with a reporting error bound of
half a quantization step on the remaining samples.

1. Complete.
2. One sample selected by the first index in a deterministic permutation.
3. The first floor(n/4) indices of the same permutation.
4. A central contiguous block of floor(n/4) readings.
5. The largest floor(n/4) original readings, earlier first for ties.
6. Complete loss.

Generate the permutation by sorting indices by the SHA-256 bytes of the
UTF-8 string `record_id/index`, zero based. Use `seed/visibility/scheme/counter`
for Genesis and `filename/radio` for CTTC. Loss of the largest values is
an adversarial case. Masks from the same series are paired, not independent.

A lower endpoint above the threshold certifies a positive decision. An
upper endpoint at or below it certifies a negative one. In other cases
abstain. Reject any incorrect certified decision. Require at least one
decisive case with missing data in the primary workload. Report decision
counts, abstentions, mean width per reading, and errors from always
comparing the observed sum (equivalent to filling losses with zero).
Preserve per-case results and input and mask identities. Report separately
the signed stress cases [s, s*k*2^-1074] with s in {-1,1}, k from 1 to
512, sensor limits [-2,2], e=0, and no missing values. Compare coverage
to using the nearest binary64 sum alone. No failure rate here predicts
an operational error rate.
