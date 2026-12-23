# When does rounding change the threshold decision?

**On complete records the first point error occurred at two binary
fraction bits, a step of 0.25 m.** Both CTTC records above the chosen
threshold were missed at this resolution. For one set of 1,728 received
measurements the original sum was approximately 8,756.78 m. Rounding each
reading to a quarter metre gave a sum of 8,632 m, below the 8,640 m
threshold. The interval [8,416, 8,848] m correctly left the decision open.
These are sums of repeated readings, not path lengths.

The first Genesis point error occurred at one fraction bit. The exact sum
45.88 became 45.5 against a threshold of 45.6. The interval [39.5, 51.5]
again prevented a wrong decision. At zero fraction bits this Genesis
point error disappeared. Error rates need not increase monotonically.

## What could still be decided?

Of 39,138 paired cases, **12,721 were certified and all were correct**.
The other 26,417 were inconclusive. They include 6,523 complete-loss
controls. These are 593 original records with six artificial loss
conditions and eleven resolutions each. They are dependent observations.

| Fraction bits | Full records certified / 593 | Wrong point / 593 | Partial records certified / 2,372 | Wrong zero fill / 2,372 |
| ---: | ---: | ---: | ---: | ---: |
| 10–6, each level | 593 | 0 | 662 | 623 |
| 5 | 589 | 0 | 662 | 623 |
| 4 | 571 | 0 | 658 | 623 |
| 3 | 557 | 0 | 575 | 623 |
| 2 | 423 | 2 | 572 | 622 |
| 1 | 401 | 3 | 559 | 613 |
| 0 | 355 | 2 | 524 | 610 |

At five bits the first four complete-record abstentions appeared, three
on Genesis and one on CTTC. All four point decisions happened to be right.
At six through ten bits all full records were certified, but 1,710 partial
cases remained inconclusive at each level. On this panel extra precision
alone did not resolve the residual uncertainty from lost readings.

With partial loss, changing the resolution can also conceal a zero-fill
error by chance. At zero fraction bits the 610 point errors comprise the
623 original errors from missing readings alone, plus 3 new errors from
rounding and minus 16 errors cancelled by rounding. All point errors on
complete data were missed positives. The interval method answered fewer
queries than the point control. Comparing utility requires an explicit
cost for a missed answer.

At the stage two mix of resolutions (6 for Genesis, 4 for CTTC), all
3,558 [previous cases](../bounded-sum-20261222/README.md) were reproduced
field by field, including 660 certifications and 1,712 abstentions with
partial loss. The separate synthetic tie [2 + 1/128] demonstrates that a
different record can already fail at six bits. No universal bit depth
is implied.

## Interpretation and replay

This sensitivity analysis uses the original ANU simulation and the
recorded ranges from [Ana Moragrega, CTTC, Zenodo v2, 2022](https://doi.org/10.5281/zenodo.5996710)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
The reference for CTTC is the exact sum of the stored binary64 metre
values. The experiment injects rounding and packet loss. Physical
distance errors and partner performance are untested. No raw captures
are included. Only 2 of 233 CTTC records exceeded the experimental
threshold, so the misses give little evidence about a future population.

Next test: at equal total payload, compare adding one bit to all received
readings with spending those bits on recovering selected missing
measurements. Freeze a new data split and the costs of requests, headers
and replies before scoring. Report false decisions and abstentions
separately by loss pattern and source.

The [protocol](../../precision-protocol.md) was frozen at
`aa410e475fd24aa4a690d95606038939ad798342` and the
[runner](../../precision_study.py) at
`fd1f4d63fda40a7e7f8b6935cd7e450a91cd49b4`. The [report](report.json)
gives results by mask and source, with first witnesses in stage two order.
Each row of the [ledger](cases.jsonl.gz) includes the reading count,
record and mask digests, original and received-only exact sums, and the
rounded point and certified interval decisions.

Using the stage two [environment and input preparation](../bounded-sum-20261222/README.md#reproduction)
through extraction of the ANU and UWT inputs, run the following from the
repository root. CPython 3.12.14 with NumPy 2.5.5 and a separate clean
checkout using NumPy 1.26.4 produced byte-identical files.

```sh
python -m benchmarks.precision_study "$work/genesis.json" "$work" "$DATA" "$work/precision"
for f in report.json cases.jsonl.gz; do
    cmp "$work/precision/$f" "benchmarks/results/precision-20261223/$f"
done
```
