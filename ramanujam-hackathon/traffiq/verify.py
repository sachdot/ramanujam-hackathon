"""Exhaustive verification of the one-cycle guarantee (slide 5).

For every allowed (M, S, U) with M, S in 0..60 and U in 0..30 we check:

1. Queue cost: g0 is a minimiser of J(g) over g = 5..25.
2. Guarantee: F(g*, R) = F(g0, R) for every R in 0..U.
     Because F(g, R) = min(M, g, R) grows linearly in R and saturates, the
     identity holds for all R <= U if and only if it holds at R = U.
3. Minimality: one slot less would fail at R = U (or g* = 5 is the floor).
4. Loss bound: for every R in 0..30, F(g0,R) - F(g*,R) <= max(0, R - U).
"""

from __future__ import annotations

from .model import (
    CAPACITY,
    G_MAX,
    G_MIN,
    main_departures,
    queue_cost,
    queue_only_split,
    safe_split,
)

QUEUE_MAX = 60
TRIPLES = (QUEUE_MAX + 1) * (QUEUE_MAX + 1) * (CAPACITY + 1)  # 115,351


def verify_all() -> dict:
    """Return counts of every check over all 115,351 triples."""
    triples = 0
    guarantee_failures = 0
    minimality_failures = 0
    cost_failures = 0
    bound_violations = 0
    tight_cases = 0

    for main_q in range(QUEUE_MAX + 1):
        for side_q in range(QUEUE_MAX + 1):
            g0 = queue_only_split(main_q, side_q)
            # 1. g0 minimizes the queue cost.
            costs = [queue_cost(g, main_q, side_q) for g in range(G_MIN, G_MAX + 1)]
            if queue_cost(g0, main_q, side_q) != min(costs):
                cost_failures += 1
            for upper_bound in range(CAPACITY + 1):
                triples += 1
                g_star = safe_split(g0, main_q, upper_bound)
                # 2. guarantee for every R <= U (checked at the tightest case R = U).
                if main_departures(g_star, main_q, upper_bound) != main_departures(g0, main_q, upper_bound):
                    guarantee_failures += 1
                # 3. minimality: g* - 1 must fail at R = U unless g* is the floor.
                if g_star > G_MIN:
                    if main_departures(g_star - 1, main_q, upper_bound) >= main_departures(g0, main_q, upper_bound):
                        minimality_failures += 1
                    else:
                        tight_cases += 1
                # 4. per-cycle loss bound over every feasible R.
                for room in range(CAPACITY + 1):
                    loss = main_departures(g0, main_q, room) - main_departures(g_star, main_q, room)
                    if loss > max(0, room - upper_bound):
                        bound_violations += 1

    return {
        "triples": triples,
        "guarantee_failures": guarantee_failures,
        "minimality_failures": minimality_failures,
        "cost_failures": cost_failures,
        "bound_violations": bound_violations,
        "tight_cases": tight_cases,
    }


def one_cycle_loss_bound(main_q: int, side_q: int, upper_bound: int) -> dict:
    """Check the per-cycle loss bound for one state over all R = 0..30."""
    g0 = queue_only_split(main_q, side_q)
    g_star = safe_split(g0, main_q, upper_bound)
    worst = 0
    for room in range(CAPACITY + 1):
        loss = main_departures(g0, main_q, room) - main_departures(g_star, main_q, room)
        worst = max(worst, loss - max(0, room - upper_bound))
    return {"g0": g0, "g_star": g_star, "worst_excess": worst, "holds": worst <= 0}


if __name__ == "__main__":
    import json

    print(json.dumps(verify_all(), indent=2))
