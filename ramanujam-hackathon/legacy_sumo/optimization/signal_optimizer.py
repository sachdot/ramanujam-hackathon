"""Green-time split optimization for TRAFFIQ's adaptive signal controller.

Supports two transparent, explainable methods:
1. "optimizer" (default): minimizes estimated NS + EW delay using SciPy.
2. "proportional": splits the flexible green budget in proportion to demand.
"""

from typing import Dict, Tuple
import math

import numpy as np
from scipy.optimize import minimize_scalar

GROUPS = ("NS", "EW")

# Numerical tolerance for treating two integer green splits as tied in objective
# value during exhaustive evaluation of optimizer_v2 (Alternative A).
_TIE_TOL = 1e-9


def _extract_group_values(values: Dict[str, float], name: str) -> Tuple[float, float]:
    """Validate and extract non-negative finite (NS, EW) values."""
    if not isinstance(values, dict) or "NS" not in values or "EW" not in values:
        raise ValueError(f"{name} must be a dict containing 'NS' and 'EW' keys.")

    ns_val = float(values["NS"])
    ew_val = float(values["EW"])

    if math.isnan(ns_val) or math.isnan(ew_val) or math.isinf(ns_val) or math.isinf(ew_val):
        raise ValueError(f"{name} values must be finite numbers, got {values}.")
    if ns_val < 0 or ew_val < 0:
        raise ValueError(f"{name} values must be non-negative, got {values}.")

    return ns_val, ew_val


def _group_delay(
    g: float,
    q: float,
    lam: float,
    w: float,
    C: float,
    s: float,
    starvation_weight: float,
) -> float:
    """Estimated delay cost for one signal group given green duration g.

    D_i(g_i) = lambda_i * (C - g_i)^2 / (2*C)
             + C * max(0, q_i + lambda_i * C - s * g_i)
             + starvation_weight * w_i * (C - g_i)
    """
    red = C - g
    uniform_delay = lam * (red ** 2) / (2.0 * C)
    leftover_vehicles = max(0.0, q + lam * C - s * g)
    overflow_penalty = C * leftover_vehicles
    starvation_penalty = starvation_weight * w * red
    return float(uniform_delay + overflow_penalty + starvation_penalty)


def _group_delay_alt_a(
    g: float,
    q: float,
    lam: float,
    C: float,
    s: float,
) -> float:
    """Dimensionally consistent Alternative A delay per cycle (units: veh*s).

    D_i(g_i) = lambda_i * (C - g_i)^2 / 2
             + q_i * (C - g_i)
             + C * max(0, q_i + lambda_i * C - s * g_i)

    Every term has units of vehicle-seconds (veh*s) per cycle.
    No starvation penalty is included in this version.
    """
    red = C - g
    uniform_delay = lam * (red ** 2) / 2.0
    queue_red_delay = q * red
    leftover_vehicles = max(0.0, q + lam * C - s * g)
    overflow_penalty = C * leftover_vehicles
    return float(uniform_delay + queue_red_delay + overflow_penalty)


def _group_delay_v3(
    g: float,
    q: float,
    lam: float,
    w: float,
    C: float,
    s: float,
    beta_tilde: float = 0.66,
) -> float:
    """Dimensionally consistent v3 delay per cycle with fairness term (units: veh*s).

    D_i(g) = lambda_i * (C - g)^2 / 2
           + q_i * (C - g)
           + C * max(0, q_i + lambda_i * C - s * g)
           + beta_tilde * w_i * (C - g) / C

    Every term has units of vehicle-seconds (veh*s) per cycle.
    beta_tilde = 0.66 is preselected a priori from 0.01 * C (0.01 * 66 = 0.66).
    """
    red = C - g
    uniform_delay = lam * (red ** 2) / 2.0
    queue_red_delay = q * red
    leftover_vehicles = max(0.0, q + lam * C - s * g)
    overflow_penalty = C * leftover_vehicles
    fairness_penalty = beta_tilde * w * (red / C)
    return float(uniform_delay + queue_red_delay + overflow_penalty + fairness_penalty)


def optimize_green_split(
    q: Dict[str, float],
    lam: Dict[str, float],
    w: Dict[str, float],
    C: float = 66,
    L: float = 6,
    g_min: int = 10,
    g_max: int = 50,
    s: float = 0.5,
    method: str = "optimizer",
    starvation_weight: float = 0.01,
) -> Tuple[int, int]:
    """Compute integer green durations (g_NS, g_EW) for one signal cycle.

    Inputs:
        q: Halting vehicles per combined two-approach group, e.g. {"NS": 6, "EW": 2}.
        lam: Arrival rate (veh/s) per combined group, e.g. {"NS": 0.25, "EW": 0.10}.
        w: Accumulated waiting time (veh*s) per combined group, e.g. {"NS": 120.0, "EW": 30.0}.
            Unused by method="optimizer_v2".
        C: Total cycle length in seconds (default 66).
        L: Total lost/yellow time per cycle in seconds (default 6).
        g_min: Minimum green time per group in seconds (default 10).
        g_max: Maximum green time per group in seconds (default 50).
        s: Effective saturation flow rate in veh/s for the combined two-approach
            group (default 0.5; consistent with measured default 70/15/15 group
            rates of ~0.487 NS / ~0.477 EW veh/s).
        method: "optimizer" (original SciPy delay minimization), "optimizer_v2"
            (Alternative A exhaustive integer evaluation in veh*s/cycle),
            "optimizer_v3" (Alternative A + dimensionless fairness term), or
            "proportional".
        starvation_weight: Heuristic weight on w_i (implicit units s^-1) used by
            "optimizer" and "proportional" only; ignored by "optimizer_v2".

    Returns:
        (g_NS, g_EW): Tuple of integer seconds with g_min <= g_i <= g_max
            and g_NS + g_EW == C - L.
    """
    if method not in {"optimizer", "optimizer_v2", "optimizer_v3", "proportional"}:
        raise ValueError(
            f"Unknown method '{method}'. Choose 'optimizer', 'optimizer_v2', 'optimizer_v3', or 'proportional'."
        )
    if C <= L or L < 0:
        raise ValueError(f"Require C > L >= 0, got C={C}, L={L}.")
    if s <= 0:
        raise ValueError(f"Saturation flow s must be positive, got {s}.")
    if starvation_weight < 0:
        raise ValueError(f"starvation_weight must be non-negative, got {starvation_weight}.")

    total_green = int(round(C - L))
    g_min_int = int(g_min)
    g_max_int = int(g_max)

    if g_min_int < 0 or g_max_int < g_min_int:
        raise ValueError(f"Invalid bounds: g_min={g_min}, g_max={g_max}.")

    # Feasible interval for g_NS such that both g_NS and g_EW = total_green - g_NS
    # remain inside [g_min, g_max].
    low = max(g_min_int, total_green - g_max_int)
    high = min(g_max_int, total_green - g_min_int)
    if low > high:
        raise ValueError(
            f"Infeasible green constraints: total_green={total_green}, "
            f"g_min={g_min_int}, g_max={g_max_int}."
        )

    q_ns, q_ew = _extract_group_values(q, "q")
    lam_ns, lam_ew = _extract_group_values(lam, "lam")
    w_ns, w_ew = _extract_group_values(w, "w")

    # Zero-traffic case: return an even split (30, 30 for default C=66, L=6).
    if (q_ns + q_ew + lam_ns + lam_ew + w_ns + w_ew) == 0.0:
        g_ns_even = total_green // 2
        return g_ns_even, total_green - g_ns_even

    if method == "proportional":
        score_ns = q_ns + lam_ns * C + starvation_weight * w_ns
        score_ew = q_ew + lam_ew * C + starvation_weight * w_ew
        total_score = score_ns + score_ew

        if total_score <= 0.0 or not np.isfinite(total_score):
            g_ns_even = total_green // 2
            return g_ns_even, total_green - g_ns_even

        flexible_green = max(0, total_green - 2 * g_min_int)
        raw_g_ns = g_min_int + flexible_green * (score_ns / total_score)
        g_ns_int = int(np.clip(round(raw_g_ns), low, high))
        return g_ns_int, total_green - g_ns_int

    if method == "optimizer_v2":
        # Exhaustive integer evaluation guarantees the global optimum across
        # every valid split g_NS in [low, high] with g_EW = total_green - g_NS.
        midpoint = total_green / 2.0
        best_g_ns = int(low)
        best_obj = float("inf")

        for g_ns_cand in range(low, high + 1):
            g_ew_cand = total_green - g_ns_cand
            obj = (
                _group_delay_alt_a(float(g_ns_cand), q_ns, lam_ns, float(C), float(s))
                + _group_delay_alt_a(float(g_ew_cand), q_ew, lam_ew, float(C), float(s))
            )
            is_better = obj < best_obj - _TIE_TOL
            is_tie = abs(obj - best_obj) <= _TIE_TOL
            closer_to_mid = abs(g_ns_cand - midpoint) < abs(best_g_ns - midpoint)
            if is_better or (is_tie and closer_to_mid):
                best_obj = obj
                best_g_ns = g_ns_cand

        return int(best_g_ns), int(total_green - best_g_ns)

    if method == "optimizer_v3":
        # Exhaustive integer evaluation over [low, high] with deterministic
        # tie-breaking toward midpoint (30/30).
        midpoint = total_green / 2.0
        best_g_ns = int(low)
        best_obj = float("inf")

        for g_ns_cand in range(low, high + 1):
            g_ew_cand = total_green - g_ns_cand
            obj = (
                _group_delay_v3(float(g_ns_cand), q_ns, lam_ns, w_ns, float(C), float(s))
                + _group_delay_v3(float(g_ew_cand), q_ew, lam_ew, w_ew, float(C), float(s))
            )
            is_better = obj < best_obj - _TIE_TOL
            is_tie = abs(obj - best_obj) <= _TIE_TOL
            closer_to_mid = abs(g_ns_cand - midpoint) < abs(best_g_ns - midpoint)
            if is_better or (is_tie and closer_to_mid):
                best_obj = obj
                best_g_ns = g_ns_cand

        return int(best_g_ns), int(total_green - best_g_ns)

    # method == "optimizer": minimize D_NS(g_NS) + D_EW(total_green - g_NS).
    def total_delay(g_ns_val: float) -> float:
        g_ew_val = total_green - g_ns_val
        d_ns = _group_delay(g_ns_val, q_ns, lam_ns, w_ns, float(C), float(s), starvation_weight)
        d_ew = _group_delay(g_ew_val, q_ew, lam_ew, w_ew, float(C), float(s), starvation_weight)
        return d_ns + d_ew

    res = minimize_scalar(total_delay, bounds=(low, high), method="bounded")
    g_cont = float(res.x) if res.success and np.isfinite(res.x) else (total_green / 2.0)

    # Check nearby integers, bounds, and the two piecewise kink points where
    # leftover queue hits zero so we never miss the discrete global minimum.
    candidates = {
        low,
        high,
        total_green // 2,
        int(np.clip(math.floor(g_cont), low, high)),
        int(np.clip(math.ceil(g_cont), low, high)),
        int(np.clip(round(g_cont), low, high)),
    }
    kink_ns = (q_ns + lam_ns * C) / s
    kink_ew_as_ns = total_green - (q_ew + lam_ew * C) / s
    for kink in (kink_ns, kink_ew_as_ns):
        if np.isfinite(kink):
            candidates.add(int(np.clip(math.floor(kink), low, high)))
            candidates.add(int(np.clip(math.ceil(kink), low, high)))

    best_g_ns = min(sorted(candidates), key=total_delay)
    best_g_ew = total_green - best_g_ns
    return int(best_g_ns), int(best_g_ew)
