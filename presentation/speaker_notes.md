# BiasAperture — Presentation Guide & Verbatim Speaker Notes

**Project Title:** BiasAperture: A Diagnostic and Evaluative Framework for Auditing Demographic Bias in Facial Analysis Systems  
**Authors / Presenters:** Aaradhya Dev Tamrakar & Tisha Manandhar  
**Supervisor:** Shreejan Kisee (Teaching Assistant, Fusemachines AI Fellowship)  
**Program:** Fusemachines AI Fellowship (AIF) 2026\
**Aaradhya:** Electronics, Communication and Information Engineering, Kathmandu Engineering College\
**Tisha:** Computer Engineering, Sagarmatha Engineering College\
**Target Duration:** 15 minutes (Presentation) + 10–15 minutes (Panel Q&A and Scrutiny)

---

## Presentation Time Budget & Speaker Handover Map

| Slide # | Slide Title | Lead Speaker | Target Duration | Cumul. Time |
|:---:|---|:---:|:---:|:---:|
| **1** | Title Slide & Introductions | Aaradhya | 0:45 | 0:45 |
| **2** | Distributional Masking & The Problem | Aaradhya | 1:00 | 1:45 |
| **3** | Regulatory Imperative (EU AI Act / NIST) | Tisha | 1:00 | 2:45 |
| **4** | Landscape Analysis & The Engineering Gap | Aaradhya | 1:00 | 3:45 |
| **5** | Objectives & The Strict Diagnostic Boundary | Tisha | 1:00 | 4:45 |
| **6** | Modular Pipeline Architecture | Aaradhya | 1:00 | 5:45 |
| **7** | Design by Contract & $n < 30$ Invariant | Tisha | 0:45 | 6:30 |
| **8** | The Core Four Disparity Metrics | Aaradhya | 1:00 | 7:30 |
| **9** | Heterogeneous Backend Harmonization | Aaradhya | 1:00 | 8:30 |
| **10** | Three-Tier Statistical Inferential Defense | Aaradhya | 1:15 | 9:45 |
| **11** | Targeted Explainability & Proxy Bounds | Tisha | 0:45 | 10:30 |
| **12** | Empirical Validation Benchmark: FairFace | Tisha | 0:45 | 11:15 |
| **13** | Empirical Audit Findings ($N=10,954$) | Aaradhya | 1:00 | 12:15 |
| **14** | Offline Compliance Dossier (Model Cards) | Tisha | 0:45 | 13:00 |
| **15** | Single-Command CLI Orchestration | Aaradhya | 0:45 | 13:45 |
| **16** | Verification, Contract Tests & Claim Ledger | Aaradhya | 0:45 | 14:30 |
| **17** | Execution Schedule & 5-Tier Cut-List | Tisha | 0:45 | 15:15 |
| **18** | Summary of Core Contributions | Joint (A+T) | 0:30 | 15:45 |
| **19** | Conclusion & Q&A Transition | Joint (A+T) | 0:15 | 16:00 |

---

## Slide-by-Slide Verbatim Scripts

### Slide 1: Title Slide & Institutional Context
**Speaker: Aaradhya**
> *"Good morning, respected members of the evaluation panel, our supervisor Shreejan Kisee, and fellowship mentors. I am Aaradhya Dev Tamrakar, and alongside my colleague Tisha Manandhar, we present **BiasAperture** — a diagnostic and evaluative framework for auditing demographic bias in facial analysis systems. This project bridges fairness research and emerging regulatory frameworks by turning scattered mathematical metrics into an automated, standards-aligned auditing platform for computer vision."*

---

### Slide 2: High Aggregate Accuracy Masks Severe Subgroup Failure
**Speaker: Aaradhya**
> *"In 2018, Buolamwini and Gebru’s seminal Gender Shades study exposed a critical vulnerability in commercial computer vision: while facial analysis systems boasted aggregate accuracies exceeding 90%, they exhibited an error rate of 34.7% for darker-skinned females compared to just 0.8% for lighter-skinned males — an astounding 43-to-1 error disparity.  
Standard empirical risk minimization optimizes for majority mass, allowing catastrophic subgroup failures to be distributionally masked. In production systems like biometric KYC, automated border control, and surveillance, this creates severe real-world harm. Today, most audits remain manual, ad-hoc academic exercises. Industry lacks a reusable, vision-native software pipeline to continuously audit these disparities."*

---

### Slide 3: From Academic Critique to Legal Compliance
**Speaker: Tisha**
> *"Auditing demographic bias is no longer just an ethical preference; it is rapidly becoming a statutory legal requirement.  
Under the European Union AI Act, Article 10 mandates that training, validation, and testing datasets undergo rigorous governance and examination for biases likely to lead to discrimination. Biometric categorization systems that infer sensitive attributes like race, gender, and age are categorized as High-Risk AI under Annex III. Concurrently, the NIST AI Risk Management Framework establishes voluntary measurement standards under its Measure functions.  
Compliance cannot be demonstrated with informal, throwaway Jupyter notebooks. It demands formal, reproducible, tamper-evident software infrastructure that translates regulatory mandates into concrete statistical metrics."*

---

### Slide 4: Comparative Landscape Audit: The Workflow Gap
**Speaker: Aaradhya**
> *"To understand the state of the art, we conducted a systematic comparative review across seven existing bias auditing toolkits: Fairlearn, AIF360, Aequitas, Google What-If Tool, JFAM, FAT Forensics, and FairTest.  
As shown in our comparative matrix, existing toolkits are overwhelmingly tabular-first. They lack computer-vision-native demographic taxonomies, cannot handle multi-class One-vs-Rest binarization without ad-hoc scripts, and do not cross-check independent computation backends. Furthermore, none provide integrated sample-size screening invariants ($n \ge 30$) or generate self-contained, air-gapped HTML compliance dossiers mapped to Article 10.  
This reveals our formal problem statement: there is an engineering gap between mature theoretical fairness metrics and a reusable software platform that operationalizes them into a repeatable auditing workflow."*

---

### Slide 5: Objectives & The Strict Diagnostic Boundary
**Speaker: Tisha**
> *"To bridge this gap, our general objective is to design and build BiasAperture. We have structured our work around five specific functional objectives: modular ingestion of datasets and prediction interfaces, dual-backend computation across Fairlearn and AIF360, targeted explainability, self-contained offline reporting, and formal regulatory traceability.  
Crucially, we enforce a **strict diagnostic boundary**. BiasAperture is an independent diagnostic instrument: we ingest, profile, measure disparities, calculate confidence intervals, and report compliance. We explicitly do **not** perform model retraining, loss weight debiasing, or synthetic image generation. Following good scientific practice and the separation of concerns established by Dehdashtian et al., an auditor must remain an objective evaluator, not an optimizer of model weights."*

---

### Slide 6: Modular Pipeline Architecture
**Speaker: Aaradhya**
> *"BiasAperture is architected as five decoupled, cooperating modules governed by SOLID object-oriented design principles.  
Data and model outputs enter through the ingestion module, where annotations are normalized into our locked schema. Models are accessed through framework-agnostic adapters supporting batch prediction files or direct in-process PyTorch inference. The core analytical engine evaluates fairness metrics using the Strategy pattern, allowing interchangeable backends. When statistically significant disparities occur, targeted proxy attribution is triggered. Finally, a flat Jinja2 compiler produces a self-contained offline HTML dossier.  
Because high-level orchestration depends on abstract interfaces rather than vendor implementations, backends or file formats can be swapped without altering system correctness."*

---

### Slide 7: Design by Contract: The Locked Schema
**Speaker: Tisha**
> *"To ensure seamless collaboration between parallel development streams, our data contracts were locked at Milestone M1.  
Our fundamental datum is `SubjectRecord`, storing normalized 7-race, 9-age, and 2-gender categories alongside ground-truth and prediction labels. All outputs populate immutable `MetricResult` payloads.  
A cornerstone of our framework is the **$n < 30$ sample-size screening invariant**. Under the Central Limit Theorem, point estimates from small samples are statistically volatile. Any demographic slice with sample size $n < 30$ is strictly prohibited from publishing point estimates or confidence intervals. Its `MetricResult` automatically sets `insufficient_sample=True` and `metric_value=None`. This is an architectural integrity invariant, ensuring decision-makers are never misled by small-sample noise."*

---

### Slide 8: The Core Four Fairness Metrics
**Speaker: Aaradhya**
> *"BiasAperture formalizes the Core Four disparity metrics from fairness literature:  
Demographic Parity Difference and Disparate Impact Ratio measure selection parity — evaluating independence between model predictions and demographic attributes. Equal Opportunity Difference and Equalized Odds Difference measure error-rate parity — conditioning on ground-truth outcomes following Hardt et al.  
For multi-class targets, such as FairFace’s 9 age categories, we implement Macro One-vs-Rest binarization across all classes, while evaluating Disparate Impact per class without distortion."*

---

### Slide 9: Heterogeneous Backend Harmonization
**Speaker: Aaradhya**
> *"A key engineering contribution of our work is putting two established libraries on one explicit set of metric definitions.  
For Equalized Odds Difference, both libraries return the worst-case max gap across TPR and FPR disparities, and they agree: 0.30 each on our test fixture. The trap is that AIF360 also offers average odds difference, a signed mean of the two gaps, which is a different metric with a similar name. For Equal Opportunity, AIF360 returns a signed difference relative to an arbitrary privileged group, whereas Fairlearn uses an unsigned magnitude. Additionally, selecting an arbitrary 'privileged' group across 7 non-ordinal racial categories is conceptually ungrounded.  
BiasAperture fixes these choices in our adapter layer: EOD is always the worst-case max gap, EOP is an absolute magnitude, and we enforce a symmetric, bounded Disparate Impact Ratio ($\min/\max \in [0, 1]$). On identical inputs, both backends now yield identical, auditable numbers."*

---

### Slide 10: Three-Tier Statistical Inferential Defense
**Speaker: Aaradhya**
> *"As Watkins et al. (2022) demonstrated, disparity metrics are effect sizes, not standalone proof of bias. BiasAperture deploys a three-tier inferential defense to separate genuine systematic bias from random sampling variance.  
Tier 1 enforces minimum sample size ($n \ge 30$) and metric-specific positive cell support ($n_+ \ge 5$).  
Tier 2 performs Pearson’s $\chi^2$ contingency tests (with Fisher’s Exact fallback for two-by-two tables with small expected counts). Holm-Bonferroni step-down correction controls the Family-Wise Error Rate within each metric family of a result batch.  
Tier 3 computes 95% Bias-Corrected and Accelerated (BCa) bootstrap confidence intervals from 1,000 resamples, stratified within subgroups to hold observed sample sizes fixed, and it reports the interval as unavailable when the BCa correction is degenerate, rather than substituting an uncalibrated one."*

---

### Slide 11: Targeted Explainability & Proxy Attribution
**Speaker: Tisha**
> *"To prevent computational bottlenecks in high-throughput pipelines, explainability is triggered selectively: only demographic slices exhibiting statistically significant disparities ($p < 0.05$ and $n \ge 30$) undergo feature attribution.  
We deploy demographic logistic Surrogate SHAP (while keeping image-native pixel SHAP deferred) alongside architecture-aware Visual XAI (`Grad-CAM` for CNNs, 14×14 Patch `Occlusion` and legacy `GMAR` for ViTs, Contrastive Saliency for SigLIP, and `Eigen-CAM` for Edge CNNs).  
Crucially, our interpretation is bounded by the Impossibility Theorems of Bilodeau et al. (2022): feature attribution provides exploratory proxy clues regarding feature sensitivity, never causal proof of algorithmic discrimination. BiasAperture clearly demarcates correlation from causation in all audit outputs."*

---

### Slide 12: Empirical Validation Benchmark: FairFace
**Speaker: Tisha**
> *"We ground our validation on the FairFace benchmark dataset created by Kärkkäinen and Joo (2021). Our local benchmark on disk contains 97,698 labeled images — 86,744 in training and 10,954 in validation — spanning a balanced 7-race, 9-age, and 2-gender taxonomy yielding 126 intersectional demographic cells.  
Our validation target is a ResNet-34 multi-task baseline classifier operating on $300 \times 300$ aligned facial chips.  
During preliminary data audits, we formally descoped UTKFace under Cut-List item #2 due to documented 3-of-7 racial taxonomy collapse and noisy model-estimated age labels, concentrating validation exclusively on FairFace’s curated ground truth."*

---

### Slide 13: Empirical Benchmark Findings on 10,954 Images
**Speaker: Aaradhya**
> *"We executed a full audit across all 10,954 FairFace validation images evaluating five distinct computer vision architectures: ResNet-34, ResNet-50, two fine-tunes of ViT-B/16, and SigLIP.  
As detailed in our empirical results, none of these five models met both our selection and error cutoffs. That is an observed trade-off, not proof that no model could. What the mathematics rules out, when base rates differ, is exact parity on both, unless true- and false-positive rates are equal. The convolutional ResNet-34 baseline achieves minimal error disparity with an Equalized Odds Difference of 0.053, within our 0.10 project tolerance, but inherits base rate skew resulting in a Disparate Impact Ratio of 0.713. Conversely, the Vision Transformer ViT-B/16 gc-1 is within our 0.80 selection limit, modelled on the EEOC four-fifths rule, with a DIR of 0.851, but distorts error rates with an EOD of 0.232.  
Crucially, comparing the two ViT-B/16 checkpoints proves that fine-tuning lineage dominates base architecture: gc-1 is within the selection limit, while gc-2 collapses to a DIR of 0.527 on identical backbone weights. Furthermore, the 92.9M SigLIP model fails both parity criteria with an EOD of 0.246 and DIR of 0.557, demonstrating that pretraining scale does not confer fairness."*

---

### Slide 14: Standalone Offline Compliance Dossier
**Speaker: Tisha**
> *"The output of BiasAperture is a single-file, zero-network HTML compliance dossier synthesizing Model Cards and Datasheets for Datasets conventions.  
Because auditing biometric models often involves sensitive data and air-gapped security requirements, the dossier contains zero external CDN calls, web fonts, or tracker scripts. All interactive charts and visual distributions are rendered as self-contained inline SVG and base64 assets.  
Auditors and compliance officers can securely email, inspect, and archive the dossier offline while maintaining complete traceability to Article 10(2), 10(3), and Article 4a (former 10(5)) of the EU AI Act."*

---

### Slide 15: Single-Command CLI Orchestration
**Speaker: Aaradhya**
> *"BiasAperture packages this multi-stage workflow behind an ergonomic Command Line Interface.  
With a single invocation of `bias-aperture audit` (or `bias-aperture direct-audit` for one-click FairFace fetch and Hugging Face inference, and `bias-aperture ui` for the interactive Audit Studio), users supply predictions or checkpoints, specify protected demographic axes, activate dual-backend cross-checking, and generate the compliance dossier.  
The telemetry provides real-time logging of sample validation, backend parity checks, bootstrap resampling, and disparity flags. It is production-ready for automated CI/CD regression testing."*

---

### Slide 16: Verification, Contract Testing & Claim Ledger
**Speaker: Aaradhya**
> *"Our engineering is backed by a rigorous test suite of 360 passing pytest cases and 133 deterministic verification checks covering schema boundaries, metric harmonization parity, BCa bootstrap reproducibility, Visual XAI, Audit Studio, and report formatting. A deterministic 8-record ground-truth known-answer test validates exact scalar parity across backends.  
Furthermore, we maintain an auditable Claim Ledger tracking 23 active claims and 10 documented invalidations — such as proving early that normal approximation intervals fail on bounded ratio metrics, and formally excluding UTKFace (cut per Cut-List #2) before its label noise could introduce downstream bias."*

---

### Slide 17: Execution Schedule & 5-Tier Descoping Strategy
**Speaker: Tisha**
> *"Our project roadmap progressed through five structured milestones from Milestone M1 schema locking through Milestone M5 benchmark audit execution.  
To guarantee delivery under strict deadlines, we established an explicit 5-tier descoping sequence in advance. We formally executed Cut #2 (UTKFace) due to taxonomy collapse. Importantly, our sustained velocity allowed us to deliver all remaining tiers plus Phase 2 extensions in full: Cut #1 (Web UI) was delivered via our dual-runtime Audit Studio and Web Installer Portal alongside CLI parity; Cut #3 was superseded by our completed cross-platform headless Blink PDF engine; Cut #4 was delivered with PyTorch and Hugging Face `direct-audit` inference; and Cut #5 was delivered with full dual-backend Fairlearn and AIF360 harmonization.  
Our non-negotiable core — ingestion, fairness metrics, statistical testing, and compliance reporting — remained completely insulated from delivery risk."*

---

### Slide 18: Summary of Core Engineering Contributions
**Speaker: Joint (Aaradhya & Tisha)**
> **Aaradhya:** *"In summary, BiasAperture makes four core contributions: first, a vision-native auditing architecture tailored to computer vision pipelines; second, a harmonization layer that holds Fairlearn and AIF360 to the same metric definitions."*  
> **Tisha:** *"Third, a three-tier inferential defense providing statistical credibility to fairness effect sizes; and fourth, a regulator-legible offline compliance dossier directly aligned with the EU AI Act and NIST AI RMF."*

---

### Slide 19: Conclusion & Q&A Transition
**Speaker: Joint (Aaradhya & Tisha)**
> **Aaradhya:** *"BiasAperture transforms theoretical fairness formulas into an automated, production-grade diagnostic pipeline. All code, 360 passing tests, 133 verification checks, canonical HTML dossiers, companion A4 PDFs, and the interactive Audit Studio are accessible in our repository."*  
> **Tisha:** *"Thank you for your time and attention. We now welcome questions and discussion from the evaluation committee."*

---

## Scripted Answers to Anticipated Panel Grilling

### Scrutiny Question 1: "Aren't you just writing a wrapper around Fairlearn and AIF360?"
**Answer (Aaradhya):**
> *"No. The relationship between BiasAperture and Fairlearn or AIF360 is analogous to Docker and Linux cgroups. Docker did not invent cgroups or kernel namespaces, but it eliminated workflow friction and standardized containerization.  
Existing fairness toolkits are tabular-first. Applying them to computer vision requires multi-class One-vs-Rest binarization, face alignment, intersectional slicing, and proxy feature attribution. More importantly, the libraries offer similarly named metrics that measure different things, such as AIF360's average odds versus equalized odds, and use different sign conventions for Equal Opportunity. BiasAperture pins these choices in an auditable contract, enforces $n \ge 30$ support guards that neither library provides, and outputs an offline compliance dossier crosswalked to the EU AI Act. That is an engineering contribution of systems integration and harmonization."*

---

### Scrutiny Question 2: "Why didn't you implement model retraining or debiasing algorithms?"
**Answer (Tisha):**
> *"Diagnostic integrity requires a strict separation of concerns from model remediation.  
First, an auditor must remain an objective, independent evaluator. If an auditing tool automatically perturbs weights or thresholds to pass its own tests, the audit loses independent credibility under Goodhart's Law.  
Second, in their 2024 survey, Dehdashtian, Wang, and Boddeti establish a formal division between diagnostic auditing and mitigation. BiasAperture is purposefully positioned on the diagnostic side: we produce the authoritative disparity dossier that downstream engineering teams use to inform their own domain-specific retraining and mitigation strategies."*

---

### Scrutiny Question 3: "Why use BCa bootstrap instead of standard normal approximation confidence intervals?"
**Answer (Aaradhya):**
> *"Standard normal approximation ($\hat{\theta} \pm 1.96 \cdot \text{SE}$) assumes asymptotic symmetry. In fairness auditing, this assumption routinely fails.  
First, ratio metrics like Disparate Impact Ratio ($\min/\max$) have highly skewed sampling distributions with heavy right tails.  
Second, difference metrics like DPD and EOD are theoretically bounded between 0 and 1. Near boundary values (such as an accurate model with DPD near 0), normal approximation intervals frequently produce negative lower bounds ($< 0$), which are mathematically impossible.  
Efron’s Bias-Corrected and Accelerated (BCa) bootstrap solves both issues: the bias correction parameter $z_0$ adjusts for median bias, the acceleration parameter $a$ corrects for variance skewness via jackknife residuals, and BCa intervals are transformation-invariant, respecting natural parameter boundaries."*

---

### Scrutiny Question 4: "Why is sample size $n=30$ chosen as the screening threshold?"
**Answer (Tisha):**
> *"Under standard statistical theory and the Central Limit Theorem, $n=30$ is the classical empirical rule-of-thumb below which sampling distributions cannot be assumed approximately normal. In intersectional demographic slices (such as 7 races $\times$ 9 ages $\times$ 2 genders = 126 cells), peripheral bins frequently contain very few samples.  
Computing point estimates on cells with $n < 30$ produces extreme variance and unstable ratios. Enforcing $n \ge 30$ ensures that published disparities reflect genuine algorithmic patterns rather than random sampling variance. As Watkins et al. demonstrated, unadjusted thresholds on small samples lead to rampant false alarms."*
