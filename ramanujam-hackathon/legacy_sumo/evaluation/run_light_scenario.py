r"""Run the additive 'light' traffic scenario (250 veh/h per direction, 1800 s,
70/15/15 turning split) for fixed and adaptive controllers across seeds 1-5.

Outputs strictly to results/light_scenario/. Also prints degree of saturation X
using evaluation/saturation_table.py's method.

Run from the TRAFFIQ root directory:
    .\.venv\Scripts\python.exe -m evaluation.run_light_scenario
"""

from pathlib import Path
from typing import Any, Dict, List
import csv
import json
import time

import pandas as pd

from algorithms.adaptive_controller import AdaptiveController
from algorithms.fixed_controller import FixedTimeController
from evaluation.saturation_table import compute_degree_of_saturation
from simulation.runner import RESULTS_DIR, VEHICLES_DIR, run_simulation
from simulation.scenarios import SCENARIOS
from simulation.traffic_simulation import generate_routes

OUT_DIR = RESULTS_DIR / "light_scenario"
SHARED_ROUTES_DIR = VEHICLES_DIR / "light_scenario"
ALL_RUNS_CSV = OUT_DIR / "all_runs.csv"
SUMMARY_CSV = OUT_DIR / "summary_table.csv"

SEEDS = [1, 2, 3, 4, 5]
CONTROLLERS = ["fixed", "adaptive"]
METRICS = {
    "avg_waiting_time": True,
    "p95_waiting_time": True,
    "max_vehicle_wait": True,
    "avg_travel_time": True,
    "avg_queue_length": True,
    "max_queue_length": True,
    "throughput": False,
}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SHARED_ROUTES_DIR.mkdir(parents=True, exist_ok=True)

    spec = SCENARIOS["light"]
    rates = spec["rates"]
    duration = int(spec["duration"])
    rows: List[Dict[str, Any]] = []
    t_start = time.perf_counter()

    for seed in SEEDS:
        shared_route = SHARED_ROUTES_DIR / f"light_seed{seed}.rou.xml"
        if not shared_route.is_file():
            generate_routes(rates=rates, duration=duration, seed=seed, output_file=shared_route)

        for ctrl_name in CONTROLLERS:
            tag = f"light_{ctrl_name}_seed{seed}"
            summary_path = OUT_DIR / f"{tag}_summary.json"
            if summary_path.is_file():
                with summary_path.open("r", encoding="utf-8") as fh:
                    summary = json.load(fh)
                print(f"SKIP {tag} (cached | avg_wait={summary['avg_waiting_time']:.2f}s)", flush=True)
            else:
                ctrl = (
                    FixedTimeController(green_ns=30, green_ew=30, yellow=3)
                    if ctrl_name == "fixed"
                    else AdaptiveController(method="optimizer", C=66, g_min=10, g_max=50, yellow=3)
                )
                t0 = time.perf_counter()
                summary = run_simulation(
                    controller=ctrl,
                    rates=rates,
                    duration=duration,
                    seed=seed,
                    gui=False,
                    tag=tag,
                    route_file=shared_route,
                    results_dir=OUT_DIR,
                )
                print(
                    f"DONE {tag} in {time.perf_counter() - t0:.1f}s "
                    f"(avg_wait={summary['avg_waiting_time']:.2f}s, thr={summary['throughput']})",
                    flush=True,
                )

            max_wait = summary.get("max_waiting_per_direction", {})
            rows.append(
                {
                    "scenario": "light",
                    "controller": ctrl_name,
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
            )

    df = pd.DataFrame(rows)
    df.to_csv(ALL_RUNS_CSV, index=False)

    summary_rows = []
    for ctrl in CONTROLLERS:
        sub = df[df["controller"] == ctrl]
        srow: Dict[str, Any] = {"scenario": "light", "controller": ctrl, "n_seeds": len(sub)}
        for m in METRICS:
            srow[f"{m}_mean"] = round(float(sub[m].mean()), 3)
            srow[f"{m}_std"] = round(float(sub[m].std(ddof=1)) if len(sub) > 1 else 0.0, 3)
        summary_rows.append(srow)
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(SUMMARY_CSV, index=False)

    # Save degree of saturation for light scenario separately.
    x_rows = compute_degree_of_saturation(scenarios=["light"])
    pd.DataFrame(x_rows).to_csv(OUT_DIR / "degree_of_saturation.csv", index=False)

    print("\n=== Light Scenario (250 veh/h each, 5 seeds) ===")
    for _, r in summary_df.iterrows():
        print(
            f"light {r['controller']:<9} Wait={r['avg_waiting_time_mean']:5.2f}+/-{r['avg_waiting_time_std']:<4.2f} "
            f"P95={r['p95_waiting_time_mean']:5.2f} Trv={r['avg_travel_time_mean']:5.2f} "
            f"AvgQ={r['avg_queue_length_mean']:4.2f} MaxQ={r['max_queue_length_mean']:4.1f} "
            f"Thr={r['throughput_mean']:5.1f}"
        )

    print("\n=== Degree of Saturation (light) ===")
    for xr in x_rows:
        print(
            f"  {xr['group']}: group_rate={xr['group_rate_veh_per_h']:.0f} veh/h | "
            f"demand/cycle={xr['demand_per_cycle_veh']:.2f} | cap@30s={xr['cap_30s_veh']:.2f} | "
            f"X@30s={xr['X_at_30s']:.3f} | X@50s={xr['X_at_50s']:.3f} | X@10s={xr['X_at_10s']:.3f}"
        )

    print(f"\nElapsed: {time.perf_counter() - t_start:.1f}s")
    print(f"Saved: {OUT_DIR}")


if __name__ == "__main__":
    main()
