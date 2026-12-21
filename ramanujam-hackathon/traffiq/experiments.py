"""Run every experiment behind the TRAFFIQ deck and write the prototype data.

Usage:
    python -m traffiq.experiments

Outputs:
    app/data/results.json   (read by the web prototype)
    results/summary.md      (human-readable tables)
"""

from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path

from .model import (
    B_NORMAL,
    CAPACITY,
    CYCLE_SECONDS,
    FIXED_SPLIT,
    G_MAX,
    G_MIN,
    SLOTS,
    SLOT_SECONDS,
    CLEARANCE_SECONDS,
    cycle_law,
    queue_cost,
    queue_only_split,
)
from .simulate import CONTROLLERS, SCENARIOS, Scenario, make_inputs, simulate
from .verify import TRIPLES, verify_all

ROOT = Path(__file__).resolve().parent.parent
APP_DATA = ROOT / "app" / "data" / "results.json"
RESULTS_MD = ROOT / "results" / "summary.md"

SEEDS = list(range(100))
T_CRIT_95_DF99 = 1.9842


def _paired_ci(differences: list[float]) -> dict:
    n = len(differences)
    mean = statistics.fmean(differences)
    sd = statistics.stdev(differences)
    half = T_CRIT_95_DF99 * sd / math.sqrt(n)
    return {"mean": mean, "low": mean - half, "high": mean + half, "sd": sd, "n": n}


def worked_example() -> dict:
    """M = 32, S = 22, link holds 30 with 23 occupied (free 7), sensor reads 6."""
    law = cycle_law(main_queue=32, side_queue=22, link_occupancy=23, release=0, error=-1, margin=2)
    return {
        "title": "Worked example from the deck",
        "inputs": {
            "main_queue": 32,
            "side_queue": 22,
            "link_occupancy": 23,
            "release": 0,
            "true_room": 7,
            "sensor_reading": 6,
            "margin": 2,
        },
        "law": law,
    }


def cost_table() -> list[dict]:
    return [{"g": g, "cost": queue_cost(g, 32, 22)} for g in range(G_MIN, G_MAX + 1)]


def benchmark(seeds: list[int] = SEEDS) -> dict:
    out: dict = {"seeds": [min(seeds), max(seeds)], "seed_count": len(seeds), "scenarios": {}}
    for key, scenario in SCENARIOS.items():
        per_controller: dict[str, list[float]] = {c: [] for c in CONTROLLERS}
        series_sum = {c: [0.0] * scenario.cycles for c in CONTROLLERS}
        crossed_main = {c: 0 for c in CONTROLLERS}
        crossed_side = {c: 0 for c in CONTROLLERS}
        occupancy = {c: 0.0 for c in CONTROLLERS}
        loss_cycles = {c: 0 for c in CONTROLLERS}
        total_loss = {c: 0 for c in CONTROLLERS}

        for seed in seeds:
            inputs = make_inputs(seed, scenario, error_range=2)
            for controller in CONTROLLERS:
                result = simulate(controller, scenario, inputs, margin=2, record_trace=True)
                per_controller[controller].append(result.mean_queue)
                occupancy[controller] += result.mean_occupancy
                crossed_main[controller] += result.crossed_main
                crossed_side[controller] += result.crossed_side
                loss_cycles[controller] += result.cycles_with_loss
                total_loss[controller] += result.total_loss
                for row in result.trace:
                    series_sum[controller][row["cycle"] - 1] += row["queue_after"]

        n = len(seeds)
        summary = {}
        for controller in CONTROLLERS:
            summary[controller] = {
                "label": {
                    "fixed": "Fixed 30 s / 30 s",
                    "queue_only": "Queue-only split",
                    "traffic": "TRAFFIQ",
                }[controller],
                "mean_queue": statistics.fmean(per_controller[controller]),
                "sd_queue": statistics.stdev(per_controller[controller]),
                "mean_occupancy": occupancy[controller] / n,
                "crossed_main_per_seed": crossed_main[controller] / n,
                "crossed_side_per_seed": crossed_side[controller] / n,
                "cycles_with_loss": loss_cycles[controller],
                "total_loss": total_loss[controller],
                "series": [value / n for value in series_sum[controller]],
            }
        diffs_vs_queue = [q - t for q, t in zip(per_controller["queue_only"], per_controller["traffic"])]
        diffs_vs_fixed = [f - t for f, t in zip(per_controller["fixed"], per_controller["traffic"])]
        q_mean = summary["queue_only"]["mean_queue"]
        f_mean = summary["fixed"]["mean_queue"]
        t_mean = summary["traffic"]["mean_queue"]
        out["scenarios"][key] = {
            "label": scenario.label,
            "note": scenario.note,
            "mean_main": scenario.mean_main,
            "mean_side": scenario.mean_side,
            "restricted_from": scenario.restricted_from,
            "restricted_to": scenario.restricted_to,
            "controllers": summary,
            "reduction_vs_queue_only_pct": 100.0 * (q_mean - t_mean) / q_mean if q_mean else 0.0,
            "reduction_vs_fixed_pct": 100.0 * (f_mean - t_mean) / f_mean if f_mean else 0.0,
            "paired_vs_queue_only": _paired_ci(diffs_vs_queue),
            "paired_vs_fixed": _paired_ci(diffs_vs_fixed),
        }
    return out


def sensor_error_table(seeds: list[int] = SEEDS) -> list[dict]:
    scenario = SCENARIOS["bottleneck"]
    rows = []
    for error_range, margin in ((2, 0), (2, 2), (5, 2), (5, 5)):
        queues = []
        loss_cycles = 0
        total_loss = 0
        for seed in seeds:
            inputs = make_inputs(seed, scenario, error_range=error_range)
            result = simulate("traffic", scenario, inputs, margin=margin)
            queues.append(result.mean_queue)
            loss_cycles += result.cycles_with_loss
            total_loss += result.total_loss
        rows.append(
            {
                "error_range": error_range,
                "margin": margin,
                "mean_queue": statistics.fmean(queues),
                "loss_cycles": loss_cycles,
                "total_loss": total_loss,
                "cycles": len(seeds) * scenario.cycles,
            }
        )
    return rows


def margin_sweep(seeds: list[int] = SEEDS) -> dict:
    scenario = SCENARIOS["bottleneck"]
    sweep = {}
    for error_range in (2, 5):
        rows = []
        for margin in range(0, 7):
            queues = []
            loss_cycles = 0
            total_loss = 0
            for seed in seeds:
                inputs = make_inputs(seed, scenario, error_range=error_range)
                result = simulate("traffic", scenario, inputs, margin=margin)
                queues.append(result.mean_queue)
                loss_cycles += result.cycles_with_loss
                total_loss += result.total_loss
            rows.append(
                {
                    "margin": margin,
                    "mean_queue": statistics.fmean(queues),
                    "loss_cycles": loss_cycles,
                    "total_loss": total_loss,
                }
            )
        sweep[f"err{error_range}"] = rows
    return sweep


def guarantee_witness(seeds: list[int] = SEEDS) -> dict:
    """Check the per-cycle loss bound on every cycle of every bottleneck run."""
    scenario = SCENARIOS["bottleneck"]
    checks = 0
    violations = 0
    max_loss_seen = 0
    for seed in seeds:
        for error_range, margin in ((2, 2), (5, 2)):
            inputs = make_inputs(seed, scenario, error_range=error_range)
            result = simulate("traffic", scenario, inputs, margin=margin, record_trace=True)
            for row in result.trace:
                checks += 1
                bound = max(0, row["room"] - row["upper_bound"])
                max_loss_seen = max(max_loss_seen, row["loss"])
                if row["loss"] > bound:
                    violations += 1
    return {"cycles_checked": checks, "bound_violations": violations, "max_loss_seen": max_loss_seen}


def build_results(seeds: list[int] = SEEDS) -> dict:
    started = time.time()
    verification = verify_all()
    results = {
        "meta": {
            "name": "TRAFFIQ reference engine",
            "rng": "Python random.Random (seed 0-99), Knuth Poisson sampler",
            "seeds": [min(seeds), max(seeds)],
            "cycles_per_run": 60,
            "capacity": CAPACITY,
            "slots": SLOTS,
            "slot_seconds": SLOT_SECONDS,
            "clearance_seconds": CLEARANCE_SECONDS,
            "cycle_seconds": CYCLE_SECONDS,
            "fixed_split": FIXED_SPLIT,
            "b_normal": B_NORMAL,
            "g_min": G_MIN,
            "g_max": G_MAX,
            "elapsed_seconds": round(time.time() - started, 1),
        },
        "constants": {
            "capacity": CAPACITY,
            "slots": SLOTS,
            "slot_seconds": SLOT_SECONDS,
            "clearance_seconds": CLEARANCE_SECONDS,
            "cycle_seconds": CYCLE_SECONDS,
            "g_min": G_MIN,
            "g_max": G_MAX,
            "fixed_split": FIXED_SPLIT,
            "b_normal": B_NORMAL,
            "triples": TRIPLES,
        },
        "worked_example": worked_example(),
        "cost_table": cost_table(),
        "benchmark": benchmark(seeds),
        "sensor_error": sensor_error_table(seeds),
        "margin_sweep": margin_sweep(seeds),
        "verification": verification,
        "guarantee_witness": guarantee_witness(seeds),
    }
    results["meta"]["elapsed_seconds"] = round(time.time() - started, 1)
    return results


def write_summary_markdown(results: dict, path: Path = RESULTS_MD) -> None:
    b = results["benchmark"]["scenarios"]
    lines = ["# TRAFFIQ engine output", ""]
    lines.append("Generated by `python -m traffiq.experiments`. Same protocol as the deck: 100 seeds, "
                 "60 cycles per run, 2 s slots, 30-vehicle link, sensor error +/-2 and margin 2 unless stated.")
    lines.append("")
    lines.append("## Bottleneck test (mean vehicles waiting at A)")
    lines.append("")
    lines.append("| Scenario | Fixed | Queue-only | TRAFFIQ | TRAFFIQ vs queue-only |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for key in ("open_road", "bottleneck", "peak_bottleneck"):
        s = b[key]
        c = s["controllers"]
        change = f"-{s['reduction_vs_queue_only_pct']:.1f}%" if s["reduction_vs_queue_only_pct"] > 0.05 else "0.0%"
        lines.append(
            f"| {s['label']} | {c['fixed']['mean_queue']:.2f} | {c['queue_only']['mean_queue']:.2f} | "
            f"{c['traffic']['mean_queue']:.2f} | {change} |"
        )
    bn = b["bottleneck"]
    ci = bn["paired_vs_queue_only"]
    lines += [
        "",
        f"Paired 95% CI of the reduction vs queue-only (bottleneck): "
        f"{ci['low']:.2f} to {ci['high']:.2f} vehicles.",
        f"System occupancy (bottleneck): queue-only {bn['controllers']['queue_only']['mean_occupancy']:.2f} -> "
        f"TRAFFIQ {bn['controllers']['traffic']['mean_occupancy']:.2f}.",
        "",
        "## Sensor error",
        "",
        "| Error range | Margin | Mean queue | Cycles with loss | Lost main-road departures |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in results["sensor_error"]:
        lines.append(
            f"| +/-{row['error_range']} | {row['margin']} | {row['mean_queue']:.2f} | "
            f"{row['loss_cycles']} / {row['cycles']} | {row['total_loss']} |"
        )
    v = results["verification"]
    lines += [
        "",
        "## One-cycle guarantee verification",
        "",
        f"- Triples checked: {v['triples']:,}",
        f"- Guarantee failures: {v['guarantee_failures']}",
        f"- Minimality failures: {v['minimality_failures']}",
        f"- Queue-cost minimiser failures: {v['cost_failures']}",
        f"- Loss-bound violations: {v['bound_violations']}",
    ]
    w = results["guarantee_witness"]
    lines.append(f"- Simulated cycles checked against L <= max(0, R - U): {w['cycles_checked']:,}, "
                 f"violations: {w['bound_violations']}")
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    results = build_results()
    APP_DATA.parent.mkdir(parents=True, exist_ok=True)
    APP_DATA.write_text(json.dumps(results), encoding="utf-8")
    write_summary_markdown(results)
    print(f"Wrote {APP_DATA.relative_to(ROOT)} and {RESULTS_MD.relative_to(ROOT)} in {results['meta']['elapsed_seconds']} s")
    for key, s in results["benchmark"]["scenarios"].items():
        c = s["controllers"]
        print(
            f"{key:16s} fixed={c['fixed']['mean_queue']:6.2f}  queue_only={c['queue_only']['mean_queue']:6.2f}  "
            f"traffic={c['traffic']['mean_queue']:6.2f}  reduction={s['reduction_vs_queue_only_pct']:5.1f}%"
        )
    for row in results["sensor_error"]:
        print(f"sensor +/-{row['error_range']} margin {row['margin']}: queue={row['mean_queue']:.2f} loss_cycles={row['loss_cycles']}")
    print("verification:", results["verification"])
    print("witness:", results["guarantee_witness"])


if __name__ == "__main__":
    main()
