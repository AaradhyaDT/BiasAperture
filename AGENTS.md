# AGENTS.md — Developer & AI Agent Guidelines

This repository contains **BiasAperture**, a demographic bias auditing platform for computer vision models. All AI coding agents operating on this codebase must follow the rules and constraints below.

---

## 1. Non-Negotiable Project Constraints

1. **Strict Diagnostic Scope**:
   - The platform **only** ingests datasets, runs model inferences, measures demographic disparities, computes statistical confidence, summarizes demographic associations with an additive logistic surrogate and optional architecture-aware post-hoc Visual XAI overlays (Grad-CAM, $14\times 14$ Patch Occlusion, GMAR, Contrastive Saliency, Eigen-CAM; image-native pixel SHAP remains optional/deferred), and outputs diagnostic reports. Historical speedup and fidelity figures require retained measurement evidence before reuse.
   - **DO NOT** implement model retraining, fine-tuning, weights debiasing, or synthetic image generation.

2. **Schema Invariance (Milestone M1)**:
   - Any modification to `src/bias_aperture/schema.py` (`SubjectRecord`, `MetricResult`, label taxonomies) is a **breaking change** across both development streams.
   - Subgroups with $n < 30$ samples must **never** carry computed values; they must have `insufficient_sample=True` and `metric_value=None` (enforced by `MetricResult.__post_init__`).

3. **Statistical Integrity**:
   - Every reported disparity metric must be accompanied by:
     - Chi-squared significance test ($p$-value, $\alpha=0.05$).
     - 95% Bootstrap Confidence Interval ($B \ge 1,000$ resamples).
     - Explicit sample size $n$.

---

## 2. Directory Layout & Module Ownership

```
BiasAperture/
├── src/
│   ├── bias_aperture/
│   │   ├── schema.py              # Locked demographic and metric schemas (M1)
│   │   ├── config.py              # YAML audit configuration loader
│   │   ├── model_interface.py     # PredictionsFileInterface & InProcessInterface
│   │   ├── cli.py                 # CLI entry point and argument-to-pipeline dispatch
│   │   ├── cli_parser.py          # CLI option and parser definitions (audit, direct-audit, ui)
│   │   ├── pipeline.py            # Reusable end-to-end audit execution
│   │   ├── direct_runner.py       # One-click FairFace fetch + HF inference + audit runner
│   │   ├── dataset_fetcher.py     # Stratified FairFace validation fetcher & cache
│   │   ├── dataset_adapters.py    # Dataset normalization adapters
│   │   ├── inference.py           # Cached batched Hugging Face / PyTorch inference
│   │   ├── data_ingestion.py      # Ingestion pipeline (legacy import facade)
│   │   ├── ingestion_contracts.py # Validation, configuration, and cohort contracts
│   │   ├── ingestion_validation.py # Row and schema validation behavior
│   │   ├── cohort_profiling.py    # Subgroup and intersectional support profiles
│   │   ├── transformations.py     # Label transformations such as one-vs-rest
│   │   ├── explainability.py      # Legacy import facade for explainability package
│   │   ├── explainability/        # Surrogate SHAP + Grad-CAM, Occlusion, GMAR, Contrastive, Eigen-CAM
│   │   ├── fairness/              # WP4 — backend adapters, orchestration, metrics, statistics
│   │   ├── report/                # Report context, analysis, narrative, rendering, PDF, reconciliation
│   │   └── ui/                    # Audit Studio server, job manager, dataset scanner, serializer & templates
│   └── tests/                     # Pytest suite organized by subsystem (297 tests)
├── docs/                          # Meta-documentation, research benchmarks, and team briefings
│   ├── research/                  # Canonical benchmarks, reference traces, and claim ledgers
│   └── team_briefings/            # Plain-language 0-100% guide & defense playbook
├── presentation/                  # 20 Beamer & Canva defense slide blueprints and speaker notes
├── report/                        # LaTeX report source and compiled main.pdf + compliance dossiers
├── site/                          # OS-detecting Web Installer Portal & remote uv bootstrappers
├── scripts/                       # Orchestration, sync, site build, PDF export, and verification scripts
│   ├── sync.ps1                   # Full PowerShell synchronization engine
│   ├── sync.bat                   # Windows execution wrapper
│   ├── sync.sh                    # POSIX shell execution wrapper
│   └── verify.py                  # Deterministic verification suite (108 checks)
├── BiasAperture_Audit_Studio.html # Standalone zero-Python Audit Studio bundle
├── install.bat / install.sh       # One-click local installers (--direct for PyTorch & Visual XAI)
├── launch_studio.bat / .sh        # One-click Audit Studio launchers
├── gh.bat                         # Zero-friction GitHub CLI workflow wrapper
├── sync.bat                       # Root forwarder to scripts/sync.bat
├── Makefile                       # Universal POSIX build & sync interface
├── make.bat                       # Zero-dependency Windows make dispatcher
└── pyproject.toml                 # Ruff & pytest configuration
```

---

## 3. Build & Test Commands

- **Universal Makefile Entrypoints** (Recommended across POSIX & build pipelines; Windows: `make.bat`):
  - **Run tests**: `make test` (or `uv run --extra dev pytest`)
  - **Lint code**: `make lint` (or `uv run --extra dev ruff check src/`)
  - **Format code**: `make format` (or `uv run --extra dev ruff format src/`)
  - **Deterministic verification**: `make verify` (or `uv run --extra dev python scripts/verify.py`)
  - **Full local CI gate**: `make ci` (format check, lint, verify, pytest)
  - **Generate audit report**: `make audit`
  - **Export companion PDF**: `make pdf`
  - **Reconcile / check dossiers**: `make reconcile` / `make check-reports`
  - **Launch / export Audit Studio**: `make ui` / `make ui-static`
  - **Clean cache artifacts**: `make clean`
- **GitHub Issue & PR Governance (`.\gh.bat`)**:
  - Use `.\gh.bat issue-create`, `.\gh.bat task`, `.\gh.bat pr create --body-file <path>`, and `.\gh.bat close-verified`.
- **Cross-Platform Multi-Remote Sync**:
  - **Universal**: `make sync ARGS="-m 'type(scope): summary (#issue)'"` (or `make sync -m "..."` on Windows)
  - **Windows**: `.\sync.bat -m "type(scope): summary (#issue)"` (or `.\scripts\sync.bat`)
  - **Linux / macOS**: `./scripts/sync.sh -m "type(scope): summary (#issue)"` (or `pwsh -File ./scripts/sync.ps1`)

---

## 4. Git & Branching Strategy

- **`main`**: Canonical baseline and active research/development branch. All verification, documentation, and reporting converge directly here.
- **Historical Stream Checkpoints (Preserved)**:
  - `feat/stream-data`: Stream A (WP2) — Data ingestion & test matrix (fully absorbed into `main`).
  - `feat/stream-report`: Stream B (WP3) — Report template scaffolding (fully absorbed into `main`).
  - `feat/ui-ux-report`: UI/UX & Jinja2 design iterations (fully absorbed into `main`).
  - `feat/wp4-engine`: WP4 — Fairness backends & statistical testing (fully absorbed into `main`).
  - `feat/wp5-integration`: WP5 — Orchestration & mock-to-real integration (fully absorbed into `main`).
  - `feat/audit-studio`: Phase 2 — Dual-runtime interactive Audit Studio, zero-Python engine & worked arithmetic (fully absorbed into `main`).
  - `update-literature-review`: PR #1 matrix & literature expansion (merged into `main`).
    _(Note: These branches are intentionally preserved as milestone snapshots across remotes; new work should branch from or target `main` directly)._

Always write conventional commit messages: `feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`. Include issue references (e.g., `(#22)` or `#22`) so that the `.github/workflows/audit-trail-linker.yml` CI workflow automatically attaches verified SHA-1 audit comments directly to the relevant GitHub issue.

- **Peer Review Protocol**:
  - When Aaradhya opens a PR: assign `AaradhyaDT` and request review from `tiixsha` (`gh pr create --assignee AaradhyaDT --reviewer tiixsha`).
  - When Tisha (`tiixsha`) opens a PR: assign `tiixsha` and request review from `AaradhyaDT` (`gh pr create --assignee tiixsha --reviewer AaradhyaDT`).

---

## 5. Report Harmonization & Export Standards (HTML & PDF)

All compliance dossiers generated by BiasAperture must adhere to the **`compliance-report-harmonizer`** standard:

1. **Harmonized Lexicon**:
   - **Harmonized**: Disparate backend primitives (Fairlearn group rates vs. AIF360 classification metrics) and regulatory articles (EU AI Act vs. NIST AI RMF) must be reconciled into consistent point estimates and compliance cross-references.
   - **Standardized**: Ingestion and reporting strictly adhere to Milestone M1 schema invariants ($n < 30$ sample suppression, 95% BCa bootstrap CIs, Pearson's $\chi^2$ significance tests).
   - **Uniform**: Visual card hierarchy, badge semantics (`PASS` = green, `WARN` = amber, `FAIL` = red, `GUARD` = indigo), and typography are identical across browser and print.
   - **Interoperable**: Dossiers operate simultaneously as air-gapped web dashboards, paginated A4 PDFs, and machine-readable `schema.org` JSON-LD.
   - **Cohesive**: Narrative descriptions, SVG metric whiskers, and datasheets fit together without contradictions.

2. **Offline Contract (R-015)**:
   - Exactly **0** external network requests: no external CDN scripts, no Google Fonts, no remote stylesheets, no external images.
   - All charts must be rendered as **raw inline `<svg>`** elements via Jinja2 macros.

3. **Dual-Format Output & Cross-Platform Headless Blink PDF Engine**:
   - Every audit output should provide both a standalone HTML dossier and an immutable A4 companion PDF.
   - PDF compilation must use `python scripts/export_report_pdf.py <report.html> <report.pdf>`.
   - **Platform Discovery Priority**:
     1. **Windows (Primary Development Environment)**: Automatically resolves `chrome.exe` and `msedge.exe` in `Program Files` and `LocalAppData`.
     2. **Linux (Servers, Containers & GitHub Actions CI)**: Resolves `google-chrome-stable`, `chromium-browser`, and `/usr/bin/chromium` using `--no-sandbox` and `--disable-setuid-sandbox` container flags.
     3. **macOS**: Resolves `/Applications/Google Chrome.app` or Homebrew chromium.

---

## 6. Milestone M5 Scope, Canonical Benchmark & Reference Walkthrough

- **Evaluation Population**: FairFace validation cohort ($N = 10,954$ released images).
- **Polarity & Task**: Binary perceived gender (`Male` = 1 positive, `Female` = 0 negative) across 7 primary racial cohorts (all satisfying $n \ge 1,209$).
- **Retained Evidence**: The reference prediction export is numerically reproducible. ResNet-50 (`crangana/trained-gender`), ViT-B/16 gc-1 (`rizvandwiki/gender-classification`, 85.8M, previously mislabelled MobileNetV2), ViT-B/16 gc-2 (`rizvandwiki/gender-classification-2`, 85.8M) and SigLIP (`prithivMLmods/Realistic-Gender-Classification`, 92.9M) prediction exports are tracked under Issue #76. A model name alone does not establish checkpoint lineage.
- **Explainability Evidence Status**: `docs/research/benchmark_native_shap_vs_surrogate.md` records unsupported historical timing/fidelity claims and the evidence needed for a measured comparison. Do not present fixed timing constants as live benchmark results.
- **Canonical Benchmark Manifest**: `docs/research/canonical_model_comparison_benchmark.md` (machine-readable run manifest, parameter counts, and comparison table).
- **Reference Audit Trace (Issue #75)**: `docs/research/reference_audit_walkthrough.md` (provides exact step-by-step arithmetic from CSV confusion counts to report badges).
- **Historical Defense Planning**: `docs/team_briefings/JOINT_CAPSTONE_STATE_REVIEW.md` retains rehearsal structure but its older manually assembled numbers are superseded. Use `docs/REPORT_REVIEW_GUIDE.md` and the current numerical evidence for audit interpretation.


