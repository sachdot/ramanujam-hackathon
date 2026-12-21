r"""Run seeds 6-10 for fixed and adaptive controllers across the 4 main scenarios
(40 runs total), resumable, outputting strictly to results/seeds_6_10/.

Uses the same columns as results/all_runs.csv. Reuses nothing from cached runs
for these seeds.

Run from the TRAFFIQ root directory:
    .\.venv\Scripts\python.exe -m evaluation.run_more_seeds
"""

from pathlib import Path
from typing import Any, Dict, List
import csv
import json
import time

from algorithms.adaptive_controller import AdaptiveController
from algorithms.fixed_controller import FixedTimeController
from simulation.runner import RESULTS_DIR, VEHICLES_DIR, run_simulation
from simulation.scenarios import SCENARIOS
from simulation.traffic_simulation import generate_routes

OUT_DIR = RESULTS_DIR / "seeds_6_10"
SHARED_ROUTES_DIR = VEHICLES_DIR / "seeds_6_10"
ALL_RUNS_CSV = OUT_DIR / "all_runs.csv"

MAIN_SCENARIOS = ["normal", "heavy", "unequal", "surge"]
CONTROLLER_NAMES = ["fixed", "adaptive"]
SEEDS = [6, 7, 8, 9, 10]

ALL_RUNS_COLUMNS = [
    "scenario",
    "controller",
    "seed",
    "duration",
    "avg_waiting_time",
    "p95_waiting_time",
    "max_vehicle_wait",
    "avg_travel_time",
    "avg_queue_length",
    "max_queue_length",
    "throughput",
    "vehicles_still_in_network_at_end",
    "max_wait_N",
    "max_wait_S",
    "max_wait_E",
    "max_wait_W",
    "tag",
]


def _make_controller(name: str):
    if name == "fixed":
        return FixedTimeController(green_ns=30, green_ew=30, yellow=3)
    if name == "adaptive":
        return AdaptiveController(
            method="optimizer", C=66, g_min=10, g_max=50, yellow=3, max_change=None
        )
    raise ValueError(f"Unknown controller '{name}'.")


def _summary_to_row(
    scenario: str, controller: str, seed: int, summary: Dict[str, Any]
) -> Dict[str, Any]:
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


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SHARED_ROUTES_DIR.mkdir(parents=True, exist_ok=True)

    total_runs = len(MAIN_SCENARIOS) * len(CONTROLLER_NAMES) * len(SEEDS)
    rows: List[Dict[str, Any]] = []
    run_idx = 0
    suite_start = time.perf_counter()

    print(
        f"Running seeds 6-10: {len(MAIN_SCENARIOS)} scenarios x "
        f"{len(CONTROLLER_NAMES)} controllers x {len(SEEDS)} seeds = {total_runs} runs -> {OUT_DIR}\n"
    )

    for scenario in MAIN_SCENARIOS:
        spec = SCENARIOS[scenario]
        rates = spec["rates"]
        duration = int(spec["duration"])

        for seed in SEEDS:
            shared_route_file = SHARED_ROUTES_DIR / f"{scenario}_seed{seed}.rou.xml"
            if not shared_route_file.is_file():
                generate_routes(
                    rates=rates,
                    duration=duration,
                    seed=seed,
                    output_file=shared_route_file,
                )

            for ctrl_name in CONTROLLER_NAMES:
                run_idx += 1
                tag = f"{scenario}_{ctrl_name}_seed{seed}"
                summary_path = OUT_DIR / f"{tag}_summary.json"

                if summary_path.is_file():
                    with summary_path.open("r", encoding="utf-8") as fh:
                        summary = json.load(fh)
                    print(
                        f"[{run_idx:2d}/{total_runs}] SKIP {tag} "
                        f"(cached | avg_wait={summary['avg_waiting_time']:.2f}s, thr={summary['throughput']})",
                        flush=True,
                    )
                else:
                    t0 = time.perf_counter()
                    controller = _make_controller(ctrl_name)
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
                    print(
                        f"[{run_idx:2d}/{total_runs}] DONE {tag} in {elapsed:.1f}s "
                        f"(avg_wait={summary['avg_waiting_time']:.2f}s, "
                        f"avg_q={summary['avg_queue_length']:.2f}, thr={summary['throughput']})",
                        flush=True,
                    )

                rows.append(_summary_to_row(scenario, ctrl_name, seed, summary))

    with ALL_RUNS_CSV.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=ALL_RUNS_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    total_elapsed = time.perf_counter() - suite_start
    print(f"\nSaved {len(rows)} run summaries to: {ALL_RUNS_CSV}")
    print(f"Total elapsed time: {total_elapsed:.1f}s ({total_elapsed / 60.0:.2f} min)")


if __name__ == "__main__":
    main()
