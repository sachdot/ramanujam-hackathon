"""Cycle-by-cycle corridor simulation for fixed, queue-only and TRAFFIQ control.

Shared inputs: for each seed we draw Poisson arrivals for both roads and one
integer sensor-error sequence for the free-space sensor. Every controller in a
paired run receives the same inputs. Pure standard library (random.Random,
Knuth Poisson sampler), so no packages are needed.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .model import (
    B_NORMAL,
    CAPACITY,
    FIXED_SPLIT,
    SLOTS,
    available_space,
    main_departures,
    queue_only_split,
    safe_split,
    sensor_reading,
    side_departures,
    space_bound,
)


@dataclass(frozen=True)
class Scenario:
    key: str
    label: str
    mean_main: float
    mean_side: float
    restricted_from: int = 0   # first restricted cycle (1-based), 0 = none
    restricted_to: int = -1    # last restricted cycle, inclusive
    release_normal: int = B_NORMAL
    release_restricted: int = 5
    cycles: int = 60
    note: str = ""
    start: tuple[int, int, int] = (0, 0, 0)  # (main queue, side queue, link occupancy)
    fixed_error: int | None = None            # set to force one sensor reading per cycle

    def release(self, cycle: int) -> int:
        """Vehicles junction B releases in this 1-based cycle."""
        if self.restricted_from and self.restricted_from <= cycle <= self.restricted_to:
            return self.release_restricted
        return self.release_normal


SCENARIOS: dict[str, Scenario] = {
    "open_road": Scenario(
        key="open_road",
        label="Open road",
        mean_main=14.0,
        mean_side=12.0,
        note="No bottleneck. Both adaptive rules should tie.",
    ),
    "bottleneck": Scenario(
        key="bottleneck",
        label="Bottleneck",
        mean_main=14.0,
        mean_side=12.0,
        restricted_from=21,
        restricted_to=32,
        release_restricted=5,
        note="Junction B releases 5 vehicles, not 20, in cycles 21-32.",
    ),
    "peak_bottleneck": Scenario(
        key="peak_bottleneck",
        label="Peak bottleneck",
        mean_main=16.0,
        mean_side=14.0,
        restricted_from=21,
        restricted_to=32,
        release_restricted=5,
        note="Same restriction with higher demand: 16 and 14 vehicles per cycle.",
    ),
}

# The deck's worked example: one cycle, M = 32, S = 22, link 23/30 occupied, sensor reads 6 (error -1).
WORKED_SCENARIO = Scenario(
    key="worked",
    label="Worked example (1 cycle)",
    mean_main=0.0,
    mean_side=0.0,
    cycles=1,
    release_normal=0,
    start=(32, 22, 23),
    fixed_error=-1,
    note="M = 32, S = 22, link holds 23 of 30 vehicles (7 free). No release at B. Sensor reads 6 (error -1), margin 2.",
)

CONTROLLERS = ("fixed", "queue_only", "traffic")
CONTROLLER_LABELS = {
    "fixed": "Fixed 30 s / 30 s",
    "queue_only": "Queue-only split",
    "traffic": "TRAFFIQ",
}


@dataclass
class Inputs:
    seed: int
    arrivals_main: list[int]
    arrivals_side: list[int]
    errors: list[int]


@dataclass
class RunResult:
    controller: str
    scenario: str
    mean_queue: float
    peak_queue: int
    mean_occupancy: float
    crossed_main: int
    crossed_side: int
    cycles_with_loss: int
    total_loss: int
    trace: list[dict] = field(default_factory=list)


def _poisson(rng: random.Random, lam: float) -> int:
    """Knuth sampler; fast enough for the small means used here."""
    limit = math.exp(-lam)
    k = 0
    p = 1.0
    while True:
        k += 1
        p *= rng.random()
        if p <= limit:
            return k - 1


def make_inputs(seed: int, scenario: Scenario, error_range: int = 2) -> Inputs:
    """Draw shared arrival and sensor-error sequences for one seed."""
    rng = random.Random(seed)
    arrivals_main = [_poisson(rng, scenario.mean_main) for _ in range(scenario.cycles)]
    arrivals_side = [_poisson(rng, scenario.mean_side) for _ in range(scenario.cycles)]
    if scenario.fixed_error is not None:
        errors = [scenario.fixed_error] * scenario.cycles
    else:
        errors = [rng.randint(-error_range, error_range) for _ in range(scenario.cycles)]
    return Inputs(seed, arrivals_main, arrivals_side, errors)


def simulate(
    controller: str,
    scenario: Scenario,
    inputs: Inputs,
    margin: int = 2,
    record_trace: bool = False,
    start: tuple[int, int, int] = (0, 0, 0),
) -> RunResult:
    """Run one controller for the whole scenario on the shared inputs.

    Start state is (main queue, side queue, link occupancy). The queue metric
    is the number of vehicles still waiting at A after each green phase,
    averaged over all cycles.
    """
    if controller not in CONTROLLERS:
        raise ValueError(f"unknown controller: {controller!r}")

    main_q, side_q, link = start if start != (0, 0, 0) else scenario.start
    total_queue = 0
    total_occupancy = 0
    peak = 0
    crossed_main = 0
    crossed_side = 0
    cycles_with_loss = 0
    total_loss = 0
    trace: list[dict] = []

    for index in range(scenario.cycles):
        cycle = index + 1
        main_q += inputs.arrivals_main[index]
        side_q += inputs.arrivals_side[index]

        release = scenario.release(cycle)
        room, link = available_space(link, release)
        g0 = queue_only_split(main_q, side_q)
        error = inputs.errors[index]
        reading = sensor_reading(room, error)
        upper_bound = space_bound(reading, margin)

        if controller == "fixed":
            g = FIXED_SPLIT
        elif controller == "queue_only":
            g = g0
        else:
            g = safe_split(g0, main_q, upper_bound)

        x_main = main_departures(g, main_q, room)
        x_side = side_departures(g, side_q)
        loss = min(main_q, g0, room) - min(main_q, g, room)
        if loss > 0:
            cycles_with_loss += 1
            total_loss += loss

        queue_after = (main_q - x_main) + (side_q - x_side)
        main_q -= x_main
        side_q -= x_side
        link += x_main

        crossed_main += x_main
        crossed_side += x_side
        total_queue += queue_after
        total_occupancy += queue_after + link
        peak = max(peak, queue_after)

        if record_trace:
            trace.append(
                {
                    "cycle": cycle,
                    "release": release,
                    "main_start": main_q + x_main,
                    "side_start": side_q + x_side,
                    "link_before": link - x_main,
                    "room": room,
                    "error": error,
                    "reading": reading,
                    "upper_bound": upper_bound,
                    "g0": g0,
                    "g": g,
                    "x_main": x_main,
                    "x_side": x_side,
                    "main_after": main_q,
                    "side_after": side_q,
                    "link_after": link,
                    "queue_after": queue_after,
                    "loss": loss,
                }
            )

    cycles = scenario.cycles
    return RunResult(
        controller=controller,
        scenario=scenario.key,
        mean_queue=total_queue / cycles,
        peak_queue=peak,
        mean_occupancy=total_occupancy / cycles,
        crossed_main=crossed_main,
        crossed_side=crossed_side,
        cycles_with_loss=cycles_with_loss,
        total_loss=total_loss,
        trace=trace,
    )


__all__ = [
    "SCENARIOS",
    "WORKED_SCENARIO",
    "CONTROLLERS",
    "CONTROLLER_LABELS",
    "Scenario",
    "Inputs",
    "RunResult",
    "make_inputs",
    "simulate",
    "CAPACITY",
    "SLOTS",
]
