# 08 - Report and Compliance

**Status:** Standalone HTML dossier, headless Blink A4 PDF exporter, and `ReportReconciler` implemented and verified

## Output contract

The report is a standalone HTML file suitable for offline opening, paired with an optional or companion A4 PDF compiled via `scripts/export_report_pdf.py` (`src/bias_aperture/report/pdf.py`). It contains model and dataset metadata, audit configuration, metric rows, statistical evidence, limitations, governance context, and machine-readable JSON-LD (`schema.org`) + `.manifest.json` / `.pdf.provenance.json` hashes. Embedded charts or explainability artifacts require zero external CDN or network requests (R-015).

Every metric row must show:

- metric name and subgroup;
- subgroup sample size;
- point estimate when reportable;
- 95% confidence interval when defined;
- exact p-value when tested; or
- an explicit `n < 30` insufficient-sample flag.

## Compliance structure

The report is organized using Model Card and Dataset Datasheet ideas. Regulatory notes map findings to relevant EU AI Act data-governance/transparency obligations and NIST AI RMF functions. These mappings provide audit context; they are not legal advice or a certification.

The training-data section must preserve the diagnostic boundary: BiasAperture audits a supplied model and does not train or modify it.

The canonical case-study dossiers are the five FairFace validation race-axis audits under `report/`:
- `report/audit_report_val_resnet_race.{html,pdf}` (ResNet-34 baseline)
- `report/audit_report_val_resnet50_race.{html,pdf}` (ResNet-50)
- `report/audit_report_val_mobilenet_race.{html,pdf}` (ViT-B/16 gc-1)
- `report/audit_report_val_vit_race.{html,pdf}` (ViT-B/16 gc-2)
- `report/audit_report_val_siglip_race.{html,pdf}` (SigLIP)

Integrity and template parity across all canonical dossiers are verified by `ReportReconciler` (`make check-reports` / `make reconcile` / `scripts/verify.py`).
