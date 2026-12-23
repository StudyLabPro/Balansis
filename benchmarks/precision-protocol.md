# What changes when a sensor reports one fewer bit?

Frozen before the stage 11 sweep. The stage two results at the native
study resolutions are known. All comparisons reuse those data. This is
a deterministic sensitivity analysis of storage precision.

## Paired design

Reconstruct the 360 ANU rate records and 233 CTTC file-radio records
using the [stage two protocol](bounded-sum-protocol.md), pinned reader,
sources and six loss masks. Retain the original exact pre-quantization
totals, binary64 thresholds, strict greater-than rule, receiver bounds and
reading order. Reproduce every row of the stage two ledger at 6 binary
fraction bits for ANU and 4 for CTTC. A disagreement invalidates the run.

Use 10 through 0 binary fraction bits in descending order, one-bit steps.
At each level independently round the **original** reading to the nearest
multiple of 2⁻ᵇ, ties to even. Do not cascade rounding. Apply the masks
to these readings. Limit each received reading's error to half that step.
Use the real Balansis interval sum and verify its two endpoints, the
received sum and missing count against exact integer arithmetic in half
steps. Check each original against its own bound and the original sum
against the resulting interval. A false certificate or failed containment
invalidates this implementation. Abstention is a separate outcome.

## Endpoints and controls

1. Primary: report the first resolution with any **wrong point decision**
   on complete data for each source and overall. Use the rounded received
   sum against the same strict threshold. Display the first witness in
   stage two order at that resolution, including record digest, exact
   total, threshold, point sum and interval. Record absence if none exists.
2. Separately find the first complete-record abstention and any false
   interval decision. Track both missed and excess point positives at
   each level. A separate constructed tie control [2 + 1/128] at threshold
   2 must be decisive above at 7 bits and rounded down to 2 at 6 bits,
   where the interval must abstain. Exclude this control from panel counts.
3. For partial loss, report certifications, abstentions, false certificates
   and zero-fill errors. Paired point comparisons on complete records
   isolate quantization from missingness. Count changes in zero-fill
   correctness versus the exact received-only total to expose the added
   contribution of rounding. Retain all-loss controls separately.
4. For successive levels count both newly inconclusive and newly decisive
   cases. Uniform quantizer bins can straddle previous bin edges.
   Report exact denominators per source and mask. Keep the case ledger.

There are 593 × 6 × 11 = 39,138 paired cases. Levels, masks and readings
within one source are dependent. No fitted threshold, extrapolated error
rate or application safety claim follows. Physical accuracy and the
partner test remain outside this check.
