# 11 - Requirements Traceability

**Status:** Authoritative traceability baseline synchronized with `report/src/chapters/requirements.tex` and fellowship PRD (`docs/fellowship/BiasAperture_User_Requirement_Document.pdf`) — covering FR-001–FR-011 and NFR-001–NFR-010 with legacy UTKFace (formally cut per Cut-List #2) cleanly excised.

---

## 1. Functional Requirements Matrix (FR-001 to FR-011)

| Requirement ID & Title | Specification | Implementation Anchor | Evidence & Test Anchor | Status |
| --- | --- | --- | --- | --- |
| **FR-001: Data Ingestion & Alignment** | [02](02-data-model.md), [04](04-intake-and-classification.md) | `src/bias_aperture/data_ingestion.py`, `schema.py`, `dataset_fetcher.py` | `src/tests/ingestion/test_data_ingestion.py`, `src/tests/schema/test_schema.py`, `src/tests/test_dataset_fetcher.py` | Implemented / Tested |
| **FR-002: Dual-Mode Model Interface** | [03](03-orchestrator.md), [04](04-intake-and-classification.md) | `src/bias_aperture/model_interface.py`, `inference.py`, `direct_runner.py` | `src/tests/ingestion/test_model_interface.py`, `src/tests/test_direct_inference.py`, `src/tests/test_direct_ui_jobs.py` | Implemented / Tested |
| **FR-003: Core Four Metric Computation** | [05](05-audit-engine.md) | `src/bias_aperture/fairness/backends.py`, `backend_adapters.py`, `base.py` | `src/tests/fairness/test_fairness_backends.py`, `src/tests/fairness/test_backend_integrity.py`, `src/tests/fairness/test_known_answer_fairness_metrics.py` | Implemented / Tested |
| **FR-004: Statistical Significance Testing** | [06](06-statistics-and-confidence.md) | `src/bias_aperture/fairness/statistics.py` | `src/tests/fairness/test_fairness_statistics.py`, `src/tests/fairness/test_adversarial_audit_fuzzer.py` | Implemented / Tested |
| **FR-005: Explainability & Visual XAI** | [07](07-explainability.md) | `src/bias_aperture/explainability/` (demographic surrogate `shap.py`, `gradcam.py`, `occlusion.py`, `gmar.py`, `contrastive.py`, `eigencam.py`, `dispatcher.py`) | `src/tests/explainability/test_explainability.py`, `test_gradcam.py`, `test_gradcam_validation.py`, `test_multi_xai.py`, `test_spatial_shap.py` (image-native pixel SHAP deferred) | Implemented / Tested (surrogate + Visual XAI; pixel SHAP deferred) |
| **FR-006: Report Generation & Companion PDF** | [08](08-report-and-compliance.md) | `src/bias_aperture/report/generator.py`, `pdf.py`, `reconciler.py` | `src/tests/report/test_report_generator.py`, `test_report_pdf_export.py`, `test_report_reconciler.py`, `test_offline_report_contract.py` | Implemented / Tested |
| **FR-007: Regulatory Traceability** | [08](08-report-and-compliance.md) | `src/bias_aperture/report/generator.py`, `analysis.py`, `narrative.py` | `src/tests/report/test_analysis.py`, `test_narrative.py`, `test_reader_evidence.py` | Implemented / Tested |
| **FR-008: Orchestration, CLI & Audit Studio** | [03](03-orchestrator.md) | `src/bias_aperture/cli.py`, `cli_parser.py`, `pipeline.py`, `src/bias_aperture/ui/` | `src/tests/cli/test_cli.py`, `src/tests/cli/test_config.py`, `src/tests/test_ui_studio.py`, `src/tests/test_web_installer_portal.py` | Implemented / Tested |
| **FR-009: Licensing Acknowledgement** | [10](10-security-and-governance.md) | `docs/DATA_GOVERNANCE.md` (documented governance; no blocking CLI prompt) | Dataset provenance & licensing documentation in `docs/DATA_GOVERNANCE.md` | **Documented Governance / Deferred UX Extension** — Dataset licensing terms are documented; an interactive blocking CLI acknowledgement prompt remains deferred. |
| **FR-010: Regulatory Evidence Traceability** | [03](03-orchestrator.md), [08](08-report-and-compliance.md), [10](10-security-and-governance.md) | `src/bias_aperture/report/generator.py`, `reconciler.py`, `cli.py` | `src/tests/integration/test_reference_evidence.py`, `test_verification_gates.py`, `src/tests/test_version_consistency.py` | Implemented / Tested |
| **FR-011: Calibration & Threshold Audits** | [05](05-audit-engine.md) | WP4 analytical extensions / Phase 2 track | Analytical evaluation profiles & calibration specifications | **Deferred to Phase 2** — Core Four metrics and statistical testing cover the primary audit scope; calibration curve assessment and threshold sensitivity analysis are planned as Phase 2 analytical extensions once the baseline case study is finalized. |

---

## 2. Non-Functional Requirements Matrix (NFR-001 to NFR-010)

| Requirement ID & Title | Specification | Implementation Anchor | Evidence & Test Anchor | Status |
| --- | --- | --- | --- | --- |
| **NFR-001: Statistical Rigour ($\alpha = 0.05$)** | [06](06-statistics-and-confidence.md) | `src/bias_aperture/fairness/statistics.py`, `schema.py` | Exact $p$-value assertions in `src/tests/fairness/test_fairness_statistics.py` | Implemented / Tested |
| **NFR-002: Uncertainty Quantification ($B \ge 1{,}000$)** | [06](06-statistics-and-confidence.md) | `src/bias_aperture/fairness/statistics.py` | Bootstrap CI tests & metadata verification in `src/tests/fairness/test_fairness_statistics.py` | Implemented / Tested |
| **NFR-003: Data-Integrity Guard ($n < 30$)** | [02](02-data-model.md), [06](06-statistics-and-confidence.md) | `src/bias_aperture/schema.py` (`MetricResult.__post_init__`) | Boundary schema tests in `src/tests/schema/test_schema.py` (`insufficient_sample=True`) | Implemented / Tested |
| **NFR-004: Performance** | [00](00-overview-and-mvp-scope.md), [09](09-verification.md) | Orchestrator & batch pipeline | Runtime profiling on dev subset & validation split | Implemented / Tested |
| **NFR-005: Modularity** | [01](01-architecture.md) | Decoupled module boundaries (`ModelInterface`, `FairnessBackend`, `BaseVisualExplainer`) | Test suite modularity & Ruff boundary checks | Implemented / Tested |
| **NFR-006: Reproducibility** | [06](06-statistics-and-confidence.md) | `pyproject.toml`, `uv.lock`, fixed random seeds | Deterministic test execution (`random_state=42`) & `scripts/verify.py` | Implemented / Tested |
| **NFR-007: Portability** | [00](00-overview-and-mvp-scope.md) | Pure Python stack across Linux, macOS, and Windows | Multi-OS CI workflows, installers & path-agnostic test suites | Implemented / Tested |
| **NFR-008: Explainability Performance** | [07](07-explainability.md) | `src/bias_aperture/explainability/` | Bounded surrogate attribution and configured Visual XAI sample subsets (`src/tests/explainability/`) | Implemented / Tested |
| **NFR-009: Reproducibility & Report Integrity** | [08](08-report-and-compliance.md), [10](10-security-and-governance.md) | `src/bias_aperture/report/`, `cli.py` | SHA-256 report/PDF bundle verification, `.manifest.json`, and `ReportReconciler` (HMAC optional/future) | Implemented / Tested |
| **NFR-010: Statistical Power Guidance** | [06](06-statistics-and-confidence.md) | Fairness statistics layer / power analysis track | Statistical sample size sensitivity & power calculation specs | **Deferred to Phase 2** — The NFR-003 guard ($n < 30$ suppression) and BCa bootstrap CIs provide baseline sample-size awareness; formal a priori power analysis (effect size → required $n$) is planned as a Phase 2 extension. |

---

## 3. Source Requirements and Authority

The formal IEEE 830-style requirement statements originate in [report/src/chapters/requirements.tex](../report/src/chapters/requirements.tex), the fellowship PRD ([BiasAperture_User_Requirement_Document.pdf](../docs/fellowship/BiasAperture_User_Requirement_Document.pdf)), and the planning records ([schema-lock-m1.md](../docs/schema-lock-m1.md), [BiasAperture-AT](../docs/BiasAperture-AT.md)). This document serves as the implementation-facing verification anchor ensuring continuous traceability from statutory requirements to executable tests.

When implementation and research prose disagree, record the discrepancy, prefer the locked schema and executable tests for current behavior, and label unresolved decisions rather than silently choosing a value.
