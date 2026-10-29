# Reading and reproducing the audit dossier

The current numerical reference is available as
[HTML](../report/audit_report_val_resnet_race.html) and
[PDF](../report/audit_report_val_resnet_race.pdf). Both contain the same findings,
inline charts and statistical tables and work without external resources.

Start with the interpretation and reader guide. The composition chart compares
the annotated and predicted positive class in each cohort using one shared
0–100% scale. Read each pair together: different annotated proportions can
produce prediction-rate differences even for a perfect classifier. A positive
label identifies the task category; it does not necessarily mean a benefit.

The headline interval charts show the overall cohort spread. Their dots, 95%
BCa intervals and project tolerance markers describe different quantities.
Subgroup tables then compare each group against the population mean, which
includes that group. A subgroup result and a headline range are different
estimands and should not be substituted for each other.

Technical review should check each estimate's sample size, conditional support,
interval, raw p-value, reported adjusted p-value and hypothesis family. The
badge is a diagnostic summary, not legal certification. GUARD means suppressed
or incomplete evidence, not a zero estimate or proof of parity. The attribution
section describes demographic associations with prediction log-odds; it does
not identify image features or establish causes.

The retained predictions are historically labelled ResNet-34. Their exact
checkpoint and original preprocessing are not authenticated by this export.
Four other model dossiers remain [historical](../report/historical/README.md)
until their inputs and provenance are independently recovered. Unsupported
native-SHAP timing and fidelity figures are withdrawn.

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
