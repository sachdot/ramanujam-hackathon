"""Unit tests for saturation-flow rate calculations in evaluation/measure_saturation_flow.py."""

import pytest

from evaluation.measure_saturation_flow import (
    _finalize_phase,
    summarize_measurements,
)


def _make_record(
    *,
    turning_mode: str = "straight",
    seed: int = 1,
    cycle: int = 3,
    group: str = "NS",
    green_duration_s: int = 30,
    yellow_duration_s: int = 3,
    crossings_a1_green: int = 14,
    crossings_a2_green: int = 15,
    crossings_a1_yellow: int = 1,
    crossings_a2_yellow: int = 0,
    queue_start: int = 20,
    queue_end: int = 5,
    min_queue: int = 5,
) -> dict:
    return {
        "turning_mode": turning_mode,
        "seed": seed,
        "cycle": cycle,
        "group": group,
        "green_start_t": 132,
        "green_end_t": 132 + green_duration_s,
        "green_duration_s": green_duration_s,
        "yellow_duration_s": yellow_duration_s,
        "crossings_a1_green": crossings_a1_green,
        "crossings_a2_green": crossings_a2_green,
        "crossings_a1_yellow": crossings_a1_yellow,
        "crossings_a2_yellow": crossings_a2_yellow,
        "queue_start_a1": queue_start,
        "queue_start_a2": queue_start,
        "queue_end_a1": queue_end,
        "queue_end_a2": queue_end,
        "min_queue_green_a1": min_queue,
        "min_queue_green_a2": min_queue,
    }


def test_green_yellow_and_combined_rates():
    # Green: 29 / 30 s; Yellow: 1 / 3 s; Combined: 30 / 33 s
    rec = _finalize_phase(
        _make_record(
            green_duration_s=30,
            yellow_duration_s=3,
            crossings_a1_green=14,
            crossings_a2_green=15,
            crossings_a1_yellow=1,
            crossings_a2_yellow=0,
        ),
        warmup_cycles=2,
    )
    assert rec["s_group_green_veh_per_s"] == pytest.approx(round(29 / 30, 4))
    assert rec["s_group_yellow_veh_per_s"] == pytest.approx(round(1 / 3, 4))
    assert rec["s_group_green_plus_yellow_veh_per_s"] == pytest.approx(round(30 / 33, 4))

    # Weighted-average identity: (g * s_g + y * s_y) / (g + y) == s_gy
    weighted_avg = (30 * (29 / 30) + 3 * (1 / 3)) / (30 + 3)
    assert rec["s_group_green_plus_yellow_veh_per_s"] == pytest.approx(round(weighted_avg, 4))


def test_combined_rate_lower_when_yellow_rate_lower():
    # Straight-like case: green = 29 / 30 (0.9667), yellow = 1 / 3 (0.3333)
    rec = _finalize_phase(
        _make_record(
            green_duration_s=30,
            yellow_duration_s=3,
            crossings_a1_green=14,
            crossings_a2_green=15,
            crossings_a1_yellow=1,
            crossings_a2_yellow=0,
        ),
        warmup_cycles=2,
    )
    assert rec["s_group_yellow_veh_per_s"] < rec["s_group_green_veh_per_s"]
    assert rec["s_group_green_plus_yellow_veh_per_s"] < rec["s_group_green_veh_per_s"]


def test_combined_rate_higher_when_yellow_rate_higher():
    # Default-like case: green = 14 / 30 (0.4667), yellow = 2 / 3 (0.6667)
    rec = _finalize_phase(
        _make_record(
            turning_mode="default",
            green_duration_s=30,
            yellow_duration_s=3,
            crossings_a1_green=7,
            crossings_a2_green=7,
            crossings_a1_yellow=1,
            crossings_a2_yellow=1,
        ),
        warmup_cycles=2,
    )
    assert rec["s_group_yellow_veh_per_s"] > rec["s_group_green_veh_per_s"]
    assert rec["s_group_green_plus_yellow_veh_per_s"] > rec["s_group_green_veh_per_s"]


def test_zero_yellow_duration_handled_safely():
    rec = _finalize_phase(
        _make_record(
            green_duration_s=30,
            yellow_duration_s=0,
            crossings_a1_green=15,
            crossings_a2_green=15,
            crossings_a1_yellow=0,
            crossings_a2_yellow=0,
        ),
        warmup_cycles=2,
    )
    assert rec["s_group_green_veh_per_s"] == pytest.approx(1.0)
    assert rec["s_group_yellow_veh_per_s"] == pytest.approx(0.0)
    assert rec["s_group_green_plus_yellow_veh_per_s"] == pytest.approx(1.0)


def test_zero_green_and_zero_yellow_durations_handled_safely():
    rec = _finalize_phase(
        _make_record(
            green_duration_s=0,
            yellow_duration_s=0,
            crossings_a1_green=0,
            crossings_a2_green=0,
            crossings_a1_yellow=0,
            crossings_a2_yellow=0,
        ),
        warmup_cycles=2,
    )
    assert rec["s_group_green_veh_per_s"] == pytest.approx(0.0)
    assert rec["s_group_yellow_veh_per_s"] == pytest.approx(0.0)
    assert rec["s_group_green_plus_yellow_veh_per_s"] == pytest.approx(0.0)


def test_summarize_measurements_includes_yellow_mean():
    p1 = _finalize_phase(
        _make_record(
            group="NS",
            crossings_a1_green=14,
            crossings_a2_green=15,
            crossings_a1_yellow=1,
            crossings_a2_yellow=0,
        ),
        warmup_cycles=2,
    )
    p2 = _finalize_phase(
        _make_record(
            cycle=4,
            group="NS",
            crossings_a1_green=15,
            crossings_a2_green=15,
            crossings_a1_yellow=1,
            crossings_a2_yellow=1,
        ),
        warmup_cycles=2,
    )
    summary = summarize_measurements([p1, p2])
    ns_row = next(r for r in summary if r["group"] == "NS")
    ew_row = next(r for r in summary if r["group"] == "EW")

    expected_y_mean = round((round(1 / 3, 4) + round(2 / 3, 4)) / 2, 4)
    assert ns_row["s_group_yellow_mean_veh_per_s"] == pytest.approx(expected_y_mean)
    assert ew_row["s_group_yellow_mean_veh_per_s"] == pytest.approx(0.0)
