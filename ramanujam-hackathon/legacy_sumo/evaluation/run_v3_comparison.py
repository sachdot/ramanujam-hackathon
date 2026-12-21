"""Run the 20 new optimizer_v3 simulations and compare against cached
fixed, original adaptive (results/experiments/), and Alt A (results/alt_a_comparison/).

Writes ALL outputs strictly under results/v3_comparison/ without touching any
existing files in results/.

Resumable: skips any adaptive_v3 run whose summary JSON already exists.

Run from the TRAFFIQ root directory:
    python -m evaluation.run_v3_comparison
"""

from pathlib import Path
from typing import Any, Dict, List
import json
import time

import pandas as pd

from algorithms.adaptive_controller import AdaptiveController
from simulation.runner import RESULTS_DIR, VEHICLES_DIR, run_simulation
from simulation.scenarios import SCENARIOS, SCENARIO_ORDER

EXISTING_EXPERIMENTS_DIR = RESULTS_DIR / "experiments"
ALT_A_DIR = RESULTS_DIR / "alt_a_comparison"
SHARED_ROUTES_DIR = VEHICLES_DIR / "experiments"
OUT_DIR = RESULTS_DIR / "v3_comparison"

SEEDS = [1, 2, 3, 4, 5]
CONTROLLER_ORDER = ["fixed", "adaptive", "adaptive_alt_a", "adaptive_v3"]

METRICS = {
    "avg_waiting_time": False,
    "p95_waiting_time": False,
    "max_vehicle_wait": False,
    "avg_travel_time": False,
    "avg_queue_length": False,
    "max_queue_length": False,
    "throughput": True,
}


def _compute_switching_stats(decisions_path: Path) -> Dict[str, Any]:
    """Compute cycle-to-cycle green-split change and boundary-hit counts."""
    if not decisions_path.is_file():
        return {
            "n_cycles": 0,
            "mean_abs_delta_g_ns": 0.0,
            "boundary_hits_10": 0,
            "boundary_hits_50": 0,
            "boundary_hits_total": 0,
        }

    df = pd.read_csv(decisions_path)
    g_ns = df["g_NS"].astype(int).tolist()
    deltas = [abs(b - a) for a, b in zip(g_ns, g_ns[1:])]
    hits_10 = sum(1 for g in g_ns if g == 10)
    hits_50 = sum(1 for g in g_ns if g == 50)
    return {
        "n_cycles": len(g_ns),
        "mean_abs_delta_g_ns": round(sum(deltas) / len(deltas), 3) if deltas else 0.0,
        "boundary_hits_10": hits_10,
        "boundary_hits_50": hits_50,
        "boundary_hits_total": hits_10 + hits_50,
    }


def _flatten_summary(
    scenario: str,
    controller: str,
    seed: int,
    summary: Dict[str, Any],
    decisions_path: Path | None,
) -> Dict[str, Any]:
    max_wait = summary.get("max_waiting_per_direction", {})
    row: Dict[str, Any] = {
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
    if decisions_path is not None:
        row.update(_compute_switching_stats(decisions_path))
    else:
        row.update(
            {
                "n_cycles": 0,
                "mean_abs_delta_g_ns": 0.0,
                "boundary_hits_10": 0,
                "boundary_hits_50": 0,
                "boundary_hits_total": 0,
            }
        )
    return row


def _build_improvement_table(df: pd.DataFrame, baseline_ctrl: str, compare_ctrl: str) -> pd.DataFrame:
    rows = []
    for scenario in SCENARIO_ORDER:
        base_sub = df[(df["scenario"] == scenario) & (df["controller"] == baseline_ctrl)].set_index("seed")
        ctrl_sub = df[(df["scenario"] == scenario) & (df["controller"] == compare_ctrl)].set_index("seed")
        if base_sub.empty or ctrl_sub.empty:
            continue
        row: Dict[str, Any] = {"scenario": scenario, "controller": compare_ctrl, "baseline": baseline_ctrl}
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

        common_seeds = base_sub.index.intersection(ctrl_sub.index)
        wins = int(
            (ctrl_sub.loc[common_seeds, "avg_waiting_time"] < base_sub.loc[common_seeds, "avg_waiting_time"]).sum()
        )
        row["seeds_beat_baseline_avg_wait"] = f"{wins}/{len(common_seeds)}"
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    total_new = len(SCENARIO_ORDER) * len(SEEDS)
    rows: List[Dict[str, Any]] = []
    succeeded = 0
    failed = 0
    failures: List[str] = []
    t_start = time.perf_counter()

    print(f"Running {total_new} adaptive_v3 (optimizer_v3, beta_tilde=0.66) simulations -> {OUT_DIR}\n")

    # 1. Run (or resume) the 20 new optimizer_v3 simulations.
    run_idx = 0
    for scenario in SCENARIO_ORDER:
        spec = SCENARIOS[scenario]
        rates = spec["rates"]
        duration = int(spec["duration"])

        for seed in SEEDS:
            run_idx += 1
            shared_route_file = SHARED_ROUTES_DIR / f"{scenario}_seed{seed}.rou.xml"
            if not shared_route_file.is_file():
                msg = f"Missing shared route file: {shared_route_file}"
                print(f"[{run_idx:2d}/{total_new}] FAIL {msg}", flush=True)
                failed += 1
                failures.append(msg)
                continue

            tag = f"{scenario}_adaptive_v3_seed{seed}"
            summary_path = OUT_DIR / f"{tag}_summary.json"
            decisions_path = OUT_DIR / f"{tag}_decisions.csv"

            try:
                if summary_path.is_file():
                    with summary_path.open("r", encoding="utf-8") as fh:
                        summary = json.load(fh)
                    print(
                        f"[{run_idx:2d}/{total_new}] SKIP {tag} "
                        f"(cached | avg_wait={summary['avg_waiting_time']:.2f}s, thr={summary['throughput']})",
                        flush=True,
                    )
                else:
                    t0 = time.perf_counter()
                    controller = AdaptiveController(
                        method="optimizer_v3",
                        C=66,
                        g_min=10,
                        g_max=50,
                        yellow=3,
                        s=0.5,
                        ema_alpha=0.5,
                        max_change=None,
                    )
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
                        f"[{run_idx:2d}/{total_new}] DONE {tag} in {elapsed:.1f}s "
                        f"(avg_wait={summary['avg_waiting_time']:.2f}s, "
                        f"avg_q={summary['avg_queue_length']:.2f}, thr={summary['throughput']})",
                        flush=True,
                    )
                rows.append(_flatten_summary(scenario, "adaptive_v3", seed, summary, decisions_path))
                succeeded += 1
            except Exception as exc:
                failed += 1
                msg = f"{tag}: {exc}"
                failures.append(msg)
                print(f"[{run_idx:2d}/{total_new}] FAIL {msg}", flush=True)

    # 2. Load cached fixed, original adaptive, and Alt A summaries.
    cached_loaded = {"fixed": 0, "adaptive": 0, "adaptive_alt_a": 0}
    for scenario in SCENARIO_ORDER:
        for seed in SEEDS:
            for ctrl, src_dir in [
                ("fixed", EXISTING_EXPERIMENTS_DIR),
                ("adaptive", EXISTING_EXPERIMENTS_DIR),
                ("adaptive_alt_a", ALT_A_DIR),
            ]:
                tag = f"{scenario}_{ctrl}_seed{seed}"
                summary_path = src_dir / f"{tag}_summary.json"
                if not summary_path.is_file():
                    msg = f"Missing cached summary: {summary_path}"
                    failures.append(msg)
                    print(f"ERROR: {msg}", flush=True)
                    continue
                with summary_path.open("r", encoding="utf-8") as fh:
                    summary = json.load(fh)
                dec_path = (src_dir / f"{tag}_decisions.csv") if ctrl != "fixed" else None
                rows.append(_flatten_summary(scenario, ctrl, seed, summary, dec_path))
                cached_loaded[ctrl] += 1

    # 3. Validate record completeness and uniqueness.
    df = pd.DataFrame(rows)
    expected_keys = {(s, c, sd) for s in SCENARIO_ORDER for c in CONTROLLER_ORDER for sd in SEEDS}
    actual_keys_list = list(zip(df["scenario"], df["controller"], df["seed"]))
    actual_keys_set = set(actual_keys_list)
    duplicates = len(actual_keys_list) - len(actual_keys_set)
    missing = sorted(expected_keys - actual_keys_set)

    print("\n=== Validation ===")
    print(f"New adaptive_v3 runs: {succeeded} succeeded, {failed} failed (expected {total_new})")
    print(
        f"Cached summaries loaded: fixed={cached_loaded['fixed']}/20, "
        f"adaptive={cached_loaded['adaptive']}/20, alt_a={cached_loaded['adaptive_alt_a']}/20"
    )
    print(f"Total rows: {len(df)} | Duplicates: {duplicates} | Missing: {len(missing)}")
    if failures:
        print("FAILURES:")
        for f in failures:
            print(f"  - {f}")
    if missing:
        print(f"MISSING: {missing}")

    # 4. Save all CSVs strictly inside results/v3_comparison/.
    df = df.sort_values(["scenario", "controller", "seed"]).reset_index(drop=True)
    df.to_csv(OUT_DIR / "all_runs.csv", index=False)

    summary_rows = []
    for scenario in SCENARIO_ORDER:
        for ctrl in CONTROLLER_ORDER:
            sub = df[(df["scenario"] == scenario) & (df["controller"] == ctrl)]
            if sub.empty:
                continue
            srow: Dict[str, Any] = {"scenario": scenario, "controller": ctrl, "n_seeds": len(sub)}
            for metric in METRICS:
                srow[f"{metric}_mean"] = round(float(sub[metric].mean()), 3)
                srow[f"{metric}_std"] = round(float(sub[metric].std(ddof=1)) if len(sub) > 1 else 0.0, 3)
            srow["mean_abs_delta_g_ns"] = round(float(sub["mean_abs_delta_g_ns"].mean()), 3)
            srow["boundary_hits_total_mean"] = round(float(sub["boundary_hits_total"].mean()), 2)
            summary_rows.append(srow)

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(OUT_DIR / "summary_table.csv", index=False)

    imp_vs_fixed_df = _build_improvement_table(df, "fixed", "adaptive_v3")
    imp_vs_fixed_df.to_csv(OUT_DIR / "improvement_vs_fixed.csv", index=False)

    imp_vs_orig_df = _build_improvement_table(df, "adaptive", "adaptive_v3")
    imp_vs_orig_df.to_csv(OUT_DIR / "improvement_vs_original_adaptive.csv", index=False)

    switching_df = summary_df[
        summary_df["controller"].isin(["adaptive", "adaptive_alt_a", "adaptive_v3"])
    ][["scenario", "controller", "n_seeds", "mean_abs_delta_g_ns", "boundary_hits_total_mean"]].copy()
    switching_df.to_csv(OUT_DIR / "switching_stability.csv", index=False)

    print("\n=== 4-Way Summary Table (mean +/- std, 5 seeds) ===")
    for _, r in summary_df.iterrows():
        print(
            f"{r['scenario']:<8} {r['controller']:<15} "
            f"Wait={r['avg_waiting_time_mean']:5.2f}+/-{r['avg_waiting_time_std']:<5.2f} "
            f"P95={r['p95_waiting_time_mean']:6.2f} "
            f"Trv={r['avg_travel_time_mean']:6.2f} "
            f"AvgQ={r['avg_queue_length_mean']:5.2f} "
            f"MaxQ={r['max_queue_length_mean']:4.1f} "
            f"Thr={r['throughput_mean']:5.1f} "
            f"|dG|={r['mean_abs_delta_g_ns']:5.2f} "
            f"Bnd={r['boundary_hits_total_mean']:4.1f}"
        )

    print("\n=== % Improvement of adaptive_v3 vs fixed (positive = better) ===")
    print(imp_vs_fixed_df.to_string(index=False))

    print("\n=== % Improvement of adaptive_v3 vs original adaptive (positive = better) ===")
    print(imp_vs_orig_df.to_string(index=False))

    elapsed_total = time.perf_counter() - t_start
    print(f"\nElapsed: {elapsed_total:.1f}s ({elapsed_total / 60.0:.2f} min)")
    print(f"Saved outputs to: {OUT_DIR}")


if __name__ == "__main__":
    main()
