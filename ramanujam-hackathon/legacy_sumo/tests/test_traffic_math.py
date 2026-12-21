"""Unit tests for evaluation/traffic_math.py.

Covers:
- Normal hand-calculable cases for every function
- Zero-vehicle edge cases
- High-traffic multi-step queue growth
- Excess departures (queue never drops below zero)
- Input validation for negative and non-positive invalid values
"""

import pytest

from evaluation.traffic_math import (
    average_waiting_time,
    departures_in_green,
    estimate_demand,
    traffic_density,
    traffic_flow,
    update_queue,
)


# --- Normal hand-calculable cases ---


def test_traffic_density_single_and_multi_lane():
    # 20 vehicles on a 0.5 km single-lane road = 40 veh/km/lane
    assert traffic_density(20, 0.5) == pytest.approx(40.0)
    # 20 vehicles on a 0.5 km, 2-lane road = 20 veh/km/lane
    assert traffic_density(20, 0.5, num_lanes=2) == pytest.approx(20.0)


def test_traffic_flow_fundamental_equation():
    # q = k * v = 30 veh/km * 40 km/h = 1200 veh/h
    assert traffic_flow(30.0, 40.0) == pytest.approx(1200.0)


def test_update_queue_normal_step():
    # Q(t+1) = max(0, 8 + 5 - 4) = 9
    result = update_queue(8, 5, 4)
    assert result == 9
    assert isinstance(result, int)


def test_departures_in_green_capacity_and_demand_caps():
    # Saturation flow 1800 veh/h = 0.5 veh/s.
    # In 20 s of green, max capacity = 10 vehicles.
    # Case 1: 15 vehicles available -> capped by signal capacity (10).
    assert departures_in_green(20.0, 1800.0, 15.0) == pytest.approx(10.0)
    # Case 2: 6 vehicles available -> capped by available vehicles (6).
    assert departures_in_green(20.0, 1800.0, 6.0) == pytest.approx(6.0)


def test_average_waiting_time_normal():
    # 120 s total across 6 vehicles = 20.0 s/vehicle
    assert average_waiting_time(120.0, 6) == pytest.approx(20.0)


def test_estimate_demand_normal():
    # 15 vehicles in 60 seconds = 0.25 veh/s = 900 veh/h
    assert estimate_demand(15, 60.0) == pytest.approx(900.0)


# --- Zero-vehicle cases ---


def test_zero_vehicle_cases():
    assert traffic_density(0, 1.0, num_lanes=2) == pytest.approx(0.0)
    assert traffic_flow(0.0, 50.0) == pytest.approx(0.0)
    assert update_queue(0, 0, 0) == 0
    assert departures_in_green(30.0, 1800.0, 0.0) == pytest.approx(0.0)
    # Must return 0.0 cleanly instead of raising ZeroDivisionError.
    assert average_waiting_time(0.0, 0) == pytest.approx(0.0)
    assert estimate_demand(0, 60.0) == pytest.approx(0.0)


# --- High-traffic multi-step queue growth ---


def test_high_traffic_queue_grows_over_multiple_steps():
    # Suppose 12 vehicles arrive per 20 s green phase, while capacity is 10.
    queue = 0
    history = []
    for _ in range(5):
        arrivals = 12
        available = queue + arrivals
        departures = int(departures_in_green(20.0, 1800.0, available))
        queue = update_queue(queue, arrivals, departures)
        history.append(queue)

    # Every phase adds 12 and clears 10 -> net +2 vehicles per step.
    assert history == [2, 4, 6, 8, 10]
    assert history[-1] > history[0]


# --- Departures exceed available vehicles (no negative queue) ---


def test_update_queue_never_goes_negative():
    # Only 3 + 2 = 5 vehicles present, but capacity allows 12 departures.
    result = update_queue(3, 2, 12)
    assert result == 0
    assert isinstance(result, int)


# --- Input validation tests ---


def test_negative_and_invalid_inputs_raise_value_error():
    with pytest.raises(ValueError):
        traffic_density(-1, 0.5)
    with pytest.raises(ValueError):
        traffic_density(10, 0.0)
    with pytest.raises(ValueError):
        traffic_density(10, -0.5)
    with pytest.raises(ValueError):
        traffic_density(10, 0.5, num_lanes=0)

    with pytest.raises(ValueError):
        traffic_flow(-5.0, 30.0)
    with pytest.raises(ValueError):
        traffic_flow(20.0, -10.0)

    with pytest.raises(ValueError):
        update_queue(-1, 2, 1)
    with pytest.raises(ValueError):
        update_queue(1, -2, 1)
    with pytest.raises(ValueError):
        update_queue(1, 2, -1)

    with pytest.raises(ValueError):
        departures_in_green(-5.0, 1800.0, 10.0)
    with pytest.raises(ValueError):
        departures_in_green(20.0, -1800.0, 10.0)
    with pytest.raises(ValueError):
        departures_in_green(20.0, 1800.0, -1.0)

    with pytest.raises(ValueError):
        average_waiting_time(-10.0, 5)
    with pytest.raises(ValueError):
        average_waiting_time(10.0, -5)

    with pytest.raises(ValueError):
        estimate_demand(-3, 60.0)
    with pytest.raises(ValueError):
        estimate_demand(3, 0.0)
    with pytest.raises(ValueError):
        estimate_demand(3, -30.0)
