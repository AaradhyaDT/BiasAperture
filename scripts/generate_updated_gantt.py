"""
generate_updated_gantt.py — Render extended publication Gantt diagram through WP7 / Milestone M5.
"""

from __future__ import annotations

from pathlib import Path
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "report/src/images/gantt.png"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10.5,
        "axes.labelsize": 11,
        "axes.titlesize": 13,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "figure.titlesize": 14,
    }
)


def main():
    fig, ax = plt.subplots(figsize=(14, 6.5), dpi=300)

    # Work packages: (name, start_week, duration_weeks, color)
    packages = [
        ("WP1  Classifier Selection & Schema Lock", 0.0, 1.4, "#4C72B0"),
        ("WP2  Stream A: Test-Matrix Construction", 1.4, 2.6, "#55A868"),
        ("WP3  Stream B: Report Scaffolding", 1.4, 1.8, "#8172B2"),
        ("WP4  Statistical Detection Engine", 4.0, 2.0, "#C44E52"),
        ("WP5  Integration & Mock-to-Real Swap", 6.0, 2.0, "#CCB974"),
        ("WP6  Verification & Hardened CI", 8.0, 3.0, "#4878D0"),
        ("WP7  Multi-Model Benchmark Validation, Final Thesis & Defense", 11.0, 4.0, "#D65F5F"),
    ]

    y_pos = list(range(len(packages) - 1, -1, -1))

    # Milestones: (week, label, sublabel)
    milestones = [
        (1.4, "M1: Schema\nlocked"),
        (4.0, "M2: Streams\nconverge"),
        (6.0, "M3: Engine\nvalidated"),
        (8.0, "M4: Bundle\ndelivered"),
        (15.0, "M5: Final Thesis &\nDefense Sign-off"),
    ]

    # Draw vertical milestone guideline markers
    for m_wk, m_lbl in milestones:
        ax.axvline(x=m_wk, color="#9ca3af", linestyle="--", linewidth=1.0, alpha=0.8, zorder=1)
        ax.scatter([m_wk], [len(packages) + 0.3], marker="D", s=75, color="black", zorder=5)
        ax.text(
            m_wk,
            len(packages) + 0.65,
            m_lbl,
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="medium",
            linespacing=1.1,
        )

    # Draw background vertical grid lines for weeks
    for wk in range(16):
        ax.axvline(x=wk, color="#f1f5f9", linestyle="-", linewidth=0.8, zorder=0)

    # Draw work package bars
    bar_height = 0.55
    for idx, (label, start, dur, color) in enumerate(packages):
        y = y_pos[idx]
        ax.barh(
            y,
            dur,
            left=start,
            height=bar_height,
            color=color,
            edgecolor="black",
            linewidth=1.1,
            zorder=3,
        )
        # Label to the right of the bar
        ax.text(
            start + dur + 0.25,
            y,
            label,
            ha="left",
            va="center",
            fontsize=10.5,
            fontweight="normal",
            color="#1e293b",
            zorder=4,
        )

    ax.set_ylim(-0.8, len(packages) + 1.8)
    ax.set_xlim(-0.5, 16.5)

    weeks_ticks = list(range(16))
    weeks_labels = [f"Wk {i+1}" if i in [0, 2, 4, 6, 8, 10, 12, 14] or i == 15 else "" for i in range(16)]
    # Explicit custom tick labels
    ax.set_xticks(weeks_ticks)
    ax.set_xticklabels([f"Wk {w}" if w > 0 else "Start" for w in weeks_ticks], fontsize=10)

    ax.set_xlabel("Project Timeline: August 2026 — November 2026 (Weeks 1 to 15)", labelpad=12, fontweight="medium")
    ax.set_title("BiasAperture Capstone Engineering Schedule — WP1–WP7 (Milestones M1–M5)", pad=35, fontweight="bold")

    # Clean axes spines
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color("#334155")
    ax.spines["bottom"].set_linewidth(1.2)
    ax.yaxis.set_visible(False)

    plt.tight_layout()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(OUT_PATH, dpi=300, bbox_inches="tight")
    print(f"Successfully generated updated Gantt chart: {OUT_PATH}")


if __name__ == "__main__":
    main()

