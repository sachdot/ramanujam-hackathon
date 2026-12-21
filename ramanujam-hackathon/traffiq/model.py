"""One-cycle mathematics of TRAFFIQ (the closed-form rule).

Model of junction A:
  * Two roads compete for one 66-second cycle: 30 two-second green slots
    (plus two 3-second clearance intervals).
  * Slot ``g`` (5..25) goes to the main road, ``30 - g`` to the side road.
  * One vehicle crosses per slot when a vehicle is waiting.
  * The main road can send a vehicle only if the link to junction B has room:
    ``F(g, R) = min(M, g, R)`` where R is free space after B releases traffic.
  * The side road has a clear exit: ``H(g) = min(S, 30 - g)``.

Queue-only timing minimises the squared residual queues (video: slide 4).
TRAFFIQ transfers as many slots as possible to the side road while keeping
every main-road departure that queue-only timing would get for every R <= U:

    g0 = clip(floor((30 + M - S) / 2), 5, 25)
    g* = max(5, min(g0, M, U)),   U = min(30, clip(R_sensor, 0, 30) + margin)
"""

from __future__ import annotations

CAPACITY = 30          # vehicles that fit on the link between A and B
SLOTS = 30             # green slots shared by the two roads in one cycle
SLOT_SECONDS = 2       # time for one vehicle to cross A
CLEARANCE_SECONDS = 3  # yellow/clearance interval after each green phase
CYCLE_SECONDS = SLOTS * SLOT_SECONDS + 2 * CLEARANCE_SECONDS  # 66 s
G_MIN = 5              # minimum slots per road (10 s of green)
G_MAX = 25             # maximum slots per road (50 s of green)
B_NORMAL = 20          # vehicles junction B can release per cycle
FIXED_SPLIT = 15       # fixed-time baseline: 15 / 15 slots (30 s / 30 s)


def clip(value, low, high):
    """Clamp ``value`` into ``[low, high]``."""
    return max(low, min(high, value))


def queue_only_split(main_queue: int, side_queue: int) -> int:
    """g0: the integer split that minimises the squared residual queues."""
    return clip((SLOTS + main_queue - side_queue) // 2, G_MIN, G_MAX)


def queue_cost(g: int, main_queue: int, side_queue: int) -> int:
    """J(g) = [M - g]+^2 + [S - (30 - g)]+^2."""
    main_left = max(0, main_queue - g)
    side_left = max(0, side_queue - (SLOTS - g))
    return main_left * main_left + side_left * side_left


def main_departures(g: int, main_queue: int, room: int) -> int:
    """F(g, R) = min(M, g, R): main-road vehicles that can cross A."""
    return min(main_queue, g, room)


def side_departures(g: int, side_queue: int) -> int:
    """H(g) = min(S, 30 - g): side-road vehicles that can cross A."""
    return min(side_queue, SLOTS - g)


def available_space(link_occupancy: int, release: int) -> tuple[int, int]:
    """Junction B removes d = min(L, b) first. Returns (R, L_after_release)."""
    released = min(link_occupancy, release)
    remaining = link_occupancy - released
    return CAPACITY - remaining, remaining


def sensor_reading(room: int, error: int) -> int:
    """Free-space reading reported by the sensor (clipped to 0..30)."""
    return clip(room + error, 0, CAPACITY)


def space_bound(reading: int, margin: int) -> int:
    """U = min(30, estimated free spaces + error margin)."""
    return min(CAPACITY, reading + margin)


def safe_split(g0: int, main_queue: int, upper_bound: int) -> int:
    """g* = max(5, min(g0, M, U))."""
    return max(G_MIN, min(g0, main_queue, upper_bound))


def green_seconds(g: int) -> tuple[int, int]:
    """Convert a slot split into (main green seconds, side green seconds)."""
    return g * SLOT_SECONDS, (SLOTS - g) * SLOT_SECONDS


def cycle_law(
    main_queue: int,
    side_queue: int,
    link_occupancy: int,
    release: int,
    error: int = 0,
    margin: int = 2,
) -> dict:
    """Apply the TRAFFIQ decision rule for one cycle and return every term.

    This is the single source of truth used by the experiments, the CLI and
    the worked example. The browser prototype mirrors it in model.js.
    """
    room, remaining = available_space(link_occupancy, release)
    g0 = queue_only_split(main_queue, side_queue)
    reading = sensor_reading(room, error)
    upper_bound = space_bound(reading, margin)
    g_star = safe_split(g0, main_queue, upper_bound)

    queue_only_main = main_departures(g0, main_queue, room)
    queue_only_side = side_departures(g0, side_queue)
    traffic_main = main_departures(g_star, main_queue, room)
    traffic_side = side_departures(g_star, side_queue)
    fixed_main = main_departures(FIXED_SPLIT, main_queue, room)
    fixed_side = side_departures(FIXED_SPLIT, side_queue)

    loss = queue_only_main - traffic_main
    return {
        "room": room,
        "link_after_release": remaining,
        "g0": g0,
        "reading": reading,
        "upper_bound": upper_bound,
        "g_star": g_star,
        "green": {
            "queue_only": green_seconds(g0),
            "traffic": green_seconds(g_star),
            "fixed": green_seconds(FIXED_SPLIT),
        },
        "departures": {
            "queue_only": {"main": queue_only_main, "side": queue_only_side},
            "traffic": {"main": traffic_main, "side": traffic_side},
            "fixed": {"main": fixed_main, "side": fixed_side},
        },
        "loss_vs_queue_only": loss,
        "loss_bound": max(0, room - upper_bound),
        "cost_curve": {g: queue_cost(g, main_queue, side_queue) for g in range(G_MIN, G_MAX + 1)},
    }
