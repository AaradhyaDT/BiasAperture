# BiasAperture defense preparation

Start with the [six lessons](BiasAperture-Start-Here.html) or [printable guide](BiasAperture-Start-Here.pdf). Then rehearse the [interactive viva](BiasAperture-Viva.html) or use the [expanded answers](BiasAperture-Viva.pdf). Download both HTML files into one directory and open the guide locally. GitHub shows HTML source. The viva includes 50 questions, 50 follow-ups, slide references and cohort counts.

## Evidence for #213

At afedde6, the recount matched 10,954 unique image IDs and reference labels across five exports. All 20 fairness values and five four-decimal accuracies matched the [results JSON](../research/canonical_model_comparison_results.json). The original review ran 23 focused tests and checked the report hashes. It did not repeat inference or bootstrap estimation.

## Points to get right

- Slides 9, 16 and 20. Both native equalized-odds functions return 0.30 in the [fixture](../../src/tests/fairness/test_backend_harmonization.py). Average odds measures something different.
- Slide 10. Fisher fallback is limited to sparse 2 by 2 tables. Holm operates within each tested family per batch.
- Slide 11. The demographic surrogate uses all supplied rows for each flagged result. It cannot establish a cohort-specific causal mechanism.
- Slide 13. None of the five checkpoints met both screens. Q02 shows why other models could. ViT gc-2 has 9,064 correct out of 10,954, or 82.746% approximately. Round once to 82.7% for one decimal.
- Slide 15. The terminal log is illustrative. Show the actual artifact during the demo.

The deck was corrected to match these points in #215. Slide links use c7bad47; other evidence links use afedde6. The NEPCON timestamps identify the inspiration for practice questions. The answers rely on project evidence.
