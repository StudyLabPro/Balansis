"""Paired threshold decisions after one fixed-length exchange."""

import argparse
import csv
import gzip
import io
import json
import math
from datetime import date
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from balansis import bounded_sum
from balansis.array import SumBounds
from benchmarks.bounded_sum_study import masks, require
from benchmarks.genesis_costs import MODES, SCHEMES, check_cell

POWER_SHA = "9f84b46ade8a2d8e1286ec4b2b6c2987a45a755c59f263be3b3b3d10dfbda3ff"
POLICIES = ("precision", "retry", "mixed")
QUARTERS = ("quarter", "burst", "peaks")


def power_windows(path):
    """Take all scheduled windows with 24 reference values, including ties."""
    require(sha256(path.read_bytes()).hexdigest() == POWER_SHA, "power ZIP digest")
    windows = {}
    with ZipFile(path) as archive:
        with archive.open("household_power_consumption.txt") as raw:
            rows = csv.reader(io.TextIOWrapper(raw, encoding="ascii"), delimiter=";")
            require(next(rows)[2] == "Global_active_power", "power column")
            for row in rows:
                when, time, power = row[:3]
                if not when.endswith("/2010"):
                    continue
                hour, minute, second = map(int, time.split(":"))
                if hour % 3 or minute >= 24:
                    continue
                d, m, y = map(int, when.split("/"))
                key = f"power/{date(y, m, d).isoformat()}/{hour:02}"
                slots = windows.setdefault(key, {})
                require(second == 0 and minute not in slots, "ambiguous clock")
                slots[minute] = None if power in ("", "?") else Fraction(power)
    require(len(windows) == 330 * 8, "incomplete calendar")
    complete = []
    for name, slots in sorted(windows.items()):
        if len(slots) == 24 and None not in slots.values():
            complete.append(("power_kw", name, [slots[i] for i in range(24)], 1))
    return complete, len(windows) - len(complete)


def genesis_windows(rows):
    seeds = {f"balansis-bits-v1-{i:02}" for i in range(1, 7)}
    remaining = {(s, v, p) for s in seeds for v in MODES for p in SCHEMES}
    paired, runs = {}, set()
    for row in rows:
        check_cell(row)
        key = row["seed"], row["visibility"], row["scheme"]
        require(key in remaining and row["runId"] not in runs, "unpaired cell")
        remaining.remove(key)
        runs.add(row["runId"])
        pair = row["configHash"], row["exposure"]
        require(paired.setdefault(key[0], pair) == pair, "different exposures")
        for field, cutoff in (("accepted", Fraction(19, 10)), ("messages", 2)):
            counts = [0] + [p[field] for p in row["curve"]]
            values = [Fraction(b - a, 25) for a, b in zip(counts, counts[1:])]
            yield field, "/".join((*key, field)), values, cutoff
    require(
        not remaining and len({k for k, _ in paired.values()}) == 6, "missing seeds"
    )


def packet_plan(lost, policy):
    """Ascending received indices, followed by ascending retransmit indices."""
    missing = sorted(lost)
    require(len(missing) == 6 and set(missing) <= set(range(24)), "invalid losses")
    if policy == "precision":
        extra, retry = 2, 0
    elif policy == "mixed":
        extra, retry = 1, 3
    else:
        require(policy == "retry", "invalid policy")
        extra, retry = 0, 6
    plan = [(i, extra) for i in range(24) if i not in lost and extra]
    plan.extend((i, 6) for i in missing[:retry])
    require(sum(width for _, width in plan) == 36, "payload mismatch")
    return plan


def exchange(initial, source, policy, sequence):
    """Pack request and reply and decode using only the receiver's state."""
    holes = {i for i, slot in enumerate(initial) if slot is None}
    mask = sum(1 << i for i in holes)
    request = (mask << 8 | POLICIES.index(policy) << 6 | sequence).to_bytes(4, "big")

    # Sender sees the source bins and the 32-bit request only.
    word = int.from_bytes(request, "big")
    lost = {i for i in range(24) if word & 1 << (i + 8)}
    reply = word & 15
    for i, width in packet_plan(lost, POLICIES[word >> 6 & 3]):
        bits = source[i] >> (2 if i in lost else 2 - width)
        reply = reply << width | bits & ((1 << width) - 1)
    frame = reply.to_bytes(5, "big")

    # Receiver appends the suffix to the old code or fills a missing slot.
    result = list(initial)
    payload = int.from_bytes(frame, "big")
    for i, width in reversed(packet_plan(holes, policy)):
        code, size = initial[i] or (0, 0)
        result[i] = (code << width | payload & ((1 << width) - 1), size + width)
        payload >>= width
    require(payload == sequence & 15, "reply header")
    return result, 8 * (len(request) + len(frame))


def certify(slots, originals, target, limit):
    """Group compatible sensor bounds, auditing each group at 1/8 resolution."""
    groups = {}
    lo = hi = missing = 0
    for slot, value in zip(slots, originals, strict=True):
        if slot is None:
            groups.setdefault(6, []).append(math.nan)
            hi += 256
            missing += 1
            continue
        code, width = slot
        step = 256 >> width
        require(
            width in (6, 7, 8) and code == min(int(value * 8 / step), 2**width - 1),
            "decoded bin",
        )
        lo += code * step
        hi += (code + 1) * step
        groups.setdefault(width, []).append((code + 0.5) * 32 / (1 << width))
    parts = [
        bounded_sum(items, minimum=0, maximum=32, absolute_error=16 / (1 << width))
        for width, items in groups.items()
    ]
    # All sums are small dyadics exactly representable in binary64.
    total = SumBounds(*(sum(values) for values in zip(*parts)))
    require(total.missing == missing, "missing count")
    require(total.lower == lo / 8 and total.upper == hi / 8, "endpoints")
    require(total.observed_sum == (lo + hi - 256 * missing) / 16, "point sum")
    require(total.lower <= target <= total.upper, "containment")
    actual = target > limit
    answer = total.exceeds(limit)
    expected = True if lo / 8 > limit else False if hi / 8 <= limit else None
    require(answer is expected and (answer is None or actual == answer), "decision")
    return {
        "lower": total.lower,
        "upper": total.upper,
        "decision": answer,
        "point_error": (total.observed_sum > limit) != actual,
    }


def evaluate(field, name, values, cutoff):
    require(len(values) == 24 and all(0 <= x <= 32 for x in values), "sensor bounds")
    limit = float(cutoff * 24)
    truth = sum(values)
    codes = [min(int(x * 8), 255) for x in values]
    lost_sets = masks(name, values)
    for pattern in ("complete", *QUARTERS):
        lost = lost_sets[pattern]
        slots = [None if i in lost else (c >> 2, 6) for i, c in enumerate(codes)]
        initial = certify(slots, values, truth, limit)
        record = {
            "field": field,
            "id": name,
            "mask": pattern,
            "mask_sha256": sha256(bytes(i in lost for i in range(24))).hexdigest(),
            "target": str(truth),
            "threshold": limit,
            "positive": truth > limit,
            "initial": initial,
            "bits": 0,
            "results": {},
        }
        if lost and initial["decision"] is None:
            for policy in POLICIES:
                seq = sha256(name.encode()).digest()[0] & 63
                updated, bits = exchange(slots, codes, policy, seq)
                require(bits == 72, "exchange length")
                result = certify(updated, values, truth, limit)
                require(
                    initial["lower"]
                    <= result["lower"]
                    <= result["upper"]
                    <= initial["upper"],
                    "non-nested",
                )
                record["bits"] = bits
                record["results"][policy] = result
        yield record


def metrics(rows, policy=None):
    out = [r["results"].get(policy, r["initial"]) for r in rows]
    undecided = sum(x["decision"] is None for x in out)
    return {
        "certified": len(rows) - undecided,
        "abstentions": undecided,
        "certificate_errors": sum(
            x["decision"] is not None and x["decision"] != r["positive"]
            for x, r in zip(out, rows)
        ),
        "point_errors": sum(x["point_error"] for x in out),
    }


def summarize(rows, *, compare=True):
    initial = metrics(rows)
    result = {
        "cases": len(rows),
        "positive": sum(r["positive"] for r in rows),
        "initial": initial,
    }
    if not compare:
        return result
    exchanges = [r["results"] for r in rows if r["bits"]]
    require(len(exchanges) == initial["abstentions"], "incomplete pair")
    result["extra_bits_per_arm"] = sum(r["bits"] for r in rows)
    for policy in POLICIES:
        stats = metrics(rows, policy)
        stats["resolved"] = initial["abstentions"] - stats["abstentions"]
        result[policy] = stats
    for a, b in (("precision", "retry"), ("retry", "precision")):
        result[a + "_only"] = sum(
            x[a]["decision"] is not None and x[b]["decision"] is None for x in exchanges
        )
    require(
        result["retry_only"] - result["precision_only"]
        == result["retry"]["resolved"] - result["precision"]["resolved"],
        "paired difference",
    )
    return result


def run(power, genesis, output):
    windows, excluded = power_windows(power)
    raw = genesis.read_bytes()
    cells = json.loads(raw)
    records = [*windows, *genesis_windows(cells)]
    require(len({x[1] for x in records}) == len(records), "duplicate record")
    cases = [row for record in records for row in evaluate(*record)]
    report = {
        "protocol": "bit-budget-v1",
        "power_zip_sha256": POWER_SHA,
        "excluded_power_windows": excluded,
        "genesis_runs": len(cells),
        "genesis_rows_sha256": sha256(raw).hexdigest(),
        "genesis_events": sum(c["events"] for c in cells),
        "per_exchange_bits": 72,
        "records": len(records),
        "cases": len(cases),
        "sources": {},
    }
    for field in ("power_kw", "accepted", "messages"):
        panel = [r for r in cases if r["field"] == field]
        groups = {
            key: summarize(
                [r for r in panel if r["mask"] == key], compare=key != "complete"
            )
            for key in ("complete", *QUARTERS)
        }
        groups["pooled"] = summarize([r for r in panel if r["mask"] in QUARTERS])
        require(
            groups["pooled"]["cases"] == 3 * groups["complete"]["cases"] > 0,
            "unpaired panel",
        )
        report["sources"][field] = groups
    payload = b"".join((json.dumps(r, sort_keys=True) + "\n").encode() for r in cases)
    report["ledger_sha256"] = sha256(payload).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    with (output / "cases.jsonl.gz").open("wb") as file:
        with gzip.GzipFile(filename="", fileobj=file, mode="wb", mtime=0) as ledger:
            ledger.write(payload)
    (output / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="ascii"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("power", "genesis", "output"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
