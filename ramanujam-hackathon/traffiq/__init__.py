"""TRAFFIQ: capacity-aware adaptive signal control for a two-junction corridor.

Pure standard-library Python. The same one-cycle rules are used in
``app/js/model.js`` for the interactive prototype.
"""

from .model import (
    CAPACITY,
    SLOTS,
    SLOT_SECONDS,
    CLEARANCE_SECONDS,
    CYCLE_SECONDS,
    G_MIN,
    G_MAX,
    B_NORMAL,
    queue_only_split,
    queue_cost,
    main_departures,
    side_departures,
    available_space,
    sensor_reading,
    space_bound,
    safe_split,
    cycle_law,
)
from .simulate import SCENARIOS, Scenario, make_inputs, simulate

__all__ = [
    "CAPACITY",
    "SLOTS",
    "SLOT_SECONDS",
    "CLEARANCE_SECONDS",
    "CYCLE_SECONDS",
    "G_MIN",
    "G_MAX",
    "B_NORMAL",
    "queue_only_split",
    "queue_cost",
    "main_departures",
    "side_departures",
    "available_space",
    "sensor_reading",
    "space_bound",
    "safe_split",
    "cycle_law",
    "SCENARIOS",
    "Scenario",
    "make_inputs",
    "simulate",
]
