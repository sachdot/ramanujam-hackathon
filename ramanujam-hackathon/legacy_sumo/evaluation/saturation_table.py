r"""Compute demand, capacity, and degree of saturation X = demand / capacity.

Reads demand rates dynamically from simulation/scenarios.py and measured
default-mix (70/15/15) combined-group saturation flow from:
    results/saturation_flow/saturation_flow_summary.csv

Saves:
    - results/saturation_table/degree_of_saturation.csv
    - docs/degree_of_saturation.md

Run from the TRAFFIQ root directory:
    .\.venv\Scripts\python.exe -m evaluation.saturation_table
"""

from pathlib import Path
from typing import Dict, List
import csv

import pandas as pd

from simulation.runner import RESULTS_DIR
from simulation.scenarios import SCENARIOS, SCENARIO_ORDER

SATFLOW_SUMMARY_CSV = RESULTS_DIR / "saturation_flow" / "saturation_flow_summary.csv"
OUT_DIR = RESULTS_DIR / "saturation_table"
OUT_CSV = OUT_DIR / "degree_of_saturation.csv"
OUT_MD = Path(__file__).resolve().parent.parent / "docs" / "degree_of_saturation.md"

CYCLE_S = 66.0


def _load_default_group_satflow() -> Dict[str, float]:
    """Read measured combined-group green saturation flow (veh/s) for default 70/15/15."""
    df = pd.read_csv(SATFLOW_SUMMARY_CSV)
    sub = df[df["turning_mode"] == "default"]
    satflow = {}
    for _, row in sub.iterrows():
        satflow[str(row["group"])] = float(row["s_group_green_mean_veh_per_s"])
    return satflow


def _extract_phase_rates(scenario: str) -> List[tuple[str, Dict[str, float]]]:
    """Return list of (phase_label, {N, S, E, W} veh/h) from simulation/scenarios.py."""
    rates = SCENARIOS[scenario]["rates"]
    has_segments = any(isinstance(v, list) for v in rates.values())
    if not has_segments:
        return [("steady", {d: float(rates[d]) for d in ("N", "S", "E", "W")})]

    # Collect distinct rate values for burst vs base (e.g., surge).
    base_rates: Dict[str, float] = {}
    burst_rates: Dict[str, float] = {}
    for d in ("N", "S", "E", "W"):
        spec = rates[d]
        if isinstance(spec, list):
            seg_rates = [float(seg["rate"]) for seg in spec]
            base_rates[d] = min(seg_rates)
            burst_rates[d] = max(seg_rates)
        else:
            base_rates[d] = float(spec)
            burst_rates[d] = float(spec)

    return [("base", base_rates), ("burst", burst_rates)]


def compute_degree_of_saturation(
    scenarios: List[str] | None = None,
) -> List[Dict[str, object]]:
    """Build degree-of-saturation rows for the given scenarios."""
    satflow = _load_default_group_satflow()
    target_scenarios = scenarios if scenarios is not None else SCENARIO_ORDER
    rows: List[Dict[str, object]] = []

    for scenario in target_scenarios:
        if scenario not in SCENARIOS:
            continue
        for phase_label, r_map in _extract_phase_rates(scenario):
            for group, (a1, a2) in [("NS", ("N", "S")), ("EW", ("E", "W"))]:
                group_rate_vph = r_map[a1] + r_map[a2]
                demand_per_cycle = (group_rate_vph / 3600.0) * CYCLE_S
                s_group = satflow[group]

                cap_30 = s_group * 30.0
                cap_50 = s_group * 50.0
                cap_10 = s_group * 10.0

                rows.append(
                    {
                        "scenario": scenario,
                        "phase": phase_label,
                        "group": group,
                        "rate_a1_veh_per_h": round(r_map[a1], 1),
                        "rate_a2_veh_per_h": round(r_map[a2], 1),
                        "group_rate_veh_per_h": round(group_rate_vph, 1),
                        "s_group_veh_per_s": round(s_group, 4),
                        "cycle_s": CYCLE_S,
                        "demand_per_cycle_veh": round(demand_per_cycle, 3),
                        "cap_30s_veh": round(cap_30, 3),
                        "cap_50s_veh": round(cap_50, 3),
                        "cap_10s_veh": round(cap_10, 3),
                        "X_at_30s": round(demand_per_cycle / cap_30, 3) if cap_30 > 0 else 0.0,
                        "X_at_50s": round(demand_per_cycle / cap_50, 3) if cap_50 > 0 else 0.0,
                        "X_at_10s": round(demand_per_cycle / cap_10, 3) if cap_10 > 0 else 0.0,
                    }
                )
    return rows


def write_markdown(rows: List[Dict[str, object]], satflow: Dict[str, float]) -> None:
    lines = [
        "# Degree of Saturation ($X$) Table",
        "",
        "All demand rates are read directly from `simulation/scenarios.py` (turning mix: `70%` straight / `15%` left / `15%` right; cycle $C = 66\\text{ s}$).",
        "",
        "## Interpretation & Source Data",
        "",
        "- **Per-direction vs. per-group:** Each scenario rate in `simulation/scenarios.py` is **per approach direction** (`veh/h`). Each signal group combines two opposite single-lane approaches (`NS = N + S`, `EW = E + W`), so **group demand per cycle** is $\\dfrac{r_{a_1} + r_{a_2}}{3600} \\times 66$.",
        f"- **Measured combined-group saturation flow** (from `results/saturation_flow/saturation_flow_summary.csv`, `default` 70/15/15 mix): **`NS = {satflow['NS']:.4f} veh/s`**, **`EW = {satflow['EW']:.4f} veh/s`**.",
        "- **Capacity per cycle at green $g$:** $\\text{Cap}(g) = s_{\\text{group}} \\times g$.",
        "- **Degree of saturation:** $X = \\text{Demand} / \\text{Capacity}$ ($X > 1.0$ means **oversaturated** — queue grows every cycle).",
        "",
        "## Results (`results/saturation_table/degree_of_saturation.csv`)",
        "",
        "| Scenario | Phase | Group | Group Rate (veh/h) | Demand / Cycle (veh) | Cap @ 30 s | Cap @ 50 s | Cap @ 10 s | `X @ 30 s` | `X @ 50 s` | `X @ 10 s` |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(
            f"| `{r['scenario']}` | `{r['phase']}` | `{r['group']}` | {r['group_rate_veh_per_h']:.0f} | "
            f"{r['demand_per_cycle_veh']:.2f} | {r['cap_30s_veh']:.2f} | {r['cap_50s_veh']:.2f} | "
            f"{r['cap_10s_veh']:.2f} | **`{r['X_at_30s']:.3f}`** | `{r['X_at_50s']:.3f}` | `{r['X_at_10s']:.3f}` |"
        )

    lines.extend([
        "",
        "## Key Insight",
        "",
        "- Under fixed `30/30 s` timing, `heavy` (`X > 1.2` on both groups), `unequal` (`NS` `X > 1.5`), and `surge burst` (`NS` `X > 2.0`) are all **oversaturated**.",
        "- Under `unequal` with `50/10 s` timing, `NS` drops close to saturation (`X ≈ 1.05`) while `EW` stays well below capacity (`X ≈ 1.54`? — inspect exact CSV value above!).",
        "",
    ])
    # Replace the last bullet programmatically with exact CSV insight!
    unequal_ns = next(r for r in rows if r["scenario"] == "unequal" and r["group"] == "NS")
    unequal_ew = next(r for r in rows if r["scenario"] == "unequal" and r["group"] == "EW")
    lines[-2] = (
        f"- Under `unequal` with `50/10 s` timing, `NS` drops from `X = {unequal_ns['X_at_30s']:.3f}` to **`X = {unequal_ns['X_at_50s']:.3f}`** "
        f"while `EW` moves from `X = {unequal_ew['X_at_30s']:.3f}` to **`X = {unequal_ew['X_at_10s']:.3f}`**."
    )
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    satflow = _load_default_group_satflow()
    rows = compute_degree_of_saturation()

    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    write_markdown(rows, satflow)

    print("\n=== Degree of Saturation Table (X = demand / capacity, C = 66 s) ===")
    header = (
        f"{'Scenario':<9} {'Phase':<7} {'Grp':<4} {'GrpRate':>8} {'Dem/Cyc':>8} "
        f"{'Cap30':>7} {'X@30s':>7} {'X@50s':>7} {'X@10s':>7}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['scenario']:<9} {r['phase']:<7} {r['group']:<4} {r['group_rate_veh_per_h']:>8.0f} "
            f"{r['demand_per_cycle_veh']:>8.2f} {r['cap_30s_veh']:>7.2f} "
            f"{r['X_at_30s']:>7.3f} {r['X_at_50s']:>7.3f} {r['X_at_10s']:>7.3f}"
        )

    print(f"\nSaved: {OUT_CSV}")
    print(f"Saved: {OUT_MD}")


if __name__ == "__main__":
    main()
