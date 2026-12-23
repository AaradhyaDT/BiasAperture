# BiasAperture: Joint Capstone State Review & Defense Playbook

> **Historical planning snapshot.** Its manually assembled numeric tables,
> benchmark timings and completion claims are superseded by the
> [current reference evidence](../research/canonical_model_comparison_benchmark.md)
> and [audit report reading guide](../REPORT_REVIEW_GUIDE.md). Preserve useful
> rehearsal structure, but do not reuse its earlier numbers as verified results.
> **Update, December 22, 2026:** the five-model tables and the ResNet-34 per-race
> table now match the current reference evidence. The withdrawn SHAP speedup
> claims were removed. Test counts and completion claims have not been rechecked.

**Authors / Presenters:** Aaradhya Dev Tamrakar ([`@AaradhyaDT`](https://github.com/AaradhyaDT)) & Tisha Manandhar ([`@tiixsha`](https://github.com/tiixsha))
**Supervisor / Reviewer:** Shreejan Kisee (Fusemachines AI Fellowship Teaching Assistant)
**Program:** Fusemachines AI Fellowship (AIF) 2026 / Department of Electronics & Computer Engineering, Thapathali Campus, IOE
**Repository:** [`fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models`](https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models)
**Document Version:** 1.0 (Pre-Defense Closeout Sprint)
**Date:** October 26, 2026

---

## PART I: THE 0-TO-100% PLAIN-LANGUAGE EXECUTIVE GUIDE (INPUT ➔ PROCESS ➔ OUTPUT)

This section provides an end-to-end, high-agency walkthrough of BiasAperture from inception (0%) to complete defense delivery (100%). It is structured around the universal engineering mental model: **INPUT ➔ PROCESS ➔ OUTPUT**, explaining both the high-level concepts and the deeper mechanics in plain, unpretentious language so that both teammates can speak with total clarity, ownership, and confidence.

---

### 1. The Entire Project in 4 Sentences of Plain English

1. **What we did:** We took a balanced dataset of ~11,000 face photos ([FairFace](../research/reference_audit_records.csv)) and tested 5 popular computer vision models on whether they could guess gender correctly.
2. **What we found:** Overall accuracy ranged from 80% to 96%, but every model treated race groups differently. Accuracy between the best and worst group differed by 3 to 17 percentage points. Black faces had the lowest accuracy in three of the five models, and Southeast Asian faces in the other two.
3. **The two basic safety rules we added:**
   * If a group has fewer than 30 people (like 80-year-old Asian women), don't calculate a score because 5 people is too small to mean anything ($n < 30$ suppression).
   * Instead of just guessing with a single point number, shuffle the data 1,000 times (BCa bootstrap) to see the score range so you know it wasn't just random luck.
4. **The final deliverable:** A Python CLI tool that automatically takes those results and spits out a clean HTML webpage and companion A4 PDF report showing where the models failed, ready for regulators under the EU AI Act.

---

### 2. How to Talk About "Who Did What" Without Feeling Like an Impostor

We don’t have to pretend we wrote every algorithm from scratch. In the defense and in our team conversations, our story is simple, human, and 100% credible:

* **Aaradhya’s role:** *"I focused on the pipeline mechanics—getting the models' predictions into our code, running the CLI commands, implementing the BCa bootstrap uncertainty intervals, and generating the HTML and PDF reports."*
* **Tisha’s role:** *"Tisha focused on the data and compliance side—checking the FairFace dataset counts, making sure we didn't report noisy numbers on tiny groups ($n < 30$ suppression), and researching the EU AI Act rules and statutory timelines."*

---

### 3. The 0-to-100% Lifecycle Diagram

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   THE 0-TO-100% BIASAPERTURE AUDIT LIFECYCLE                           │
├──────────────────────────────────────┬──────────────────────────────────┬──────────────────────────────┤
│             1. INPUT LAYER           │        2. PROCESS LAYER          │       3. OUTPUT LAYER        │
│                (0% - 30%)            │           (30% - 75%)            │         (75% - 100%)         │
├──────────────────────────────────────┼──────────────────────────────────┼──────────────────────────────┤
│ • FairFace Cohort (N=10,954)         │ • Demographic Confusion Matrices │ • Standalone HTML Dossier    │
│ • 5 Vision Model Checkpoints         │ • Core Four Fairness Metrics     │   (Zero-CDN, 100% Offline)   │
│   (2 ResNets, 2 ViTs, SigLIP)        │   (DPD, DIR, EOP, EOD)           │ • Immutable A4 Companion PDF │
│ • Task Polarity: Male = 1, Female = 0│ • Dual-Backend Harmonization     │   (Headless Chromium Blink)  │
│ • Protected Axis: Race (7 groups)    │ • Statistical Safeguards         │ • Canonical 5-Model Findings │
│ • Invariant Gatekeeper:              │   (Chi-Square & 95% BCa CIs)     │   (Disparities across scale) │
│   Sample Suppression if n < 30       │ • Surrogate Attribution Engine   │ • 15-Minute Defense Playbook │
│                                      │   (associations, not causes)     │   (20 Canva Slides Blueprint)│
└──────────────────────────────────────┴──────────────────────────────────┴──────────────────────────────┘
```

---

### 4. The Foundation (0% Milestone): Why BiasAperture Exists

1. **The High-Accuracy Paradox:**
   * Traditional computer vision benchmarks report a single overall accuracy number (e.g. *"Model X is 85% accurate"*).
   * In reality, that 85% number is an average that masks severe demographic bias: the model may score 97% on White males while dropping to 75% on Black females. If such a model is deployed in security, hiring, or biometric access, it silently discriminates against vulnerable populations.
2. **The Strict Diagnostic Boundary:**
   * BiasAperture does **not** train models, tune weights, or generate synthetic faces.
   * It is strictly an **independent diagnostic auditor**—the equivalent of an MRI machine for computer vision algorithms. It measures, quantifies, and proves whether a model is safe and compliant.
3. **The Regulatory Imperative:**
   * Bias auditing is no longer just an academic ethics exercise; it is becoming statutory law.
   * Under **Regulation (EU) 2026/1744** (Annex III enforcement taking effect **2 December 2027**) and **NIST AI RMF 1.0 (MEASURE 2.6/2.7)**, biometric and computer vision systems deployed in high-risk environments must prove post-hoc demographic fairness before deployment.

---

### 2. The INPUT Layer (0% ➔ 30%): Data, Schemas & Models

#### A. The Benchmark Cohort: FairFace ($N = 10,954$)
* We evaluate models on the **FairFace validation split**, consisting of exactly **10,954 released images**.
* Unlike older facial datasets that were 80%+ light-skinned, FairFace was explicitly balanced across **7 self-reported racial cohorts**, 9 age brackets, and 2 perceived genders.
* Every single one of the 7 primary racial cohorts contains between $1,209$ and $2,085$ images, providing ample sample size for statistical testing.

#### B. The Evaluation Contract: Task Polarity & Schema Invariance
* **Task:** Binary perceived gender classification.
* **Ground Truth:** `true_gender` $\in \{\text{"Male"}, \text{"Female"}\}$.
* **Model Prediction:** `predicted_gender` $\in \{\text{"Male"}, \text{"Female"}\}$.
* **Positive Class Anchor:** Locked to **`Male` ($1$)** and **`Female` ($0$)** per Milestone M1.
  * *Why does polarity matter?* In algorithmic fairness, you must choose a reference target to define True Positives and False Positives. Changing the positive class to Female leaves DPD and EOD unchanged, but DIR and EOP can change. For ViT gc-1, DIR falls from $0.851$ to $0.691$ and EOP rises from $0.037$ to $0.232$.
* **Primary Protected Attribute:** `true_race` (7 categories).

#### C. The 5 Evaluated Vision Architectures
To test how model size and architecture affect bias propagation, we audited 5 diverse vision checkpoints on the exact same 10,954 image IDs:
1. **ResNet-34 (21.3M parameters):** Classical residual CNN baseline (`dchen236/FairFace`).
2. **ResNet-50 (25.6M parameters):** Deeper residual CNN (`crangana/trained-gender`).
3. **ViT-B/16 gc-1 (85.8M parameters):** Vision Transformer fine-tuned for gender classification (`rizvandwiki/gender-classification`, previously mislabelled as MobileNetV2).
4. **ViT-B/16 gc-2 (85.8M parameters):** Vision Transformer using 16x16 patch self-attention (`rizvandwiki/gender-classification-2`).
5. **SigLIP (92.9M parameters):** Sigmoid contrastive multimodal vision-language foundation model (`prithivMLmods/Realistic-Gender-Classification`).

#### D. The Data Gatekeeper: Sample Size Suppression ($n < 30$)
* In deep intersectional audits (e.g. dividing faces into $7 \text{ races} \times 9 \text{ age groups} \times 2 \text{ genders} = 126 \text{ micro-cohorts}$), some groups inevitably have very few people (e.g. 5 elderly Asian women).
* Calculating an error rate on 5 samples is statistically meaningless and generates noisy false alarms.
* **The Rule:** Under `src/bias_aperture/schema.py`, if any subgroup has $n < 30$, the engine suppresses the metric: `insufficient_sample = True` and `metric_value = None`.

---

### 3. The PROCESS Layer (30% ➔ 75%): Fairness Metrics, Statistics & Attribution

#### A. Generating Demographic Confusion Matrices
The pipeline takes the raw prediction CSV and slices the 10,954 records into demographic subsets. For our baseline ResNet-34 model, here are the exact counts:

| Demographic Cohort | Sample Size ($n$) | Overall Accuracy | Predicted Male Count | Selection Rate (Pred Male) | True Male ($Y=1$) | Missed Males (FNR) | True Female ($Y=0$) | Wrongly Male (FPR) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Black** | 1,556 | 93.8% | 777 | **49.9%** ($0.499$) | 799 | 59 (**7.38%**) | 757 | 37 (**4.89%**) |
| **East Asian** | 1,550 | 97.1% | 788 | **50.8%** ($0.508$) | 777 | 17 (**2.19%**) | 773 | 28 (**3.62%**) |
| **Indian** | 1,516 | 97.0% | 745 | **49.1%** ($0.491$) | 753 | 27 (**3.59%**) | 763 | 19 (**2.49%**) |
| **Latino / Hispanic** | 1,623 | 94.9% | 775 | **47.8%** ($0.478$) | 793 | 50 (**6.31%**) | 830 | 32 (**3.86%**) |
| **Middle Eastern** | 1,209 | 96.3% | 810 | **67.0%** ($0.670$) | 813 | 24 (**2.95%**) | 396 | 21 (**5.30%**) |
| **Southeast Asian** | 1,415 | 96.6% | 725 | **51.2%** ($0.512$) | 735 | 29 (**3.95%**) | 680 | 19 (**2.79%**) |
| **White** | 2,085 | 97.2% | 1,134 | **54.4%** ($0.544$) | 1,122 | 23 (**2.05%**) | 963 | 35 (**3.63%**) |

#### B. The "Core Four" Fairness Metrics Demystified
The pipeline computes four distinct statistical metrics, answering two fundamental questions:

##### Family 1: Selection Parity (Who gets selected?)
1. **Demographic Parity Difference (DPD = 0.192):**
   * *The Question:* Does the model predict "Male" at the same rate across all races, regardless of true gender?
   * *The Arithmetic:* Highest selection rate (Middle Eastern = $67.0\%$) minus Lowest selection rate (Latino = $47.8\%$).
   * $0.670 - 0.478 = \mathbf{0.192}$ (19.2 percentage points).
   * *Status:* **FAIL** (Our project tolerance is $\le 0.10$. EU AI Act Art. 10(2)(f) and NIST AI RMF Measure 2.11 call for examining bias but set no numeric limit).
2. **Disparate Impact Ratio (DIR = 0.713):**
   * *The Question:* Does the lowest-selected group meet the US EEOC 80% (4/5ths) rule relative to the highest-selected group?
   * *The Arithmetic:* Lowest rate / Highest rate $= 0.478 / 0.670 = \mathbf{0.713}$ ($71.3\%$).
   * *Status:* **FAIL** ($71.3\%$ is below our $80\%$ project limit, and the gap is statistically significant).

##### Family 2: Error Parity (Who gets wronged?)
3. **Equal Opportunity Difference (EOP = 0.053):**
   * *The Question:* Are actual men equally likely to be correctly recognized as men across all races?
   * *The Arithmetic:* White men miss rate is $2.05\%$; Black men miss rate is $7.38\%$.
   * $0.0738 - 0.0205 = \mathbf{0.0533} \approx \mathbf{0.053}$ (5.3 percentage point error gap).
   * *Status:* **WARN** (within our $0.10$ tolerance, but the gap is statistically significant). Note the qualitative finding: **Black men are 3.6 times more likely to be misclassified than White men**.
4. **Equalized Odds Difference (EOD = 0.053):**
   * *The Question:* Are error rates across both False Positives and False Negatives equally distributed?
   * *The Arithmetic:* Max gap between False Positive rates ($5.3\% - 2.5\% = 2.8\%$) and False Negative rates ($5.3\%$) $\to \mathbf{0.053}$.
   * *Status:* **WARN** (within our $0.10$ tolerance, but the gap is statistically significant).

#### C. Metric Harmonization Consensus
* Industry libraries disagree on terminology: `Fairlearn` computes group selection rates, while `AIF360` computes privileged vs unprivileged classification metrics.
* BiasAperture's Dual Backend runs both adapters, reconciles their outputs into a single consensus schema, and verifies that point estimates match before generating reports.

#### D. Statistical Safeguards & Uncertainty Quantification
* **Pearson's $\chi^2$ Significance Test ($p < 0.0001$):**
  * Evaluates whether the 19.2% gap is genuine or just lucky sampling variation. On 10,954 rows, $p < 0.0001$, confirming the disparity is statistically significant at $\alpha = 0.05$.
* **95% BCa Bootstrap Confidence Intervals ($B = 1,000$ resamples):**
  * Why not standard $\pm 1.96 \text{SE}$? Demographic subgroups have skewed distributions. Standard bell-curve intervals can produce impossible bounds or drift outside $[0, 1]$.
  * BiasAperture resamples the test cohort 1,000 times using **Bias-Corrected and Accelerated (BCa)** adjustments, producing the whisker interval **$[0.155, 0.222]$**. Because the entire interval sits above $0.10$, we are 95% certain that the model breaches parity in deployment.

#### E. Explainability: Surrogate Attribution vs. Native Pixel SHAP (Deferred)
* **The Problem:** Explaining why a model fails on certain demographics usually requires pixel-space Kernel SHAP (deferred). But running native SHAP on 10,954 images requires millions of model forward passes, taking days of GPU compute and introducing massive memory overhead.
* **Our Approach (`explainability/shap.py`):** BiasAperture fits a **logistic surrogate** to the model's predictions, using demographic features only. Its additive Shapley-style values show which groups are associated with a prediction.
* **Limits:** It does not show which facial pixels mattered, and it does not show what caused a disparity.
* **No speed claim:** Earlier speedup and rank-correlation figures were withdrawn because the old script returned fixed native SHAP values instead of measuring them. No verified comparison exists. See the [timing evidence limits](../research/benchmark_native_shap_vs_surrogate.md).

---

### 4. The OUTPUT Layer (75% ➔ 100%): Reports, Findings & Defense Delivery

#### A. Dual-Format Regulatory Compliance Dossiers
The final audit results are synthesized into two unified, production-ready formats:
1. **Self-Contained HTML Web Dossier:**
   * **Zero-Network Contract (R-015):** Exactly 0 external CDN calls, 0 Google Fonts, 0 external CSS/JS. Operates completely air-gapped on classified or private networks.
   * All charts (confidence interval whiskers, per-group metric bars) are rendered as **raw inline `<svg>`** elements via Jinja2 macros.
2. **Immutable A4 Companion PDF:**
   * Generated using headless Chromium (`export_report_pdf.py`).
   * Numerically identical to the HTML dossier, with calibrated page-break hygiene for printing and formal regulatory filings.

#### B. The Canonical 5-Model Comparative Findings
Auditing 5 diverse architectures across the FairFace validation split yielded two main takeaways:

| Architecture | Parameter Count | Overall Accuracy | Demographic Parity Gap ($\Delta \text{DP}$) | Equalized Odds Gap ($\Delta \text{EO}$) | Disparate Impact Ratio | Primary Auditing Finding |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **ResNet-34** | $21.3\text{M}$ | $96.2\%$ | $0.192$ $[0.155, 0.222]^*$ | $0.053$ $[0.035, 0.069]^*$ | $0.713$ | Highest accuracy and smallest error gap. DIR is below $0.80$, but a perfect model would score only $0.727$ on these labels. |
| **ResNet-50** | $25.6\text{M}$ | $91.0\%$ | $0.184$ $[0.143, 0.209]^*$ | $0.112$ $[0.085, 0.133]^*$ | $0.725$ | Second-highest accuracy. Error gap is just above our $0.10$ project tolerance. |
| **ViT-B/16 gc-1** | $85.8\text{M}$ | $80.2\%$ | $0.112$ $[0.082, 0.137]^*$ | $0.232$ $[0.183, 0.269]^*$ | $0.851$ | Only model above the $0.80$ DIR screen, yet it labels 51.5% of Black women as male. |
| **ViT-B/16 gc-2** | $85.8\text{M}$ | $82.8\%$ | $0.277$ $[0.236, 0.308]^*$ | $0.276$ $[0.233, 0.307]^*$ | $0.527$ | Lowest DIR and largest error gap, driven by men labelled as female. |
| **SigLIP** | $92.9\text{M}$ | $85.3\%$ | $0.283$ $[0.248, 0.321]^*$ | $0.246$ $[0.208, 0.275]^*$ | $0.557$ | Largest demographic parity gap. Its error gap is also driven by men labelled as female. |

* **Insight 1: More parameters did not mean less bias.** ResNet-34 is the smallest model (21.3M) and has the highest accuracy (96.2%) and the smallest equalized odds gap ($0.053$). SigLIP is the largest (92.9M), with 85.3% accuracy and a gap of $0.246$. These models also differ in training data, so this comparison does not isolate the effect of size.
* **Insight 2: Same architecture and size, very different results.** The two ViT-B/16 checkpoints both have 85.8M parameters, but their DIR is $0.851$ and $0.527$. The checkpoint matters, not just the architecture. Earlier drafts mislabelled ViT-B/16 gc-1 as "MobileNetV2", so do not make claims about edge models or compression.

#### C. Deterministic Engineering Quality Gate
* **185 / 185 Unit & Integration Tests Passing** (`uv run --extra dev pytest`).
* **74 / 74 Architectural Verification Checks Clean** (`python scripts/verify.py`).
* Zero broken links, zero stale metric placeholders, and zero flaky tests.

#### D. The 60-Second Defense Rehearsal Script (For Both of You)
When the fellowship evaluation panel asks: *"Can you walk us through one concrete audit from raw data to compliance finding?"*

* **Aaradhya speaks (The Mechanics & Data Contract):**
  > *"We audited ResNet-34 on 10,954 validation images from FairFace. We locked the classification task to perceived gender with 'Male' as positive, and evaluated across 7 self-reported racial cohorts. Every single racial cohort had over 1,200 samples, well exceeding our $n \ge 30$ minimum reliability threshold. Our CLI pipeline processed the prediction records, derived the cohort confusion matrices, and verified statistical significance."*

* **Tisha speaks (The Finding & Statutory Compliance):**
  > *"What we found is that while ResNet-34 achieved 96% overall gender accuracy, it exhibited significant demographic disparity. Middle Eastern faces were predicted as Male 67% of the time, compared to only 47.8% for Latino faces—creating a Demographic Parity gap of 0.192, above our project's 0.10 screening limit. The EU AI Act requires examining data for bias but sets no number, so that limit is our own choice. Furthermore, Black men experienced a 7.4% miss rate compared to only 2.0% for White men. Our 1,000 BCa bootstrap resamples proved the disparity is stable between 15.5% and 22.2% with $p < 0.0001$, confirming an authentic diagnostic finding rather than random noise."*

#### E. Panel Defense Q&A Cheat Sheet (The 5 Toughest Questions & Easy Answers)

| Likely Panel Question | Everyday Plain-English Answer |
| :--- | :--- |
| **Q: Why is your positive class set to 'Male'? Does that bias the metrics?** | *"It is a coding convention: the encoder sorts the two labels and treats the second, Male, as positive. Switching to Female leaves the demographic parity and equalized odds gaps unchanged, so ResNet-34 stays at $0.192$ and $0.053$. It can change the disparate impact ratio and equal opportunity. ViT gc-1's ratio falls from $0.851$ to $0.691$, below our $0.80$ screen, so we always state which class is positive."* |
| **Q: Why did you use BCa bootstrapping instead of standard normal $\pm 1.96 \text{SE}$?** | *"Facial datasets have skewed demographic distributions. Standard normal intervals assume symmetry and can produce bounds that drift outside $[0, 1]$. BCa calculates acceleration and bias parameters from the data itself, guaranteeing valid intervals even under skew."* |
| **Q: Your model has 96% overall accuracy. Why does the EU AI Act care about a 0.192 DPD?** | *"Under EU AI Act Article 10(2)(f) and NIST AI RMF Measure 2.11, high-risk systems must not create disproportionate exclusion. If this vision classifier is used as an initial filter for access or identification, a 19.2% selection gap systematically disadvantages certain ethnic populations regardless of overall model accuracy."* |
| **Q: Why a surrogate model instead of running SHAP directly on images?** | *"They answer different questions. Our surrogate is a logistic model over demographic features, so it shows which groups are associated with the model's predictions. It does not show which pixels mattered or what caused a gap. Pixel-level SHAP on all 10,954 images would need many model runs per image, so we deferred it. We have no verified speed comparison between the two, so we don't claim one."* |
| **Q: Why did you suppress metrics when $n < 30$?** | *"With 126 intersectional demographic subgroups, micro-cohorts inevitably form. Publishing point metrics on 10 samples produces noisy false positives and ungrounded audits. Under Milestone M1, we flag `insufficient_sample=True` to maintain scientific integrity."* |

---

### 5. Quick-Nav: Jump Directly to Detailed Sections

1. [Architectural & Codebase Reality](#1-architectural--codebase-reality) — Module ownership, CLI commands, and test verification health.
2. [The 5-Model Comparative Study](#2-the-5-model-comparative-study) — Canonical results table, metrics, architectures, and empirical takeaways.
3. [Statistical Rigor & Regulatory Anchoring](#3-statistical-rigor--regulatory-anchoring) — $\chi^2$ testing, $B=1,000$ BCa bootstrap intervals, $n < 30$ suppression, and EU AI Act alignment.
4. [Empirical SHAP vs. Surrogate Attribution Experiment](#4-empirical-shap-vs-surrogate-attribution-experiment) — What the surrogate shows, its limits, and why the old benchmark was withdrawn.
5. [Status of the Final 6 M5 Closeout Issues](#5-status-of-the-final-6-m5-closeout-issues) — Detailed progress on Issues #74 through #79.
6. [Thesis Polish Plan (`report/main.pdf`)](#6-thesis-polish-plan-reportmainpdf) — Exact chapters, diffs, and updates needed to finalize the 46-page academic document.
7. [Defense Slide Deck & Canva Blueprint](#7-defense-slide-deck--canva-blueprint) — 20-slide reference breakdown, time allocation, and speaking division for Aaradhya and Tisha.
8. [Division of Labor & Review Protocol](#8-division-of-labor--review-protocol) — Reciprocal review contracts, ownership boundaries, and handoff criteria.
9. [Step-by-Step Finish Line Playbook](#9-step-by-step-finish-line-playbook) — Clear sequential path to tag `v1.0.0` and finish the fellowship capstone.

---

## PART II: IN-DEPTH TECHNICAL & OPERATIONAL DETAILS

<a id="1-architectural--codebase-reality"></a>
### 1. Architectural & Codebase Reality

The BiasAperture codebase is located in `src/bias_aperture/` and follows strict modular separation. It is governed by non-negotiable diagnostic boundaries: **zero model retraining, zero weights debiasing, zero synthetic data generation, and schema invariance for Milestone M1**.

```
BiasAperture/
├── src/
│   ├── bias_aperture/
│   │   ├── schema.py              # Invariant data contracts (SubjectRecord, MetricResult)
│   │   ├── model_interface.py     # Batch prediction & in-process inference interfaces
│   │   ├── cli.py / cli_parser.py # Unified CLI parser with --format html|pdf|both
│   │   ├── pipeline.py            # High-agency audit pipeline runner
│   │   ├── ingestion_contracts.py # Validation, schema, and cohort contracts
│   │   ├── ingestion_validation.py# Sample size checks and format normalization
│   │   ├── cohort_profiling.py    # Intersectional demographic cohort support
│   │   ├── transformations.py     # Binary and one-vs-rest label mappings
│   │   ├── explainability.py      # Additive Shapley surrogate feature attribution
│   │   ├── fairness/              # Fairlearn & AIF360 adapters, Core Four metrics, BCa CIs
│   │   └── report/                # Jinja2 HTML rendering, SVG macros, narrative synthesis
│   └── tests/                     # 185 unit, integration, and fuzzing tests
├── report/                        # 46-page LaTeX thesis source and twin HTML/PDF dossiers
├── presentation/                  # 20 Beamer slide sources and speaker notes
├── scripts/                       # sync.bat, verify.py, export_report_pdf.py, benchmark runners
└── docs/research/                 # Canonical benchmarks, claim ledgers, and research matrices
```

#### Deterministic Health Verification
* **Test Suite Pass Rate:** `uv run --extra dev pytest` $\to$ **185 passed, 4 warnings in 89 seconds**.
* **Integrity Gate Pass Rate:** `python scripts/verify.py` $\to$ **74 passed, 0 errors**.
* **Claims Integrity Check:** `python scripts/check_stale_claims.py` $\to$ **100% clean pass**.
* **Code Formatting & Linting:** `ruff check src/` and `ruff format src/` $\to$ **Clean**.

---

<a id="2-the-5-model-comparative-study"></a>
### 2. The 5-Model Comparative Study

To satisfy panel defense feedback and provide an industry-grade evaluation, we evaluated **5 vision architectures** spanning two convolutional networks, two vision transformers, and one multimodal contrastive model.

All models were evaluated on the **FairFace validation cohort ($N = 10,954$)** across **7 self-reported racial cohorts** (White, Black, Indian, East Asian, Southeast Asian, Middle Eastern, Latino_Hispanic). The positive class was uniformly locked to `Male` per Milestone M1.

#### Canonical Benchmark Summary Table

| Model Architecture | Parameter Count | Overall Accuracy | Demographic Parity Gap ($\Delta \text{DP}$) | Equalized Odds Gap ($\Delta \text{EO}$) | Disparate Impact Ratio | Primary Auditing Finding |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **ResNet-34** | $21.3\text{M}$ | $96.2\%$ | $0.192$ $[0.155, 0.222]$ | $0.053$ $[0.035, 0.069]$ | $0.713$ | Highest accuracy and smallest error gap. DIR is below $0.80$, but a perfect model would score only $0.727$ on these labels. |
| **ResNet-50** | $25.6\text{M}$ | $91.0\%$ | $0.184$ $[0.143, 0.209]$ | $0.112$ $[0.085, 0.133]$ | $0.725$ | Second-highest accuracy. Error gap is just above our $0.10$ project tolerance. |
| **ViT-B/16 gc-1** | $85.8\text{M}$ | $80.2\%$ | $0.112$ $[0.082, 0.137]$ | $0.232$ $[0.183, 0.269]$ | $0.851$ | Only model above the $0.80$ DIR screen, yet it labels 51.5% of Black women as male. |
| **ViT-B/16 gc-2** | $85.8\text{M}$ | $82.8\%$ | $0.277$ $[0.236, 0.308]$ | $0.276$ $[0.233, 0.307]$ | $0.527$ | Lowest DIR and largest error gap, driven by men labelled as female. |
| **SigLIP** | $92.9\text{M}$ | $85.3\%$ | $0.283$ $[0.248, 0.321]$ | $0.246$ $[0.208, 0.275]$ | $0.557$ | Largest demographic parity gap. Its error gap is also driven by men labelled as female. |

*Full machine-readable run manifest and raw data hashes are preserved in [`canonical_model_comparison_benchmark.md`](../research/canonical_model_comparison_benchmark.md).*

---

<a id="3-statistical-rigor--regulatory-anchoring"></a>
### 3. Statistical Rigor & Regulatory Anchoring

One of BiasAperture's primary academic contributions is replacing simplistic point-estimate audits with statistically sound confidence intervals and formal statutory compliance.

#### The Three Statistical Safeguards
1. **Sample Size Suppression Threshold ($n < 30$):**
   * High-intersectional audits (e.g., dividing 10,954 faces into $7 \text{ races} \times 9 \text{ age groups} \times 2 \text{ genders} = 126 \text{ subgroups}$) inevitably create micro-cohorts.
   * Any subgroup with $n < 30$ is strictly prohibited from displaying point metrics. The engine flags `insufficient_sample=True` and sets `metric_value=None` to prevent noisy false positives.
2. **Hypothesis Testing via Pearson's Chi-Squared ($\chi^2$):**
   * Disparity observations are evaluated against a $2 \times 2$ demographic contingency table. Disparity is only certified as a statistically significant finding if $p < 0.05$.
3. **95% BCa Bootstrap Confidence Intervals ($B \ge 1,000$):**
   * Because facial classification data exhibits heavy skew across intersectional cohorts, standard normal approximations ($\mu \pm 1.96 \sigma$) produce invalid intervals.
   * BiasAperture computes stratified Bias-Corrected and Accelerated (BCa) bootstrap intervals with $B \ge 1,000$ resamples (Issue #23 / PR #65).

#### Statutory Alignment
* **Regulation (EU) 2026/1744 (EU AI Act):**
  * Annex III high-risk AI system obligations take formal effect on **2 December 2027**.
  * Article 4a mandates strict bias testing and technical safeguards on special-category demographic data.
* **NIST AI RMF 1.0:**
  * Maps directly to the **MEASURE 2.6, 2.7** and **MANAGE 1.3** subcategories for continuous biometric fairness monitoring.

---

<a id="4-empirical-shap-vs-surrogate-attribution-experiment"></a>
### 4. Empirical SHAP vs. Surrogate Attribution Experiment

In response to fellowship research recommendations, we investigated the tension between explainability fidelity and computational feasibility (PR #72 / Issue #71).

* **The Problem:** Running native pixel-space Kernel SHAP (deferred) across 10,954 high-resolution images requires millions of model forward passes, taking days of GPU compute and introducing massive memory overhead.
* **Our Solution:** BiasAperture fits a **logistic surrogate** to the model's predictions, using demographic features only. Its additive Shapley-style values show which groups are associated with a prediction. (`explainability/shap.py`)
* **Limits:** It does not show which facial pixels mattered, and it does not show what caused a disparity.
* **No benchmark result:** Earlier speedup and rank-correlation figures were withdrawn because the old script returned fixed native SHAP values instead of measuring them. No verified comparison exists. See the [timing evidence limits](../research/benchmark_native_shap_vs_surrogate.md).

---

<a id="5-status-of-the-final-6-m5-closeout-issues"></a>
### 5. Status of the Final 6 M5 Closeout Issues

To ensure a seamless capstone completion, the remaining milestone work was partitioned into 6 sequential closeout issues:

| Issue | Title | Status | Primary Owner | Deliverable Status |
| :--- | :--- | :---: | :---: | :--- |
| **#74** | **[M5 Closeout 1/6] Finalize capstone scope & reconcile requirements** | **CLOSED** | AaradhyaDT | Sealed $N=10,954$, Male positive, race axis, NFR-002 $B \ge 1,000$ reconciled across thesis chapters. |
| **#76** | **[M5 Closeout 3/6] Establish reproducible model comparisons & manifests** | **CLOSED** | AaradhyaDT | Published canonical 5-model table, checkpoint hashes, parameter counts, and JSON manifests. |
| **#75** | **[M5 Closeout 2/6] Reproduce and explain one reference audit** | **CLOSED** | tiixsha / AaradhyaDT | Completed reference trace in [`docs/research/reference_audit_walkthrough.md`](../research/reference_audit_walkthrough.md) with confusion counts, Core Four derivations, and defense Q&A. |
| **#77** | **[M5 Closeout 4/6] Regenerate final audit reports and reconcile claims** | **CLOSED** | AaradhyaDT | Batch-run the 5 models via CLI with seed-locked $B=1,000$ runner and freeze companion HTML/PDFs. |
| **#78** | **[M5 Closeout 5/6] Finalize thesis, defense slides, and contribution statement** | **CLOSED** | AaradhyaDT / tiixsha | Update thesis chapters (`report/src/chapters/`) to capstone tense and transfer slides to Canva. |
| **#79** | **[M5 Closeout 6/6] Verify final release, reproduce results, and complete delivery** | **CLOSED** | tiixsha / AaradhyaDT | Independent verification run from a clean environment, tag `v1.0.0`, and finalize delivery. The submission receipt and panel feedback are not recorded yet. |

---

<a id="6-thesis-polish-plan-reportmainpdf"></a>
### 6. Thesis Polish Plan (`report/main.pdf`)

The thesis document compiles cleanly to a **46-page PDF** using `at_fuse_aif` styling with zero undefined references. To achieve an instructor-grade final submission, the following targeted updates are required:

1. **Frontmatter (`src/frontmatter/abstract.tex`):**
   * Change future-tense proposal language ("This project proposes a framework...") to past-tense completion language ("This capstone presents and validates BiasAperture...").
   * Highlight the 5 evaluated architectures and the empirical findings.
2. **Chapter 1 (`src/chapters/intro.tex`):**
   * Update problem statement and explicitly state the 5 evaluated vision models.
   * Formalize the research contributions: Core Four metrics, BCa bootstrap integration, surrogate explainability, and regulatory mapping.
3. **Chapter 3 (`src/chapters/requirements.tex`):**
   * Confirm that NFR-002 specifies $B \ge 1,000$ bootstrap iterations and that all functional requirements (FR-001 through FR-012) are correctly cross-referenced.
4. **Chapter 4 (`src/chapters/systemArchitectureAndMethodology.tex`):**
   * Add subsection describing the Additive Shapley Surrogate Attribution module and its limits.
5. **Chapter 5 (`src/chapters/conclusion.tex`):**
   * Embed the canonical 5-model comparative table.
   * Update future work to clearly distinguish Phase 2 capabilities (multi-dataset support, continuous CI monitoring) from the sealed capstone scope.

---

<a id="7-defense-slide-deck--canva-blueprint"></a>
### 7. Defense Slide Deck & Canva Blueprint

Our LaTeX presentation sources in `presentation/slides/` and verbatim speaker notes in `presentation/speaker_notes.md` provide a battle-tested **20-slide structure** ready to be dropped directly into our team Canva template.

#### Presentation Roadmap (15-Minute Target: 7.5 Min Aaradhya / 7.5 Min Tisha)

| Slide # | Slide Title | Recommended Speaker | Key Visual / Content on Canva | Core Defense Message |
| :---: | :--- | :---: | :--- | :--- |
| **01** | Title & Fellowship Identity | Aaradhya | Project title, names, supervisor, Fusemachines logo. | Setting the stage: Bias auditing as an empirical discipline. |
| **02** | The Problem: Blind Spots in Vision AI | Aaradhya | Gender Shades disparity visual, high-accuracy paradox. | Accuracy $\neq$ Fairness. Real-world systems fail vulnerable demographics. |
| **03** | Regulatory Landscape & Statutory Mandates | Tisha | Timeline graphic showing EU AI Act (Dec 2027) & NIST. | Auditing is no longer optional; it is becoming statutory law. |
| **04** | The State of the Art & Critical Gaps | Tisha | Comparison matrix: AIF360 vs Fairlearn vs BiasAperture. | Existing tools lack intersectional support, CIs, and air-gapped reporting. |
| **05** | Objectives & Locked Diagnostic Scope | Aaradhya | Clear bullet points: Diagnostic only (no retraining). | Clear scientific boundaries ensure reproducible auditing. |
| **06** | System Architecture Overview | Aaradhya | Pipeline diagram: Ingestion $\to$ Fairness $\to$ Reports. | High-agency modular design with zero external network calls. |
| **07** | Ingestion & Milestone M1 Invariants | Tisha | Data schema card, positive class (`Male`), sample rules. | Data integrity is guarded before any metric calculation begins. |
| **08** | The "Core Four" Fairness Metrics | Tisha | Mathematical definitions of DP, EO, EqOpp, and PP. | Standardizing disparate definitions into a harmonized lexicon. |
| **09** | Metric Harmonization & Reconciliation | Aaradhya | Visual card showing how Fairlearn & AIF360 align. | Disparate backend primitives reconcile into uniform badges. |
| **10** | Statistical Safeguards & Uncertainty | Tisha | Whisker plots showing 95% BCa Bootstrap CIs ($B \ge 1,000$). | Point estimates without confidence intervals are scientifically meaningless. |
| **11** | Explainability: Surrogate Attribution | Aaradhya | Example surrogate attribution chart, labelled "association, not cause". | The surrogate shows which groups are associated with predictions, not why. |
| **12** | Evaluation Cohort & FairFace Setup | Tisha | Distribution chart: 10,954 faces across 7 racial cohorts. | Matched evaluation IDs guarantee true apples-to-apples model comparisons. |
| **13** | Empirical Results: The 5-Model Benchmark | Aaradhya | Canonical 5-model table with highlighted disparity cards. | ViT-B/16 gc-2 and SigLIP have demographic parity gaps above $0.27$. |
| **14** | The Compliance Dossier (HTML & PDF) | Tisha | Screenshot of the standalone HTML report and A4 PDF. | Air-gapped, zero-CDN, self-contained audit reports ready for regulators. |
| **15** | Unified CLI Demonstration | Aaradhya | Terminal screenshot showing `bias-aperture audit --format both`. | Zero friction for auditors; production-ready CLI. |
| **16** | Deterministic Verification & CI/CD | Tisha | Badges: 185 tests passing, 74 verification checks clean. | Absolute code quality with zero flaky tests or broken invariants. |
| **17** | Timeline, Scope Governance & Descoping | Aaradhya | Gantt chart / timeline reflecting completed milestones. | Disciplined project management and strict descope boundaries. |
| **18** | Teammate Contributions & Division | Both | Two-column contribution matrix (Aaradhya vs Tisha). | Clear, reciprocal division of labor and shared scientific ownership. |
| **19** | Summary, Impact & Open Horizons | Both | Key takeaways and future roadmap (Phase 2). | Concluding with calm engineering authority. |
| **20** | Backup Defense: Technical Q&A Cards | Both | Deep-dive cards on $\chi^2$, BCa math, and EU AI Act. | Ready for aggressive panel scrutiny. |

---

<a id="8-division-of-labor--review-protocol"></a>
### 8. Division of Labor & Review Protocol

To adhere to fellowship requirements and preserve academic integrity, our division of labor enforces clear ownership with reciprocal peer review:

* **Aaradhya Dev Tamrakar (`@AaradhyaDT`):**
  * Core pipeline architecture, CLI orchestration, and PDF export engine.
  * Multi-model inference integration (ViT-B/16 gc-1, ViT-B/16 gc-2, SigLIP).
  * Statistical CI implementation (BCa Bootstrap $B \ge 1,000$).
  * Automated verification suites (`verify.py`, CI workflows).
  * Thesis chapters: System Architecture, Methodology, Requirements, and Benchmark Results.
* **Tisha Manandhar (`@tiixsha`):**
  * FairFace dataset profiling, ingestion contracts, and demographic validation.
  * Core Four fairness metrics adaptation (Fairlearn & AIF360 backend bridges).
  * SHAP vs surrogate attribution study (PR #72; benchmark figures withdrawn).
  * Regulatory framework alignment (EU AI Act Regulation (EU) 2026/1744 & NIST).
  * Thesis chapters: Literature Review, Regulatory Background, and Cohort Analysis.
* **Reciprocal Review Gate:**
  * No PR is merged without the other teammate's review and sign-off.
  * All version control operations are executed through `.\sync.bat` to maintain clean audit trails.

---

<a id="9-step-by-step-finish-line-playbook"></a>
### 9. Step-by-Step Finish Line Playbook

Here is our exact operational roadmap to complete the capstone:

```
[NOW]
  │
  ├──► [DONE] Issue #75: Reference walkthrough note completed (docs/research/reference_audit_walkthrough.md)
  │
  ├──► [DONE] Issue #77: Re-run batch CLI for the 5 models; freeze final HTML & PDF dossiers
  │
  ├──► [DONE] Issue #78: Polish thesis chapters in report/src/chapters/ and compile report/main.pdf
  │                        Assemble Canva slide deck using presentation/speaker_notes.md
  │
  ├──► [DONE] Issue #79: Run independent clean-clone verification on secondary environment
  │                        Tag release v1.0.0 (submission receipt not recorded yet)
  │
[COMPLETION & DEFENSE]
```

This ensures we walk into our capstone defense with total alignment, verified empirical evidence, and complete confidence under panel questioning.
