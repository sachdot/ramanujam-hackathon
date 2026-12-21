"""Entry point to run TRAFFIQ fixed-time or adaptive traffic simulations.

Examples:
    python main.py --controller fixed
    python main.py --controller adaptive --method optimizer
    python main.py --controller adaptive --method proportional
    python main.py --controller adaptive --scenario unequal
"""

import argparse

from algorithms.adaptive_controller import AdaptiveController
from algorithms.fixed_controller import FixedTimeController
from simulation.runner import RESULTS_DIR, run_simulation
from simulation.traffic_simulation import DEFAULT_DURATION, DEFAULT_RATES, DEFAULT_SEED

SCENARIOS = {
    "default": dict(DEFAULT_RATES),
    "unequal": {"N": 700, "S": 700, "E": 200, "W": 200},
}


def print_summary_table(summary: dict, title: str = "TRAFFIQ Simulation Summary") -> None:
    """Print key simulation metrics in a clean, readable terminal table."""
    max_wait = summary["max_waiting_per_direction"]
    rows = [
        ("Controller", summary["controller"]),
        ("Scenario tag", summary["tag"]),
        ("Duration (s)", summary["duration"]),
        ("Seed", summary["seed"]),
        ("Avg waiting time (s/veh)", f"{summary['avg_waiting_time']:.2f}"),
        ("P95 waiting time (s/veh)", f"{summary['p95_waiting_time']:.2f}"),
        ("Max vehicle wait (s)", f"{summary['max_vehicle_wait']:.2f}"),
        ("Avg travel time (s/veh)", f"{summary['avg_travel_time']:.2f}"),
        ("Avg queue length (veh)", f"{summary['avg_queue_length']:.2f}"),
        ("Max queue length (veh)", summary["max_queue_length"]),
        ("Throughput (arrived veh)", summary["throughput"]),
        ("Still in network at end", summary["vehicles_still_in_network_at_end"]),
        (
            "Max wait N/S/E/W (s)",
            f"{max_wait['N']:.1f} / {max_wait['S']:.1f} / {max_wait['E']:.1f} / {max_wait['W']:.1f}",
        ),
    ]

    width_label = max(len(label) for label, _ in rows)
    width_val = max(len(str(val)) for _, val in rows)
    border = f"+-{'-' * width_label}-+-{'-' * width_val}-+"

    print(f"\n{title}")
    print(border)
    for label, val in rows:
        print(f"| {label:<{width_label}} | {str(val):>{width_val}} |")
    print(border)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run TRAFFIQ traffic signal simulation.")
    parser.add_argument(
        "--controller",
        choices=("fixed", "adaptive"),
        default="fixed",
        help="Controller to run (default: fixed).",
    )
    parser.add_argument(
        "--method",
        choices=("optimizer", "optimizer_v2", "optimizer_v3", "proportional"),
        default="optimizer",
        help="Split method for adaptive controller (default: optimizer).",
    )
    parser.add_argument(
        "--scenario",
        choices=tuple(SCENARIOS.keys()),
        default="default",
        help="Traffic demand scenario (default: default).",
    )
    parser.add_argument("--duration", type=int, default=DEFAULT_DURATION)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--gui", action="store_true", help="Launch sumo-gui instead of headless sumo.")
    parser.add_argument("--delay", type=int, default=0, help="GUI step delay in milliseconds (used with --gui).")
    parser.add_argument("--log-cycles", action="store_true", help="Print one status line per signal cycle.")
    parser.add_argument("--tag", type=str, default=None, help="Output file prefix in results/.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rates = SCENARIOS[args.scenario]

    if args.controller == "fixed":
        controller = FixedTimeController(
            green_ns=30,
            green_ew=30,
            yellow=3,
            log_cycles=args.log_cycles,
        )
        default_tag = f"fixed_{args.scenario}" if args.scenario != "default" else "fixed_baseline"
    else:
        controller = AdaptiveController(
            method=args.method,
            C=66,
            g_min=10,
            g_max=50,
            yellow=3,
            log_cycles=args.log_cycles,
        )
        default_tag = f"adaptive_{args.method}_{args.scenario}"

    tag = args.tag or default_tag
    summary = run_simulation(
        controller=controller,
        rates=rates,
        duration=args.duration,
        seed=args.seed,
        gui=args.gui,
        tag=tag,
        gui_delay_ms=args.delay,
    )

    print_summary_table(summary, title=f"TRAFFIQ Summary ({tag})")
    print(f"\nSaved outputs to: {RESULTS_DIR}")
    print(f"  - {tag}_timeseries.csv")
    print(f"  - {tag}_summary.json")
    print(f"  - {tag}_tripinfo.xml")
    if args.controller == "adaptive":
        print(f"  - {tag}_decisions.csv")


if __name__ == "__main__":
    main()
