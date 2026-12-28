"""Synthetic contract cases only. An experiment requires the ANU report."""

import json

import pytest

from benchmarks.genesis_costs import audit, panel, unique_fields


def example(gain=1, cost=10):
    rows = []
    report = dict(
        protocol="visibility-v1",
        primary="partial",
        seedPairs=30,
        runs=180,
        decision={"withinBudget": gain > 0 and cost <= 10 * gain},
        rows=rows,
    )
    for mode in ("partial", "full"):
        delta, extra = (gain, cost) if mode == "partial" else (0, 0)
        totals = {}
        for scheme, solved, sent in (
            ("independent", 900, 0),
            ("central", 920, 600),
            ("peer", 900 + delta, extra),
        ):
            totals[scheme] = dict(
                accepted=30 * solved,
                messages=30 * sent,
                curve=[
                    dict(
                        tick=25 * k,
                        accepted=30 * (solved * k // 24),
                        messages=30 * (sent * k // 24),
                    )
                    for k in range(1, 25)
                ],
            )
            for i in range(1, 31):
                rows.append(
                    dict(
                        seed=f"visibility-v1-{i:02d}",
                        scheme=scheme,
                        visibility=mode,
                        runId=f"run-{len(rows):032x}",
                        configHash=f"{i:064x}",
                        exposure=dict(
                            tasksHash=f"{100+i:064x}",
                            retired=[dict(id=f"a{j}", tick=300) for j in range(3)],
                        ),
                        created=1203,
                        pending=3,
                        expired=1200 - solved,
                        accepted=solved,
                        messages=sent,
                        loadAccepted=500,
                        counts=dict(
                            report=sent if scheme == "central" else 0,
                            assignment=0,
                            referral=sent if scheme == "peer" else 0,
                        ),
                        curve=[
                            dict(
                                tick=25 * k,
                                accepted=solved * k // 24,
                                messages=sent * k // 24,
                            )
                            for k in range(1, 25)
                        ],
                    )
                )
        report[mode] = dict(
            estimates=totals,
            peerMinusIndependent=dict(
                differences=[delta] * 30,
                extraAccepted=30 * delta,
                extraMessages=30 * extra,
                messagesPerExtraCompletion=extra / delta if delta > 0 else None,
            ),
        )
    return report


@pytest.mark.parametrize(
    "gain,cost,within",
    [(1, 10, True), (1, 11, False), (0, 0, False), (-1, 3, False), (2, 17, True)],
)
def test_native_budget_decision(gain, cost, within):
    pytest.importorskip("_balansis_kernels")
    data = example(gain, cost)
    data["rows"].reverse()
    result = audit(data)
    assert result["runs"] == 180
    assert result["checkedCurvePoints"] == 144
    assert result["full"]["withinBudget"] is False
    assert result["partial"]["withinBudget"] is within
    assert result["partial"]["allowanceMinusMessages"] == 30 * (10 * gain - cost)


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows.pop(),
        lambda rows: rows.__setitem__(1, rows[0]),
        lambda rows: rows[1].update(runId=rows[0]["runId"]),
        lambda rows: rows[0].update(seed="visibility-v1-31"),
        lambda rows: rows[0]["exposure"].update(tasksHash="a" * 64),
        lambda rows: rows[0]["exposure"]["retired"][0].update(tick=301),
        lambda rows: rows[0].update(configHash="b" * 64),
        lambda rows: rows[0].update(accepted=900.0),
        lambda rows: rows[0].update(messages=False),
        lambda rows: rows[0].update(pending=2),
        lambda rows: rows[0].update(messages=2**53 + 1),
        lambda rows: rows[0]["counts"].update(assignment=1),
        lambda rows: rows[0]["curve"][-1].update(accepted=899),
    ],
)
def test_inconsistent_panel_is_rejected(change):
    data = example()
    change(data["rows"])
    with pytest.raises(ValueError):
        panel(data)


def test_native_check_detects_corrupt_published_budget_and_totals():
    pytest.importorskip("_balansis_kernels")
    data = example()
    data["decision"]["withinBudget"] = False
    with pytest.raises(ValueError, match="budget decision"):
        audit(data)
    data["full"]["estimates"]["central"]["curve"][5]["messages"] += 1
    with pytest.raises(ValueError, match="curve total"):
        audit(data)
    data["partial"]["estimates"]["peer"]["messages"] += 1
    with pytest.raises(ValueError, match="messages total"):
        audit(data)


def test_repeated_fields_are_ambiguous():
    with pytest.raises(ValueError, match="duplicate JSON key"):
        json.loads(
            '{"counts":{"messages":1,"messages":2}}', object_pairs_hook=unique_fields
        )
