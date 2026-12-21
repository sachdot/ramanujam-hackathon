# TRAFFIQ Architecture Proposal

**Project:** Intelligent Urban Traffic Prediction and Adaptive Signal Optimization  
**Scope:** Single four-way signalized intersection simulated in **Eclipse SUMO**, controlled from Python via **TraCI**, comparing a **fixed-time** controller against an **adaptive** controller on identical traffic demand using real simulation metrics.

> **Design Principle:** With ~24 hours until the competition deadline, prioritize **clarity, correctness, and explainability** over complexity. Every module has one small job, plain Python interfaces, and zero hidden magic so every line can be defended in front of judges.

---

## 1. Module Purposes & Data Flow

| Path | Purpose | Inputs | Outputs |
| --- | --- | --- | --- |
| `simulation/network/` | Holds SUMO road network files (`.nod.xml`, `.edg.xml`, `.con.xml`, generated `.net.xml`, `.sumocfg`) defining the four-way signalized intersection (N, S, E, W approaches, traffic light ID). | Created once via `netconvert` (or `netgenerate`). | `intersection.net.xml`, `simulation.sumocfg`. |
| `simulation/vehicles/` | Holds traffic demand files (`.rou.xml`) — e.g., balanced, rush-hour, and asymmetric scenarios so both controllers face **exact same** vehicle arrivals. | Vehicle flows / random seed. | `routes.rou.xml` (per scenario). |
| `simulation/traffic_simulation.py` | Wraps SUMO + TraCI lifecycle: starts SUMO (`sumo` or `sumo-gui`), steps the simulation tick-by-tick (e.g., 1 s per step), reads live intersection state (lane halting counts, waiting times, vehicle IDs, completed trips), applies the signal phase chosen by the controller, and closes cleanly. | Scenario config path, controller instance, step limit, seed, `use_gui` flag. | Step-by-step telemetry records and final trip summary dict passed to `evaluation/metrics.py`. |
| `algorithms/fixed_controller.py` | Baseline fixed-time traffic light controller. Cycles through phases on static durations (e.g., 30 s N–S green, 3 s yellow, 30 s E–W green, 3 s yellow), ignoring live queues. | Current simulation time `t`, current phase index. | Target phase ID / phase switch decision. |
| `algorithms/adaptive_controller.py` | Adaptive rule-based controller. Reads live queue lengths and waiting times for each approach and calls `optimization/signal_optimizer.py` to decide whether to hold the current green phase or switch to the competing phase (respecting `min_green`, `max_green`, and mandatory yellow clearance intervals). | Live intersection state snapshot (`queue_by_approach`, `wait_by_approach`, `current_phase`, `phase_elapsed`). | Target phase ID / phase switch decision. |
| `optimization/signal_optimizer.py` | Pure, stateless decision logic (easy to unit-test without SUMO). Computes phase priority scores (e.g., weighted queue length + accumulated wait time), checks min/max green constraints, and calculates bounded green durations proportional to demand. | Approach demand metrics, timing constraints (`min_green`, `max_green`, `yellow_time`). | Recommended next phase and/or green duration. |
| `evaluation/metrics.py` | Aggregates raw per-step and per-vehicle logs into the five comparison metrics, computes percentage improvement (adaptive vs. fixed), and exports CSV/JSON artifacts into `results/`. | Raw telemetry list + completed trip records from a simulation run. | Summary metrics dict, `results/<controller>_<scenario>.csv`, `results/comparison.json`. |
| `dashboard/app.py` | Lightweight Streamlit + Plotly dashboard that reads saved CSV/JSON files from `results/` (no live SUMO coupling required) to display side-by-side KPI cards, queue-over-time curves, and bar charts comparing fixed vs. adaptive. | Files in `results/`. | Interactive web UI for demoing to judges. |
| `data/` | Optional storage for static configuration presets, scenario definitions, or reference demand profiles. | Manual or script-generated configs. | Read by simulation runner / scripts. |
| `results/` | Output directory for generated simulation logs, summary JSON/CSV tables, and exported plots. | Written by `evaluation/metrics.py`. | Read by `dashboard/app.py` and used in slides. |
| `tests/` | Fast unit tests for pure Python logic (especially `signal_optimizer.py`, `fixed_controller.py`, and `metrics.py`) plus a short smoke test verifying TraCI runs end-to-end. | Synthetic mock state dicts. | Pass/fail verification. |
| `main.py` | Single command-line entry point to run the fixed baseline, run the adaptive controller on the **same** scenario and seed, compute metrics, save outputs to `results/`, and print a clean summary table to the terminal. | CLI flags (e.g., `--scenario`, `--steps`, `--gui`). | Saved metrics in `results/` + console comparison. |

### Data Flow Summary

1. `main.py` loads a scenario from `simulation/network/` and `simulation/vehicles/`.
2. `main.py` executes `traffic_simulation.py` twice with the **same seed and route file**: once with `FixedController`, once with `AdaptiveController`.
3. At each simulation step (1 s), `traffic_simulation.py`:
   - Collects lane-level traffic state from SUMO via TraCI (`halting_count`, `waiting_time`, active/arrived vehicles).
   - Passes the state dict to the active controller's `select_phase(state)` method.
   - Applies the returned signal phase via `traci.trafficlight.setPhase(...)`.
   - Appends the step's measurements to an in-memory log.
4. `AdaptiveController` delegates scoring and constraint checks to `optimization/signal_optimizer.py`.
5. When a run ends, `evaluation/metrics.py` converts raw logs into the five summary KPIs and writes CSV/JSON files to `results/`.
6. `dashboard/app.py` loads those files from `results/` and renders interactive Plotly comparisons for judges.

---

## 2. System Architecture Diagram

```mermaid
flowchart TD
    Main["main.py (CLI Entry Point)"]

    subgraph Config["SUMO Scenario Files"]
        Net["simulation/network (net.xml, sumocfg)"]
        Routes["simulation/vehicles (rou.xml)"]
        Data["data (Scenario Presets)"]
    end

    subgraph Sim["Simulation Layer"]
        Runner["simulation/traffic_simulation.py (TraCI Loop)"]
        SUMO["Eclipse SUMO Engine"]
    end

    subgraph Control["Control Layer"]
        Fixed["algorithms/fixed_controller.py"]
        Adaptive["algorithms/adaptive_controller.py"]
        Opt["optimization/signal_optimizer.py"]
    end

    subgraph Eval["Evaluation & Presentation"]
        Metrics["evaluation/metrics.py"]
        Results["results (CSV / JSON / Plots)"]
        Dash["dashboard/app.py (Streamlit + Plotly)"]
    end

    Tests["tests (Unit & Smoke Tests)"]

    Data --> Main
    Net --> Runner
    Routes --> Runner
    Main -->|"Run 1: Fixed"| Runner
    Main -->|"Run 2: Adaptive (same seed)"| Runner

    Runner <-->|"TraCI step / state / phase"| SUMO
    Runner -->|"state dict"| Fixed
    Runner -->|"state dict"| Adaptive
    Adaptive -->|"demand & elapsed time"| Opt
    Opt -->|"phase decision"| Adaptive
    Fixed -->|"target phase"| Runner
    Adaptive -->|"target phase"| Runner

    Runner -->|"step logs & trip stats"| Metrics
    Metrics -->|"save summaries"| Results
    Results --> Dash

    Tests -.->|"verify logic"| Opt
    Tests -.->|"verify math"| Metrics
    Tests -.->|"verify cycle"| Fixed
```

---

## 3. Metrics We Will Collect

To make the comparison fair and indisputable, **both controllers run on the exact same route file, duration, and random seed**. We collect five core metrics:

| Metric | Definition | How Collected (SUMO / TraCI) | Unit | Better Direction |
| --- | --- | --- | --- | --- |
| **Average Waiting Time** | Mean cumulative time spent stopped (speed < 0.1 m/s) per vehicle. | Sum of `waitingTime` per vehicle (from SUMO `--tripinfo-output` XML or tracked via `traci.vehicle.getAccumulatedWaitingTime(veh_id)`). | seconds / vehicle | Lower |
| **Queue Length (Average)** | Average number of halted vehicles waiting at all incoming approaches across simulation steps. | Per step, sum `traci.lane.getLastStepHaltingNumber(lane_id)` over all incoming lanes; average across all steps. | vehicles | Lower |
| **Max Queue** | Worst-case total (and per-approach) halted vehicle count observed at any single step during the run. | Track `max()` of incoming lane halting counts across every step. | vehicles | Lower |
| **Travel Time (Average)** | Mean time from when a vehicle enters the network to when it exits after crossing the intersection. | `duration` field from SUMO tripinfo output (or `arrival_time - departure_time` tracked per vehicle ID in TraCI). | seconds / vehicle | Lower |
| **Throughput** | Total number of vehicles that successfully completed their trip through the intersection within the simulation window. | Count of arrived vehicles via `traci.simulation.getArrivedNumber()` accumulated over all steps (or completed entries in tripinfo). | vehicles | Higher |

**Why this set works for judges:**
- Waiting time and queue length measure **driver pain** (congestion and delay).
- Max queue measures **spillback risk** (fairness — making sure adaptive doesn't starve one side).
- Travel time and throughput measure **system efficiency** (how well the intersection moves traffic overall).
- Computing them via **both** per-step TraCI logs (for time-series charts) and SUMO tripinfo XML (for exact per-vehicle wait/travel times) keeps the math simple and auditable.

---

## 4. Realistic 1-Day Build Plan (~24 Hours)

| Time Block | Milestone | Deliverables | Done Criteria |
| --- | --- | --- | --- |
| **Hours 0–2** | **Setup & Repo Scaffold** | Environment verified, `.venv` + `requirements.txt`, empty structure, `ARCHITECTURE.md` approved. | `sumo`, `netconvert`, `traci`, and `sumolib` all work inside `.venv`. |
| **Hours 2–6** | **SUMO Intersection & Scenarios** | Build four-way intersection in `simulation/network/` via `netconvert`; create 2–3 traffic demand files in `simulation/vehicles/` (balanced, asymmetric rush-hour, heavy load). | Opens cleanly in `sumo-gui` with cars moving and signals cycling. |
| **Hours 6–9** | **TraCI Wrapper & Fixed Baseline** | Implement `simulation/traffic_simulation.py` and `algorithms/fixed_controller.py`; add basic console logging. | `python main.py` runs fixed-time simulation headless and logs step telemetry. |
| **Hours 9–13** | **Adaptive Controller & Optimizer** | Implement pure scoring/constraint logic in `optimization/signal_optimizer.py` (pressure/queue-weighted score, `min_green`, `max_green`, mandatory yellow clearance) and wire it into `algorithms/adaptive_controller.py`. | Runs on identical demand; unit tests in `tests/` pass; no starving approach or rapid flickering. |
| **Hours 13–16** | **Metrics & Automated Comparison** | Implement `evaluation/metrics.py` and update `main.py` to run Fixed vs. Adaptive back-to-back across all scenarios, saving CSV/JSON to `results/`. | Side-by-side table prints real % improvements for all 5 metrics. |
| **Hours 16–19** | **Dashboard & Visuals** | Build clean `dashboard/app.py` (Streamlit + Plotly) reading `results/` to show KPI delta cards, queue-length time series, and scenario bar charts. | Demo runs cleanly in browser from saved results (plus optional live `sumo-gui` clip). |
| **Hours 19–21** | **Testing, Tuning & Edge Cases** | Tune `min_green`, `max_green`, and queue/wait weights; verify balanced scenario doesn't regress badly and asymmetric scenario improves clearly; write README instructions. | All tests pass; reproducible commands from a fresh terminal. |
| **Hours 21–24** | **Buffer, Code Review & Pitch Prep** | Freeze features. Walk through every Python file so you can explain every line; capture backup screenshots/charts; rehearse 2–3 minute judge demo. | Ready to present with zero last-minute edits. |

---

## 5. Out of Scope (Optional Future Work)

To protect the 24-hour deadline and keep every line explainable, these features are intentionally **deferred** until after the core comparison works:

- **ML-Based Traffic Flow Prediction** (e.g., LSTM, Random Forest, or scikit-learn demand forecasting): Requires collecting large labeled datasets, feature engineering, cross-validation, and risk of overfitting on synthetic SUMO traffic. A transparent rule-based adaptive controller gives judges stronger, provable cause-and-effect today; prediction can be pitched as *"next phase: anticipate demand surges 30–60 s ahead."*
- **Route Optimization / Dynamic Rerouting** (e.g., NetworkX shortest-path rerouting): Adds no value on a **single** four-way intersection because there are no alternate routes. Becomes meaningful only when scaling to a multi-intersection city grid.
- **Deep Reinforcement Learning (DQN / PPO)**: High training instability, slow runtimes, hard to debug in one day, and black-box behavior that is difficult to justify to judges compared to explicit queue + wait scoring.
- **Multi-Intersection Coordination (Green Wave / Corridors)**: Great future extension using NetworkX + multi-agent offsets once single-intersection control is rock-solid.
- **Real-World Sensor / Video Ingestion (YOLO / OpenCV camera counts)**: Out of scope for a simulation competition prototype; SUMO TraCI stands in for real-time loop detectors/cameras.
- **Emergency Vehicle Preemption & Pedestrian Phases**: Nice domain extensions to mention during Q&A once core vehicle metrics are solid.
