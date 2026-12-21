r"""Combine seeds 1-5 (from results/all_runs.csv) with seeds 6-10
(from results/seeds_6_10/all_runs.csv) and compute paired statistics:
    - mean fixed, mean adaptive
    - mean paired % improvement
    - bootstrap 95% CI of mean paired % improvement (10,000 resamples, fixed seed)
    - Wilcoxon signed-rank p-value (scipy)
    - seed win count out of 10
    - flag any metric whose 95% CI includes 0

Saves:
    - results/seed_statistics/seed_statistics.csv
    - docs/seed_statistics.md

Run from the TRAFFIQ root directory:
    .\.venv\Scripts\python.exe -m evaluation.seed_statistics
"""

from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from simulation.runner import RESULTS_DIR

SEEDS_1_5_CSV = RESULTS_DIR / "all_runs.csv"
SEEDS_6_10_CSV = RESULTS_DIR / "seeds_6_10" / "all_runs.csv"
OUT_DIR = RESULTS_DIR / "seed_statistics"
OUT_CSV = OUT_DIR / "seed_statistics.csv"
OUT_MD = Path(__file__).resolve().parent.parent / "docs" / "seed_statistics.md"

MAIN_SCENARIOS = ["normal", "heavy", "unequal", "surge"]
METRICS = {
    "avg_waiting_time": True,   # lower is better
    "p95_waiting_time": True,
    "avg_travel_time": True,
    "avg_queue_length": True,
    "max_queue_length": True,
    "throughput": False,        # higher is better
}

N_BOOTSTRAP = 10_000
BOOTSTRAP_SEED = 2026


def _paired_pct_improvements(
    base_vals: np.ndarray, cand_vals: np.ndarray, lower_is_better: bool
) -> np.ndarray:
    if lower_is_better:
        return ((base_vals - cand_vals) / base_vals) * 100.0
    return ((cand_vals - base_vals) / base_vals) * 100.0


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    df_1_5 = pd.read_csv(SEEDS_1_5_CSV)
    df_1_5 = df_1_5[df_1_5["controller"].isin(["fixed", "adaptive"])].copy()
    df_6_10 = pd.read_csv(SEEDS_6_10_CSV)
    df = pd.concat([df_1_5, df_6_10], ignore_index=True)

    rng = np.random.default_rng(BOOTSTRAP_SEED)
    rows: List[Dict[str, Any]] = []

    for scenario in MAIN_SCENARIOS:
        f_sub = (
            df[(df["scenario"] == scenario) & (df["controller"] == "fixed")]
            .set_index("seed")
            .sort_index()
        )
        a_sub = (
            df[(df["scenario"] == scenario) & (df["controller"] == "adaptive")]
            .set_index("seed")
            .sort_index()
        )
        common_seeds = f_sub.index.intersection(a_sub.index)

        for metric, lower_is_better in METRICS.items():
            f_vals = f_sub.loc[common_seeds, metric].to_numpy(dtype=float)
            a_vals = a_sub.loc[common_seeds, metric].to_numpy(dtype=float)
            pct = _paired_pct_improvements(f_vals, a_vals, lower_is_better)

            n = len(pct)
            mean_pct = float(pct.mean())
            boot_indices = rng.integers(0, n, size=(N_BOOTSTRAP, n))
            boot_means = pct[boot_indices].mean(axis=1)
            ci_low = float(np.percentile(boot_means, 2.5))
            ci_high = float(np.percentile(boot_means, 97.5))
            ci_includes_zero = bool(ci_low <= 0.0 <= ci_high)

            # Wilcoxon signed-rank test on paired differences (handle all-zero edge case).
            diffs = f_vals - a_vals if lower_is_better else a_vals - f_vals
            if np.allclose(diffs, 0.0):
                p_val = 1.0
            else:
                res = wilcoxon(diffs, zero_method="wilcox", alternative="two-sided")
                p_val = float(res.pvalue)

            wins = int((diffs > 0.0).sum())

            rows.append(
                {
                    "scenario": scenario,
                    "metric": metric,
                    "n_seeds": n,
                    "mean_fixed": round(float(f_vals.mean()), 3),
                    "mean_adaptive": round(float(a_vals.mean()), 3),
                    "mean_paired_pct_improvement": round(mean_pct, 2),
                    "ci95_low": round(ci_low, 2),
                    "ci95_high": round(ci_high, 2),
                    "ci_includes_zero": ci_includes_zero,
                    "wilcoxon_p": round(p_val, 5),
                    "wins_out_of_n": f"{wins}/{n}",
                }
            )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT_CSV, index=False)

    # Write Markdown summary report.
    md_lines = [
        "# Paired Seed Statistics (Seeds 1–10: `fixed` vs `adaptive`)",
        "",
        f"Combined from `results/all_runs.csv` (seeds 1–5) and `results/seeds_6_10/all_runs.csv` (seeds 6–10).  ",
        f"Bootstrap 95% CI uses **{N_BOOTSTRAP:,} resamples** (`rng_seed={BOOTSTRAP_SEED}`).  ",
        "Positive `% improvement` means `adaptive` is **better** than `fixed`.",
        "",
        "| Scenario | Metric | Mean Fixed | Mean Adaptive | Mean Paired % Imp | 95% Bootstrap CI | CI Includes 0? | Wilcoxon `p` | Wins |",
        "| --- | --- | ---: | ---: | ---: | :---: | :---: | ---: | :---: |",
    ]
    for r in rows:
        flag = "**YES**" if r["ci_includes_zero"] else "no"
        md_lines.append(
            f"| `{r['scenario']}` | `{r['metric']}` | {r['mean_fixed']:.2f} | {r['mean_adaptive']:.2f} | "
            f"{r['mean_paired_pct_improvement']:+.2f}% | [{r['ci95_low']:+.2f}%, {r['ci95_high']:+.2f}%] | "
            f"{flag} | {r['wilcoxon_p']:.5f} | {r['wins_out_of_n']} |"
        )

    md_lines.extend([
        "",
        "## Honest Interpretation",
        "",
        "- Any row marked **YES** under `CI Includes 0?` is **not statistically distinguishable from zero** at the 95% level with `n = 10` paired seeds.",
        "- Uncorrected Wilcoxon `p`-values are shown alongside bootstrap CIs for transparency (no multiple-comparison correction applied).",
        "",
    ])
    OUT_MD.write_text("\n".join(md_lines), encoding="utf-8")

    print("\n=== Paired Seed Statistics (10 seeds, fixed vs adaptive) ===")
    header = (
        f"{'Scenario':<8} {'Metric':<18} {'Fixed':>7} {'Adapt':>7} {'Imp%':>8} "
        f"{'95% CI':>19} {'0inCI':>6} {'p-val':>8} {'Wins':>6}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        ci_str = f"[{r['ci95_low']:+6.2f}, {r['ci95_high']:+6.2f}]"
        flag = "YES" if r["ci_includes_zero"] else "no"
        print(
            f"{r['scenario']:<8} {r['metric']:<18} {r['mean_fixed']:>7.2f} {r['mean_adaptive']:>7.2f} "
            f"{r['mean_paired_pct_improvement']:>+7.2f}% {ci_str:>19} {flag:>6} "
            f"{r['wilcoxon_p']:>8.5f} {r['wins_out_of_n']:>6}"
        )

    print(f"\nSaved: {OUT_CSV}")
    print(f"Saved: {OUT_MD}")


if __name__ == "__main__":
    main()
