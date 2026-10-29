"""Pure metric-to-presentation analysis helpers for report generation."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from bias_aperture.schema import ALPHA, MetricResult

# ── Report Analytical Helpers (R12) ──────────────────────────────────

# Null-point map: DIR is centred on 1.0, differences on 0.0.
_NULL_POINT: dict[str, float] = {
    "demographic_parity_difference": 0.0,
    "equalized_odds_difference": 0.0,
    "equal_opportunity_difference": 0.0,
    "disparate_impact_ratio": 1.0,
}

_METRIC_SHORT_LABELS: dict[str, tuple[str, str]] = {
    "demographic_parity_difference": ("dpd", "DPD"),
    "equalized_odds_difference": ("eod", "EOD"),
    "equal_opportunity_difference": ("eop", "EOP"),
    "disparate_impact_ratio": ("dir", "DIR"),
}

TOLERANCE_THRESHOLDS: dict[str, dict[str, Any]] = {
    "disparate_impact_ratio": {"direction": "min", "threshold": 0.80},
    "demographic_parity_difference": {"direction": "max", "threshold": 0.10},
    "equalized_odds_difference": {"direction": "max", "threshold": 0.10},
    "equal_opportunity_difference": {"direction": "max", "threshold": 0.10},
}


def is_threshold_breach(metric_name: str, value: float | None) -> bool:
    """Return True if metric value breaches standard fairness tolerance."""
    if value is None:
        return False
    cfg = TOLERANCE_THRESHOLDS.get(metric_name)
    if not cfg:
        return False
    if cfg["direction"] == "min":
        return value < cfg["threshold"]
    return value > cfg["threshold"]


def metric_status(metric: MetricResult) -> str:
    """Separate incomplete evidence, statistical evidence and practical tolerance."""
    if (
        metric.insufficient_sample
        or metric.metric_value is None
        or metric.p_value is None
        or metric.ci_lower is None
        or metric.ci_upper is None
    ):
        return "GUARD"
    significant = metric.p_value < ALPHA
    breached = is_threshold_breach(metric.metric_name, metric.metric_value)
    if significant and breached:
        return "FAIL"
    if significant or breached:
        return "WARN"
    return "PASS"


def metric_evidence(metric: MetricResult) -> dict[str, Any]:
    """Describe tolerance, test and interval separately without changing evidence."""
    cfg = TOLERANCE_THRESHOLDS.get(metric.metric_name)
    available = metric.metric_value is not None and not metric.insufficient_sample
    breached = is_threshold_breach(metric.metric_name, metric.metric_value)
    threshold = cfg["threshold"] if cfg else None
    direction = cfg["direction"] if cfg else None
    relation = "unavailable"
    if cfg and metric.ci_lower is not None and metric.ci_upper is not None:
        if direction == "min":
            relation = (
                "outside"
                if metric.ci_upper < threshold
                else "within"
                if metric.ci_lower >= threshold
                else "crosses"
            )
        else:
            relation = (
                "outside"
                if metric.ci_lower > threshold
                else "within"
                if metric.ci_upper <= threshold
                else "crosses"
            )
    return {
        "name": metric.metric_name,
        "label": _METRIC_SHORT_LABELS.get(
            metric.metric_name, (metric.metric_name, metric.metric_name)
        )[1],
        "value": metric.metric_value,
        "n": metric.subgroup_sample_size,
        "ci_lower": metric.ci_lower,
        "ci_upper": metric.ci_upper,
        "p_value": metric.p_value,
        "raw_p_value": metric.raw_p_value,
        "adjusted_p_value": metric.adjusted_p_value,
        "adjustment_method": metric.adjustment_method,
        "hypothesis_family": metric.hypothesis_family,
        "status": metric_status(metric),
        "complete": metric_status(metric) != "GUARD",
        "threshold": threshold,
        "threshold_label": (
            f"{'≥' if direction == 'min' else '≤'} {threshold:.2f}"
            if cfg
            else "Not specified"
        ),
        "threshold_breached": breached if available and cfg else None,
        "threshold_status": (
            "Exceeds tolerance"
            if available and cfg and breached
            else "Within tolerance"
            if available and cfg
            else "Unavailable"
        ),
        "significance_status": (
            "Unavailable"
            if metric.p_value is None
            else "Significant"
            if metric.p_value < ALPHA
            else "Not significant"
        ),
        "interval_relation": relation,
        "interval_status": {
            "outside": "Entire interval exceeds tolerance",
            "within": "Entire interval within tolerance",
            "crosses": "Interval crosses tolerance",
            "unavailable": "Interval unavailable",
        }[relation],
    }


def _tolerance_priority(metric: MetricResult) -> tuple[bool, bool, float, str]:
    """Rank actual breaches before within-tolerance distances from parity."""
    cfg = TOLERANCE_THRESHOLDS.get(metric.metric_name)
    distance = abs(metric.metric_value - _NULL_POINT.get(metric.metric_name, 0.0))
    tolerance_distance = (
        abs(cfg["threshold"] - _NULL_POINT.get(metric.metric_name, 0.0)) if cfg else 1.0
    )
    return (
        is_threshold_breach(metric.metric_name, metric.metric_value),
        metric_status(metric) != "GUARD",
        distance / tolerance_distance,
        metric.metric_name,
    )


def _build_subgroup_matrix(
    subgroup_metrics: Sequence[MetricResult],
) -> dict[str, dict[str, Any]]:
    """Group subgroup metrics by label and compute deviation/significance.

    Pure analytical function that converts flat MetricResult rows into
    the nested dictionary structure required by the Jinja2 template.
    Separated from the generator class so it is independently unit-testable.
    """
    groups: dict[str, dict[str, Any]] = {}
    for m in subgroup_metrics:
        g = m.subgroup
        if g not in groups:
            groups[g] = {
                "label": g,
                "sample_size": m.subgroup_sample_size,
                "insufficient_sample": m.insufficient_sample,
                "dpd": "—",
                "eod": "—",
                "eop": "—",
                "dir": "—",
                "metric_bars": [],
                "evidence": [],
                "max_deviation": 0.0,
                "min_p_value": None,
            }
        groups[g]["evidence"].append(metric_evidence(m))
        if m.metric_value is not None:
            val_str = f"{m.metric_value:.3f}"
            short_info = _METRIC_SHORT_LABELS.get(m.metric_name)
            if short_info:
                groups[g][short_info[0]] = val_str
                short_label = short_info[1]
            else:
                short_label = m.metric_name

            null_point = _NULL_POINT.get(m.metric_name, 0.0)
            deviation = abs(m.metric_value - null_point)
            significant = m.p_value is not None and m.p_value < ALPHA
            breached = is_threshold_breach(m.metric_name, m.metric_value)
            status = metric_status(m)

            groups[g]["metric_bars"].append(
                {
                    "label": short_label,
                    "value": m.metric_value,
                    "null_point": null_point,
                    "deviation": deviation,
                    "p_value": m.p_value,
                    "ci_lower": m.ci_lower,
                    "ci_upper": m.ci_upper,
                    "significant": significant,
                    "breached": breached,
                    "status": status,
                }
            )
            groups[g]["max_deviation"] = max(groups[g]["max_deviation"], deviation)
            if m.p_value is not None:
                prior = groups[g]["min_p_value"]
                groups[g]["min_p_value"] = (
                    m.p_value if prior is None else min(prior, m.p_value)
                )
    # Enforce canonical order matching Table 2 columns: DPD, EOD, EOP, DIR
    metric_order = {"DPD": 0, "EOD": 1, "EOP": 2, "DIR": 3}
    for g in groups:
        groups[g]["metric_bars"].sort(key=lambda b: metric_order.get(b["label"], 99))
    return groups


def _build_executive_summary(
    groups: dict[str, dict[str, Any]],
    valid_groups: list[dict[str, Any]],
    insufficient_groups: list[dict[str, Any]],
    summary_metrics: Sequence[MetricResult] | None = None,
) -> dict[str, Any]:
    """Compute the executive-summary strip for the report header.

    Counts + worst-offender identification, computed once so the
    Jinja2 template does no aggregation logic of its own.
    """
    flagged_significant = [
        g
        for g in valid_groups
        if g["min_p_value"] is not None and g["min_p_value"] < ALPHA
    ]
    flagged_breach_groups = [
        g
        for g in valid_groups
        if any(b.get("status") == "FAIL" for b in g.get("metric_bars", []))
    ]
    flagged_metric_instances = sum(
        1
        for g in valid_groups
        for b in g.get("metric_bars", [])
        if b.get("significant")
    )
    flagged_metric_breach_count = sum(
        1
        for g in valid_groups
        for b in g.get("metric_bars", [])
        if b.get("status") == "FAIL"
    )

    worst_group_label: str | None = None
    worst_metric_label: str | None = None
    worst_metric_value: float | None = None
    worst_is_overall: bool = False

    # 1. Headline summary disparity from Table 1 (subgroup == 'ALL')
    headline_metric_label: str | None = None
    headline_metric_value: float | None = None
    if summary_metrics:
        valid_summary = [m for m in summary_metrics if m.metric_value is not None]
        if valid_summary:
            worst_summary_m = max(valid_summary, key=_tolerance_priority)
            headline_metric_value = worst_summary_m.metric_value
            short_info = _METRIC_SHORT_LABELS.get(worst_summary_m.metric_name)
            headline_metric_label = (
                short_info[1] if short_info else worst_summary_m.metric_name
            )

    # 2. Dynamically resolve worst demographic cohort strictly from Table 2 subgroups
    candidate_groups = flagged_breach_groups if flagged_breach_groups else valid_groups
    if candidate_groups:
        worst_group = candidate_groups[0]
        worst_group_label = worst_group["label"]
        if worst_group.get("metric_bars"):
            worst_metric_bar = max(
                worst_group["metric_bars"], key=lambda b: b["deviation"]
            )
            worst_metric_label = worst_metric_bar["label"]
            worst_metric_value = worst_metric_bar["value"]
    elif not valid_groups:
        worst_group_label = "None (All cohorts suppressed)"
    else:
        worst_group_label = "None (All groups within tolerance)"

    # Card 3 displays the headline disparity from Table 1 if present
    # (worst_is_overall = True), otherwise falls back to Table 2 worst metric.
    if headline_metric_label is not None:
        display_metric_label = headline_metric_label
        display_metric_value = headline_metric_value
        worst_is_overall = True
    else:
        display_metric_label = worst_metric_label
        display_metric_value = worst_metric_value
        worst_is_overall = False

    return {
        "total_subgroups": len(groups),
        "valid_subgroups": len(valid_groups),
        "insufficient_count": len(insufficient_groups),
        "flagged_significant_count": len(flagged_significant),
        "flagged_breach_count": len(flagged_breach_groups),
        "flagged_metric_instances_count": flagged_metric_instances,
        "flagged_metric_breach_count": flagged_metric_breach_count,
        "worst_group_label": worst_group_label,
        "subgroup_worst_metric_label": worst_metric_label,
        "subgroup_worst_metric_value": worst_metric_value,
        "worst_metric_label": display_metric_label,
        "worst_metric_value": display_metric_value,
        "worst_is_overall": worst_is_overall,
        "headline_metric_label": headline_metric_label,
        "headline_metric_value": headline_metric_value,
    }


def build_cohort_chart(
    cohort_counts: dict[str, dict[str, int]],
) -> list[dict[str, Any]]:
    """Build descriptive rates from retained counts, guarding each denominator."""
    rows = []
    for label, counts in sorted(cohort_counts.items()):
        keys = ("n", "tp", "fn", "fp", "tn")
        if not all(type(counts.get(key)) is int for key in keys):
            raise ValueError(f"Incomplete confusion counts for {label}")
        n = counts["n"]
        if any(counts[key] < 0 for key in keys) or n != sum(
            counts[key] for key in keys[1:]
        ):
            raise ValueError(f"Inconsistent confusion counts for {label}")
        positive_n = counts["tp"] + counts["fn"]
        negative_n = counts["fp"] + counts["tn"]
        supported = n >= 30
        positive_supported = supported and positive_n >= 30
        negative_supported = supported and negative_n >= 30
        rows.append(
            {
                "label": label,
                "n": n,
                "suppressed": not supported,
                "annotated_count": positive_n if supported else None,
                "predicted_count": counts["tp"] + counts["fp"] if supported else None,
                "annotated_rate": positive_n / n if supported else None,
                "predicted_rate": (counts["tp"] + counts["fp"]) / n
                if supported
                else None,
                "positive_n": positive_n,
                "negative_n": negative_n,
                "tp": counts["tp"] if positive_supported else None,
                "fn": counts["fn"] if positive_supported else None,
                "fp": counts["fp"] if negative_supported else None,
                "tn": counts["tn"] if negative_supported else None,
                "false_negative_rate": counts["fn"] / positive_n
                if positive_supported
                else None,
                "false_positive_rate": counts["fp"] / negative_n
                if negative_supported
                else None,
                "false_negative_suppressed": not positive_supported,
                "false_positive_suppressed": not negative_supported,
            }
        )
    return rows


def build_worked_example(
    cohort_chart: list[dict[str, Any]], summary_metrics: Sequence[MetricResult] = ()
) -> dict[str, Any] | None:
    """Select one deterministic supported confusion-count example."""
    eligible = [
        row
        for row in cohort_chart
        if not row["false_negative_suppressed"] and not row["false_positive_suppressed"]
    ]
    if not eligible:
        return None
    row = eligible[0]
    text = (
        f"In {row['label']}, {row['fn']} / ({row['tp']} + {row['fn']}) = "
        f"{row['false_negative_rate'] * 100:.2f}% of annotated positive cases "
        f"were predicted negative. Among annotated negatives, "
        f"{row['fp']} / ({row['tn']} + {row['fp']}) = "
        f"{row['false_positive_rate'] * 100:.2f}% were predicted positive."
    )
    if len(eligible) == len(cohort_chart) and len(eligible) > 1:
        low = min(eligible, key=lambda item: item["false_negative_rate"])
        high = max(eligible, key=lambda item: item["false_negative_rate"])
        gap = high["false_negative_rate"] - low["false_negative_rate"]
        matched = next(
            (
                metric
                for metric in summary_metrics
                if metric.subgroup == "ALL"
                and metric.metric_name == "equal_opportunity_difference"
                and metric_status(metric) != "GUARD"
                and abs(metric.metric_value - gap) < 1e-12
            ),
            None,
        )
        if matched is not None:
            text += (
                f" Across these cohorts, missed-positive rates range from "
                f"{low['false_negative_rate'] * 100:.2f}% ({low['label']}) to "
                f"{high['false_negative_rate'] * 100:.2f}% ({high['label']}). "
                f"Their {gap * 100:.2f}-point gap matches global EOP "
                f"{matched.metric_value:.6f}; its uncertainty and test appear below."
            )
    return {**row, "text": text}
