# Can rounding a sum change the threshold decision?

On the 120 held-out synthetic sequences, Balansis and a centred call to
`math.fsum` both classified every case correctly. The centred control was
faster at all three lengths. The [prespecified](../../threshold-protocol.md)
strict improvement criterion therefore failed. Retain the simpler centred
control for this workload. An industrial pilot still requires a partner
series, the incumbent method, agreed windows, threshold and budget.

The design was recorded in `1dcbb1243c1b86c9493640f14e2e3e69ba6ac8aa`
and the [measurement code](../../threshold_study.py) in
`ec174e476640682f88fe51eca1a7a0a2f09ffc84` before the run. Both use
the Balansis native v2 kernel from `037b26b68eefe000c634db689a1e2997cb963264`.

## Original order, held-out observations

There were 54 exact sums above the threshold and 66 at or below it. Each
timed call delivered a sum and a decision. All four methods met the 2 ms
median limit for each length. Each length contributes 40 held-out cases.

| Method | Misses | False alarms | Median absolute error | Median µs, n=32 | n=512 | n=8192 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Balansis exact sum and sign | 0 | 0 | 1.007e−17 | 5.521 | 29.175 | 439.541 |
| Direct math.fsum comparison | 30 | 0 | 1.007e−17 | 0.371 | 3.434 | 105.748 |
| Centred math.fsum | 0 | 0 | 1.007e−17 | 0.730 | 7.820 | 222.870 |
| Balansis compensated sum | 30 | 0 | 1.294e−17 | 2.828 | 13.244 | 186.204 |

All 30 misses by direct `math.fsum` comparison involved sums strictly
above 1 that correctly rounded to exactly 1. Eighteen occurred among the
positive sequences and twelve among cancelling sequences. The Balansis
exact-sum estimate and `math.fsum` rounded to the same value on all 720
ordered inputs. Comparing the sign of the residual before rounding the sum
preserved the decision. On this sample the control `math.fsum(x + (-1.0,)) > 0`
achieved the same benefit. No method changed its decision on reversal.

The sample deliberately stresses values close to the threshold. These counts
cannot predict how often errors occur in field measurements. Times reflect
one shared Linux host with process affinity to a single CPU and include
conversion from Python tuples. Reversal and replay use the same observations.
An independent replication is still needed.

## Reproduction

Run from the checkout root on Linux with a fresh CPython 3.12 environment.
Use an allowed logical CPU in place of 7 if necessary. The [report](report.json)
records the exact package versions, source fingerprints and timing summaries.
Each [case](cases.jsonl) contains its exact rational sum, the SHA-256 of
the ordered big-endian binary64 input, four estimates, errors, decisions
and nine raw timings per method in nanoseconds.

```bash
python -m pip install -e . ./native numpy==2.5.5 pydantic==2.14.4
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
taskset -c 7 python -m benchmarks.threshold_study --verify benchmarks/results/threshold-20261222
out=$(mktemp -d)
taskset -c 7 python -m benchmarks.threshold_study --output "$out/repeat"
python -m benchmarks.threshold_study --export-inputs "$out/inputs.jsonl"
```

Verification regenerates inputs and both references, reruns all four
methods and recomputes the report using the archived timings. The fresh
output directory records new timings. The exported JSONL contains the
360 original tuples as arrays. Reverse each array for its paired order.

## Partner replication

For private use, call `benchmarks.threshold_study.partner_study` on the
same pinned setup with a sequence of finite Python floats and keyword
arguments `window`, `threshold`, `budget_ns` and `incumbent`. The partner's
callable must take the readings tuple and threshold and return its own
finite float estimate and Boolean decision. Include its conversions inside
the callable. Confirm the protocol and method version before inspecting
the measurements. The function retains results in memory only. The
returned rows contain measurement-derived values and must stay private
unless separately approved for release.
