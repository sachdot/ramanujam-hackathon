"""Standalone SUMO experiment to measure effective saturation flow for TRAFFIQ.

Does NOT modify any existing controller, optimizer, runner, or network file.
Uses stop-line induction-loop detectors defined in:
    simulation/network/detectors_stopline.add.xml

Usage examples (from TRAFFIQ root directory):
    python -m evaluation.measure_saturation_flow --mode both
    python -m evaluation.measure_saturation_flow --mode straight --seeds 1 2 3 4 5
    python -m evaluation.measure_saturation_flow --mode default --rate 1200 --green 30
"""

from pathlib import Path
from typing import Dict, List, Set, Tuple
import argparse
import csv
import xml.etree.ElementTree as ET

# Configure SUMO_HOME and add SUMO_HOME/tools to sys.path before importing traci.
from simulation.sumo_env import SUMO_BINARY, configure_sumo_env, verify_binaries

configure_sumo_env()
import traci  # noqa: E402
import numpy as np  # noqa: E402

from algorithms.fixed_controller import (  # noqa: E402
    PHASE_EW_GREEN,
    PHASE_EW_YELLOW,
    PHASE_NS_GREEN,
    PHASE_NS_YELLOW,
    FixedTimeController,
)
from simulation.runner import INCOMING_EDGES, NETWORK_FILE, RESULTS_DIR, VEHICLES_DIR  # noqa: E402
from simulation.traffic_simulation import DIRECTION_ROUTES, generate_routes  # noqa: E402

DETECTORS_FILE = NETWORK_FILE.parent / "detectors_stopline.add.xml"
DEFAULT_OUTPUT_DIR = RESULTS_DIR / "saturation_flow"
TEMP_ROUTES_DIR = VEHICLES_DIR / "saturation_flow"

DETECTOR_IDS: Dict[str, str] = {
    "N": "det_N",
    "S": "det_S",
    "E": "det_E",
    "W": "det_W",
}

GROUP_APPROACHES: Dict[str, Tuple[str, str]] = {
    "NS": ("N", "S"),
    "EW": ("E", "W"),
}

PHASE_COLUMNS = [
    "turning_mode",
    "seed",
    "cycle",
    "group",
    "green_start_t",
    "green_end_t",
    "green_duration_s",
    "yellow_duration_s",
    "crossings_a1_green",
    "crossings_a2_green",
    "crossings_group_green",
    "crossings_a1_yellow",
    "crossings_a2_yellow",
    "crossings_group_yellow",
    "queue_start_a1",
    "queue_start_a2",
    "queue_end_a1",
    "queue_end_a2",
    "min_queue_green_a1",
    "min_queue_green_a2",
    "is_warmup",
    "queue_emptied_early",
    "is_saturated",
    "s_a1_green_veh_per_s",
    "s_a2_green_veh_per_s",
    "s_group_green_veh_per_s",
    "s_group_yellow_veh_per_s",
    "s_group_green_plus_yellow_veh_per_s",
    "s_lane_avg_green_veh_per_s",
    "s_group_green_veh_per_h",
    "s_lane_avg_green_veh_per_h",
]

SUMMARY_COLUMNS = [
    "turning_mode",
    "group",
    "n_seeds",
    "n_total_phases",
    "n_warmup_excluded",
    "n_unsaturated_excluded",
    "n_saturated_used",
    "s_group_green_mean_veh_per_s",
    "s_group_green_std_veh_per_s",
    "s_group_yellow_mean_veh_per_s",
    "s_group_green_plus_yellow_mean_veh_per_s",
    "s_lane_avg_green_mean_veh_per_s",
    "s_lane_avg_green_std_veh_per_s",
    "s_group_green_mean_veh_per_h",
    "s_lane_avg_green_mean_veh_per_h",
    "s_a1_mean_veh_per_s",
    "s_a2_mean_veh_per_s",
    "avg_crossings_group_green",
    "avg_crossings_group_yellow",
]


def _generate_straight_routes(
    rate_veh_per_hour: float,
    duration: int,
    seed: int,
    output_file: Path,
) -> Path:
    """Create a 100%-straight SUMO route file matching project vType & edges."""
    output_file.parent.mkdir(parents=True, exist_ok=True)

    root = ET.Element("routes")
    root.append(ET.Comment(f" Saturation flow test: 100% straight | duration={duration}s | seed={seed} "))
    ET.SubElement(
        root,
        "vType",
        {
            "id": "car",
            "accel": "2.6",
            "decel": "4.5",
            "sigma": "0.5",
            "length": "5.0",
            "maxSpeed": "13.89",
        },
    )

    flows = []
    for direction in ("N", "S", "E", "W"):
        dist_id = f"dist_{direction}"
        dist = ET.SubElement(root, "routeDistribution", {"id": dist_id})
        ET.SubElement(
            dist,
            "route",
            {
                "id": f"{direction}_straight",
                "edges": DIRECTION_ROUTES[direction]["straight"],
                "probability": "1.00",
            },
        )
        flows.append(
            {
                "id": f"flow_{direction}",
                "type": "car",
                "route": dist_id,
                "begin": "0",
                "end": str(int(duration)),
                "vehsPerHour": f"{rate_veh_per_hour:g}",
            }
        )

    # Sorted by begin time (all 0) and direction ID for deterministic loading.
    for attrib in sorted(flows, key=lambda f: (int(f["begin"]), f["id"])):
        ET.SubElement(root, "flow", attrib)

    tree = ET.ElementTree(root)
    ET.indent(tree, space="    ")
    tree.write(output_file, encoding="UTF-8", xml_declaration=True)
    return output_file


def _prepare_route_file(
    turning_mode: str,
    rate_veh_per_hour: float,
    duration: int,
    seed: int,
) -> Path:
    """Reuse existing generate_routes() for 70/15/15, or write 100% straight XML."""
    route_file = TEMP_ROUTES_DIR / f"satflow_{turning_mode}_seed{seed}.rou.xml"
    if turning_mode == "default":
        rates = {d: rate_veh_per_hour for d in ("N", "S", "E", "W")}
        return generate_routes(rates=rates, duration=duration, seed=seed, output_file=route_file)
    if turning_mode == "straight":
        return _generate_straight_routes(rate_veh_per_hour, duration, seed, route_file)
    raise ValueError(f"Unknown turning_mode '{turning_mode}'. Expected 'default' or 'straight'.")


def _count_new_loop_departures(
    counted_ids: Dict[str, Set[str]],
) -> Dict[str, int]:
    """Count vehicles that finished crossing each stop-line detector this step.

    Using leaveTime >= 0 (rather than mere occupancy) ensures a vehicle stopped
    at the stop line on red is NOT counted prematurely before green starts.
    Deduplicating via counted_ids guarantees every vehicle is counted at most once.
    """
    counts = {d: 0 for d in ("N", "S", "E", "W")}
    for direction, det_id in DETECTOR_IDS.items():
        veh_data = traci.inductionloop.getVehicleData(det_id)
        for entry in veh_data:
            veh_id = getattr(entry, "id", entry[0])
            leave_time = float(getattr(entry, "leaveTime", entry[3]))
            if leave_time >= 0.0 and veh_id not in counted_ids[direction]:
                counted_ids[direction].add(veh_id)
                counts[direction] += 1
    return counts


def _finalize_phase(
    record: Dict[str, object],
    warmup_cycles: int,
) -> Dict[str, object]:
    """Compute saturation flags and discharge rates for one completed green+yellow pair."""
    a1, a2 = GROUP_APPROACHES[str(record["group"])]
    g_sec = float(record["green_duration_s"])
    cycle = int(record["cycle"])

    c_a1_g = int(record["crossings_a1_green"])
    c_a2_g = int(record["crossings_a2_green"])
    c_grp_g = c_a1_g + c_a2_g

    c_a1_y = int(record["crossings_a1_yellow"])
    c_a2_y = int(record["crossings_a2_yellow"])
    c_grp_y = c_a1_y + c_a2_y

    min_q_a1 = int(record["min_queue_green_a1"])
    min_q_a2 = int(record["min_queue_green_a2"])
    q_start_a1 = int(record["queue_start_a1"])
    q_start_a2 = int(record["queue_start_a2"])
    q_end_a1 = int(record["queue_end_a1"])
    q_end_a2 = int(record["queue_end_a2"])

    is_warmup = cycle <= warmup_cycles
    # Strict saturation check: both approaches had vehicles waiting at start,
    # end, and throughout the entire green phase.
    queue_emptied_early = (
        q_start_a1 == 0
        or q_start_a2 == 0
        or q_end_a1 == 0
        or q_end_a2 == 0
        or min_q_a1 == 0
        or min_q_a2 == 0
    )
    is_saturated = (not is_warmup) and (not queue_emptied_early)

    y_sec = float(record["yellow_duration_s"])
    s_a1 = c_a1_g / g_sec if g_sec > 0 else 0.0
    s_a2 = c_a2_g / g_sec if g_sec > 0 else 0.0
    s_grp = c_grp_g / g_sec if g_sec > 0 else 0.0
    s_grp_y = c_grp_y / y_sec if y_sec > 0 else 0.0
    gy_sec = g_sec + y_sec
    s_grp_gy = (c_grp_g + c_grp_y) / gy_sec if gy_sec > 0 else 0.0
    s_lane = s_grp / 2.0

    record.update(
        {
            "crossings_group_green": c_grp_g,
            "crossings_group_yellow": c_grp_y,
            "is_warmup": is_warmup,
            "queue_emptied_early": queue_emptied_early,
            "is_saturated": is_saturated,
            "s_a1_green_veh_per_s": round(s_a1, 4),
            "s_a2_green_veh_per_s": round(s_a2, 4),
            "s_group_green_veh_per_s": round(s_grp, 4),
            "s_group_yellow_veh_per_s": round(s_grp_y, 4),
            "s_group_green_plus_yellow_veh_per_s": round(s_grp_gy, 4),
            "s_lane_avg_green_veh_per_s": round(s_lane, 4),
            "s_group_green_veh_per_h": round(s_grp * 3600.0, 1),
            "s_lane_avg_green_veh_per_h": round(s_lane * 3600.0, 1),
        }
    )
    return record


def run_single_measurement(
    turning_mode: str,
    seed: int,
    rate_veh_per_hour: float,
    duration: int,
    green_seconds: int,
    yellow_seconds: int,
    warmup_cycles: int,
) -> List[Dict[str, object]]:
    """Run one fixed-time SUMO simulation and return per-phase measurements."""
    if not DETECTORS_FILE.is_file():
        raise FileNotFoundError(f"Detector file not found: {DETECTORS_FILE}")

    route_file = _prepare_route_file(turning_mode, rate_veh_per_hour, duration, seed)
    controller = FixedTimeController(
        green_ns=green_seconds,
        green_ew=green_seconds,
        yellow=yellow_seconds,
    )

    sumo_cmd = [
        SUMO_BINARY,
        "-n", str(NETWORK_FILE),
        "-r", str(route_file),
        "--additional-files", str(DETECTORS_FILE),
        "--step-length", "1",
        "--seed", str(seed),
        "--time-to-teleport", "-1",
        "--no-step-log", "true",
        "--quit-on-end", "true",
    ]

    counted_ids: Dict[str, Set[str]] = {d: set() for d in ("N", "S", "E", "W")}
    phase_rows: List[Dict[str, object]] = []

    cycle_num = 0
    active_record: Dict[str, object] | None = None
    prev_phase: int | None = None

    # Map SUMO phase index -> (group, phase_kind, expected state string)
    phase_map = {
        0: ("NS", "green", PHASE_NS_GREEN),
        1: ("NS", "yellow", PHASE_NS_YELLOW),
        2: ("EW", "green", PHASE_EW_GREEN),
        3: ("EW", "yellow", PHASE_EW_YELLOW),
    }

    traci.start(sumo_cmd)
    try:
        controller.attach_traci(traci)

        for t in range(duration):
            # Capture pre-step queue before the upcoming 1 s movement.
            queues_before = {
                d: int(traci.edge.getLastStepHaltingNumber(edge))
                for d, edge in INCOMING_EDGES.items()
            }

            controller.step(t)
            active_phase = int(traci.trafficlight.getPhase(controller.tls_id))
            actual_state = str(traci.trafficlight.getRedYellowGreenState(controller.tls_id))
            if active_phase not in phase_map:
                raise RuntimeError(f"Unexpected phase index {active_phase} at t={t} (state='{actual_state}').")
            group, kind, expected_state = phase_map[active_phase]
            if actual_state != expected_state:
                raise RuntimeError(
                    f"Signal state mismatch at t={t}: phase={active_phase} has "
                    f"state='{actual_state}', expected '{expected_state}'."
                )

            # Detect phase transitions.
            if active_phase != prev_phase:
                if kind == "green":
                    # Finalize previous completed green+yellow pair only if both phases finished.
                    if (
                        active_record is not None
                        and int(active_record["green_duration_s"]) == green_seconds
                        and int(active_record["yellow_duration_s"]) == yellow_seconds
                    ):
                        phase_rows.append(_finalize_phase(active_record, warmup_cycles))

                    if active_phase == 0:
                        cycle_num += 1

                    a1, a2 = GROUP_APPROACHES[group]
                    active_record = {
                        "turning_mode": turning_mode,
                        "seed": seed,
                        "cycle": cycle_num,
                        "group": group,
                        "green_start_t": t,
                        "green_end_t": t,
                        "green_duration_s": 0,
                        "yellow_duration_s": 0,
                        "crossings_a1_green": 0,
                        "crossings_a2_green": 0,
                        "crossings_a1_yellow": 0,
                        "crossings_a2_yellow": 0,
                        "queue_start_a1": queues_before[a1],
                        "queue_start_a2": queues_before[a2],
                        "queue_end_a1": queues_before[a1],
                        "queue_end_a2": queues_before[a2],
                        "min_queue_green_a1": queues_before[a1],
                        "min_queue_green_a2": queues_before[a2],
                    }
                prev_phase = active_phase

            traci.simulationStep()

            # Read crossings and post-step queues for this 1-second tick.
            step_crossings = _count_new_loop_departures(counted_ids)
            queues_after = {
                d: int(traci.edge.getLastStepHaltingNumber(edge))
                for d, edge in INCOMING_EDGES.items()
            }

            if active_record is not None:
                a1, a2 = GROUP_APPROACHES[str(active_record["group"])]
                if kind == "green":
                    active_record["green_duration_s"] = int(active_record["green_duration_s"]) + 1
                    active_record["green_end_t"] = t + 1
                    active_record["crossings_a1_green"] = int(active_record["crossings_a1_green"]) + step_crossings[a1]
                    active_record["crossings_a2_green"] = int(active_record["crossings_a2_green"]) + step_crossings[a2]
                    active_record["queue_end_a1"] = queues_after[a1]
                    active_record["queue_end_a2"] = queues_after[a2]
                    active_record["min_queue_green_a1"] = min(int(active_record["min_queue_green_a1"]), queues_after[a1])
                    active_record["min_queue_green_a2"] = min(int(active_record["min_queue_green_a2"]), queues_after[a2])
                else:
                    active_record["yellow_duration_s"] = int(active_record["yellow_duration_s"]) + 1
                    active_record["crossings_a1_yellow"] = int(active_record["crossings_a1_yellow"]) + step_crossings[a1]
                    active_record["crossings_a2_yellow"] = int(active_record["crossings_a2_yellow"]) + step_crossings[a2]
    finally:
        if traci.isLoaded():
            traci.close()

    # Keep only complete green+yellow pairs whose durations match configured lengths.
    if (
        active_record is not None
        and int(active_record["green_duration_s"]) == green_seconds
        and int(active_record["yellow_duration_s"]) == yellow_seconds
    ):
        phase_rows.append(_finalize_phase(active_record, warmup_cycles))

    return phase_rows


def summarize_measurements(all_rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Aggregate saturated non-warmup phases per (turning_mode, group)."""
    modes = sorted({str(r["turning_mode"]) for r in all_rows})
    summary_rows: List[Dict[str, object]] = []

    for mode in modes:
        for group in ("NS", "EW"):
            subset = [r for r in all_rows if r["turning_mode"] == mode and r["group"] == group]
            n_total = len(subset)
            n_warmup = sum(1 for r in subset if r["is_warmup"])
            n_unsat = sum(1 for r in subset if (not r["is_warmup"]) and r["queue_emptied_early"])
            sat = [r for r in subset if r["is_saturated"]]
            seeds = sorted({int(r["seed"]) for r in subset})

            if sat:
                s_grp = np.array([float(r["s_group_green_veh_per_s"]) for r in sat])
                s_grp_y = np.array([float(r["s_group_yellow_veh_per_s"]) for r in sat])
                s_grp_gy = np.array([float(r["s_group_green_plus_yellow_veh_per_s"]) for r in sat])
                s_lane = np.array([float(r["s_lane_avg_green_veh_per_s"]) for r in sat])
                s_a1 = np.array([float(r["s_a1_green_veh_per_s"]) for r in sat])
                s_a2 = np.array([float(r["s_a2_green_veh_per_s"]) for r in sat])
                c_g = np.array([float(r["crossings_group_green"]) for r in sat])
                c_y = np.array([float(r["crossings_group_yellow"]) for r in sat])
                ddof = 1 if len(sat) > 1 else 0

                summary_rows.append(
                    {
                        "turning_mode": mode,
                        "group": group,
                        "n_seeds": len(seeds),
                        "n_total_phases": n_total,
                        "n_warmup_excluded": n_warmup,
                        "n_unsaturated_excluded": n_unsat,
                        "n_saturated_used": len(sat),
                        "s_group_green_mean_veh_per_s": round(float(s_grp.mean()), 4),
                        "s_group_green_std_veh_per_s": round(float(s_grp.std(ddof=ddof)), 4),
                        "s_group_yellow_mean_veh_per_s": round(float(s_grp_y.mean()), 4),
                        "s_group_green_plus_yellow_mean_veh_per_s": round(float(s_grp_gy.mean()), 4),
                        "s_lane_avg_green_mean_veh_per_s": round(float(s_lane.mean()), 4),
                        "s_lane_avg_green_std_veh_per_s": round(float(s_lane.std(ddof=ddof)), 4),
                        "s_group_green_mean_veh_per_h": round(float(s_grp.mean() * 3600.0), 1),
                        "s_lane_avg_green_mean_veh_per_h": round(float(s_lane.mean() * 3600.0), 1),
                        "s_a1_mean_veh_per_s": round(float(s_a1.mean()), 4),
                        "s_a2_mean_veh_per_s": round(float(s_a2.mean()), 4),
                        "avg_crossings_group_green": round(float(c_g.mean()), 2),
                        "avg_crossings_group_yellow": round(float(c_y.mean()), 2),
                    }
                )
            else:
                summary_rows.append(
                    {
                        "turning_mode": mode,
                        "group": group,
                        "n_seeds": len(seeds),
                        "n_total_phases": n_total,
                        "n_warmup_excluded": n_warmup,
                        "n_unsaturated_excluded": n_unsat,
                        "n_saturated_used": 0,
                        "s_group_green_mean_veh_per_s": 0.0,
                        "s_group_green_std_veh_per_s": 0.0,
                        "s_group_yellow_mean_veh_per_s": 0.0,
                        "s_group_green_plus_yellow_mean_veh_per_s": 0.0,
                        "s_lane_avg_green_mean_veh_per_s": 0.0,
                        "s_lane_avg_green_std_veh_per_s": 0.0,
                        "s_group_green_mean_veh_per_h": 0.0,
                        "s_lane_avg_green_mean_veh_per_h": 0.0,
                        "s_a1_mean_veh_per_s": 0.0,
                        "s_a2_mean_veh_per_s": 0.0,
                        "avg_crossings_group_green": 0.0,
                        "avg_crossings_group_yellow": 0.0,
                    }
                )

    return summary_rows


def _print_summary(summary_rows: List[Dict[str, object]]) -> None:
    print("\n=== Effective Saturation Flow Summary (saturated phases only) ===")
    header = (
        f"{'Mode':<9} {'Group':<6} {'Used/Tot':>9} {'Warm':>5} {'Unsat':>6} "
        f"{'Group(veh/s)':>16} {'G+Y(veh/s)':>11} {'Lane(veh/s)':>15} {'Lane(veh/h)':>12}"
    )
    print(header)
    print("-" * len(header))
    for r in summary_rows:
        used_tot = f"{r['n_saturated_used']}/{r['n_total_phases']}"
        grp = f"{r['s_group_green_mean_veh_per_s']:.3f}+/-{r['s_group_green_std_veh_per_s']:.3f}"
        lane = f"{r['s_lane_avg_green_mean_veh_per_s']:.3f}+/-{r['s_lane_avg_green_std_veh_per_s']:.3f}"
        print(
            f"{r['turning_mode']:<9} {r['group']:<6} {used_tot:>9} "
            f"{r['n_warmup_excluded']:>5} {r['n_unsaturated_excluded']:>6} "
            f"{grp:>16} {r['s_group_green_plus_yellow_mean_veh_per_s']:>11.3f} "
            f"{lane:>15} {r['s_lane_avg_green_mean_veh_per_h']:>12.1f}"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Measure effective saturation flow of the TRAFFIQ intersection."
    )
    parser.add_argument(
        "--mode",
        choices=("straight", "default", "both"),
        default="both",
        help="Turning distribution: straight (100%%), default (70/15/15), or both.",
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=1200.0,
        help="High arrival rate (veh/h) per approach to keep queues saturated (default: 1200).",
    )
    parser.add_argument("--duration", type=int, default=1800, help="Simulation duration in seconds.")
    parser.add_argument("--green", type=int, default=30, help="Fixed green duration per group (s).")
    parser.add_argument("--yellow", type=int, default=3, help="Fixed yellow duration per group (s).")
    parser.add_argument(
        "--warmup-cycles",
        type=int,
        default=2,
        help="Number of initial cycles to exclude as warm-up (default: 2).",
    )
    parser.add_argument(
        "--seeds",
        type=int,
        nargs="+",
        default=[1, 2, 3, 4, 5],
        help="Random seeds to run (default: 1 2 3 4 5).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for detailed phase CSV and summary CSV.",
    )
    parser.add_argument("--tag", type=str, default="saturation_flow", help="Output filename prefix.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    verify_binaries()

    modes = ["straight", "default"] if args.mode == "both" else [args.mode]
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_rows: List[Dict[str, object]] = []
    for mode in modes:
        for seed in args.seeds:
            print(f"Running mode={mode:<8} seed={seed} rate={args.rate:g} veh/h ...", flush=True)
            rows = run_single_measurement(
                turning_mode=mode,
                seed=seed,
                rate_veh_per_hour=args.rate,
                duration=args.duration,
                green_seconds=args.green,
                yellow_seconds=args.yellow,
                warmup_cycles=args.warmup_cycles,
            )
            sat_count = sum(1 for r in rows if r["is_saturated"])
            print(f"  -> recorded {len(rows)} phases ({sat_count} saturated)", flush=True)
            all_rows.extend(rows)

    summary_rows = summarize_measurements(all_rows)

    phases_csv = out_dir / f"{args.tag}_phases.csv"
    summary_csv = out_dir / f"{args.tag}_summary.csv"

    with phases_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=PHASE_COLUMNS)
        writer.writeheader()
        writer.writerows(all_rows)

    with summary_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(summary_rows)

    _print_summary(summary_rows)
    print(f"\nSaved detailed phases: {phases_csv}")
    print(f"Saved summary CSV:     {summary_csv}")


if __name__ == "__main__":
    main()
