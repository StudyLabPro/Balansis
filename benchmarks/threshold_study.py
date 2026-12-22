"""Paired threshold tests. See threshold-protocol.md for the frozen design."""

import argparse
import hashlib
import json
import math
import os
import platform
import random
import struct
import sys
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from balansis.array import exact_sum, sum_array, sum_sign
from benchmarks.native_sum_benchmarks import ROOT, source_hash, verify_sources

LENGTHS = (32, 512, 8192)
BANDS = (2, 12, 32, 72)
LIMIT_NS = 2_000_000
THRESHOLD = 1.0
ROUNDS = 9


def series(n, b, r, seed):
    rng = random.Random(seed)
    level = (r // 2) % 5
    if r % 2 == 0:
        weights = [1, 1 << b]
        weights.extend(1 << rng.randrange(b + 1) for _ in range(n - 2))
        numerator = (31, 32, 32, 32, 33)[level]
        denominator = 32 * sum(weights)
        values = [weight * numerator / denominator for weight in weights]
    else:
        largest = 2.0**b
        values = [largest, -largest]
        for _ in range(n // 2 - 2):
            exponent = rng.randrange(b)
            value = math.ldexp(1 + rng.getrandbits(20) / 2**20, exponent)
            values.extend((value, -value))
        residual = (
            -17 / 32,
            math.nextafter(-0.5, -1),
            -0.5,
            math.nextafter(-0.5, 0),
            -15 / 32,
        )[level]
        values.extend((1.5, residual))
    rng.shuffle(values)
    ratio = max(map(abs, values)) / min(map(abs, values))
    if not 2 ** (b - 1) <= ratio <= 2 ** (b + 2):
        raise ArithmeticError("input outside its magnitude band")
    return tuple(values)


def corpus():
    for split, indices in (("development", range(20)), ("held_out", range(20, 30))):
        for i, n in enumerate(LENGTHS):
            for j, b in enumerate(BANDS):
                for r in indices:
                    seed = 202612220000 + 10000 * i + 100 * j + r
                    attrs = dict(
                        split=split,
                        seed=seed,
                        length=n,
                        band=b,
                        family="cancellation" if r % 2 else "positive",
                    )
                    yield attrs, series(n, b, r, seed)


def reference(values):
    """Check Fraction conversion independently by decoding IEEE 754 fields."""
    exact = sum(map(Fraction, values), Fraction())
    units = 0
    for value in values:
        (bits,) = struct.unpack(">Q", struct.pack(">d", value))
        exponent = (bits >> 52) & 2047
        mantissa = bits & ((1 << 52) - 1)
        if exponent:
            mantissa = (mantissa + (1 << 52)) << (exponent - 1)
        units += -mantissa if bits >> 63 else mantissa
    if Fraction(units, 1 << 1074) != exact:
        raise ArithmeticError("reference disagreement")
    return exact


def native(values, threshold):
    return (
        exact_sum(values, backend="native"),
        sum_sign(values + (-threshold,), backend="native") > 0,
    )


def compensated(values, threshold):
    estimate = sum_array(values, backend="native")[0].to_float()
    return estimate, estimate > threshold


def direct(values, threshold):
    estimate = math.fsum(values)
    return estimate, estimate > threshold


def centred(values, threshold):
    return math.fsum(values), math.fsum(values + (-threshold,)) > 0


METHODS = {
    "balansis": native,
    "fsum": direct,
    "fsum_centred": centred,
    "balansis_compensated": compensated,
}


def measure(values, threshold, methods, seed):
    exact = reference(values)
    expected = exact > threshold
    outputs = {}
    for name, run in methods.items():
        estimate, decision = run(values, threshold)
        if (
            type(estimate) is not float
            or not math.isfinite(estimate)
            or type(decision) is not bool
        ):
            raise ValueError("expected a finite float estimate and a Boolean decision")
        outputs[name] = dict(
            estimate=estimate,
            decision=decision,
            abs_error=float(abs(Fraction(estimate) - exact)),
            ns=[],
        )
    rng = random.Random(seed)
    order = list(methods)
    for _ in range(ROUNDS):
        rng.shuffle(order)
        for name in order:
            run = methods[name]
            start = perf_counter_ns()
            result = run(values, threshold)
            elapsed = perf_counter_ns() - start
            row = outputs[name]
            if result != (row["estimate"], row["decision"]):
                raise ArithmeticError(f"unstable output from {name}")
            row["ns"].append(elapsed)
    return dict(exact=str(exact), expected=expected, methods=outputs)


def summary(rows):
    results = {}
    for name in rows[0]["methods"]:
        measurements = [r["methods"][name] for r in rows]
        errors = [m["abs_error"] for m in measurements]
        misses = sum(r["expected"] and not r["methods"][name]["decision"] for r in rows)
        alarms = sum(not r["expected"] and r["methods"][name]["decision"] for r in rows)
        results[name] = dict(
            misses=misses,
            false_alarms=alarms,
            wrong=misses + alarms,
            median_abs_error=median(errors),
            max_abs_error=max(errors),
            median_ns=median(median(m["ns"]) for m in measurements),
        )
    return dict(
        windows=len(rows), positives=sum(r["expected"] for r in rows), methods=results
    )


def gate(rows, budget_ns):
    groups = {
        str(n): summary([r for r in rows if r["length"] == n])
        for n in sorted({r["length"] for r in rows})
    }
    overall = summary(rows)
    methods = overall["methods"]
    eligible = {
        name: all(g["methods"][name]["median_ns"] <= budget_ns for g in groups.values())
        for name in methods
    }
    controls = [
        key for key in ("fsum", "fsum_centred", "incumbent") if eligible.get(key)
    ]
    wins = (
        eligible["balansis"]
        and bool(controls)
        and all(
            methods["balansis"]["wrong"] < methods[name]["wrong"] for name in controls
        )
    )
    return dict(
        overall=overall,
        by_length=groups,
        budget_ns=budget_ns,
        within_budget=eligible,
        controls=controls,
        strict_win=wins,
    )


def partner_study(values, *, window, threshold, budget_ns, incumbent):
    """Private use only. Supply the partner's own callable. No files are written."""
    if (
        type(window) is not int
        or window <= 0
        or not len(values)
        or len(values) % window
    ):
        raise ValueError("expected complete windows of the agreed length")
    if type(budget_ns) is not int or budget_ns <= 0 or not callable(incumbent):
        raise ValueError("the partner must supply a budget and an incumbent method")
    if (
        type(threshold) is not float
        or not math.isfinite(threshold)
        or any(type(v) is not float or not math.isfinite(v) for v in values)
    ):
        raise ValueError("provide the recorded finite binary64 inputs and threshold")
    metadata = environment()
    methods = {**METHODS, "incumbent": incumbent}
    rows = [
        dict(
            length=window,
            start=i,
            **measure(tuple(values[i : i + window]), threshold, methods, 20261222 + i),
        )
        for i in range(0, len(values), window)
    ]
    return dict(
        environment=metadata,
        threshold=threshold,
        windows=rows,
        decision=gate(rows, budget_ns),
    )


def environment():
    kernels = verify_sources()
    threads = {
        key: os.environ.get(key)
        for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
    }
    if set(threads.values()) != {"1"} or len(os.sched_getaffinity(0)) != 1:
        raise RuntimeError("pin one CPU and set all three thread counts to 1")
    files = [
        str(p.relative_to(ROOT)) for p in sorted((ROOT / "balansis").rglob("*.py"))
    ]
    return dict(
        python=sys.version,
        architecture=platform.machine(),
        system=platform.system(),
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        affinity=sorted(os.sched_getaffinity(0)),
        threads=threads,
        packages={
            p: version(p) for p in ("balansis", "balansis-kernels", "numpy", "pydantic")
        },
        kernel=kernels.EXACT_KERNEL,
        kernel_source_sha256=kernels.SOURCE_SHA256,
        binary_sha256=hashlib.sha256(Path(kernels.__file__).read_bytes()).hexdigest(),
        package_sha256=source_hash(ROOT, files),
        study_sha256=source_hash(
            ROOT, ["benchmarks/threshold_study.py", "benchmarks/threshold-protocol.md"]
        ),
    )


def aggregate(rows):
    primary = [r for r in rows if r["split"] == "held_out" and r["order"] == "original"]
    return dict(
        threshold=THRESHOLD,
        series=len(rows) // 2,
        paired_orders=len(rows),
        decision=gate(primary, LIMIT_NS),
        held_out_cells=[
            dict(
                length=n,
                band=b,
                **summary([r for r in primary if r["length"] == n and r["band"] == b]),
            )
            for n in LENGTHS
            for b in BANDS
        ],
        by_order={
            split: {
                order: summary(
                    [r for r in rows if r["split"] == split and r["order"] == order]
                )
                for order in ("original", "reversed")
            }
            for split in ("development", "held_out")
        },
        order_flips={
            name: sum(
                a["methods"][name]["decision"] != b["methods"][name]["decision"]
                for a, b in zip(rows[::2], rows[1::2])
            )
            for name in METHODS
        },
        partner="Pending held-out readings, incumbent, threshold, window and limit",
    )


def synthetic():
    for attrs, values in corpus():
        for index, data in enumerate((values, values[::-1])):
            digest = hashlib.sha256(struct.pack(f">{len(data)}d", *data)).hexdigest()
            yield dict(
                **attrs,
                order=("original", "reversed")[index],
                sha256=digest,
                **measure(data, THRESHOLD, METHODS, 2 * attrs["seed"] + index),
            )


def replay(path, metadata):
    """Recompute estimates and decisions, then audit the archived timing summaries."""
    report = json.loads((path / "report.json").read_text())
    cases = (path / "cases.jsonl").read_bytes()
    if hashlib.sha256(cases).hexdigest() != report["cases_sha256"]:
        raise ValueError("case digest mismatch")
    for key in ("kernel_source_sha256", "package_sha256", "study_sha256"):
        if report["environment"][key] != metadata[key]:
            raise ValueError(f"source mismatch for {key}")
    rows = [json.loads(line) for line in cases.splitlines()]
    for archived, fresh in zip(rows, synthetic(), strict=True):
        for name in METHODS:
            samples = archived["methods"][name]["ns"]
            if len(samples) != ROUNDS or any(
                type(n) is not int or n <= 0 for n in samples
            ):
                raise ValueError("invalid recorded timing")
            fresh["methods"][name]["ns"] = samples
        if fresh != archived:
            raise ValueError(f"replay mismatch for seed {fresh['seed']}")
    for key, value in aggregate(rows).items():
        if report[key] != value:
            raise ValueError(f"summary mismatch for {key}")
    print(f"Verified {len(rows)} ordered inputs with both reference calculations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--output", type=Path, help="new results directory")
    choice.add_argument("--export-inputs", type=Path, help="new synthetic JSONL file")
    choice.add_argument("--verify", type=Path, help="replay a recorded synthetic run")
    args = parser.parse_args()
    if args.export_inputs:
        with args.export_inputs.open("x") as stream:
            for attrs, data in corpus():
                print(json.dumps({**attrs, "original": data}), file=stream)
        return
    metadata = environment()
    if args.verify:
        replay(args.verify, metadata)
        return
    args.output.mkdir()
    cases = args.output / "cases.jsonl"
    rows = list(synthetic())
    with cases.open("x") as stream:
        for row in rows:
            print(json.dumps(row, allow_nan=False, separators=(",", ":")), file=stream)
    report = dict(
        environment=metadata,
        cases_sha256=hashlib.sha256(cases.read_bytes()).hexdigest(),
        **aggregate(rows),
    )
    (args.output / "report.json").write_text(
        json.dumps(report, allow_nan=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
