# Benchmarks

See the [Benchmarks guide](../docs/benchmarks.md) for installation, usage and verification.

`accuracy_benchmarks` compares an explicit left fold, Python builtin `sum`,
`math.fsum`, NumPy, Decimal, Kahan and Balansis against the correctly rounded
exact rational sum of the represented inputs. The historical JSON key `float64`
means builtin `sum`, whose float algorithm changed in Python 3.12. Ties are
reported as ties. Timings include conversion where the API path performs it.

`regression_tracker` uses schema-2 absolute-error acceptance limits from
`baselines.json`, including zero-to-positive error regressions. It does not
require Balansis to outperform Python by a fixed factor. These limits are not a
new timing measurement; historical artifacts in `results/` remain unchanged.

`linalg_benchmarks` reports the default SVD method (`numpy_gesdd`), which wraps
NumPy. Its GEMM reference uses platform-dependent `longdouble`, not an exact
oracle. Use the explicit `act_jacobi` example when exploring the alternative SVD.

`ml_benchmarks` contains experimental NumPy optimization algorithms. They are
not the production Balansis or PyTorch optimizers and cannot validate their
training behavior. `visualization` builds charts from actual measurements;
failed/missing measurements are gaps, and no accuracy scores are invented.

The [threshold study](results/threshold-20261222/README.md) compares direct
and centred decisions on 360 seeded sequences. It includes the
[frozen protocol](threshold-protocol.md), exact answers and replay commands.
