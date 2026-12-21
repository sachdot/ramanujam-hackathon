# TRAFFIQ — 3-Minute Spoken Demo Script

**Total time:** ~3:00  
**Preparation before judges arrive:**
- Open terminal in `c:\Users\user\Desktop\TRAFFIQ`
- Have `.\scripts\demo.ps1` ready (or Streamlit dashboard open in browser)
- Have `results/figures/slides/results_overview.png` and `results/figures/slides/headline_result.png` ready as backup slides.

---

### `0:00 – 0:25` | Problem & Setup (25 s)
- **Say:** *"Hi, we're presenting TRAFFIQ — adaptive traffic signal optimization for a four-way signalized intersection in Eclipse SUMO, controlled live from Python via TraCI. Most intersections run fixed 30/30 timers that waste green time on empty lanes. We compare fixed-time control against a transparent, mathematically grounded adaptive controller on identical traffic demand and random seeds."*
- **Point at:** `architecture_diagram.png` (Scenario → SUMO → TraCI → Controller/Optimizer → Metrics).

### `0:25 – 1:10` | Live Demo Part 1: Fixed-Time Baseline (45 s)
- **Action:** Run `.\scripts\demo.ps1` (starts **Fixed-Time 30/30** on `unequal`: `700 N/S`, `200 E/W`, `seed 1`, `400 s`).
- **Point at:**
  - Terminal: `[FIXED] cycle N | g_NS=30 g_EW=30` — always blind to queues.
  - SUMO-GUI: cars turning **yellow → red** as North/South backs up while East/West sits nearly empty with a full 30 s green.
- **Say:** *"Watch the vehicle colors — green is free-flowing, red is heavy waiting. North-South is backing up hard, yet the light still gives empty East-West lanes 30 full seconds."*

### `1:10 – 1:55` | Live Demo Part 2: Adaptive Controller (45 s)
- **Action:** Press **Enter** in the terminal to launch **Adaptive** on the exact same demand and seed.
- **Point at:**
  - Terminal: `[ADAPTIVE] cycle 1 | g_NS=30 g_EW=30` → `cycle 2 | q_NS=15 q_EW=0 | g_NS=50 g_EW=10`.
  - SUMO-GUI: North/South drains rapidly while safety bounds keep `EW >= 10 s` and yellow always `3 s`.
- **Say:** *"Same exact cars, same seed. After cycle 1, our controller reads live queue `q`, smoothed arrival rate `lambda`, and waiting time `w`, then solves for the optimal green split within safe bounds of 10 to 50 seconds. It immediately shifts to 50/10 — zero flickering, yellow never skipped."*

### `1:55 – 2:35` | Honest Quantitative Evidence (40 s)
- **Point at:** Dashboard **Overview** / **All Controllers** tabs (or `headline_result.png` & `results_overview.png`).
- **Say:** *"Across our main multi-seed benchmark on unequal traffic, adaptive cuts average waiting time by 37.5%, P95 wait by 36.5%, and boosts throughput by 20.5% — winning every seed. We also ran a fair check: on balanced heavy traffic, fixed 30/30 is already near-optimal, and we report that honestly. And on surge traffic, a hand-tuned static 50/10 timer collapses while adaptive adapts automatically."*

### `2:35 – 3:00` | Math Rigor & Close (25 s)
- **Point at:** Saturation flow CSV / `degree_of_saturation.md` / `adaptive_model.md`.
- **Say:** *"We didn't guess parameters — we measured effective saturation flow with stop-line loop detectors in SUMO (`0.487` NS, `0.477` EW veh/s under the 70/15/15 mix), audited our objective's units, ran ablations (`Alt A` and `v3`), and backed everything with automated pytest tests. Happy to take your questions!"*
