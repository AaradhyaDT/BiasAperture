# Explainability timing evidence and limits

No verified native-image SHAP (deferred) comparison is currently retained. Previous claims
of 36x or 104x speedup, rank correlation rho=0.892, image-space mass ratios,
fixed native timing/memory, and full-population latency projections are withdrawn
from the current study. Their earlier appearance in reports is not measurement
provenance.

The old script returned fixed native numbers while logging a live explainer run.
It also compared a repeated whole-population demographic regression fit with
per-image attribution, then divided its population projection by an unexplained
factor. Those outputs cannot establish a reproducible speedup or fidelity result.

## What the current script measures

```powershell
uv run --extra dev python scripts/benchmark_shap_vs_surrogate.py `
  --exemplars 1 --records 1000 --output scratch/surrogate-characterization.json
```

This bounded CPU characterization fits the existing demographic logistic
surrogate over a synthetic tabular fixture. `--exemplars` is retained as a
compatibility flag for fit repetitions, limited to 1-20; it no longer means that
individual images are explained. `--records` is limited to 30-10,954.

The JSON records measured whole-fit duration and Python allocations. Native
status, speedup, rank correlation and population projection remain explicitly
unavailable/null. `tracemalloc` is not total process RAM or GPU memory. This
synthetic fixture is neither the FairFace reference audit nor evidence about
model or demographic performance. No images are generated and no training or
model-weight changes are performed.

## Scope of the retained explanation

The standard audit uses a logistic surrogate fitted to demographic one-hot
features and the retained model's categorical predictions. Its additive
coefficients describe prediction associations in demographic feature space.
They do not identify facial pixels, causal drivers or the cause of a disparity.
Skin-tone colorimetry and optional spatial attribution capabilities are not
empirical outcomes of the retained numerical reference.

A future comparison would need fixed images and checkpoints, input/processor
identities, hardware/software versions, seeds, repeated timing logs, explicit
warm-up and attribution budgets, memory definitions and a common fidelity
target. It is deferred; no new GPU benchmark is required for this closeout.
The auditable result is the numerical reference in
[reference_audit_evidence.json](reference_audit_evidence.json).
