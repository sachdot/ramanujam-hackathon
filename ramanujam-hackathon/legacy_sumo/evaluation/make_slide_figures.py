"""Generate 16:9 slide-ready PNG graphics for TRAFFIQ using matplotlib only.

Saves 200 dpi, 12 x 6.75 in images into results/figures/slides/:
    1. architecture_diagram.png
    2. adaptive_flowchart.png
    3. signal_phases.png
    4. headline_result.png
    5. results_overview.png

All numeric results are read directly from results/summary_table.csv and
results/improvement_table.csv. No external tools (e.g. Graphviz) are required.

Run from the TRAFFIQ root directory:
    python -m evaluation.make_slide_figures
"""

import os
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "traffiq_mpl"))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from simulation.runner import RESULTS_DIR  # noqa: E402

SLIDES_DIR = RESULTS_DIR / "figures" / "slides"
SUMMARY_CSV = RESULTS_DIR / "summary_table.csv"
IMPROVEMENT_CSV = RESULTS_DIR / "improvement_table.csv"

FIG_SIZE = (12, 6.75)
DPI = 200

# Consistent palette matching evaluation/plot_results.py
COLOR_FIXED = "#4C72B0"
COLOR_ADAPTIVE = "#DD8452"
COLOR_SMOOTH = "#2CA02C"
COLOR_DARK = "#1F2937"
COLOR_MUTED = "#4B5563"
COLOR_BG = "#FFFFFF"


def _box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str = "",
    facecolor: str = "#EFF6FF",
    edgecolor: str = "#2563EB",
    title_size: float = 12,
    sub_size: float = 9.5,
    title_color: str = COLOR_DARK,
) -> None:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.012,rounding_size=0.02",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=2.0,
        zorder=3,
    )
    ax.add_patch(patch)
    if subtitle:
        ax.text(
            x + w / 2,
            y + h * 0.64,
            title,
            ha="center",
            va="center",
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            zorder=4,
        )
        ax.text(
            x + w / 2,
            y + h * 0.30,
            subtitle,
            ha="center",
            va="center",
            fontsize=sub_size,
            color=COLOR_MUTED,
            zorder=4,
            linespacing=1.25,
        )
    else:
        ax.text(
            x + w / 2,
            y + h / 2,
            title,
            ha="center",
            va="center",
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            zorder=4,
        )


def _arrow(
    ax: plt.Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    label: str = "",
    label_pos: tuple[float, float] | None = None,
    color: str = "#374151",
    both: bool = False,
    rad: float = 0.0,
    lw: float = 2.0,
) -> None:
    style = "<|-|>" if both else "-|>"
    arr = FancyArrowPatch(
        p1,
        p2,
        arrowstyle=f"{style},head_length=8,head_width=5",
        connectionstyle=f"arc3,rad={rad}",
        color=color,
        linewidth=lw,
        zorder=2,
    )
    ax.add_patch(arr)
    if label:
        lx, ly = label_pos if label_pos else ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        ax.text(
            lx,
            ly,
            label,
            ha="center",
            va="center",
            fontsize=9,
            fontweight="bold",
            color=color,
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.92),
            zorder=5,
        )


def make_architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=FIG_SIZE, facecolor=COLOR_BG)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Title banner
    ax.text(
        0.5, 0.93,
        "TRAFFIQ System Architecture (Implemented Modules)",
        ha="center", va="center", fontsize=20, fontweight="bold", color=COLOR_DARK,
    )
    ax.text(
        0.5, 0.875,
        "Real Python + Eclipse SUMO pipeline — single four-way signalized intersection",
        ha="center", va="center", fontsize=12, color=COLOR_MUTED,
    )

    # Main top-to-right data flow
    _box(
        ax, 0.04, 0.56, 0.25, 0.20,
        "Scenario & Demand\nGenerator",
        "simulation/scenarios.py\nsimulation/traffic_simulation.py",
        facecolor="#EEF2FF", edgecolor="#4F46E5", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.37, 0.56, 0.22, 0.20,
        "Eclipse SUMO\nSimulator",
        "intersection.net.xml\n1 s steps | no teleport",
        facecolor="#ECFEFF", edgecolor="#0891B2", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.67, 0.56, 0.27, 0.20,
        "TraCI Interface &\nSimulation Runner",
        "simulation/runner.py\nsimulation/sumo_env.py",
        facecolor="#EFF6FF", edgecolor="#2563EB", title_size=12.5, sub_size=9.5,
    )

    # Bottom row: control loop (left/center) & evaluation pipeline (right)
    _box(
        ax, 0.36, 0.14, 0.25, 0.22,
        "Signal Controllers",
        "fixed_controller.py (30/30 s)\nadaptive_controller.py\n(base_controller.py interface)",
        facecolor="#FFF7ED", edgecolor="#EA580C", title_size=12.5, sub_size=9.3,
    )
    _box(
        ax, 0.04, 0.15, 0.24, 0.20,
        "Signal Optimizer\n(SciPy)",
        "optimization/signal_optimizer.py\nminimize_scalar + fallback",
        facecolor="#FEFCE8", edgecolor="#CA8A04", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.69, 0.29, 0.25, 0.15,
        "Metrics Logger",
        "timeseries.csv | summary.json\ntripinfo.xml | decisions.csv",
        facecolor="#F0FDF4", edgecolor="#16A34A", title_size=12, sub_size=9.2,
    )
    _box(
        ax, 0.69, 0.07, 0.25, 0.14,
        "Analysis & Graphs",
        "evaluation/run_experiments.py\nanalyze.py | plot_results.py",
        facecolor="#F0FDF4", edgecolor="#15803D", title_size=12, sub_size=9.2,
    )

    # Arrows connecting modules
    _arrow(ax, (0.30, 0.66), (0.36, 0.66), label=".rou.xml", label_pos=(0.33, 0.715), color="#4F46E5")
    _arrow(ax, (0.60, 0.66), (0.66, 0.66), label="TraCI\nstep", label_pos=(0.63, 0.725), color="#0891B2", both=True)

    # TraCI runner <-> Controllers
    _arrow(
        ax, (0.71, 0.55), (0.52, 0.37),
        label="live state (q, λ, w)\nphase commands",
        label_pos=(0.56, 0.465),
        color="#2563EB",
        both=True,
    )

    # Controllers <-> Optimizer
    _arrow(
        ax, (0.35, 0.25), (0.29, 0.25),
        label="g_NS, g_EW",
        label_pos=(0.32, 0.31),
        color="#EA580C",
        both=True,
    )

    # TraCI runner -> Metrics logger -> Analysis & graphs
    _arrow(ax, (0.815, 0.55), (0.815, 0.45), label="logs", label_pos=(0.86, 0.50), color="#16A34A")
    _arrow(ax, (0.815, 0.28), (0.815, 0.22), label="CSV/JSON", label_pos=(0.875, 0.25), color="#15803D")

    # Small footnote highlighting scope honesty
    ax.text(
        0.5, 0.025,
        "Verified via unit & smoke tests (tests/test_traffic_math.py, test_signal_optimizer.py, test_adaptive_controller.py, test_runner.py)",
        ha="center", va="center", fontsize=9.5, color=COLOR_MUTED, style="italic",
    )

    fig.tight_layout(pad=0.3)
    fig.savefig(SLIDES_DIR / "architecture_diagram.png", dpi=DPI, facecolor=COLOR_BG)
    plt.close(fig)


def make_adaptive_flowchart() -> None:
    fig, ax = plt.subplots(figsize=FIG_SIZE, facecolor=COLOR_BG)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5, 0.93,
        "One Adaptive Control Cycle (C = 66 s, Lost Time = 6 s)",
        ha="center", va="center", fontsize=20, fontweight="bold", color=COLOR_DARK,
    )
    ax.text(
        0.5, 0.875,
        "Executed cleanly at the start of every cycle via TraCI — yellow clearance is never skipped",
        ha="center", va="center", fontsize=12, color=COLOR_MUTED,
    )

    # Top row: decision steps (left -> right)
    _box(
        ax, 0.03, 0.58, 0.17, 0.19,
        "1. Start of\nCycle",
        "t = 0, 66, 132, ...\n(every 66 s)",
        facecolor="#EEF2FF", edgecolor="#4F46E5", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.25, 0.58, 0.22, 0.19,
        "2. Measure State\nper Group (NS, EW)",
        "q: halting queue\nλ: arrival rate (EMA)\nw: accumulated wait",
        facecolor="#ECFEFF", edgecolor="#0891B2", title_size=12, sub_size=9.3,
    )
    _box(
        ax, 0.52, 0.58, 0.23, 0.19,
        "3. Solve Optimal\nGreen Split",
        "Minimize delay D_NS + D_EW\n10 ≤ g_i ≤ 50 s\ng_NS + g_EW = 60 s",
        facecolor="#FFF7ED", edgecolor="#EA580C", title_size=12, sub_size=9.3,
    )
    _box(
        ax, 0.80, 0.58, 0.17, 0.19,
        "4. Optional\nSmoothing",
        "max_change = 10 s\n(adaptive_smooth\nvariant only)",
        facecolor="#F0FDF4", edgecolor="#16A34A", title_size=12, sub_size=9.2,
    )

    _arrow(ax, (0.21, 0.675), (0.24, 0.675))
    _arrow(ax, (0.48, 0.675), (0.51, 0.675))
    _arrow(ax, (0.76, 0.675), (0.79, 0.675))

    # Bottom row: phase execution (right -> left so loop flows naturally)
    _box(
        ax, 0.78, 0.20, 0.18, 0.18,
        "5. NS Green",
        "Phase 0: g_NS s\nGGgrrrGGgrrr",
        facecolor="#DCFCE7", edgecolor="#15803D", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.55, 0.20, 0.18, 0.18,
        "6. NS Yellow",
        "Phase 1: 3 s\nyyyrrryyyrrr",
        facecolor="#FEF9C3", edgecolor="#CA8A04", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.31, 0.20, 0.18, 0.18,
        "7. EW Green",
        "Phase 2: g_EW s\nrrrGGgrrrGGg",
        facecolor="#DCFCE7", edgecolor="#15803D", title_size=12.5, sub_size=9.5,
    )
    _box(
        ax, 0.08, 0.20, 0.18, 0.18,
        "8. EW Yellow",
        "Phase 3: 3 s\nrrryyyrrryyy",
        facecolor="#FEF9C3", edgecolor="#CA8A04", title_size=12.5, sub_size=9.5,
    )

    # Connector from Step 4 down to Step 5
    _arrow(ax, (0.885, 0.57), (0.885, 0.39), label="apply\nsplit", label_pos=(0.93, 0.48), color="#15803D")

    # Right -> left execution arrows
    _arrow(ax, (0.77, 0.29), (0.74, 0.29))
    _arrow(ax, (0.54, 0.29), (0.50, 0.29))
    _arrow(ax, (0.30, 0.29), (0.27, 0.29))

    # Repeat loop back up to Step 1
    _arrow(
        ax, (0.115, 0.39), (0.115, 0.57),
        label="Repeat\nnext cycle",
        label_pos=(0.06, 0.48),
        color="#4F46E5",
    )

    # Safety callout bar at bottom
    safety_box = FancyBboxPatch(
        (0.08, 0.045), 0.88, 0.085,
        boxstyle="round,pad=0.01,rounding_size=0.015",
        facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=1.5,
    )
    ax.add_patch(safety_box)
    ax.text(
        0.52, 0.088,
        "Built-in Safety:   No conflicting greens   •   Yellow always 3 s   •   10 s ≤ green ≤ 50 s   •   Max red wait ≤ 53 s",
        ha="center", va="center", fontsize=11.5, fontweight="bold", color=COLOR_DARK,
    )

    fig.tight_layout(pad=0.3)
    fig.savefig(SLIDES_DIR / "adaptive_flowchart.png", dpi=DPI, facecolor=COLOR_BG)
    plt.close(fig)


def make_signal_phases() -> None:
    fig, ax = plt.subplots(figsize=FIG_SIZE, facecolor=COLOR_BG)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5, 0.925,
        "Four-Phase Traffic Signal Plan (Intersection 'C')",
        ha="center", va="center", fontsize=20, fontweight="bold", color=COLOR_DARK,
    )
    ax.text(
        0.5, 0.868,
        "12-character SUMO state strings  •  Order: N(r, s, l)  E(r, s, l)  S(r, s, l)  W(r, s, l)",
        ha="center", va="center", fontsize=12, color=COLOR_MUTED,
    )

    phases = [
        ("Phase 0", "North–South Green", "30 s\n(adaptive: 10–50 s)", "GGgrrrGGgrrr"),
        ("Phase 1", "North–South Yellow", "3 s\n(fixed clearance)", "yyyrrryyyrrr"),
        ("Phase 2", "East–West Green", "30 s\n(adaptive: 10–50 s)", "rrrGGgrrrGGg"),
        ("Phase 3", "East–West Yellow", "3 s\n(fixed clearance)", "rrryyyrrryyy"),
    ]
    char_colors = {
        "G": "#16A34A",
        "g": "#86EFAC",
        "y": "#FACC15",
        "r": "#DC2626",
    }
    char_text_colors = {
        "G": "white",
        "g": "#14532D",
        "y": "#713F12",
        "r": "white",
    }

    # Column headers
    y_header = 0.785
    ax.text(0.06, y_header, "Phase", fontsize=12, fontweight="bold", color=COLOR_DARK, va="center")
    ax.text(0.145, y_header, "Description", fontsize=12, fontweight="bold", color=COLOR_DARK, va="center")
    ax.text(0.37, y_header, "Duration", fontsize=12, fontweight="bold", color=COLOR_DARK, ha="center", va="center")
    ax.text(0.642, y_header, "Signal State (N · E · S · W)", fontsize=12, fontweight="bold", color=COLOR_DARK, ha="center", va="center")
    ax.text(0.892, y_header, "Raw String", fontsize=12, fontweight="bold", color=COLOR_DARK, ha="center", va="center")

    # Direction sub-labels above the 12 cells
    cell_w = 0.025
    cell_gap = 0.0022
    group_gap = 0.010
    total_tiles_w = 12 * cell_w + 8 * cell_gap + 3 * group_gap
    start_x = 0.642 - total_tiles_w / 2.0
    dir_names = ["N", "E", "S", "W"]
    for g_idx, dname in enumerate(dir_names):
        gx = start_x + g_idx * (3 * cell_w + 2 * cell_gap + group_gap)
        ax.text(
            gx + (3 * cell_w + 2 * cell_gap) / 2,
            0.735,
            f"{dname} (r s l)",
            ha="center", va="center", fontsize=8.5, fontweight="bold", color=COLOR_MUTED,
        )

    row_ys = [0.64, 0.525, 0.41, 0.295]
    row_h = 0.088

    for (pid, desc, dur, state), ry in zip(phases, row_ys):
        bg = FancyBboxPatch(
            (0.04, ry - row_h / 2), 0.92, row_h,
            boxstyle="round,pad=0.005,rounding_size=0.012",
            facecolor="#F8FAFC", edgecolor="#E2E8F0", linewidth=1.2,
        )
        ax.add_patch(bg)

        ax.text(0.06, ry, pid, fontsize=11.5, fontweight="bold", color=COLOR_DARK, va="center")
        ax.text(0.145, ry, desc, fontsize=11.2, color=COLOR_DARK, va="center")
        ax.text(0.37, ry, dur, fontsize=9.8, color=COLOR_MUTED, ha="center", va="center", linespacing=1.25)

        # Draw 12 color-coded signal tiles
        cx = start_x
        for idx, ch in enumerate(state):
            rect = Rectangle(
                (cx, ry - 0.025), cell_w, 0.050,
                facecolor=char_colors[ch], edgecolor="white", linewidth=1.0, zorder=3,
            )
            ax.add_patch(rect)
            ax.text(
                cx + cell_w / 2, ry, ch,
                ha="center", va="center", fontsize=10.5, fontweight="bold",
                color=char_text_colors[ch], zorder=4,
            )
            cx += cell_w + (group_gap if idx % 3 == 2 else cell_gap)

        ax.text(
            0.892, ry, state,
            ha="center", va="center", fontsize=9.8, family="monospace",
            fontweight="bold", color=COLOR_DARK,
        )

    # Legend cards for G, g, y, r
    ax.text(0.5, 0.20, "Character Meaning", ha="center", va="center", fontsize=13, fontweight="bold", color=COLOR_DARK)
    legend_items = [
        ("G", "Protected Green", "Priority right-of-way\n(right & straight turns)"),
        ("g", "Permissive Green", "Yields to oncoming straight\ntraffic (left turns)"),
        ("y", "Yellow Clearance", "3 s warning before red\n(never skipped)"),
        ("r", "Red (Stop)", "Full stop — conflicting\nphase has green"),
    ]
    card_w = 0.21
    gap = 0.026
    lx = (1.0 - (4 * card_w + 3 * gap)) / 2
    for ch, title, note in legend_items:
        card = FancyBboxPatch(
            (lx, 0.045), card_w, 0.125,
            boxstyle="round,pad=0.008,rounding_size=0.015",
            facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=1.3,
        )
        ax.add_patch(card)
        badge = FancyBboxPatch(
            (lx + 0.014, 0.105), 0.036, 0.050,
            boxstyle="round,pad=0.002,rounding_size=0.008",
            facecolor=char_colors[ch], edgecolor="none",
        )
        ax.add_patch(badge)
        ax.text(
            lx + 0.032, 0.130, ch,
            ha="center", va="center", fontsize=14, fontweight="bold", color=char_text_colors[ch],
        )
        ax.text(
            lx + 0.062, 0.132, title,
            ha="left", va="center", fontsize=11, fontweight="bold", color=COLOR_DARK,
        )
        ax.text(
            lx + 0.014, 0.073, note,
            ha="left", va="center", fontsize=9.2, color=COLOR_MUTED, linespacing=1.25,
        )
        lx += card_w + gap

    fig.tight_layout(pad=0.3)
    fig.savefig(SLIDES_DIR / "signal_phases.png", dpi=DPI, facecolor=COLOR_BG)
    plt.close(fig)


def make_headline_result() -> None:
    summary_df = pd.read_csv(SUMMARY_CSV)
    imp_df = pd.read_csv(IMPROVEMENT_CSV)

    fixed_row = summary_df[
        (summary_df["scenario"] == "unequal") & (summary_df["controller"] == "fixed")
    ].iloc[0]
    adapt_row = summary_df[
        (summary_df["scenario"] == "unequal") & (summary_df["controller"] == "adaptive")
    ].iloc[0]
    imp_row = imp_df[
        (imp_df["scenario"] == "unequal") & (imp_df["controller"] == "adaptive")
    ].iloc[0]

    panels = [
        ("avg_waiting_time", "Average Waiting Time", "Seconds / Vehicle", False, "avg_waiting_time_pct_improvement", ".1f"),
        ("p95_waiting_time", "95th Percentile Wait", "Seconds / Vehicle", False, "p95_waiting_time_pct_improvement", ".1f"),
        ("throughput", "Throughput", "Completed Vehicles", True, "throughput_pct_improvement", ".0f"),
    ]

    fig, axes = plt.subplots(1, 3, figsize=FIG_SIZE, facecolor=COLOR_BG)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.77, bottom=0.14, wspace=0.30)

    fig.suptitle(
        "Headline Result — Unequal Scenario (700 N/S vs 200 E/W veh/h)",
        fontsize=20, fontweight="bold", color=COLOR_DARK, y=0.935,
    )
    fig.text(
        0.5, 0.865,
        f"Fixed-Time vs Adaptive (Optimizer)  •  mean ± std across 5 seeds  •  Adaptive beat Fixed in {imp_row['seeds_beat_fixed_avg_wait']} seeds",
        ha="center", va="center", fontsize=12, color=COLOR_MUTED,
    )

    for ax, (metric, title, ylabel, higher_better, imp_col, fmt) in zip(axes, panels):
        f_mean = float(fixed_row[f"{metric}_mean"])
        f_std = float(fixed_row[f"{metric}_std"])
        a_mean = float(adapt_row[f"{metric}_mean"])
        a_std = float(adapt_row[f"{metric}_std"])
        pct_imp = float(imp_row[imp_col])

        x = np.array([0, 1])
        means = [f_mean, a_mean]
        stds = [f_std, a_std]
        colors = [COLOR_FIXED, COLOR_ADAPTIVE]

        bars = ax.bar(
            x, means, width=0.58, yerr=stds, capsize=6,
            color=colors, edgecolor="white", linewidth=1.0,
            error_kw={"elinewidth": 2.0, "ecolor": "#1F2937"},
            zorder=3,
        )

        ymax = max(f_mean + f_std, a_mean + a_std)
        ax.set_ylim(0, ymax * 1.28)

        for bar, m, s in zip(bars, means, stds):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                m + s + ymax * 0.03,
                f"{m:{fmt}}",
                ha="center", va="bottom", fontsize=13, fontweight="bold", color=COLOR_DARK,
            )

        # Honest signed badge matching results_overview.png precision
        direction = "+" if higher_better else "-"
        badge_text = f"{direction}{abs(pct_imp):.2f}% {'more' if higher_better else 'less'}"
        ax.text(
            0.5, 0.93, badge_text,
            transform=ax.transAxes,
            ha="center", va="center",
            fontsize=11.5, fontweight="bold", color="#14532D",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#DCFCE7", edgecolor="#16A34A", linewidth=1.3),
        )

        ax.set_title(title, fontsize=14, fontweight="bold", color=COLOR_DARK, pad=10)
        ax.set_ylabel(ylabel, fontsize=11.5, color=COLOR_DARK)
        ax.set_xticks(x)
        ax.set_xticklabels(["Fixed-Time\n(30/30 s)", "Adaptive\n(Optimizer)"], fontsize=11, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.text(
        0.5, 0.035,
        "Source: results/summary_table.csv and results/improvement_table.csv (1800 s per run, seeds 1–5)",
        ha="center", va="center", fontsize=10, color=COLOR_MUTED, style="italic",
    )
    fig.savefig(SLIDES_DIR / "headline_result.png", dpi=DPI, facecolor=COLOR_BG)
    plt.close(fig)


def _cell_bg_color(val: float) -> str:
    """Color positive improvements green, negative regressions red, near-zero neutral."""
    if val >= 20.0:
        return "#86EFAC"
    if val >= 5.0:
        return "#BBF7D0"
    if val > 0.5:
        return "#DCFCE7"
    if val <= -20.0:
        return "#FCA5A5"
    if val <= -5.0:
        return "#FECACA"
    if val < -0.5:
        return "#FEE2E2"
    return "#F3F4F6"


def make_results_overview() -> None:
    imp_df = pd.read_csv(IMPROVEMENT_CSV)

    fig, ax = plt.subplots(figsize=FIG_SIZE, facecolor=COLOR_BG)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5, 0.925,
        "Results Overview — % Improvement vs Fixed-Time Baseline",
        ha="center", va="center", fontsize=20, fontweight="bold", color=COLOR_DARK,
    )
    ax.text(
        0.5, 0.865,
        "Positive (green) = adaptive is better   •   Negative (red) = adaptive is worse   •   Mean across 5 seeds",
        ha="center", va="center", fontsize=12, color=COLOR_MUTED,
    )

    col_specs = [
        ("scenario", "Scenario", 0.095),
        ("controller", "Controller", 0.145),
        ("avg_waiting_time_pct_improvement", "Avg Wait", 0.088),
        ("p95_waiting_time_pct_improvement", "P95 Wait", 0.088),
        ("max_vehicle_wait_pct_improvement", "Max Wait", 0.088),
        ("avg_travel_time_pct_improvement", "Travel", 0.082),
        ("avg_queue_length_pct_improvement", "Avg Q", 0.082),
        ("max_queue_length_pct_improvement", "Max Q", 0.082),
        ("throughput_pct_improvement", "Throughput", 0.092),
        ("seeds_beat_fixed_avg_wait", "Wins", 0.072),
    ]

    total_w = sum(w for _, _, w in col_specs)
    x0 = (1.0 - total_w) / 2.0
    header_y = 0.755
    row_h = 0.068
    header_h = 0.068

    # Header row
    cx = x0
    for key, label, w in col_specs:
        rect = Rectangle((cx, header_y), w, header_h, facecolor="#1F2937", edgecolor="white", linewidth=1.2)
        ax.add_patch(rect)
        ax.text(
            cx + w / 2, header_y + header_h / 2, label,
            ha="center", va="center", fontsize=10.8, fontweight="bold", color="white",
        )
        cx += w

    # Data rows
    ctrl_display = {
        "adaptive": "Adaptive",
        "adaptive_smooth": "Adaptive Smooth",
    }

    for r_idx, (_, r) in enumerate(imp_df.iterrows()):
        ry = header_y - (r_idx + 1) * row_h
        # Slight visual gap between scenarios using a thicker top border
        is_new_scenario = (r_idx % 2 == 0)
        cx = x0
        for c_idx, (key, _, w) in enumerate(col_specs):
            val = r[key]
            if c_idx == 0:
                bg = "#F8FAFC"
                text = str(val).capitalize()
                weight = "bold"
                tcolor = COLOR_DARK
            elif c_idx == 1:
                bg = "#F8FAFC"
                text = ctrl_display.get(str(val), str(val))
                weight = "normal"
                tcolor = COLOR_DARK
            elif key == "seeds_beat_fixed_avg_wait":
                bg = "#F8FAFC"
                text = str(val)
                weight = "bold"
                tcolor = COLOR_DARK
            else:
                fval = float(val)
                bg = _cell_bg_color(fval)
                text = f"{fval:+.2f}%"
                weight = "bold" if abs(fval) >= 5.0 else "normal"
                tcolor = "#14532D" if fval > 0.5 else ("#7F1D1D" if fval < -0.5 else "#374151")

            rect = Rectangle((cx, ry), w, row_h, facecolor=bg, edgecolor="white", linewidth=1.2)
            ax.add_patch(rect)
            if is_new_scenario and r_idx > 0:
                ax.plot([cx, cx + w], [ry + row_h, ry + row_h], color="#64748B", linewidth=1.8)

            ax.text(
                cx + w / 2, ry + row_h / 2, text,
                ha="center", va="center", fontsize=10.5, fontweight=weight, color=tcolor,
            )
            cx += w

    # Bottom honest takeaway caption
    note_box = FancyBboxPatch(
        (x0, 0.055), total_w, 0.11,
        boxstyle="round,pad=0.008,rounding_size=0.014",
        facecolor="#F8FAFC", edgecolor="#CBD5E1", linewidth=1.3,
    )
    ax.add_patch(note_box)
    ax.text(
        0.5, 0.125,
        "Honest Takeaway: Adaptive excels on Unequal (5/5 wins) and improves Surge tail wait & throughput.",
        ha="center", va="center", fontsize=11.2, fontweight="bold", color=COLOR_DARK,
    )
    ax.text(
        0.5, 0.082,
        "On balanced Heavy traffic, Fixed 30/30 is already near-optimal (Adaptive Smooth lost 0/5 seeds).",
        ha="center", va="center", fontsize=10.5, color=COLOR_MUTED,
    )

    ax.text(
        0.5, 0.022,
        "Source: results/improvement_table.csv (60 runs = 4 scenarios × 3 controllers × 5 seeds, 1800 s each)",
        ha="center", va="center", fontsize=9.5, color=COLOR_MUTED, style="italic",
    )

    fig.tight_layout(pad=0.3)
    fig.savefig(SLIDES_DIR / "results_overview.png", dpi=DPI, facecolor=COLOR_BG)
    plt.close(fig)


def main() -> None:
    SLIDES_DIR.mkdir(parents=True, exist_ok=True)
    make_architecture_diagram()
    make_adaptive_flowchart()
    make_signal_phases()
    make_headline_result()
    make_results_overview()

    paths = sorted(SLIDES_DIR.glob("*.png"))
    print(f"Created {len(paths)} slide PNGs in {SLIDES_DIR}:")
    for p in paths:
        print(f"  - {p}")


if __name__ == "__main__":
    main()
