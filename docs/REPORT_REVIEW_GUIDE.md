# Reading and reproducing the audit dossier

The current numerical reference is available as
[HTML](../report/audit_report_val_resnet_race.html) and
[PDF](../report/audit_report_val_resnet_race.pdf). Both contain the same findings,
inline charts and statistical tables and work without external resources.

## Read the findings first

Start with the findings summary: which comparisons exceed a project tolerance,
how large the differences are, how uncertain they are, and what needs review.
The task is binary perceived-gender classification: `Male` is the positive label
and `Female` the negative label. Race is the comparison axis. These are dataset
annotations, not self-reported identities. A predicted Male label is not a
beneficial selection outcome.

The composition chart compares annotated and predicted Male proportions within
each cohort on a shared 0–100% scale. Different annotation proportions can
produce prediction-rate differences even for a perfect classifier. Read this
chart alongside conditional error counts and rates before interpreting a
prediction-rate gap as unequal classification errors.

The headline interval charts show the overall cohort spread. Their dots, 95%
BCa intervals and project tolerance markers describe different quantities.
Global difference metrics compare the highest and lowest cohort rates; global
DIR divides the lowest positive-prediction rate by the highest. "Overall" is
this aggregate comparison, not another demographic cohort. Subgroup tables
compare each group against the population mean, which includes that group.
These are different comparisons: a global gap may exceed tolerance while every
group-versus-mean gap stays within it.

The 0.10 difference and 0.80 ratio thresholds are project diagnostic tolerances.
Statistical significance, tolerance status and evidence availability answer
different questions. A significant result can remain within tolerance; a
point estimate can breach tolerance while its interval crosses that threshold.
Read the estimate, interval, test and status together. A badge is not legal
certification, and a count of flagged metrics is not a count of affected people
or independent discoveries.

## Trace one error-rate finding

For the Black cohort, the retained [confusion counts](research/reference_audit_confusion_counts.csv)
contain 799 annotated Male records: 740 predicted Male and 59 predicted Female.
The Male false-negative rate is therefore `59 / (740 + 59) = 7.38%`. Among the
757 annotated Female records, 37 were predicted Male, giving a false-positive
rate of `37 / (37 + 720) = 4.89%`.

White has the lowest observed Male false-negative rate, `23 / 1,122 = 2.05%`.
The difference of 5.33 percentage points gives the global EOP estimate of
0.053343. Check its BCa interval and reported test in the headline evidence;
the [reference walkthrough](research/reference_audit_walkthrough.md) traces the
same arithmetic. This describes a benchmark difference, not its cause.

The individual FP/FN rates and count graphics are descriptive. They do not
carry invented confidence intervals or significance labels. Rates whose
conditional denominator is below 30 remain unavailable; a large total cohort
size does not ensure adequate support for both labels. The separately computed
disparity metrics retain their own bootstrap intervals and tests.

Technical review should check each estimate's sample size, conditional support,
interval, raw p-value, reported adjusted p-value and hypothesis family.
GUARD means suppressed or incomplete evidence, not a zero estimate or proof of
parity. It also appears when each group is one of the labels the model predicts,
such as a gender classifier audited by gender, because that comparison cannot
show bias. The report then says "Comparison Not Meaningful". The attribution section describes demographic associations with
prediction log-odds. Gender being associated with predicted gender is expected
for this task; it does not establish why race-related errors differ. The
surrogate does not identify image features or establish causes.

## Check coverage and provenance

This dossier reports seven race cohorts. Its suppression count applies to the
comparisons displayed, not every possible intersection. In the reference
population, 41 of 126 race-by-gender-by-age cells are sparse or empty; the seven
broad cohorts do not establish reliable intersectional or deployment coverage.
Binary labels, annotation uncertainty and a single benchmark limit the claims
that can be made.

The retained predictions are historically labelled ResNet-34. Their exact
checkpoint and original preprocessing are not authenticated by this export.
Four other model dossiers remain [historical](../report/historical/README.md)
until their inputs and provenance are independently recovered. Unsupported
native-image SHAP (deferred) timing and fidelity figures are withdrawn.

## Reproduction

Run `make audit` (Windows: `make.bat audit`) to recompute the numerical evidence
from the compact retained prediction records and render both output formats.
This re-evaluates prediction records; it does not run image inference.

The [reference walkthrough](research/reference_audit_walkthrough.md) links the
exact input snapshot, confusion counts, metrics and numerical manifest. The
report's `.manifest.json` and `.pdf.provenance.json` identify the rendered files.
Changing the report or PDF invalidates that pairing; template drift is checked
by `make check-reports`.

Use `make test`, `make lint` and `make verify`, plus
`uv run --extra dev ruff format --check src/`, before accepting a candidate.
Human interpretation, independent teammate reproduction and final delivery
remain separate acceptance gates.

## Close the review

- Aaradhya checks input identity, generation and the exact metric evidence.
- Tisha independently reproduces the retained records, traces one finding, and
  checks whether the findings, charts and limits are understandable in both
  HTML and PDF. Both review technical accuracy and record reciprocal sign-off.
- Before acceptance, check mobile layout, enlarged text, table navigation and
  the A4 pages for clipped content or isolated rows. A successful export alone
  does not establish readable layout.
- Keep unresolved checkpoint lineage and missing model exports open under
  #75/#76, report acceptance under #77, and final academic/delivery acceptance
  under #78/#79. The report upgrade does not establish that these gates passed.
