# BiasAperture

### A Diagnostic Framework for Demographic Bias Auditing in Facial Analysis Systems

**BiasAperture audits prediction records for demographic disparities and generates standalone HTML/PDF diagnostic reports.**

Developed as a capstone project for the **Fusemachines AI Fellowship Program** (Kathmandu, Nepal), the framework provides an end-to-end diagnostic pipeline. It evaluates demographic disparities across race, gender, age, and intersectional cohorts using **Fairlearn** and **AIF360**. Eligible findings include metric-specific tests and 95% bootstrap confidence intervals; unavailable evidence is marked explicitly.

**Authors:** Aaradhya Dev Tamrakar, Tisha Manandhar
**Supervisor:** Shreejan Kisee, Teaching Assistant, Fusemachines AI Fellowship
**License:** MIT

---

## Overview

Facial analysis systems deployed in commercial and public domains frequently exhibit significant performance disparities across demographic cohorts. Auditing these models requires more than calculating aggregate accuracy; it demands standardized demographic data ingestion, mathematically consistent disparity metrics, statistical significance testing, and interpretable documentation.

BiasAperture addresses these challenges through a non-invasive, diagnostic pipeline:

- **Dual-Backend Verification**: Obtains binary group-rate primitives from **Fairlearn** and **AIF360** and compares canonical unsigned disparities. Agreement checks point estimates; bootstrap, hypothesis tests, and report code are shared and are not independently cross-validated.
- **Statistical Inference & Safeguards**: Couples every disparity metric with a 95% BCa Bootstrap Confidence Interval ($B \ge 1,000$), Pearson's $\chi^2$ test of independence (with Fisher's exact test fallback for sparse contingency tables), and automated suppression guards for underrepresented cohorts ($n < 30$).
- **Surrogate Attribution**: Summarizes associations between demographic indicators and predicted labels. These associations do not establish causes of disparity or explain image pixels.
- **Offline Compliance Reporting**: Compiles comprehensive, standalone HTML audit reports with inline vector visualizations and metadata cards, fully compatible with air-gapped evaluation environments.
- **Regulatory Traceability**: Maps all evaluation metrics and data governance checks directly to international standards, including **Articles 10 and 13 of the EU AI Act** and **NIST AI RMF 1.0 (Measure 2.11)**.

---

## Reproducible numerical reference

The current [HTML](report/audit_report_val_resnet_race.html) and
[PDF](report/audit_report_val_resnet_race.pdf) audit 10,954 unique retained FairFace
validation prediction records. The task is annotated perceived gender, Male is
positive, and race is the protected axis. The export was historically labelled
ResNet-34; its original checkpoint and preprocessing lineage remain unverified.

| Headline metric | Estimate | 95% stratified BCa interval |
| :--- | ---: | :--- |
| DPD | 0.192464 | [0.155607, 0.222179] |
| DIR | 0.712729 | [0.676473, 0.760359] |
| EOP | 0.053343 | [0.034048, 0.068594] |
| EOD | 0.053343 | [0.034731, 0.068322] |

All four headline tests are significant after the reported Holm adjustment.
Statistical significance differs from a practical tolerance breach. Annotated
gender proportions differ across cohorts: even a perfect classifier on these
records would have DPD 0.183855. Prediction-rate gaps alone do not establish
discriminatory model errors.

The report embeds an audit-flow visual, cohort composition comparisons, labelled
uncertainty intervals and detailed subgroup tables for both technical and
non-technical readers. See the [reading guide](docs/REPORT_REVIEW_GUIDE.md) and
[reference walkthrough](docs/research/reference_audit_walkthrough.md) for inputs,
confusion counts, exact metrics and reproduction commands. Run `make audit`
(Windows: `make.bat audit`) to recompute the retained records and export both
formats.

Earlier gender/intersectional and other-model dossiers are preserved with hashes
under [report/historical](report/historical/README.md). They are not accepted as
current comparative results until their inputs and provenance are recovered and
checked. Unsupported SHAP speedup/fidelity figures are withdrawn.

---

## Core Principles & Scope Boundaries

1. **Strictly Diagnostic & Evaluative**: BiasAperture is engineered purely for auditing, benchmarking, and reporting. It operates externally on datasets and prediction outputs. It does **not** modify model weights, perform in-processing debiasing, or generate synthetic data.
2. **Statistical Integrity over Bare Thresholds**: Subgroups with fewer than 30 samples ($n < 30$) are marked with `insufficient_sample=True` and have their computed values suppressed from point estimates to prevent ungrounded claims.
3. **Reproducibility & Offline Portability**: The full pipeline—from dataset profiling to report compilation—executes locally without external network dependencies, remote CDN scripts, or third-party tracking.

---

## System Architecture

```mermaid
flowchart TD
    subgraph INTAKE["Intake & Ingestion"]
        D1[("Demographic Dataset<br/>(e.g., FairFace)")]
        P1[/"Model Predictions<br/>(CSV / JSON)"/]
    end

    subgraph CORE["BiasAperture Core Pipeline"]
        ING["Data Ingestion & Invariant Validation<br/><code>data_ingestion.py</code>"]
        MIF["Model Interface<br/><code>model_interface.py</code>"]
        ENG["Harmonized Fairness Engine<br/><code>FairlearnBackend</code> · <code>AIF360Backend</code>"]
        STAT["Statistical Validation Layer<br/>BCa Bootstrap CIs · χ² Tests · n≥30 Guards"]
        EXP["Surrogate Attribution Layer<br/><code>explainability.py</code>"]
    end

    subgraph OUTPUT["Compliance & Deliverables"]
        REP["Report Generator<br/><code>report/generator.py</code>"]
        HTML["Standalone Compliance Report (HTML)"]
        REG["Regulatory Mapping<br/>EU AI Act Art. 10/13 · NIST AI RMF"]
    end

    D1 --> ING
    P1 --> MIF
    ING --> ENG
    MIF --> ENG
    ENG --> STAT
    STAT --> EXP
    STAT --> REP
    EXP --> REP
    REG --> REP
    REP --> HTML
```

### Module Breakdown

| Module | Location | Primary Responsibility |
| :--- | :--- | :--- |
| **Schema & Contracts** | `src/bias_aperture/schema.py` | Locked data models, demographic taxonomies, and metric container definitions. |
| **Data Ingestion** | `src/bias_aperture/data_ingestion.py` | Column alias mapping, demographic validation, missing value handling, and cohort support profiling. |
| **Model Interface** | `src/bias_aperture/model_interface.py` | Prediction ingestion contracts supporting batch CSV/JSON formats and extensible model abstractions. |
| **Fairness Metrics** | `src/bias_aperture/fairness/` | Dual-backend strategy pattern cross-validating binary Core Four metrics; general multiclass auditing is deferred. |
| **Statistical Analysis** | `src/bias_aperture/fairness/statistics.py` | BCa bootstrap confidence intervals, chi-square and Fisher's exact tests, and backend divergence checks. |
| **Explainability** | `src/bias_aperture/explainability.py` | Surrogate feature attribution on statistically flagged disparities to identify influential demographic axes. |
| **Report Generation** | `src/bias_aperture/report/` | Offline Jinja2 HTML report generator embedding interactive CSS, vector charts, and regulatory matrices. |
| **CLI Orchestration** | `src/bias_aperture/cli.py` | Command-line interface coordinating end-to-end audit runs and configuration. |

---

## Supported Fairness Metrics & Regulatory Standards

BiasAperture focuses on four foundational disparity metrics, evaluating both marginal demographic axes and compound intersectional groups:

| Metric | Target Measurement | Evaluation Logic | Regulatory Reference |
| :--- | :--- | :--- | :--- |
| **Demographic Parity Difference (DPD)** | Selection rate parity | Difference in selection rates between highest and lowest recipient groups. | EU AI Act Art. 10(2)(f) |
| **Disparate Impact Ratio (DIR)** | Relative prediction rate | Ratio of the lowest to highest positive-prediction rates; 0.80 is a project diagnostic guideline, not compliance certification. | US EEOC / NIST AI RMF 2.11 |
| **Equal Opportunity Difference (EOP)** | True Positive Rate parity | Maximum absolute difference in TPR across demographic subgroups. | EU AI Act Art. 10(2)(f) |
| **Equalized Odds Difference (EOD)** | Comprehensive error parity | Maximum of TPR difference and FPR difference across demographic subgroups. | NIST AI RMF Measure 2.11 |

---

## Installation & Setup

BiasAperture uses [`uv`](https://github.com/astral-sh/uv) for fast, reproducible dependency management.

### 1. Clone Repository & Install Dependencies

```bash
# Clone the repository
git clone https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models.git
cd BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models

# Synchronize virtual environment and dependencies
uv sync --extra dev
```

### 2. Run Quality Checks & Test Suite

Using standard `make` (cross-platform / Linux / macOS):
```bash
make test        # Run pytest test suite
make lint        # Check Ruff linting
make format      # Format codebase
make verify      # Deterministic verification suite (AST, lint, SHA integrity)
```

Or directly via `uv`:
```bash
# Run pytest test suite
uv run --extra dev pytest

# Check formatting and linting
uv run --extra dev ruff check src/
uv run --extra dev ruff format --check src/
```

---

## Usage Guide

The framework is driven by the `bias-aperture` command-line utility.

Install the fairness extra for either backend (`uv sync --extra fairness` or
`pip install '.[fairness]'`). The examples explicitly select that extra.
The task vocabulary is the union of truth and prediction labels and must contain
at most two distinct values. The sorted second label is positive: `1` for `0/1`
and `Male` for `Female/Male`. For a single observed label, `1`/`True` is positive;
other sole labels are negative. General multiclass One-vs-Rest is not implemented
and fails before a report is produced. Protected groups can still have many labels.

Demographic surrogate associations run by default for significant, eligible
disparities. Use `--no-explain` to skip them (`--explain` enables them explicitly).
Generated reports retain attribution values and unavailable statuses. These
full-audit associations concern surrogate prediction log-odds, not causal drivers
of the disparity or image-level explanations; image-native SHAP remains deferred.
If the canonical backend fails, the CLI exits unsuccessfully and writes no report.
A secondary-backend failure is flagged in both logs and the report as incomplete
cross-library validation.

### Running a Single-Axis Bias Audit

Audit model predictions across a single demographic axis (e.g., race) with dual-backend validation and 1,000 bootstrap resamples:

```bash
uv run --extra fairness bias-aperture audit \
  -i data/processed/fairface_predictions_val.csv \
  -a race \
  --true-label-col true_gender \
  --predicted-label-col predicted_gender \
  --race-col subgroup_race \
  --gender-col subgroup_gender \
  --age-col subgroup_age \
  -o report/audit_val_race.html \
  --backend dual \
  --bca-resamples 1000
```

### Running an Intersectional Bias Audit

Audit compound demographic intersections (e.g., race $\times$ gender) to uncover compounding bias patterns:

```bash
uv run --extra fairness bias-aperture audit \
  -i data/processed/fairface_predictions_val.csv \
  -a race_gender \
  --true-label-col true_gender \
  --predicted-label-col predicted_gender \
  --race-col subgroup_race \
  --gender-col subgroup_gender \
  --age-col subgroup_age \
  -o report/audit_val_race_gender.html \
  --backend dual \
  --bca-resamples 1000
```

### Reviewing the Audit Report

Open the generated HTML report in any browser to inspect:
- Subgroup contingency and representation profiles
- Core Four disparity measurements with dual-backend cross-checks
- 95% BCa bootstrap confidence interval error bars
- Asymptotic $\chi^2$ independence test results and $p$-values
- Article-by-article compliance mapping against the EU AI Act and NIST AI RMF

---

## Repository Layout

```
BiasAperture/
├── data/                       # Dataset schemas, alignment notes, and test predictions
│   ├── README.md               # Dataset sourcing and preprocessing instructions
│   └── processed/              # Validation prediction datasets
├── docs/                       # Project documentation, specifications, and literature reviews
│   ├── literature-review-matrix.md # Survey of 20 foundational fairness and CV papers
│   ├── DATA_GOVERNANCE.md      # Data governance and ethics protocol
│   ├── schema-lock-m1.md       # Canonical schema definition
│   └── PROPOSAL_DEFENSE_MASTER_DOSSIER.md # Comprehensive defense and evaluation dossier
├── presentation/               # Capstone defense slide deck (LaTeX Beamer & Canva blueprints)
│   ├── main.tex                # 18-slide Beamer presentation source
│   ├── main.pdf                # Compiled slide deck
│   └── speaker_notes.md        # Presentation script and defense talking points
├── report/                     # Academic capstone thesis report & generated audit artifacts
│   ├── main.tex                # Academic capstone thesis document source
│   ├── main.pdf                # Compiled LaTeX capstone report
│   ├── references.bib          # BibTeX academic citations
│   └── *.html                  # Generated compliance audit reports
├── scripts/                    # Exploratory analysis and verification scripts
├── specs/                      # Technical specification documents (00 through 11)
├── src/                        # Implementation source code
│   ├── bias_aperture/          # Core framework package
│   │   ├── cli.py              # CLI entry point
│   │   ├── data_ingestion.py   # Data validation and profiling
│   │   ├── explainability.py   # Surrogate feature attribution
│   │   ├── model_interface.py  # Model prediction ingestion
│   │   ├── schema.py           # Core schemas and data containers
│   │   ├── fairness/           # Dual-backend disparity engine & statistics
│   │   └── report/             # Offline HTML compliance report generator
│   └── tests/                  # Pytest verification test suite
├── pyproject.toml              # Package definition and dependencies
├── uv.lock                     # Deterministic dependency lockfile
└── LICENSE                     # MIT License
```

---

## Research & Benchmark Dataset

BiasAperture benchmarks demographic fairness on the **FairFace** dataset (Kärkkäinen & Joo, 2021), comprising 97,698 balanced facial images across 7 race categories, 2 gender categories, and 9 age intervals. Detailed dataset download instructions and column alignment mappings are provided in [`data/README.md`](data/README.md).

---

## Project Documentation & Academic Artifacts

- **Academic Report**: Comprehensive proposal report in [`report/main.pdf`](report/main.pdf)
- **Defense Slide Deck**: 18-slide LaTeX Beamer deck in [`presentation/main.pdf`](presentation/main.pdf) with accompanying [speaker notes](presentation/speaker_notes.md)
- **Literature Review Matrix**: Structured survey of 20 academic papers in [`docs/literature-review-matrix.md`](docs/literature-review-matrix.md)
- **Technical Specifications**: Modular architectural specs in [`specs/`](specs/)
- **Data Governance Policy**: Ethics and licensing protocol in [`docs/DATA_GOVERNANCE.md`](docs/DATA_GOVERNANCE.md)
- **Research Knowledge Bases**: Google NotebookLM & Gemini workspaces catalogued in [`docs/NOTEBOOKS.md`](docs/NOTEBOOKS.md)

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
