# When does a missing reading prevent a decision?

**All 3,558 reported intervals contained the complete, pre-quantization
record sum.** Each endpoint also enclosed its exact rational extremum
and passed the one-step tightness test. In the 2,372 cases with partial
loss, the intervals certified 660 correct threshold decisions and
abstained 1,712 times. Filling gaps with zero instead made 623 errors
across all 2,372 cases. These methods answer different numbers of queries.
Cost-sensitive comparisons would have to assign a price to abstention.

The [protocol](../../bounded-sum-protocol.md) was recorded at
`48f96a2e49dba5969d133569cfc198befa0dcd1d`. The library function
[`bounded_sum`](../../../docs/numerics.md#bounded-sums-of-sensor-readings)
was committed at `75322a71cc330f81839d545098e958a36085b597` and the
[runner](../../bounded_sum_study.py) at
`d3ff5ca61589b54015bb74cb38b99b90a526368b`.
The [report](report.json) and [per-case data](cases.jsonl.gz) contain
the results, with hashed record and mask identifiers for replay. The
four partial-loss patterns are paired within a record.

## Decisions by mask

The columns give certified decisions, followed by erroneous decisions
from filling gaps with zero. Each row covers the same 360 Genesis
records and 233 CTTC records. The interval method made zero incorrect
certified decisions in every row.

| Removed readings | Genesis certified | Genesis zero errors | CTTC certified | CTTC zero errors |
|---|---:|---:|---:|---:|
| None | 360 | 0 | 231 | 0 |
| One | 260 | 70 | 227 | 0 |
| Random quarter | 83 | 157 | 0 | 2 |
| Central block | 90 | 150 | 0 | 2 |
| Highest quarter | 0 | 240 | 0 | 2 |
| All | 0 | 240 | 0 | 2 |

**Genesis.** For each of 180 simulated runs we used 24 rates of
completions and 24 rates of messages computed from cumulative totals.
With 8,640 rates in all, partial loss gave 433 certified decisions, 1,007
abstentions and 617 zero-fill errors. All decisions became inconclusive
when the highest quarter was lost. The loss mechanism matters even
when the number of lost readings stays the same.

**Range data.** We used all 361,248 range readings in 62 captures from
[Ana Moragrega, CTTC, Zenodo v2 (2022)](https://doi.org/10.5281/zenodo.5996710),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). UWT grouped
recorded ranges by file and radio, converting centimetres to metres.
We quantized the values again and artificially removed observations.
No raw captures are bundled. The target is the sum of the original
binary64 readings. Measurement bias, faulty hardware and surveyed
distances lie outside the contract.

With partial loss there were just 8 positive cases among 932 because
only 2 of the original 233 recordings exceeded the chosen threshold.
The zero-fill control missed 6. The interval method certified 227
decisions, all in the single-loss condition. With a quarter lost the
declared upper limit of 64 m allows missing values to contribute about
16 m per original sample, beyond the 5 m mean threshold. The interval
must remain inconclusive whenever the observed lower bound cannot
already certify a positive. All 699 quarter-loss cases were inconclusive.

**Arithmetic.** A separate 1,024 signed, near-unit stress sums deliberately
combine a unit and a tiny binary64 residual. A nearest-rounded point
missed the exact result in all 1,024. Every outward interval enclosed it.
These stress data do not estimate frequency on a sensor.

**Next test.** On fresh captures, compare re-requesting measurements from
a timestamped redundant channel with requesting the same number at random.
Count certified decisions, wrong decisions and remaining abstentions per
request. Require external validation of timing tolerances and any tighter
sensor limits before using them. The partner threshold comparison from
stage one remains open.

## Reproduction

Use CPython 3.12.14, NumPy 2.5.5, Pydantic 2.14.4, libarchive-c 5.3
and system libarchive with RAR5 support. A second clean run with NumPy
1.26.4 produced byte-identical reports and compressed cases. Set
`ANU_REPO` and `UWT_REPO` to the respective Git clones and `DATA` to
the local CTTC directory from UWT's `papers/notes/uwb/README.md`.
The reader verifies all 64 files including the input manifest's
non-archive entries. Only the 62 range archives supply measurements.

```sh
set -eu
work=$(mktemp -d)
git -C "$ANU_REPO" show fb380a9a2e5c8c1967e033736556f1a1a3a0ed76:experiments/genesis-1/visibility-report.json > "$work/genesis.json"
git -C "$UWT_REPO" archive df1775dbece83fe735f514a37e4b8ca1d774e6e3 -- modeling/src/uwt_modeling/uwb.py papers/notes/uwb/SHA256SUMS | tar -x -C "$work"
python -m benchmarks.bounded_sum_study "$work/genesis.json" "$work/replay" --uwt "$work" --cttc "$DATA"
for f in report.json cases.jsonl.gz; do
    cmp "$work/replay/$f" "benchmarks/results/bounded-sum-20261222/$f"
done
```
