# BiasAperture — Canva & Visual Defense Slide Deck Blueprint
## 20-Slide High-Impact Presentation Design Blueprint & Production Specification

**Project Title:** BiasAperture: A Diagnostic and Evaluative Framework for Auditing Demographic Bias in Facial Analysis Systems  
**Authors / Presenters:** Aaradhya Dev Tamrakar & Tisha Manandhar  
**Institutional Program:** Fusemachines AI Fellowship (AIF) 2026\
**Aaradhya:** Electronics, Communication and Information Engineering, Kathmandu Engineering College\
**Tisha:** Computer Engineering, Sagarmatha Engineering College\
**Supervisor:** Shreejan Kisee (Teaching Assistant, Fusemachines AI Fellowship)  
**Target Duration:** 15 Minutes Presentation + 10–15 Minutes Defense Scrutiny & Q&A  
**Design Standard:** Publication-Grade 16:9 Widescreen (1920 × 1080 px), 60-30-10 Rule, Air-Gapped Visual Hierarchy

---

## 1. Visual Design System & Brand Palette

The deck adheres to the strict **60-30-10 rule** matching the LaTeX Beamer theme (`beamer_theme_fuse.sty`) and HTML dossier design tokens (`report.html.j2`):

| Role | Color Name | Hex Code | Usage in Canva / Figma |
|:---|:---|:---|:---|
| **60% Dominant Canvas** | Canvas White / Light Slate | `#FFFFFF` / `#F8FAFC` | Slide backgrounds, card fills, primary container canvasses |
| **30% Structural Hierarchy** | Fuse Dark Navy | `#1B365D` | Headers, slide titles, bounding container borders, table headers |
| **30% Body Typography** | Charcoal Body Text | `#1E293B` | Main body paragraphs, data descriptions, axis labels |
| **10% Brand Accent** | Fuse Primary Blue | `#1E40AF` | Lead badges, key metric highlights, primary action cards |
| **10% Accent (Parity)** | Parity Forest Green | `#166534` | PASS badges, parity regions, positive compliance indicators |
| **10% Accent (Alert)** | Alert Crimson | `#991B1B` | FAIL badges, disparity flags, critical failure metrics |
| **10% Accent (Warning)** | Alert Amber | `#B45309` | WARN badges, four-fifths rule borderlines, sample warnings |
| **10% Accent (Audit Guard)** | Guard Indigo / Teal | `#0F766E` | GUARD badges, $n < 30$ sample size invariants, contract rules |

### Typography Guidelines
- **Primary Headers & Display Numbers:** Sans-serif bold (Inter, Helvetica Neue, or Montserrat Bold).
- **Body & Bullet Text:** High-legibility sans-serif (Inter, Roboto, or Open Sans Regular / Medium, 14–16pt minimum in 1080p).
- **Code & Mathematical Identifiers:** Monospace (JetBrains Mono or Consolas) for `SubjectRecord`, `MetricResult`, CLI flags `--backend`, etc.

---

## 2. Master Slide-by-Slide Design Blueprints (Slides 1–20)

### Slide 1: Title Slide & Institutional Context
- **Speaker:** Aaradhya (0:45)
- **Canva Layout:** 2-column hero layout with deep navy header bar (`#1E40AF`).
- **Visual Elements:**
  - Left Hero: Large bold title (`#1B365D`), subtitle in muted slate (`#475569`), fellowship cohort badge (`Fusemachines AI Fellowship 2026`).
  - Right: Fusemachines fellowship logo.
  - Bottom Split Cards: Presenters (Aaradhya Dev Tamrakar & Tisha Manandhar, with their respective programs and colleges) | Supervisor (Shreejan Kisee) & Date.
- **Key Takeaway:** Establishes academic rigor, institutional credibility, and project positioning.

---

### Slide 2: High Aggregate Accuracy Masks Severe Subgroup Failure
- **Speaker:** Aaradhya (1:00)
- **Canva Layout:** Split 40/60. Left: stark problem callout. Right: 2-row comparison diagram.
- **Visual Elements:**
  - Left Card: High-contrast callout box: **"90%+ Aggregate Accuracy"** vs **"43:1 Error Disparity"**.
  - Right Top Card: Commercial API failure breakdown from Buolamwini & Gebru (Gender Shades 2018): Light Male error rate (0.8%) vs Darker Female error rate (34.7%).
  - Right Bottom Card: Diagnostic breakdown explaining empirical risk minimization (ERM) majority-class optimization.
- **Key Takeaway:** Standard performance metrics mask catastrophic subgroup failures in production facial analysis.

---

### Slide 3: From Academic Critique to Legal Compliance
- **Speaker:** Tisha (1:00)
- **Canva Layout:** 3-column regulatory compliance pillar cards.
- **Visual Elements:**
  - Column 1 (EU AI Act Art. 10 / Annex III): High-risk biometric categorization classification, dataset bias examination obligations.
  - Column 2 (Regulation (EU) 2026/1744 Art. 4a): Special-category processing safeguards (formerly Art. 10(5)).
  - Column 3 (NIST AI RMF 1.0 Measure): Standards-based measurement (Measure 1.1, 2.11), disclaiming Measure 1.3 independent human assessor requirements.
- **Key Takeaway:** Bias auditing is an unavoidable statutory and standardization requirement, not just an academic debate.

---

### Slide 4: Comparative Landscape Audit: The Workflow Gap
- **Speaker:** Aaradhya (1:00)
- **Canva Layout:** Full-width structured matrix table with red/green feature checks.
- **Visual Elements:**
  - Matrix Rows: Fairlearn, AIF360, Aequitas, Google What-If Tool, JFAM, FAT Forensics, **BiasAperture (Ours)**.
  - Columns: Vision-Native Schema, OvR Multiclass, Dual-Backend Consensus, $n < 30$ Integrity Guard, Air-Gapped Compliance Dossier.
  - BiasAperture highlighted in soft blue container (`#EFF6FF`) with all green checks.
- **Key Takeaway:** Existing toolkits are tabular-first and lack computer-vision-native pipelines, dual-backend checks, and offline compliance reports.

---

### Slide 5: Objectives & The Strict Diagnostic Boundary
- **Speaker:** Tisha (1:00)
- **Canva Layout:** 2-column comparative boundary layout ("What BiasAperture Does" vs "What Stays Strictly Out of Scope").
- **Visual Elements:**
  - Left Container (Green border, `#166534`): Core Objectives (Ingestion, Dual Fairness Engine, Targeted Attribution, Offline Reporting, Traceability).
  - Right Container (Red border, `#991B1B`): Strict Non-Negotiable Boundary (NO model retraining, NO debiasing weights, NO synthetic data generation).
  - Center divider icon: Double-headed diagnostic separator citing Dehdashtian et al. (2024).
- **Key Takeaway:** An objective auditor must remain an evaluative diagnostic tool, not an optimizer of model weights.

---

### Slide 6: Modular Pipeline Architecture
- **Speaker:** Aaradhya (1:00)
- **Canva Layout:** 50/50 split. Left: High-Level Architecture Diagram (`report/src/images/architecture_highlevel.png`). Right: Module specifications and SOLID cards.
- **Visual Elements:**
  - Left: Clean vector image of the architecture showing dataset/model inputs, orchestration layer, dual engines, explainability, and report package.
  - Right Top: 5 Cooperating modules listed with clear color badges.
  - Right Bottom: SOLID principles card (Single Responsibility, Open/Closed, Dependency Inversion).
- **Key Takeaway:** Loosely coupled architecture with strict interface abstractions enables pluggable backends and zero data leakage.

---

### Slide 7: Design by Contract: The Locked Schema & $n < 30$ Guard
- **Speaker:** Tisha (0:45)
- **Canva Layout:** 2 large structural cards.
- **Visual Elements:**
  - Left Card: Ingestion contract diagram (`SubjectRecord` with locked 7-race, 9-age, 2-gender enums and `MetricResult` schema).
  - Right Card: High-visibility Alert Card for the **$n < 30$ Sample-Size Invariant (NFR-003)**:
    - Central Limit Theorem rationale.
    - Automatic suppression diagram (`insufficient_sample=True`, `metric_value=None`).
    - Bypasses statistical inference directly to report generation.
- **Key Takeaway:** Schema contracts locked at M1 prevent behavioral drift, while $n < 30$ guards eliminate small-sample noise.

---

### Slide 8: The Core Four Fairness Metrics
- **Speaker:** Aaradhya (1:00)
- **Canva Layout:** 2 × 2 grid of metric formulation cards.
- **Visual Elements:**
  - Card 1: **Demographic Parity Difference (DPD)** — $\max_{a,b} |P(\hat{Y}=1|A=a) - P(\hat{Y}=1|A=b)|$. Selection parity.
  - Card 2: **Disparate Impact Ratio (DIR)** — $\min_{a} P(\hat{Y}=1|A=a) / \max_{b} P(\hat{Y}=1|A=b) \in [0, 1]$. Project limit 0.80, modelled on the EEOC 4/5ths rule.
  - Card 3: **Equal Opportunity Difference (EOD)** — True Positive Rate parity conditioned on $Y=1$.
  - Card 4: **Equalized Odds Difference (EOpt / EODd)** — Worst-case max gap between TPR and FPR differences.
- **Key Takeaway:** Mathematically formal definitions covering both selection independence and ground-truth-conditioned error rates.

---

### Slide 9: Heterogeneous Backend Harmonization
- **Speaker:** Aaradhya (1:00)
- **Canva Layout:** 3-row comparison cards ("The Raw Divergence" $\to$ "BiasAperture Harmonization Adapter" $\to$ "Deterministic Parity").
- **Visual Elements:**
  - Row 1: Divergence callout (native EOD is the max gap in both libraries; AIF360's average odds is a separate signed mean; EOP sign conventions differ).
  - Row 2: Adapter logic blueprint showing mathematical mapping to canonical unsigned bounds.
  - Row 3: Parity badge: 100% agreement on identical validation data ($p$-value $< 10^{-6}$ agreement, zero tolerance drift).
- **Key Takeaway:** Resolves subtle library divergences into a mathematically rigorous, standardized consensus.

---

### Slide 10: Three-Tier Statistical Inferential Defense
- **Speaker:** Aaradhya (1:15)
- **Canva Layout:** 3 stepped horizontal cards (Tier 1 $\to$ Tier 2 $\to$ Tier 3).
- **Visual Elements:**
  - **Tier 1 (Sample Guard):** $n \ge 30$ per slice, positive cell support $n_+ \ge 5$.
  - **Tier 2 (Hypothesis Testing):** Pearson’s $\chi^2$ contingency tests + Holm-Bonferroni FWER family-wise step-down correction ($\alpha = 0.05$).
  - **Tier 3 (Uncertainty Bounds):** 95% BCa Bootstrap Confidence Intervals ($B \ge 1,000$ draws), stratified resampling, interval withheld when BCa is degenerate.
- **Key Takeaway:** Separates genuine systematic algorithmic bias from random sampling variance.

---

### Slide 11: Targeted Explainability & Proxy Bounds
- **Speaker:** Tisha (0:45)
- **Canva Layout:** Split layout. Left: Selective pipeline flow. Right: Scientific boundary callout.
- **Visual Elements:**
  - Left: Selective execution diagram (only disparities with $p < 0.05$ and $n \ge 30$ trigger attribution).
  - Right: Additive demographic logistic Surrogate SHAP (image-native pixel SHAP deferred) paired with architecture-aware Visual XAI (`Grad-CAM`, 14×14 Patch `Occlusion`, `GMAR`, `Contrastive`, `Eigen-CAM`).
  - Bottom Banner: **Impossibility Theorem Notice (Bilodeau et al., 2022)**: Explanations provide exploratory proxy clues, never causal proof of discrimination.
- **Key Takeaway:** Fast, selective attribution without ungrounded causal claims.

---

### Slide 12: Empirical Validation Benchmark: FairFace
- **Speaker:** Tisha (0:45)
- **Canva Layout:** Benchmark datasheet layout.
- **Visual Elements:**
  - Top Stats Row: **97,698 Total Images** | **10,954 Validation Images** | **126 Intersectional Cells** | **7 Race × 9 Age × 2 Gender**.
  - Left Card: Balanced demographic distribution cards.
  - Right Card: Formal Descoping Box for UTKFace (Cut #2 executed due to 3-of-7 taxonomy collapse and label noise).
- **Key Takeaway:** High-fidelity benchmark on FairFace with clean ground-truth demographic annotation.

---

### Slide 13: Empirical Benchmark Findings on 10,954 Images
- **Speaker:** Aaradhya (1:00)
- **Canva Layout:** Comparison table + Pareto trade-off highlight.
- **Visual Elements:**
  - Benchmark Table comparing 5 models:
    - **ResNet-34 (21.3M)**: Acc 96.2%, DPD 0.192 (FAIL), EOD 0.053 (WARN), DIR 0.713 (FAIL).
    - **ResNet-50 (25.6M)**: Acc 91.0%, DPD 0.184 (FAIL), EOD 0.112 (FAIL), DIR 0.725 (FAIL).
    - **ViT-B/16 (gc-1, 85.8M)**: Acc 80.2%, DPD 0.112 (FAIL), EOD 0.232 (FAIL), DIR 0.851 (WARN).
    - **ViT-B/16 (gc-2, 85.8M)**: Acc 82.7%, DPD 0.277 (FAIL), EOD 0.276 (FAIL), DIR 0.527 (FAIL).
    - **SigLIP (92.9M)**: Acc 85.3%, DPD 0.283 (FAIL), EOD 0.246 (FAIL), DIR 0.557 (FAIL).
    - FAIL = significant and outside our project tolerance. WARN = significant but within it.
  - Key Insights: none of the five models met both the DIR and EOD cutoffs; checkpoint lineage dominates architecture; scale does not guarantee fairness.
- **Key Takeaway:** Hard empirical proof of accuracy vs fairness trade-offs and lineage sensitivity across contemporary CV models.

---

### Slide 14: Standalone Offline Compliance Dossier
- **Speaker:** Tisha (0:45)
- **Canva Layout:** Mockup visual of the generated HTML report and companion A4 PDF.
- **Visual Elements:**
  - Center/Left: UI card preview of the generated compliance dossier showing Model Cards structure, inline SVG metric whiskers, and traffic-light status badges.
  - Right Pillars: Zero-Network Contract (0 CDNs, 0 web fonts, 0 trackers) | Cryptographic Manifests (`.manifest.json`, `.pdf.provenance.json`) | Headless Blink A4 PDF Export.
- **Key Takeaway:** Air-gapped, verifiable, tamper-evident regulatory compliance dossiers.

---

### Slide 15: Single-Command CLI Orchestration
- **Speaker:** Aaradhya (0:45)
- **Canva Layout:** Terminal window card layout.
- **Visual Elements:**
  - Mock terminal box with dark slate background (`#0F172A`) showing command:
    `bias-aperture audit --dataset data/fairface_val.csv --predictions preds_resnet50.csv --protected-axis race,gender --backend dual --bca-resamples 1000 --export-pdf`
  - Colored telemetry output showing real-time logging, chi-squared tests, bootstrap progress, and output artifact paths.
- **Key Takeaway:** Streamlined, production-grade command line interface ready for automated enterprise CI/CD.

---

### Slide 16: Verification, Contract Testing & Claim Ledger
- **Speaker:** Aaradhya (0:45)
- **Canva Layout:** 3 verification cards.
- **Visual Elements:**
  - Card 1: **360 Passing PyTest Cases** (100% clean test suite, 133/133 deterministic `scripts/verify.py` AST, Ruff lint/format, SHA, and report integrity checks).
  - Card 2: **Deterministic KAT** (8-record known-answer test validating exact mathematical cross-backend parity).
  - Card 3: **Formal Claim Ledger** (23 active tracked claims, 10 documented invalidations/refinements tracked with empirical evidence).
- **Key Takeaway:** Software-engineering-first verification guarantees reproducibility and scientific integrity.

---

### Slide 17: Execution Milestones & Formal Descoping Ledger
- **Speaker:** Tisha (0:45)
- **Canva Layout:** 50/50 split. Left: Extended Gantt Chart (`report/src/images/gantt.png`). Right: 5-Tier Descoping Strategy.
- **Visual Elements:**
  - Left: Gantt chart graphic showing WP1–WP7 spanning August–November 2026 across Milestones M1–M5.
  - Right: The 5-Tier Cut-List status:
    - Cut #1 (Web UI): **Delivered (Phase 2)** (Audit Studio local/standalone HTML + Web Portal alongside CLI parity).
    - Cut #2 (UTKFace): Executed (pruned due to taxonomy collapse).
    - Cut #3 (PDF Export): **Delivered** (Blink engine).
    - Cut #4 (In-Process Models): **Delivered** (PyTorch adapters).
    - Cut #5 (AIF360): **Delivered** (Dual-backend parity).
- **Key Takeaway:** Disciplined project management delivered the non-negotiable core and exceeded initial fallback commitments.

---

### Slide 18: Summary of Core Engineering Contributions
- **Speaker:** Joint (Aaradhya & Tisha) (0:30)
- **Canva Layout:** 4 numbered contribution quadrant cards (`#1B365D` headers).
- **Visual Elements:**
  - **1. Vision-Native Framework:** Specialized CV demographic taxonomies, OvR binarization, and image chip handling.
  - **2. Backend Harmonization:** Mathematical reconciliation of Fairlearn and AIF360 into consensus bounds.
  - **3. Inferential Defense:** Three-tier statistical testing, $n < 30$ sample guard, and stratified BCa confidence intervals.
  - **4. Offline Regulatory Dossier:** Air-gapped HTML + Blink PDF dossiers cross-referenced to EU AI Act Art. 10 and NIST AI RMF.
- **Key Takeaway:** High-impact, end-to-end contribution bridging academic fairness theory with real-world AI governance.

---

### Slide 19: Conclusion & Q&A Transition
- **Speaker:** Joint (Aaradhya & Tisha) (0:15)
- **Canva Layout:** Clean conclusion hero card.
- **Visual Elements:**
  - Centered callout: **"BiasAperture transforms theoretical fairness formulas into an automated, production-grade diagnostic pipeline."**
  - QR Code / Repository Link to GitHub repository (`fuseai-fellowship/BiasAperture...`).
  - Formal "Thank You" banner and handover to Evaluation Panel Q&A.
- **Key Takeaway:** Professional transition to committee questioning.

---

### Slide 20: Backup Defense Slides (For Scrutiny & Viva)
- **Speaker:** Aaradhya & Tisha (On Demand during Q&A)
- **Canva Layout:** 4 quick-reference question cards with expandable key points.
- **Visual Elements:**
  - Card 1: Wrapper vs Framework (Docker/cgroups analogy, multi-class OvR, $n < 30$ guard).
  - Card 2: Diagnostic Boundary (Goodhart's Law, Dehdashtian et al. separation of auditor from optimizer).
  - Card 3: BCa vs Normal Approximation (bounded difference intervals, transformation invariance, zero negative bounds).
  - Card 4: $n < 30$ Selection Rationale (Central Limit Theorem, sampling variance suppression, Watkins et al.).
- **Key Takeaway:** Immediate, authoritative, scripted answers for high-difficulty examiner questions.

---

## 3. Canva Assembly Checklist for Tisha (`tiixsha`)

1. **Canvas Setup:** Create a new presentation in Canva with 16:9 widescreen dimensions (`1920 × 1080 px`).
2. **Brand Colors:** Add the exact hex codes into your Canva brand kit:
   - Primary Dark: `#1B365D`
   - Accent Blue: `#1E40AF`
   - Parity Green: `#166534`
   - Alert Red: `#991B1B`
   - Muted Slate: `#64748B`
   - Light Canvas: `#F8FAFC`
3. **Diagram Assets to Drag-and-Drop:**
   - Slide 6: `report/src/images/architecture_highlevel.png`
   - Slide 17: `report/src/images/gantt.png`
   - Flowchart reference: `report/src/images/workflow_flowchart.png`
4. **Speaker Notes:** Copy verbatim speaker notes from `presentation/speaker_notes.md` into Canva's presenter notes pane for each slide.

