# BiasAperture mid-defense script conversation

- **Archived date:** 2026-11-18
- **Standalone script:** [Mid-defense spoken script](../../presentation/MID_DEFENSE_SPOKEN_SCRIPT.md)
- The pasted request is included below. Workstation paths have been removed or made relative to the repository.

## Turn 1

### User

You are helping two teammates (Tisha Manandhar and Aaradhya Dev Tamrakar) write a tight, high-impact spoken presentation script for their **Fusemachines AI Fellowship 2026 Capstone Mid-Defense** for **BiasAperture: A Diagnostic Framework for Demographic Bias Auditing in Facial Analysis Models**.

I have attached the presentation slides PDF and the repository files:
- GitHub Repository: https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models
- Pareto Comparison Figure: report/src/images/benchmark_pareto_comparison.png

### 1. Strict Time & Word Budget (15 Minutes Total INCLUDING Q&A)
- **Total Defense Slot:** 15 minutes (target **8:30–9:00 presentation** + **6:00–6:30 Q&A**).
- **Hard Word-Count Ceiling:** Keep the entire spoken script between **1,100 and 1,200 words total** (~130 words/min). Do NOT overwrite early slides.
- Because this is a **mid-defense**, **Slides 1–10** must take **≤ 2 minutes total (~260 words)** — rapid context recap only; do NOT read Literature Review tables row-by-row.
- Spend ~75% of the talk (~6:30–7:00) on **Slide 11 (System Architecture)**, **Slides 12–13 (Metrics & Workflow)**, **Slides 14–15 + Pareto Plot (`report/src/images/benchmark_pareto_comparison.png`) (Work Done & 5-Model Findings)**, and **Slide 16 (Work Remaining)**.

### 2. Exact Speaker Split & Time Allocation (~8:45 Talk, 1 Handover)
- **1st Half — Tisha (Slides 1–11 | ~4:00 total, ~520 words):**
  - Slides 1–2 (`0:20`, ~40 words): Title & Overview
  - Slides 3–7 (`1:10`, ~150 words): Rapid recap — Gender Shades (`34.7%` vs `0.8%`), auditing gap, EU AI Act (`2 Dec 2027`, Art. 10 & 4a), Problem Statement, Objectives & Strict Diagnostic Boundary
  - Slides 8–10 (`0:30`, ~70 words): 1 quick grouped summary across all 3 Literature Review slides (empirical bias, statistical/fairness rigor, reporting/regulatory standards)
  - **Slide 11 (`2:00`, ~260 words — DEEP DIVE):** System Architecture — walk through all 5 layers (Orchestration CLI + Web Audit Studio, FairFace 97,698 / 10,954 val ingestion with locked M1 schema & `n < 30` guard, batch Model Interface, Dual Fairlearn + AIF360 Engine, Explainability Layer, and 100% offline HTML/PDF dossier) -> clean handover to Aaradhya.
- **2nd Half — Aaradhya (Slides 12–19 + Pareto Plot | ~4:45 total, ~620 words):**
  - Slide 12 (`0:45`, ~100 words): Core Four Metrics — Selection Parity (DPD, DIR) vs. Error Parity (EOD, EOP) & Fairlearn/AIF360 harmonization
  - Slide 13 (`0:30`, ~65 words): Audit Workflow (YAML/CLI -> CSV ingestion -> validation -> dual-backend stats -> offline dossier)
  - **Slides 14–15 + Pareto Plot Slide (`2:00`, ~260 words — DEEP DIVE):** Work Done on `main` (`v1.0.0`) & 5-Model Empirical Findings (`N = 10,954`) using `report/src/images/benchmark_pareto_comparison.png`
  - **Slide 16 (`1:00`, ~130 words — DEEP DIVE):** Work Remaining
  - Slides 17–19 (`0:30`, ~65 words): Expected Output, Conclusion & Q&A invitation

### 3. Verified Ground-Truth Facts & Strict Guardrails (Override Any Stale Slide/Doc Text)
If older docs in `the BiasAperture checkout` or unedited draft text in the attached PDF disagree with these points, follow these verified facts:
1. **EU AI Act Timeline:** Regulation (EU) 2024/1689 as amended by Regulation (EU) 2026/1744 — Annex III high-risk biometric categorization obligations apply **2 December 2027** (do NOT say "2 August 2026"), with special-category bias-auditing safeguards under **Article 4a** and **Article 10**.
2. **Strict Diagnostic Boundary:** Audit-only (ingest, measure disparities, compute statistical confidence, attribute demographic proxies, compile compliance reports). Explicitly NO model retraining, weight debiasing, or synthetic image generation.
3. **Dataset Scope:** Validated on **FairFace** (97,698 released images; 10,954 validation cohort across 7 races, `Male = 1` positive polarity). **UTKFace was formally cut** (Cut-List #2: 3/7 race collapse + noisy DEX-estimated ages) — do NOT claim UTKFace was benchmarked.
4. **Canonical 5-Model Benchmark (FairFace Val, N = 10,954, Race axis):**
   - **ResNet-34 (21.3M):** 96.2% acc | DPD 0.192 | DIR 0.713 | EOD **0.053** | EOP 0.053 -> **PASS (Error Parity)** (yet Black male FNR is 7.38% vs. White male 2.05% — a 3.6× gap)
   - **ResNet-50 (25.6M):** 91.0% acc | DPD 0.184 | DIR 0.725 | EOD 0.112 | EOP 0.102 -> **WARN**
   - **ViT-B/16 gc-1 (85.8M):** 80.2% acc | DPD **0.112** | DIR **0.851** | EOD 0.232 | EOP 0.037 -> **PASS (Selection Parity / EEOC 4/5ths)**
   - **ViT-B/16 gc-2 (85.8M):** 82.8% acc | DPD 0.277 | DIR 0.527 | EOD 0.276 | EOP 0.276 -> **FAIL** (same 85.8M backbone as gc-1, ΔDIR = -0.324)
   - **SigLIP (92.9M):** 85.3% acc | DPD 0.283 | DIR 0.557 | EOD 0.246 | EOP 0.246 -> **FAIL**
   - **Pareto Plot (`report/src/images/benchmark_pareto_comparison.png`):** Empty green "Dual Compliance Zone" visually proves the **Kleinberg–Chouldechova impossibility trade-off** under unequal group base rates, and confirms higher accuracy and scale alone do not guarantee fairness.
5. **Statistical Rigor:** Stratified BCa bootstrap (`B = 1,000`, 95% CI), metric-conditioned Pearson's chi-square / Fisher's exact fallback, Holm–Bonferroni FWER control, and hard `n < 30` suppression (`insufficient_sample = True`, `metric_value = None`).
6. **Model Interface:** Operational path is batch CSV/JSON ingestion (`PredictionsFileInterface`); `InProcessInterface` is an abstract v2 roadmap contract.
7. **Explainability & UI Honesty:**
   - Currently shipped on `main`: **Logistic demographic surrogate attribution** (associational log-odds only — per Bilodeau et al., 2022, never claim causal proof). Do **NOT** quote withdrawn `36x`/`104x` SHAP speedup or `rho = 0.892` figures.
   - **Grad-CAM visual explainability** is **Work Remaining / In Progress (Issue #104 / PR #122 in review)** — do NOT claim Grad-CAM is already merged on `main`.
   - **2-way `race_gender`** intersectional auditing is already shipped in CLI & Studio; **3-way `race × gender × age` (126 cells)** in the UI is Work Remaining.
   - **Web Audit Studio** (connected server + standalone zero-Python HTML) and **100% offline HTML + Blink A4 PDF dossier** are shipped; live image ITA colorimetry is kept out of the live UI demo pending facial skin-ROI masking (R-013 optional).

### 4. Output Format Requested
1. **Slide-by-Slide Spoken Script** (`Slides 1–11` for Tisha, `Slides 12–19` + Pareto Plot slide for Aaradhya) hitting the exact word-count and time caps above, in natural, crisp spoken English with `[Time | ~Words]` headers and brief `[Point to ...]` cues for Architecture and the Pareto Plot.
2. **1-Sentence Handover Line** between Tisha (Slide 11) and Aaradhya (Slide 12).
3. **20-Second Rapid Q&A Cheat Sheet** (concise 2-sentence answers for the 6 toughest mid-defense questions) covering: Grad-CAM PR #122 status, Fairlearn/AIF360 wrapper vs. novelty, why diagnostic-only, UTKFace cut, Kleinberg–Chouldechova impossibility, and surrogate vs. causal attribution, labeled with who answers each (`Tisha` or `Aaradhya`).

### Assistant

# BiasAperture mid-defense script

**8:45 presentation · 6:15 Q&A · 1,125 spoken words**  
**Tisha** 4:00, 515 words · **Aaradhya** 4:45, 610 words. Slides 1–10 take 2:00 and 257 words. The exact segment timings allocate 6:15 to the technical core.

The slide numbers below follow your mid-defense outline. The repository PDF is a 22-page final-defense deck with a different sequence. The script describes the empty Pareto region as a result for the five checkpoints at the plotted thresholds. [Repository deck](../../presentation/main.pdf)

## Tisha · Slides 1–11

### Slide 1 · Title [0:11 | ~23 words]

Good afternoon. I’m Tisha Manandhar. Aaradhya Dev Tamrakar and I are presenting BiasAperture, our framework for auditing demographic bias in facial analysis models.

### Slide 2 · Overview [0:09 | ~18 words]

We’ll start with the problem, then show how the audit works, what five models revealed, and what remains.

### Slide 3 · Motivation [0:13 | ~29 words]

Gender Shades found error rates as high as 34.7 percent for darker-skinned women, compared with a maximum of 0.8 percent for lighter-skinned men. Aggregate accuracy can hide that gap. [Gender Shades](https://proceedings.mlr.press/v81/buolamwini18a.html)

### Slide 4 · Auditing gap [0:13 | ~28 words]

Fairness libraries already provide strong building blocks. The gap is a repeatable facial-analysis audit that takes predictions, checks subgroup evidence, and produces a report another reviewer can inspect.

### Slide 5 · Regulatory context [0:19 | ~41 words]

Under the amended EU AI Act, the relevant Annex Three high-risk biometric categorization obligations apply from 2 December 2027. Article 10 addresses data governance, and Article 4a sets safeguards for strictly necessary processing of special-category data for bias detection and correction. [Regulation (EU) 2026/1744](https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng)

### Slide 6 · Problem and objectives [0:11 | ~23 words]

Our goal is to make that evidence reproducible. We ingest predictions, measure disparities, quantify uncertainty, analyze demographic associations, and compile an offline dossier.

### Slide 7 · Diagnostic boundary [0:14 | ~25 words]

The scope stops at diagnosis. Retraining, weight debiasing, and synthetic image generation are outside the project. That keeps the audit independent of any later remediation.

### Slide 8 · Literature review, empirical evidence [0:11 | ~25 words]

The empirical literature shows why intersectional slices matter. A model can look acceptable in aggregate and still fail a group that a broader average hides.

### Slide 9 · Literature review, methods [0:09 | ~21 words]

The methods literature tells us to define parity explicitly and report uncertainty alongside the estimate. Different fairness metrics answer different questions.

### Slide 10 · Literature review, reporting [0:10 | ~24 words]

Model Cards, Datasheets, and the NIST AI Risk Management Framework inform how we document the evidence. Here’s how those ideas connect in the system.

### Slide 11 · System architecture [2:00 | ~258 words, including handover]

*[Point to the CLI and Studio, then follow the five layers in order.]*

Start at the top. The CLI orchestrates repeatable batch runs. Web Audit Studio gives reviewers a connected server mode and a standalone HTML mode that opens without Python. From there, follow five layers.

First, ingestion. FairFace has 97,698 released images. Our benchmark uses the 10,954 validation images across seven race categories, with Male encoded as the positive label, one. The locked M1 schema aligns image IDs, demographics, ground truth, and predictions. Below thirty records, the result is marked as insufficient and the metric value is withheld.

Second, the model interface takes batch predictions from CSV or JSON through `PredictionsFileInterface`. You can audit predictions from different frameworks using the same file contract. `InProcessInterface` is an abstract contract for version two.

Third, the fairness engine puts Fairlearn and AIF360 on common definitions and cross-checks their outputs. It uses a thousand stratified BCa bootstrap resamples for 95 percent confidence intervals. The hypothesis test depends on the metric. We use Pearson’s chi-square with Fisher’s exact as a fallback where applicable, and Holm–Bonferroni controls the family-wise error rate.

Fourth, flagged disparities can trigger a logistic demographic surrogate. Its coefficients describe associations with prediction log-odds and give the reviewer a lead to investigate.

Fifth, the report generator packages the metrics, uncertainty, and suppressed slices into a self-contained HTML dossier and an A4 PDF generated with Blink. Both are fully readable offline. The reviewer can trace a finding back to the cohort and the metric that produced it.

**Handover.** Aaradhya will take you through the four metrics and show where they disagree on the same models.

## Aaradhya · Slides 12–19 and Pareto plot

### Slide 12 · Core four metrics [0:45 | ~99 words]

Two metrics compare how often each group receives a positive prediction. Demographic parity difference, or DPD, subtracts the lowest selection rate from the highest. Disparate impact ratio, or DIR, divides the lowest by the highest.

The next two use ground truth. Equal opportunity difference, or EOP, measures the spread in true-positive rates. Equalized odds difference, or EOD, takes the larger of the true-positive and false-positive rate spreads. That distinction matters because averaging the two can hide the larger gap. We harmonize the group comparisons, positive label, and aggregation so both libraries compute the same quantities on the same records.

### Slide 13 · Audit workflow [0:30 | ~67 words]

An audit starts with a YAML configuration or CLI arguments. We load the prediction CSV, validate it against the schema, and align it with the cohort. The dual backend computes the metrics and checks agreement. Then we add confidence intervals and adjusted significance tests. The output is an offline dossier with estimates, sample sizes, and suppression flags, so a reviewer can see exactly what each result covers.

### Slide 14 · Work done [0:23 | ~50 words]

Version 1.0.0 on main delivers the batch audit, the dual fairness engine, the logistic surrogate, Web Audit Studio, and the offline exports. Two-way race-by-gender auditing is already available in both the CLI and Studio. We ran the five checkpoints on the same 10,954 FairFace validation images and compared race-axis results.

### Slide 15 · Five-model findings [0:53 | ~111 words]

ResNet-34 reached 96.2 percent accuracy and passed our error-parity screen at an EOD of 0.053. Yet its false-negative rate was 7.38 percent for Black males and 2.05 percent for White males, a 3.6-fold gap. ResNet-50 drew a warning, with an EOD of 0.112.

ViT gc-1 had the lowest DPD, 0.112, and was the only checkpoint to clear the EEOC-inspired four-fifths selection screen, at a DIR of 0.851. Its EOD was 0.232. ViT gc-2 shares the same 85.8-million-parameter backbone and had slightly higher accuracy, but its DIR fell by 0.324 to 0.527. Both gc-2 and SigLIP missed both screens. The same backbone can therefore land on either side of the selection threshold. [EEOC four-fifths guidance](https://www.eeoc.gov/laws/guidance/questions-and-answers-clarify-and-provide-common-interpretation-uniform-guidelines)

### Pareto plot · After Slide 15 [0:44 | ~93 words]

*[Point to the right panel. Trace the two thresholds, then point to ResNet-34, gc-1, and the empty green region.]* [Pareto comparison figure](../../report/src/images/benchmark_pareto_comparison.png)

On the right, better selection parity is farther right, and smaller error gaps are lower. The green region starts at a DIR of 0.80 and extends up to an EOD of 0.10. None of the five models lands there. ResNet-34 sits below the horizontal line, and gc-1 sits to the right of the vertical one. That’s the trade-off we observed on this cohort. It echoes the broader tension highlighted by Kleinberg and Chouldechova, whose results concern calibration or predictive parity and error balance. Overall accuracy and parameter count alone would have missed it. [Kleinberg et al.](https://arxiv.org/abs/1609.05807) · [Chouldechova](https://arxiv.org/abs/1703.00056)

### Slide 16 · Work remaining [1:00 | ~126 words]

The next deliverable is Grad-CAM visual explainability. Issue 104 is tracked in PR 122, which is open with changes requested. For the defense, the shipped explanation is the demographic surrogate. Once the Grad-CAM work is ready, it will give reviewers a way to inspect which regions contributed to a prediction for supported models.

The second deliverable is three-way race by gender by age in Studio. That produces 126 possible cells, so it matters that the interface shows sparse cells explicitly and withholds estimates below thirty records. Finally, live image ITA colorimetry stays out of the demo while facial skin-region masking is pending. That optional item is tracked as R-013. These items extend what a reviewer can inspect while keeping the same diagnostic scope and reporting rules. [Issue #104](https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models/issues/104) · [PR #122](https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models/pull/122)

### Slide 17 · Expected output [0:16 | ~34 words]

The deliverable is a repeatable audit and a dossier that records which groups were evaluated, which estimates were supported, and where disparities appeared. Each result can be reviewed from the exported HTML or PDF.

### Slide 18 · Conclusion [0:10 | ~22 words]

Our main finding is that the answer changes with the fairness criterion and the demographic slice. The audit makes both choices visible.

### Slide 19 · Q&A [0:04 | ~8 words]

Thank you. We welcome questions from the panel.

## Rapid Q&A · About 20 seconds per answer

**1. Is Grad-CAM already shipped? · Aaradhya**  
PR 122 is open against main with changes requested, so Grad-CAM is still in progress under issue 104. The explainability path on main today is the logistic demographic surrogate, which summarizes associations with model predictions. [PR #122](https://github.com/fuseai-fellowship/BiasAperture-A-Diagnostic-Framework-for-Demographic-Bias-Auditing-in-Facial-Analysis-Models/pull/122)

**2. What did you build beyond a Fairlearn and AIF360 wrapper? · Aaradhya**  
The contribution is a reproducible audit workflow with shared metric definitions, formal sample suppression, uncertainty estimates, and offline reports. For example, we compute equalized odds difference as the worst of the two rate gaps, so averaging can’t hide the larger one.

**3. Why keep the framework diagnostic-only? · Tisha**  
We keep the evaluated model fixed so the audit can serve as independent evidence. The model team can choose a mitigation, then rerun the same audit on the revised checkpoint to check which disparities improved and whether any worsened.

**4. Why did you cut UTKFace? · Tisha**  
UTKFace’s race labels would collapse the seven-category FairFace schema to three comparable groups, and its DEX-estimated ages add noise to age intersections. We excluded it under Cut-List item two and kept the benchmark on a single comparable cohort.

**5. Does the empty green region prove the impossibility theorem? · Aaradhya**  
It shows that none of our five checkpoints met both plotted thresholds on FairFace. The Kleinberg and Chouldechova results concern the incompatibility of calibration or predictive parity with forms of error balance when base rates differ and predictions are imperfect. [Kleinberg et al.](https://arxiv.org/abs/1609.05807) · [Chouldechova](https://arxiv.org/abs/1703.00056)

**6. Does the surrogate show that demographics caused a prediction? · Tisha**  
The surrogate fits model outputs using demographic variables and estimates how those variables are associated with prediction log-odds. A coefficient gives us a lead for further investigation, while a causal claim would require a design that can identify an intervention’s effect.

## Turn 2

### User

$chat-archiver save this chat and script separately in the repo $github-workflow
