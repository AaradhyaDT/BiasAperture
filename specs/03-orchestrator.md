# 03 - Orchestrator

**Status:** Implemented for `audit`, `direct-audit`, and `ui` (`gui` / `studio`) workflows

## Run flow

1. Dispatch subcommand (`audit`, `direct-audit`, or `ui`/`gui`/`studio`) via `cli_parser.py` and `cli.py` (with optional YAML defaults via `--config`).
2. Load and normalize rows through `PredictionsFileInterface` or run cached Hugging Face inference over fetched FairFace images via `direct_runner.py`.
3. Validate demographic labels (`race`, `gender`, `age`) and binary task values.
4. Select the protected axis (`race`, `gender`, `age`, or intersectional `race_gender`) and subgroup rows.
5. Run one or more fairness backends (`dual`, `fairlearn`, `aif360`).
6. Attach metric-specific significance tests, Holm–Bonferroni FWER control, and stratified BCa confidence intervals ($B \ge 1,000$).
7. Run demographic Surrogate SHAP on eligible flagged results (`--explain` / `--no-explain`) and optional architecture-aware Visual XAI (`--explainability auto|shap|gradcam|occlusion|gmar|contrastive|eigencam`).
8. Render the standalone offline HTML dossier and/or companion A4 PDF (`--format html|pdf|both`), or launch/export Audit Studio (`--export-static`).
9. Return a non-zero failure rather than emitting a misleading report when input, schema, or canonical backend validation fails.

Example entry points:

```powershell
# Standard unitary axis audit
uv run --extra fairness bias-aperture audit `
  -i data/processed/fairface_predictions_val.csv `
  -a race `
  --true-label-col true_gender `
  --predicted-label-col predicted_gender `
  --race-col subgroup_race `
  --gender-col subgroup_gender `
  --age-col subgroup_age `
  -o report/audit_val_race_verified.html `
  --backend dual `
  --bca-resamples 1000

# Intersectional compound axis audit (HTML + A4 PDF)
uv run --extra fairness bias-aperture audit `
  -i data/processed/fairface_predictions_val.csv `
  -a race_gender `
  --true-label-col true_gender `
  --predicted-label-col predicted_gender `
  --race-col subgroup_race `
  --gender-col subgroup_gender `
  --age-col subgroup_age `
  -o report/audit_val_race_gender_verified.html `
  --format both `
  --backend dual

# One-click direct dataset fetch + Hugging Face inference + auto Visual XAI
uv run --extra all bias-aperture direct-audit `
  --model-id crangana/trained-gender `
  --sample-size 700 `
  --explainability auto `
  -o report/direct_audit.html

# Launch Audit Studio server or export standalone zero-Python HTML
uv run --extra fairness bias-aperture ui
uv run --extra fairness bias-aperture ui --export-static BiasAperture_Audit_Studio.html
```

## Handoff contract

The ingestion stage provides records. The fairness stage provides `MetricResult`-shaped output. The report stage consumes those rows plus model, dataset, and governance metadata. No stage should infer missing schema values by fabrication.

## Failure behavior

Malformed columns, unmapped labels, invalid records, and impossible metric inputs are validation failures. Small subgroups are valid input but produce an explicit insufficient-sample result. Explainability failure must not turn an otherwise valid metric row into a claim of fairness.
