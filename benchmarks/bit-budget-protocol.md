# Balansis stage 12 · More bits or a retry?

Freeze this design before generating the Genesis runs or reading the
held-out power measurements. All 62 CTTC captures were used previously.
The new workloads below have not been used in stages 2 or 11.

## Fresh workloads

* Primary. G. Hebrail and A. Berard (2006),
  [Individual Household Electric Power Consumption](https://doi.org/10.24432/C58K54),
  UCI, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Pin the official ZIP to SHA-256
  `9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff`.
  Take the first 24 consecutive one-minute Global_active_power values of
  every third hour from 00 through 21 in the 2010 portion of the archive,
  using recorded local times. Count and exclude incomplete windows including
  missing values. Treat decimals as exact. The decision is whether mean
  recorded power exceeds 1 kW. This is an analyst-selected threshold.
* Secondary. Generate fresh Genesis-1 simulations from ANU
  `c0b2450a53e42bb2084c4d8d1f88325b22354401`. Use its
  `experiments/genesis-1/visibility-panel.mjs` with only the 30-seed
  sequence replaced by six seeds `balansis-bits-v1-01` to
  `balansis-bits-v1-06`. Keep all six arms per seed and all replay checks.
  Compare the arrival hashes and retirement sets across arms. No
  replacements. Convert the two cumulative counters to 24 exact rates
  per cell as in [stage 2](bounded-sum-protocol.md). Keep mean cutoffs
  1.9 tasks per tick and 2 messages per tick respectively.
* Use the exact sum of the 24 original readings as the comparison target.
  Compare strictly against the mean cutoff times 24 rounded once to
  binary64. Reject a reading outside the common model range [0,32].
  Windows, masks and outcomes from the same home or seed are dependent.
  The loss and transport processes are simulated for both workloads.

## Frozen packet design

Model a 24-slot channel with a six-bit code per slot in the initial
transmission. Each code identifies a uniform bin on [0,32] using floor,
with 32 in the last bin. Use its midpoint and a half-bin error bound.
These nested bins allow refinement by suffix bits, changing the rounding
rule from stage 11. A missing slot retains the full range [0,32].

Use the three quarter-loss masks of stage 2, exactly six lost slots in
each window. For the deterministic permutation use `power/YYYY-MM-DD/HH`
or `seed/visibility/scheme/counter` as the key. Also run the complete
six-bit case as a control. Keep complete controls outside the comparison.

On each inconclusive partial case, spend one 32-bit request (24-bit loss
mask, two-bit policy, six-bit sequence) and one 40-bit reply (four-bit
header, 36-bit data). Stop without that expense if already decisive.
Assume a single outstanding request and reliable reply, with ordered
indices known to both endpoints. Every policy spends the same 72 extra
bits on every paired inconclusive case. The original 144 bits are sunk.

1. Precision. Append two bits to every one of the 18 received codes.
2. Retry. Resend all six missing six-bit codes.
3. Mixed, secondary. Append one bit to all 18 received codes and resend
   the first three missing six-bit codes by slot index.

## Decision and audit

Use Balansis `bounded_sum` on groups with identical half-bin error and
combine their endpoints exactly. Verify decisions against the unmasked
total. Check every bin and independently reconstruct all endpoints using
integer ticks of 1/8. Require containment and nested intervals. Any false
certificate, lost slot bookkeeping error, budget mismatch or failed replay
invalidates the run. Also count errors from comparing the sum of decoded
midpoints with missing slots filled by zero. That shortcut does not
determine the outcome.

Report initial and remaining abstentions, newly certified decisions,
certification errors, point errors and bits per workload and loss mask.
Keep the two Genesis counters separate. For the primary contrast count
discordant resolutions by precision only and retry only on the power
workload, pooled and stratified by mask. More correct resolutions at equal
cost wins descriptively, with ties reported. No tuning or significance
claim. No inference about a physical modem, another household, the true
load beyond reported readings, or the separate partner gate of stage 1.
