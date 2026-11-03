"""
generate_benchmark_pareto_plot.py — Generate high-resolution empirical fairness
benchmark and Kleinberg-Chouldechova Pareto trade-off visualization for thesis.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

# Pinned styling
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.size": 10,
        "axes.labelsize": 10.5,
        "axes.titlesize": 11,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 8.5,
        "figure.titlesize": 12,
    }
)


def main():
    models = ["ResNet-34", "ResNet-50", "ViT-B/16 gc-1", "ViT-B/16 gc-2", "SigLIP"]

    # Data from docs/research/canonical_model_comparison_results.json
    dir_vals = [0.713, 0.725, 0.851, 0.527, 0.557]
    dir_ci_low = [0.676, 0.694, 0.818, 0.493, 0.512]
    dir_ci_high = [0.760, 0.778, 0.889, 0.580, 0.597]
    dir_err = [
        [d - low for d, low in zip(dir_vals, dir_ci_low, strict=True)],
        [high - d for d, high in zip(dir_vals, dir_ci_high, strict=True)],
    ]

    eod_vals = [0.053, 0.112, 0.232, 0.276, 0.246]
    eod_ci_low = [0.035, 0.085, 0.184, 0.232, 0.209]
    eod_ci_high = [0.068, 0.133, 0.269, 0.306, 0.275]
    eod_err = [
        [e - low for e, low in zip(eod_vals, eod_ci_low, strict=True)],
        [high - e for e, high in zip(eod_vals, eod_ci_high, strict=True)],
    ]

    dpd_vals = [0.192, 0.184, 0.112, 0.277, 0.283]
    dpd_ci_low = [0.156, 0.143, 0.082, 0.240, 0.248]
    dpd_ci_high = [0.222, 0.209, 0.138, 0.308, 0.321]
    dpd_err = [
        [dp - low for dp, low in zip(dpd_vals, dpd_ci_low, strict=True)],
        [high - dp for dp, high in zip(dpd_vals, dpd_ci_high, strict=True)],
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    # -------------------------------------------------------------
    # Panel A: Multi-Metric Comparison with 95% BCa CI Whiskers
    # -------------------------------------------------------------
    x = np.arange(len(models))
    width = 0.26

    c_dpd = "#1B365D"  # Navy
    c_dir = "#0F766E"  # Teal
    c_eod = "#E11D48"  # Crimson

    ax1.bar(
        x - width,
        dpd_vals,
        width,
        yerr=dpd_err,
        capsize=3.5,
        label="DPD (lower is fairer)",
        color=c_dpd,
        alpha=0.9,
        edgecolor="black",
        linewidth=0.6,
    )
    ax1.bar(
        x,
        dir_vals,
        width,
        yerr=dir_err,
        capsize=3.5,
        label="DIR (higher is fairer)",
        color=c_dir,
        alpha=0.9,
        edgecolor="black",
        linewidth=0.6,
    )
    ax1.bar(
        x + width,
        eod_vals,
        width,
        yerr=eod_err,
        capsize=3.5,
        label="EOD (lower is fairer)",
        color=c_eod,
        alpha=0.9,
        edgecolor="black",
        linewidth=0.6,
    )

    # Threshold guidelines
    ax1.axhline(
        0.80,
        color=c_dir,
        linestyle="--",
        linewidth=1.1,
        alpha=0.8,
        label=r"EEOC 4/5ths Rule (DIR $\geq$ 0.80)",
    )
    ax1.axhline(
        0.10,
        color=c_eod,
        linestyle=":",
        linewidth=1.1,
        alpha=0.8,
        label=r"Parity Tolerance (EOD $\leq$ 0.10)",
    )

    ax1.set_ylabel("Disparity Metric Value")
    ax1.set_title(r"(a) Canonical 5-Model Disparity Comparison ($N=10,954$)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(models, rotation=15, ha="right")
    ax1.set_ylim(0, 1.05)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.legend(loc="upper right", framealpha=0.92, fontsize=7.5)

    # -------------------------------------------------------------
    # Panel B: Kleinberg-Chouldechova Pareto Frontier
    # -------------------------------------------------------------
    colors = ["#166534", "#B45309", "#0F766E", "#991B1B", "#7C3AED"]
    markers = ["o", "s", "^", "D", "v"]

    for i in range(len(models)):
        ax2.errorbar(
            dir_vals[i],
            eod_vals[i],
            xerr=[[dir_err[0][i]], [dir_err[1][i]]],
            yerr=[[eod_err[0][i]], [eod_err[1][i]]],
            fmt=markers[i],
            color=colors[i],
            markersize=7.5,
            capsize=4,
            elinewidth=1.2,
            markeredgecolor="black",
            markeredgewidth=0.8,
            label=f"{models[i]}",
        )

    # Dual compliance zone (DIR >= 0.80 AND EOD <= 0.10)
    ax2.axvspan(0.80, 0.96, 0.0, 0.10 / 0.40, color="#22C55E", alpha=0.15)
    ax2.axvline(0.80, color="#0F766E", linestyle="--", linewidth=1.1, alpha=0.7)
    ax2.axhline(0.10, color="#E11D48", linestyle=":", linewidth=1.1, alpha=0.7)

    # Text directly inside the Dual Compliance Zone
    ax2.text(
        0.88,
        0.05,
        "Dual Compliance Zone\n(Empty: Impossibility)",
        ha="center",
        va="center",
        fontsize=6.8,
        fontweight="bold",
        color="#166534",
        bbox={
            "boxstyle": "round,pad=0.2",
            "facecolor": "#F0FDF4",
            "edgecolor": "#22C55E",
            "alpha": 0.85,
            "linestyle": "--",
        },
    )

    # Annotate Pareto Frontier with calibrated non-overlapping coordinates
    ax2.annotate(
        "ResNet-34\n(Passes Error Parity,\nBreaches DIR)",
        xy=(dir_vals[0], eod_vals[0]),
        xytext=(0.58, 0.15),
        arrowprops={"arrowstyle": "->", "lw": 1.0, "color": "#166534"},
        fontsize=6.8,
        fontweight="bold",
        color="#166534",
        bbox={
            "boxstyle": "round,pad=0.2",
            "facecolor": "#F0FDF4",
            "edgecolor": "#166534",
            "alpha": 0.9,
        },
    )

    ax2.annotate(
        "ViT-B/16 gc-1\n(Passes Selection Parity,\nElevated EOD)",
        xy=(dir_vals[2], eod_vals[2]),
        xytext=(0.75, 0.33),
        arrowprops={"arrowstyle": "->", "lw": 1.0, "color": "#0F766E"},
        fontsize=6.8,
        fontweight="bold",
        color="#0F766E",
        bbox={
            "boxstyle": "round,pad=0.2",
            "facecolor": "#F0FDFA",
            "edgecolor": "#0F766E",
            "alpha": 0.9,
        },
    )

    ax2.annotate(
        r"Fine-Tuning Collapse" "\n" r"(gc-2: $\Delta$DIR = -0.324)",
        xy=(dir_vals[3], eod_vals[3]),
        xytext=(0.46, 0.35),
        arrowprops={"arrowstyle": "->", "lw": 1.0, "color": "#991B1B"},
        fontsize=6.8,
        color="#991B1B",
        bbox={
            "boxstyle": "round,pad=0.2",
            "facecolor": "#FFF1F2",
            "edgecolor": "#991B1B",
            "alpha": 0.9,
        },
    )

    ax2.set_xlabel(r"Selection Parity: Disparate Impact Ratio (DIR $\geq$ 0.80)")
    ax2.set_ylabel(r"Error Parity: Equalized Odds Difference (EOD $\leq$ 0.10)")
    ax2.set_title("(b) The Kleinberg--Chouldechova Pareto Trade-Off")
    ax2.set_xlim(0.44, 0.96)
    ax2.set_ylim(0.0, 0.40)
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax2.legend(loc="lower left", framealpha=0.94, fontsize=7.2)

    plt.tight_layout()
    output_path = "report/src/images/benchmark_pareto_comparison.png"
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Successfully generated empirical benchmark visualization: {output_path}")


if __name__ == "__main__":
    main()
