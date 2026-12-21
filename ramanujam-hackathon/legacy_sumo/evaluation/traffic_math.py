"""Pure mathematical core for TRAFFIQ traffic modeling.

This module uses only standard Python and NumPy (no SUMO or TraCI dependency)
so every formula can be inspected, explained, and unit-tested independently.
"""

import numpy as np


def _require_non_negative(value: float, name: str) -> None:
    """Raise ValueError if a physical quantity is negative."""
    if value < 0:
        raise ValueError(f"{name} must be non-negative, got {value}.")


def _require_positive(value: float, name: str) -> None:
    """Raise ValueError if a denominator or count that cannot be zero is <= 0."""
    if value <= 0:
        raise ValueError(f"{name} must be strictly positive, got {value}.")


def traffic_density(
    num_vehicles: float,
    road_length_km: float,
    num_lanes: int = 1,
) -> float:
    """Compute average traffic density per lane.

    Formula:
        k = N / (L * n_lanes)

    Inputs:
        num_vehicles (float): Number of vehicles currently on the road segment
            (unit: vehicles). Must be >= 0.
        road_length_km (float): Length of the road segment
            (unit: km). Must be > 0.
        num_lanes (int): Number of travel lanes in the direction measured
            (unit: lanes, default: 1). Must be > 0.

    Returns:
        float: Traffic density (unit: veh/km/lane).
    """
    _require_non_negative(num_vehicles, "num_vehicles")
    _require_positive(road_length_km, "road_length_km")
    _require_positive(num_lanes, "num_lanes")

    # Divide total vehicles by total lane-kilometers of road space.
    density = num_vehicles / (road_length_km * num_lanes)
    return float(density)


def traffic_flow(density: float, avg_speed: float) -> float:
    """Compute traffic flow using the fundamental traffic equation.

    Formula:
        q = k * v

    Inputs:
        density (float): Traffic density (unit: veh/km). Must be >= 0.
        avg_speed (float): Space-mean / average vehicle speed
            (unit: km/h). Must be >= 0.

    Returns:
        float: Traffic flow rate (unit: veh/h).
    """
    _require_non_negative(density, "density")
    _require_non_negative(avg_speed, "avg_speed")

    # Multiply density (veh/km) by speed (km/h); km cancels out leaving veh/h.
    flow = density * avg_speed
    return float(flow)


def update_queue(Q: int, arrivals: int, departures: int) -> int:
    """Update the vehicle queue length for one discrete time step.

    Formula:
        Q(t + 1) = max(0, Q(t) + A(t) - D(t))

    Inputs:
        Q (int): Vehicles already waiting in the queue at the start of the step
            (unit: vehicles). Must be >= 0.
        arrivals (int): Vehicles joining the queue during this step
            (unit: vehicles). Must be >= 0.
        departures (int): Vehicles leaving the queue during this step
            (unit: vehicles). Must be >= 0.

    Returns:
        int: Updated queue length (unit: vehicles). Never negative.
    """
    _require_non_negative(Q, "Q")
    _require_non_negative(arrivals, "arrivals")
    _require_non_negative(departures, "departures")

    # A queue cannot contain a negative number of cars, so floor at 0.
    next_queue = np.maximum(0, Q + arrivals - departures)
    return int(next_queue)


def departures_in_green(
    green_seconds: float,
    saturation_flow_veh_per_hour: float,
    queue_plus_arrivals: float,
) -> float:
    """Compute how many vehicles can leave during a green phase.

    Formula:
        max_capacity = saturation_flow_veh_per_hour * (green_seconds / 3600)
        departures = min(max_capacity, queue_plus_arrivals)

    Inputs:
        green_seconds (float): Effective green duration of the signal phase
            (unit: seconds). Must be >= 0.
        saturation_flow_veh_per_hour (float): Maximum discharge rate when the
            lane is continuously green and queued (unit: veh/h). Must be >= 0.
        queue_plus_arrivals (float): Total vehicles available to cross the stop
            line during the green window (unit: vehicles). Must be >= 0.

    Returns:
        float: Number of vehicles that can actually depart (unit: vehicles),
            capped by the vehicles physically present.
    """
    _require_non_negative(green_seconds, "green_seconds")
    _require_non_negative(
        saturation_flow_veh_per_hour, "saturation_flow_veh_per_hour"
    )
    _require_non_negative(queue_plus_arrivals, "queue_plus_arrivals")

    # Convert seconds to hours so units match saturation flow (veh/h).
    green_hours = green_seconds / 3600.0
    max_capacity = saturation_flow_veh_per_hour * green_hours

    # You cannot discharge more cars than are actually waiting or arriving.
    actual_departures = np.minimum(max_capacity, queue_plus_arrivals)
    return float(actual_departures)


def average_waiting_time(
    total_wait_seconds: float,
    num_vehicles: int,
) -> float:
    """Compute average waiting time per vehicle.

    Formula:
        W_avg = total_wait_seconds / num_vehicles   (if num_vehicles > 0)
        W_avg = 0.0                                 (if num_vehicles == 0)

    Inputs:
        total_wait_seconds (float): Sum of waiting times across all vehicles
            (unit: seconds). Must be >= 0.
        num_vehicles (int): Total number of vehicles counted
            (unit: vehicles). Must be >= 0.

    Returns:
        float: Mean waiting time per vehicle (unit: seconds/vehicle).
            Returns 0.0 when num_vehicles is 0 to avoid division by zero.
    """
    _require_non_negative(total_wait_seconds, "total_wait_seconds")
    _require_non_negative(num_vehicles, "num_vehicles")

    if num_vehicles == 0:
        return 0.0

    return float(total_wait_seconds / num_vehicles)


def estimate_demand(arrival_count: float, window_seconds: float) -> float:
    """Estimate hourly arrival demand rate from a short observation window.

    Formula:
        demand = (arrival_count / window_seconds) * 3600

    Inputs:
        arrival_count (float): Number of vehicles observed arriving during the
            measurement window (unit: vehicles). Must be >= 0.
        window_seconds (float): Duration of the measurement window
            (unit: seconds). Must be > 0.

    Returns:
        float: Estimated arrival demand rate (unit: veh/h).
    """
    _require_non_negative(arrival_count, "arrival_count")
    _require_positive(window_seconds, "window_seconds")

    # Scale vehicles per second up to vehicles per hour (3600 s/h).
    vehicles_per_second = arrival_count / window_seconds
    return float(vehicles_per_second * 3600.0)
