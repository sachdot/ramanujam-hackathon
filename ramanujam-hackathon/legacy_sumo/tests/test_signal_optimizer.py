"""Unit tests for optimization/signal_optimizer.py."""

import math
import random

import pytest

from optimization.signal_optimizer import (
    _group_delay_alt_a,
    _group_delay_v3,
    optimize_green_split,
)


@pytest.mark.parametrize("method", ["optimizer", "optimizer_v2", "optimizer_v3", "proportional"])
def test_zero_traffic_returns_even_split(method):
    g_ns, g_ew = optimize_green_split(
        q={"NS": 0, "EW": 0},
        lam={"NS": 0.0, "EW": 0.0},
        w={"NS": 0.0, "EW": 0.0},
        C=66,
        L=6,
        g_min=10,
        g_max=50,
        s=0.5,
        method=method,
    )
    assert (g_ns, g_ew) == (30, 30)


@pytest.mark.parametrize("method", ["optimizer", "optimizer_v2", "optimizer_v3", "proportional"])
def test_heavy_ns_light_ew_prefers_ns(method):
    g_ns, g_ew = optimize_green_split(
        q={"NS": 18, "EW": 2},
        lam={"NS": 0.35, "EW": 0.05},
        w={"NS": 400.0, "EW": 20.0},
        C=66,
        L=6,
        g_min=10,
        g_max=50,
        s=0.5,
        method=method,
    )
    assert g_ns > g_ew
    assert g_ns + g_ew == 60
    assert 10 <= g_ns <= 50
    assert 10 <= g_ew <= 50


@pytest.mark.parametrize("method", ["optimizer", "optimizer_v2", "optimizer_v3", "proportional"])
def test_constraints_hold_for_1000_random_inputs(method):
    rng = random.Random(2026)

    for _ in range(1000):
        q = {"NS": rng.randint(0, 60), "EW": rng.randint(0, 60)}
        lam = {"NS": rng.uniform(0.0, 1.0), "EW": rng.uniform(0.0, 1.0)}
        w = {"NS": rng.uniform(0.0, 5000.0), "EW": rng.uniform(0.0, 5000.0)}

        g_ns, g_ew = optimize_green_split(
            q=q,
            lam=lam,
            w=w,
            C=66,
            L=6,
            g_min=10,
            g_max=50,
            s=0.5,
            method=method,
        )

        assert isinstance(g_ns, int)
        assert isinstance(g_ew, int)
        assert not math.isnan(g_ns) and not math.isnan(g_ew)
        assert 10 <= g_ns <= 50
        assert 10 <= g_ew <= 50
        assert g_ns + g_ew == 60


@pytest.mark.parametrize("method", ["optimizer", "optimizer_v2", "optimizer_v3", "proportional"])
def test_extreme_inputs_produce_no_nan_and_valid_bounds(method):
    extreme_cases = [
        ({"NS": 1_000_000, "EW": 0}, {"NS": 100.0, "EW": 0.0}, {"NS": 1e9, "EW": 0.0}),
        ({"NS": 0, "EW": 1_000_000}, {"NS": 0.0, "EW": 100.0}, {"NS": 0.0, "EW": 1e9}),
        ({"NS": 1e9, "EW": 1e9}, {"NS": 1e4, "EW": 1e4}, {"NS": 1e9, "EW": 1e9}),
        ({"NS": 0, "EW": 0}, {"NS": 1e-12, "EW": 0.0}, {"NS": 0.0, "EW": 0.0}),
    ]

    for q, lam, w in extreme_cases:
        g_ns, g_ew = optimize_green_split(q=q, lam=lam, w=w, method=method)
        assert isinstance(g_ns, int) and isinstance(g_ew, int)
        assert not math.isnan(g_ns) and not math.isnan(g_ew)
        assert 10 <= g_ns <= 50
        assert 10 <= g_ew <= 50
        assert g_ns + g_ew == 60


# --- Alternative A (optimizer_v2) mathematical unit tests ---


def test_alt_a_group_delay_hand_calculated():
    # g=30, q=10, lam=0.2, C=66, s=0.5
    # red = 36
    # uniform = 0.2 * 36^2 / 2 = 129.6 veh*s
    # queue_red = 10 * 36 = 360.0 veh*s
    # leftover = max(0, 10 + 0.2*66 - 0.5*30) = max(0, 10 + 13.2 - 15) = 8.2 veh
    # overflow = 66 * 8.2 = 541.2 veh*s
    # total = 129.6 + 360.0 + 541.2 = 1030.8 veh*s
    val = _group_delay_alt_a(g=30.0, q=10.0, lam=0.2, C=66.0, s=0.5)
    assert val == pytest.approx(1030.8)


def test_alt_a_matches_exhaustive_integer_optimum():
    rng = random.Random(123)
    for _ in range(100):
        q = {"NS": rng.randint(0, 50), "EW": rng.randint(0, 50)}
        lam = {"NS": rng.uniform(0.0, 0.8), "EW": rng.uniform(0.0, 0.8)}
        w = {"NS": rng.uniform(0.0, 2000.0), "EW": rng.uniform(0.0, 2000.0)}

        g_ns, g_ew = optimize_green_split(
            q=q, lam=lam, w=w, C=66, L=6, g_min=10, g_max=50, s=0.5, method="optimizer_v2"
        )
        chosen_obj = (
            _group_delay_alt_a(g_ns, q["NS"], lam["NS"], 66.0, 0.5)
            + _group_delay_alt_a(g_ew, q["EW"], lam["EW"], 66.0, 0.5)
        )
        brute_min = min(
            _group_delay_alt_a(g, q["NS"], lam["NS"], 66.0, 0.5)
            + _group_delay_alt_a(60 - g, q["EW"], lam["EW"], 66.0, 0.5)
            for g in range(10, 51)
        )
        assert chosen_obj == pytest.approx(brute_min, abs=1e-9)


def test_alt_a_independent_of_waiting_time_w():
    q = {"NS": 14, "EW": 6}
    lam = {"NS": 0.28, "EW": 0.14}
    split_a = optimize_green_split(q=q, lam=lam, w={"NS": 0.0, "EW": 0.0}, method="optimizer_v2")
    split_b = optimize_green_split(q=q, lam=lam, w={"NS": 5000.0, "EW": 10.0}, method="optimizer_v2")
    split_c = optimize_green_split(q=q, lam=lam, w={"NS": 10.0, "EW": 5000.0}, method="optimizer_v2")
    assert split_a == split_b == split_c


def test_alt_a_balanced_symmetry_tie_breaks_to_30_30():
    # Equal q and lam (even with unequal w and even when multiple splits tie on
    # the linear overflow slope with lam=0) must return (30, 30).
    cases = [
        ({"NS": 10, "EW": 10}, {"NS": 0.2, "EW": 0.2}, {"NS": 1000.0, "EW": 0.0}),
        ({"NS": 30, "EW": 30}, {"NS": 0.0, "EW": 0.0}, {"NS": 0.0, "EW": 900.0}),
        ({"NS": 0, "EW": 0}, {"NS": 0.3, "EW": 0.3}, {"NS": 50.0, "EW": 200.0}),
    ]
    for q, lam, w in cases:
        g_ns, g_ew = optimize_green_split(q=q, lam=lam, w=w, method="optimizer_v2")
        assert (g_ns, g_ew) == (30, 30)


# --- optimizer_v3 (Alternative A + fairness) unit tests ---


def test_v3_group_delay_hand_calculated():
    # g=30, q=10, lam=0.2, w=500, C=66, s=0.5, beta_tilde=0.66
    # red = 36
    # alt_a_base = 1030.8 veh*s
    # fairness = 0.66 * 500 * (36 / 66) = 180.0 veh*s
    # total = 1030.8 + 180.0 = 1210.8 veh*s
    val = _group_delay_v3(g=30.0, q=10.0, lam=0.2, w=500.0, C=66.0, s=0.5, beta_tilde=0.66)
    assert val == pytest.approx(1210.8)


def test_v3_matches_exhaustive_integer_optimum():
    rng = random.Random(456)
    for _ in range(100):
        q = {"NS": rng.randint(0, 50), "EW": rng.randint(0, 50)}
        lam = {"NS": rng.uniform(0.0, 0.8), "EW": rng.uniform(0.0, 0.8)}
        w = {"NS": rng.uniform(0.0, 2000.0), "EW": rng.uniform(0.0, 2000.0)}

        g_ns, g_ew = optimize_green_split(
            q=q, lam=lam, w=w, C=66, L=6, g_min=10, g_max=50, s=0.5, method="optimizer_v3"
        )
        assert 10 <= g_ns <= 50 and 10 <= g_ew <= 50 and g_ns + g_ew == 60
        chosen_obj = (
            _group_delay_v3(g_ns, q["NS"], lam["NS"], w["NS"], 66.0, 0.5)
            + _group_delay_v3(g_ew, q["EW"], lam["EW"], w["EW"], 66.0, 0.5)
        )
        brute_min = min(
            _group_delay_v3(g, q["NS"], lam["NS"], w["NS"], 66.0, 0.5)
            + _group_delay_v3(60 - g, q["EW"], lam["EW"], w["EW"], 66.0, 0.5)
            for g in range(10, 51)
        )
        assert chosen_obj == pytest.approx(brute_min, abs=1e-9)


def test_v3_fairness_and_symmetry():
    q = {"NS": 10, "EW": 10}
    lam = {"NS": 0.2, "EW": 0.2}

    # 1. Equal q, lam, and w -> exact 30/30
    assert optimize_green_split(q=q, lam=lam, w={"NS": 200.0, "EW": 200.0}, method="optimizer_v3") == (30, 30)

    # 2. Greater NS waiting must not produce less NS green than EW
    g_ns, g_ew = optimize_green_split(q=q, lam=lam, w={"NS": 300.0, "EW": 100.0}, method="optimizer_v3")
    assert g_ns >= g_ew and g_ns + g_ew == 60

    # 3. Large NS waiting-time advantage must shift green toward NS (> 30)
    g_ns_big, g_ew_big = optimize_green_split(q=q, lam=lam, w={"NS": 2000.0, "EW": 0.0}, method="optimizer_v3")
    assert g_ns_big > 30 and g_ns_big > g_ew_big and g_ns_big + g_ew_big == 60
