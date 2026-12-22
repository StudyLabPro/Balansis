"""Replay the predeclared loss study without tuning on the results."""

import argparse
import gzip
import json
import math
import runpy
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from balansis import bounded_sum
from benchmarks.genesis_costs import panel

PRIOR = Path(__file__).parent / "results/genesis-costs-20261222.json"
READER = "16b286a7ad787a2931493dfdd813e9cb38ca7f60f481dc38cc98a28c5f1b608d"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def genesis(path):
    """Verify the same report used for the earlier communications audit."""
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    require(digest == json.loads(PRIOR.read_bytes())["source_sha256"], "ANU digest")
    for key, row in sorted(panel(json.loads(raw)).items()):
        for counter, limit in (("accepted", Fraction(19, 10)), ("messages", 2)):
            values = [0] + [point[counter] for point in row["curve"]]
            rates = [Fraction(y - x, 25) for x, y in zip(values, values[1:])]
            yield counter, "/".join((*key, counter)), rates, 32, 64, limit


def cttc(root, data):
    """Use UWT's pinned, standalone CTTC reader with downloads disabled."""
    reader = root / "modeling/src/uwt_modeling/uwb.py"
    require(sha256(reader.read_bytes()).hexdigest() == READER, "UWT reader digest")
    uwb = runpy.run_path(str(reader))
    paths = [p for p in uwb["inputs"](data, False) if p.suffix == ".rar"]
    require(len(paths) == 62, "incomplete CTTC archive list")
    samples = 0
    for path in paths:
        rows = uwb["csv_rows"](path)
        groups, rejected = uwb["groups"](rows)
        ids = sorted({r.split(",")[5] for r in rows if r.strip()})
        scenario = path.name.split("_")[1].removeprefix("Scenario")
        require(len(groups) == len(uwb["WALLS"][scenario]), "missing radio")
        require(not rejected and len(groups) == len(ids), "invalid capture")
        for radio, readings in zip(ids, groups):
            samples += len(readings)
            ranges = [Fraction(float(x)) for x in readings]
            yield "ranges_m", f"{path.name}/{radio}", ranges, 64, 16, 5
    require(samples == 361248, "sample count mismatch")


def masks(key, samples):
    indices = range(len(samples))
    order = sorted(indices, key=lambda i: sha256(f"{key}/{i}".encode()).digest())
    peak = sorted(indices, key=lambda i: -samples[i])
    k = len(samples) // 4
    start = (len(samples) - k) // 2
    return {
        "complete": set(),
        "one": {order[0]},
        "quarter": set(order[:k]),
        "burst": set(range(start, start + k)),
        "peaks": set(peak[:k]),
        "all": set(indices),
    }


def verify(values, maximum, error, truth, limit):
    """Separate rational oracle for the entire feasible set and realized sum."""
    result = bounded_sum(values, minimum=0, maximum=maximum, absolute_error=error)
    require(
        result
        == bounded_sum(values[::-1], minimum=0, maximum=maximum, absolute_error=error),
        "order dependence",
    )
    received = [Fraction(x) for x in values if not math.isnan(x)]
    missing = len(values) - len(received)
    radius = Fraction(error)
    lo = sum(max(0, x - radius) for x in received)
    hi = sum(min(maximum, x + radius) for x in received) + maximum * missing
    require(result.observed_sum == float(sum(received)), "observed sum")
    require(result.missing == missing, "missing count")
    require(result.lower <= lo <= truth <= hi <= result.upper, "containment")
    require(math.nextafter(result.lower, math.inf) > lo, "loose lower endpoint")
    require(math.nextafter(result.upper, -math.inf) < hi, "loose upper endpoint")
    actual = truth > limit
    outcome = result.exceeds(limit)
    require(outcome is None or outcome == actual, "false certificate")
    return {
        **result._asdict(),
        "above": actual,
        "decision": outcome,
        "zero_fill_error": (result.observed_sum > limit) != actual,
    }


def trials(records):
    for field, name, values, maximum, scale, threshold in records:
        require(all(0 <= x <= maximum for x in values), "outside sensor limits")
        readings = [round(x * scale) / scale for x in values]
        error = 0.5 / scale
        require(
            all(abs(x - Fraction(y)) <= error for x, y in zip(values, readings)),
            "quantization limit",
        )
        total = sum(values)
        limit = float(threshold * len(values))
        record = sha256(name.encode()).hexdigest()
        for kind, lost in masks(name, values).items():
            mask = bytes(i in lost for i in range(len(values)))
            received = [math.nan if gap else x for x, gap in zip(readings, mask)]
            yield {
                "field": field,
                "record_sha256": record,
                "mask": kind,
                "mask_sha256": sha256(mask).hexdigest(),
                "count": len(values),
                "exact_total": str(total),
                "threshold": limit,
                **verify(received, maximum, error, total, limit),
            }


def stress():
    cases = misses = failed = 0
    for sign in (-1, 1):
        for k in range(1, 513):
            small = sign * k * math.ulp(0.0)
            truth = sign + Fraction(small)
            result = bounded_sum([sign, small], minimum=-2, maximum=2)
            require(result.observed_sum == float(truth), "nearest sum")
            cases += 1
            failed += not result.lower <= truth <= result.upper
            require(math.nextafter(result.lower, math.inf) > truth, "stress lower")
            require(math.nextafter(result.upper, -math.inf) < truth, "stress upper")
            misses += result.observed_sum != truth
    require(not failed, "stress containment")
    return {"cases": cases, "nearest_misses": misses, "interval_misses": failed}


def summarize(rows):
    n = len(rows)
    decisions = [r for r in rows if r["decision"] is not None]
    positives = sum(r["decision"] for r in decisions)
    return {
        "cases": n,
        "above": positives,
        "at_or_below": len(decisions) - positives,
        "abstentions": n - len(decisions),
        "mean_width_per_reading": math.fsum(
            (r["upper"] - r["lower"]) / r["count"] for r in rows
        )
        / n,
        "zero_fill_errors": sum(r["zero_fill_error"] for r in rows),
        "certificate_errors": sum(r["decision"] != r["above"] for r in decisions),
    }


def study(records):
    rows = list(trials(records))
    names = {r["record_sha256"] for r in rows}
    require(len(names) * 6 == len(rows) > 0, "incomplete or duplicate records")
    groups = {}
    for row in rows:
        groups.setdefault(row["mask"], []).append(row)
    summary = {
        "records": len(names),
        "samples": sum(r["count"] for r in groups["complete"]),
        "all_masks": summarize(rows),
        "by_mask": {key: summarize(values) for key, values in groups.items()},
        "with_partial_loss": summarize(
            [r for r in rows if 0 < r["missing"] < r["count"]]
        ),
        "containment_failures": sum(
            not r["lower"] <= Fraction(r["exact_total"]) <= r["upper"] for r in rows
        ),
    }
    return summary, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("genesis", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--uwt", type=Path)
    parser.add_argument("--cttc", type=Path)
    args = parser.parse_args()
    if bool(args.uwt) != bool(args.cttc):
        parser.error("--uwt and --cttc are required together")
    primary, rows = study(genesis(args.genesis))
    partial = primary["with_partial_loss"]
    require(partial["abstentions"] < partial["cases"], "no useful primary decision")
    report = {
        "protocol": "bounded-sum-v1",
        "genesis_sha256": json.loads(PRIOR.read_bytes())["source_sha256"],
        "genesis": primary,
        "cttc": None,
        "stress": stress(),
    }
    if args.cttc:
        report["cttc"], extra = study(cttc(args.uwt, args.cttc))
        report["cttc"]["reader_sha256"] = READER
        rows.extend(extra)
    data = "".join(json.dumps(r, allow_nan=False) + "\n" for r in rows).encode()
    report["uncompressed_cases_sha256"] = sha256(data).hexdigest()
    encoded = json.dumps(report, indent=2, allow_nan=False) + "\n"
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "cases.jsonl.gz").write_bytes(gzip.compress(data, mtime=0))
    (args.output / "report.json").write_text(encoded, encoding="utf-8")


if __name__ == "__main__":
    main()
