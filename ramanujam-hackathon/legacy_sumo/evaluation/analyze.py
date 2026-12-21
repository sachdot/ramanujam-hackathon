"""Aggregate experiment results into summary and improvement tables.

Reads results/all_runs.csv and writes:
    - results/summary_table.csv
    - results/improvement_table.csv

Run from the TRAFFIQ root directory:
    python -m evaluation.analyze
"""

from pathlib import Path
import pandas as pd

from simulation.runner import RESULTS_DIR
from simulation.scenarios import SCENARIO_ORDER

ALL_RUNS_CSV = RESULTS_DIR / "all_runs.csv"
SUMMARY_TABLE_CSV = RESULTS_DIR / "summary_table.csv"
IMPROVEMENT_TABLE_CSV = RESULTS_DIR / "improvement_table.csv"

CONTROLLER_ORDER = ["fixed", "adaptive", "adaptive_smooth"]

# Metric name -> whether higher values are better.
METRICS = {
    "avg_waiting_time": False,
    "p95_waiting_time": False,
    "max_vehicle_wait": False,
    "avg_travel_time": False,
    "avg_queue_length": False,
    "max_queue_length": False,
    "throughput": True,
}


def compute_tables(all_runs_path: Path = ALL_RUNS_CSV) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute per-(scenario, controller) summary stats and % improvement vs fixed."""
    df = pd.read_csv(all_runs_path)

    # 1. Summary table: mean and std across seeds for every scenario and controller.
    summary_rows = []
    for scenario in SCENARIO_ORDER:
        for controller in CONTROLLER_ORDER:
            sub = df[(df["scenario"] == scenario) & (df["controller"] == controller)]
            if sub.empty:
                continue
            row = {"scenario": scenario, "controller": controller, "n_seeds": len(sub)}
            for metric in METRICS:
                row[f"{metric}_mean"] = round(float(sub[metric].mean()), 3)
                row[f"{metric}_std"] = round(float(sub[metric].std(ddof=1)) if len(sub) > 1 else 0.0, 3)
            summary_rows.append(row)

    summary_df = pd.DataFrame(summary_rows)

    # 2. Improvement table: % improvement relative to fixed (positive = better).
    improvement_rows = []
    for scenario in SCENARIO_ORDER:
        fixed_sub = df[(df["scenario"] == scenario) & (df["controller"] == "fixed")].set_index("seed")
        if fixed_sub.empty:
            continue

        for controller in ("adaptive", "adaptive_smooth"):
            ctrl_sub = df[(df["scenario"] == scenario) & (df["controller"] == controller)].set_index("seed")
            if ctrl_sub.empty:
                continue

            row = {"scenario": scenario, "controller": controller}
            for metric, higher_is_better in METRICS.items():
                fixed_mean = float(fixed_sub[metric].mean())
                ctrl_mean = float(ctrl_sub[metric].mean())
                if fixed_mean == 0:
                    pct = 0.0
                elif higher_is_better:
                    pct = ((ctrl_mean - fixed_mean) / fixed_mean) * 100.0
                else:
                    pct = ((fixed_mean - ctrl_mean) / fixed_mean) * 100.0
                row[f"{metric}_pct_improvement"] = round(pct, 2)

            # Count seeds where controller achieved strictly lower avg_waiting_time than fixed.
            common_seeds = fixed_sub.index.intersection(ctrl_sub.index)
            wins = int((ctrl_sub.loc[common_seeds, "avg_waiting_time"] < fixed_sub.loc[common_seeds, "avg_waiting_time"]).sum())
            row["seeds_beat_fixed_avg_wait"] = f"{wins}/{len(common_seeds)}"
            improvement_rows.append(row)

    improvement_df = pd.DataFrame(improvement_rows)
    return summary_df, improvement_df


def print_tables(summary_df: pd.DataFrame, improvement_df: pd.DataFrame) -> None:
    """Print readable mean ± std and % improvement tables."""
    print("\n=== Summary Table (mean +/- std across 5 seeds) ===")
    header = (
        f"{'Scenario':<9} {'Controller':<16} "
        f"{'AvgWait(s)':>14} {'P95Wait(s)':>14} {'MaxWait(s)':>14} "
        f"{'Travel(s)':>14} {'AvgQ(veh)':>13} {'MaxQ':>11} {'Throughput':>14}"
    )
    print(header)
    print("-" * len(header))
    for _, r in summary_df.iterrows():
        print(
            f"{r['scenario']:<9} {r['controller']:<16} "
            f"{r['avg_waiting_time_mean']:6.2f}+/-{r['avg_waiting_time_std']:<5.2f} "
            f"{r['p95_waiting_time_mean']:6.2f}+/-{r['p95_waiting_time_std']:<5.2f} "
            f"{r['max_vehicle_wait_mean']:6.1f}+/-{r['max_vehicle_wait_std']:<5.1f} "
            f"{r['avg_travel_time_mean']:6.2f}+/-{r['avg_travel_time_std']:<5.2f} "
            f"{r['avg_queue_length_mean']:5.2f}+/-{r['avg_queue_length_std']:<5.2f} "
            f"{r['max_queue_length_mean']:4.1f}+/-{r['max_queue_length_std']:<4.1f} "
            f"{r['throughput_mean']:6.1f}+/-{r['throughput_std']:<5.1f}"
        )

    print("\n=== % Improvement vs Fixed (positive = BETTER) ===")
    imp_header = (
        f"{'Scenario':<9} {'Controller':<16} "
        f"{'AvgWait%':>9} {'P95Wait%':>9} {'MaxWait%':>9} "
        f"{'Travel%':>8} {'AvgQ%':>7} {'MaxQ%':>7} {'Thr%':>7} {'WaitWins':>9}"
    )
    print(imp_header)
    print("-" * len(imp_header))
    for _, r in improvement_df.iterrows():
        print(
            f"{r['scenario']:<9} {r['controller']:<16} "
            f"{r['avg_waiting_time_pct_improvement']:+8.2f}% "
            f"{r['p95_waiting_time_pct_improvement']:+8.2f}% "
            f"{r['max_vehicle_wait_pct_improvement']:+8.2f}% "
            f"{r['avg_travel_time_pct_improvement']:+7.2f}% "
            f"{r['avg_queue_length_pct_improvement']:+6.2f}% "
            f"{r['max_queue_length_pct_improvement']:+6.2f}% "
            f"{r['throughput_pct_improvement']:+6.2f}% "
            f"{r['seeds_beat_fixed_avg_wait']:>9}"
        )


def main() -> None:
    summary_df, improvement_df = compute_tables(ALL_RUNS_CSV)
    summary_df.to_csv(SUMMARY_TABLE_CSV, index=False)
    improvement_df.to_csv(IMPROVEMENT_TABLE_CSV, index=False)
    print_tables(summary_df, improvement_df)
    print(f"\nSaved: {SUMMARY_TABLE_CSV}")
    print(f"Saved: {IMPROVEMENT_TABLE_CSV}")


if __name__ == "__main__":
    main()
