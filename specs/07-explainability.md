# 07 - Explainability

**Status:** Demographic Surrogate SHAP and Multi-Model Visual XAI Suite implemented; image-native pixel SHAP optional/deferred

Explainability is a targeted diagnostic step after metric computation. It runs only when a disparity is statistically flagged and the relevant subgroup has sufficient support ($p < 0.05$ and $n \ge 30$). It surfaces exploratory associations and saliency clues, never causal proof of discrimination.

## 1. Additive Demographic Surrogate (Default Tabular Path)

`ShapExplainerEngine` (`src/bias_aperture/explainability/shap.py`) fits a logistic surrogate to encoded binary predictions using demographic dummy features. It shares the fairness engine's positive-class encoding and reports mean absolute additive contributions to surrogate log-odds across the full audit. These are demographic associations, not causal drivers or an explanation of image pixels. No attribution is generated without records; missing variance and execution failures return explicit unavailable statuses. A missing p-value does not qualify as statistical significance.

The CLI enables this step by default and accepts `--no-explain` to prevent invocation. Attribution values and unavailable statuses are retained in the standalone report through `ReportContext`, without changing `MetricResult`. `AuditResult.explained_count` counts results with actual attribution values.

## 2. Architecture-Aware Multi-Model Visual XAI Suite

When raw facial images and PyTorch/Transformers checkpoints are provided (via `bias-aperture direct-audit`, `audit --explainability ...`, or Audit Studio), `resolve_visual_explainer()` (`src/bias_aperture/explainability/dispatcher.py`) dispatches to architecture-matched post-hoc visual explainers:

- **CNNs (ResNet-34, ResNet-50)** → `GradCamExplainer` (`gradcam.py`, with mathematical fidelity validation in `validation.py` and non-CNN guards).
- **Vision Transformers (ViT-B/16, DeiT, Swin)** → `14x14` `OcclusionExplainer` (`occlusion.py`, default for `vit` auto-dispatch) or legacy `GMARExplainer` attention rollout (`gmar.py`).
- **Multimodal VLMs (SigLIP, CLIP)** → `ContrastiveExplainer` (`contrastive.py`, prompt-subtracted contrastive saliency supporting SigLIP portrait labels).
- **Edge / Quantized CNNs (MobileNet, ShuffleNet)** → `EigenCamExplainer` (`eigencam.py`, gradient-free activation SVD).

Audit Studio surfaces per-sample Visual XAI metadata, an interactive method guide, and a color legend alongside CSV XAI parity (`src/bias_aperture/ui/`). Image-native pixel SHAP (`SpatialShapEngine`) and ITA colorimetry helpers remain optional/deferred capabilities with no live benchmark timing/fidelity claim promoted.
