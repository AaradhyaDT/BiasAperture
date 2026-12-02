# 09 - Verification

**Status:** Active verification specification (297 pytest tests + 108 `scripts/verify.py` checks)

## Required checks

1. Unit and integration tests (`uv run --extra dev pytest`, currently 297 tests) cover schema invariants, ingestion, model interfaces, backend harmonization, known-answer metrics, statistical tests, multi-model Visual XAI, Direct Audit, Audit Studio, web portal contracts, PDF export, and report reconciliation.
2. Deterministic verification (`uv run --extra dev python scripts/verify.py`, 108 checks) enforces Python AST validity, Ruff lint/formatting, authentic commit SHA references, and `ReportReconciler` integrity across all canonical HTML/PDF dossiers.
3. Cross-dossier consistency (`python scripts/falsify_cross_dossier_discrepancies.py`) and stale-claim pre-commit checks (`python scripts/check_stale_claims.py`) guard against numerical drift and unqualified claims.
4. The full local CI gate (`make ci`) combines Ruff format/lint checks, `scripts/verify.py`, and `pytest` serially.
5. FairFace record counts, label alignment, and subgroup support are recorded as empirical evidence rather than inferred from documentation.
6. Runtime and reproducibility claims include command, input artifact, environment, seed where applicable, and observed result.

## Evidence statuses

- `Implemented`: source behavior exists.
- `Tested`: an automated or repeatable check verifies it.
- `Partially implemented`: a bounded path works but broader behavior is missing.
- `Deferred`: research or future work, not an MVP claim.
- `Needs confirmation`: requires team/TA or final artifact review.

The final report and proposal tables should be derived from sealed evidence in [`docs/research/CLAIM_LEDGER.md`](../docs/research/CLAIM_LEDGER.md), not from unverified planning text.
