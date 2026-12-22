# Threshold decisions on represented readings

Frozen design for the first Balansis checkpoint of the New Reality research
programme. The target is the strict predicate `sum(x) > 1` on the exact values
represented by the binary64 inputs. Equality is negative. The readings below
are synthetic stress cases. Their error frequencies do not estimate any
sensor population.

## Sample fixed before measurement

Use lengths 32, 512 and 8192 in that order and exponents 2, 12, 32 and 72
in that order. For each length index i and exponent index j draw 30 series,
numbered r = 0 through 29. Use CPython's Random with integer seed
`202612220000 + 10000*i + 100*j + r` and a separate generator per series.
Require the ratio of maximum to minimum magnitude to fall in the inclusive
band [2^(b−1), 2^(b+2)] for exponent b. All terms are nonzero.

- Even r gives positive readings. Include integer weights 1 and 2^b, then
  sample remaining weights as powers of two with exponents uniform on [0,b].
  For level `(r // 2) % 5` use the respective target numerator 31, 32, 32,
  32 or 33. Divide each weight times that numerator by 32 times the total
  weight, rounding each quotient to binary64.
- Odd r gives cancellation. Include a cancelling pair of magnitude 2^b
  and enough additional cancelling pairs to leave two slots. For each pair
  draw an exponent uniformly on [0,b−1], then a 20-bit random mantissa m.
  The magnitude is (1 + m/2^20) times two to that exponent. Finish with
  1.5 and a reading chosen by the same five levels as above. The latter
  is −17/32, the predecessor of −0.5, −0.5 itself, its successor or −15/32.
  Thus equality and a positive residual too small to change the rounded sum
  both occur by construction.
- Shuffle the resulting sequence with the series generator. Preserve it and
  its reverse as paired orders. Use r = 0…19 for development and r = 20…29
  for evaluation, with no tuning on the latter. This produces 360 series
  and 720 evaluations. The primary score uses the original order of the
  120 held-out series. Report the other orders separately.

For each input compute a rational sum with Python Fraction, then independently
decode the sign, exponent and significand bits and accumulate integers in units
of 2^-1074. Abort on any discrepancy. Record exact fractions, ordered-input
fingerprints, individual estimates and decisions including every loss. Generate
the complete input corpus on demand from the seeds using the frozen code.

## Methods and timing

Give each method the same tuple of binary64 readings and the same threshold.
Time production of **both** a numerical estimate and a Boolean decision.

1. Balansis primary. Use native `exact_sum(x)` for the estimate and native
   `sum_sign(x + (-threshold,)) > 0` for the decision.
2. Direct control. Compute `math.fsum(x)` and compare the result to the threshold.
3. Centred control. Compute the same estimate, then decide with
   `math.fsum(x + (-threshold,)) > 0`. This tests whether moving the
   comparison before the final rounding alone suffices.
4. Balansis compensated, secondary. Use native `sum_array(x)`, convert the
   returned value to a float and compare it directly. Ignore its diagnostic.

Verify the installed native build against the checkout. Use one CPU and one
thread per numerical library. Include conversions, tuple operations and all
passes over the readings. Exclude data generation, reference construction,
logging and validation. Warm up each method once per input order. Then run
nine rounds in shuffled method order using a separate Random seeded by
`2*seed + order` (original 0, reversed 1). Use a monotonic wall clock in
nanoseconds. Retain the median per method and case. Abort on unstable outputs.
Report median of those medians, median and maximum absolute errors relative
to the exact rational reference, missed positives and false alarms. Tabulate
the primary sample by length and magnitude band. Treat the two orders as
paired observations.

The common synthetic budget is 2,000,000 ns per window on median at **each**
length. Count a primary win only if Balansis meets the limit, at least one
of the two math.fsum controls qualifies and Balansis makes strictly fewer
held-out decision errors than every qualifying control. A tie is no win.
Timings are machine-specific. The secondary method does not set this gate.

## Separate partner gate

A partner must first specify the incumbent implementation, a de-identified
held-out series, a fixed positive window length, a finite binary64 threshold
and a median time limit. Evaluate consecutive equal non-overlapping windows
in the original order. Reject incomplete windows. Run the incumbent alongside
the same methods under the agreed budget. Include it among the controls.
Retain a faster incumbent with equal accuracy. Restrict conclusions to that
series because adjacent windows may depend on each other. Independent
replication remains a separate step. Never commit private inputs or results.
Without those supplied materials the partner gate stays open.
