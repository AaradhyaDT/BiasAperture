"""Plain-language explainability and executive narrative synthesis engine (WP3).

Translates statistical demographic fairness audit metrics, confidence intervals,
and surrogate feature attributions into natural-language explanations for
non-technical stakeholders (compliance officers, legal counsel, and business owners).

Preserves Milestone M1 schema invariance and the R-015 offline contract (zero external
dependencies, pure deterministic rule-based evaluation).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from bias_aperture.report.analysis import is_threshold_breach, metric_status

if TYPE_CHECKING:
    from bias_aperture.report.generator import ReportContext

# Plain-language metric reference dictionary
METRIC_GLOSSARY: dict[str, dict[str, str]] = {
    "disparate_impact_ratio": {
        "title": "Disparate Impact Ratio (DIR)",
        "plain_name": "Selection Rate Ratio / 80% Rule",
        "plain_question": (
            "Are different groups selected or predicted positively at similar rates?"
        ),
        "analogy": (
            "Compares the lowest positive-prediction rate with the highest. "
            "A ratio of 0.80 means the lower rate is 80% of the higher rate."
        ),
        "target": "Ideal = 1.00; Project tolerance ≥ 0.80",
        "regulatory": "EEOC 4/5ths Rule / EU AI Act Annex IV §2(g)",
    },
    "demographic_parity_difference": {
        "title": "Demographic Parity Difference (DPD)",
        "plain_name": "Positive Rate Percentage Gap",
        "plain_question": (
            "What is the absolute percentage point difference in positive predictions "
            "between groups?"
        ),
        "analogy": (
            "Measures the largest gap in positive-prediction rates. "
            "A value of 0.15 is a 15 percentage-point gap, not a 15% error rate."
        ),
        "target": "Ideal = 0.00; Project tolerance ≤ 0.10",
        "regulatory": "EU AI Act Art. 10(2)(f) / NIST AI RMF Measure 2.11",
    },
    "equalized_odds_difference": {
        "title": "Equalized Odds Difference (EOD)",
        "plain_name": "Error Rate Equality Gap",
        "plain_question": (
            "Does the model make mistakes (false positives and false negatives) at "
            "equal rates across all groups?"
        ),
        "analogy": (
            "Compares missed-positive and false-positive rates across cohorts. "
            "Reports the larger of the two gaps in conditional error rates."
        ),
        "target": "Ideal = 0.00; Project tolerance ≤ 0.10",
        "regulatory": "EU AI Act Art. 10(2)(g) / NIST AI RMF Measure 2.11",
    },
    "equal_opportunity_difference": {
        "title": "Equal Opportunity Difference (EOP)",
        "plain_name": "True Positive Opportunity Gap",
        "plain_question": (
            "Do annotated positive cases have an equal chance of being correctly "
            "identified across demographic backgrounds?"
        ),
        "analogy": (
            "Among annotated positive cases, compares how often the positive "
            "label is predicted correctly. A value of 0.08 means an 8-point gap."
        ),
        "target": "Ideal = 0.00; Project tolerance ≤ 0.10",
        "regulatory": "EU AI Act Art. 10(3) / NIST AI RMF Measure 2.11",
    },
}


@dataclass(frozen=True, slots=True)
class PlainLanguageSummary:
    """Four-pillar non-technical executive narrative container."""

    verdict_badge: str
    verdict_badge_class: str
    verdict_title: str
    verdict_narrative: str
    worst_offender_narrative: str
    surrogate_drivers_narrative: str
    sample_guard_narrative: str
    has_disparities: bool
    has_attributions: bool
    top_proxy_factors: list[tuple[str, str, float]] = field(default_factory=list)


def _humanize_feature_name(raw_name: str) -> str:
    """Convert one-hot encoded or raw feature names to readable descriptions."""
    parts = raw_name.split("_", 1)
    if len(parts) == 2:
        axis, val = parts[0].strip().title(), parts[1].strip()
        return f"{axis} ({val})"
    return raw_name.replace("_", " ").title()


def synthesize_plain_language_narrative(
    context: ReportContext, exec_summary: dict[str, Any]
) -> PlainLanguageSummary:
    """Derive conclusions from actual metrics, never rounded display summaries."""
    statuses = [metric_status(m) for m in context.metrics]
    complete = sum(s != "GUARD" for s in statuses)
    guarded = sum(s == "GUARD" for s in statuses)
    significant = sum(
        m.p_value is not None and m.p_value < 0.05 for m in context.metrics
    )
    breached = sum(
        is_threshold_breach(m.metric_name, m.metric_value) for m in context.metrics
    )
    if "FAIL" in statuses:
        verdict = "FAIL"
        title = "Demographic Disparity Flagged: Diagnostic Review Required"
        description = (
            "At least one complete result exceeds the project tolerance and is "
            "statistically significant under its reported test."
        )
    elif "WARN" in statuses:
        verdict = "WARN"
        title = "Marginal Disparity Observed: Review the Evidence"
        description = (
            "A result is significant within tolerance, or exceeds tolerance without "
            "significant evidence. These cases require interpretation rather than "
            "a claim of confirmed harm."
        )
    elif not statuses or guarded:
        verdict = "GUARD"
        title = "Evidence Incomplete: Conclusions Limited"
        description = (
            "Suppressed or unavailable results prevent a complete assessment. "
            "Missing evidence does not establish parity."
        )
    else:
        verdict = "PASS"
        title = "Within Defined Fairness Tolerances"
        description = (
            "Available results are within project tolerances and show no "
            "statistically significant demographic performance disparities under "
            "their reported tests. This is not proof of fairness or legal compliance."
        )
    narrative = (
        f"For {context.model_name} (N={context.total_subjects}), "
        f"{complete} metric results have a point estimate, interval and test; "
        f"{guarded} are suppressed or incomplete. "
        f"{significant} reported tests have p < 0.05 and {breached} estimates "
        f"exceed project tolerances. {description} "
        "Global and subgroup results are different comparisons and are not "
        "independent counts of affected people."
    )
    if guarded and verdict in ("FAIL", "WARN"):
        narrative += " Conclusions apply only to available results."
    label = exec_summary.get("worst_metric_label")
    value = exec_summary.get("worst_metric_value")
    if value is None or label is None:
        worst = "No supported point estimate is available for this comparison."
    elif exec_summary.get("worst_is_overall"):
        if label == "DIR":
            worst = (
                f"The global DIR is {value:.3f}: the lowest cohort positive "
                f"prediction rate is {value * 100:.1f}% of the highest cohort rate. "
                "This cross-group ratio does not identify a single worst cohort."
            )
        else:
            worst = (
                f"The global {label} is {value:.3f}, a {value * 100:.1f} "
                "percentage-point cross-group gap. See the cohort comparisons "
                "for individual group evidence."
            )
    else:
        group = exec_summary.get("worst_group_label") or "the displayed cohort"
        if label == "DIR":
            worst = (
                f"For {group}, symmetric DIR against the population mean is "
                f"{value:.3f} ({value * 100:.1f}%). This symmetric ratio "
                "does not say whether that cohort's positive rate is higher or lower. "
                "The project uses the 80% guideline as a diagnostic tolerance."
            )
        else:
            worst = (
                f"For {group}, {label} against the population mean is "
                f"{value:.3f} ({value * 100:.1f} percentage points). "
                "This cohort-versus-mean comparison differs from the global range."
            )
    global_exp = context.get_global_explanation()
    importances = global_exp.get("feature_importances", {})
    top = [
        (raw, _humanize_feature_name(raw), val)
        for raw, val in sorted(
            importances.items(), key=lambda x: abs(x[1]), reverse=True
        )[:3]
    ]
    if top:
        factors = ", ".join(human for _, human, _ in top)
        surrogate = (
            f"The demographic logistic surrogate Shapley attribution ranks {factors} "
            "highest by mean absolute contribution to surrogate log-odds. "
            "These are associations with predictions, not causes of disparity "
            "or explanations of image pixels."
        )
    else:
        surrogate = (
            "No demographic surrogate attribution was supplied for this report. "
            "Absence of an explanation does not establish absence of disparity."
        )
    suppressed = exec_summary.get("insufficient_count", 0)
    guard = (
        f"Results for {suppressed} demographic cohorts were marked 'N/A' "
        "(Suppressed) because n < 30. "
        if suppressed
        else "All evaluated demographic cohorts met or exceeded the n ≥ 30 size floor. "
    )
    guard += (
        "This floor alone does not ensure reliable estimates. Conditional support, "
        "confidence intervals and available tests must also be checked."
    )
    return PlainLanguageSummary(
        verdict_badge=verdict,
        verdict_badge_class=f"badge-{verdict.lower()}",
        verdict_title=title,
        verdict_narrative=narrative,
        worst_offender_narrative=worst,
        surrogate_drivers_narrative=surrogate,
        sample_guard_narrative=guard,
        has_disparities=verdict in ("FAIL", "WARN"),
        has_attributions=bool(top),
        top_proxy_factors=top,
    )
