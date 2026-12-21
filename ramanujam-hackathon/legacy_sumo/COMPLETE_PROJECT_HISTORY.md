# TRAFFIQ — Complete Chronological Project History (From Scratch to Now)

**Project:** Intelligent Urban Traffic Prediction and Adaptive Signal Optimization  
**Workspace:** `c:\Users\user\Desktop\TRAFFIQ`  
**Scope:** Single four-way signalized intersection simulated in Eclipse SUMO 1.29.0, controlled from Python 3.15.3 via TraCI.

---

## 1. Environment Check, Virtual Environment & Project Scaffold

### System & Tool Verification
- **Python:** `Python 3.15.3` (`C:\Users\user\AppData\Local\Microsoft\WindowsApps\python.exe`)
- **Git:** `git version 2.56.1.windows.2`
- **SUMO:** `Eclipse SUMO sumo 1.29.0` (`C:\Program Files\SUMO\bin\sumo.exe`)
- **netconvert:** `Eclipse SUMO netconvert 1.29.0` (`C:\Program Files\SUMO\bin\netconvert.exe`)
- **Windows Environment Variables:**
  - `Machine` `SUMO_HOME = C:\Program Files\SUMO\`
  - `Machine` `PATH` includes `C:\Program Files\SUMO\bin` and `C:\Program Files\SUMO\tools`
  - Antigravity's initial terminal snapshot had empty `Process` `SUMO_HOME`, so we did **not** run `setx` (avoiding duplicate Machine vars and `PATH` truncation) and instead built `simulation/sumo_env.py` so every script works regardless of terminal `PATH`.

### Virtual Environment (`.venv`) & Packages
- Created `.venv/` with `python -m venv .venv` and upgraded `pip` to `26.3.1`.
- Installed and verified (`ALL_IMPORTS_OK`): `numpy==2.5.5`, `pandas==3.1.2`, `matplotlib==3.11.2`, `scipy==1.18.1`, `scikit-learn==1.10.0`, `networkx==3.7`, `streamlit==1.68.0`, `plotly==7.2.0`, `traci==1.29.0`, `sumolib==1.29.0`.
- Froze dependencies to `requirements.txt` (49 packages).
- Installed `pytest==9.2.0` afterward for unit and smoke testing.

### Initial Folder Structure & Architecture Proposal
- Created directories: `data/`, `simulation/network/`, `simulation/vehicles/`, `algorithms/`, `optimization/`, `evaluation/`, `dashboard/`, `results/`, `tests/`.
- Created placeholder files: `simulation/traffic_simulation.py`, `algorithms/fixed_controller.py`, `algorithms/adaptive_controller.py`, `optimization/signal_optimizer.py`, `evaluation/metrics.py`, `dashboard/app.py`, `main.py`, `requirements.txt`, `README.md`.
  - *(Note: `evaluation/metrics.py`, `dashboard/app.py`, `README.md`, and `data/` remain unused placeholders.)*
- Created `ARCHITECTURE.md`: module purposes, data flow, Mermaid diagram, 5 core metrics, 24-hour build plan, and deferred future work (ML prediction, route optimization, RL, multi-intersection coordination, camera ingestion, emergency/pedestrian phases).

---

## 2. Pure Mathematical Core & Assumptions

- Created `evaluation/traffic_math.py` (pure Python + NumPy, zero SUMO dependency, `ValueError` validation for negative values and non-positive denominators):
  1. `traffic_density(num_vehicles, road_length_km, num_lanes=1)` → `veh/km/lane` (`k = N / (L * n_lanes)`)
  2. `traffic_flow(density, avg_speed)` → `veh/h` (`q = k * v`)
  3. `update_queue(Q, arrivals, departures)` → `int` (`max(0, Q + A - D)`)
  4. `departures_in_green(green_seconds, saturation_flow_veh_per_hour, queue_plus_arrivals)` → `float` (`min(s * g / 3600, queue + arrivals)`)
  5. `average_waiting_time(total_wait_seconds, num_vehicles)` → `float` (`0.0` when `num_vehicles == 0`)
  6. `estimate_demand(arrival_count, window_seconds)` → `veh/h` (`(arrival_count / window_seconds) * 3600`)
  - *(Webster delay was intentionally skipped.)*
- Created `tests/test_traffic_math.py`: 10 unit tests (normal hand-calculable cases, zero-vehicle cases, 5-step queue growth `[2, 4, 6, 8, 10]`, non-negative queue clamping, `ValueError` checks).
- Created `docs/assumptions.md`: units standard, signal defaults (`dt = 1 s`, saturation flow = `1800 veh/h/lane`, yellow = `3 s`, lost time = `4 s/phase`, planned min/max green `10 s / 60 s`), and modeling assumptions.
- **Import fix for `pytest -v` from root:** Created empty `conftest.py`, `evaluation/__init__.py`, and `tests/__init__.py` without altering any logic. Verified `10 passed in 0.71s`.

---

## 3. SUMO Intersection Network & Traffic Demand

- Created `simulation/__init__.py` and `simulation/sumo_env.py` (reads `SUMO_HOME`, falls back to `C:\Program Files\SUMO`, adds `tools` to `sys.path`, exposes `SUMO_BINARY`, `SUMO_GUI_BINARY`, `NETCONVERT_BINARY`, `verify_binaries()`).
- Created `simulation/network/nodes.nod.xml`: center `C` (`traffic_light`) at `(0,0)`, endpoints `N`, `S`, `E`, `W` 250 m away.
- Created `simulation/network/edges.edg.xml`: incoming (`N2C`, `S2C`, `E2C`, `W2C`) and outgoing (`C2N`, `C2S`, `C2E`, `C2W`), 1 lane each, `13.89 m/s` (~50 km/h).
- Created `simulation/network/tll.tll.xml`: explicit 4-phase static signal:
  - Phase 0 (`30 s`): `GGgrrrGGgrrr` (N–S green, E–W red)
  - Phase 1 (`3 s`): `yyyrrryyyrrr` (N–S yellow, E–W red)
  - Phase 2 (`30 s`): `rrrGGgrrrGGg` (E–W green, N–S red)
  - Phase 3 (`3 s`): `rrryyyrrryyy` (E–W yellow, N–S red)
  - Link order: `N(r,s,l)=[0..2]`, `E(r,s,l)=[3..5]`, `S(r,s,l)=[6..8]`, `W(r,s,l)=[9..11]` (`G` protected, `g` permissive, `y` yellow, `r` red).
- Created `simulation/network/build_network.py` and compiled `simulation/network/intersection.net.xml` via `netconvert --no-turnarounds=true` (`242.80 m` edges, 12 controlled links).
- Implemented `generate_routes(rates, duration, seed, output_file)` in `simulation/traffic_simulation.py` (70% straight, 15% left, 15% right via `<routeDistribution>` + `<flow>`), generating `simulation/vehicles/default.rou.xml` (`400 veh/h` each, `1800 s`, `seed=42`).
- Created `simulation/intersection.sumocfg` (`step-length=1`, `end=1800`, `time-to-teleport=-1`, `seed=42`).
- **Verification:** 600 s headless run (`sumo.exe`) exited `0` (`268` inserted, `44` running, `224` arrived, `0` warnings/errors, `0.12 s`); launched `sumo-gui.exe` once for visual check.

---

## 4. TraCI Runner, Metrics & Fixed-Time Baseline

- Created `algorithms/__init__.py` and `algorithms/base_controller.py` (`BaseController(tls_id="C")` with `attach_traci()` and `step(t)`).
- Implemented `algorithms/fixed_controller.py` (`FixedTimeController(green_ns=30, green_ew=30, yellow=3)`): installs `traffiq_controller` program and drives transitions explicitly via TraCI `setPhase` / `setPhaseDuration`.
- Implemented `simulation/runner.py` (`run_simulation(...)`):
  - Disables teleporting (`--time-to-teleport -1`), writes `--tripinfo-output`, always closes TraCI in `finally`.
  - Logs per-second CSV (`time, current_phase, queue_N/S/E/W, total_queue, waiting_N/S/E/W, vehicles_in_network, vehicles_arrived_so_far`).
  - Saves summary JSON (`avg_waiting_time`, `p95_waiting_time`, `max_vehicle_wait`, `avg_travel_time`, `avg_queue_length`, `max_queue_length`, `throughput`, `vehicles_still_in_network_at_end`, `max_waiting_per_direction`) and `<tag>_decisions.csv` when supported.
- Updated `main.py` with CLI (`--controller`, `--method`, `--scenario`, `--duration`, `--seed`, `--gui`, `--tag`).
- Created `tests/test_runner.py`: 120 s smoke test verifying CSV columns, non-negative queues, phase cycle `{0,1,2,3}`, and summary JSON keys.
- **Fixed baseline (`400 veh/h` each, `1800 s`, `seed=42`):** `avg_waiting_time = 33.40 s`, `p95 = 102.00 s`, `max_vehicle_wait = 175.00 s`, `avg_travel_time = 89.68 s`, `avg_queue = 14.46`, `max_queue = 37`, `throughput = 745`, `still_in_network = 55`. Verified exact `30/3/30/3` cycle from CSV.

---

## 5. Original Adaptive Controller & SciPy Optimizer

- Created `docs/adaptive_model.md` and `optimization/__init__.py`.
- Implemented `optimization/signal_optimizer.py` (`optimize_green_split`):
  - `method="optimizer"`: `scipy.optimize.minimize_scalar` + nearby integer and kink checks.
  - `method="proportional"`: proportional split of `60 - 2*g_min` using `q + lam*C + 0.01*w`.
  - Zero traffic returns `(30, 30)`, no `NaN`.
- Implemented `algorithms/adaptive_controller.py` (`AdaptiveController`):
  - Cycle `C = 66 s`, `L = 6 s`, `10 <= g_i <= 50`, `g_NS + g_EW = 60`, `s = 0.5 veh/s`, `ema_alpha = 0.5`.
  - Sums `q`, `lambda` (EMA of unique new IDs / `C`), and `w` across `N2C+S2C` (`NS`) and `E2C+W2C` (`EW`).
  - Logs cycle decisions to `results/<tag>_decisions.csv`.
- Created `tests/test_signal_optimizer.py` (8 parametrized tests).
- **Initial seed-42 runs (`1800 s`):**
  - `default` (`400` each): `avg_wait = 33.44 s` vs `33.40 s` (`+0.1%`), `P95 = 96.05 s` (`-5.8%`), `max_wait = 127 s` (`-27.4%`), `max_queue = 31` (`-16.2%`), `throughput = 760` (`+2.0%`).
  - `unequal` (`700 NS / 200 EW`): `avg_wait = 49.39 s` vs `59.23 s` (`-16.6%`), `P95 = 142.00 s` (`-40.6%`), `max_wait = 205 s` (`-51.5%`), `throughput = 757` vs `672` (`+12.6%`).

---

## 6. 60-Run Experiment Suite, Analysis & Slide Figures

- Created `simulation/scenarios.py`: `normal` (`400` each), `heavy` (`550` each), `unequal` (`700 NS / 200 EW`), `surge` (`300` base, `N/S = 900` during `t=600..1200 s`), `1800 s` each.
- Extended `generate_routes()` for segmented flows. **Bug caught & fixed:** sorted `<flow>` elements by `(begin, direction, segment_index)` because SUMO ignored unsorted flows in `surge`; cleared invalid `surge_*` cache and re-ran all 15 `surge` runs cleanly.
- Added `max_change` parameter to `AdaptiveController` (`max_change=10` for `adaptive_smooth`) and `tests/test_adaptive_controller.py` (2 tests).
- Created `evaluation/run_experiments.py` (60 runs = `4 scenarios × 3 controllers × 5 seeds`), `evaluation/analyze.py`, `evaluation/plot_results.py`, and `results/EXPERIMENT_NOTES.md`.
- **60-run results (`results/summary_table.csv`, `results/improvement_table.csv`):**
  - `unequal`: `adaptive` **`+37.52%`** avg wait, **`+20.45%`** throughput (`5/5` wins); `adaptive_smooth` **`+34.81%`** avg wait, **`+19.42%`** throughput (`5/5` wins).
  - `surge`: `adaptive` `+1.25%` avg wait, **`+17.64%`** P95, **`+6.68%`** throughput (`2/5` wins), `-20.24%` max Q; `adaptive_smooth` `-0.07%` avg wait, **`+16.77%`** P95, **`+6.65%`** throughput (`3/5` wins).
  - `normal`: `adaptive` `-6.18%` avg wait (`3/5` wins); `adaptive_smooth` `+3.92%` avg wait (`3/5` wins).
  - `heavy`: `adaptive` `-1.18%` avg wait (`2/5` wins); `adaptive_smooth` `-11.16%` avg wait (`0/5` wins).
- Generated 7 figures in `results/figures/` (`200 dpi` PNGs) + 5 PPT slide figures in `results/figures/slides/` via `evaluation/make_slide_figures.py` (`architecture_diagram.png`, `adaptive_flowchart.png`, `signal_phases.png`, `headline_result.png`, `results_overview.png` — visually inspected and polished for column alignment and badge precision).

---

## 7. Saturation-Flow Measurement & Read-Only Audits

- Inspected `intersection.net.xml` and `adaptive_controller.py` (read-only).
- Created `simulation/network/detectors_stopline.add.xml` (4 `inductionLoop` detectors at `pos="242.0"`, `file="NUL"`) and `evaluation/measure_saturation_flow.py`:
  - Fixed SUMO 1.29.0 TraCI call (`getVehicleData` instead of `getLastStepVehicleData`), verified `getPhase()` + `getRedYellowGreenState()` (`0` mismatches), verified 1-to-1 detector counts vs edge exits (`0` missed, `0` extra), fixed `G+Y` denominator to `green + yellow`, excluded incomplete end pairs, added `s_group_yellow_veh_per_s` with zero-duration guard.
- Created `tests/test_saturation_flow_math.py` (6 unit tests).
- **Full 5-seed saturation-flow experiment (`1200 veh/h`, `1800 s`, `30 s` green, `3 s` yellow, `2` warm-up cycles, `125` saturated phases per group, `3m58s`):**
  - `default` (`70/15/15`): `NS = 0.4867 ± 0.1130 veh/s` (`876.0 veh/h/lane`), `EW = 0.4771 ± 0.0911 veh/s` (`858.7 veh/h/lane`).
  - `straight` (`100%`): `NS = 0.9619 ± 0.0246 veh/s` (`1731.4 veh/h/lane`), `EW = 0.9627 ± 0.0234 veh/s` (`1732.8 veh/h/lane`).
  - Saved to `results/saturation_flow/saturation_flow_{phases,summary}.csv`.

---

## 8. Mathematical Audit, Alternative A (`optimizer_v2`), & `optimizer_v3`

- **Read-only audit:** Identified that original `D_uniform = lam*(C-g)^2/(2*C)` had units `veh` (missing factor `C`, 66× too small) and `D_starvation = beta*w*(C-g)` had units `veh*s^2` unless `beta` is in `s^-1`. Confirmed `s = 0.5 veh/s` matches measured `default` combined-group flow (`~0.482 veh/s`).
- **Alternative A (`method="optimizer_v2"`):**
  - Implemented `_group_delay_alt_a` (`lam*(C-g)^2/2 + q*(C-g) + C*max(0, q + lam*C - s*g)`, all `veh*s`, no `w` term) with exhaustive integer evaluation (`10..50`) and deterministic `30/30` tie-breaking (`_TIE_TOL = 1e-9`).
  - Ran 20 new `adaptive_alt_a` simulations (`evaluation/run_alt_a_comparison.py`, `9.43 min`, `0` failed, `0` duplicates, `0` missing) saved under `results/alt_a_comparison/`:
    - Cut boundary hits on `normal` (`14.4 → 7.2`), `heavy` (`26.4 → 15.4`), `surge` (`15.4 → 13.6`), and beat `fixed` on `unequal` (`+30.35%` avg wait, `+19.13%` throughput, `5/5` wins).
    - Performed worse than original `adaptive` on all 6 delay/travel/queue metrics across all 4 scenarios (`4/20` seed wins vs original), motivating an ablation of the missing `w_i` fairness term.
- **`optimizer_v3` (Alternative A + Dimensionless Fairness):**
  - Implemented `_group_delay_v3(g, q, lam, w, C, s, beta_tilde=0.66)` adding `0.66 * w_i * (C - g) / C` (`beta_tilde = 0.01 * 66 = 0.66` preselected *a priori*, all terms `veh*s`) with exhaustive integer search (`10..50`) and `30/30` tie-breaking.
  - Updated `algorithms/adaptive_controller.py`, `docs/adaptive_model.md`, and `tests/test_signal_optimizer.py`.
  - Pure-Python unit test suite (`pytest -v --ignore=tests/test_runner.py`): **`41 passed, 0 failed` in `2.89s`**.
  - **Not yet run:** `optimizer_v3` SUMO comparison experiment and `git push` to `https://github.com/rajarth27/RAMANUJAN-MATHMODE-2026`.
