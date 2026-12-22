from fractions import Fraction

from benchmarks.sensor_clock_study import channel, choose, score, stream


def test_replay_does_not_leak_sample_identity_or_fill_missing_slots():
    data = list(range(1200))
    plan, received, timing, errors = channel("test", data, 2, 60)
    k, phase, radius = plan
    assert k == 2 and radius == 6_100_000
    assert all(i % k == phase and x == i for i, x in received.items())
    assert timing["packets"] + timing["lost"] == timing["scheduled"] == 600
    assert timing["corrected_false"] > timing["false_pairs"] == 0
    assert len(received) == timing["paired"] < timing["packets"]
    assert max(error for _, error in errors) <= radius


def test_schedule_and_jitter_are_the_only_selection_signals():
    first = [(1, 0, 10), (2, 1, 5), (3, 1, 1)]
    rng = stream("test", "choice")
    assert choose("synchronized", first, 0, rng) == 0
    assert choose("synchronized", first, 1, rng) == 2
    assert choose("synchronized", first, 3, rng) == 1
    assert choose("scheduled", first, 0, rng) == 0
    assert {choose("random", first, 0, rng) for _ in range(100)} == {0, 1, 2}


def test_equal_query_cost_and_known_resolution_counts():
    plan = [(1, 0, 1), (2, 0, 2), (3, 0, 3)]
    values = [4] * 64
    full = dict(enumerate(values))
    exact = list(map(Fraction, values))
    for copies, resolved in (([full, full, full], 2), ([{}, {}, {}], 0)):
        result = score("test", exact, values, plan, copies)
        assert result["initial_decided"] == result["positive"] == 0
        for policy in ("synchronized", "random", "scheduled"):
            assert result[policy + "_messages"] == 8
            assert result[policy + "_resolved"] == resolved
            assert result[policy + "_wrong"] == 0


def test_time_summary_reduces_nanoseconds_before_conversion():
    from benchmarks.sensor_clock_study import timing

    actual = timing({"packets": 3}, [(20, 2), (13, 3), (24, 9)])
    assert actual["raw_abs_ms"]["mean"] == 57 / 3_000_000
    assert actual["corrected_abs_ms"]["mean"] == 14 / 3_000_000
