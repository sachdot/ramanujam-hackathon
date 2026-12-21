"""TRAFFIQ Streamlit Dashboard — real saved simulation results + live SUMO-GUI demo.

Run from the TRAFFIQ root directory:
    .\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
"""

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import pandas as pd
import plotly.express as px
import streamlit as st

from evaluation.metrics import load_runs, percent_change

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
PYTHON_EXE = str(PROJECT_ROOT / ".venv" / "Scripts" / "python.exe")
if not Path(PYTHON_EXE).is_file():
    PYTHON_EXE = sys.executable

st.set_page_config(page_title="TRAFFIQ Dashboard", layout="wide")
st.title("TRAFFIQ — Adaptive Traffic Signal Optimization")
st.info("Results are loaded from saved simulation runs; the live tab runs a new simulation.")

CONTROLLER_COLORS = {
    "fixed": "#4C72B0",
    "fixed_50_10": "#8172B3",
    "adaptive": "#DD8452",
    "adaptive_smooth": "#2CA02C",
    "adaptive_alt_a": "#C44E52",
    "adaptive_v3": "#937860",
}

CORE_METRICS = [
    ("avg_waiting_time", "Avg Waiting Time (s)", True),
    ("p95_waiting_time", "P95 Waiting Time (s)", True),
    ("avg_travel_time", "Avg Travel Time (s)", True),
    ("avg_queue_length", "Avg Queue Length (veh)", True),
    ("throughput", "Throughput (veh)", False),
]


def _safe_load_csv(path: Path) -> pd.DataFrame | None:
    if not path.is_file():
        st.warning(f"data not found: {path}")
        return None
    try:
        return load_runs(path)
    except Exception as exc:
        st.warning(f"data not found: {path} ({exc})")
        return None


def _combine_all_controller_summaries() -> tuple[pd.DataFrame, list[str]]:
    """Load summary tables across existing read-only result folders."""
    frames = []
    sources = []

    main_sum = RESULTS_DIR / "summary_table.csv"
    if main_sum.is_file():
        df = pd.read_csv(main_sum)
        df["source_csv"] = "results/summary_table.csv"
        frames.append(df)
        sources.append("results/summary_table.csv")

    alt_a_sum = RESULTS_DIR / "alt_a_comparison" / "summary_table.csv"
    if alt_a_sum.is_file():
        df = pd.read_csv(alt_a_sum)
        df = df[df["controller"] == "adaptive_alt_a"].copy()
        df["source_csv"] = "results/alt_a_comparison/summary_table.csv"
        frames.append(df)
        sources.append("results/alt_a_comparison/summary_table.csv")

    v3_sum = RESULTS_DIR / "v3_comparison" / "summary_table.csv"
    if v3_sum.is_file():
        df = pd.read_csv(v3_sum)
        df = df[df["controller"] == "adaptive_v3"].copy()
        df["source_csv"] = "results/v3_comparison/summary_table.csv"
        frames.append(df)
        sources.append("results/v3_comparison/summary_table.csv")

    static_sum = RESULTS_DIR / "static_baseline" / "summary_table.csv"
    if static_sum.is_file():
        df = pd.read_csv(static_sum)
        df = df[df["controller"] == "fixed_50_10"].copy()
        df["source_csv"] = "results/static_baseline/summary_table.csv"
        frames.append(df)
        sources.append("results/static_baseline/summary_table.csv")

    light_sum = RESULTS_DIR / "light_scenario" / "summary_table.csv"
    if light_sum.is_file():
        df = pd.read_csv(light_sum)
        df["source_csv"] = "results/light_scenario/summary_table.csv"
        frames.append(df)
        sources.append("results/light_scenario/summary_table.csv")

    if not frames:
        return pd.DataFrame(), []
    return pd.concat(frames, ignore_index=True), sources


tab_overview, tab_all, tab_sat, tab_live = st.tabs(
    ["Overview", "All Controllers", "Scenario Table", "Live Demo"]
)

# --- TAB 1: OVERVIEW ---
with tab_overview:
    sum_path = RESULTS_DIR / "summary_table.csv"
    sum_df = _safe_load_csv(sum_path)
    light_path = RESULTS_DIR / "light_scenario" / "summary_table.csv"
    light_df = pd.read_csv(light_path) if light_path.is_file() else pd.DataFrame()
    seed_stats_path = RESULTS_DIR / "seed_statistics" / "seed_statistics.csv"
    seed_stats_df = pd.read_csv(seed_stats_path) if seed_stats_path.is_file() else None

    if sum_df is not None:
        scenarios = list(dict.fromkeys(sum_df["scenario"].tolist()))
        if not light_df.empty and "light" not in scenarios:
            scenarios.append("light")
        chosen = st.selectbox("Select scenario", scenarios, index=min(2, len(scenarios) - 1), key="ov_scen")

        if chosen == "light" and not light_df.empty:
            active_df = light_df
            src_label = "results/light_scenario/summary_table.csv"
        else:
            active_df = sum_df[sum_df["scenario"] == chosen]
            src_label = "results/summary_table.csv"

        f_rows = active_df[active_df["controller"] == "fixed"]
        a_rows = active_df[active_df["controller"] == "adaptive"]

        if f_rows.empty or a_rows.empty:
            st.warning(f"data not found: fixed/adaptive summary rows for scenario '{chosen}'")
        else:
            f_row = f_rows.iloc[0]
            a_row = a_rows.iloc[0]
            n_seeds = int(f_row["n_seeds"])

            cols = st.columns(5)
            for col, (m_key, m_label, lower_better) in zip(cols, CORE_METRICS):
                f_val = float(f_row[f"{m_key}_mean"])
                a_val = float(a_row[f"{m_key}_mean"])
                imp = percent_change(f_val, a_val, lower_is_better=lower_better)
                delta_str = f"{imp:+.2f}% {'better' if imp >= 0 else 'worse'}"
                col.metric(m_label, f"{a_val:.2f}" if m_key != "throughput" else f"{a_val:.1f}", delta_str)

            st.caption(f"Adaptive vs Fixed (30/30 s) | Source: `{src_label}` | n = {n_seeds} seeds")

            plot_rows = []
            for m_key, m_label, _ in CORE_METRICS[:4]:
                plot_rows.append({"Metric": m_label, "Controller": "fixed", "Value": float(f_row[f"{m_key}_mean"]), "Std": float(f_row[f"{m_key}_std"])})
                plot_rows.append({"Metric": m_label, "Controller": "adaptive", "Value": float(a_row[f"{m_key}_mean"]), "Std": float(a_row[f"{m_key}_std"])})
            c1, c2 = st.columns(2)
            with c1:
                fig_wait = px.bar(
                    pd.DataFrame(plot_rows),
                    x="Metric",
                    y="Value",
                    color="Controller",
                    barmode="group",
                    error_y="Std",
                    color_discrete_map=CONTROLLER_COLORS,
                    title=f"Delay & Queue Metrics — {chosen}",
                )
                st.plotly_chart(fig_wait, use_container_width=True)
                st.caption(f"Source: `{src_label}` (n = {n_seeds} seeds, mean ± std)")

            with c2:
                thr_df = pd.DataFrame([
                    {"Controller": "fixed", "Throughput (veh)": float(f_row["throughput_mean"]), "Std": float(f_row["throughput_std"])},
                    {"Controller": "adaptive", "Throughput (veh)": float(a_row["throughput_mean"]), "Std": float(a_row["throughput_std"])},
                ])
                fig_thr = px.bar(
                    thr_df,
                    x="Controller",
                    y="Throughput (veh)",
                    color="Controller",
                    error_y="Std",
                    color_discrete_map=CONTROLLER_COLORS,
                    title=f"Throughput — {chosen}",
                )
                st.plotly_chart(fig_thr, use_container_width=True)
                st.caption(f"Source: `{src_label}` (n = {n_seeds} seeds, mean ± std)")

        # Paired 10-seed statistics (if generated)
        st.subheader("Paired Seed Statistics (10 seeds: bootstrap 95% CI & Wilcoxon p-value)")
        if seed_stats_df is not None:
            ss_scen = seed_stats_df[seed_stats_df["scenario"] == chosen]
            if ss_scen.empty:
                st.info(f"No 10-seed paired statistics computed for scenario '{chosen}'.")
            else:
                st.dataframe(ss_scen, use_container_width=True, hide_index=True)
                st.caption("Source: `results/seed_statistics/seed_statistics.csv` (seeds 1–10 combined)")
        else:
            st.warning(f"data not found: {seed_stats_path}")


# --- TAB 2: ALL CONTROLLERS ---
with tab_all:
    st.info(
        "Note: `adaptive_alt_a` (`optimizer_v2`, no starvation term) and `adaptive_v3` "
        "(`optimizer_v3`, dimensionless fairness term) are **mathematical ablations** of the "
        "original adaptive objective. `fixed_50_10` is a static asymmetric baseline."
    )
    all_df, sources = _combine_all_controller_summaries()
    if all_df.empty:
        st.warning("data not found: no summary_table.csv files under results/")
    else:
        avail_scens = sorted(all_df["scenario"].unique().tolist())
        sel_scen = st.selectbox("Select scenario", avail_scens, index=avail_scens.index("unequal") if "unequal" in avail_scens else 0, key="all_scen")
        sub = all_df[all_df["scenario"] == sel_scen].copy()

        display_cols = [
            "controller",
            "n_seeds",
            "avg_waiting_time_mean",
            "p95_waiting_time_mean",
            "avg_travel_time_mean",
            "avg_queue_length_mean",
            "max_queue_length_mean",
            "throughput_mean",
            "source_csv",
        ]
        st.dataframe(sub[[c for c in display_cols if c in sub.columns]], use_container_width=True, hide_index=True)

        fig_all = px.bar(
            sub,
            x="controller",
            y="avg_waiting_time_mean",
            error_y="avg_waiting_time_std",
            color="controller",
            color_discrete_map=CONTROLLER_COLORS,
            title=f"Average Waiting Time Across All Controllers — {sel_scen}",
            labels={"avg_waiting_time_mean": "Avg Waiting Time (s)", "controller": "Controller"},
        )
        st.plotly_chart(fig_all, use_container_width=True)
        st.caption(f"Sources: {', '.join(f'`{s}`' for s in sources)}")


# --- TAB 3: SCENARIO TABLE ---
with tab_sat:
    st.subheader("Demand Rates & Degree of Saturation ($X = \\text{Demand} / \\text{Capacity}$)")
    sat_path = RESULTS_DIR / "saturation_table" / "degree_of_saturation.csv"
    sat_df = _safe_load_csv(sat_path)
    if sat_df is not None:
        st.dataframe(sat_df, use_container_width=True, hide_index=True)
        st.caption(
            "Source: `results/saturation_table/degree_of_saturation.csv` "
            "(rates from `simulation/scenarios.py`; measured default 70/15/15 group saturation flow from `results/saturation_flow/saturation_flow_summary.csv`)"
        )

    light_sat_path = RESULTS_DIR / "light_scenario" / "degree_of_saturation.csv"
    if light_sat_path.is_file():
        st.subheader("Additive `light` Scenario Degree of Saturation")
        st.dataframe(pd.read_csv(light_sat_path), use_container_width=True, hide_index=True)
        st.caption("Source: `results/light_scenario/degree_of_saturation.csv`")


# --- TAB 4: LIVE DEMO ---
with tab_live:
    st.subheader("Launch Live SUMO-GUI Demo")
    c1, c2, c3, c4, c5 = st.columns(5)
    demo_scenario = c1.selectbox("Scenario", ["unequal", "default"], key="live_scen")
    demo_controller = c2.selectbox("Controller", ["adaptive", "fixed"], key="live_ctrl")
    demo_seed = int(c3.number_input("Seed", min_value=1, max_value=999, value=1, step=1))
    demo_duration = int(c4.number_input("Duration (s)", min_value=60, max_value=1800, value=400, step=50))
    demo_delay = int(c5.number_input("GUI Delay (ms)", min_value=0, max_value=500, value=100, step=10))

    cmd_args = [
        PYTHON_EXE,
        str(PROJECT_ROOT / "main.py"),
        "--controller", demo_controller,
        "--scenario", demo_scenario,
        "--seed", str(demo_seed),
        "--duration", str(demo_duration),
        "--gui",
        "--delay", str(demo_delay),
        "--log-cycles",
        "--tag", f"live_demo_{demo_controller}_{demo_scenario}_seed{demo_seed}",
    ]
    st.code(" ".join(cmd_args), language="powershell")

    if "live_proc" not in st.session_state:
        st.session_state.live_proc = None
        st.session_state.live_log = None

    b1, b2 = st.columns(2)
    if b1.button("Start in SUMO-GUI", type="primary"):
        if st.session_state.live_proc is not None and st.session_state.live_proc.poll() is None:
            st.warning("A live simulation is already running. Click Stop first.")
        else:
            log_file = Path(tempfile.gettempdir()) / f"traffiq_live_{int(time.time())}.log"
            fh = log_file.open("w", encoding="utf-8")
            proc = subprocess.Popen(
                cmd_args,
                cwd=str(PROJECT_ROOT),
                stdout=fh,
                stderr=subprocess.STDOUT,
                shell=False,
            )
            st.session_state.live_proc = proc
            st.session_state.live_log = str(log_file)
            st.success(f"Started SUMO-GUI (PID {proc.pid}).")

    if b2.button("Stop"):
        proc = st.session_state.live_proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            st.info("Sent stop signal to simulation.")
        st.session_state.live_proc = None

    log_path_str = st.session_state.get("live_log")
    if log_path_str and Path(log_path_str).is_file():
        text = Path(log_path_str).read_text(encoding="utf-8", errors="replace")
        st.subheader("Live Cycle Log")
        st.text_area("stdout", value=text[-4000:], height=220)

        # Parse adaptive/fixed cycle lines if present.
        pattern = re.compile(
            r"\[ADAPTIVE\] cycle (\d+) \| t=(\d+) \| q_NS=(\d+) q_EW=(\d+) .*? \| g_NS=(\d+) g_EW=(\d+)"
        )
        matches = pattern.findall(text)
        if matches:
            cyc_df = pd.DataFrame(
                matches, columns=["cycle", "t", "q_NS", "q_EW", "g_NS", "g_EW"]
            ).astype(int)
            st.dataframe(cyc_df, use_container_width=True, hide_index=True)

        proc = st.session_state.live_proc
        if proc is not None and proc.poll() is None:
            time.sleep(1.0)
            st.rerun()
