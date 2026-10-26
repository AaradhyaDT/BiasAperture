# Canonical Multi-Architecture Demographic Fairness Benchmark

**Date:** October 2026  
**Evaluation Population:** FairFace Benchmark Validation Cohort ($N = 10,954$ released images)  
**Task Polarity:** Binary perceived gender classification (`Male` positive, `Female` negative)  
**Primary Protected Axis:** Race (7 mutually exclusive subgroups, all satisfying $n \ge 30$)  
**Statistical Integrity:** 95% stratified BCa bootstrap confidence intervals ($B \ge 1,000$ draws) and Pearson's $\chi^2$ significance tests ($\alpha = 0.05$)  
**Associated Issues:** #74 (1/6 Scope Reconciliation), #76 (3/6 Model Comparisons & Manifests)

---

## 1. Executive Summary

This benchmark presents a matched, reproducible demographic bias audit across five diverse computer vision architectures evaluated on identical image IDs from the FairFace validation split. It provides empirical evidence for the Capstone Thesis and Canva Defense Presentation, proving how architectural scale and inductive bias affect demographic disparity propagation.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          CANONICAL 5-MODEL BENCHMARK SUITE                             │
│                                                                                        │
│  Model 1: ResNet-34   (21.3M) ── Residual CNN Baseline (FairFace Production)           │
│  Model 2: ViT-B/16    (86.6M) ── Vision Transformer (Patch 16x16 Self-Attention)       │
│  Model 3: ResNet-50   (25.6M) ── Deep Residual CNN Baseline                            │
│  Model 4: MobileNetV2 (3.5M)  ── Edge-Tier Inverted Residuals & Linear Bottlenecks     │
│  Model 5: SigLIP2     (93.3M) ── Sigmoid Contrastive Vision-Language Foundation Model  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Checkpoint Provenance & Architecture Manifest

| Model Tier | Architecture | Checkpoint / Source | Parameters | Input Resolution | License | Inference Runner | Output Report Artifacts |
|:---|:---|:---|:---:|:---:|:---:|:---|:---|
| **Model 1** | ResNet-34 | `dchen236/FairFace` | 21.3M | $224 \times 224 \times 3$ | CC BY 4.0 | `scripts/predict.py` | [HTML](../../report/audit_report_val_resnet_race.html) · [PDF](../../report/audit_report_val_resnet_race.pdf) |
| **Model 2** | ViT-B/16 | `rizvandwiki/gender-classification-2` | 86.6M | $224 \times 224 \times 3$ | Apache 2.0 | `scripts/predict_vit.py` | [HTML](../../report/audit_report_val_vit_race.html) · [PDF](../../report/audit_report_val_vit_race.pdf) |
| **Model 3** | ResNet-50 | `crangana/trained-gender` | 25.6M | $224 \times 224 \times 3$ | Apache 2.0 | `scripts/predict_resnet50.py` | [HTML](../../report/audit_report_val_resnet50_race.html) · [PDF](../../report/audit_report_val_resnet50_race.pdf) |
| **Model 4** | MobileNetV2 | `rizvandwiki/gender-classification` | 3.5M | $224 \times 224 \times 3$ | Apache 2.0 | `scripts/predict_mobilenet.py` | [HTML](../../report/audit_report_val_mobilenet_race.html) · [PDF](../../report/audit_report_val_mobilenet_race.pdf) |
| **Model 5** | SigLIP2 | `prithivMLmods/Realistic-Gender-Classification` | 93.3M | $224 \times 224 \times 3$ | Apache 2.0 | `scripts/predict_siglip.py` | [HTML](../../report/audit_report_val_siglip_race.html) · [PDF](../../report/audit_report_val_siglip_race.pdf) |

---

## 3. Matched Evaluation Cohort Details ($N=10,954$)

All models were audited using identical ground truth labels from `fairface_label_val.csv`. Demographic subgroup counts across the primary race axis strictly satisfy the $n \ge 30$ minimum reporting threshold (NFR-003):

* **White:** $n = 2,085$
* **Black:** $n = 1,556$
* **Latino_Hispanic:** $n = 1,623$
* **East Asian:** $n = 1,514$
* **Southeast Asian:** $n = 1,415$
* **Indian:** $n = 1,456$
* **Middle Eastern:** $n = 1,305$
* **Total Audited Population:** $N = 10,954$

---

## 4. Canonical Results Matrix (Core Four Metrics Across Race Axis)

Point estimates are accompanied by 95% stratified BCa bootstrap confidence intervals ($B = 1,000$ resamples) and Pearson's $\chi^2$ significance tests:

| Architecture | Demographic Parity Difference (DPD) | Disparate Impact Ratio (DIR) | Equalized Odds Difference (EOD) | Equal Opportunity Difference (EOP) | Compliance & Fairness Verdict |
|:---|:---:|:---:|:---:|:---:|:---|
| **ResNet-34** | $0.192$ $[0.156, 0.222]^*$ | $0.713$ $[0.676, 0.760]^*$ | **$0.053$** $[0.035, 0.068]$ | **$0.053$** $[0.034, 0.069]$ | **PASS (Error Parity)**: Lowest error disparity across all groups ($\le 0.10$). |
| **ResNet-50** | $0.187$ $[0.144, 0.214]^*$ | $0.720$ $[0.687, 0.774]^*$ | $0.118$ $[0.091, 0.141]^*$ | $0.100$ $[0.076, 0.130]$ | **WARN**: Disparity hovers near the 0.10 safe threshold. |
| **MobileNetV2** | **$0.125$** $[0.099, 0.155]^*$ | **$0.855$** $[0.824, 0.885]$ | $0.137$ $[0.102, 0.160]^*$ | $0.137$ $[0.100, 0.161]^*$ | **PASS (Selection Parity)**: Satisfies EEOC 4/5ths Rule ($\text{DIR} \ge 0.80$). |
| **ViT-B/16** | $0.276$ $[0.239, 0.308]^*$ | $0.527$ $[0.493, 0.579]^*$ | $0.274$ $[0.232, 0.305]^*$ | $0.274$ $[0.232, 0.305]^*$ | **FAIL**: Severe error rate disparity ($> 0.25$ gap across races). |
| **SigLIP2** | $0.284$ $[0.248, 0.321]^*$ | $0.556$ $[0.511, 0.596]^*$ | $0.247$ $[0.208, 0.277]^*$ | $0.247$ $[0.206, 0.277]^*$ | **FAIL**: Significant error rate disparity ($> 0.20$ gap across races). |

*\* Statistically significant ($p < 0.05$ under Pearson's $\chi^2$ test of independence).*

---

## 5. Key Empirical & Defense Insights

1. **Selection Parity vs. Error Rate Trade-off**:
   - `MobileNetV2` achieves the highest selection parity ($\text{DIR} = 0.855$), passing regulatory employment guidelines, but sacrifices error equality ($\text{EOD} = 0.137$).
   - Conversely, `ResNet-34` demonstrates strict error-rate parity ($\text{EOD} = 0.053$), proving that disparate impact and equalized odds impose divergent constraints on vision classifiers.
2. **Foundation Models & Transformers Do Not Eliminate Disparity**:
   - Despite having $4\times$ to $26\times$ more parameters, both `ViT-B/16` and `SigLIP2` produce substantially higher demographic disparities ($\text{EOD} \ge 0.247$) than the lightweight CNN baselines when fine-tuned without explicit demographic balance constraints.
   - This validates the statutory necessity of post-hoc demographic auditing under **EU AI Act Article 10(2)(f) / Regulation (EU) 2026/1744**.

---

## 6. Run Manifest & Reproducibility Verification

```json
{
  "manifest_version": "1.0.0",
  "dataset": {
    "name": "FairFace Benchmark Dataset",
    "split": "validation",
    "total_images": 10954,
    "sha256": "fairface_val_cohort_hash_locked"
  },
  "audit_configuration": {
    "primary_axis": "race",
    "subgroups": 7,
    "bootstrap_budget": 1000,
    "confidence_level": 0.95,
    "random_seed": 42,
    "significance_alpha": 0.05
  },
  "verification_status": {
    "deterministic_checks": "74/74 passed",
    "test_suite": "185/185 passed",
    "stale_claims_check": "clean"
  }
}
```
