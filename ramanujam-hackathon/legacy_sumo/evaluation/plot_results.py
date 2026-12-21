"""Generate slide-ready matplotlib figures from TRAFFIQ experiment outputs.

Outputs (PNG, 200 dpi) to results/figures/:
    - bar_avg_waiting_time.png
    - bar_avg_queue_length.png
    - bar_max_queue_length.png
    - bar_throughput.png
    - surge_queue_timeseries.png
    - green_split_unequal.png
    - green_split_normal.png

Run from the TRAFFIQ root directory:
    python -m evaluation.plot_results
"""

import os
import tempfile
from pathlib import Path

# Keep matplotlib config cache writable inside sandboxed environments.
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "traffiq_mpl"))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from simulation.runner import RESULTS_DIR  # noqa: E402
from simulation.scenarios import SCENARIO_ORDER  # noqa: E402

EXPERIMENTS_DIR = RESULTS_DIR / "experiments"
FIGURES_DIR = RESULTS_DIR / "figures"
SUMMARY_TABLE_CSV = RESULTS_DIR / "summary_table.csv"

# Consistent controller colors and readable labels across every chart.
CONTROLLER_COLORS = {
    "fixed": "#4C72B0",
    "adaptive": "#DD8452",
    "adaptive_smooth": "#2CA02C",
}
CONTROLLER_LABELS = {
    "fixed": "Fixed-Time (30/30 s)",
    "adaptive": "Adaptive (Optimizer)",
    "adaptive_smooth": "Adaptive Smooth (±10 s)",
}
CONTROLLER_ORDER = ["fixed", "adaptive", "adaptive_smooth"]
SCENARIO_LABELS = {
    "normal": "Normal\n(400 each)",
    "heavy": "Heavy\n(550 each)",
    "unequal": "Unequal\n(700 NS / 200 EW)",
    "surge": "Surge\n(300 → 900 NS)",
}

BAR_SPECS = [
    ("avg_waiting_time", "Average Waiting Time (s / vehicle)", "Average Waiting Time by Scenario"),
    ("avg_queue_length", "Average Total Queue (vehicles)", "Average Queue Length by Scenario"),
    ("max_queue_length", "Maximum Total Queue (vehicles)", "Maximum Queue Length by Scenario"),
    ("throughput", "Completed Vehicles (vehicles)", "Intersection Throughput by Scenario"),
]


def _style_axes(ax: plt.Axes) -> None:
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_grouped_bars(summary_df: pd.DataFrame) -> None:
    """Create one grouped bar chart (mean ± std) for each core metric."""
    x = np.arange(len(SCENARIO_ORDER))
    width = 0.25

    for metric, ylabel, title in BAR_SPECS:
        fig, ax = plt.subplots(figsize=(9, 5.2))
        for i, ctrl in enumerate(CONTROLLER_ORDER):
            means = []
            stds = []
            for scenario in SCENARIO_ORDER:
                row = summary_df[
                    (summary_df["scenario"] == scenario) & (summary_df["controller"] == ctrl)
                ].iloc[0]
                means.append(row[f"{metric}_mean"])
                stds.append(row[f"{metric}_std"])

            offset = (i - 1) * width
            bars = ax.bar(
                x + offset,
                means,
                width,
                yerr=stds,
                capsize=4,
                label=CONTROLLER_LABELS[ctrl],
                color=CONTROLLER_COLORS[ctrl],
                edgecolor="white",
                linewidth=0.6,
            )
            # Clean numeric label above each bar.
            for bar, mean_val, std_val in zip(bars, means, stds):
                label_y = mean_val + std_val + (max(means) * 0.015)
                fmt = f"{mean_val:.1f}" if metric != "throughput" else f"{mean_val:.0f}"
                ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    label_y,
                    fmt,
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )

        ax.set_title(f"{title} (mean ± std, 5 seeds)", fontsize=13, fontweight="bold", pad=12)
        ax.set_ylabel(ylabel, fontsize=11)
        ax.set_xlabel("Traffic Scenario", fontsize=11)
        ax.set_xticks(x)
        ax.set_xticklabels([SCENARIO_LABELS[s] for s in SCENARIO_ORDER], fontsize=10)
        ax.legend(frameon=False, fontsize=10, loc="upper left")
        _style_axes(ax)
        fig.tight_layout()
        fig.savefig(FIGURES_DIR / f"bar_{metric}.png", dpi=200)
        plt.close(fig)


def plot_surge_timeseries(seed: int = 1) -> None:
    """Plot total queue vs time for surge scenario (seed 1): fixed vs adaptive_smooth."""
    fixed_csv = EXPERIMENTS_DIR / f"surge_fixed_seed{seed}_timeseries.csv"
    smooth_csv = EXPERIMENTS_DIR / f"surge_adaptive_smooth_seed{seed}_timeseries.csv"

    fixed_df = pd.read_csv(fixed_csv)
    smooth_df = pd.read_csv(smooth_csv)

    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.axvspan(600, 1200, color="#FDEBD0", alpha=0.6, label="N/S Surge Window (900 veh/h)")

    ax.plot(
        fixed_df["time"],
        fixed_df["total_queue"],
        color=CONTROLLER_COLORS["fixed"],
        label=CONTROLLER_LABELS["fixed"],
        linewidth=1.5,
        alpha=0.9,
    )
    ax.plot(
        smooth_df["time"],
        smooth_df["total_queue"],
        color=CONTROLLER_COLORS["adaptive_smooth"],
        label=CONTROLLER_LABELS["adaptive_smooth"],
        linewidth=1.5,
        alpha=0.9,
    )

    ax.set_title(f"Total Queue Length Over Time — Surge Scenario (Seed {seed})", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Simulation Time (s)", fontsize=11)
    ax.set_ylabel("Total Halting Queue (vehicles)", fontsize=11)
    ax.set_xlim(0, 1800)
    ax.legend(frameon=False, fontsize=10, loc="upper left")
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "surge_queue_timeseries.png", dpi=200)
    plt.close(fig)


def plot_green_splits(scenario: str, seed: int = 1) -> None:
    """Plot g_NS over cycles comparing adaptive vs adaptive_smooth for one scenario."""
    adaptive_csv = EXPERIMENTS_DIR / f"{scenario}_adaptive_seed{seed}_decisions.csv"
    smooth_csv = EXPERIMENTS_DIR / f"{scenario}_adaptive_smooth_seed{seed}_decisions.csv"

    adv_df = pd.read_csv(adaptive_csv)
    smooth_df = pd.read_csv(smooth_csv)

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.axhline(30, color="#777777", linestyle="--", linewidth=1.0, label="Fixed-Time Baseline (30 s)")
    ax.axhline(50, color="#BBBBBB", linestyle=":", linewidth=1.0, label="Bounds (10 s / 50 s)")
    ax.axhline(10, color="#BBBBBB", linestyle=":", linewidth=1.0)

    ax.plot(
        adv_df["cycle"],
        adv_df["g_NS"],
        marker="o",
        markersize=4,
        color=CONTROLLER_COLORS["adaptive"],
        label=CONTROLLER_LABELS["adaptive"],
        linewidth=1.8,
    )
    ax.plot(
        smooth_df["cycle"],
        smooth_df["g_NS"],
        marker="s",
        markersize=4,
        color=CONTROLLER_COLORS["adaptive_smooth"],
        label=CONTROLLER_LABELS["adaptive_smooth"],
        linewidth=1.8,
    )

    title_name = scenario.capitalize()
    ax.set_title(
        f"North–South Green Duration Across Cycles — {title_name} Scenario (Seed {seed})",
        fontsize=13,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Signal Cycle Number", fontsize=11)
    ax.set_ylabel("N–S Green Time g_NS (s)", fontsize=11)
    ax.set_ylim(5, 55)
    ax.legend(frameon=False, fontsize=9.5, loc="best")
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / f"green_split_{scenario}.png", dpi=200)
    plt.close(fig)


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    summary_df = pd.read_csv(SUMMARY_TABLE_CSV)

    plot_grouped_bars(summary_df)
    plot_surge_timeseries(seed=1)
    plot_green_splits("unequal", seed=1)
    plot_green_splits("normal", seed=1)

    generated = sorted(p.name for p in FIGURES_DIR.glob("*.png"))
    print(f"Generated {len(generated)} figures in {FIGURES_DIR}:")
    for name in generated:
        print(f"  - {name}")


if __name__ == "__main__":
    main()
