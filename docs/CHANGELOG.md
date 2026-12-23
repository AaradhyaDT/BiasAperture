# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-23

### Added (since the 5 November candidate)

- One-click Direct Audit in the CLI (`bias-aperture direct-audit`) and Audit Studio: fetches FairFace validation images, runs a Hugging Face gender classifier and audits the result (#138).
- Visual explanations for model predictions: Grad-CAM, patch occlusion, GMAR, contrastive and Eigen-CAM, chosen by model type, with a method guide and colour legend (#104, #105, #136, #147, #150).
- Web installer portal with one-command installers for Windows, macOS and Linux (#140), and a step-by-step guide from install to report (#207).
- Audit Studio: column mapping (#125), local FairFace detection (#134), cohort benchmark ticks and sample CSV preview (#129), guided demo tour (#138), and keyboard shortcuts (#195).

### Changed (since the 5 November candidate)

- Audit Studio redesign (#169) and new offset-iris logo (#181, #186, #191, #193).
- HTML and PDF reports no longer include a visual explainability section; the heatmaps stay in Audit Studio (#199).
- Removed the Audit Studio skin-tone evidence tab, which never had data to show (#204).

### Fixed (since the 5 November candidate)

- Fairness statistics: jackknife on group-sorted data, summary confidence intervals, EOD/EOP with missing conditional support, degenerate Fisher tables and single-group AIF360 audits (#159), and p-values for sparse tables with infinite odds ratios (#171).
- Data pipeline: `70+` age label, UTKFace column mapping, configuration validation and the inference cache (#160).
- Explainability: device placement, heatmap sizing and model-type detection (#161).
- Audit Studio subgroup statistics and default-run crash (#123).
- Thesis and slides: corrected cohort counts, base rates and attribution wording (#155).
- Hosted Studio now says that Direct Model and custom audits need the local app (#203).
- One-line installers download from the public mirror instead of the private repository (#252).
- Audit Studio shows "No audit yet" and hides model buttons without data in installed copies, and the `6` shortcut works again (#254).
- Installed copies of Audit Studio find the FairFace images they downloaded, and the dataset panel updates after an audit (#256).
- Reports and Audit Studio say the comparison is not meaningful when each group is exactly one predicted label, such as a gender classifier audited by gender, and explain the inflated overall gaps in race and gender audits (#258, #260).
- Audit Studio no longer reports an early browser disconnect as an error (#258, #260), and rejected uploads show their error message instead of a dropped connection (#260).
- Quieter logs: no duplicate lines, no notices about unused AIF360 features, and no missing-report warnings in installed copies (#260).

### Security (since the 5 November candidate)

- Escaping in reports and Audit Studio, and safer server and job handling (#162).
- Export filenames no longer come from raw request input (#201).

### Fixed

- ViT gc-2 dossier provenance contradiction: the header reported `86.6 Million` while the retained checkpoint, provenance block and description all measured 85.8M. The gc-1 display name no longer leaks its internal "Historical MobileNetV2 Label" audit note (#115).
- Audit Studio CSV inspection now calls the tested `/api/inspect-csv` contract instead of logging detected headers to the browser console. The bundled-export fallback is labelled with the ResNet-34 checkpoint it actually audits rather than "Custom Audited Model", and the non-existent `cockpit.html.j2` template fallback is removed (#117).

### Added

- Single runtime version source (`bias_aperture.__version__`) interpolated into every dossier footer, with a drift guard failing the build when `pyproject.toml` and the package disagree (#103).
- Two-panel empirical Pareto comparison visualization (report/src/images/benchmark_pareto_comparison.png)
  and generation script (scripts/generate_benchmark_pareto_plot.py) mapping Selection Parity (DIR)
  against Error Parity (EOD) with mathematical bounding-box zero-overlap layout.
- Cross-dossier discrepancy falsification scanner (scripts/falsify_cross_dossier_discrepancies.py)
  cross-referencing documentation, slides, and LaTeX tables against canonical JSON truth.
- Google Colab deep statistical stress-test runner (scripts/colab_statistical_stress_test.py)
  executing $B=10{,}000$ bootstrap iterations with unconditional runtime.unassign().
- Canonical 5-model empirical results table and Kleinberg-Chouldechova trade-off section in repository README.md.

### Changed

- Transitioned academic thesis (report/) to completed Capstone Project Final Report state:
  updated abstract, author contributions breakdown, Statement of AI Assistance, and Chapter 5.
- Synchronized Beamer defense presentation (presentation/slides/) from proposal defense to final
  capstone defense state across slides 01, 03, 04, 11, 12, 14, 15, and 16.
- Aligned schema appendices in report/src/backmatter/back.tex with locked SubjectRecord and
  MetricResult dataclasses; removed stale $B=200$ claim; affirmed stratified $B \ge 1{,}000$ BCa bootstrap.
- Closed Milestone M5 Closeout Issue #78 and technical synchronization Issue #98 via merged PR #96 (fffec2f).

### Added (test & integration hardening)

- `__main__.py` module entrypoint for `python -m bias_aperture` support.
- Comprehensive end-to-end integration test suite (`test_integration.py`):
  multi-group race audits, gender-axis switching, insufficient-sample guards,
  CLI error paths, and module entrypoint verification.
- Backend integrity test suite (`test_backend_integrity.py`) verifying backend
  failure isolation and divergence alerting without silent fallback.
- Metric-specific hypothesis tests (`compute_metric_specific_test`) tailoring
  contingency tests to each metric's definition: conditional TPR for EOP, joint
  TPR/FPR for EOD, and selection rate for DPD/DIR.
- Subgroup bootstrap percentile confidence intervals (`compute_subgroup_bootstrap_ci`)
  evaluating stratified empirical confidence bounds.
- Intersectional compound protected attribute axis (`--protected-attr race_gender`).
- FWER Holm–Bonferroni step-down correction wired directly into `MetricResult` records.

### Fixed

- Removed silent `AIF360Backend` fallback to `FairlearnBackend`, preventing masked
  backend failures and properly emitting `DivergenceAlert`s.
- Replaced heuristic `±0.05` subgroup confidence intervals with stratified bootstrap CIs.
- Refined BCa delete-$d$ block jackknife approximation ($n > 300$) and empirical percentile
  fallback for degraded resample support.
- Corrected AIF360 `equalized_odds_difference` vs `average_odds_difference` distinction
  in `CLAIM_LEDGER.md`.
- Scoped explainability module honestly as surrogate tabular attribution (image-native
  spatial SHAP deferred).
- Synchronized broken file paths in `specs/11-requirements-traceability.md`.

## [0.1.0] — 2026-09-05

### Added

- **Schema (M1 Lock)**: `SubjectRecord` and `MetricResult` dataclasses with
  frozen-field enforcement, demographic label taxonomies (`RACE_LABELS`,
  `GENDER_LABELS`, `AGE_LABELS`), and NFR-003 data-integrity guard
  (`MIN_SUBGROUP_SAMPLE_SIZE = 30`).
- **Data Ingestion (WP2)**: `DataIngestionPipeline` with dual-mode validation
  (STRICT / PERMISSIVE), column alias resolution, duplicate detection, cohort
  profiling, and OvR multi-class transformation.
- **Model Interface (WP1)**: `PredictionsFileInterface` for CSV/JSON batch
  ingestion; `InProcessInterface` abstract contract (stub for WP2 extension).
- **Fairness Engine (WP4)**: Dual-backend strategy pattern with
  `FairlearnBackend` and `AIF360Backend` computing the Core Four metrics
  (DPD, EOD, EOP, DIR); `CrossValidationOrchestrator` for multi-backend
  consensus verification with divergence alerting.
- **Statistical Rigour**: BCa bootstrap confidence intervals
  (`B ≥ 1,000` resamples), Pearson's χ² independence test with Fisher's exact
  test fallback for sparse 2×2 tables, and Holm–Bonferroni step-down FWER
  correction.
- **Explainability (WP4/WP5)**: `ShapExplainerEngine` with conditional
  triggering (p < 0.05, n ≥ 30), exact additive Shapley surrogate attribution
  via logistic regression proxy, and `compute_ita()` ITA colorimetry function.
- **Report Generation (WP3)**: Zero-network standalone HTML compliance reports
  via Jinja2 templates, with Model Card presentation, executive summary strip,
  severity-ordered subgroup matrices, and regulatory mapping tables (EU AI Act
  Articles 10/13, NIST AI RMF Measure 2.11).
- **CLI Orchestrator (WP5)**: `bias-aperture` console entrypoint wiring the
  full pipeline: ingestion → dual-backend fairness → conditional explainability
  → HTML report compilation.
- **CI/CD**: GitHub Actions workflow with pytest and Ruff linting on `main`.
- **Multi-remote sync**: `sync.ps1` script for automated staging, rebasing, and
  pushing across `origin`, `duo`, and `org` mirrors.
- **Documentation**: 12 specification documents (`specs/00–11`), literature
  review matrix (20 papers), proposal defense master dossier, presentation
  slides with speaker notes, and data governance guidelines.
- **Research infrastructure**: FairFace prediction scripts, dev subset
  stratification, stale-claims checker, and multi-stream research results.

### Fixed

- Harmonised AIF360 backend sign conventions for EOD (max-of-gaps) and EOP
  (unsigned absolute difference) to match Fairlearn's formulations.
- Fisher's exact test fallback for sparse 2×2 contingency tables when any
  expected cell count < 5.
- Stale surrogate SHAP / cut UTKFace claims cleaned across six documentation files.
- Node 20 deprecation warning suppression in GitHub Actions CI.

### Changed

- UTKFace formally cut from runtime scope (profiled only) due to DEX age noise
  and race-label collapse; FairFace retained as sole benchmark dataset.
- Spatial SHAP (PartitionExplainer) and ITA pipeline integration deferred to
  Phase 2; surrogate Shapley attribution serves as the production fallback.
