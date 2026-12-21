"""Generic TraCI simulation runner and metric logger for TRAFFIQ.

Works with any controller implementing algorithms.base_controller.BaseController.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional
import csv
import json
import xml.etree.ElementTree as ET

# Configure SUMO_HOME and add SUMO_HOME/tools to sys.path before importing traci.
from simulation.sumo_env import SUMO_BINARY, SUMO_GUI_BINARY, configure_sumo_env, verify_binaries

configure_sumo_env()
import traci  # noqa: E402

import numpy as np

from algorithms.base_controller import BaseController  # noqa: E402
from evaluation.traffic_math import average_waiting_time  # noqa: E402
from simulation.traffic_simulation import generate_routes  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
NETWORK_FILE = PROJECT_ROOT / "simulation" / "network" / "intersection.net.xml"
VEHICLES_DIR = PROJECT_ROOT / "simulation" / "vehicles"
RESULTS_DIR = PROJECT_ROOT / "results"

# Incoming edge ID for each compass approach.
INCOMING_EDGES: Dict[str, str] = {
    "N": "N2C",
    "S": "S2C",
    "E": "E2C",
    "W": "W2C",
}

TIMESERIES_COLUMNS: List[str] = [
    "time",
    "current_phase",
    "queue_N",
    "queue_S",
    "queue_E",
    "queue_W",
    "total_queue",
    "waiting_N",
    "waiting_S",
    "waiting_E",
    "waiting_W",
    "vehicles_in_network",
    "vehicles_arrived_so_far",
]


def _parse_tripinfo(tripinfo_path: Path) -> Dict[str, float]:
    """Read completed vehicle waiting and travel times from SUMO tripinfo XML."""
    if not tripinfo_path.exists():
        return {
            "completed": 0,
            "avg_waiting_time": 0.0,
            "avg_travel_time": 0.0,
            "max_vehicle_wait": 0.0,
            "p95_waiting_time": 0.0,
        }

    root = ET.parse(tripinfo_path).getroot()
    trips = root.findall("tripinfo")
    count = len(trips)

    wait_times = [float(trip.attrib["waitingTime"]) for trip in trips]
    total_wait = sum(wait_times)
    total_duration = sum(float(trip.attrib["duration"]) for trip in trips)

    avg_wait = average_waiting_time(total_wait, count)
    avg_travel = (total_duration / count) if count > 0 else 0.0
    max_wait = max(wait_times) if wait_times else 0.0
    p95_wait = float(np.percentile(wait_times, 95)) if wait_times else 0.0

    return {
        "completed": count,
        "avg_waiting_time": avg_wait,
        "avg_travel_time": avg_travel,
        "max_vehicle_wait": max_wait,
        "p95_waiting_time": p95_wait,
    }


def _edge_waiting_time(edge_id: str) -> float:
    """Sum accumulated waiting time (seconds) across all vehicles on an edge."""
    veh_ids = traci.edge.getLastStepVehicleIDs(edge_id)
    return float(sum(traci.vehicle.getAccumulatedWaitingTime(vid) for vid in veh_ids))


def _color_vehicles_by_wait() -> None:
    """Visual-only GUI helper: color vehicles green -> yellow -> red by wait time."""
    for vid in traci.vehicle.getIDList():
        wait = float(traci.vehicle.getAccumulatedWaitingTime(vid))
        # Clamp wait time into [0, 60] s -> green (0 s), yellow (30 s), red (60+ s).
        ratio = min(1.0, max(0.0, wait / 60.0))
        if ratio <= 0.5:
            r = int(255 * (ratio * 2.0))
            g = 210
        else:
            r = 255
            g = int(210 * (1.0 - (ratio - 0.5) * 2.0))
        traci.vehicle.setColor(vid, (r, g, 40, 255))


def run_simulation(
    controller: BaseController,
    rates: Dict[str, Any],
    duration: int = 1800,
    seed: int = 42,
    gui: bool = False,
    tag: str = "run",
    route_file: Optional[Path] = None,
    results_dir: Optional[Path] = None,
    gui_delay_ms: int = 0,
) -> Dict[str, object]:
    """Run a single SUMO simulation under the given controller via TraCI.

    Inputs:
        controller: Instance of BaseController (e.g., FixedTimeController).
        rates: Dict mapping 'N', 'S', 'E', 'W' to arrival rates (veh/h) or
            time-varying flow segments.
        duration: Number of 1-second simulation steps to run.
        seed: Random seed passed to generate_routes and SUMO.
        gui: If True, launch sumo-gui.exe; otherwise run headless sumo.exe.
        tag: Prefix for generated output files in simulation/vehicles/ and results/.
        route_file: Optional pre-generated route file shared across controllers.
            If omitted, generates simulation/vehicles/<tag>.rou.xml.
        results_dir: Optional directory for output files (defaults to results/).

    Returns:
        Summary dictionary (also written to <results_dir>/<tag>_summary.json).
    """
    if duration <= 0:
        raise ValueError(f"duration must be strictly positive, got {duration}.")

    verify_binaries()
    out_dir = Path(results_dir) if results_dir is not None else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    VEHICLES_DIR.mkdir(parents=True, exist_ok=True)

    if route_file is None:
        resolved_route_file = VEHICLES_DIR / f"{tag}.rou.xml"
        generate_routes(rates=rates, duration=duration, seed=seed, output_file=resolved_route_file)
    else:
        resolved_route_file = Path(route_file)

    tripinfo_file = out_dir / f"{tag}_tripinfo.xml"
    timeseries_file = out_dir / f"{tag}_timeseries.csv"
    summary_file = out_dir / f"{tag}_summary.json"

    sumo_bin = SUMO_GUI_BINARY if gui else SUMO_BINARY
    sumo_cmd = [
        sumo_bin,
        "-n", str(NETWORK_FILE),
        "-r", str(resolved_route_file),
        "--step-length", "1",
        "--seed", str(seed),
        "--time-to-teleport", "-1",
        "--tripinfo-output", str(tripinfo_file),
        "--no-step-log", "true",
    ]
    if not gui:
        sumo_cmd.extend(["--quit-on-end", "true"])
    elif gui_delay_ms > 0:
        sumo_cmd.extend(["--delay", str(int(gui_delay_ms))])

    rows: List[Dict[str, object]] = []
    arrived_total = 0
    max_waiting_per_direction = {d: 0.0 for d in ("N", "S", "E", "W")}

    traci.start(sumo_cmd)
    try:
        controller.attach_traci(traci)

        for t in range(duration):
            # Controller decides the signal state for the upcoming 1-second step.
            controller.step(t)
            traci.simulationStep()

            if gui:
                _color_vehicles_by_wait()

            sim_time = int(traci.simulation.getTime())
            current_phase = int(traci.trafficlight.getPhase(controller.tls_id))

            # Halting vehicles (speed < 0.1 m/s) on each incoming edge.
            queues = {
                d: int(traci.edge.getLastStepHaltingNumber(edge))
                for d, edge in INCOMING_EDGES.items()
            }
            total_queue = sum(queues.values())

            # Sum of accumulated waiting time of vehicles currently on each incoming edge.
            waits = {
                d: _edge_waiting_time(edge)
                for d, edge in INCOMING_EDGES.items()
            }
            for d in ("N", "S", "E", "W"):
                if waits[d] > max_waiting_per_direction[d]:
                    max_waiting_per_direction[d] = waits[d]

            vehicles_in_network = int(traci.vehicle.getIDCount())
            arrived_total += int(traci.simulation.getArrivedNumber())

            rows.append(
                {
                    "time": sim_time,
                    "current_phase": current_phase,
                    "queue_N": queues["N"],
                    "queue_S": queues["S"],
                    "queue_E": queues["E"],
                    "queue_W": queues["W"],
                    "total_queue": total_queue,
                    "waiting_N": round(waits["N"], 2),
                    "waiting_S": round(waits["S"], 2),
                    "waiting_E": round(waits["E"], 2),
                    "waiting_W": round(waits["W"], 2),
                    "vehicles_in_network": vehicles_in_network,
                    "vehicles_arrived_so_far": arrived_total,
                }
            )
    finally:
        # Always close TraCI so SUMO shuts down and flushes tripinfo XML.
        if traci.isLoaded():
            traci.close()

    # Save per-second time series CSV.
    with timeseries_file.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=TIMESERIES_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    # Save adaptive controller cycle decisions CSV if supported.
    if hasattr(controller, "save_decisions"):
        controller.save_decisions(out_dir / f"{tag}_decisions.csv")

    # Parse completed trips AFTER TraCI has closed and flushed tripinfo XML.
    trip_stats = _parse_tripinfo(tripinfo_file)
    total_queues = [int(r["total_queue"]) for r in rows]

    summary: Dict[str, object] = {
        "tag": tag,
        "controller": type(controller).__name__,
        "duration": duration,
        "seed": seed,
        "rates": dict(rates),
        "avg_waiting_time": round(trip_stats["avg_waiting_time"], 3),
        "p95_waiting_time": round(trip_stats["p95_waiting_time"], 3),
        "max_vehicle_wait": round(trip_stats["max_vehicle_wait"], 3),
        "avg_travel_time": round(trip_stats["avg_travel_time"], 3),
        "avg_queue_length": round(sum(total_queues) / len(total_queues), 3) if total_queues else 0.0,
        "max_queue_length": max(total_queues) if total_queues else 0,
        "throughput": arrived_total,
        "vehicles_still_in_network_at_end": int(rows[-1]["vehicles_in_network"]) if rows else 0,
        "max_waiting_per_direction": {
            d: round(v, 2) for d, v in max_waiting_per_direction.items()
        },
    }

    with summary_file.open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    return summary
