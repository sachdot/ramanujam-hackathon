# Modeling Assumptions & Units

This document records every physical assumption, default constant, and unit used
by TRAFFIQ's mathematical core (`evaluation/traffic_math.py`) and SUMO
intersection model so results remain transparent and easy to explain to judges.

## 1. Units Standard

| Quantity | Unit | Notes |
| --- | --- | --- |
| Distance / road length | `km` (kilometers) | In `traffic_math.py`; SUMO XML uses meters (`1 km = 1000 m`). |
| Time / duration | `s` (seconds) | Discrete simulation step = `1 s`. |
| Speed | `km/h` | Used in `q = k * v` (`density` in `veh/km`, `flow` in `veh/h`). |
| Density (`k`) | `veh/km/lane` | Vehicles per kilometer per lane. |
| Flow / Demand / Saturation Flow (`q`, `s`) | `veh/h` (or `veh/h/lane`) | Converted to `veh/s` by dividing by `3600`. |
| Queue length (`Q`) | `vehicles` | Non-negative integer count of stopped/waiting vehicles. |
| Waiting time | `s` or `s/vehicle` | Cumulative stopped time divided by vehicle count. |

## 2. Traffic Signal & Intersection Parameters

| Parameter | Value | Justification |
| --- | --- | --- |
| Intersection layout | Single 4-way signalized intersection | North, South, East, West approaches; matches competition scope. |
| Simulation time step (`dt`) | `1 s` | Standard SUMO default; balances accuracy and speed. |
| Saturation flow (`s`) | `1800 veh/h/lane` | Standard Highway Capacity Manual (HCM) ballpark: 1 vehicle every 2 seconds per green lane once queued traffic is moving. |
| Yellow (amber) clearance | `3 s` | Standard urban clearance interval for speeds up to ~50 km/h before switching conflicting phases. |
| Lost time per phase | `4 s` | Accounts for driver start-up reaction delay + unused tail of yellow/all-red clearance (commonly 3–5 s per phase). |
| Minimum green time | `10 s` | Prevents rapid flickering and gives queued vehicles time to clear safely. |
| Maximum green time | `50 s` | Prevents starvation of the conflicting approach during heavy asymmetric demand. |

## 3. Simplifying Modeling Assumptions

1. **Non-negative physical quantities:** Counts, lengths, durations, speeds, densities, and flows cannot be negative; invalid inputs raise `ValueError`.
2. **Non-negative queue conservation:** `Q(t + 1) = max(0, Q(t) + A(t) - D(t))`. Departures cannot exceed the vehicles physically present (`queue + arrivals`).
3. **Zero-vehicle average waiting time:** When `num_vehicles == 0`, average waiting time is defined as `0.0 s` rather than undefined division by zero.
4. **Uniform discharge during effective green:** `departures_in_green` approximates discharge rate as constant at `saturation_flow_veh_per_hour` across the effective green window (`green_seconds`), returning a continuous `float` (expected vehicles). Callers updating an integer queue convert/floor appropriately.
5. **Fundamental equation uses matching units:** `traffic_flow(density, avg_speed)` assumes `density` is in `veh/km` and `avg_speed` is in `km/h` (for a multi-lane road, pass total density across lanes to get total flow, or per-lane density to get per-lane flow).
6. **Stationary demand estimation window:** `estimate_demand` assumes arrival rate observed over `window_seconds` represents short-term demand if projected linearly to 1 hour (`× 3600 / window_seconds`).
7. **No delay formula yet:** Classical Webster delay is intentionally excluded to keep the core model minimal, transparent, and directly grounded in measured SUMO simulation waiting times and queue lengths.
8. **Fair baseline comparison:** Both fixed-time and adaptive controllers will run on the exact same SUMO network, route demand file, duration, and random seed.
