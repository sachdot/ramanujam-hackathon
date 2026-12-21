"""Unit tests for evaluation/metrics.py using tiny inline DataFrames."""

import pandas as pd
import pytest

from evaluation.metrics import (
    load_runs,
    paired_improvement,
    percent_change,
    summarize,
)


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"scenario": "unequal", "controller": "fixed", "seed": 1, "avg_waiting_time": 100.0, "throughput": 600},
            {"scenario": "unequal", "controller": "fixed", "seed": 2, "avg_waiting_time": 80.0, "throughput": 620},
            {"scenario": "unequal", "controller": "adaptive", "seed": 1, "avg_waiting_time": 50.0, "throughput": 720},
            {"scenario": "unequal", "controller": "adaptive", "seed": 2, "avg_waiting_time": 60.0, "throughput": 744},
        ]
    )


def test_percent_change_lower_and_higher_is_better():
    # Waiting time: 100 -> 60 is +40% improvement (lower is better).
    assert percent_change(100.0, 60.0, lower_is_better=True) == pytest.approx(40.0)
    assert percent_change(60.0, 100.0, lower_is_better=True) == pytest.approx(-66.6666667, rel=1e-5)
    # Throughput: 600 -> 720 is +20% improvement (higher is better).
    assert percent_change(600.0, 720.0, lower_is_better=False) == pytest.approx(20.0)
    # Zero baseline safely returns 0.0.
    assert percent_change(0.0, 10.0, lower_is_better=True) == pytest.approx(0.0)


def test_summarize_mean_and_std():
    df = _sample_df()
    out = summarize(df, metrics=["avg_waiting_time", "throughput"])
    assert len(out) == 2

    fixed_row = out[out["controller"] == "fixed"].iloc[0]
    assert fixed_row["n_seeds"] == 2
    assert fixed_row["avg_waiting_time_mean"] == pytest.approx(90.0)
    assert fixed_row["avg_waiting_time_std"] == pytest.approx(14.1421356, rel=1e-5)
    assert fixed_row["throughput_mean"] == pytest.approx(610.0)


def test_paired_improvement_values_and_wins():
    df = _sample_df()
    wait_imp = paired_improvement(df, "fixed", "adaptive", "avg_waiting_time", lower_is_better=True)
    row = wait_imp.iloc[0]
    # seed 1: (100 - 50)/100 = +50%; seed 2: (80 - 60)/80 = +25% -> mean = +37.5%
    assert row["n_seeds"] == 2
    assert row["mean_paired_pct_improvement"] == pytest.approx(37.5)
    assert row["wins"] == 2

    thr_imp = paired_improvement(df, "fixed", "adaptive", "throughput", lower_is_better=False)
    thr_row = thr_imp.iloc[0]
    # seed 1: +20%; seed 2: +20% -> mean = +20%
    assert thr_row["mean_paired_pct_improvement"] == pytest.approx(20.0)
    assert thr_row["wins"] == 2


def test_load_runs_reads_csv_and_raises_on_missing(tmp_path):
    csv_path = tmp_path / "mini.csv"
    _sample_df().to_csv(csv_path, index=False)
    loaded = load_runs(csv_path)
    assert len(loaded) == 4

    with pytest.raises(FileNotFoundError, match="data not found"):
        load_runs(tmp_path / "missing.csv")
