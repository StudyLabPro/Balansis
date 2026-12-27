# When should a receiver ask for missing readings?

**At 72 additional bits per uncertain case, retransmission resolved
5,087 of 6,071 inconclusive decisions (83.79%) on recorded household
power. Extra precision resolved 676 (11.13%).** A mixed request resolved
1,209 (19.91%). Every certified decision agreed with the exact comparison
of the unmasked readings. The link, encoding and losses were simulated.

## What did the 72 bits buy?

We asked whether the mean of 24 consecutive one-minute readings exceeded
1 kW. Each reading was initially assigned a six-bit uniform bin in
[0,32] kW. A loss erased six of the 24 readings. The receiver stopped
whenever every feasible sum gave the same decision. Otherwise a 32-bit
request and a 40-bit reply bought exactly one of three changes.

* Precision. Add two lower bits to each of 18 received readings.
* Retry. Recover all six missing six-bit codes.
* Mixed. Recover three codes and add one bit to each received reading.

Each arm used 437,112 extra bits over the power panel. A complete control
used only the original 144 bits. We applied each of three loss patterns
to the same 2,538 windows. In the table each arm counts newly resolved
cases. Extra bits are per arm. Failures to certify a decision count as
abstentions.

| Loss pattern | Cases | Initially uncertain | Precision | Retry | Mixed | Extra bits |
|---|---:|---:|---:|---:|---:|---:|
| Permuted quarter | 2,538 | 1,990 | 230 | 1,662 | 379 | 143,280 |
| Central block | 2,538 | 1,999 | 247 | 1,671 | 387 | 143,928 |
| Largest readings | 2,538 | 2,082 | 199 | 1,754 | 443 | 149,904 |
| All three | 7,614 | 6,071 | 676 | 5,087 | 1,209 | 437,112 |

| Power strategy | Certified | Certificate errors | Abstentions | Errors if forced to answer using midpoints and zero fill |
|---|---:|---:|---:|---:|
| Initial | 1,543 | 0 | 6,071 | 1,060 |
| Precision | 2,219 | 0 | 5,395 | 584 |
| Retry | 6,630 | 0 | 984 | 78 |
| Mixed | 2,752 | 0 | 4,862 | 210 |

The 984 remaining retry abstentions are 328 uncertain complete windows
repeated under three masks. The full-data control also had 26 midpoint
errors and 1,047 actual above-threshold windows out of 2,538.

## Why can precision sometimes win?

On the paired power comparison 4,465 cases were resolved only by retry,
54 only by precision, 622 by both and 930 by neither. Six missing slots can
still contribute 192 kW to the sum. Retaining those gaps makes a negative
certificate impossible at a sum threshold of 24 kW. Extra precision can
still raise the lower bound enough to certify a positive.

In the 09:00 window of 7 January 2010 under central block loss, the
unmasked sum of readings was 33.09. Retransmission gave the interval
[24,36], leaving strict exceedance undecided. Refinement raised the lower
bound to 24.375, so even filling all missing slots with zeros could no
longer change the answer. This is a sum of samples, not an energy value.

## Secondary check on fresh simulations

Six new seeds across six arms of ANU Genesis-1 produced 36 runs and
646,643 events. Every run passed the engine's evidence replay and a second
verification pass. The two counters each generated 36 rate windows.
The table pools the three masks separately for each counter. As above,
the three strategy columns count new resolutions. No certificate failed.

| Counter | Cases | Initially uncertain | Precision | Retry | Mixed | Extra bits per arm |
|---|---:|---:|---:|---:|---:|---:|
| Completed tasks | 108 | 108 | 0 | 36 | 0 | 7,776 |
| Messages | 108 | 73 | 0 | 73 | 12 | 5,256 |

The [report](report.json) includes each workload and mask, abstentions,
certificate errors, forced point errors and costs. The [case ledger](cases.jsonl.gz)
records all 10,440 cases including complete controls. Original readings
are not included.

## Scope and next check

The primary data come from G. Hebrail and A. Berard (2006),
[Individual Household Electric Power Consumption](https://doi.org/10.24432/C58K54),
UCI, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected
the scheduled windows from 2010 and excluded 102 incomplete windows
out of 2,640, then quantized and masked the remaining measurements.
Power windows come from one household. Cases within a window and runs
sharing a seed are dependent. The main comparison describes this panel
and these bounds. A reliable reply carrying all six lost codes is an
advantage of the assumed channel. A follow-up should vary reply loss and
the declared receiver range on fresh measurements while charging for
every attempt. The partner-specified stage 1 comparison remains open.

## Reproduction

[Protocol](../../bit-budget-protocol.md) pinned at
`adf2b3a4ec98de5a8fa7e772a92b9547ae869743` before running the panel.
[Scorer](../../bit_budget.py) pinned at
`ddd119028c4786d2d66d6e2093d09d34bd9fa9a6`. CPython 3.12.14,
Pydantic 2.14.4 and NumPy 2.5.5. A clean Git archive using NumPy 1.26.4
produced identical bytes for the report and compressed cases. An
independent calculation with integer watts and integer tick counts
recovered the same targets, masks, intervals and decisions in all cases.

From the repository root with those dependencies installed, replay the
calculation using the [verified simulation summaries](genesis.json).

```sh
set -eu
work=$(mktemp -d)
results=benchmarks/results/bit-budget-20261227
curl -fLsS https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip -o "$work/power.zip"
python -m benchmarks.bit_budget "$work/power.zip" "$results/genesis.json" "$work/replay"
for f in report.json cases.jsonl.gz; do
  cmp "$work/replay/$f" "$results/$f"
done
```

To regenerate the simulator evidence as well, set `ANU_REPO` to the ANU
Git clone. The commands below used Node.js 26.14.0. Only seed names and
seed count change in the upstream panel. The raw event logs stay local.

```sh
mkdir "$work/anu"
git -C "$ANU_REPO" archive c0b2450a53e42bb2084c4d8d1f88325b22354401 | tar -xf - -C "$work/anu"
(
  cd "$work/anu"
  npm ci --ignore-scripts --no-audit --no-fund
  npm run build
  panel=experiments/genesis-1/budget-panel.mjs
  sed -e 's/length: 30/length: 6/' -e 's/visibility-v1-/balansis-bits-v1-/' experiments/genesis-1/visibility-panel.mjs > "$panel"
  node "$panel" "$work/runs" 4 run > "$work/rows.json"
  node "$panel" "$work/runs" 4 verify > "$work/verified.json"
)
cmp "$work/rows.json" "$work/verified.json"
cmp "$work/verified.json" "$results/genesis.json"
```
