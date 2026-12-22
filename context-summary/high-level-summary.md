# BiasAperture — High-Level Summary

## Project overview

BiasAperture is a diagnostic and evaluative framework for auditing demographic bias in facial analysis systems. It is designed to assess whether a third-party model behaves differently across demographic groups such as race, gender, and age, and to report the results in a regulator-legible, evidence-based format.

The project is explicitly scoped as diagnostic: it measures and explains bias, but does not retrain, mitigate, or debias models.

## Core purpose

The system is meant to answer a practical question:

> Does the model produce unequal outcomes for different demographic subgroups?

To answer this, the project ingests benchmark data, connects to a model or prediction stream, computes fairness metrics across subgroups, tests the statistical significance of observed disparities, shows which features are associated with those disparities, and packages the findings into a compliance-oriented report.

## Main goals

- detect demographic disparity in model behavior
- compare performance across demographic subgroups and intersections
- compute fairness metrics using multiple backends as validation
- evaluate statistical confidence and significance
- explain model behavior with attribution-based methods
- produce a structured report suitable for review and governance use

## Key fairness metrics

The analytical core of the project focuses on four primary disparity metrics:

- demographic parity difference
- equalized odds difference
- equal opportunity difference
- disparate impact ratio

These metrics are computed using independent fairness backends such as Fairlearn and AIF360, which provides cross-validation and robustness in the evaluation pipeline.

## Statistical integrity requirements

The project does not report raw disparity numbers without supporting evidence. Every disparity result is expected to include:

- a chi-squared significance test
- a p-value with alpha = 0.05
- a 95% bootstrap confidence interval
- a sample size n
- explicit handling of small-sample subgroups

A key rule is the minimum subgroup sample-size guard: subgroups with n < 30 must not be assigned computed values. Instead, they should be marked as insufficient sample and the associated metric value should be null.

## Data pipeline

BiasAperture relies on dataset ingestion and validation as a foundation. The repository uses FairFace as its primary benchmark dataset (UTKFace was profiled and cut per Cut-List #2), with data profiling and validation workflows to ensure the demographic metadata and groupings are consistent.

The project treats data quality as central to fairness auditing because subgroup analysis is only trustworthy when the dataset and metadata are appropriately structured.

## Model integration and evaluation workflow

The general workflow is:

1. ingest dataset and demographic labels
2. prepare demographic bins and subgroup definitions
3. run or load model predictions
4. compare outputs across groups
5. compute fairness metrics and confidence intervals
6. test statistical significance
7. identify important intersectional disparities
8. explain flagged issues through attribution methods
9. generate final audit report

## Explainability layer

The project includes a demographic Surrogate SHAP attribution layer (`ShapExplainerEngine`) to connect statistically significant disparities ($p < 0.05$, $n \ge 30$) with demographic indicators, plus an implemented architecture-aware Visual XAI suite (`src/bias_aperture/explainability/`: Grad-CAM for CNNs, $14\times 14$ Patch Occlusion and legacy GMAR for ViTs, Contrastive Saliency for VLMs such as SigLIP, and Eigen-CAM for Edge CNNs). Image-native pixel SHAP remains an optional/deferred capability; visual and surrogate attributions are presented strictly as exploratory clues rather than causal proof.

## Reporting and compliance

BiasAperture translates technical findings into formal audit dossiers. Each run generates a standalone, zero-network HTML dossier alongside an immutable A4 companion PDF (via headless Blink in `scripts/export_report_pdf.py`), verified by `ReportReconciler`, and aligned with:

- EU AI Act Articles 10 & 13 and Annex IV
- NIST AI Risk Management Framework 1.0 (Measure 2.11, 1.1, 1.3)
- Model Cards and Datasheets for Datasets documentation practices

## Repository structure

The repository is organized into:

- core framework under `src/bias_aperture/` (`fairness/`, `explainability/`, `report/`, `ui/`, `direct_runner.py`, `dataset_fetcher.py`, `inference.py`, `cli.py`)
- pytest verification suite under `src/tests/` (360 tests)
- datasets and 5-model canonical prediction exports under `data/processed/`
- research claims, canonical benchmark JSON/CSV, and governance material under `docs/` and `research/`
- LaTeX capstone thesis under `report/` and 20-slide Beamer defense deck under `presentation/`
- OS-detecting Web Installer Portal under `site/` and standalone zero-Python browser UI at `BiasAperture_Audit_Studio.html`
- verification, PDF export, and multi-remote sync automation under `scripts/`, `Makefile`/`make.bat`, `sync.bat`, and `gh.bat`

## Project status

BiasAperture `v1.0.0+` is fully integrated and verified across its Phase 1 diagnostic core and delivered Phase 2 extensions (`360` pytest tests and `133/133` `scripts/verify.py` deterministic checks):

- schema lock (M1) and FairFace data ingestion / automated validation-split provisioning (`dataset_fetcher.py`)
- dual-backend fairness engine (`Fairlearn` + `AIF360`) and statistical safeguards ($\chi^2$/Fisher, Holm–Bonferroni FWER, $B \ge 1,000$ stratified BCa CIs, $n < 30$ suppression)
- Surrogate SHAP attribution and Multi-Model Visual XAI suite (`Grad-CAM`, $14\times 14$ `Occlusion`, `GMAR`, `Contrastive`, `Eigen-CAM`; image-native pixel SHAP optional/deferred)
- canonical 5-model comparative benchmark across $N = 10,954$ FairFace validation images (`ResNet-34`, `ResNet-50`, `ViT-B/16 gc-1`, `ViT-B/16 gc-2`, `SigLIP`)
- offline HTML + A4 Blink PDF compliance dossiers, interactive Audit Studio (`ui/` and `BiasAperture_Audit_Studio.html`), `direct-audit` CLI workflow, and `site/` Web Installer Portal

See `research/results/synth_phase2.md` for broader Phase 2 research track dispositions (Track 22 parked, Track 23 dropped).

## Scope boundaries

BiasAperture intentionally avoids several activities:

- model retraining
- fine-tuning or debiasing
- synthetic demographic data generation
- broad mitigation workflows

The framework is designed to diagnose fairness issues, not to fix them by changing the model itself.

## Why the project matters

This project sits at the intersection of fairness auditing, statistical testing, explainable AI, and AI governance. It provides a structured way to evaluate whether a facial-analysis system is equitable across demographic groups and to communicate evidence in a way that is useful for technical, research, and regulatory review.

## Short summary

BiasAperture is a fairness diagnostic platform for facial analysis systems that measures subgroup disparities, validates them statistically, shows which features are associated with them, and presents findings in a compliance-oriented report without modifying the model itself.
