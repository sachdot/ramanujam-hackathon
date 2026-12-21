"""Command-line entry point for the TRAFFIQ reference engine.

Examples:
    python -m traffiq.cli demo
    python -m traffiq.cli verify
    python -m traffiq.cli run --scenario bottleneck --controller traffic --seed 0
    python -m traffiq.cli experiments
"""

from __future__ import annotations

import argparse
import json

from .model import cycle_law
from .simulate import CONTROLLERS, CONTROLLER_LABELS, SCENARIOS, make_inputs, simulate
from .verify import verify_all


def cmd_demo(_args) -> None:
    law = cycle_law(main_queue=32, side_queue=22, link_occupancy=23, release=0, error=-1, margin=2)
    print("TRAFFIQ worked example: M=32, S=22, link 23/30 occupied (7 free), sensor reads 6, margin 2")
    print(f"  g0 (queue-only split)   = {law['g0']} slots = {law['green']['queue_only'][0]} s main / {law['green']['queue_only'][1]} s side")
    print(f"  sensor reading          = {law['reading']} free spaces -> U = {law['upper_bound']}")
    print(f"  g* (TRAFFIQ split)      = {law['g_star']} slots = {law['green']['traffic'][0]} s main / {law['green']['traffic'][1]} s side")
    for name in ("queue_only", "traffic", "fixed"):
        d = law["departures"][name]
        print(f"  {name:10s}: main {d['main']:2d}, side {d['side']:2d}, total {d['main'] + d['side']:2d}")
    print(f"  main-road loss vs queue-only: {law['loss_vs_queue_only']} (bound {law['loss_bound']})")


def cmd_verify(_args) -> None:
    print(json.dumps(verify_all(), indent=2))


def cmd_run(args) -> None:
    scenario = SCENARIOS[args.scenario]
    inputs = make_inputs(args.seed, scenario, error_range=args.error)
    result = simulate(args.controller, scenario, inputs, margin=args.margin, record_trace=True)
    print(f"{CONTROLLER_LABELS[args.controller]} on {scenario.label} (seed {args.seed})")
    print(f"  mean queue: {result.mean_queue:.2f}  peak: {result.peak_queue}  "
          f"occupancy: {result.mean_occupancy:.2f}  crossed main/side: {result.crossed_main}/{result.crossed_side}")
    print(f"  cycles with loss vs queue-only: {result.cycles_with_loss}  lost departures: {result.total_loss}")
    if args.trace:
        print("cycle  M   S   L   R  g0  U   g  xM  xS  after")
        for row in result.trace:
            print(
                f"{row['cycle']:5d} {row['main_start']:3d} {row['side_start']:3d} {row['link_before']:3d} "
                f"{row['room']:3d} {row['g0']:3d} {row['upper_bound']:3d} {row['g']:3d} "
                f"{row['x_main']:3d} {row['x_side']:3d} {row['queue_after']:5d}"
            )


def cmd_experiments(_args) -> None:
    from .experiments import main as run_experiments

    run_experiments()


def main() -> None:
    parser = argparse.ArgumentParser(prog="traffiq", description="TRAFFIQ reference engine")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="Print the worked example from the deck").set_defaults(func=cmd_demo)
    sub.add_parser("verify", help="Run the exhaustive one-cycle guarantee check").set_defaults(func=cmd_verify)

    run = sub.add_parser("run", help="Simulate one controller on one seed")
    run.add_argument("--scenario", choices=tuple(SCENARIOS), default="bottleneck")
    run.add_argument("--controller", choices=CONTROLLERS, default="traffic")
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--error", type=int, default=2, help="sensor error range (+/-)")
    run.add_argument("--margin", type=int, default=2)
    run.add_argument("--trace", action="store_true", help="print one line per cycle")
    run.set_defaults(func=cmd_run)

    sub.add_parser("experiments", help="Run all experiments and write app/data/results.json").set_defaults(
        func=cmd_experiments
    )

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
