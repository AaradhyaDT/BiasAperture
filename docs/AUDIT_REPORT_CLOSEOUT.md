# Audit report closeout candidate

Updated: 29 October 2026. Implementation issue: #86, under report closeout #77.

The current dossier pairs [HTML](../report/audit_report_val_resnet_race.html) with
[A4 PDF](../report/audit_report_val_resnet_race.pdf). The upgrade retains useful
report sections and adds a reader flow, annotated-versus-predicted cohort chart,
interval explanations, and readable detailed statistical tables. SVG graphics,
text equivalents and all resources are embedded for offline use.

The reference uses 10,954 unique prediction records, with an exact ID/demographic
join to the local validation labels. A compact snapshot, confusion table, metrics
and hashed manifest are retained under [research](research/reference_audit_walkthrough.md).
Recomputing the snapshot independently matched all 32 complete metric records and
cohort counts exactly. This is a numerical reproduction, not a new image-inference
run or independent human acceptance.

Report extraction no longer reconstructs tests from rounded display values.
Versioned embedded evidence preserves full metrics, intervals, raw/adjusted tests,
support and backend outcomes. Reconciliation checks the current rendering and
HTML/PDF hashes. PDF failures preserve an old file and report failure rather than
claiming a fresh export. The verifier now propagates failed lint/format checks.

## Verification

- Full local suite: 207 passed, 4 existing AIF360 conditional-support warnings.
- Explicit Ruff lint and format checks pass.
- Deterministic verification and current report reconciliation pass.
- Desktop and 390-pixel browser checks: zero external requests, no page overflow,
  duplicate IDs, broken accessibility references, unlabelled SVGs or clipped SVG text.
- A4 PDF inspected across all nine pages; detailed intervals/tests remain legible,
  charts retain labels, and no page contains only the footer.

The exported PDF identity is recorded by its adjacent `.pdf.provenance.json`;
the rendering manifest links the numerical evidence to both output files.

## Remaining acceptance

The retained export's original checkpoint/preprocessing lineage remains
unverified. Four additional model prediction exports were not found in the local
project searches or the connected Drive search. Their dossiers are preserved byte
for byte as [historical](../report/historical/README.md), with hashes. They are
excluded from current quantitative comparison. Unsupported native-SHAP timing and
fidelity claims are withdrawn.

Tisha's independent reproduction and review, a final comparative scope decision,
thesis/slides reconciliation, and formal delivery remain separate gates in
#74–#79. The earlier academic source draft is kept locally for follow-up; this
change set is focused on the audit HTML/PDF and its evidence. A merged code change
does not establish supervisor acceptance or final fellowship completion.
