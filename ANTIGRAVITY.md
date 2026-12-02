# ANTIGRAVITY.md — Google Antigravity & Gemini Coding Guidelines

## Mission & Purpose
This file provides specialized context and execution instructions for **Google DeepMind Antigravity** agents operating within the **BiasAperture** repository. Canonical project rules and constraints live in [`@AGENTS.md`](AGENTS.md) (Single Source of Truth).

---

## Key Context & Metadata
- **Project**: BiasAperture `v1.0.0` (Capstone Project for Fusemachines AI Fellowship 2026)
- **Authors**: Aaradhya Dev Tamrakar (`AaradhyaDT`) & Tisha Manandhar (`tiixsha`)
- **Supervisor**: Shreejan Kisee (TA, Fusemachines AI Fellowship)
- **Primary References**:
  - `AGENTS.md` (Canonical agent constraints, repo layout, commands, and report standards)
  - `docs/BiasAperture-AT.md` (Master planning and trait-based task breakdown)
  - `docs/schema-lock-m1.md` (Locked M1 schema reference)
  - `docs/NOTEBOOKS.md` (Project NotebookLM & Gemini research workspaces)
  - `docs/literature-review-matrix.md` (20 foundational research papers)
  - `docs/research/` (`CLAIM_LEDGER.md`, `canonical_model_comparison_benchmark.md`, `HIGH_LEVEL_SYNTHESIS.md`, `MID_LEVEL_ARCHITECTURE.md`, `LOW_LEVEL_SPECIFICATION.md`)
  - `report/src/chapters/systemArchitectureAndMethodology.tex` (Architecture, WBS, and Cut-List)

---

## Historical Workstream & Delivered Phase 2 State

| Workstream / Extension | Branch / Milestone | Primary Owner | State |
|---|---|---|---|
| **Stream Data (WP2)** | `feat/stream-data` | **Tisha (`@tiixsha`)** | Absorbed into `main` — FairFace ingestion & validation, disk count audit (97,698), demographic profiling |
| **Stream Report (WP3)** | `feat/stream-report` | **Tisha (`@tiixsha`)** | Absorbed into `main` — Jinja2 offline HTML report + Blink A4 PDF engine, Model Cards & Datasheets, EU AI Act & NIST mapping |
| **WP4 Detection Engine** | `feat/wp4-engine` | **Aaradhya (`@AaradhyaDT`)** | Absorbed into `main` — Pure-math metrics, Fairlearn + AIF360 backends, metric-specific $\chi^2$ + Holm–Bonferroni, BCa bootstrap CIs |
| **WP5 Integration & CLI** | `feat/wp5-integration` | **Aaradhya (`@AaradhyaDT`)** / Joint | Absorbed into `main` — Surrogate SHAP attribution, `bias-aperture` CLI, 5-model canonical benchmark |
| **Phase 2 Extensions** | `main` (PRs #120–#152) | **Aaradhya (`@AaradhyaDT`)** / Joint | Delivered — Interactive Audit Studio (`ui/` & standalone HTML), `direct-audit`, Multi-Model Visual XAI suite (`explainability/`), Web Installer Portal (`site/`). Verification suite: **297 pytest tests**, **108/108 `scripts/verify.py` checks**. |

---

## Operating Invariants for Antigravity

Phase 2 research tracks (Tracks 21–38) are documented in `research/research tracks/PHASE2_CONTEXT.md` and `research/results/synth_phase2.md`. Track 22 is parked, Track 23 is dropped, and all Phase 2 extensions remain additive to the M1 schema and diagnostic-only scope.

1. **Tooling, Verification & Sync Execution**:
   - Always run Python commands, linting, and tests via `uv` or `Makefile` / `make.bat`:

     ```powershell
     uv run --extra dev pytest
     uv run --extra dev ruff check src/
     uv run --extra dev ruff format src/
     uv run --extra dev python scripts/verify.py
     ```
   - Never run raw `git commit` or `git push`. Sync remotes (`origin`, `duo`, `org`) via `.\sync.bat` (or `make sync`):
     ```powershell
     .\sync.bat -m "feat(scope): detailed summary (#<issue_number>)" -Issue <issue_number>
     ```
   - Use `.\gh.bat` for GitHub issues, checklist tasks, and PR creation (with `--body-file` for multi-line markdown).
   - **Issue Linking & Audit Trail Convention**:
     - Always tag relevant issue numbers `(#<issue_number>)` in commit messages.
     - GitHub Actions (`.github/workflows/audit-trail-linker.yml`) automatically detects `#<number>` references on push to `main` and appends a verified 40-character SHA-1 audit trail comment on the issue.

2. **Schema Protection**:
   - Never alter `SubjectRecord` or `MetricResult` field signatures in `src/bias_aperture/schema.py` without explicit multi-stream synchronization.
   - Enforce NFR-003 sample-size guard ($n \ge 30$) in all metric computations.

3. **Report & LaTeX Integrity**:
   - Only tracked LaTeX source and compiled `report/main.pdf` / `presentation/main.pdf` are preserved in version control.
   - LaTeX build artifacts (`.aux`, `.bbl`, `.toc`, `.log`, `.nav`, `.snm`, `.out`, etc.) must remain gitignored and cleaned after compilation.
