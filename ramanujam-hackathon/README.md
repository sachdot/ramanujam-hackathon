# TRAFFIQ — prototype v2

**Adaptive mathematical framework for urban traffic congestion management**
Ramanujan MathMode 2026 · Problem P4 · Amrita Vishwa Vidyapeetham, Chennai campus

> Don’t give green to a road that has nowhere to go.

TRAFFIQ controls a signal at junction **A** whose main road feeds junction **B** through a short
link that holds 30 vehicles. The controller reads how much free space is left after B releases
traffic, then gives the side road as much green time as is safe — using a closed-form rule with a
one-cycle guarantee. The deck (`TRAFFIQ_Hackathon_Deck`) defines the idea; this folder is the
working prototype behind it.

| | |
| --- | --- |
| ![Corridor replay](docs/screenshots/replay.png) | ![Rule lab](docs/screenshots/lab.png) |

---

## 1. Why a v2 prototype

The first prototype (`legacy_sumo/`) simulated one four-way intersection in Eclipse SUMO with a
delay-minimising adaptive controller. It was a good simulator, but it did **not** implement the
idea in the deck:

| Deck element | Prototype v1 (`legacy_sumo/`) | Prototype v2 (this folder) |
| --- | --- | --- |
| Two junctions A → block → B | Single four-way intersection | Corridor model with A, 30-space block and B |
| Rule `g* = max(5, min(g0, M, U))` | Delay objective with saturation flow | Implemented exactly, in Python and JavaScript |
| One-cycle guarantee | — | Exhaustive check over all 115,351 `(M, S, U)` triples |
| Queue-only vs TRAFFIQ comparison | Fixed vs adaptive (no capacity logic) | Fixed, queue-only and TRAFFIQ on identical arrivals |
| Sensor error study | — | Error ±2/±5 with margins 0–6, loss cycles counted |
| “Planned comparison screen” (slide 9) | Streamlit loader for SUMO results | Live interactive corridor replay, rule lab and benchmark |

The old prototype is kept unchanged in `legacy_sumo/` for reference. No part of it is deleted.

---

## 2. Run the prototype

Everything in the engine and web app uses **only the Python standard library**. No package install
is needed to run the prototype or the tests.

```powershell
# 1. Regenerate all results used by the dashboard (about 4 s)
python -m traffiq.experiments

# 2. Start the web prototype on http://localhost:3000
python serve.py

# 3. Optional: engine demos and checks
python -m traffiq.cli demo          # worked example from the deck
python -m traffiq.cli verify        # exhaustive one-cycle guarantee check
python -m traffiq.cli run --scenario bottleneck --controller traffic --seed 0 --trace

# 4. Optional: tests (unittest or pytest) and JS/Python cross-check
python -m unittest discover -s tests
node tests/cross_check.mjs
```

On Linux/macOS use `python3` in place of `python`.

The data file `app/data/results.json` is already generated and committed, so step 2 works without
step 1. A static server is needed because the browser loads that JSON file.

---

## 3. What the web prototype shows

### Corridor replay — the “comparison screen” from slide 9
![Corridor replay](docs/screenshots/replay.png)

- Two synced map panels (queue-only vs TRAFFIQ, fixed vs TRAFFIQ, or one controller).
- Every cycle plays as a 66-second clock: main green → 3 s clearance → side green → 3 s clearance.
  Vehicles leave the queues, fill the 30-space block, and free space protected by `U` is marked.
- Controls: scenario, random seed, sensor error, safety margin, playback speed, play / pause /
  step cycle / finish / reset. `Space` plays and pauses; `→` steps one cycle.
- The right panel shows the actual arithmetic of the current cycle, term by term.
- The run summary reports the mean queue and the change against queue-only timing.

### Rule lab — test the rule yourself
![Rule lab](docs/screenshots/lab.png)

- Sliders for `M`, `S`, `L`, `b`, sensor error `e` and margin `m`, with presets including the
  deck’s worked example (`M = 32`, `S = 22`, `L = 23`, `e = −1`, `m = 2` → `g0 = 20`, `U = 8`,
  `g* = 8`, main 16 s / side 44 s).
- The queue-cost chart `J(g)` marks the queue-only minimum `g0` and the TRAFFIQ split `g*`.
- The guarantee panel checks the live state: equality at `R = U`, minimality of `g*`, queue-cost
  optimality of `g0`, and the loss bound `L ≤ max(0, R − U)` for every `R = 0…30`.
- The margin-sweep chart shows how the safety margin trades lost departures for mean queue.

### Benchmark — the 100-seed experiment
![Benchmark](docs/screenshots/bench.png)

- Mean queue by cycle for Fixed, Queue-only and TRAFFIQ in the open-road, bottleneck and peak
  bottleneck scenarios.
- Paired 95% confidence interval of the reduction, system occupancy, loss cycles, sensor-error
  table, exhaustive proof check and the reproduction commands.

---

## 4. The model in one page

A cycle is 66 s: 30 green slots of 2 s shared by the two roads, plus two 3 s clearance intervals.
One vehicle crosses A per slot when one is waiting. Bounds: `5 ≤ g ≤ 25` slots.

At the start of cycle `t`:

1. Arrivals join the queues: `a_M ~ Poisson(λ_M)`, `a_S ~ Poisson(λ_S)`.
2. B releases `d = min(L, b)` vehicles from the 30-space block → `R = 30 − L + d` free spaces.
3. Sensor reads free space with integer error `e ∈ [−E, E]` → `r̂ = clip(R + e, 0, 30)`.
4. Safety bound `U = min(30, r̂ + m)`, where `m` is the margin.
5. Departures at A: main `F(g, R) = min(M, g, R)`, side `H(g) = min(S, 30 − g)`.

Controllers choose `g`:

| Controller | Rule |
| --- | --- |
| Fixed | `g = 15` (30 s / 30 s) |
| Queue-only | `g0 = clip(⌊(30 + M − S)/2⌋, 5, 25)`, the minimiser of `J(g) = [M − g]₊² + [S − (30 − g)]₊²` |
| **TRAFFIQ** | `g* = max(5, min(g0, M, U))` |

**One-cycle guarantee.** For every `R ≤ U`, `F(g*, R) = F(g0, R)`: no feasible main-road departure is
lost. `g*` is also the smallest split that keeps this promise, and for `R > U` the loss is at most
`R − U` vehicles. All 115,351 triples `(M, S, U)` with `M, S = 0…60`, `U = 0…30` pass the check
(`traffiq/verify.py`).

Scenarios (60 cycles unless stated): **Open road** `λ = (14, 12)`, no restriction; **Bottleneck**
`λ = (14, 12)` with B releasing 5 instead of 20 in cycles 21–32; **Peak bottleneck** `λ = (16, 14)`
with the same restriction. Shared inputs per seed: arrivals and sensor errors are drawn once and
given to all controllers. Defaults: `E = 2`, `m = 2`, seeds `0…99`.

---

## 5. Results from the reference engine

`python -m traffiq.experiments` (100 seeds × 60 cycles, Python standard-library RNG):

| Scenario | Fixed 30/30 | Queue-only | TRAFFIQ | TRAFFIQ vs queue-only |
| --- | ---: | ---: | ---: | ---: |
| Open road | 5.76 | 1.27 | 1.27 | 0.0% (tie) |
| Bottleneck | 51.06 | 64.50 | **35.59** | **−44.8%** |
| Peak bottleneck | 99.39 | 133.49 | **87.81** | **−34.2%** |

- Bottleneck: paired 95% CI of the reduction vs queue-only is **27.57 to 30.24** vehicles.
- System occupancy (queues + block) falls from **83.51 to 56.04** vehicles (−32.9%): traffic is not
  shifted into the block.
- Peak bottleneck: every controller’s queue rises. The rule cannot remove a sustained shortage of
  downstream capacity; it avoids making it worse.

Sensor error, bottleneck scenario (6,000 cycles per row):

| Error range | Margin | Mean queue | Cycles with loss | Lost main departures |
| --- | ---: | ---: | ---: | ---: |
| ±2 spaces | 0 | 31.81 | 497 | 733 |
| ±2 spaces | 2 | 35.59 | **0** | **0** |
| ±5 spaces | 2 | 36.02 | 300 | 573 |
| ±5 spaces | 5 | 39.59 | **0** | **0** |

A loss is a cycle where fewer main-road vehicles cross than queue-only timing would get from the
same state. With error up to ±2 and margin 2, the engine sees no loss in 6,000 cycles, and the
simulated maximum loss never exceeds the bound `max(0, R − U)` (12,000 cycles checked, 0 violations,
largest loss 3 vehicles).

**Relation to the deck numbers.** The deck reports the same experiment with NumPy
(`61.61 → 34.04`, −44.7%, loss cycles 491 / 0 / 300 / 0). This engine uses Python’s
`random.Random` stream, so values differ by about one vehicle; the effect and every conclusion are
the same. The benchmark tab shows both.

---

## 6. Folder map

```text
.
├── app/                       Web prototype (no build step)
│   ├── index.html
│   ├── style.css
│   ├── js/model.js            One-cycle math + corridor simulator (mirror of traffiq/)
│   ├── js/replay.js           Corridor replay tab and canvas renderer
│   ├── js/lab.js              Rule lab tab
│   ├── js/bench.js            Benchmark tab
│   ├── js/charts.js           Canvas line and bar charts
│   ├── js/app.js              Entry point
│   └── data/results.json      Generated by python -m traffiq.experiments
├── traffiq/                   Reference engine (standard library only)
│   ├── model.py               Closed-form rule, cost, flows, bounds
│   ├── simulate.py            Corridor simulator, scenarios, shared inputs
│   ├── verify.py              Exhaustive one-cycle guarantee check
│   ├── experiments.py         All experiments → results.json + results/summary.md
│   └── cli.py                 demo / verify / run / experiments
├── tests/
│   ├── test_traffiq.py        15 unit tests (math, guarantee, simulation, results)
│   └── cross_check.mjs        Checks the JS model against the Python engine
├── results/summary.md         Generated tables and proof check
├── docs/screenshots/          Screenshots of the three tabs
├── serve.py                   `python serve.py` → http://localhost:3000
└── legacy_sumo/               Prototype v1 (SUMO + TraCI single intersection), unchanged
```

---

## 7. Honest limits and next steps

- **Queue model, not field data.** Evidence is a deterministic cycle model, not a road measurement.
- **One vehicle per 2 s slot** is a modelling assumption, not a measured saturation flow.
- **One-cycle horizon.** The guarantee covers one cycle with fixed crossing rate. Cycles are linked
  in the simulation, but no multi-cycle optimality is claimed.
- **Single corridor.** Turning vehicles, pedestrians, signal coordination and sensor lag are out of
  scope for this version.
- **Conditional guarantee.** It holds while sensor error stays inside the margin; beyond it the loss
  is bounded by `R − U` per cycle.
- **Next step.** Replay matched routes in a microsimulator (for example SUMO + TraCI, as in the
  deck) to test turning shares, discharge rates and lag, and to compare mean and 95th-percentile
  waits and completed trips. The v1 SUMO network in `legacy_sumo/` is a starting point.
