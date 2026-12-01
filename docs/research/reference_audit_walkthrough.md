# Reference audit walkthrough - retained FairFace predictions

This reference traces a reproduced numerical audit of 10,954 retained prediction
records. The historical model label is ResNet-34 (21.3M parameters); exact inference/checkpoint
provenance remains unverified. The [manifest](reference_audit_manifest.json),
[records](reference_audit_records.csv), [exact metric evidence](reference_audit_evidence.json)
and [machine-readable confusion counts](reference_audit_confusion_counts.csv) are
the calculation sources. This corrected trace supersedes the earlier #75 table.

## Task and population

`Male` is the positive label and `Female` the negative label for binary perceived
gender classification. Race is the protected axis, not the prediction task.
The 10,954 image IDs are unique. Their demographic labels match the local
FairFace validation annotation file exactly. Labels are dataset annotations,
not self-reported identity or measured skin tone.

Original prediction export SHA-256:
`87b6789e85183b89e26d6293b2125e259b6d71e93818a0d88fad59f0e85a29be`.

```powershell
uv run --extra dev python scripts/build_reference_audit.py `
  --predictions-file docs/research/reference_audit_records.csv `
  --output-dir scratch/reference-reproduction
```

The runner records the actual code observation, source/lockfile/input hashes,
environment, dual-backend status, B=1,000 and seed=42. It fails on duplicated IDs,
label mismatches, rejected records or incomplete backend execution. It does not
rerun model inference. `configs/audit_default.yaml` is an example configuration,
not the configuration used to produce this reference.

## Confusion counts

TP means an annotated Male predicted Male; FN means an annotated Male predicted
Female; FP means an annotated Female predicted Male; TN means an annotated Female
predicted Female. Thus predicted Male = TP+FP, true Male = TP+FN, and n is their
confusion-matrix total.

| Cohort | n | TP | FN | FP | TN | Predicted Male | True Male |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Black | 1,556 | 740 | 59 | 37 | 720 | 777 | 799 |
| East Asian | 1,550 | 760 | 17 | 28 | 745 | 788 | 777 |
| Indian | 1,516 | 726 | 27 | 19 | 744 | 745 | 753 |
| Latino_Hispanic | 1,623 | 743 | 50 | 32 | 798 | 775 | 793 |
| Middle Eastern | 1,209 | 789 | 24 | 21 | 375 | 810 | 813 |
| Southeast Asian | 1,415 | 706 | 29 | 19 | 661 | 725 | 735 |
| White | 2,085 | 1,099 | 23 | 35 | 928 | 1,134 | 1,122 |
| Total | 10,954 | 5,563 | 229 | 191 | 4,971 | 5,754 | 5,792 |

Accuracy = (5,563+4,971)/10,954 = 0.961658. All seven race cohorts have n>=1,209.
Across the 126 race-by-gender-by-age cells, 85 satisfy n>=30; 41 are sparse or
empty. The separate historical 10,389-row matrix remains quarantined.

## Trace the four headline metrics

1. **DPD:** maximum minus minimum predicted-Male rate. The highest is Middle
   Eastern, 810/1,209; the lowest is Latino_Hispanic, 775/1,623. Their difference is
   **0.192464**. This measures a prediction-rate gap, not an error-rate gap.
2. **DIR:** minimum divided by maximum predicted-Male rate:
   (775/1,623)/(810/1,209) = **0.712729**. This is a global two-cohort comparison;
   it must not be described as Middle Eastern receiving fewer positive outcomes.
3. **EOP:** maximum minus minimum true-positive rate. White has
   1-23/1,122=0.979501; Black has 1-59/799=0.926158. The difference is
   **0.053343**. The observed Male false-negative rates are 2.05% and 7.38%.
4. **EOD:** maximum of the TPR and FPR gaps. The FPR gap is
   21/396-19/763=0.028129, smaller than the TPR gap. Thus EOD is **0.053343**.

The positive label identifies a task category, not a desirable opportunity.
Middle Eastern and Latino/Hispanic annotated Male proportions are 813/1,209 and
793/1,623. A perfect classifier on this dataset would have DPD **0.183855**.
The observed prediction-rate gap therefore requires base-rate context; it does
not alone establish discriminatory classification errors.

## Uncertainty and significance

| Metric | Point estimate | 95% stratified BCa interval | Raw p-value | Holm-adjusted p-value |
| --- | ---: | --- | ---: | ---: |
| DPD | 0.192464 | [0.155607, 0.222179] | 2.806654e-26 | 3.929316e-25 |
| DIR | 0.712729 | [0.676473, 0.760359] | 2.806654e-26 | 3.929316e-25 |
| EOP | 0.053343 | [0.034048, 0.068594] | 3.173851e-10 | 5.078162e-09 |
| EOD | 0.053343 | [0.034731, 0.068322] | 6.347703e-10 | 9.521554e-09 |

The selection-rate Pearson chi-square is **133.137154**, df=6. DPD/DIR test
prediction-rate equality; EOP conditions on annotated Male records; EOD combines
the positive- and negative-stratum tests. The engine applies Holm adjustment
within its declared hypothesis families, retaining raw and adjusted p-values.
Every headline test is significant at alpha=0.05. This is distinct from whether
the point estimate exceeds the project's practical tolerance.

BCa uses B=1,000 protected-stratum resamples and seed=42. These are benchmark
sampling intervals, not guarantees about deployment populations, annotation
correctness or causal bias. Sparse cohorts and unavailable statistical cases
must remain distinguishable from successful nonsignificant results.

## Read the dossier

The current reference is available as [HTML](../../report/audit_report_val_resnet_race.html)
and [PDF](../../report/audit_report_val_resnet_race.pdf). Visuals compare annotated
and predicted label proportions, make sample sizes and uncertainty visible, and
retain text equivalents. Global metrics compare cohort extremes; subgroup rows
use the engine's explicitly labelled group-versus-overall estimand.

The 0.10 difference and 0.80 ratio rules are project diagnostic tolerances.
They are not an EU AI Act safe harbour or legal certification. Regulatory mappings
support review; see the [Commission Article 10 text](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-10)
and [EEOC four-fifths interpretation](https://www.eeoc.gov/laws/guidance/questions-and-answers-clarify-and-provide-common-interpretation-uniform-guidelines).
The demographic logistic surrogate describes associations with prediction
log-odds. It does not explain facial pixels, establish causes, or prove why a
disparity exists. Native-SHAP (deferred) speedup/fidelity figures are unavailable.

## Joint explanation and remaining acceptance

Aaradhya explains ingestion, frozen inputs, the metric estimands and report
generation. Tisha independently checks the counts, uncertainty and limitations,
and leads report acceptance. Both should reproduce the compact input, explain
the base-rate distinction, and trace one error-rate finding through the actual
HTML/PDF. This document supplies evidence for that review; it does not assert
that reciprocal human sign-off, supervisor agreement or final delivery occurred.
