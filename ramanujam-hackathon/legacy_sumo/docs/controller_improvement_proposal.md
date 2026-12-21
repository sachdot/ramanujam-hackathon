# Controller Improvement Proposal: Hysteresis / Blend-Toward-30/30

**Status:** Design proposal only — **NOT implemented** (no controller code modified).  
**Motivation:** In `results/v3_comparison/switching_stability.csv`, mean cycle-to-cycle green change `|Δg_NS|` under balanced scenarios is large (`normal`: `26.58 s` original, `19.96 s` v3; `heavy`: `32.78 s` original, `30.61 s` v3), indicating over-reaction to random cycle-level fluctuations when both approaches have similar demand.

---

## 1. Proposed Update Rule

After the optimizer computes its raw optimal integer split $g_{\text{NS}}^* \in [10, 50]$, apply a **damped blend toward the balanced split (30 s)** with an optional **deadband (hysteresis)** before enforcing integer rounding and safety bounds:

$$g_{\text{NS}}^{\text{blend}} = (1 - \alpha)\,30 + \alpha\,g_{\text{NS}}^*$$

with **hysteresis deadband** $\delta$ (seconds):

$$g_{\text{NS}}^{\text{next}} = \begin{cases} g_{\text{NS}}^{\text{prev}}, & \text{if } \left|g_{\text{NS}}^{\text{blend}} - g_{\text{NS}}^{\text{prev}}\right| \le \delta \\ \text{round}\!\left(g_{\text{NS}}^{\text{blend}}\right), & \text{otherwise} \end{cases}$$

finally setting $g_{\text{EW}}^{\text{next}} = 60 - g_{\text{NS}}^{\text{next}}$ (clipped to $[10, 50]$).

## 2. Parameters (Preselected *A Priori*, Not Tuned on Test Results)

| Parameter | Proposed Value | Meaning |
| --- | :---: | --- |
| $\alpha$ (blend weight) | `0.5` | Moves halfway from the neutral `30/30` split toward the optimizer's recommendation (cuts maximum possible swing in half without lagging behind persistent imbalance). |
| $\delta$ (deadband) | `3 s` | Ignores tiny cycle-to-cycle noise smaller than one yellow interval (`3 s`). |

- **Behavior on balanced traffic:** Even if the optimizer wants `50/10`, blending with $\alpha = 0.5$ outputs `40/20`, preventing extreme bang-bang swings while keeping `10 <= g <= 50` and `g_NS + g_EW = 60`.
- **Behavior on unequal traffic:** If demand is genuinely asymmetric, the blend still tilts consistently toward the heavy direction (`40/20` instead of `50/10` — which is why it **must** be tested honestly on `unequal` as well, since it may trade away part of the `unequal` gain!).

## 3. Fair Evaluation Protocol

1. **Choose parameters once *a priori*:** Fix $\alpha = 0.5, \delta = 3\text{ s}$ before running SUMO; do not search over values after seeing results.
2. **Use identical inputs:** All 4 scenarios (`normal`, `heavy`, `unequal`, `surge`) plus `light`, seeds `1–10`, duration `1800 s`, shared `.rou.xml` files.
3. **Compare side-by-side:** Against `fixed`, original `adaptive`, and `adaptive_v3`, reporting:
   - Traffic metrics: `avg_waiting_time`, `p95_waiting_time`, `avg_travel_time`, `avg_queue_length`, `max_queue_length`, `throughput`.
   - Stability metrics: mean `|Δg_NS|`, boundary hits (`10`/`50`).
   - Paired 10-seed bootstrap 95% CIs and Wilcoxon `p`-values.
4. **Honest reporting rule:** Publish the exact results either way — including if blending reduces `normal`/`heavy` volatility at the cost of slower reaction in `unequal` or `surge`.
