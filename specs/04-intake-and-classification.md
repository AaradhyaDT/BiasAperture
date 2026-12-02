# 04 - Intake and Audit Classification

**Status:** File intake and direct FairFace provisioning implemented and tested

## Supported intake

The primary CSV/JSON predictions-file path (`PredictionsFileInterface`) maps source-specific columns into the common `SubjectRecord` schema, including FairFace demographic columns and caller-selected `true_label` and `predicted_label` columns. For end-to-end Hugging Face evaluations, `dataset_fetcher.py`, `inference.py`, and `direct_runner.py` fetch stratified FairFace validation images without sign-in and cache batched predictions.

The FairFace baseline uses the race-7 taxonomy, two gender labels, and nine age bins. UTKFace was cut (per Cut-List #2) and is not part of the current case-study claim.

## Audit target

The audited task is defined by `true_label` and `predicted_label`. The protected attribute is selected independently (`race`, `gender`, `age`, or intersectional `race_gender`). This distinction prevents demographic annotations from being confused with the task being evaluated.

General multiclass One-vs-Rest auditing is currently rejected before report emission; task vocabularies are restricted to at most two distinct values.

## Validation modes

- **Strict:** fail on missing required columns, invalid labels, malformed identifiers, and contradictory duplicates.
- **Profiling:** collect row-level anomalies for exploratory inspection without silently converting them into valid audit records.

The exact mode and supported source adapters follow `src/bias_aperture/ingestion_validation.py`, `ingestion_contracts.py`, and `model_interface.py`. Direct Hugging Face / PyTorch inference is available via the `--extra direct` dependency tier and `bias-aperture direct-audit`.
