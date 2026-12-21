"""Pure, tested metric aggregation helpers used by the TRAFFIQ dashboard and reports."""

from pathlib import Path
from typing import Dict, List, Union

import pandas as pd

DEFAULT_METRICS: List[str] = [
    "avg_waiting_time",
    "p95_waiting_time",
    "max_vehicle_wait",
    "avg_travel_time",
    "avg_queue_length",
    "max_queue_length",
    "throughput",
]


def load_runs(path: Union[str, Path]) -> pd.DataFrame:
    """Load an experiment runs CSV into a DataFrame."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"data not found: {file_path}")
    return pd.read_csv(file_path)


def percent_change(base: float, new: float, lower_is_better: bool = True) -> float:
    """Return signed % improvement of `new` relative to `base` (positive = better).

    Returns 0.0 when `base` is 0 to avoid division-by-zero errors.
    """
    if base == 0:
        return 0.0
    if lower_is_better:
        return float(((base - new) / base) * 100.0)
    return float(((new - base) / base) * 100.0)


def summarize(df: pd.DataFrame, metrics: List[str] | None = None) -> pd.DataFrame:
    """Compute per-(scenario, controller) count, mean, and sample std for each metric."""
    metric_cols = [m for m in (metrics or DEFAULT_METRICS) if m in df.columns]
    rows: List[Dict[str, object]] = []

    for (scenario, controller), sub in df.groupby(["scenario", "controller"], sort=False):
        row: Dict[str, object] = {
            "scenario": scenario,
            "controller": controller,
            "n_seeds": int(len(sub)),
        }
        for col in metric_cols:
            row[f"{col}_mean"] = float(sub[col].mean())
            row[f"{col}_std"] = float(sub[col].std(ddof=1)) if len(sub) > 1 else 0.0
        rows.append(row)

    return pd.DataFrame(rows)


def paired_improvement(
    df: pd.DataFrame,
    baseline: str,
    candidate: str,
    metric: str,
    lower_is_better: bool = True,
) -> pd.DataFrame:
    """Compute seed-paired % improvement of `candidate` vs `baseline` per scenario."""
    rows: List[Dict[str, object]] = []

    for scenario, scen_df in df.groupby("scenario", sort=False):
        b_sub = scen_df[scen_df["controller"] == baseline].set_index("seed")
        c_sub = scen_df[scen_df["controller"] == candidate].set_index("seed")
        common = b_sub.index.intersection(c_sub.index)
        if len(common) == 0:
            continue

        pct_vals = [
            percent_change(
                float(b_sub.loc[s, metric]),
                float(c_sub.loc[s, metric]),
                lower_is_better=lower_is_better,
            )
            for s in common
        ]
        wins = sum(1 for v in pct_vals if v > 0.0)
        b_mean = float(b_sub.loc[common, metric].mean())
        c_mean = float(c_sub.loc[common, metric].mean())

        rows.append(
            {
                "scenario": scenario,
                "metric": metric,
                "baseline": baseline,
                "candidate": candidate,
                "n_seeds": int(len(common)),
                "mean_baseline": b_mean,
                "mean_candidate": c_mean,
                "mean_paired_pct_improvement": float(sum(pct_vals) / len(pct_vals)),
                "wins": int(wins),
            }
        )

    return pd.DataFrame(rows)
