# Benchmarks

Run benchmarks from the repository root after installing the package and C
extension from that checkout:

```bash
python -m pip install -e '.[benchmark]'
python -m pip install ./native
mkdir -p benchmark-results
python benchmarks/native_sum_benchmarks.py --output benchmark-results/sum.json
python benchmarks/native_dot_benchmarks.py --output benchmark-results/dot.json
python benchmarks/native_gram_benchmarks.py --output benchmark-results/gram.json
python benchmarks/claim_closure_benchmarks.py --output benchmark-results/claims.json
```

The native harnesses check package location and source fingerprints before
measurement. They use seeded synthetic inputs, prepare inputs outside timed
sections, shuffle execution order and report calibrated repeated measurements.
Reports identify Python, NumPy, compiler settings and implementation hashes.

Sum measurements compare the array API with prebuilt `AbsoluteValue` objects.
Dot measurements compare exact accumulation with a frozen arithmetic baseline.
They also include `math.sumprod` on Python 3.12+, using Python float lists
prepared outside the timed section. Older interpreters report that method as
unavailable. Sum measurements include the actual interpreter's built-in `sum`.
Gram measurements compare three dot calls, contiguous-column layout and a fused
Gram call. SVD comparisons measure complete decompositions.

`AccuracyBenchmark` computes a rational reference from represented float inputs.
Its `naive` method is an explicit sequential loop; the historical `float64` key
denotes the interpreter's built-in `sum`. `math_fsum` is a separate baseline,
and equal-error results are reported as ties. Regression limits in
`baselines.json` bound absolute error against the rounded exact-input reference;
they do not require a fixed accuracy improvement over Python.
`PerformanceBenchmark`, `LinalgBenchmark` and `MLBenchmark` provide configurable
experiments. `RegressionTracker` compares named metrics with a supplied baseline.
The ML harness contains its own NumPy optimizer prototypes and does not measure
the production PyTorch optimizers. The default SVD comparison includes the
`numpy_gesdd` wrapper; it must not be read as an independent decomposition
algorithm beating NumPy. Previously recorded results remain historical data.

Compare ordinary summation with both the current interpreter's `sum` and
`math.fsum`; a sequential loop is a separate baseline. For dot products on
Python 3.12+, include `math.sumprod` when evaluating a claim against the standard
library. Report unavailable methods explicitly. An accuracy benefit on selected
cancellation inputs is not a general speed or accuracy ranking.

[Harnesses and recorded data](../benchmarks).
