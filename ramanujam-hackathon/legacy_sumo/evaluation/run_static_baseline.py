"""Run the static asymmetric baseline FixedTimeController(green_ns=50, green_ew=10, yellow=3)
on 'unequal' (and 'surge' if each 'unequal' run finishes under 40 s), seeds 1-5,
and compare against cached fixed 30/30 and original adaptive from results/experiments/.

Writes ALL outputs strictly under results/static_baseline/.

Run from the TRAFFIQ root directory:
    python -m evaluation.run_static_baseline
"""

from pathlib import Path
from typing import Any, Dict, List
import json
import time

import pandas as pd

from algorithms.fixed_controller import FixedTimeController
from simulation.runner import RESULTS_DIR, VEHICLES_DIR, run_simulation
from simulation.scenarios import SCENARIOS

EXISTING_EXPERIMENTS_DIR = RESULTS_DIR / "experiments"
SHARED_ROUTES_DIR = VEHICLES_DIR / "experiments"
OUT_DIR = RESULTS_DIR / "static_baseline"

SEEDS = [1, 2, 3, 4, 5]
FAST_THRESHOLD_S = 40.0

METRICS = {
    "avg_waiting_time": False,
    "p95_waiting_time": False,
    "max_vehicle_wait": False,
    "avg_travel_time": False,
    "avg_queue_length": False,
    "max_queue_length": False,
    "throughput": True,
}


def _flatten(scenario: str, controller: str, seed: int, summary: Dict[str, Any]) -> Dict[str, Any]:
    max_wait = summary.get("max_waiting_per_direction", {})
    return {
        "scenario": scenario,
        "controller": controller,
        "seed": seed,
        "duration": summary["duration"],
        "avg_waiting_time": summary["avg_waiting_time"],
        "p95_waiting_time": summary["p95_waiting_time"],
        "max_vehicle_wait": summary["max_vehicle_wait"],
        "avg_travel_time": summary["avg_travel_time"],
        "avg_queue_length": summary["avg_queue_length"],
        "max_queue_length": summary["max_queue_length"],
        "throughput": summary["throughput"],
        "vehicles_still_in_network_at_end": summary["vehicles_still_in_network_at_end"],
        "max_wait_N": max_wait.get("N", 0.0),
        "max_wait_S": max_wait.get("S", 0.0),
        "max_wait_E": max_wait.get("E", 0.0),
        "max_wait_W": max_wait.get("W", 0.0),
        "tag": summary["tag"],
    }


def _run_scenario(scenario: str, rows: List[Dict[str, Any]]) -> float:
    """Run FixedTimeController(50, 10, 3) for seeds 1-5; return max run time (s)."""
    spec = SCENARIOS[scenario]
    rates = spec["rates"]
    duration = int(spec["duration"])
    max_elapsed = 0.0

    for seed in SEEDS:
        shared_route_file = SHARED_ROUTES_DIR / f"{scenario}_seed{seed}.rou.xml"
        tag = f"{scenario}_fixed_50_10_seed{seed}"
        summary_path = OUT_DIR / f"{tag}_summary.json"

        if summary_path.is_file():
            with summary_path.open("r", encoding="utf-8") as fh:
                summary = json.load(fh)
            print(
                f"SKIP {tag} (cached | avg_wait={summary['avg_waiting_time']:.2f}s, thr={summary['throughput']})",
                flush=True,
            )
        else:
            t0 = time.perf_counter()
            controller = FixedTimeController(green_ns=50, green_ew=10, yellow=3)
            summary = run_simulation(
                controller=controller,
                rates=rates,
                duration=duration,
                seed=seed,
                gui=False,
                tag=tag,
                route_file=shared_route_file,
                results_dir=OUT_DIR,
            )
            elapsed = time.perf_counter() - t0
            max_elapsed = max(max_elapsed, elapsed)
            print(
                f"DONE {tag} in {elapsed:.1f}s "
                f"(avg_wait={summary['avg_waiting_time']:.2f}s, "
                f"avg_q={summary['avg_queue_length']:.2f}, thr={summary['throughput']})",
                flush=True,
            )

        rows.append(_flatten(scenario, "fixed_50_10", seed, summary))

    return max_elapsed


def _build_improvement_table(df: pd.DataFrame, scenarios: List[str], baseline: str) -> pd.DataFrame:
    out_rows = []
    for scenario in scenarios:
        base_sub = df[(df["scenario"] == scenario) & (df["controller"] == baseline)].set_index("seed")
        ctrl_sub = df[(df["scenario"] == scenario) & (df["controller"] == "fixed_50_10")].set_index("seed")
        row: Dict[str, Any] = {"scenario": scenario, "controller": "fixed_50_10", "baseline": baseline}
        for metric, higher_is_better in METRICS.items():
            b_mean = float(base_sub[metric].mean())
            c_mean = float(ctrl_sub[metric].mean())
            if b_mean == 0:
                pct = 0.0
            elif higher_is_better:
                pct = ((c_mean - b_mean) / b_mean) * 100.0
            else:
                pct = ((b_mean - c_mean) / b_mean) * 100.0
            row[f"{metric}_pct_improvement"] = round(pct, 2)
        common = base_sub.index.intersection(ctrl_sub.index)
        wins = int((ctrl_sub.loc[common, "avg_waiting_time"] < base_sub.loc[common, "avg_waiting_time"]).sum())
        row["seeds_beat_baseline_avg_wait"] = f"{wins}/{len(common)}"
        out_rows.append(row)
    return pd.DataFrame(out_rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    t_start = time.perf_counter()

    print(f"Running static baseline FixedTimeController(50, 10, 3) on 'unequal' -> {OUT_DIR}\n")
    max_unequal_s = _run_scenario("unequal", rows)
    scenarios_run = ["unequal"]

    if max_unequal_s < FAST_THRESHOLD_S:
        print(f"\nEach 'unequal' run took <= {max_unequal_s:.1f}s (< {FAST_THRESHOLD_S:.0f}s); running 'surge' too.\n")
        _run_scenario("surge", rows)
        scenarios_run.append("surge")
    else:
        print(f"\nSkipping 'surge' (max unequal run was {max_unequal_s:.1f}s >= {FAST_THRESHOLD_S:.0f}s).")

    # Load cached fixed 30/30 and original adaptive summaries for the same scenarios.
    for scenario in scenarios_run:
        for seed in SEEDS:
            for ctrl in ("fixed", "adaptive"):
                tag = f"{scenario}_{ctrl}_seed{seed}"
                with (EXISTING_EXPERIMENTS_DIR / f"{tag}_summary.json").open("r", encoding="utf-8") as fh:
                    summary = json.load(fh)
                rows.append(_flatten(scenario, ctrl, seed, summary))

    df = pd.DataFrame(rows).sort_values(["scenario", "controller", "seed"]).reset_index(drop=True)
    df.to_csv(OUT_DIR / "all_runs.csv", index=False)

    summary_rows = []
    for scenario in scenarios_run:
        for ctrl in ("fixed", "fixed_50_10", "adaptive"):
            sub = df[(df["scenario"] == scenario) & (df["controller"] == ctrl)]
            srow: Dict[str, Any] = {"scenario": scenario, "controller": ctrl, "n_seeds": len(sub)}
            for metric in METRICS:
                srow[f"{metric}_mean"] = round(float(sub[metric].mean()), 3)
                srow[f"{metric}_std"] = round(float(sub[metric].std(ddof=1)) if len(sub) > 1 else 0.0, 3)
            summary_rows.append(srow)

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(OUT_DIR / "summary_table.csv", index=False)

    imp_vs_fixed = _build_improvement_table(df, scenarios_run, "fixed")
    imp_vs_fixed.to_csv(OUT_DIR / "improvement_vs_fixed_30_30.csv", index=False)

    imp_vs_adapt = _build_improvement_table(df, scenarios_run, "adaptive")
    imp_vs_adapt.to_csv(OUT_DIR / "improvement_vs_original_adaptive.csv", index=False)

    print("\n=== Static Baseline Summary Table (mean +/- std, 5 seeds) ===")
    for _, r in summary_df.iterrows():
        print(
            f"{r['scenario']:<8} {r['controller']:<12} "
            f"Wait={r['avg_waiting_time_mean']:5.2f}+/-{r['avg_waiting_time_std']:<5.2f} "
            f"P95={r['p95_waiting_time_mean']:6.2f} "
            f"Trv={r['avg_travel_time_mean']:6.2f} "
            f"AvgQ={r['avg_queue_length_mean']:5.2f} "
            f"MaxQ={r['max_queue_length_mean']:4.1f} "
            f"Thr={r['throughput_mean']:5.1f}"
        )

    print("\n=== % Improvement of fixed_50_10 vs fixed 30/30 (positive = better) ===")
    print(imp_vs_fixed.to_string(index=False))

    print("\n=== % Improvement of fixed_50_10 vs original adaptive (positive = better) ===")
    print(imp_vs_adapt.to_string(index=False))

    elapsed_total = time.perf_counter() - t_start
    print(f"\nElapsed: {elapsed_total:.1f}s ({elapsed_total / 60.0:.2f} min)")
    print(f"Saved outputs to: {OUT_DIR}")


if __name__ == "__main__":
    main()
