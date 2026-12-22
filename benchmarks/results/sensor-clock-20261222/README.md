# Preliminary results · sensor clocks and repeat measurements

**Stage three stays open.** The source contains measured UWB distances.
The clocks, timing uncertainty, losses and three redundant channels are
simulated. The channels replay copies of stored readings. No independent
physical repeat measurement or partner acceptance has taken place.

## What was measured

We reused the 361,248 range readings in 233 file-radio records from
[Ana Moragrega, CTTC, Zenodo v2 (2022)](https://doi.org/10.5281/zenodo.5996710),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The UWT reader
converted recorded centimetres to metres. We retained within-radio order
and added a 10 ms grid. Copies run every one, two or three steps and can
be lost independently. Measurements are rounded to 1/16 m with an error
allowance of 1/32 m. Raw captures are not redistributed.

The [frozen design](../../sensor-clock-protocol.md) carries forward the
**strict mean above 5 m** from the [stage-two control](../../bounded-sum-protocol.md).
For a 32-reading window this is a sum strictly above 160 m. It is a
research threshold without safety, device or partner calibration.
The exact target uses the original binary64 readings. Only 119 of
11,189 complete windows exceeded it. The 3,200 readings in incomplete
tails enter timing only.

## Clock correction

The 662,289 scheduled copies yielded 595,786 delivered packets. Mean
absolute timestamp error fell from 23.449 ms to 1.529 ms (95% interval
1.485–1.574 ms). The residual 95th percentile was 5.106 ms and the
maximum was 6.100 ms. Nearest-grid assignment gave 587,570 incorrect
matches before correction and 33,734 afterwards, still 5.66% (5.33–5.99%).

Requiring exactly one feasible time slot retained 526,242 matches,
88.33% (87.65–89.01%). There were zero incorrect certified matches and
69,544 unresolved timestamps. This is conditional on correctly declared
jitter and beacon limits, an affine clock, and a known grid. Timing
coverage and the fraction of resolved threshold decisions are distinct.

## Repeat measurements at equal traffic

Each window lost two consecutive primary values. Every original decision
was inconclusive. A query and its reply cost two messages even when
the reply was empty. Each policy therefore used exactly 44,756 messages.
The selector could see the timetable and declared jitter limits, with
packet availability and values hidden until the reply.

| Policy | Usable replies | Resolved windows | Still uncertain | Wrong decisions | Resolved, 95% interval |
|---|---:|---:|---:|---:|---:|
| Uniform random | 10,830 | 2,314 | 8,875 | 0 | 20.68% (19.81–21.52) |
| Random among scheduled channels | 17,843 | 7,098 | 4,091 | 0 | 63.44% (61.79–65.07) |
| Smallest timing bound among scheduled channels | 19,364 | 8,333 | 2,856 | 0 | 74.47% (72.95–75.99) |

Choosing a scheduled channel with the smallest timing bound resolved
6,019 more windows than random selection, a difference of 53.79 percentage
points (52.62–54.95). The stronger control already knows the schedule.
The incremental gain from timing quality was 1,235 windows or 11.04
points (10.21–11.82). Most of the first contrast reflects scheduling.

Intervals use 10,000 paired resamples of the 62 whole capture files with
replacement. They describe file variation at fixed simulated losses and
clock parameters. Shared hardware, static layouts, few positive cases
and a known jitter envelope limit generalization. The zero error count
does not establish safety on another receiver.

## Remaining evidence

1. Complete the open stage-one comparison on a held-out partner trace
   with its agreed window definition, threshold, incumbent and budget.
2. Repeat the clock test against independent timestamps on actual
   devices. Check drift, jumps and deviations outside calibrated limits.
3. Repeat all three policies on independently sampled channels at
   equal measured communication cost, accounting for latency, signal
   changes and correlated losses. Count errors and abstentions separately.

## Audit and reproduction

The protocol was committed at `c5c4f19`, clock code at `36586e2`,
and scoring code at `775b825`. A clean run on another NumPy version
showed last-digit differences in displayed mean errors. Commit `a065ee5`
sums integer nanoseconds before converting to milliseconds. The per-record
results were byte-identical before and after this reporting change.

The [runner](../../sensor_clock_study.py) checks the rational interpolation
with separate integer cross-products. It scores decisions against exact
rational sums from unmasked records. A second local calculation read
the raw archives, reconstructed timing errors directly from the simulated
forward model and checked decisions in integer units of 1/32 m. It
matched the timing counts and decisions for all 233 records.

Use Python 3.12.14 and the [stage-two environment and input instructions](../bounded-sum-20261222/README.md#reproduction).
The final [report](report.json) and [per-record counts](records.jsonl.gz)
reproduced byte for byte with NumPy 2.5.5 and 1.26.4 on this host.

```sh
set -eu
work=$(mktemp -d)
git -C "$UWT_REPO" archive df1775dbece83fe735f514a37e4b8ca1d774e6e3 -- modeling/src/uwt_modeling/uwb.py papers/notes/uwb/SHA256SUMS | tar -x -C "$work"
python -m benchmarks.sensor_clock_study "$work" "$DATA" "$work/replay"
for f in report.json records.jsonl.gz; do
    cmp "$work/replay/$f" "benchmarks/results/sensor-clock-20261222/$f"
done
```
