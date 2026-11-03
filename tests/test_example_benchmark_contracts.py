"""Guard user-facing benchmark claims against ties and missing evidence."""

import json
import math

import pytest

from benchmarks.accuracy_benchmarks import AccuracyBenchmark
from benchmarks.claim_closure_benchmarks import scenario_exact_product_dot
from benchmarks.linalg_benchmarks import error_ratio
from benchmarks.regression_tracker import (
    RegressionTracker,
    compare_metrics,
    load_baselines,
    run_accuracy_benchmarks,
)


def test_accuracy_report_counts_ties_without_inventing_superiority():
    benchmark = AccuracyBenchmark()
    result = benchmark.run_accuracy_test(10, "catastrophic_near_zero")
    assert result["methods"]["act"]["absolute_error"] == 0.0
    assert result["methods"]["math_fsum"]["absolute_error"] == 0.0
    assert result["methods"]["act"]["relative_error"] == 0.0
    report = benchmark.generate_accuracy_report({"near_zero": [result]})
    assert "Ties count for every matching method" in report
    assert "act: 1/1" in report
    assert "math_fsum: 1/1" in report
    assert "Python builtin sum" in report
    assert "infx" not in report
    assert not benchmark.check_stability_threshold(
        {"near_zero": [result]}, threshold=10
    )


def test_benchmark_reports_real_sum_baselines_and_product_residual():
    benchmark = AccuracyBenchmark()
    values = [1e16, 1.0, -1e16]
    assert benchmark.naive_sum(values) == 0.0
    assert benchmark.float64_sum(values) == sum(values)
    assert benchmark.act_sum(values) == math.fsum(values) == 1.0
    dot = scenario_exact_product_dot()
    assert dot["balansis_dot"] == dot["expected_exact_rounded"] == -(2.0**-54)
    assert dot["fsum_rounded_products"] == 0.0


def test_regression_metrics_use_reference_accuracy_instead_of_relative_superiority():
    metrics = run_accuracy_benchmarks()
    assert len(metrics) == 3
    assert all(name.endswith("absolute_error_act") for name in metrics)
    assert all(value == 0.0 for value in metrics.values())


@pytest.mark.parametrize("value", [1e-30, float("inf"), float("nan")])
def test_regression_checker_rejects_loss_of_zero_error_or_nonfinite_result(value):
    assert compare_metrics({"error": value}, {"error": 0.0})


def test_regression_checker_rejects_missing_measurements_and_accepts_equal_errors():
    assert compare_metrics({}, {"error": 0.0})
    assert compare_metrics({"error": 0.0}, {})
    assert compare_metrics({"error": 0.0}, {"error": 0.0}) == []
    assert error_ratio(0.0, 0.0) == error_ratio(1e-12, 1e-12) == 1.0


@pytest.mark.parametrize("missing_category", ["accuracy", "linalg"])
def test_regression_tracker_rejects_missing_baseline_category(
    tmp_path, capsys, missing_category
):
    baseline = load_baselines()
    baseline.pop(missing_category)
    path = tmp_path / "incomplete-baseline.json"
    path.write_text(json.dumps(baseline))

    assert RegressionTracker(str(path)).run() == 1
    assert "MISSING METRIC" in capsys.readouterr().out
