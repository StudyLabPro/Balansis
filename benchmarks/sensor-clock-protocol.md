# Preliminary sensor clock and repeat-query study

This design precedes the experiment. Both stage-three checks remain
conditional on the stage-one held-out partner comparison. No partner
trace, time limit, threshold or incumbent is available. The two questions
are whether time correction preserves sample identity and whether choosing
a synchronized channel resolves more uncertain decisions at equal traffic.

## Source and target

Reuse the 62 CTTC captures of [Ana Moragrega, 2022, Zenodo v2](https://doi.org/10.5281/zenodo.5996710),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), verified and
grouped by the [stage-two reader](bounded_sum_study.py) at
`d65a84d224adc9c60018e0ba2849bf9d81bf4072`. Keep the ordered binary64
readings in metres for all 233 file-radio records. Only those readings,
their order and group membership are real. All times, redundant channels,
losses, message costs and calibration quality are simulated. This is a
replay of redundant copies of a measurement, not a second physical reading.
The data have been studied before. There is no held-out sensor evaluation.

Check timing on all 361,248 positions. For threshold decisions use the
11,189 consecutive nonoverlapping complete windows of 32 per record.
Leave the 3,200 tail readings out of threshold scoring. Compare the
exact sum before extra quantization with 160 m (mean above 5 m).
Use the same [reporting model](bounded-sum-protocol.md) as stage two:
limits [0,64] m, step 1/16 m with ties to even, error ±1/32 m. Delete
two consecutive primary readings at a uniformly selected start in 0…30.
Use the same gaps for every policy. Compute certified decisions with
`bounded_sum`, comparing with an independent rational sum on the originals.

## Simulated channels

Nominal time is 10,000 microseconds times the zero-based sample index.
Three redundant channels carry every first, second or third reading
respectively, each with a random phase in its period. Each scheduled
copy is lost independently with probability 0.10. Randomly permute the
three timestamp jitter limits 500, 2,600 and 6,000 microseconds once per
record across the channels. Draw per-packet jitter uniformly on multiples
of 100 microseconds between the corresponding negative and positive
limits, inclusive. Set each local clock to an affine transform of the
jittered time, with offset sampled in whole milliseconds from ±12, ±23
or ±37 and rate error from ±100 or ±500 ppm. Use integer nanoseconds.

Give the decoder two bracketing calibration beacons at −20 ms and
10n+20 ms for record length n. The local stamp is exact at each beacon.
The reference stamp has independent error uniform on {−100,0,100}
microseconds. Estimate reference time by linear interpolation, adding
100 microseconds to the channel jitter limit for its uncertainty radius.
The origin is certified only when exactly one nominal grid point lies
in that interval, using the full base grid even for slower channels.
Never use the generating sample index or value in the clock decoder.
Check every bound and every certified pair against the generating
truth. Verify the interval decisions independently with rational
arithmetic. For nearest-grid controls break half-step ties upward.

Measure absolute error before and after correction (mean, 95th percentile,
maximum), incorrect nearest matches, uniquely certified matches, and
incorrect certified matches. Compare counts per channel and pooled.
Unresolved matches never supply a measurement.

## Paired requests

Use only calendar, calibration bounds and requested time to select a
channel. Charge one request and one reply, including an empty reply,
for each gap in every window. A channel replies only with an unambiguous
matching copy. No packet availability, values, test truth or other
channel replies inform the choice.

1. Uniform random among all three channels.
2. Uniform random among channels scheduled for this index.
3. Minimum stated timestamp uncertainty among scheduled channels.

Each policy spends exactly 44,756 messages. Report the initial and final
fraction of determinate windows, correct newly resolved abstentions,
errors, remaining abstentions and usable replies. Report a clock-only
control by applying the same two missing positions without querying.
Results must not invalidate an initially certified decision. Retain all
windows, even if the initial answer was determinate. A false certificate
is a failed safety check. The primary comparison is policy 3 minus 1.
Policy 2 isolates the incremental contribution of the timing bound after
accounting for the published sampling schedule.

Use separate Python 3.12 Random streams per record and purpose seeded
with the SHA-256 integer of UTF-8 `clock-v1/filename/radio/purpose`.
Quantify uncertainty with 10,000 paired resamples of whole capture files
with replacement using NumPy PCG64 seeded 20261222. Recompute pooled
rates and paired differences on each draw and take linear 2.5 and 97.5
percentiles. These describe dispersion across recorded files under one
fixed simulation. Shared hardware and layouts constrain independence.

Before any stage acceptance, repeat on a held-out partner trace with
the agreed threshold, budget and incumbent, actual time references,
independently validated jitter limits, channel availability, losses,
latency and response costs. Repeat requests must also account for
changes of the physical signal between observations.
