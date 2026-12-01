# 01 - Architecture

**Status:** Implemented and tested across core CLI, Direct Audit, Visual XAI, PDF export, and Audit Studio

## Pipeline

```mermaid
flowchart TD
    A["Predictions CSV / JSON<br/>or Direct HF Fetch & Inference"] --> B["ModelInterface & Data Ingestion<br/>(SubjectRecord Validation)"]
    B --> C["CLI / Pipeline / Direct Runner<br/>(audit · direct-audit · ui)"]
    C --> D["Fairness Backends<br/>(Fairlearn + AIF360)"]
    D --> E["Statistical Evidence<br/>(Chi-squared, BCa Bootstrap CIs, MetricResult Rows)"]
    E --> F["Explainability Layer<br/>(Surrogate SHAP + Architecture-Aware Visual XAI)"]
    F --> G["Standalone HTML Compliance Dossier<br/>(Air-Gapped, Inline SVG, JSON-LD)"]
    G --> H["Companion A4 PDF & Audit Studio<br/>(Headless Blink Engine · Local/Static UI)"]
```

## Components

| Component | Responsibility | Status |
| --- | --- | --- |
| `model_interface.py` | Adapt prediction files or in-process model output to records | Implemented and tested (`PredictionsFileInterface`, `InProcessInterface`) |
| `dataset_fetcher.py`, `inference.py`, `direct_runner.py` | Stratified FairFace validation fetch, cached batched HF inference, and 1-click audit | Implemented and tested |
| `data_ingestion.py` | Validate and normalize demographic and task columns | Implemented and tested |
| `fairness/` | Compute and harmonize disparity metrics (`FairlearnBackend`, `AIF360Backend`) | Implemented and tested |
| `fairness/statistics.py` | Metric-specific p-values, Holm–Bonferroni FWER, and BCa confidence intervals | Implemented and tested |
| `explainability/` | Demographic Surrogate SHAP plus Grad-CAM, 14×14 Occlusion, GMAR, Contrastive, and Eigen-CAM | Implemented and tested (image-native pixel SHAP deferred) |
| `report/` | Render offline HTML dossiers, headless Blink A4 PDFs, and `ReportReconciler` checks | Implemented and tested |
| `ui/` & `site/` | Interactive Audit Studio (server + static HTML) and OS-detecting Web Installer Portal | Implemented and tested |
| `cli.py` / `cli_parser.py` | Connect `audit`, `direct-audit`, and `ui`/`gui`/`studio` workflows | Implemented and tested |

## Design rules

Fairness backends follow a Strategy-style interface so independent implementations can be compared. Input adapters follow an Adapter-style boundary so the audit engine consumes one internal record shape. The schema boundary is the controlling contract between all stages.

The architecture is diagnostic only. No stage owns training, retraining, weight modification, or synthetic data creation.

## Deferred architecture

Image-native pixel SHAP empirical benchmarking, calibration curve audits (FR-011), and formal a priori statistical power analysis (NFR-010) remain deferred Phase 2 items. Future extensions must preserve the M1 schema and statistical safeguards.

See the [mid-level architecture reference](../docs/research/MID_LEVEL_ARCHITECTURE.md) for design rationale and [verification](09-verification.md) for evidence expectations.
