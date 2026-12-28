"""Paired simulation on measured CTTC ranges. See sensor-clock-protocol.md."""

import argparse
import gzip
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random

import numpy as np

from balansis import bounded_sum
from balansis.clock import ClockCalibration
from benchmarks.bounded_sum_study import READER, cttc, require

MS = 1_000_000  # integer nanoseconds
PERIOD = 10 * MS
BEACON = MS // 10
WINDOW = 32
POLICIES = ("initial", "random", "scheduled", "synchronized")


def stream(name, purpose):
    seed = sha256(f"clock-v1/{name}/{purpose}".encode()).digest()
    return Random(int.from_bytes(seed, "big"))


def check_match(clock, stamp, match):
    """Independent integer cross-products for the rational interpolation."""
    start, end = clock.local_start, clock.local_end
    den = end - start
    numerator = (end - stamp) * clock.reference_start
    numerator += (stamp - start) * clock.reference_end
    require(match.time == Fraction(numerator, den), "time correction")
    step, error = PERIOD * den, den * (clock.beacon_error + clock.sample_error)
    candidate = (2 * numerator + step) // (2 * step)
    residual = abs(numerator - candidate * step)
    unique = residual <= error < step - residual
    require(match.slot == (candidate if unique else None), "unique pairing")
    return candidate


def channel(name, data, stride, jitter):
    rng = stream(name, f"channel-{stride}")
    phase = rng.randrange(stride)
    offset = MS * rng.choice((-37, -23, -12, 12, 23, 37))
    ppm = rng.choice((-500, -100, 100, 500))

    def local(time):
        return offset + time + (time * ppm) // MS

    start, end = -20 * MS, len(data) * PERIOD + 20 * MS
    clock = ClockCalibration(
        local(start),
        local(end),
        start + rng.randint(-1, 1) * BEACON,
        end + rng.randint(-1, 1) * BEACON,
        BEACON,
        jitter * BEACON,
    )
    counts = Counter()
    errors = []
    replies = {}
    for i in range(phase, len(data), stride):
        counts["scheduled"] += 1
        if rng.random() < 0.1:
            counts["lost"] += 1
            continue
        truth = i * PERIOD
        stamp = local(truth + rng.randint(-jitter, jitter) * BEACON)
        match = clock.match(stamp, PERIOD)
        nearest = check_match(clock, stamp, match)
        residual = abs(match.time - truth)
        require(residual <= match.radius, "timestamp outside claimed radius")
        counts["packets"] += 1
        counts["raw_false"] += (stamp + PERIOD // 2) // PERIOD != i
        counts["corrected_false"] += nearest != i
        errors.append((abs(stamp - truth), round(residual)))
        if match.slot is not None:
            counts["paired"] += 1
            counts["false_pairs"] += match.slot != i
            require(match.slot not in replies, "duplicate slot")
            replies[match.slot] = data[i]
    require(counts["false_pairs"] == 0, "incorrect certified pair")
    counts["error_ns"] = sum(error for _, error in errors)
    return (stride, phase, clock.radius), replies, counts, errors


def choose(policy, schedule, slot, rng):
    """The selector cannot inspect packet availability or values."""
    if policy == "random":
        return rng.randrange(len(schedule))
    eligible = [i for i, (k, phase, _) in enumerate(schedule) if slot % k == phase]
    if policy == "scheduled":
        return rng.choice(eligible)
    if policy == "synchronized":
        return min(eligible, key=lambda i: schedule[i][2])
    raise ValueError("unknown query policy")


def score(name, originals, data, schedule, channels):
    generators = {p: stream(name, p) for p in POLICIES}
    counts = Counter()
    for start in range(0, len(data) - WINDOW + 1, WINDOW):
        gap = generators["initial"].randrange(WINDOW - 1)
        truth = sum(originals[start : start + WINDOW])
        counts["windows"] += 1
        counts["positive"] += truth > 160
        for policy in POLICIES:
            values = data[start : start + WINDOW]
            for j in (gap, gap + 1):
                values[j] = math.nan
                if policy != "initial":
                    slot = start + j
                    i = choose(policy, schedule, slot, generators[policy])
                    values[j] = channels[i].get(slot, math.nan)
                    counts[policy + "_messages"] += 2
                    counts[policy + "_recovered"] += not math.isnan(values[j])
            bounds = bounded_sum(values, minimum=0, maximum=64, absolute_error=1 / 32)
            require(bounds.lower <= truth <= bounds.upper, "window containment")
            result = bounds.exceeds(160)
            counts[policy + "_decided"] += result is not None
            counts[policy + "_wrong"] += result is not None and result != (truth > 160)
            require(counts[policy + "_wrong"] == 0, "wrong decision")
            if policy == "initial":
                initial = result
            else:
                require(initial is None or initial == result, "lost decision")
                counts[policy + "_resolved"] += initial is None and result is not None
    return counts


def timing(counts, errors):
    raw, corrected = np.array(errors, dtype=np.int64).T
    require(len(raw) == counts["packets"], "incomplete timing data")
    result = dict(counts)
    for key, values in (("raw", raw), ("corrected", corrected)):
        result[key + "_abs_ms"] = {
            # Reduce integer nanoseconds before conversion to milliseconds.
            "mean": int(values.sum()) / (MS * len(values)),
            "p95": float(np.quantile(values, 0.95)) / MS,
            "max": int(values.max()) / MS,
        }
    return result


def metrics(c):
    """Pooled rates, also defined on arrays of bootstrap sums."""
    result = {
        "mean_abs_ms": c["error_ns"] / (MS * c["packets"]),
        "raw_false_pct": 100 * c["raw_false"] / c["packets"],
        "corrected_false_pct": 100 * c["corrected_false"] / c["packets"],
        "paired_pct": 100 * c["paired"] / c["packets"],
    }
    abstentions = c["windows"] - c["initial_decided"]
    for p in POLICIES:
        result[p + "_decided_pct"] = 100 * c[p + "_decided"] / c["windows"]
        if p != "initial":
            result[p + "_resolved_pct"] = 100 * c[p + "_resolved"] / abstentions
    for p in ("random", "scheduled"):
        diff = c["synchronized_resolved"] - c[p + "_resolved"]
        result["gain_over_" + p + "_pp"] = 100 * diff / abstentions
    return result


def intervals(clusters):
    files = list(clusters.values())
    keys = sorted({key for row in files for key in row})
    table = np.array([[row[k] for k in keys] for row in files], dtype=np.int64)
    rng = np.random.Generator(np.random.PCG64(20261222))
    draws = rng.integers(len(files), size=(10_000, len(files)))
    totals = np.zeros((len(draws), len(keys)), dtype=np.int64)
    for indices in draws.T:
        totals += table[indices]
    rates = metrics(dict(zip(keys, totals.T)))
    return {key: np.quantile(x, [0.025, 0.975]).tolist() for key, x in rates.items()}


def study(records):
    counts = defaultdict(Counter)
    errors = defaultdict(list)
    clusters = defaultdict(Counter)
    rows = []
    windows = Counter()
    for _, name, originals, *_ in records:
        archive, _ = name.split("/")
        data = [round(x * 16) / 16 for x in originals]
        jitter = [5, 26, 60]
        stream(name, "jitter").shuffle(jitter)
        schedule, channels, details = [], [], []
        for k, limit in enumerate(jitter, 1):
            plan, replies, cell, residuals = channel(name, data, k, limit)
            schedule.append(plan)
            channels.append(replies)
            details.append({"schedule": plan, "counts": dict(cell)})
            counts[k].update(cell)
            errors[k].extend(residuals)
            clusters[archive].update(cell)
        decisions = score(name, originals, data, schedule, channels)
        windows.update(decisions)
        clusters[archive].update(decisions)
        rows.append(
            dict(
                archive=archive,
                record_sha256=sha256(name.encode()).hexdigest(),
                samples=len(data),
                channels=details,
                decisions=dict(decisions),
            )
        )
    require(len(rows) == 233 and len(clusters) == 62, "incomplete dataset")
    require(windows["windows"] == 11_189, "wrong window count")
    for p in POLICIES[1:]:
        require(windows[p + "_messages"] == 44_756, "unequal traffic")
    pooled = Counter()
    for c in counts.values():
        pooled.update(c)
    return {
        "protocol": "sensor-clock-v1",
        "status": "preliminary",
        "stage_one_partner_comparison": "pending",
        "source": "CTTC 2022 DOI 10.5281/zenodo.5996710, simulated clocks and replicas",
        "reader_sha256": READER,
        "archives": len(clusters),
        "records": len(rows),
        "samples": sum(r["samples"] for r in rows),
        "timing": timing(pooled, [e for group in errors.values() for e in group]),
        "by_stride": {k: timing(counts[k], errors[k]) for k in counts},
        "decisions": dict(windows),
        "rates": metrics({**pooled, **windows}),
        "paired_file_bootstrap_95": intervals(clusters),
    }, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uwt", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report, rows = study(cttc(args.uwt, args.data))
    raw = "".join(json.dumps(row, allow_nan=False) + "\n" for row in rows).encode()
    report["uncompressed_records_sha256"] = sha256(raw).hexdigest()
    result = json.dumps(report, indent=2, allow_nan=False) + "\n"
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "records.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    (args.output / "report.json").write_text(result, encoding="utf-8")


if __name__ == "__main__":
    main()
