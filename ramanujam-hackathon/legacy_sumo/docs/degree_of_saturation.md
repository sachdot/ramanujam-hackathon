# Degree of Saturation ($X$) Table

All demand rates are read directly from `simulation/scenarios.py` (turning mix: `70%` straight / `15%` left / `15%` right; cycle $C = 66\text{ s}$).

## Interpretation & Source Data

- **Per-direction vs. per-group:** Each scenario rate in `simulation/scenarios.py` is **per approach direction** (`veh/h`). Each signal group combines two opposite single-lane approaches (`NS = N + S`, `EW = E + W`), so **group demand per cycle** is $\dfrac{r_{a_1} + r_{a_2}}{3600} \times 66$.
- **Measured combined-group saturation flow** (from `results/saturation_flow/saturation_flow_summary.csv`, `default` 70/15/15 mix): **`NS = 0.4867 veh/s`**, **`EW = 0.4771 veh/s`**.
- **Capacity per cycle at green $g$:** $\text{Cap}(g) = s_{\text{group}} \times g$.
- **Degree of saturation:** $X = \text{Demand} / \text{Capacity}$ ($X > 1.0$ means **oversaturated** — queue grows every cycle).

## Results (`results/saturation_table/degree_of_saturation.csv`)

| Scenario | Phase | Group | Group Rate (veh/h) | Demand / Cycle (veh) | Cap @ 30 s | Cap @ 50 s | Cap @ 10 s | `X @ 30 s` | `X @ 50 s` | `X @ 10 s` |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `normal` | `steady` | `NS` | 800 | 14.67 | 14.60 | 24.34 | 4.87 | **`1.004`** | `0.603` | `3.013` |
| `normal` | `steady` | `EW` | 800 | 14.67 | 14.31 | 23.86 | 4.77 | **`1.025`** | `0.615` | `3.074` |
| `heavy` | `steady` | `NS` | 1100 | 20.17 | 14.60 | 24.34 | 4.87 | **`1.381`** | `0.829` | `4.144` |
| `heavy` | `steady` | `EW` | 1100 | 20.17 | 14.31 | 23.86 | 4.77 | **`1.409`** | `0.845` | `4.227` |
| `unequal` | `steady` | `NS` | 1400 | 25.67 | 14.60 | 24.34 | 4.87 | **`1.758`** | `1.055` | `5.274` |
| `unequal` | `steady` | `EW` | 400 | 7.33 | 14.31 | 23.86 | 4.77 | **`0.512`** | `0.307` | `1.537` |
| `surge` | `base` | `NS` | 600 | 11.00 | 14.60 | 24.34 | 4.87 | **`0.753`** | `0.452` | `2.260` |
| `surge` | `base` | `EW` | 600 | 11.00 | 14.31 | 23.86 | 4.77 | **`0.769`** | `0.461` | `2.306` |
| `surge` | `burst` | `NS` | 1800 | 33.00 | 14.60 | 24.34 | 4.87 | **`2.260`** | `1.356` | `6.780` |
| `surge` | `burst` | `EW` | 600 | 11.00 | 14.31 | 23.86 | 4.77 | **`0.769`** | `0.461` | `2.306` |

## Key Insight

- Under fixed `30/30 s` timing, `heavy` (`X > 1.2` on both groups), `unequal` (`NS` `X > 1.5`), and `surge burst` (`NS` `X > 2.0`) are all **oversaturated**.
- Under `unequal` with `50/10 s` timing, `NS` drops from `X = 1.758` to **`X = 1.055`** while `EW` moves from `X = 0.512` to **`X = 1.537`**.
