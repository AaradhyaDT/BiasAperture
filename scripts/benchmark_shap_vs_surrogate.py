"""Measure synthetic surrogate fits without inventing native SHAP measurements.

Historical native timing, memory and fidelity figures lack retained live evidence
in this runner. Their status is unavailable; no speedup is reported.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from bias_aperture.explainability import ShapExplainerEngine  # noqa: E402
from bias_aperture.schema import (  # noqa: E402
    AGE_LABELS,
    GENDER_LABELS,
    RACE_LABELS,
    MetricResult,
    SubjectRecord,
)


@dataclass(frozen=True)
class BenchmarkResult:
    name: str
    status: str
    num_samples: int
    total_time_seconds: float | None
    per_fit_seconds: float | None
    python_peak_memory_mb: float | None
    unit: str
    reason: str | None = None


def generate_synthetic_records(n: int = 1000) -> list[SubjectRecord]:
    """Create a tabular fixture; no images or real model predictions are created."""
    if not 30 <= n <= 10954:
        raise ValueError("Synthetic fixture must contain 30 to 10954 records")
    rng = np.random.default_rng(42)
    records = []
    for i in range(n):
        truth = str(rng.choice(GENDER_LABELS))
        predicted = (
            truth if rng.random() > 0.15 else ("Female" if truth == "Male" else "Male")
        )
        records.append(
            SubjectRecord(
                image_id=f"synthetic-fixture-{i}",
                race=str(rng.choice(RACE_LABELS)),
                gender=truth,
                age=str(rng.choice(AGE_LABELS)),
                true_label=truth,
                predicted_label=predicted,
            )
        )
    return records


def run_surrogate_benchmark(
    num_exemplars: int, total_records: int = 1000
) -> BenchmarkResult:
    """Measure repeated whole-fixture fits, not per-image attribution latency."""
    if not 1 <= num_exemplars <= 20:
        raise ValueError("Fit repetitions must be between 1 and 20")
    records = generate_synthetic_records(total_records)
    trigger = MetricResult(
        metric_name="demographic_parity_difference",
        subgroup="ALL",
        subgroup_sample_size=total_records,
        metric_value=0.20,
        ci_lower=0.10,
        ci_upper=0.30,
        p_value=0.001,
    )
    engine = ShapExplainerEngine()
    tracemalloc.start()
    started = time.perf_counter()
    try:
        for _ in range(num_exemplars):
            result = engine.explain_disparity(trigger, records=records)
            if not result.feature_attributions:
                raise RuntimeError(result.details)
        seconds = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return BenchmarkResult(
        name="Demographic logistic surrogate",
        status="measured_synthetic_fixture",
        num_samples=total_records,
        total_time_seconds=seconds,
        per_fit_seconds=seconds / num_exemplars,
        python_peak_memory_mb=peak / (1024 * 1024),
        unit=f"one complete fit over {total_records} synthetic tabular records",
    )


def run_native_shap_benchmark(num_exemplars: int) -> BenchmarkResult:
    """Native measurement is unavailable; importing SHAP is not an experiment."""
    return BenchmarkResult(
        name="Native image SHAP",
        status="unavailable",
        num_samples=num_exemplars,
        total_time_seconds=None,
        per_fit_seconds=None,
        python_peak_memory_mb=None,
        unit="image inference plus image attribution (not measured)",
        reason=(
            "No native image explainer, fixed checkpoint, images, hardware log or "
            "common fidelity target is executed by this script. Historical fixed "
            "timings and correlation claims are withdrawn."
        ),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--exemplars",
        type=int,
        default=1,
        help="Compatibility name for whole-fixture fit repetitions (1 to 20).",
    )
    parser.add_argument("--records", type=int, default=1000)
    parser.add_argument("--output", type=Path, help="Optional JSON evidence file.")
    args = parser.parse_args()
    payload = {
        "surrogate": asdict(run_surrogate_benchmark(args.exemplars, args.records)),
        "native": asdict(run_native_shap_benchmark(args.exemplars)),
        "speedup": None,
        "rank_correlation": None,
        "population_projection": None,
        "limitations": (
            "A synthetic whole-fit characterization is not a FairFace image "
            "benchmark. tracemalloc records Python allocations, not total process "
            "RAM, GPU memory or all native-library allocations."
        ),
    }
    output = json.dumps(payload, indent=2, allow_nan=False) + "\n"
    print(output, end="")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
