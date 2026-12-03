"""
Integration tests for Fairness Backends and CrossValidationOrchestrator (WP4).
"""

from __future__ import annotations

import numpy as np
import pytest

from bias_aperture.fairness.backends import (
    AIF360Backend,
    CrossValidationOrchestrator,
    FairlearnBackend,
)
from bias_aperture.schema import SubjectRecord


def test_fairlearn_and_aif360_backends_on_replicated_matrix() -> None:
    # 8-record known-answer block replicated x8 (n=64, 32 White, 32 Black)
    single_block = [
        ("White", "1", "1"),
        ("White", "1", "1"),
        ("White", "0", "1"),
        ("White", "0", "0"),
        ("Black", "1", "0"),
        ("Black", "1", "1"),
        ("Black", "0", "0"),
        ("Black", "0", "0"),
    ]

    records: list[SubjectRecord] = []
    for block_idx in range(8):
        for rec_idx, (race, true_lbl, pred_lbl) in enumerate(single_block):
            records.append(
                SubjectRecord(
                    image_id=f"img_{block_idx}_{rec_idx}",
                    race=race,  # type: ignore[arg-type]
                    gender="Female",
                    age="20-29",
                    true_label=true_lbl,
                    predicted_label=pred_lbl,
                )
            )

    orchestrator = CrossValidationOrchestrator(
        backends=[FairlearnBackend(), AIF360Backend()]
    )
    results, divergences = orchestrator.run(records, protected_attr="race")

    assert len(divergences) == 0  # Perfect consensus across harmonized backends
    assert len(results) > 0

    # Locate the ALL summary rows
    summary_map = {r.metric_name: r for r in results if r.subgroup == "ALL"}
    assert "demographic_parity_difference" in summary_map
    assert summary_map["demographic_parity_difference"].metric_value == pytest.approx(
        0.500, abs=1e-3
    )
    assert summary_map["equal_opportunity_difference"].metric_value == pytest.approx(
        0.500, abs=1e-3
    )
    assert summary_map["equalized_odds_difference"].metric_value == pytest.approx(
        0.500, abs=1e-3
    )
    assert summary_map["disparate_impact_ratio"].metric_value == pytest.approx(
        0.333, abs=1e-3
    )


def test_subgroup_sample_size_guard_in_backend() -> None:
    # Subgroup with n < 30 should yield insufficient_sample=True and metric_value=None
    records = [
        SubjectRecord(
            image_id=f"img_{i}",
            race="White" if i < 40 else "Black",  # Black has only 5 records (< 30)
            gender="Female",
            age="20-29",
            true_label="1",
            predicted_label="1",
        )
        for i in range(45)
    ]

    backend = FairlearnBackend()
    results = backend.evaluate(records, protected_attr="race")

    black_rows = [r for r in results if r.subgroup == "Black"]
    assert len(black_rows) > 0
    for r in black_rows:
        assert r.insufficient_sample is True
        assert r.metric_value is None


def test_requested_bootstrap_budget_reaches_subgroup_intervals(monkeypatch) -> None:
    import bias_aperture.fairness.backend_adapters as backend_module

    records = [
        SubjectRecord(
            image_id=f"img_{i}",
            race="White" if i < 40 else "Black",
            gender="Female",
            age="20-29",
            true_label=str(i % 2),
            predicted_label=str((i // 2) % 2),
        )
        for i in range(80)
    ]
    requested_budgets: list[int] = []

    def fake_ci(*args, n_resamples=1000, **kwargs):
        requested_budgets.append(n_resamples)
        return 0.1, 0.2

    monkeypatch.setattr(backend_module, "compute_stratified_bootstrap_ci", fake_ci)
    monkeypatch.setattr(backend_module, "compute_subgroup_bootstrap_ci", fake_ci)

    FairlearnBackend().evaluate(
        records, protected_attr="race", n_bootstrap_resamples=1250
    )

    assert requested_budgets
    assert set(requested_budgets) == {1250}


def test_summary_bootstrap_is_invariant_when_ineligible_group_is_added(
    monkeypatch,
) -> None:
    import bias_aperture.fairness.backend_adapters as backend_module

    observed_args: list[np.ndarray] = []

    def fake_ci(y_true, y_pred, sensitive, *args, **kwargs):
        observed_args.append(sensitive.copy())
        return 0.1, 0.2

    monkeypatch.setattr(backend_module, "compute_stratified_bootstrap_ci", fake_ci)

    base = [
        SubjectRecord(
            image_id=f"base_{i}",
            race="A" if i < 40 else "B",
            gender="Female",
            age="20-29",
            true_label=str(i % 2),
            predicted_label=str((i // 2) % 2),
        )
        for i in range(80)
    ]
    added = base + [
        SubjectRecord(
            image_id=f"ineligible_{i}",
            race="C",
            gender="Female",
            age="20-29",
            true_label="1",
            predicted_label="1",
        )
        for i in range(20)
    ]

    FairlearnBackend().evaluate(base, protected_attr="race")
    FairlearnBackend().evaluate(added, protected_attr="race")

    assert len(observed_args) >= 2
    assert set(observed_args[0].tolist()) == {"A", "B"}
    assert set(observed_args[-1].tolist()) == {"A", "B"}


@pytest.mark.parametrize("n", [29, 30, 31, 40])
def test_aif360_single_group_and_sample_size_edges(n: int) -> None:
    records = [
        SubjectRecord(
            image_id=f"img_{i}",
            race="Only",
            gender="Female",
            age="20-29",
            true_label=str(i % 2),
            predicted_label=str(i % 2),
        )
        for i in range(n)
    ]
    results = AIF360Backend().evaluate(records, protected_attr="race")
    all_rows = [r for r in results if r.subgroup == "ALL"]
    assert all_rows
    assert all(r.subgroup_sample_size == n for r in all_rows)
    only_rows = [r for r in results if r.subgroup == "Only"]
    assert only_rows
    assert all(r.subgroup_sample_size == n for r in only_rows)


def test_aif360_empty_and_single_class_edges() -> None:
    empty = AIF360Backend().evaluate([], protected_attr="race")
    assert empty

    records = [
        SubjectRecord(
            image_id=f"img_{i}",
            race="Only",
            gender="Female",
            age="20-29",
            true_label="1",
            predicted_label="1",
        )
        for i in range(40)
    ]
    results = AIF360Backend().evaluate(records, protected_attr="race")
    assert results


def test_eod_eop_replicates_reject_small_positive_support() -> None:
    import bias_aperture.fairness.backend_adapters as backend_module

    direct_true = np.array([0] * 40 + [1] * 40)
    direct_pred = np.array([0] * 40 + [1] * 40)
    direct_sensitive = np.array(["small"] * 40 + ["large"] * 40)
    with pytest.raises(ValueError, match="insufficient conditional support"):
        backend_module._make_eod_fn(["small", "large"])(
            direct_true, direct_pred, direct_sensitive
        )
    with pytest.raises(ValueError, match="insufficient conditional support"):
        backend_module._make_eop_fn(["small", "large"])(
            direct_true, direct_pred, direct_sensitive
        )

    y_true = np.array([1] * 5 + [0] * 35 + [1] * 5 + [0] * 35)
    y_pred = np.array(
        [1] * 3 + [0] * 2 + [1] * 2 + [0] * 33 + [1] * 4 + [0] * 1 + [1] * 3 + [0] * 32
    )
    sensitive = np.array(["small"] * 40 + ["large"] * 40)

    eod_fn = backend_module._make_eod_fn(["small", "large"])
    eop_fn = backend_module._make_eop_fn(["small", "large"])

    for fn in (eod_fn, eop_fn):
        for _ in range(20):
            rng = np.random.default_rng(_)
            idx = np.concatenate(
                [
                    rng.choice(
                        np.flatnonzero(sensitive == group),
                        size=np.sum(sensitive == group),
                        replace=True,
                    )
                    for group in ("small", "large")
                ]
            )
            try:
                fn(y_true[idx], y_pred[idx], sensitive[idx])
            except ValueError as exc:
                assert "insufficient conditional support" in str(exc)
