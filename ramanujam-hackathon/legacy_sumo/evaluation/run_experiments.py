"""Run the full TRAFFIQ benchmark suite: 4 scenarios x 3 controllers x 5 seeds = 60 runs.

Resumable: if results/experiments/<tag>_summary.json already exists, that run
is skipped and loaded from disk. Every controller uses the exact same seed and
shared route file for each (scenario, seed) pair for a fair comparison.

Run from the TRAFFIQ root directory:
    python -m evaluation.run_experiments
"""

from pathlib import Path
from typing import Any, Dict, List
import csv
import json
import time

from algorithms.adaptive_controller import AdaptiveController
from algorithms.fixed_controller import FixedTimeController
from simulation.runner import RESULTS_DIR, VEHICLES_DIR, run_simulation
from simulation.scenarios import SCENARIOS, SCENARIO_ORDER
from simulation.traffic_simulation import generate_routes

EXPERIMENTS_DIR = RESULTS_DIR / "experiments"
SHARED_ROUTES_DIR = VEHICLES_DIR / "experiments"
ALL_RUNS_CSV = RESULTS_DIR / "all_runs.csv"

CONTROLLER_NAMES = ["fixed", "adaptive", "adaptive_smooth"]
SEEDS = [1, 2, 3, 4, 5]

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
    """Instantiate a fresh controller for one simulation run."""
    if name == "fixed":
        return FixedTimeController(green_ns=30, green_ew=30, yellow=3)
    if name == "adaptive":
        return AdaptiveController(
            method="optimizer", C=66, g_min=10, g_max=50, yellow=3, max_change=None
        )
    if name == "adaptive_smooth":
        return AdaptiveController(
            method="optimizer", C=66, g_min=10, g_max=50, yellow=3, max_change=10
        )
    raise ValueError(f"Unknown controller '{name}'.")


def _summary_to_row(scenario: str, controller: str, seed: int, summary: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten a run summary JSON dict into one CSV row."""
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


def run_all_experiments() -> Path:
    """Execute (or resume) all 60 experiment runs and save results/all_runs.csv."""
    EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    SHARED_ROUTES_DIR.mkdir(parents=True, exist_ok=True)

    total_runs = len(SCENARIO_ORDER) * len(CONTROLLER_NAMES) * len(SEEDS)
    rows: List[Dict[str, Any]] = []
    run_idx = 0
    suite_start = time.perf_counter()

    print(
        f"Starting TRAFFIQ experiment suite: {len(SCENARIO_ORDER)} scenarios x "
        f"{len(CONTROLLER_NAMES)} controllers x {len(SEEDS)} seeds = {total_runs} runs\n"
    )

    for scenario in SCENARIO_ORDER:
        spec = SCENARIOS[scenario]
        rates = spec["rates"]
        duration = int(spec["duration"])

        for seed in SEEDS:
            # Generate one shared route file per (scenario, seed) so every
            # controller faces the exact same vehicle schedule and turns.
            shared_route_file = SHARED_ROUTES_DIR / f"{scenario}_seed{seed}.rou.xml"
            if not shared_route_file.exists():
                generate_routes(
                    rates=rates,
                    duration=duration,
                    seed=seed,
                    output_file=shared_route_file,
                )

            for ctrl_name in CONTROLLER_NAMES:
                run_idx += 1
                tag = f"{scenario}_{ctrl_name}_seed{seed}"
                summary_path = EXPERIMENTS_DIR / f"{tag}_summary.json"

                if summary_path.exists():
                    with summary_path.open("r", encoding="utf-8") as fh:
                        summary = json.load(fh)
                    print(
                        f"[{run_idx:2d}/{total_runs}] SKIP {tag} "
                        f"(cached | avg_wait={summary['avg_waiting_time']:.2f}s, "
                        f"thr={summary['throughput']})",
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
                        results_dir=EXPERIMENTS_DIR,
                    )
                    elapsed = time.perf_counter() - t0
                    print(
                        f"[{run_idx:2d}/{total_runs}] DONE {tag} in {elapsed:.1f}s "
                        f"(avg_wait={summary['avg_waiting_time']:.2f}s, "
                        f"avg_q={summary['avg_queue_length']:.2f}, "
                        f"thr={summary['throughput']})",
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
    return ALL_RUNS_CSV


if __name__ == "__main__":
    run_all_experiments()
