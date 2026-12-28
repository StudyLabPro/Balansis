"""Audit message costs in an ANU Genesis-1 visibility-v1 report offline."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from balansis.array import exact_sum, sum_sign
from benchmarks.native_sum_benchmarks import verify_sources

SEEDS = tuple(f"visibility-v1-{n:02d}" for n in range(1, 31))
SCHEMES = ("independent", "peer", "central")
MODES = ("partial", "full")
CREATED = 1203


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def count(value, maximum=CREATED):
    require(type(value) is int and 0 <= value <= maximum, "invalid integer counter")
    return value


def check_cell(row):
    require(count(row["created"]) == CREATED, "wrong workload")
    require(
        sum(count(row[k]) for k in ("accepted", "expired", "pending")) == CREATED,
        "inconsistent task counts",
    )
    count(row["loadAccepted"], min(700, row["accepted"]))
    messages = count(row["messages"], 4 * CREATED)
    counts = row["counts"]
    require(set(counts) == {"report", "assignment", "referral"}, "unknown message type")
    require(
        sum(count(v, messages) for v in counts.values()) == messages,
        "inconsistent message counts",
    )
    if row["scheme"] != "central":
        require(counts["report"] + counts["assignment"] == 0, "unexpected dispatch")
    if row["scheme"] != "peer" or row["visibility"] == "full":
        require(counts["referral"] == 0, "unexpected referral")

    exposure = row["exposure"]
    require(re.fullmatch("[0-9a-f]{64}", exposure["tasksHash"]), "bad tasks hash")
    require(re.fullmatch("[0-9a-f]{64}", row["configHash"]), "bad config hash")
    require(re.fullmatch("run-[0-9a-f]{32}", row["runId"]), "bad run id")
    retired = exposure["retired"]
    require(
        len(retired) == 3
        and len({r["id"] for r in retired}) == 3
        and all(
            isinstance(r["id"], str) and r["id"] and count(r["tick"]) == 300
            for r in retired
        ),
        "invalid withdrawals",
    )
    curve = row["curve"]
    require(len(curve) == 24, "incomplete cost curve")
    accepted = sent = 0
    for i, point in enumerate(curve, start=1):
        require(count(point["tick"]) == i * 25, "unexpected sampling tick")
        require(
            count(point["accepted"], row["accepted"]) >= accepted
            and count(point["messages"], messages) >= sent,
            "non-monotone curve",
        )
        accepted, sent = point["accepted"], point["messages"]
    require((accepted, sent) == (row["accepted"], messages), "inconsistent endpoint")


def panel(report):
    require(
        report["protocol"] == "visibility-v1" and report["primary"] == "partial",
        "unexpected protocol",
    )
    rows = report["rows"]
    require(
        isinstance(rows, list)
        and len(rows) == count(report["runs"]) == 180
        and count(report["seedPairs"]) == 30,
        "incomplete panel",
    )
    cells, matched, runs = {}, {}, set()
    for row in rows:
        seed, mode, scheme = row["seed"], row["visibility"], row["scheme"]
        key = seed, mode, scheme
        require(
            seed in SEEDS and mode in MODES and scheme in SCHEMES,
            "unknown panel identity",
        )
        check_cell(row)
        require(key not in cells and row["runId"] not in runs, "duplicate run")
        runs.add(row["runId"])
        cells[key] = row
        exposure = (row["configHash"], row["exposure"])
        require(matched.setdefault(seed, exposure) == exposure, "unpaired exposure")
    require(len({c for c, _ in matched.values()}) == len(SEEDS), "reused seed config")
    return cells


def checked_total(values):
    """All inputs and partial sums fit within binary64's exact integer range."""
    total = sum(values)
    sign = sum_sign(values, backend="native")
    if exact_sum(values, backend="native") != total or sign != (total > 0) - (
        total < 0
    ):
        raise ArithmeticError("Balansis and integer reductions disagree")
    return total, sign


def compare(cells, mode, published):
    arms = {}
    for name in SCHEMES:
        rows = [cells[seed, mode, name] for seed in SEEDS]
        curve = published["estimates"][name]["curve"]
        require(len(curve) == 24, "incomplete published curve")
        for i, point in enumerate(curve):
            require(count(point["tick"]) == (i + 1) * 25, "published tick mismatch")
            for field in ("accepted", "messages"):
                amount, _ = checked_total([row["curve"][i][field] for row in rows])
                require(
                    count(point[field], 30 * 4 * CREATED) == amount,
                    "curve total mismatch",
                )
        totals = {}
        for field in ("accepted", "messages"):
            total, _ = checked_total([row[field] for row in rows])
            require(
                count(published["estimates"][name][field], 30 * 4 * CREATED) == total,
                f"{mode}/{name} {field} total mismatch",
            )
            totals[field] = total
        arms[name] = totals

    def deltas(field):
        return [
            cells[s, mode, "peer"][field] - cells[s, mode, "independent"][field]
            for s in SEEDS
        ]

    accepted, messages = deltas("accepted"), deltas("messages")
    gain, gain_sign = checked_total(accepted)
    cost, _ = checked_total(messages)
    # Compare before any division. Zero or negative gain always fails.
    margin, margin_sign = checked_total(
        [10 * a - m for a, m in zip(accepted, messages)]
    )
    within = gain_sign > 0 and margin_sign >= 0
    if mode == "full":
        require(
            not any(accepted) and not any(messages), "full visibility control differs"
        )
    contrast = published["peerMinusIndependent"]
    require(
        all(type(v) is int for v in contrast["differences"])
        and contrast["differences"] == accepted,
        "paired difference mismatch",
    )
    for field, expected in (("extraAccepted", gain), ("extraMessages", cost)):
        require(
            type(contrast[field]) is int and contrast[field] == expected,
            f"{mode} {field} mismatch",
        )
    ratio = cost / gain if gain > 0 else None
    reported = contrast["messagesPerExtraCompletion"]
    require(
        (
            reported is None
            if ratio is None
            else type(reported) in (float, int) and reported == ratio
        ),
        "cost ratio mismatch",
    )
    return dict(
        totals=arms,
        extraAccepted=gain,
        extraMessages=cost,
        messagesPerExtraCompletion=ratio,
        allowanceMinusMessages=margin,
        withinBudget=within,
    )


def audit(report):
    cells = panel(report)
    kernels = verify_sources()
    results = {mode: compare(cells, mode, report[mode]) for mode in MODES}
    require(
        report["decision"]["withinBudget"] is results["partial"]["withinBudget"],
        "reported budget decision mismatch",
    )
    return dict(
        protocol="visibility-v1",
        runs=len(cells),
        checkedCurvePoints=len(MODES) * len(SCHEMES) * 24,
        seedPairs=len(SEEDS),
        kernel=kernels.EXACT_KERNEL,
        kernel_source_sha256=kernels.SOURCE_SHA256,
        **results,
    )


def unique_fields(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate JSON key")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        data = args.report.read_bytes()
        result = audit(json.loads(data, object_pairs_hook=unique_fields))
    except (
        OSError,
        KeyError,
        TypeError,
        ValueError,
        ArithmeticError,
        RuntimeError,
    ) as exc:
        parser.error(f"cannot verify report: {exc}")
    result["source_sha256"] = hashlib.sha256(data).hexdigest()
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
