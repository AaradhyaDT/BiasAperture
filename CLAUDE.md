# CLAUDE.md — Assistant Instructions for BiasAperture

For complete governance, verification rules, report harmonization standards, and Milestone M5 benchmark constraints, refer to [`@AGENTS.md`](AGENTS.md) (Single Source of Truth).

## Project Overview

**BiasAperture** is a diagnostic and evaluative framework for auditing demographic bias in third-party facial analysis systems developed for the Fusemachines AI Fellowship (AIF) 2026.

- **Diagnostic Scope**: BiasAperture detects and reports bias; it does **not** mitigate bias, retrain models, or generate synthetic faces.
- **Benchmark Dataset**: Primary: FairFace (97,698 released images on disk: 86,744 train, 10,954 validation across 7 race groups); UTKFace was profiled and formally cut per Cut-List #2.
- **Research Syntheses**: `docs/research/` (`HIGH_LEVEL_SYNTHESIS.md`, `MID_LEVEL_ARCHITECTURE.md`, `LOW_LEVEL_SPECIFICATION.md`, `CLAIM_LEDGER.md`, `canonical_model_comparison_benchmark.md`).
- **Regulatory Mapping**: EU AI Act Articles 10 & 13 / Annex IV, NIST AI RMF 1.0 (Measure 2.11, 1.1, 1.3).

---

## Commands & Workflows

### Environment & Verification

We use `uv` and root `Makefile` / `make.bat` for deterministic dependency and verification workflows (`297` pytest tests, `108/108` `scripts/verify.py` checks).

```bash
# Universal Makefile targets (Windows: make.bat)
make test           # Run full pytest test suite (serial default)
make lint           # Run ruff check src/
make format         # Format src/ with ruff (88-char limit)
make verify         # Run deterministic AST, lint, SHA, and report checks
make ci             # Full local CI gate (format check, lint, verify, pytest)
make ui             # Launch interactive Audit Studio GUI
make ui-static      # Build standalone zero-Python BiasAperture_Audit_Studio.html
```

### Git & Sync Workflow

Always follow the Track B PR workflow (`.\gh.bat` + `.\sync.bat`) for collaborative work, and never run raw `git commit` or `git push`. Always include issue references (`(#<issue_number>)`) in commit messages to trigger automated SHA-1 audit comments on GitHub Issues via `.github/workflows/audit-trail-linker.yml`.

```powershell
# Create tracked issue and isolate branch
.\gh.bat issue-create --title "[Type] Summary" --type Task --assignee "AaradhyaDT" --label "documentation" --body-file ".\scratch\body.md"
git switch -c feat/my-change-#<issue_number>

# Auto-sync to configured remotes (origin, duo, org)
.\sync.bat -m "feat(scope): your descriptive message (#<issue_number>)" -Issue <issue_number>

# Pull only with autostash
.\sync.bat -PullOnly
```

---

## Architecture & Locked Contracts

### 1. Schema Invariants (M1 Lock — `src/bias_aperture/schema.py`)

- **Race Labels (7)**: `White`, `Black`, `Latino_Hispanic`, `East Asian`, `Southeast Asian`, `Indian`, `Middle Eastern`
- **Gender Labels (2)**: `Male`, `Female`
- **Age Labels (9)**: `0-2`, `3-9`, `10-19`, `20-29`, `30-39`, `40-49`, `50-59`, `60-69`, `70+`
- **Core Four Disparity Metrics**:
  - `demographic_parity_difference`
  - `equalized_odds_difference`
  - `equal_opportunity_difference`
  - `disparate_impact_ratio`

### 2. Statistical & Safety Guards

- **NFR-003 (Sample Size Guard)**: `MIN_SUBGROUP_SAMPLE_SIZE = 30`. Subgroups with $n < 30$ **must** set `insufficient_sample=True` and `metric_value=None`. Never fabricate values for small sample bins.
- **NFR-001 (Significance)**: $\alpha = 0.05$ (metric-specific Chi-squared / Fisher's exact test with Holm-Bonferroni correction).
- **NFR-002 (Uncertainty)**: $\ge 1,000$ stratified BCa bootstrap resamples for 95% confidence intervals (`ci_lower`, `ci_upper`).

### 3. Implemented Extensions (Phase 2)

- **Multi-Model Visual XAI Suite (`src/bias_aperture/explainability/`)**: Additive logistic Surrogate SHAP (default tabular attribution) alongside architecture-aware visual saliency (`GradCamExplainer`, `14x14` `OcclusionExplainer`, `GMARExplainer`, `ContrastiveExplainer`, `EigenCamExplainer`). Image-native pixel SHAP remains optional/deferred.
- **Interactive Audit Studio (`src/bias_aperture/ui/` & `BiasAperture_Audit_Studio.html`)**: Dual input modes, sample CSV preview, cohort benchmark ticks, Guided Demo Tour, and Visual XAI metadata/method guide/legend.
- **One-Click Direct Audit (`bias-aperture direct-audit`)**: Fetches FairFace validation data, runs cached Hugging Face inference, and compiles full dossiers.
- **Web Installer Portal (`site/`)**: Static portal and remote `uv` bootstrappers (`install.ps1` / `install.sh`).

---

## Historical Workstream Checkpoints

All Phase 1 and Audit Studio workstreams (`feat/stream-data`, `feat/stream-report`, `feat/ui-ux-report`, `feat/wp4-engine`, `feat/wp5-integration`, `feat/audit-studio`) have been absorbed into `main` and are preserved as milestone snapshots. New work branches directly from `main` as `<type>/<slug>-#<ID>`.

---

## Coding Standards

- **Style**: PEP 8 compliance, 88 character line limit enforced by `ruff`.
- **Typing**: Strict type hints (`from __future__ import annotations`, `typing`, `dataclasses`).
- **Interfaces**: Strategy pattern for fairness backends (`FairnessBackend`), Adapter pattern for model interface (`ModelInterface`).
