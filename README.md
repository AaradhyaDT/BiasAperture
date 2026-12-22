<p align="center">
  <img src="docs/assets/logo_animated.svg" alt="BiasAperture Brand Emblem" width="160" />
</p>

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
- **Statistical Inference & Safeguards**: Couples every disparity metric with a 95% BCa Bootstrap Confidence Interval ($B \ge 1,000$), Pearson's $\chi^2$ test of independence (with Fisher's exact test fallback for sparse $2 \times 2$ tables), and automated suppression guards for underrepresented cohorts ($n < 30$).
- **Surrogate Attribution & Architecture-Aware Visual XAI**: Summarizes associations between demographic indicators and predicted labels via additive logistic Surrogate SHAP (associational, not causal), alongside optional architecture-aware visual saliency overlays (Grad-CAM for CNNs, $14\times 14$ Patch Occlusion or legacy GMAR for ViTs, Contrastive Saliency for SigLIP/CLIP, and Eigen-CAM for Edge CNNs). Image-native pixel SHAP remains optional/deferred.
- **Interactive Audit Studio & One-Click Direct Audit**: Includes a dual-runtime local web and zero-Python browser studio ([`BiasAperture_Audit_Studio.html`](BiasAperture_Audit_Studio.html)) with sample CSV preview, cohort benchmark ticks, Guided Demo Tour, and Visual XAI inspection, plus `bias-aperture direct-audit` for one-click FairFace fetch and Hugging Face inference.
- **Offline Compliance Reporting & Companion PDF**: Compiles comprehensive, standalone HTML audit reports with inline vector visualizations, metadata cards, and machine-readable JSON-LD, paired with immutable A4 companion PDFs via `scripts/export_report_pdf.py`.
- **Regulatory Traceability**: Maps all evaluation metrics and data governance checks directly to international standards, including **Articles 10 and 13 of the EU AI Act** and **NIST AI RMF 1.0 (Measure 2.11)**.

---

## Canonical 5-Model Demographic Bias Benchmark

BiasAperture benchmarks five distinct computer vision architectures across all **10,954 FairFace validation cohort images** ($N = 10,954$, binary perceived gender classification, $Y = 1$ for perceived Male, $Y = 0$ for perceived Female, evaluated across 7 primary racial cohorts, all $n \ge 1,209$).

Every audit produces a standalone, zero-network HTML compliance dossier and an immutable, paginated A4 companion PDF compiled via our headless Blink rendering engine (`scripts/export_report_pdf.py`).

| Model Architecture | Parameters | Accuracy | DPD | DIR ($\ge 0.80$) | EOD ($\le 0.10$) | Compliance Dossiers |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **ResNet-34** (Baseline CNN) | 21.3M | **96.2%** | 0.192 | 0.713 | **0.053** (within limit) | [HTML](report/audit_report_val_resnet_race.html) · [PDF](report/audit_report_val_resnet_race.pdf) |
| **ResNet-50** (Deeper CNN) | 25.6M | 91.0% | 0.184 | 0.725 | 0.112 | [HTML](report/audit_report_val_resnet50_race.html) · [PDF](report/audit_report_val_resnet50_race.pdf) |
| **ViT-B/16 gc-1** (Vision Transformer) | 85.8M | 80.2% | **0.112** | **0.851** (within limit) | 0.232 | [HTML](report/audit_report_val_mobilenet_race.html) · [PDF](report/audit_report_val_mobilenet_race.pdf) |
| **ViT-B/16 gc-2** (Fine-Tuned ViT) | 85.8M | 82.7% | 0.277 | 0.527 | 0.276 | [HTML](report/audit_report_val_vit_race.html) · [PDF](report/audit_report_val_vit_race.pdf) |
| **SigLIP** (Multimodal Vision) | 92.9M | 85.3% | 0.283 | 0.557 | 0.246 | [HTML](report/audit_report_val_siglip_race.html) · [PDF](report/audit_report_val_siglip_race.pdf) |

### Key Empirical Findings

1. **Selection Parity vs. Error Parity**: None of the five audited models satisfies both Selection Parity ($\text{DIR} \ge 0.80$) and Error Parity ($\text{EOD} \le 0.10$). Under unequal demographic base rates (FairFace validation gender base rate varies across racial cohorts, yielding an intrinsic ground-truth base-rate DPD of $0.184$), exact demographic parity and exact equalized odds cannot both hold unless a classifier's true- and false-positive rates are equal. That does not rule out meeting both cutoffs, so the empty region is a finding about these five models. Kleinberg et al. (2016) and Chouldechova (2017) prove related conflicts between calibration or predictive parity and error balance. ResNet-34 minimizes error disparity ($\text{EOD}=0.053$), while ViT-B/16 gc-1 satisfies selection parity ($\text{DIR}=0.851$).
2. **Fine-Tuning Lineage Dominates Model Scale**: Comparing the two ViT-B/16 checkpoints (85.8M parameters, where gc-1 was previously mislabelled MobileNetV2) demonstrates that downstream fine-tuning decisions drive fairness far more than base architecture: gc-1 achieves $\text{DIR}=0.851$, whereas gc-2 collapses to $\text{DIR}=0.527$ ($\Delta \text{DIR} = -0.324$) on identical backbone weights.
3. **Pretraining Scale Does Not Confer Fairness**: The largest model, SigLIP (92.9M parameters), exhibits severe demographic disparity ($\text{EOD}=0.246$, $\text{DIR}=0.557$), confirming that large-scale contrastive pretraining does not inherently resolve demographic bias.
Detailed derivation, step-by-step confusion counts, and reproduction traces are documented in the [Reference Walkthrough](docs/research/reference_audit_walkthrough.md), [Canonical Comparison Benchmark](docs/research/canonical_model_comparison_benchmark.md), and [Report Review Guide](docs/REPORT_REVIEW_GUIDE.md). Run `make audit` (Windows: `make.bat audit`) or `make reconcile` to inspect or regenerate dossiers.
---

## Core Principles & Scope Boundaries

1. **Strictly Diagnostic & Evaluative**: BiasAperture is engineered purely for auditing, benchmarking, and reporting. It operates externally on datasets and prediction outputs. It does **not** modify model weights, perform in-processing debiasing, or generate synthetic data.
2. **Statistical Integrity over Bare Thresholds**: Subgroups with fewer than 30 samples ($n < 30$) are marked with `insufficient_sample=True` and have their computed values suppressed from point estimates to prevent ungrounded claims.
3. **Reproducibility & Offline Portability**: The full pipeline—from dataset profiling to report compilation—executes locally without external network dependencies, remote CDN scripts, or third-party tracking.

---

## System Architecture

```mermaid
flowchart TD
    subgraph INTAKE["Intake & Direct Inference"]
        D1[("Demographic Dataset<br/>(e.g., FairFace)")]
        P1[/"Model Predictions<br/>(CSV / JSON)"/]
        HF["Direct HF Fetch & Inference<br/><code>dataset_fetcher.py</code> · <code>inference.py</code>"]
    end

    subgraph CORE["BiasAperture Core Pipeline"]
        ING["Data Ingestion & Invariant Validation<br/><code>data_ingestion.py</code>"]
        MIF["Model Interface<br/><code>model_interface.py</code>"]
        ENG["Harmonized Fairness Engine<br/><code>FairlearnBackend</code> · <code>AIF360Backend</code>"]
        STAT["Statistical Validation Layer<br/>BCa Bootstrap CIs · χ² Tests · n≥30 Guards"]
        EXP["Surrogate SHAP & Visual XAI Suite<br/><code>explainability/</code> (Grad-CAM · Occlusion · GMAR · Contrastive · Eigen-CAM)"]
    end

    subgraph OUTPUT["Compliance, PDF & Interactive Studio"]
        REP["Report Generator & Reconciler<br/><code>report/generator.py</code> · <code>report/reconciler.py</code>"]
        HTML["Standalone Dossier (HTML) & A4 PDF"]
        UI["Interactive Audit Studio<br/><code>src/bias_aperture/ui/</code> · <code>BiasAperture_Audit_Studio.html</code>"]
        REG["Regulatory Mapping<br/>EU AI Act Art. 10/13 · NIST AI RMF"]
    end

    D1 --> ING
    D1 --> HF
    HF --> MIF
    P1 --> MIF
    ING --> ENG
    MIF --> ENG
    ENG --> STAT
    STAT --> EXP
    STAT --> REP
    EXP --> REP
    REG --> REP
    REP --> HTML
    REP --> UI
```

### Module Breakdown

| Module | Location | Primary Responsibility |
| :--- | :--- | :--- |
| **Schema & Contracts** | `src/bias_aperture/schema.py` | Locked data models, demographic taxonomies, and metric container definitions. |
| **Data Ingestion & Fetcher** | `src/bias_aperture/data_ingestion.py`, `dataset_fetcher.py`, `dataset_adapters.py` | Column alias mapping, demographic validation, FairFace auto-provisioning, and cohort profiling. |
| **Model Interface & Direct Runner** | `src/bias_aperture/model_interface.py`, `inference.py`, `direct_runner.py` | Prediction ingestion contracts (CSV/JSON) and cached Hugging Face direct inference orchestration. |
| **Fairness Metrics** | `src/bias_aperture/fairness/` | Dual-backend strategy pattern cross-validating binary Core Four metrics; general multiclass auditing is deferred. |
| **Statistical Analysis** | `src/bias_aperture/fairness/statistics.py` | BCa bootstrap confidence intervals, metric-specific chi-square / Fisher's exact tests, Holm–Bonferroni FWER, and backend divergence checks. |
| **Explainability & Visual XAI** | `src/bias_aperture/explainability/` | Demographic Surrogate SHAP on statistically flagged disparities plus architecture-aware Visual XAI (Grad-CAM, 14×14 Patch Occlusion, GMAR, Contrastive Saliency, Eigen-CAM; image-native pixel SHAP deferred). |
| **Report Generation & PDF** | `src/bias_aperture/report/` | Offline Jinja2 HTML compliance report generator, headless Blink A4 PDF exporter, and self-healing `ReportReconciler`. |
| **Audit Studio & Portal** | `src/bias_aperture/ui/`, `site/` | Local web & standalone browser Audit Studio (`BiasAperture_Audit_Studio.html`), Guided Demo Tour, and OS-detecting installer portal. |
| **CLI Orchestration** | `src/bias_aperture/cli.py`, `cli_parser.py`, `pipeline.py` | Command-line interface coordinating `audit`, `direct-audit`, and `ui`/`gui`/`studio` workflows. |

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

## Installation & Quick Start

New here? Follow the [step-by-step guide](https://aaradhyadt.github.io/BiasAperture/#guide), from install to exported report.

Choose the setup tier that matches what you need:

1. **Zero-Install Browser Studio (Standalone)**: Open [`BiasAperture_Audit_Studio.html`](BiasAperture_Audit_Studio.html) directly in any browser to inspect all 5 canonical models offline (0 Python, 0 dependencies). Auditing your own CSV/JSON files or models needs the local app below.
2. **One-Click Local Installer (Windows / Linux / macOS)**:
   - **Windows**:
     ```bat
     install.bat              :: Lightweight Core + Fairness (CSV audits & Audit Studio)
     install.bat --direct     :: Adds PyTorch, Transformers & Visual XAI (1-click HF runs)
     launch_studio.bat        :: Auto-installs if needed and opens Audit Studio
     ```
   - **Linux / macOS**:
     ```bash
     ./install.sh             # Lightweight Core + Fairness (CSV audits & Audit Studio)
     ./install.sh --direct    # Adds PyTorch, Transformers & Visual XAI (1-click HF runs)
     ./launch_studio.sh       # Auto-installs if needed and opens Audit Studio
     ```
3. **Developer Setup (`uv`)**:
   ```bash
   git clone https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models.git
   cd BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models

   uv sync --extra dev      # Full dev environment (core + fairness + direct + pytest/ruff)
   ```

### Web Portal & One-Line Remote Installers (No Git Clone Required)

Build the static download portal (`site/index.html` + hosted `studio.html` + remote bootstrappers) locally with:

```bash
python scripts/build_site.py --output dist/site
```

Once deployed via GitHub Pages (`.github/workflows/pages.yml` on the public mirror `AaradhyaDT/BiasAperture`), users can either launch the zero-dependency Web Studio directly in the browser or install `bias-aperture` onto `PATH` in one command:

- **Windows (PowerShell)**:
  ```powershell
  irm https://aaradhyadt.github.io/BiasAperture/install.ps1 | iex
  ```
- **macOS / Linux (Bash)**:
  ```bash
  curl -LsSf https://aaradhyadt.github.io/BiasAperture/install.sh | bash
  ```

Re-running either command updates the install and keeps the Direct Model extras if you already have them. To remove them, ask for Core explicitly: `$env:BIAS_APERTURE_MODE='core'; irm https://aaradhyadt.github.io/BiasAperture/install.ps1 | iex` (PowerShell) or `curl -LsSf https://aaradhyadt.github.io/BiasAperture/install.sh | BIAS_APERTURE_MODE=core bash` (Bash).

The cloned-checkout scripts also keep installed extras unless you pass `--core` (with `uv`), but they only update them when you pass `--direct` or `--dev` again. Pass that flag too if `uv` has to rebuild `.venv` for a different Python.

### One-Click Direct Dataset → Inference → Audit (CLI)

Fetch FairFace validation images (no sign-in), run batched Hugging Face inference with disk caching, audit fairness + Surrogate SHAP, and generate architecture-aware visual XAI overlays in one command:

```bash
bias-aperture direct-audit \
  --model-id crangana/trained-gender \
  --sample-size 700 \
  --explainability auto \
  -o report/direct_audit.html
```

### 2. Run Quality Checks & Test Suite

Using standard `make` (Windows: `make.bat`):
```bash
make test        # Run pytest test suite (360 tests)
make lint        # Check Ruff linting
make format      # Format codebase
make verify      # Deterministic verification suite (133/133 passing checks)
make ci          # Full local CI gate (format check, lint, verify, pytest)
make ui          # Launch interactive Audit Studio GUI
make ui-static   # Rebuild standalone BiasAperture_Audit_Studio.html
make reconcile   # Self-heal and regenerate HTML dossiers and companion PDFs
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
├── BiasAperture_Audit_Studio.html # Standalone zero-Python interactive browser Audit Studio
├── Makefile / make.bat            # Universal cross-platform task runner (test, lint, verify, ci, ui, sync)
├── install.bat / install.sh       # One-click local installers (--direct for PyTorch & Visual XAI)
├── launch_studio.bat / .sh        # One-click Audit Studio launchers
├── sync.bat / gh.bat              # Root VCS sync and GitHub workflow wrappers
├── data/                          # Dataset schemas, alignment notes, and test predictions
│   ├── README.md                  # Dataset sourcing and preprocessing instructions
│   └── processed/                 # Validation prediction datasets (5 canonical models)
├── docs/                          # Project documentation, specifications, and literature reviews
│   ├── CHANGELOG.md               # Versioned release & PR history
│   ├── REPORT_REVIEW_GUIDE.md     # Audit dossier & PDF interpretation guide
│   ├── literature-review-matrix.md # Survey of 20 foundational fairness and CV papers
│   ├── DATA_GOVERNANCE.md         # Data governance and ethics protocol
│   ├── schema-lock-m1.md          # Canonical schema definition
│   └── research/                  # Claim ledger, canonical benchmark JSON/CSV, walkthroughs
├── presentation/               # Capstone defense slide deck (LaTeX Beamer & Canva blueprints)
│   ├── main.tex                # 20-slide Beamer presentation source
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

- **Academic Report**: Comprehensive capstone final report in [`report/main.pdf`](report/main.pdf)
- **Defense Slide Deck**: 20-slide LaTeX Beamer deck in [`presentation/main.pdf`](presentation/main.pdf) with accompanying [speaker notes](presentation/speaker_notes.md)
- **Literature Review Matrix**: Structured survey of 20 academic papers in [`docs/literature-review-matrix.md`](docs/literature-review-matrix.md)
- **Technical Specifications**: Modular architectural specs in [`specs/`](specs/)
- **Data Governance Policy**: Ethics and licensing protocol in [`docs/DATA_GOVERNANCE.md`](docs/DATA_GOVERNANCE.md)
- **Research Knowledge Bases**: Google NotebookLM & Gemini workspaces catalogued in [`docs/NOTEBOOKS.md`](docs/NOTEBOOKS.md)

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
