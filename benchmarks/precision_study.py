"""Recheck the stage two decisions from ten down to zero fraction bits."""

import argparse
import gzip
import json
import math
from hashlib import sha256
from pathlib import Path

from balansis import bounded_sum
from benchmarks.bounded_sum_study import cttc, genesis, masks, require

STAGE_TWO = Path(__file__).parent / "results/bounded-sum-20261222/cases.jsonl.gz"
PRIOR_DIGEST = "1346cc52f4d7d4d2413eb646f34d78867e6971f602edf370b051e5cb029daf12"
INPUTS_DIGEST = "f47308539c6d0ae9434defdebdf99232131e735789e6ab0fa52d89fd21fecee5"
LEVELS = range(10, -1, -1)


def quantize(xs, bits):
    """Round ratios directly and independently at every resolution."""
    scale = 1 << bits
    codes = [round(x * scale) for x in xs]
    for x, code in zip(xs, codes):
        gap = 2 * abs(x.numerator * scale - code * x.denominator)
        require(gap <= x.denominator, "outside half step")
        require(gap < x.denominator or code % 2 == 0, "incorrect tie")
    return codes


def measure(codes, scale, mask, maximum, total, threshold):
    """Audit the library by summing integer endpoint codes in half steps."""
    readings = [
        math.nan if gap else k / scale for k, gap in zip(codes, mask, strict=True)
    ]
    bound = bounded_sum(
        readings, minimum=0, maximum=maximum, absolute_error=0.5 / scale
    )
    present = [k for k, gap in zip(codes, mask) if not gap]
    missing = len(codes) - len(present)
    units = 2 * scale
    lo = sum(max(0, 2 * k - 1) for k in present)
    hi = sum(min(units * maximum, 2 * k + 1) for k in present)
    hi += units * maximum * missing
    require(bound.lower * units == lo and bound.upper * units == hi, "endpoints")
    require(bound.missing == missing, "missing count")
    require(bound.observed_sum * scale == sum(present), "point sum")
    require(lo <= total * units <= hi, "containment")
    decision = bound.exceeds(threshold)
    actual = total > threshold
    require(decision is None or decision == actual, "incorrect certificate")
    return {
        **bound._asdict(),
        "above": actual,
        "decision": decision,
        "zero_fill_error": (bound.observed_sum > threshold) != actual,
    }


def sweep(record, prior):
    field, key, xs, maximum, native, ratio = record
    require(all(0 <= x <= maximum for x in xs), "outside receiver range")
    digest = sha256(key.encode()).hexdigest()
    threshold = float(ratio * len(xs))
    total = sum(xs)
    conditions = []
    for kind, lost in masks(key, xs).items():
        mask = bytes(i in lost for i in range(len(xs)))
        observed_exact = total - sum(xs[i] for i in sorted(lost))
        conditions.append((kind, mask, observed_exact))
    for bits in LEVELS:
        scale = 1 << bits
        codes = quantize(xs, bits)
        for kind, mask, observed_exact in conditions:
            case = {
                "field": field,
                "record_sha256": digest,
                "mask": kind,
                "mask_sha256": sha256(mask).hexdigest(),
                "count": len(xs),
                "exact_total": str(total),
                "threshold": threshold,
                **measure(codes, scale, mask, maximum, total, threshold),
            }
            if scale == native:
                require(case == next(prior, None), "stage two replay mismatch")
            yield {
                **case,
                "bits": bits,
                "exact_received": str(observed_exact),
                "exact_zero_fill_error": (observed_exact > threshold) != case["above"],
            }


def counts(rows, previous):
    decided = [r for r in rows if r["decision"] is not None]
    errors = [r for r in rows if r["zero_fill_error"]]
    metrics = {
        "cases": len(rows),
        "above": sum(r["above"] for r in rows),
        "certified": len(decided),
        "abstained": len(rows) - len(decided),
        "wrong_certificates": sum(r["decision"] != r["above"] for r in decided),
        "point_misses": sum(r["above"] for r in errors),
        "point_false_alarms": sum(not r["above"] for r in errors),
        "rounding_added_errors": sum(not r["exact_zero_fill_error"] for r in errors),
        "rounding_removed_errors": sum(
            r["exact_zero_fill_error"] and not r["zero_fill_error"] for r in rows
        ),
    }
    if previous is not None:
        pairs = [(previous[r["record_sha256"], r["mask"]], r["decision"]) for r in rows]
        metrics["lost"] = sum(a is not None and b is None for a, b in pairs)
        metrics["regained"] = sum(a is None and b is not None for a, b in pairs)
    return metrics


def summary(rows):
    complete = [r for r in rows if r["mask"] == "complete"]
    report = {
        "first_wrong_point": next((r for r in complete if r["zero_fill_error"]), None),
        "first_abstention": next((r for r in complete if r["decision"] is None), None),
        "first_wrong_certificate": next(
            (
                r
                for r in rows
                if r["decision"] is not None and r["decision"] != r["above"]
            ),
            None,
        ),
        "levels": [],
    }
    previous = None
    for bits in LEVELS:
        level = [r for r in rows if r["bits"] == bits]
        groups = {}
        for row in level:
            groups.setdefault(row["mask"], []).append(row)
        groups["partial"] = [r for r in level if 0 < r["missing"] < r["count"]]
        report["levels"].append(
            {"bits": bits, **{k: counts(v, previous) for k, v in groups.items()}}
        )
        previous = {(r["record_sha256"], r["mask"]): r["decision"] for r in level}
        require(len(previous) == len(level), "duplicate record and mask")
    return report


def tie_control():
    from fractions import Fraction

    value = Fraction(257, 128)
    results = [
        measure(quantize([value], b), 1 << b, [False], 32, value, 2.0) for b in (7, 6)
    ]
    require(results[0]["decision"] is True, "fine tie control")
    require(
        results[1]["decision"] is None and results[1]["zero_fill_error"], "coarse tie"
    )
    return dict(zip(("7", "6"), results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("genesis", type=Path)
    parser.add_argument("uwt", type=Path)
    parser.add_argument("cttc", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inputs = args.uwt / "papers/notes/uwb/SHA256SUMS"
    require(sha256(inputs.read_bytes()).hexdigest() == INPUTS_DIGEST, "UWB manifest")
    data = STAGE_TWO.read_bytes()
    require(sha256(data).hexdigest() == PRIOR_DIGEST, "stage two digest")
    prior = map(json.loads, gzip.decompress(data).splitlines())
    anu = [r for record in genesis(args.genesis) for r in sweep(record, prior)]
    uwb = [r for record in cttc(args.uwt, args.cttc) for r in sweep(record, prior)]
    require(next(prior, None) is None, "incomplete replay")
    require(len(anu) == 360 * 66 and len(uwb) == 233 * 66, "incomplete panels")
    # Stable sort retains the original record and mask order for ties.
    both = anu + uwb
    for rows in (anu, uwb, both):
        rows.sort(key=lambda r: -r["bits"])
    raw = "".join(json.dumps(r, allow_nan=False) + "\n" for r in both).encode()
    report = {
        "protocol": "precision-v1",
        "stage_two_sha256": PRIOR_DIGEST,
        "uncompressed_cases_sha256": sha256(raw).hexdigest(),
        "cases": len(both),
        "tie_control": tie_control(),
        "genesis": summary(anu),
        "cttc": summary(uwb),
        "paired": summary(both),
    }
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "cases.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    (args.output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
