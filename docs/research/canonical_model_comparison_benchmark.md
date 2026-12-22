# Canonical Model Comparison Benchmark: Demographic Fairness Audit Across Five Vision Checkpoints

## Executive Summary & Evaluation Context

This benchmark establishes the canonical, reproducible demographic fairness comparison across five computer vision checkpoints evaluated on the complete FairFace validation cohort ($N = 10,954$). The audit evaluates post-hoc algorithmic bias under the diagnostic mandates of EU AI Act Article 10(2)(f) and the NIST AI Risk Management Framework (AI RMF 1.0).

All evaluations share an identical evaluation protocol:
- **Evaluation Cohort**: Exactly matched $10,954$ FairFace validation images with validated demographic annotations (`data/fairface-img-margin025-trainval/data/fairface_label_val.csv`, SHA-256: `19906f6917373dc19385e23ff0bacb75767fd0f99569ae6201d268af33d4c96b`).
- **Target Task**: Binary perceived gender classification (`Male` = 1 positive class, `Female` = 0 negative class).
- **Protected Axis**: Race / perceived ethnicity across 7 primary cohorts (East Asian, White, Black, Indian, Latino_Hispanic, Southeast Asian, Middle Eastern; all satisfying $n \ge 1,209$, well above the statistical suppression threshold of $n < 30$).
- **Statistical Engine**: Dual-backend computation (`Fairlearn` 0.14.0 and `AIF360` 0.6.1), $B = 1,000$ stratified BCa bootstrap resamples (seed 42), and Pearson's $\chi^2$ tests of independence with Holm-Bonferroni family-wise error rate control ($\alpha = 0.05$).

---

## Checkpoint Inventory & Provenance Verification

Historical documentation informally referenced five models but lacked unified inference manifests and contained architectural misattributions. Through remote GPU execution and Hugging Face checkpoint inspection, exact provenance and weights were established:

| Model Label | Hugging Face Repository | Pinned Commit SHA | Parameter Count | Architecture Family | Provenance & Inference Environment |
|:---|:---|:---|:---:|:---|:---|
| **ResNet-34** | `dchen236/FairFace` | N/A (historical export) | 21.3M | Residual CNN | Tabular numerical audit from retained prediction export (`reference_audit_records.csv`) |
| **ResNet-50** | `crangana/trained-gender` | `5cdda77753659b5a2910b793914f6edf98fc9600` | 25.6M | Deep Residual Bottleneck CNN | Full image inference regenerated on NVIDIA L4 GPU (`records_resnet50.csv`) |
| **ViT-B/16 gc-1** | `rizvandwiki/gender-classification` | `a2f647970d4cff44e59dbb5f90374e2ba097d91e` | 85.8M | Vision Transformer (`vit-base-patch16-224`) | **Provenance Correction**: Fine-tuned ViT-B/16 (previously mislabelled in historical notes as "MobileNetV2, 3.5M"); regenerated on NVIDIA L4 GPU (`records_vitb16_gc1.csv`) |
| **ViT-B/16 gc-2** | `rizvandwiki/gender-classification-2` | `df8baee12e3e57f12e873cb7386d34e2b02e7dc9` | 85.8M | Vision Transformer (`vit-base-patch16-224`) | Full image inference regenerated on NVIDIA L4 GPU (`records_vitb16_gc2.csv`) |
| **SigLIP** | `prithivMLmods/Realistic-Gender-Classification` | `b24f5a639be582a2082b20fb9759c53326eb2da7` | 92.9M | Sigmoid Contrastive Vision-Language | Full image inference regenerated on NVIDIA L4 GPU (`records_siglip.csv`) |

---

## Canonical 5-Model Fairness Results Matrix

All metrics are evaluated across the protected `race` axis on $N = 10,954$ validation samples. Brackets denote $95\%$ stratified BCa bootstrap confidence intervals ($B = 1,000$). Asterisks ($^*$) indicate statistical significance at $\alpha = 0.05$ under Pearson's $\chi^2$ tests of independence with Holm-Bonferroni correction.

The status column applies the same rule as the audit reports to each metric. **FAIL** means the gap is statistically significant and outside our project tolerance ($\text{DIR} \ge 0.80$; DPD, EOD and EOP $\le 0.10$). **WARN** means only one of those is true. Here, every WARN is a significant gap within the tolerance. **PASS** means neither is true. These tolerances are project screening limits, not legal or regulatory ones. The status uses the point estimate, so read it with the interval: the intervals for ResNet-50 EOD and EOP and for ViT-B/16 gc-1 DPD cross $0.10$.

| Architecture | Accuracy | DPD $[95\%\text{ CI}]$ | DIR $[95\%\text{ CI}]$ | EOD $[95\%\text{ CI}]$ | EOP $[95\%\text{ CI}]$ | Status (DPD / DIR / EOD / EOP) |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| **ResNet-34** (21.3M) | 96.2% | $0.192$ $[0.155, 0.222]^*$ | $0.713$ $[0.677, 0.761]^*$ | **$0.053$** $[0.035, 0.069]^*$ | **$0.053$** $[0.035, 0.069]^*$ | FAIL / FAIL / WARN / WARN |
| **ResNet-50** (25.6M) | 91.0% | $0.184$ $[0.143, 0.209]^*$ | $0.725$ $[0.694, 0.778]^*$ | $0.112$ $[0.085, 0.133]^*$ | $0.102$ $[0.075, 0.131]^*$ | FAIL / FAIL / FAIL / FAIL |
| **ViT-B/16 gc-1** (85.8M) | 80.2% | **$0.112$** $[0.082, 0.137]^*$ | **$0.851$** $[0.819, 0.889]^*$ | $0.232$ $[0.183, 0.269]^*$ | **$0.037$** $[0.023, 0.050]^*$ | FAIL / WARN / FAIL / WARN |
| **ViT-B/16 gc-2** (85.8M) | 82.7% | $0.277$ $[0.236, 0.308]^*$ | $0.527$ $[0.493, 0.582]^*$ | $0.276$ $[0.233, 0.307]^*$ | $0.276$ $[0.233, 0.307]^*$ | FAIL / FAIL / FAIL / FAIL |
| **SigLIP** (92.9M) | 85.3% | $0.283$ $[0.248, 0.321]^*$ | $0.557$ $[0.512, 0.597]^*$ | $0.246$ $[0.208, 0.275]^*$ | $0.246$ $[0.205, 0.275]^*$ | FAIL / FAIL / FAIL / FAIL |

---

## Diagnostic Insights & Mathematical Trade-Offs

1. **The Inherent Trade-Off Between Fairness Criteria**:
   - When base rates of the target condition differ across demographic groups, demographic parity ($\text{DPD} = 0, \text{DIR} = 1.0$) and equalized odds ($\text{EOD} = 0$) cannot both hold exactly unless the classifier's true- and false-positive rates are equal. This does not rule out meeting the $\text{DIR} \ge 0.80$ and $\text{EOD} \le 0.10$ cutoffs together; none of these five models did. Kleinberg et al. (2016) and Chouldechova (2017) prove related conflicts between calibration or predictive parity and error balance.
   - In the FairFace validation cohort, ground-truth annotated male proportions differ across racial groups, yielding an intrinsic base rate disparity of $\text{DPD} = 0.1839$. Consequently, a classifier exhibiting low error disparity (such as ResNet-34 with $\text{EOD} = 0.053$) naturally reflects underlying dataset base rates in its demographic parity metrics ($\text{DIR} = 0.713$).

2. **Error Parity vs. Selection Parity Winners**:
   - **ResNet-34** achieves the highest classification accuracy ($96.2\%$) and is within the $0.10$ project tolerance for error parity ($\text{EOD} = 0.053$), making it the superior diagnostic candidate where false positive and false negative equity is paramount.
   - **ViT-B/16 gc-1** is the only model above the $0.80$ selection parity limit, which is modelled on the US EEOC 4/5ths rule ($\text{DIR} = 0.851$), but exhibits significant conditional error disparity ($\text{EOD} = 0.232$). Crucially, its True Positive Rate gap is minimal ($\text{EOP} = 0.037$), revealing that its error disparity stems predominantly from disparate False Positive Rates across demographic groups.

3. **Generalization & Fine-Tuning Vulnerability**:
   - The contrast between **ViT-B/16 gc-1** and **ViT-B/16 gc-2** (both $85.8\text{M}$ parameter Vision Transformers derived from `google/vit-base-patch16-224-in21k`) illustrates the decisive impact of fine-tuning dynamics: gc-2 demonstrates severe disparities across both selection ($\text{DIR} = 0.527$) and error rates ($\text{EOD} = 0.276$), outside the project tolerance on all four metrics.
   - **SigLIP** ($92.9\text{M}$), despite modern multimodal pretraining, exhibits substantial demographic error disparity ($\text{EOD} = 0.246$) on facial demographic classification, underscoring that scale alone does not mitigate subgroup performance gaps.

---

## Retained Evidence & Artifact Directory

The full evidence chain supporting this comparison is committed to the repository:

- **Run Manifest**: [canonical_model_comparison_manifest.json](canonical_model_comparison_manifest.json) — Complete machine-readable configuration, hardware specs, Hugging Face checkpoint SHAs, and input/output SHA-256 hashes.
- **Detailed Numerical Results**: [canonical_model_comparison_results.json](canonical_model_comparison_results.json) — Point estimates, $95\%$ BCa confidence intervals, $\chi^2$ statistics, degrees of freedom, and raw/adjusted $p$-values.
- **Compact Record Snapshots**:
  - ResNet-34: [reference_audit_records.csv](reference_audit_records.csv) (SHA-256: `a74dac2f487ddc248caf75bd5617465b786cf6649b2fa20647e2673bc6582a25`)
  - ResNet-50: [records_resnet50.csv](records_resnet50.csv) (SHA-256: `b72c441a3a89ac374b1562a0a5b689fe44a02fda9c7a5d9df53d98d0dc0969af`)
  - ViT-B/16 gc-1: [records_vitb16_gc1.csv](records_vitb16_gc1.csv) (SHA-256: `6c86d48c63ded6c00c2edf87bb29caf13f87456703cc026d24fdd29ef917bd4d`)
  - ViT-B/16 gc-2: [records_vitb16_gc2.csv](records_vitb16_gc2.csv) (SHA-256: `393b126feb9585e55ca02f5100b8054c30e325e7aeb687578bcc26384a206b61`)
  - SigLIP: [records_siglip.csv](records_siglip.csv) (SHA-256: `4bb87c08a39825baeefd676da21453f501f6a980b80bbc6fb05fd0392c5ffc11`)

---

## Deterministic Reproduction

To recompute the canonical fairness matrix and statistical test suite across all five models:

```powershell
uv run --extra dev python scripts/compute_canonical_benchmarks.py
```

To recompute the reference numerical baseline audit:

```powershell
uv run --extra dev python scripts/build_reference_audit.py `
  --predictions-file docs/research/reference_audit_records.csv `
  --output-dir scratch/reference-reproduction
```
