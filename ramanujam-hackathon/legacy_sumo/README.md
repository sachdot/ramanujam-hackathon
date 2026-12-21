# TRAFFIQ

**Intelligent Urban Traffic Prediction and Adaptive Signal Optimization**  
Competition prototype for **RAMANUJAN MATHMODE'2026 (P4)**.

TRAFFIQ simulates a single four-way signalized intersection in **Eclipse SUMO 1.29.0**, controlled from Python via **TraCI**, and compares fixed-time baselines against cycle-level adaptive signal controllers on identical traffic demand and random seeds.

---

## 1. The Math in Brief

- **Traffic density:** $k = \dfrac{N}{L \cdot n_{\text{lanes}}}$ (`veh/km/lane`)
- **Fundamental traffic equation:** $q = k \cdot v$ (`veh/h`)
- **Discrete queue conservation:** $Q(t + 1) = \max(0,\; Q(t) + A(t) - D(t))$ (`vehicles`)
- **Green-phase discharge cap:** $D = \min(s \cdot g / 3600,\; Q + A)$ (`vehicles`)
- **Signal cycle & constraints:**
  - Two opposing signal groups: `NS` (`N2C + S2C`) and `EW` (`E2C + W2C`).
  - Fixed cycle $C = 66\text{ s}$, two yellow clearance intervals of $3\text{ s}$ each ($L = 6\text{ s}$), green budget $g_{\text{NS}} + g_{\text{EW}} = 60\text{ s}$.
  - Bounds: $10\text{ s} \le g_i \le 50\text{ s}$ (maximum continuous red wait $\le 53\text{ s}$).
  - Phase strings (12-char SUMO state): `GGgrrrGGgrrr` (NS green), `yyyrrryyyrrr` (NS yellow), `rrrGGgrrrGGg` (EW green), `rrryyyrrryyy` (EW yellow).
- **Measured effective saturation flow (`s = 0.5 veh/s` used in optimizer):**
  - Default turning mix (`70%` straight / `15%` left / `15%` right, shared single lane with permissive left turns): **`0.4867 ± 0.1130 veh/s`** (`NS`), **`0.4771 ± 0.0911 veh/s`** (`EW`) combined group (`~876 / 859 veh/h/lane`).
  - `100%` straight traffic: **`0.9619 ± 0.0246 veh/s`** (`NS`), **`0.9627 ± 0.0234 veh/s`** (`EW`) combined group (`~1731 / 1733 veh/h/lane`).
- **Controller objectives (minimize $D_{\text{NS}}(g_{\text{NS}}) + D_{\text{EW}}(60 - g_{\text{NS}})$):**
  - **Original (`optimizer`):** $\dfrac{\lambda_i (C - g_i)^2}{2C} + C\max(0, q_i + \lambda_i C - s g_i) + \beta w_i (C - g_i)$ *(SciPy `minimize_scalar` + integer/kink checks; $\beta = 0.01\text{ s}^{-1}$)*.
  - **Alternative A (`optimizer_v2`):** $\dfrac{\lambda_i (C - g_i)^2}{2} + q_i (C - g_i) + C\max(0, q_i + \lambda_i C - s g_i)$ *(all terms in `veh·s`, exhaustive search over `10..50`, tie-break toward `30/30`)*.
  - **`optimizer_v3`:** Alternative A $+ 0.66\,w_i \dfrac{C - g_i}{C}$ *(all terms in `veh·s`, $\tilde{\beta} = 0.01 \times 66 = 0.66$ preselected a priori)*.
  - **Proportional fallback (`proportional`):** splits flexible green `(60 - 2 g_min)` by `q_i + lam_i * C + 0.01 * w_i`.

---

## 2. Folder Structure

```text
TRAFFIQ/
├── algorithms/
│   ├── base_controller.py          # Shared controller interface
│   ├── fixed_controller.py         # Fixed-time controller via TraCI (30/30 or custom)
│   └── adaptive_controller.py      # Adaptive cycle-level controller (optimizer/v2/v3/proportional)
├── optimization/
│   └── signal_optimizer.py         # Green-split solvers & objective functions
├── simulation/
│   ├── sumo_env.py                 # SUMO_HOME & binary path helper (Windows-safe)
│   ├── network/                    # nodes/edges/tll XMLs, build_network.py, intersection.net.xml, detectors
│   ├── vehicles/                   # Generated .rou.xml files (shared across controllers)
│   ├── scenarios.py                # normal, heavy, unequal, surge demand definitions
│   ├── traffic_simulation.py       # Reproducible route generator (supports flow segments)
│   ├── runner.py                   # Generic TraCI simulation loop, metrics logger & GUI coloring
│   └── intersection.sumocfg        # Standalone SUMO config (no teleporting)
├── evaluation/
│   ├── traffic_math.py             # Pure-Python traffic math core
│   ├── run_experiments.py          # 60-run suite: 4 scenarios x 3 controllers x 5 seeds
│   ├── analyze.py                  # Generates summary_table.csv and improvement_table.csv
│   ├── plot_results.py             # 7 experiment PNG figures (200 dpi)
│   ├── make_slide_figures.py       # 5 16:9 PPT PNG figures (matplotlib only)
│   ├── measure_saturation_flow.py  # Standalone stop-line induction-loop experiment
│   ├── run_alt_a_comparison.py     # 20-run Alternative A (optimizer_v2) ablation
│   ├── run_v3_comparison.py        # 20-run optimizer_v3 ablation
│   └── run_static_baseline.py      # Static 50/10 baseline on unequal & surge
├── docs/
│   ├── assumptions.md              # Units, constants & modeling assumptions
│   └── adaptive_model.md           # Plain-language model notes, units note & ablations
├── results/                        # Saved CSVs, JSONs, notes & PNG figures
├── tests/                          # Unit & smoke tests (pytest)
├── dashboard/app.py                # Placeholder (dashboard not built yet)
├── main.py                         # CLI runner with --gui, --delay, --log-cycles
├── requirements.txt                # Pinned Python dependencies
└── ARCHITECTURE.md                 # Initial architecture proposal
```

---

## 3. Installation (Windows)

1. Install **Python 3.10+** and **Eclipse SUMO 1.29.0** (default path: `C:\Program Files\SUMO`).
2. Ensure `SUMO_HOME` points to `C:\Program Files\SUMO` and `C:\Program Files\SUMO\bin` is on your system `PATH`. *(Restart your terminal/IDE after changing environment variables. Even if a terminal session has a stale `PATH`, `simulation/sumo_env.py` falls back to `C:\Program Files\SUMO` automatically.)*
3. Create and activate the virtual environment, then install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   pip install pytest
   ```

---

## 4. Run Commands

From the repository root with `.venv` active:

```powershell
# Single headless run
python main.py --controller fixed --scenario default
python main.py --controller adaptive --method optimizer --scenario unequal
python main.py --controller adaptive --method optimizer_v2 --scenario unequal
python main.py --controller adaptive --method optimizer_v3 --scenario normal

# Live GUI demo with cycle-by-cycle log and wait-time vehicle coloring (green -> yellow -> red)
python main.py --controller adaptive --scenario unequal --seed 1 --duration 400 --gui --delay 80 --log-cycles
python main.py --controller fixed    --scenario unequal --seed 1 --duration 400 --gui --delay 80 --log-cycles

# Full 60-run experiment suite (resumable), analysis tables & charts
python -m evaluation.run_experiments
python -m evaluation.analyze
python -m evaluation.plot_results
python -m evaluation.make_slide_figures

# Ablations & static asymmetric baseline
python -m evaluation.run_alt_a_comparison
python -m evaluation.run_v3_comparison
python -m evaluation.run_static_baseline

# Standalone saturation-flow experiment (5 seeds, 100% straight + 70/15/15)
python -m evaluation.measure_saturation_flow --mode both

# Tests
pytest -v --ignore=tests/test_runner.py   # 41 fast pure-Python unit tests
pytest -v                                 # includes TraCI smoke test (launches SUMO)
```

---

## 5. Where Results Are Saved

- `results/all_runs.csv`, `results/summary_table.csv`, `results/improvement_table.csv`, `results/EXPERIMENT_NOTES.md` — 60-run main suite (`fixed`, `adaptive`, `adaptive_smooth`).
- `results/figures/` — 7 experiment charts (200 dpi PNG).
- `results/figures/slides/` — 5 presentation-ready 16:9 PNGs.
- `results/saturation_flow/` — `saturation_flow_phases.csv` (540 rows) and `saturation_flow_summary.csv`.
- `results/alt_a_comparison/` — 20-run `optimizer_v2` ablation & switching stability stats.
- `results/v3_comparison/` — 20-run `optimizer_v3` ablation & 4-way comparison.
- `results/static_baseline/` — `FixedTimeController(50, 10, 3)` on `unequal` and `surge`.

---

## 6. Honest Results Summary (mean across 5 seeds, 1800 s/run)

| Scenario | Controller | Avg Wait (s) | P95 Wait (s) | Throughput (veh) | `|Δg_NS|` (s) | Boundary Hits |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `normal` | `fixed` (30/30) | `37.10` | `108.52` | `755.8` | `0.00` | `0.0` |
| `normal` | `adaptive` | `39.39` | `107.87` | `755.2` | `26.58` | `14.4` |
| `normal` | `adaptive_smooth` | `35.64` | `103.20` | `754.2` | — | — |
| `normal` | `adaptive_alt_a` (`v2`) | `42.70` | `137.03` | `743.0` | `18.26` | `7.2` |
| `normal` | `adaptive_v3` (`v3`) | **`34.81`** | `105.10` | `755.0` | `19.96` | `8.4` |
| `heavy` | `fixed` (30/30) | **`81.63`** | **`249.61`** | **`830.8`** | `0.00` | `0.0` |
| `heavy` | `adaptive` | `82.59` | `271.35` | `826.2` | `32.78` | `26.4` |
| `heavy` | `adaptive_smooth` | `90.74` | `268.09` | `821.2` | — | — |
| `heavy` | `adaptive_alt_a` (`v2`) | `85.40` | `281.93` | `822.8` | `27.79` | `15.4` |
| `heavy` | `adaptive_v3` (`v3`) | `87.99` | `275.49` | `818.6` | `30.61` | `18.2` |
| `unequal` | `fixed` (30/30) | `75.46` | `254.75` | `622.0` | `0.00` | `0.0` |
| `unequal` | `fixed_50_10` (static) | `51.49` | `184.30` | **`753.2`** | `0.00` | — |
| `unequal` | `adaptive` | **`47.15`** | **`161.81`** | `749.2` | `2.47` | `24.8` |
| `unequal` | `adaptive_smooth` | `49.19` | `166.65` | `742.8` | — | — |
| `unequal` | `adaptive_alt_a` (`v2`) | `52.55` | `189.42` | `741.0` | `0.81` | `26.6` |
| `unequal` | `adaptive_v3` (`v3`) | `52.50` | `186.12` | `741.8` | `1.48` | `26.2` |
| `surge` | `fixed` (30/30) | `51.11` | `230.15` | `673.4` | `0.00` | `0.0` |
| `surge` | `fixed_50_10` (static) | `89.99` | `404.17` | `672.2` | `0.00` | — |
| `surge` | `adaptive` | **`50.47`** | **`189.56`** | `718.4` | `11.24` | `15.4` |
| `surge` | `adaptive_smooth` | `51.15` | `191.56` | `718.2` | — | — |
| `surge` | `adaptive_alt_a` (`v2`) | `54.75` | `202.56` | **`720.8`** | `9.78` | `13.6` |
| `surge` | `adaptive_v3` (`v3`) | `54.10` | `195.87` | `719.2` | `11.24` | `14.8` |

Key takeaways:
- **Adaptive shines on asymmetric & surging demand:** On `unequal`, original `adaptive` beats `fixed 30/30` on **`5/5` seeds** (`-37.52%` avg wait, `+20.45%` throughput) and also outperforms the hand-tuned static `fixed_50_10` (`47.15` vs `51.49 s`). On `surge`, `fixed_50_10` collapses (`89.99 s`, `-76.06%` vs `30/30`), whereas `adaptive` cuts P95 wait **`-17.64%`** and raises throughput **`+6.68%`**.
- **Balanced traffic is mixed:** On `heavy`, `fixed 30/30` is already near-optimal and beats all adaptive variants. On `normal`, `adaptive_v3` achieved the lowest average wait (`34.81 s`, `+6.17%` vs `fixed`, `+11.64%` vs original `adaptive`).
- **Ablation insight (`v2` vs `v3`):** Fixing dimensional consistency (`Alt A / v2`) halved boundary switching on `normal` (`14.4 → 7.2`), but removing the waiting-time term hurt delay metrics. Restoring the dimensionless fairness term in `v3` recovered performance on `normal` (`42.70 → 34.81 s`).

---

## 7. Limitations & Project Status

- **Single four-way intersection**, **one lane per approach** (permissive left turns block through traffic).
- **Simulated demand** (`70/15/15` fixed turning split), not real-world detector/camera data.
- **Five random seeds (`n = 5`)** per scenario; small differences on `normal` fall within seed variance.
- **Boundary queuing:** On `unequal` and `surge`, fixed control backs up to the 250 m edge limit and holds excess vehicles off-network.
- **Not built yet:** Interactive Streamlit dashboard (`dashboard/app.py` is a placeholder), ML demand prediction, multi-intersection coordination, and route optimization.
