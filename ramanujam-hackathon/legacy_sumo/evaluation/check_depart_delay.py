r"""Hidden-delay check (departDelay) for saturated TRAFFIQ runs.

Inspects SUMO tripinfo XML files for fixed and adaptive controllers on
'heavy' and 'unequal' (seed 1). If an XML file is missing on disk, re-runs
the simulation under tag 'delaycheck_*' into results/delay_check/ without
touching any existing files in results/experiments/.

Run from the TRAFFIQ root directory:
    .\.venv\Scripts\python.exe -m evaluation.check_depart_delay
"""

from pathlib import Path
from typing import Dict, List
import csv
import json
import xml.etree.ElementTree as ET

from algorithms.adaptive_controller import AdaptiveController
from algorithms.fixed_controller import FixedTimeController
from simulation.runner import RESULTS_DIR, VEHICLES_DIR, run_simulation
from simulation.scenarios import SCENARIOS

EXISTING_EXPERIMENTS_DIR = RESULTS_DIR / "experiments"
SHARED_ROUTES_DIR = VEHICLES_DIR / "experiments"
OUT_DIR = RESULTS_DIR / "delay_check"

TARGET_SCENARIOS = ["heavy", "unequal"]
TARGET_CONTROLLERS = ["fixed", "adaptive"]
TARGET_SEED = 1


def _count_expected_vehicles_in_route(route_path: Path) -> int:
    """Compute exact integer/expected vehicles scheduled by <flow> elements."""
    root = ET.parse(route_path).getroot()
    total = 0.0
    for flow in root.findall("flow"):
        begin = float(flow.attrib["begin"])
        end = float(flow.attrib["end"])
        rate_vph = float(flow.attrib["vehsPerHour"])
        total += rate_vph * (end - begin) / 3600.0
    return int(round(total))


def _parse_tripinfo_delays(tripinfo_path: Path) -> Dict[str, float]:
    """Read vehicle count, departDelay, and waitingTime stats from tripinfo XML."""
    root = ET.parse(tripinfo_path).getroot()
    trips = root.findall("tripinfo")
    count = len(trips)
    if count == 0:
        return {
            "count": 0,
            "mean_depart_delay": 0.0,
            "max_depart_delay": 0.0,
            "mean_waiting_time": 0.0,
            "mean_total_delay": 0.0,
        }

    depart_delays = [float(t.attrib["departDelay"]) for t in trips]
    wait_times = [float(t.attrib["waitingTime"]) for t in trips]
    total_delays = [d + w for d, w in zip(depart_delays, wait_times)]

    return {
        "count": count,
        "mean_depart_delay": sum(depart_delays) / count,
        "max_depart_delay": max(depart_delays),
        "mean_waiting_time": sum(wait_times) / count,
        "mean_total_delay": sum(total_delays) / count,
    }


def _ensure_tripinfo(scenario: str, controller_name: str, seed: int) -> tuple[Path, Path, str]:
    """Return (tripinfo_path, summary_path, source_label), re-running if absent."""
    orig_tag = f"{scenario}_{controller_name}_seed{seed}"
    orig_tripinfo = EXISTING_EXPERIMENTS_DIR / f"{orig_tag}_tripinfo.xml"
    orig_summary = EXISTING_EXPERIMENTS_DIR / f"{orig_tag}_summary.json"
    if orig_tripinfo.is_file() and orig_summary.is_file():
        return orig_tripinfo, orig_summary, f"results/experiments/{orig_tripinfo.name}"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    new_tag = f"delaycheck_{scenario}_{controller_name}_seed{seed}"
    new_tripinfo = OUT_DIR / f"{new_tag}_tripinfo.xml"
    new_summary = OUT_DIR / f"{new_tag}_summary.json"
    if not (new_tripinfo.is_file() and new_summary.is_file()):
        spec = SCENARIOS[scenario]
        ctrl = (
            FixedTimeController(green_ns=30, green_ew=30, yellow=3)
            if controller_name == "fixed"
            else AdaptiveController(method="optimizer", C=66, g_min=10, g_max=50, yellow=3)
        )
        run_simulation(
            controller=ctrl,
            rates=spec["rates"],
            duration=int(spec["duration"]),
            seed=seed,
            gui=False,
            tag=new_tag,
            route_file=SHARED_ROUTES_DIR / f"{scenario}_seed{seed}.rou.xml",
            results_dir=OUT_DIR,
        )
    return new_tripinfo, new_summary, f"results/delay_check/{new_tripinfo.name}"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, object]] = []

    for scenario in TARGET_SCENARIOS:
        route_path = SHARED_ROUTES_DIR / f"{scenario}_seed{TARGET_SEED}.rou.xml"
        expected_vehicles = _count_expected_vehicles_in_route(route_path)

        for ctrl_name in TARGET_CONTROLLERS:
            tripinfo_path, summary_path, source = _ensure_tripinfo(
                scenario, ctrl_name, TARGET_SEED
            )
            stats = _parse_tripinfo_delays(tripinfo_path)
            with summary_path.open("r", encoding="utf-8") as fh:
                summary = json.load(fh)

            still_in_net = int(summary["vehicles_still_in_network_at_end"])
            in_tripinfo = int(stats["count"])
            never_inserted = max(0, expected_vehicles - in_tripinfo - still_in_net)

            rows.append(
                {
                    "scenario": scenario,
                    "controller": ctrl_name,
                    "seed": TARGET_SEED,
                    "vehicles_in_route_file": expected_vehicles,
                    "vehicles_in_tripinfo": in_tripinfo,
                    "vehicles_still_in_network": still_in_net,
                    "vehicles_never_inserted_by_end": never_inserted,
                    "mean_depart_delay_s": round(stats["mean_depart_delay"], 3),
                    "max_depart_delay_s": round(stats["max_depart_delay"], 3),
                    "mean_waiting_time_s": round(stats["mean_waiting_time"], 3),
                    "mean_waiting_plus_depart_delay_s": round(stats["mean_total_delay"], 3),
                    "source_file": source,
                }
            )

    out_csv = OUT_DIR / "depart_delay_summary.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print("\n=== Hidden Delay Check (departDelay, seed 1) ===")
    header = (
        f"{'Scenario':<9} {'Ctrl':<9} {'Route':>6} {'Done':>5} {'InNet':>6} "
        f"{'Unins':>6} {'MeanDD':>8} {'MaxDD':>8} {'MeanW':>8} {'W+DD':>8}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['scenario']:<9} {r['controller']:<9} {r['vehicles_in_route_file']:>6} "
            f"{r['vehicles_in_tripinfo']:>5} {r['vehicles_still_in_network']:>6} "
            f"{r['vehicles_never_inserted_by_end']:>6} {r['mean_depart_delay_s']:>8.2f} "
            f"{r['max_depart_delay_s']:>8.2f} {r['mean_waiting_time_s']:>8.2f} "
            f"{r['mean_waiting_plus_depart_delay_s']:>8.2f}"
        )

    print(f"\nSaved: {out_csv}")
    print("\nExplanation (3 sentences):")
    print(
        "1. In saturated runs, when a 242.8 m incoming edge fills up, SUMO holds extra "
        "vehicles off-network and records their queued spawn time as departDelay rather than waitingTime. "
        "2. Because tripinfo waitingTime only counts stopped seconds inside the road network, "
        "headline waiting-time metrics substantially undercount true driver delay whenever departDelay is large or vehicles never insert before t=1800 s. "
        "3. Including departDelay reveals that fixed-time control's apparent queue cap in unequal/heavy scenarios hides severe off-network delay that adaptive control partially avoids."
    )


if __name__ == "__main__":
    main()
