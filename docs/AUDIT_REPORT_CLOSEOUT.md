# Audit report closeout candidate

Updated: 29 October 2026 (historical closeout snapshot; as of December 2026 the test suite has expanded to 297 passing tests and 108 deterministic `verify.py` checks). Implementation issue: #86, under report closeout #77.

The current dossier pairs [HTML](../report/audit_report_val_resnet_race.html) with
[A4 PDF](../report/audit_report_val_resnet_race.pdf). Its visual hierarchy builds on
Tisha Manandhar's supplied `sample_redesign_mobilenet_race.html`, the format
reference for clearer typography, spacing and visual hierarchy. The final report
uses system sans-serif type and a findings-first
reading path. It separates tolerance breaches from statistical significance and
evidence availability, and explains global comparisons versus cohort-to-mean
comparisons. It retains the full statistical tables and exact embedded evidence.

The reference supplied presentation ideas; its historical MobileNet figures and
legal-compliance wording were not adopted as validated findings. Numerical claims
in the final format come from the retained reference evidence described below.

Composition and conditional error-rate charts have text equivalents. A worked
example traces retained confusion counts to the global EOP result. Individual
error rates are descriptive; no new uncertainty estimates are invented, and a
conditional denominator below 30 withholds the corresponding rate. The report
states task polarity, annotation/coverage limits, surrogate interpretation limits,
and concrete peer-review closure actions. The MobileNet example's unresolved
historical numbers are not promoted into the current reference.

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

- Full local suite: 217 passed, including 10 new reader-evidence regression cases;
  4 existing AIF360 conditional-support warnings remain.
- Explicit Ruff lint and format checks pass.
- Deterministic verification: 80 passed; current report reconciliation passes.
- Browser checks at 320, 390, 768 and 1,365 pixels, plus enlarged text:
  zero external requests, no page-wide overflow,
  duplicate IDs, broken accessibility references, unlabelled SVGs or clipped SVG text.
- Wide charts/tables use labelled focusable scroll regions; keyboard table scrolling
  was checked. These checks do not establish complete accessibility conformance.
- A4 PDF inspected across all 10 pages, with page numbers. Detailed intervals/tests
  remain legible, charts retain labels, and no isolated final row, stranded heading
  or footer-only page remains.
- Numerical evidence, the locked schema and historical dossiers are unchanged.

The exported PDF identity is recorded by its adjacent `.pdf.provenance.json`;
the rendering manifest links the numerical evidence to both output files.

## Remaining acceptance

The retained export's original checkpoint/preprocessing lineage remains
unverified. Four additional model prediction exports were not found in the local
project searches or the connected Drive search. Their dossiers are preserved byte
for byte as [historical](../report/historical/README.md), with hashes. They are
excluded from current quantitative comparison. Unsupported native-SHAP (deferred) timing and
fidelity claims are withdrawn.

Tisha's independent reproduction and review, a final comparative scope decision,
thesis/slides reconciliation, and formal delivery remain separate gates in
#74–#79. The earlier academic source draft is kept locally for follow-up; this
change set is focused on the audit HTML/PDF and its evidence. A merged code change
does not establish supervisor acceptance or final fellowship completion.
