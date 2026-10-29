# Canonical numerical reference and historical model inventory

The reproducible result in this checkout is a numerical audit of 10,954 retained
FairFace validation prediction records. Their historical label is ResNet-34; the
exact checkpoint, processor and original inference environment are not verified.
This is not a reproduced five-model image-inference study.

## Retained evidence

- [Compact record snapshot](reference_audit_records.csv): image ID, demographic
  annotations, task truth and prediction. No images or weights are redistributed.
- [Exact metrics and report context](reference_audit_evidence.json): full-precision
  point estimates, BCa confidence intervals, raw and Holm-adjusted p-values,
  support counts, explanations and limitations.
- [Confusion counts](reference_audit_confusion_counts.csv).
- [Run manifest](reference_audit_manifest.json): real input, annotation, lockfile,
  source and output SHA-256 values, environment and observed execution status.
- [Reference walkthrough](reference_audit_walkthrough.md).
- Current reference dossier: [HTML](../../report/audit_report_val_resnet_race.html)
  | [PDF](../../report/audit_report_val_resnet_race.pdf).

Original export SHA-256:
`87b6789e85183b89e26d6293b2125e259b6d71e93818a0d88fad59f0e85a29be`.
The retained input has 10,954 unique IDs, and every ID/race/gender/age entry matches
the local FairFace validation annotation file, whose hash is recorded in the
manifest. This match does not independently establish that file's download origin
or the predictions' model lineage.

## Numerical reference

Task: binary perceived gender as annotated in FairFace; `Male` positive,
`Female` negative; race is the protected axis. Confidence intervals use the
current stratified BCa engine with B=1,000 and seed=42. The displayed p-values are
Holm-adjusted within the engine's hypothesis families; raw p-values are preserved
in the JSON evidence.

| Metric | Point estimate | 95% BCa interval | Adjusted p-value |
| --- | ---: | --- | ---: |
| DPD | 0.192464 | [0.155607, 0.222179] | 3.929316e-25 |
| DIR | 0.712729 | [0.676473, 0.760359] | 3.929316e-25 |
| EOD | 0.053343 | [0.034731, 0.068322] | 9.521554e-09 |
| EOP | 0.053343 | [0.034048, 0.068594] | 5.078162e-09 |

Accuracy is 96.1658%. All four tests reject their corresponding equal-rate null
hypotheses at alpha=0.05. The 0.10 difference and 0.80 ratio tolerances are project
diagnostic rules; they do not convert these results into legal compliance or
discrimination determinations.

Annotated Male proportions vary by race. A perfect classifier on these labels
would itself have DPD=0.183855. Consequently, the observed DPD must be interpreted
alongside the annotation composition and conditional error rates. Predicted Male
is not a beneficial selection outcome. No architectural or causal conclusion is
established by this numerical reference.

## Historical model inventory - evidence recovery remains open

| Historical model label | Claimed checkpoint/source | Current evidence status | Preserved historical dossier |
| --- | --- | --- | --- |
| ResNet-34 | dchen236/FairFace | Tabular numerical audit reproduced; exact checkpoint lineage unverified | Current reference linked above |
| ResNet-50 | crangana/trained-gender | Prediction export and run manifest not recovered; excluded from current quantitative comparison | [HTML](../../report/historical/audit_report_val_resnet50_race.html) / [PDF](../../report/historical/audit_report_val_resnet50_race.pdf) |
| MobileNetV2 | rizvandwiki/gender-classification | Prediction export and run manifest not recovered; excluded from current quantitative comparison | [HTML](../../report/historical/audit_report_val_mobilenet_race.html) / [PDF](../../report/historical/audit_report_val_mobilenet_race.pdf) |
| ViT-B/16 | rizvandwiki/gender-classification-2 | Prediction export and run manifest not recovered; excluded from current quantitative comparison | [HTML](../../report/historical/audit_report_val_vit_race.html) / [PDF](../../report/historical/audit_report_val_vit_race.pdf) |
| SigLIP2 | prithivMLmods/Realistic-Gender-Classification | Prediction export and run manifest not recovered; excluded from current quantitative comparison | [HTML](../../report/historical/audit_report_val_siglip_race.html) / [PDF](../../report/historical/audit_report_val_siglip_race.pdf) |

The missing exports may exist elsewhere; their absence here is not proof the runs
never occurred. Recover them before scheduling new inference. Their old report
values and parameter counts are not accepted as verified current measurements.
Independently trained checkpoints also differ in training data and preprocessing;
a matched checkpoint comparison would not isolate architecture as a cause.

## Reproduce

```powershell
uv run --extra dev python scripts/build_reference_audit.py `
  --predictions-file docs/research/reference_audit_records.csv `
  --output-dir scratch/reference-reproduction
```

Compare counts exactly and numeric metric fields within absolute tolerance
1e-12; timestamps, runtime and provenance paths can differ. The snapshot preserves
record order for deterministic resampling. When the local annotation CSV is
available, the runner checks its full ID/label join; otherwise that check is
explicitly recorded unavailable.

For a future image-inference reproduction, use the matching single-head structure
in `scripts/run_fairface_inference.py` and record actual immutable weight/processor
identities. The legacy three-head `scripts/predict.py` loader is not this recipe.
Do not relabel a new run as the historical export without corresponding evidence.

Issues #74 and #76 require explicit scope/evidence acceptance. This document does
not record supervisor approval, teammate sign-off, submission or final acceptance.
