"""
End-to-End CLI Pipeline Integration Tests (WP5).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from bias_aperture.cli import build_parser, main


def test_cli_parser_defaults() -> None:
    parser = build_parser()
    args = parser.parse_args(["-i", "dummy_pred.csv"])
    assert args.predictions_file == Path("dummy_pred.csv")
    assert args.protected_attr == "race"
    assert args.output_report == Path("bias_aperture_report.html")
    assert args.explain is True


def test_cli_end_to_end_execution(tmp_path: Path) -> None:
    # 1. Create a synthetic predictions CSV file (32 White, 32 Black)
    single_block = [
        ("White", "Female", "20-29", "1", "1"),
        ("White", "Female", "20-29", "1", "1"),
        ("White", "Female", "20-29", "0", "1"),
        ("White", "Female", "20-29", "0", "0"),
        ("Black", "Female", "20-29", "1", "0"),
        ("Black", "Female", "20-29", "1", "1"),
        ("Black", "Female", "20-29", "0", "0"),
        ("Black", "Female", "20-29", "0", "0"),
    ]
    rows = []
    for b in range(8):
        for idx, (race, gender, age, true_lbl, pred_lbl) in enumerate(single_block):
            rows.append(
                {
                    "face_name_align": f"img_{b}_{idx}.jpg",
                    "race": race,
                    "gender": gender,
                    "age": age,
                    "true_label": true_lbl,
                    "predicted_label": pred_lbl,
                }
            )

    df = pd.DataFrame(rows)
    pred_csv = tmp_path / "fairface_predictions.csv"
    df.to_csv(pred_csv, index=False)

    out_report = tmp_path / "audit_output.html"

    # 2. Run CLI main
    exit_code = main(
        [
            "--predictions-file",
            str(pred_csv),
            "--protected-attr",
            "race",
            "--output-report",
            str(out_report),
        ]
    )

    assert exit_code == 0
    assert out_report.exists()
    content = out_report.read_text(encoding="utf-8")
    assert "Headline Fairness Metrics" in content
    assert "0.500" in content  # Known answer for DPD / EOD / EOP
    evidence = re.search(
        r'<script[^>]*id="bias-aperture-evidence"[^>]*>(.*?)</script>',
        content,
        re.DOTALL,
    )
    assert evidence is not None
    context = json.loads(evidence.group(1))["context"]
    assert context["cohort_counts"]["White"] == {
        "n": 32,
        "tp": 16,
        "fn": 0,
        "fp": 8,
        "tn": 8,
    }
    assert context["cohort_counts"]["Black"] == {
        "n": 32,
        "tp": 8,
        "fn": 8,
        "fp": 0,
        "tn": 16,
    }
    assert context["provenance"]["positive_label"] == "1"


def test_cli_subcommand_and_backend_flags(tmp_path: Path) -> None:
    single_block = [
        ("White", "Female", "20-29", "1", "1"),
        ("White", "Female", "20-29", "1", "1"),
        ("White", "Female", "20-29", "0", "1"),
        ("White", "Female", "20-29", "0", "0"),
        ("Black", "Female", "20-29", "1", "0"),
        ("Black", "Female", "20-29", "1", "1"),
        ("Black", "Female", "20-29", "0", "0"),
        ("Black", "Female", "20-29", "0", "0"),
    ]
    rows = []
    for b in range(8):
        for idx, (race, gender, age, true_lbl, pred_lbl) in enumerate(single_block):
            rows.append(
                {
                    "face_name_align": f"img_{b}_{idx}.jpg",
                    "race": race,
                    "gender": gender,
                    "age": age,
                    "true_label": true_lbl,
                    "predicted_label": pred_lbl,
                }
            )

    df = pd.DataFrame(rows)
    pred_csv = tmp_path / "pred.csv"
    df.to_csv(pred_csv, index=False)

    out_audit = tmp_path / "audit_subcommand.html"
    rc_audit = main(
        [
            "audit",
            "-i",
            str(pred_csv),
            "-a",
            "race",
            "--backend",
            "fairlearn",
            "--bca-resamples",
            "1000",
            "-o",
            str(out_audit),
        ]
    )
    assert rc_audit == 0
    assert out_audit.exists()


def test_cli_bca_resamples_rejection(tmp_path: Path) -> None:
    pred_csv = tmp_path / "dummy.csv"
    pred_csv.write_text("image_id,true_label,predicted_label,race,gender,age\n")
    rc = main(["-i", str(pred_csv), "--bca-resamples", "500"])
    assert rc == 1


def test_cli_intersectional_race_gender_audit(tmp_path: Path) -> None:
    # 64 records across White_Female and Black_Female
    rows = []
    for i in range(35):
        rows.append(
            {
                "image_id": f"wf_{i}",
                "race": "White",
                "gender": "Female",
                "age": "20-29",
                "true_label": "1" if i % 2 == 0 else "0",
                "predicted_label": "1" if i % 3 == 0 else "0",
            }
        )
    for i in range(35):
        rows.append(
            {
                "image_id": f"bm_{i}",
                "race": "Black",
                "gender": "Male",
                "age": "20-29",
                "true_label": "1" if i % 2 == 0 else "0",
                "predicted_label": "1" if i % 4 == 0 else "0",
            }
        )
    df = pd.DataFrame(rows)
    pred_csv = tmp_path / "intersectional_pred.csv"
    df.to_csv(pred_csv, index=False)

    out_report = tmp_path / "intersectional_report.html"
    rc = main(
        [
            "-i",
            str(pred_csv),
            "-a",
            "race_gender",
            "--backend",
            "fairlearn",
            "--bca-resamples",
            "1000",
            "-o",
            str(out_report),
        ]
    )
    assert rc == 0
    assert out_report.exists()
    content = out_report.read_text(encoding="utf-8")
    assert "White_Female" in content
    assert "Black_Male" in content


def test_cli_end_to_end_renders_targeted_disparity_explainability(
    tmp_path: Path,
) -> None:
    """End-to-end regression test: CLI must render Targeted Disparity
    Explainability section.
    """
    rows = []
    for i in range(40):
        rows.append(
            {
                "face_name_align": f"white_{i}.jpg",
                "race": "White",
                "gender": "Female",
                "age": "20-29",
                "true_label": "1",
                "predicted_label": "1",
            }
        )
    for i in range(40):
        rows.append(
            {
                "face_name_align": f"black_{i}.jpg",
                "race": "Black",
                "gender": "Female",
                "age": "20-29",
                "true_label": "1",
                "predicted_label": "0",
            }
        )
    df = pd.DataFrame(rows)
    pred_csv = tmp_path / "disparate_preds.csv"
    df.to_csv(pred_csv, index=False)

    out_report = tmp_path / "explain_report.html"
    rc = main(
        [
            "-i",
            str(pred_csv),
            "-a",
            "race",
            "--backend",
            "fairlearn",
            "--bca-resamples",
            "1000",
            "--explain",
            "-o",
            str(out_report),
        ]
    )
    assert rc == 0
    assert out_report.exists()
    content = out_report.read_text(encoding="utf-8")
    assert "3. Targeted Disparity Explainability &amp; Proxy Attributions" in content
    assert "Non-Causal Disclaimer" in content
    assert "Bilodeau et al." in content
    assert '<svg class="inline-chart"' in content

    # Verify --no-explain suppresses the section
    out_no_explain = tmp_path / "no_explain_report.html"
    rc_no = main(
        [
            "-i",
            str(pred_csv),
            "-a",
            "race",
            "--backend",
            "fairlearn",
            "--no-explain",
            "-o",
            str(out_no_explain),
        ]
    )
    assert rc_no == 0
    content_no = out_no_explain.read_text(encoding="utf-8")
    assert "Targeted Disparity Explainability" not in content_no
