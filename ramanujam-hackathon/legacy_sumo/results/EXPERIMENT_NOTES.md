# TRAFFIQ Experiment Notes

These notes summarize the 60-run benchmark comparing fixed-time control against
TRAFFIQ's two adaptive variants. Every number below comes directly from
`results/all_runs.csv`, `results/summary_table.csv`, and
`results/improvement_table.csv`. No parameters were tuned or changed after
seeing the results.

---

## 1. Experiment Setup

- **Matrix:** `4 scenarios × 3 controllers × 5 seeds = 60 runs` (headless SUMO 1.29.0, teleporting disabled via `--time-to-teleport -1`).
- **Simulation length:** `1800 s` (30 minutes) per run, `1 s` step size.
- **Seeds:** `1, 2, 3, 4, 5`.
- **Scenarios:**
  1. `normal`: `N = S = E = W = 400 veh/h` (balanced moderate).
  2. `heavy`: `N = S = E = W = 550 veh/h` (balanced heavy / near-saturated).
  3. `unequal`: `N = S = 700 veh/h`, `E = W = 200 veh/h` (strongly asymmetric).
  4. `surge`: base `300 veh/h` all directions; `N` and `S` jump to `900 veh/h` between `t = 600 s` and `t = 1200 s`, then return to `300 veh/h`.
- **Controllers:**
  - `fixed`: `FixedTimeController(green_ns=30, green_ew=30, yellow=3)`.
  - `adaptive`: `AdaptiveController(method="optimizer", C=66, g_min=10, g_max=50, yellow=3, max_change=None)`.
  - `adaptive_smooth`: same as `adaptive`, with `max_change=10` (caps `|g_NS(cycle k) - g_NS(cycle k-1)| ≤ 10 s`).

### What Was Kept Identical for Fair Comparison
For every `(scenario, seed)` pair, all three controllers used:
- the **exact same road network** (`simulation/network/intersection.net.xml`),
- the **exact same pre-generated route file** (`simulation/vehicles/experiments/<scenario>_seed<seed>.rou.xml`, turning split 70% straight / 15% left / 15% right),
- the **exact same random seed**, duration (`1800 s`), and cycle length (`66 s` = `60 s` total green + two `3 s` yellow intervals),
- the **exact same TraCI control interface** (`setPhase` / `setPhaseDuration`) and the **exact same phase state strings**.

### Bug Caught & Fixed During Data Collection
During the initial run, SUMO ignored out-of-order `<flow>` elements (`flow_S_0`, `flow_S_1`, `flow_E`, `flow_W`) in the `surge` scenario because XML flows were grouped by direction rather than sorted by `begin` time. `generate_routes()` in `simulation/traffic_simulation.py` was fixed to sort all `<flow>` elements by `(begin, direction, segment_index)`. Only the invalid `surge_*` cache files were deleted and re-run cleanly; the 45 valid `normal`, `heavy`, and `unequal` runs had zero warnings and were reused from cache.

---

## 2. Results by Scenario (mean ± std across 5 seeds)

### Summary Metrics

| Scenario | Controller | Avg Wait (s) | P95 Wait (s) | Max Wait (s) | Travel Time (s) | Avg Queue (veh) | Max Queue (veh) | Throughput (veh) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `normal` | `fixed` | `37.10 ± 5.98` | `108.52 ± 21.44` | `162.2 ± 34.5` | `95.94 ± 9.64` | `15.90 ± 2.55` | `37.2 ± 5.0` | `755.8 ± 9.0` |
| `normal` | `adaptive` | `39.39 ± 10.44` | `107.87 ± 23.95` | `152.6 ± 18.7` | `99.28 ± 16.64` | `16.91 ± 4.60` | `38.8 ± 10.1` | `755.2 ± 10.4` |
| `normal` | `adaptive_smooth` | `35.64 ± 5.77` | `103.20 ± 14.34` | `170.2 ± 31.8` | `93.01 ± 8.44` | `15.30 ± 2.40` | `34.6 ± 5.0` | `754.2 ± 6.3` |
| `heavy` | `fixed` | `81.63 ± 7.14` | `249.61 ± 34.45` | `380.4 ± 78.2` | `164.72 ± 10.64` | `41.30 ± 2.53` | `67.0 ± 1.9` | `830.8 ± 12.4` |
| `heavy` | `adaptive` | `82.59 ± 4.14` | `271.35 ± 32.88` | `402.0 ± 54.3` | `163.26 ± 5.34` | `41.92 ± 1.29` | `82.8 ± 6.6` | `826.2 ± 28.9` |
| `heavy` | `adaptive_smooth` | `90.74 ± 1.78` | `268.09 ± 27.36` | `394.6 ± 47.1` | `178.07 ± 3.82` | `45.59 ± 1.21` | `80.4 ± 6.3` | `821.2 ± 18.3` |
| `unequal` | `fixed` | `75.46 ± 4.03` | `254.75 ± 33.63` | `354.8 ± 70.4` | `157.25 ± 6.81` | `28.96 ± 0.75` | `49.0 ± 0.0` | `622.0 ± 14.9` |
| `unequal` | `adaptive` | `47.15 ± 9.08` | `161.81 ± 47.17` | `254.6 ± 70.0` | `115.23 ± 9.73` | `20.76 ± 3.20` | `47.6 ± 7.0` | `749.2 ± 34.1` |
| `unequal` | `adaptive_smooth` | `49.19 ± 8.80` | `166.65 ± 34.21` | `235.4 ± 36.7` | `118.55 ± 10.29` | `21.72 ± 3.11` | `48.8 ± 4.8` | `742.8 ± 30.2` |
| `surge` | `fixed` | `51.11 ± 1.82` | `230.15 ± 17.40` | `320.8 ± 38.8` | `119.22 ± 2.87` | `20.80 ± 0.56` | `50.4 ± 2.3` | `673.4 ± 9.8` |
| `surge` | `adaptive` | `50.47 ± 5.25` | `189.56 ± 18.75` | `261.8 ± 37.4` | `118.16 ± 8.00` | `20.77 ± 1.84` | `60.6 ± 3.5` | `718.4 ± 19.6` |
| `surge` | `adaptive_smooth` | `51.15 ± 3.56` | `191.56 ± 23.74` | `265.0 ± 28.8` | `118.33 ± 4.58` | `21.20 ± 1.12` | `62.2 ± 3.5` | `718.2 ± 24.4` |

### Percentage Improvement vs. Fixed (positive = BETTER)

| Scenario | Controller | Avg Wait | P95 Wait | Max Wait | Travel | Avg Q | Max Q | Throughput | Seeds Beating Fixed (Avg Wait) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `normal` | `adaptive` | `-6.18%` | `+0.60%` | `+5.92%` | `-3.48%` | `-6.34%` | `-4.30%` | `-0.08%` | `3/5` |
| `normal` | `adaptive_smooth` | `+3.92%` | `+4.90%` | `-4.93%` | `+3.05%` | `+3.76%` | `+6.99%` | `-0.21%` | `3/5` |
| `heavy` | `adaptive` | `-1.18%` | `-8.71%` | `-5.68%` | `+0.89%` | `-1.50%` | `-23.58%` | `-0.55%` | `2/5` |
| `heavy` | `adaptive_smooth` | `-11.16%` | `-7.40%` | `-3.73%` | `-8.11%` | `-10.39%` | `-20.00%` | `-1.16%` | `0/5` |
| `unequal` | `adaptive` | **`+37.52%`** | **`+36.48%`** | **`+28.24%`** | **`+26.72%`** | **`+28.32%`** | `+2.86%` | **`+20.45%`** | **`5/5`** |
| `unequal` | `adaptive_smooth` | **`+34.81%`** | **`+34.58%`** | **`+33.65%`** | **`+24.61%`** | **`+24.99%`** | `+0.41%` | **`+19.42%`** | **`5/5`** |
| `surge` | `adaptive` | `+1.25%` | **`+17.64%`** | **`+18.39%`** | `+0.89%` | `+0.12%` | `-20.24%` | **`+6.68%`** | `2/5` |
| `surge` | `adaptive_smooth` | `-0.07%` | **`+16.77%`** | **`+17.39%`** | `+0.74%` | `-1.93%` | `-23.41%` | **`+6.65%`** | `3/5` |

---

## 3. Where Adaptive Was NOT Better (Honest Findings)

1. **`heavy` (550 veh/h each direction) — Adaptive lost to fixed:**
   - When demand is **both balanced and heavily oversaturated**, a `30/30` fixed split is already close to optimal.
   - Unsmoothed `adaptive` was nearly tied on mean waiting time (`-1.18%`, `2/5` wins) but produced worse worst-case queues (`max_queue_length` `+23.6%` higher: `82.8` vs `67.0`).
   - `adaptive_smooth` performed **clearly worse** (`-11.16%` avg wait, `0/5` seed wins, `-10.39%` avg queue): once a small imbalance builds on an oversaturated intersection, the `±10 s` cap makes the controller lag behind the opposing queue growth.
2. **`normal` (400 veh/h each direction) — Unsmoothed adaptive oscillated:**
   - Unsmoothed `adaptive` averaged `39.39 s` vs `37.10 s` for `fixed` (`-6.18%`) with nearly double the variance (`±10.44 s` vs `±5.98 s`) because the sharp piecewise leftover-queue penalty caused large cycle-to-cycle swings (`green_split_normal.png`).
   - Adding `max_change=10` (`adaptive_smooth`) fixed those swings and slightly beat fixed (`+3.92%` avg wait, `+6.99%` max queue), though throughput was essentially identical (`754.2` vs `755.8`).
3. **`surge` — Higher peak queue, flat mean wait (but much better tail wait & throughput):**
   - Both adaptive variants improved throughput substantially (`+6.7%`, `~718` vs `673` veh) and cut tail delays sharply (`P95` `-17%`, `max_vehicle_wait` `-17% to -18%`), because they shifted green to the surging N/S corridor.
   - However, **max queue length was higher** (`60.6–62.2` vs `50.4`), and E/W peak waiting rose because E/W vehicles waited longer while N/S drained. Also, under `fixed`, N/S backed up to the spawn boundary so fewer vehicles could even enter (`725.4` inserted vs `771.0–773.8` for adaptive) — capping fixed's visible queue at the expense of throughput.
4. **Side-street trade-off in `unequal`:**
   - While `unequal` is a dramatic win across all 5 seeds (`-35% to -38%` avg wait, `+19% to +20%` throughput), the quiet E/W approaches naturally see higher peak wait than under fixed (still bounded strictly under one cycle: `max red ≤ 53 s`).

**Key takeaway for judges:** Adaptive signal control is **not magic** — on perfectly balanced traffic, fixed `30/30` is already hard to beat. Its real value appears when traffic is **unequal or surging**, where adaptive recovers wasted green time and boosts throughput by up to `+20%` while cutting average wait by up to `-38%`.

---

## 4. Limitations

1. **Single intersection:** Does not model coordination / green waves between neighboring intersections.
2. **One lane per approach:** No dedicated left-turn bays; permissive left turns can briefly block through traffic, amplifying variance.
3. **Simulated demand:** Synthetic Poisson-like `<flow>` arrivals with fixed 70/15/15 turn splits rather than real-world detector or camera counts.
4. **Five random seeds:** `n = 5` gives clear mean/std trends for `unequal` and `heavy`, but small differences on `normal` (`±4%`) fall within seed noise.
5. **No spawn-queue tracking outside road boundary:** When an edge fills up to 250 m, SUMO holds additional demand off-network (affecting `fixed` in `unequal` and `surge`, which makes fixed's visible `max_queue_length` look artificially lower even though throughput drops).
6. **Fixed cycle length (`C = 66 s`):** Only the green *split* adapts; cycle length itself stays fixed.
