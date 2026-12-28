"""One-thread pilot on exact dots, including TwoProduct generation for xsum."""

import ctypes
import hashlib
import json
import os
import platform
import runpy
import shlex
import statistics
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import xsum

HERE = Path(__file__).resolve().parent
ROUNDS = 9
SEED = 20261221


def data(family, n):
    rng = np.random.default_rng([SEED, n, family])
    if family == 0:
        return rng.standard_normal(n), rng.standard_normal(n)
    if family == 1:
        # Exact pairs cancel, leaving a near-midpoint residual.
        a, b = rng.standard_normal((2, (n - 4) // 2))
        return (
            np.concatenate((a, [1.0, 2.0**-53, 2.0**-80, 0.0], -a)),
            np.concatenate((b, np.ones(4), b)),
        )
    return tuple(rng.integers(-32768, 32768, size=n).astype("d") for _ in range(2))


def measure(kernels, split, n, family):
    x, y = data(family, n)
    for v in (x, y):
        a = abs(v)
        if not np.all((a == 0) | ((a >= 2.0**-400) & (a <= 2.0**400))):
            raise ValueError("TwoProduct comparator outside exact domain")
    buf = np.empty(2 * n)
    pointers = (x.ctypes.data, y.ctypes.data, buf.ctypes.data, n)

    def other():
        split(*pointers)
        acc = xsum.xsum_large_accumulator()
        xsum.xsum_add(acc, buf)
        return xsum.xsum_round(acc)

    methods = {
        "numpy": lambda: np.dot(x, y),
        "v1": lambda: kernels.exact_dot_v1(x, y),
        "v2": lambda: kernels.exact_dot(x, y),
        "xsum_two_product": other,
    }
    expected = float(methods["v1"]()).hex()
    rows = {}
    for name, run in methods.items():
        actual = float(run()).hex()
        if actual != expected and name != "numpy":
            raise ArithmeticError((family, n, name, expected, actual))
        rows[name] = dict(value=actual, agrees=actual == expected, ns=[])
    loops = max(1, 100_000 // n)
    order = list(methods)
    for _ in range(ROUNDS):
        for name in order:
            run = methods[name]
            start = perf_counter_ns()
            for __ in range(loops):
                result = run()
            elapsed = perf_counter_ns() - start
            if float(result).hex() != rows[name]["value"]:
                raise ArithmeticError("unstable result")
            rows[name]["ns"].append(elapsed)
        order = order[1:] + order[:1]
    for row in rows.values():
        row["median_ns_per_element"] = statistics.median(row["ns"]) / (loops * n)
        row["min_ns_per_element"] = min(row["ns"]) / (loops * n)
    return dict(
        family=["normal", "cancellation", "quantized"][family],
        n=n,
        loops=loops,
        input_sha256=hashlib.sha256(x.tobytes() + y.tobytes()).hexdigest(),
        methods=rows,
    )


def main():
    if any(
        os.getenv(k) != "1"
        for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS")
    ):
        raise RuntimeError("set BLAS/OMP thread counts to 1 before launch")
    kernels = runpy.run_path(str(HERE / "native_sum_benchmarks.py"))["verify_sources"]()
    if kernels.EXACT_KERNEL != "v2":
        raise RuntimeError("binned kernel required")
    flags = "-O3 -std=c11 -march=native -fno-fast-math -ffp-contract=off -fPIC -shared"
    with tempfile.TemporaryDirectory() as d:
        lib = Path(d) / "products.so"
        cc = os.environ.get("CC", "cc")
        subprocess.run(
            [
                cc,
                *shlex.split(flags),
                str(HERE / "two_product.c"),
                "-o",
                str(lib),
                "-lm",
            ],
            check=True,
        )
        split = ctypes.CDLL(str(lib)).two_product_terms
        split.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_size_t]
        split.restype = None
        cpu = next(
            (
                s.split(":", 1)[1].strip()
                for s in Path("/proc/cpuinfo").read_text().splitlines()
                if s.startswith("model name")
            ),
            None,
        )
        report = dict(
            seed=SEED,
            rounds=ROUNDS,
            architecture=platform.machine(),
            cpu=cpu,
            python=platform.python_version(),
            numpy=np.__version__,
            xsum=version("xsum"),
            flags=flags,
            compiler=subprocess.check_output([cc, "--version"], text=True).splitlines()[
                0
            ],
            native_sha256=kernels.SOURCE_SHA256,
            cases=[
                measure(kernels, split, n, family)
                for n in (1024, 16384, 100000, 1000000)
                for family in range(3)
            ],
        )
    json.dump(report, sys.stdout, indent=2, allow_nan=False)
    print()


if __name__ == "__main__":
    main()
