# Adaptive Signal Model (TRAFFIQ)

This document explains how TRAFFIQ's adaptive controller decides how much green
time to give North–South (`NS`) versus East–West (`EW`) at the start of every
signal cycle — in plain language and matching the exact code in
`optimization/signal_optimizer.py` and `algorithms/adaptive_controller.py`.

---

## 1. Signal Groups & Fixed Cycle Structure

Instead of changing lights erratically every second, the controller uses a
predictable **fixed cycle** with two competing signal groups:

- **Group `NS`:** North (`N2C`) and South (`S2C`) approaches move together.
- **Group `EW`:** East (`E2C`) and West (`W2C`) approaches move together.

Cycle constants (matching `docs/assumptions.md`):

- **Cycle length:** $C = 66\text{ s}$
- **Yellow clearance:** $3\text{ s}$ after `NS` green and $3\text{ s}$ after `EW` green
- **Total lost time:** $L = 3 + 3 = 6\text{ s}$
- **Green budget:** $g_{\text{NS}} + g_{\text{EW}} = C - L = 60\text{ s}$
- **Bounds:** $g_{\min} = 10\text{ s} \le g_i \le 50\text{ s} = g_{\max}$

Every cycle follows the exact same safe order as the fixed-time baseline:
`NS green → NS yellow (3 s) → EW green → EW yellow (3 s)`.

---

## 2. Live Measurements at the Start of Each Cycle

Right before a new cycle begins, `AdaptiveController` reads three quantities per
signal group $i \in \{\text{NS}, \text{EW}\}$ from SUMO via TraCI:

1. **Queue length ($q_i$, vehicles):** Total halting vehicles (speed < 0.1 m/s)
   waiting on the group's incoming edges (`N2C + S2C` or `E2C + W2C`).
2. **Smoothed arrival rate ($\lambda_i$, veh/s):** Count of **new** vehicle IDs
   that appeared on the group's incoming edges during the previous cycle,
   divided by $C = 66\text{ s}$, smoothed with an exponential moving average
   ($\alpha = 0.5$):
   $$\lambda_i^{(k)} = 0.5\,\hat{\lambda}_i^{(k)} + 0.5\,\lambda_i^{(k-1)}$$
   On the very first cycle with no history, $\lambda_i = 0$ so the controller
   starts cleanly at an even `30 s / 30 s` split.
3. **Accumulated waiting time ($w_i$, vehicle-seconds `veh·s`):** Sum of
   accumulated stopped time across all vehicles currently on the group's
   incoming edges. *(Unused by `method="optimizer_v2"`.)*

---

## 3. Estimated Delay Objective & Anti-Starvation Term

Using saturation flow $s = 0.5\text{ veh/s}$ per lane ($1800\text{ veh/h}$, from
`docs/assumptions.md`), we estimate the delay cost of giving group $i$ a green
time of $g_i$ seconds:

$$D_i(g_i) = \underbrace{\frac{\lambda_i (C - g_i)^2}{2C}}_{\text{uniform red-light delay}} + \underbrace{C \cdot \max(0,\; q_i + \lambda_i C - s\,g_i)}_{\text{leftover queue penalty}} + \underbrace{\beta \cdot w_i \cdot (C - g_i)}_{\text{anti-starvation term}}$$

What each piece means:

1. **Uniform delay term $\lambda_i (C - g_i)^2 / (2C)$:** Cars arriving during
   the red phase $(C - g_i)$ have to wait. Making the red phase longer makes
   delay grow **quadratically**.
2. **Leftover queue penalty $C \cdot \max(0, q_i + \lambda_i C - s g_i)$:** If the
   waiting queue plus expected arrivals during this cycle ($q_i + \lambda_i C$)
   exceeds how many cars can clear during green ($s g_i$), the leftover cars get
   stuck for another full cycle $C$.
3. **Anti-starvation term $\beta \cdot w_i \cdot (C - g_i)$ (default $\beta = 0.01$):**
   A small tie-breaker that penalizes keeping a group with large accumulated
   waiting time at red. It prevents starvation without overwhelming real queue
   clearance.

> **Units note:** In the **original** objective (`method="optimizer"`), the uniform-delay term $\lambda_i (C - g_i)^2 / (2C)$ has units of **vehicles** (`veh`), missing a factor of $C$ relative to total delay per cycle (`veh·s`), and the starvation term requires $\beta$ to carry implicit units of `1/s` so that $\beta w_i (C - g_i)$ has units of `veh·s`. **Alternative A (`method="optimizer_v2"`)** and **`method="optimizer_v3"`** are the dimensionally consistent versions where every term has exact units of `veh·s` per cycle.

**Goal:** Choose $(g_{\text{NS}}, g_{\text{EW}})$ to minimize:

$$D_{\text{NS}}(g_{\text{NS}}) + D_{\text{EW}}(g_{\text{EW}})$$

subject to:
- $g_{\text{NS}} + g_{\text{EW}} = C - L = 60\text{ s}$
- $10 \le g_{\text{NS}} \le 50$ and $10 \le g_{\text{EW}} \le 50$

### Alternative A (`method="optimizer_v2"`, Dimensionally Consistent Total Delay)

Every term below has exact units of **vehicle-seconds (`veh·s`) per cycle**, with
no starvation penalty:

$$D_i(g_i) = \underbrace{\frac{\lambda_i (C - g_i)^2}{2}}_{\text{uniform red delay (veh}\cdot\text{s)}} + \underbrace{q_i (C - g_i)}_{\text{existing queue red delay (veh}\cdot\text{s)}} + \underbrace{C \cdot \max(0,\; q_i + \lambda_i C - s\,g_i)}_{\text{rollover penalty (veh}\cdot\text{s)}}$$

Solver: **exhaustive integer evaluation** across every valid split
$g_{\text{NS}} \in [10, 50]$ with $g_{\text{EW}} = 60 - g_{\text{NS}}$. Ties
within numerical tolerance (`1e-9`) are broken deterministically toward the
balanced split (`30/30`). This guarantees the exact global integer optimum.

### `optimizer_v3` (Alternative A + Dimensionless Fairness Term)

$$D_i(g) = \underbrace{\frac{\lambda_i (C - g)^2}{2}}_{\text{uniform red delay (veh}\cdot\text{s)}} + \underbrace{q_i (C - g)}_{\text{existing queue red delay (veh}\cdot\text{s)}} + \underbrace{C \cdot \max(0,\; q_i + \lambda_i C - s\,g)}_{\text{rollover penalty (veh}\cdot\text{s)}} + \underbrace{0.66\, w_i \frac{C - g}{C}}_{\text{fairness term (veh}\cdot\text{s)}}$$

- **Fairness term interpretation:** $w_i$ (`veh·s`) is the historical waiting time already accumulated by vehicles on group $i$'s approaches, and $(C - g)/C \in (0, 1)$ is the red-time fraction. Multiplying them penalizes giving another long red phase to a group whose drivers have already waited a long time.
- **Why $\tilde{\beta} = 0.66$:** Preselected *a priori* from the original `beta * C = 0.01 * 66 = 0.66`, **not** tuned on test results.
- **Controlled ablation (`v2` vs. `v3`):** `optimizer_v2` and `optimizer_v3` share the exact same delay terms, solver, and constraints — isolating the effect of the historical waiting-time term $w_i$ cleanly.

### Modeling Note on Saturation Flow `s`
Each signal group combines two opposing single-lane approaches (`N2C` and `S2C`
for `NS`). In the optimizer equation, `s = 0.5 veh/s` represents the **combined
two-approach group** effective saturation flow. This aligns closely with our
measured SUMO saturation-flow experiment under the default `70/15/15` turning
mix (`0.4867 veh/s` NS, `0.4771 veh/s` EW), where permissive left-turn blocking
cuts shared-lane capacity nearly in half compared to `100%` straight traffic
(`~0.962 veh/s` group / `~1732 veh/h/lane`).

---

## 4. Solver & Proportional Fallback

- **`method="optimizer"` (original):** Uses `scipy.optimize.minimize_scalar`
  with bounds `[10, 50]` on $g_{\text{NS}}$ (setting $g_{\text{EW}} = 60 - g_{\text{NS}}$),
  then checks the nearby integer values plus the piecewise kink points where
  $q_i + \lambda_i C - s g_i = 0$. Preserved unchanged for ablation comparison.
- **`method="optimizer_v2"` (Alternative A):** Evaluates all integer
  $g_{\text{NS}} \in [10, 50]$ directly and breaks ties within `1e-9` toward
  `30/30`.
- **`method="optimizer_v3"` (Alternative A + Fairness):** Same exhaustive
  integer search and `30/30` tie-breaking as `optimizer_v2`, adding the
  dimensionless fairness term ($\tilde{\beta} = 0.66$).
- **`method="proportional"` (fallback):** Computes a simple demand score per
  group:
  $$\text{score}_i = q_i + \lambda_i C + 0.01\,w_i$$
  and splits the flexible green budget $(60 - 2 g_{\min}) = 40\text{ s}$
  proportionally:
  $$g_i = g_{\min} + (60 - 2 g_{\min}) \cdot \frac{\text{score}_i}{\text{score}_{\text{NS}} + \text{score}_{\text{EW}}}$$
- **Zero-traffic case:** Both methods return `(30, 30)` immediately without
  division by zero or `NaN`.

---

## 5. Safety Guarantees

1. **Yellow is never skipped:** Both `NS` and `EW` green phases are always
   followed by a `3 s` yellow clearance interval.
2. **No conflicting greens:** Reuses the exact 12-character phase state strings
   from `simulation/network/tll.tll.xml` (`GGgrrrGGgrrr`, `yyyrrryyyrrr`,
   `rrrGGgrrrGGg`, `rrryyyrrryyy`).
3. **Bounded green durations:** Both greens always stay inside `[10, 50] s` and
   sum to `60 s`.
4. **No indefinite starvation:** The maximum continuous red time for any
   direction is `g_max + yellow = 53 s`, strictly less than one full `66 s` cycle.

---

## 6. Empirical Ablation & Static Baseline Results (5 seeds, 1800 s/run)

Results recorded from `results/v3_comparison/summary_table.csv` and
`results/static_baseline/summary_table.csv`:

| Scenario | Controller | Avg Wait (s) | P95 Wait (s) | Throughput | `|Δg_NS|` (s) | Boundary Hits |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `normal` | `fixed` (30/30) | `37.10` | `108.52` | `755.8` | `0.00` | `0.0` |
| `normal` | `adaptive` (`optimizer`) | `39.39` | `107.87` | `755.2` | `26.58` | `14.4` |
| `normal` | `adaptive_alt_a` (`v2`) | `42.70` | `137.03` | `743.0` | `18.26` | `7.2` |
| `normal` | `adaptive_v3` (`v3`) | `34.81` | `105.10` | `755.0` | `19.96` | `8.4` |
| `heavy` | `fixed` (30/30) | `81.63` | `249.61` | `830.8` | `0.00` | `0.0` |
| `heavy` | `adaptive` (`optimizer`) | `82.59` | `271.35` | `826.2` | `32.78` | `26.4` |
| `heavy` | `adaptive_alt_a` (`v2`) | `85.40` | `281.93` | `822.8` | `27.79` | `15.4` |
| `heavy` | `adaptive_v3` (`v3`) | `87.99` | `275.49` | `818.6` | `30.61` | `18.2` |
| `unequal` | `fixed` (30/30) | `75.46` | `254.75` | `622.0` | `0.00` | `0.0` |
| `unequal` | `fixed_50_10` (static) | `51.49` | `184.30` | `753.2` | `0.00` | — |
| `unequal` | `adaptive` (`optimizer`) | `47.15` | `161.81` | `749.2` | `2.47` | `24.8` |
| `unequal` | `adaptive_alt_a` (`v2`) | `52.55` | `189.42` | `741.0` | `0.81` | `26.6` |
| `unequal` | `adaptive_v3` (`v3`) | `52.50` | `186.12` | `741.8` | `1.48` | `26.2` |
| `surge` | `fixed` (30/30) | `51.11` | `230.15` | `673.4` | `0.00` | `0.0` |
| `surge` | `fixed_50_10` (static) | `89.99` | `404.17` | `672.2` | `0.00` | — |
| `surge` | `adaptive` (`optimizer`) | `50.47` | `189.56` | `718.4` | `11.24` | `15.4` |
| `surge` | `adaptive_alt_a` (`v2`) | `54.75` | `202.56` | `720.8` | `9.78` | `13.6` |
| `surge` | `adaptive_v3` (`v3`) | `54.10` | `195.87` | `719.2` | `11.24` | `14.8` |

- `optimizer_v3` beat all other controllers on `normal` (`34.81 s`, `+6.17%` vs `fixed`, `+11.64%` vs original `adaptive`).
- On `unequal`, the static `fixed_50_10` baseline recovers most of the gap over `30/30` (`51.49 s`), but original `adaptive` still leads (`47.15 s`).
- On `surge`, `fixed_50_10` degrades severely (`89.99 s`, `-76.06%` vs `30/30`), demonstrating why dynamic adaptation is required when demand shifts over time.
