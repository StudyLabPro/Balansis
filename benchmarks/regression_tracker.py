"""
Regression Tracker for Balansis Benchmarks

Compares current benchmark results against a stored baseline.
Fails (exit code 1) if regression exceeds threshold.
Updates baseline with --update flag.

Usage:
    python -m benchmarks.regression_tracker [--update]
"""

import argparse
import json
import math
import platform
import os
import sys
import time
from typing import Any, Dict

import numpy as np

from balansis import __version__
from benchmarks.accuracy_benchmarks import AccuracyBenchmark
from benchmarks.linalg_benchmarks import LinalgBenchmark

BASELINES_PATH = os.path.join(os.path.dirname(__file__), "baselines.json")
REGRESSION_THRESHOLD = 0.05  # 5%


def load_baselines(path: str = BASELINES_PATH) -> Dict[str, Any]:
    """Load baseline values from JSON file."""
    if not os.path.exists(path):
        print(f"WARNING: Baselines file not found at {path}")
        return {}
    with open(path, "r") as f:
        return json.load(f)


def save_baselines(data: Dict[str, Any], path: str = BASELINES_PATH) -> None:
    """Save baseline values to JSON file."""
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print(f"Baselines saved to {path}")


def run_accuracy_benchmarks() -> Dict[str, float]:
    """Run accuracy benchmarks and extract key metrics."""
    bench = AccuracyBenchmark()

    metrics: Dict[str, float] = {}

    for scenario, size in (
        ("catastrophic_cancellation", 1000),
        ("catastrophic_near_zero", 1000),
        ("ill_conditioned_matrix", 100),
    ):
        result = bench.run_accuracy_test(size, scenario)
        act = result["methods"]["act"]
        if "error" in act:
            raise RuntimeError(
                f"Accuracy measurement failed: {scenario}: {act['error']}"
            )
        metrics[f"{scenario}_absolute_error_act"] = act["absolute_error"]

    return metrics


def run_linalg_benchmarks() -> Dict[str, float]:
    """Run linalg benchmarks and extract key metrics."""
    bench = LinalgBenchmark(sizes=[10, 50])
    results = bench.run_all()

    metrics: Dict[str, float] = {}

    # GEMM reconstruction error (smallest size for speed)
    if results["gemm"]:
        metrics["gemm_reconstruction_error_act"] = results["gemm"][0][
            "act_reconstruction_error"
        ]

    # SVD reconstruction error
    if results["svd"]:
        metrics["svd_reconstruction_error_act"] = results["svd"][0][
            "act_reconstruction_error"
        ]

    # QR orthogonality error
    if results["qr"]:
        metrics["qr_orthogonality_error_act"] = results["qr"][0][
            "act_orthogonality_error"
        ]

    return metrics


def compare_metrics(
    current: Dict[str, float],
    baseline: Dict[str, float],
    threshold: float = REGRESSION_THRESHOLD,
) -> list:
    """Compare current metrics against baseline.

    Returns list of regression descriptions (empty = no regressions).
    For stability_ratio metrics, higher is better (regression = decrease).
    For error metrics, lower is better (regression = increase).
    """
    if not math.isfinite(threshold) or threshold < 0:
        raise ValueError("threshold must be finite and nonnegative")
    regressions = []
    for key in sorted(current.keys() | baseline.keys()):
        if key not in current or key not in baseline:
            regressions.append(f"MISSING METRIC: {key} in current result or baseline")
            continue
        current_val, baseline_val = current[key], baseline[key]
        if not math.isfinite(current_val) or not math.isfinite(baseline_val):
            regressions.append(
                f"INVALID METRIC: {key}: {baseline_val} -> {current_val}"
            )
            continue
        if current_val < 0 or baseline_val < 0:
            regressions.append(f"INVALID METRIC: {key}: negative error or ratio")
            continue
        if "stability_ratio" in key:
            regressed = current_val < baseline_val * (1 - threshold)
        else:
            # Includes zero -> positive error; a zero baseline is not skipped.
            regressed = current_val > baseline_val * (1 + threshold)
        if regressed:
            regressions.append(
                f"REGRESSION: {key}: {baseline_val:.6g} -> {current_val:.6g}"
            )

    return regressions


class RegressionTracker:
    """Track benchmark regressions against stored baselines."""

    def __init__(self, baselines_path: str = BASELINES_PATH):
        self.baselines_path = baselines_path

    def run(self, update: bool = False) -> int:
        """Run benchmarks, compare with baselines, return exit code."""
        print("=" * 60)
        print("Balansis Regression Tracker")
        print("=" * 60)

        baselines = load_baselines(self.baselines_path)

        print("\nRunning accuracy benchmarks...")
        accuracy_metrics = run_accuracy_benchmarks()
        print("Running linalg benchmarks...")
        linalg_metrics = run_linalg_benchmarks()

        current = {
            "accuracy": accuracy_metrics,
            "linalg": linalg_metrics,
        }

        print("\n--- Current Metrics ---")
        for category, metrics in current.items():
            print(f"\n  [{category}]")
            for k, v in metrics.items():
                print(f"    {k}: {v:.6g}")

        if update:
            new_baselines = {
                "schema_version": 2,
                "baseline_kind": "measured",
                "version": __version__,
                "python_version": platform.python_version(),
                "numpy_version": np.__version__,
                "timestamp": time.strftime("%Y-%m-%d"),
                "accuracy": accuracy_metrics,
                "linalg": linalg_metrics,
            }
            save_baselines(new_baselines, self.baselines_path)
            print("\nBaselines updated successfully.")
            return 0

        if not baselines:
            print(
                "\nNo baselines found. Run with --update to create initial baselines."
            )
            return 1

        if baselines.get("schema_version") != 2:
            print(
                "Baseline schema is obsolete; review new exact-reference metrics "
                "before running --update."
            )
            return 1

        # Compare
        all_regressions = []
        for category in ["accuracy", "linalg"]:
            regressions = compare_metrics(
                current[category], baselines.get(category, {})
            )
            all_regressions.extend(regressions)

        print("\n--- Comparison Results ---")
        if not all_regressions:
            print("  All metrics within acceptable range.")
            return 0

        for r in all_regressions:
            print(f"  {r}")
        total_failures = len(all_regressions)
        print(f"\n  {total_failures} failure(s) detected.")
        return 1


def main():
    parser = argparse.ArgumentParser(description="Balansis Regression Tracker")
    parser.add_argument(
        "--update",
        action="store_true",
        help="Update baselines with current benchmark results",
    )
    args = parser.parse_args()

    tracker = RegressionTracker()
    sys.exit(tracker.run(update=args.update))


if __name__ == "__main__":
    main()
