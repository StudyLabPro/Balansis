"""
Accuracy Benchmarks for Balansis ACT vs Classical Methods

Этот модуль содержит тесты точности, сравнивающие теорию абсолютной компенсации
с классическими численными методами (float64, Decimal, Kahan summation).
"""

import json
import math
import platform
import statistics
import time
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any, Dict, List

import numpy as np

from balansis import AbsoluteValue, Compensator, Operations


class AccuracyBenchmark:
    """Бенчмарки точности для сравнения ACT с классическими методами."""

    def __init__(self):
        self.ops = Operations()
        self.compensator = Compensator()
        # Устанавливаем высокую точность для Decimal

    def create_test_data(self, size: int, scenario: str) -> List[float]:
        """Создает тестовые данные для различных сценариев."""
        if scenario == "catastrophic_cancellation":
            # Катастрофическое сокращение: большие числа с малой разностью
            base = 1e16
            return ([base, 1.0, -base, 2.0, -1.0] * (size // 5 + 1))[:size]

        elif scenario == "alternating_series":
            # Знакопеременный ряд
            return [(-1) ** i * (1.0 / (i + 1)) for i in range(size)]

        elif scenario == "small_large_mix":
            # Смесь очень малых и больших чисел
            data = []
            for i in range(size):
                if i % 2 == 0:
                    data.append(1e-15 * (i + 1))
                else:
                    data.append(1e10 * ((-1) ** (i // 2)))
            return data

        elif scenario == "geometric_series":
            # Геометрическая прогрессия
            ratio = 0.5
            return [ratio**i for i in range(size)]

        elif scenario == "harmonic_series":
            # Гармонический ряд
            return [1.0 / (i + 1) for i in range(size)]

        elif scenario == "catastrophic_near_zero":
            # Серия операций 1+eps, -1-eps вблизи нуля
            eps = 1e-15
            data = []
            for i in range(size):
                if i % 2 == 0:
                    data.append(1.0 + eps * (i + 1))
                else:
                    data.append(-1.0 - eps * i)
            return data

        elif scenario == "ill_conditioned_matrix":
            # Ill-conditioned matrix row sums (condition number > 1e10)
            np.random.seed(42)
            n = min(size, 100)
            U, _ = np.linalg.qr(np.random.randn(n, n))
            V, _ = np.linalg.qr(np.random.randn(n, n))
            singular_values = np.logspace(0, -10, n)
            A = U @ np.diag(singular_values) @ V.T
            b = np.random.randn(n)
            # Return the row-products as summation data
            return (A @ b).tolist()

        else:  # random
            np.random.seed(42)
            return np.random.uniform(-1000, 1000, size).tolist()

    def float64_sum(self, data: List[float]) -> float:
        """Python builtin sum (improved float summation since Python 3.12).

        The historical method key ``float64`` is retained for report consumers;
        it does not mean an explicit left-to-right reduction.
        """
        return sum(data)

    def naive_sum(self, data: List[float]) -> float:
        """Explicit left-to-right floating-point addition on every Python version."""
        total = 0.0
        for value in data:
            total += value
        return total

    def decimal_sum(self, data: List[float]) -> float:
        with localcontext() as context:
            context.prec = 50
            return float(sum((Decimal.from_float(float(x)) for x in data), Decimal(0)))

    def kahan_sum(self, data: List[float]) -> float:
        """Алгоритм Кахана для компенсированного сложения."""
        total = 0.0
        compensation = 0.0

        for value in data:
            y = value - compensation
            temp = total + y
            compensation = (temp - total) - y
            total = temp

        return total

    def act_sum(self, data: List[float]) -> float:
        """Сложение с использованием ACT."""
        absolute_data = []
        for val in data:
            if val >= 0:
                absolute_data.append(AbsoluteValue(magnitude=abs(val), direction=1))
            else:
                absolute_data.append(AbsoluteValue(magnitude=abs(val), direction=-1))

        result, _ = self.ops.sequence_sum(absolute_data)
        return result.to_float()

    def calculate_reference_value(self, data: List[float]) -> float:
        return float(sum((Fraction(float(x)) for x in data), Fraction()))

    def run_accuracy_test(self, size: int, scenario: str) -> Dict[str, Any]:
        """Запускает тест точности для заданного сценария."""
        data = self.create_test_data(size, scenario)
        reference = self.calculate_reference_value(data)

        # Тестируем различные методы
        methods = {
            "float64": self.float64_sum,
            "naive": self.naive_sum,
            "math_fsum": math.fsum,
            "numpy": lambda values: float(np.sum(values)),
            "decimal": self.decimal_sum,
            "kahan": self.kahan_sum,
            "act": self.act_sum,
        }

        results = {
            "scenario": scenario,
            "size": len(data),
            "requested_size": size,
            "reference_value": reference,
            "reference_contract": "exact rational sum of represented floats, rounded once",
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "method_labels": {"float64": "Python builtin sum", "naive": "left fold"},
            "methods": {},
        }

        for method_name, method_func in methods.items():
            try:
                start_time = time.perf_counter()
                result = method_func(data)
                end_time = time.perf_counter()

                absolute_error = abs(result - reference)
                relative_error = (
                    absolute_error / abs(reference)
                    if reference != 0
                    else (0.0 if absolute_error == 0 else float("inf"))
                )

                results["methods"][method_name] = {
                    "result": result,
                    "absolute_error": absolute_error,
                    "relative_error": relative_error,
                    "execution_time": end_time - start_time,
                    "log10_abs_error": (
                        math.log10(absolute_error)
                        if absolute_error > 0
                        else -float("inf")
                    ),
                    "log10_rel_error": (
                        math.log10(relative_error)
                        if relative_error > 0
                        else -float("inf")
                    ),
                }
            except Exception as e:
                results["methods"][method_name] = {
                    "error": str(e),
                    "result": None,
                    "absolute_error": float("inf"),
                    "relative_error": float("inf"),
                    "execution_time": 0,
                    "log10_abs_error": float("inf"),
                    "log10_rel_error": float("inf"),
                }

        return results

    def run_comprehensive_accuracy_suite(self) -> Dict[str, List[Dict[str, Any]]]:
        """Запускает полный набор тестов точности."""
        scenarios = [
            "catastrophic_cancellation",
            "catastrophic_near_zero",
            "ill_conditioned_matrix",
            "alternating_series",
            "small_large_mix",
            "geometric_series",
            "harmonic_series",
            "random",
        ]

        sizes = [100, 1000, 10000]

        results = {}

        for scenario in scenarios:
            results[scenario] = []
            print(f"Тестирование сценария: {scenario}")

            for size in sizes:
                print(f"  Размер данных: {size}")
                test_result = self.run_accuracy_test(size, scenario)
                results[scenario].append(test_result)

        return results

    def analyze_stability_patterns(self, data: List[float]) -> Dict[str, Any]:
        """Анализирует паттерны стабильности в данных."""
        # Конвертируем в AbsoluteValue
        absolute_data = []
        for val in data:
            if val >= 0:
                absolute_data.append(AbsoluteValue(magnitude=abs(val), direction=1))
            else:
                absolute_data.append(AbsoluteValue(magnitude=abs(val), direction=-1))

        # Анализ стабильности
        stability_score = self.compensator.analyze_stability(absolute_data)

        # Статистический анализ
        magnitudes = [abs(val) for val in data]

        analysis = {
            "stability_score": stability_score,
            "magnitude_stats": {
                "mean": statistics.mean(magnitudes),
                "median": statistics.median(magnitudes),
                "std_dev": statistics.stdev(magnitudes) if len(magnitudes) > 1 else 0,
                "min": min(magnitudes),
                "max": max(magnitudes),
                "range_ratio": (
                    max(magnitudes) / min(magnitudes)
                    if min(magnitudes) > 0
                    else float("inf")
                ),
            },
            "sign_changes": sum(
                1 for i in range(1, len(data)) if data[i] * data[i - 1] < 0
            ),
            "near_zero_count": sum(1 for val in data if abs(val) < 1e-10),
            "compensation_opportunities": 0,  # Будет вычислено ниже
        }

        # Подсчет возможностей компенсации
        compensation_count = 0
        for i in range(len(absolute_data)):
            for j in range(i + 1, len(absolute_data)):
                if (
                    absolute_data[i].direction != absolute_data[j].direction
                    and abs(absolute_data[i].magnitude - absolute_data[j].magnitude)
                    < 1e-10
                ):
                    compensation_count += 1

        analysis["compensation_opportunities"] = compensation_count

        return analysis

    def generate_accuracy_report(self, results: Dict[str, List[Dict[str, Any]]]) -> str:
        """Report measured errors, including ties and failures without ranking claims."""
        report = [
            "# Balansis summation accuracy",
            "",
            "Errors are measured against the correctly rounded exact rational sum "
            "of the represented input floats. Zero error means a match to that "
            "rounded reference, not exact real arithmetic.",
            "",
            "The legacy key `float64` means Python builtin `sum`; Python 3.12 "
            "improved its float summation. `naive` is an explicit left fold. "
            "Timings include each method's input conversion, when required.",
            "",
            "| Scenario | Size | Method | Absolute error | Relative error | Time (ms) |",
            "|---|---:|---|---:|---:|---:|",
        ]
        matches: Dict[str, int] = {}
        counts: Dict[str, int] = {}
        failures = []
        versions = set()
        for scenario, scenario_results in results.items():
            for test_result in scenario_results:
                size = test_result["size"]
                versions.add(
                    (
                        test_result.get("python_version", "unknown"),
                        test_result.get("numpy_version", "unknown"),
                    )
                )
                for name, value in test_result["methods"].items():
                    counts[name] = counts.get(name, 0) + 1
                    matches.setdefault(name, 0)
                    label = test_result.get("method_labels", {}).get(name, name)
                    if "error" in value:
                        failures.append(
                            f"{scenario}, size {size}, {label}: {value['error']}"
                        )
                        continue
                    if value["absolute_error"] == 0.0:
                        matches[name] += 1
                    report.append(
                        f"| {scenario} | {size} | {label} | "
                        f"{value['absolute_error']:.2e} | {value['relative_error']:.2e} | "
                        f"{value['execution_time'] * 1000:.3f} |"
                    )
        report.extend(
            [
                "",
                "## Matches to the rounded reference",
                "",
                "Ties count for every matching method; they do not establish superiority.",
            ]
        )
        for name in counts:
            label = "Python builtin sum" if name == "float64" else name
            report.append(f"- {label}: {matches[name]}/{counts[name]}")
        report.extend(["", "## Environment", ""])
        for python_version, numpy_version in sorted(versions):
            report.append(f"- Python {python_version}; NumPy {numpy_version}")
        if failures:
            report.extend(["", "## Failed measurements", "", *failures])
        report.extend(
            [
                "",
                "Choose methods using accuracy and timing on your workload. "
                "These measurements do not establish universal speedups, "
                "a fixed accuracy multiplier, or superiority over math.fsum.",
            ]
        )
        return "\n".join(report)

    def to_json(self, results: Dict[str, List[Dict[str, Any]]]) -> str:
        """Конвертирует результаты в JSON строку для CI парсинга."""
        return json.dumps(results, indent=2, default=str)

    def check_stability_threshold(
        self, results: Dict[str, List[Dict[str, Any]]], threshold: float = 1.0
    ) -> bool:
        """Compare measured errors to builtin sum; ties are ratio 1, never infinity.

        This optional comparison is not a correctness or CI acceptance gate.
        Use exact-reference absolute errors for regression acceptance instead.
        """
        if not math.isfinite(threshold) or threshold <= 0:
            raise ValueError("threshold must be finite and positive")
        for scenario_results in results.values():
            for test_result in scenario_results:
                methods = test_result["methods"]
                act = methods["act"]
                builtin = methods["float64"]
                if "error" in act or "error" in builtin:
                    return False
                act_error = act["absolute_error"]
                builtin_error = builtin["absolute_error"]
                if not (math.isfinite(act_error) and math.isfinite(builtin_error)):
                    return False
                ratio = (
                    1.0
                    if act_error == builtin_error
                    else float("inf") if act_error == 0.0 else builtin_error / act_error
                )
                if ratio < threshold:
                    return False
        return True


def main():
    """Основная функция для запуска бенчмарков точности."""
    print("Запуск бенчмарков точности Balansis ACT...")

    benchmark = AccuracyBenchmark()
    results = benchmark.run_comprehensive_accuracy_suite()

    # Генерируем отчет
    report = benchmark.generate_accuracy_report(results)

    # Сохраняем отчет
    with open("accuracy_benchmark_report.md", "w", encoding="utf-8") as f:
        f.write(report)

    print("Бенчмарки завершены. Отчет сохранен в accuracy_benchmark_report.md")

    return results


if __name__ == "__main__":
    main()
