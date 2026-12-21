"""Adaptive traffic signal controller using cycle-level optimization via TraCI.

Uses the exact same BaseController interface, 4-phase state strings, and
setPhase / setPhaseDuration control mechanism as FixedTimeController so the
comparison against the baseline is completely fair.
"""

from pathlib import Path
from typing import Dict, List, Optional, Set
import csv

from algorithms.base_controller import BaseController
from algorithms.fixed_controller import (
    PHASE_EW_GREEN,
    PHASE_EW_YELLOW,
    PHASE_NS_GREEN,
    PHASE_NS_YELLOW,
)
from optimization.signal_optimizer import optimize_green_split

# Incoming edges belonging to each signal group.
GROUP_EDGES: Dict[str, tuple[str, str]] = {
    "NS": ("N2C", "S2C"),
    "EW": ("E2C", "W2C"),
}

DECISION_COLUMNS: List[str] = [
    "cycle",
    "time",
    "q_NS",
    "q_EW",
    "lambda_NS",
    "lambda_EW",
    "g_NS",
    "g_EW",
]

# Keep SUMO's internal phase timer large so Python drives every transition.
_MANUAL_HOLD_SECONDS = 10_000.0


class AdaptiveController(BaseController):
    """Adjusts NS/EW green splits at the start of every cycle while staying safe."""

    def __init__(
        self,
        method: str = "optimizer",
        C: int = 66,
        g_min: int = 10,
        g_max: int = 50,
        yellow: int = 3,
        s: float = 0.5,
        ema_alpha: float = 0.5,
        max_change: Optional[int] = None,
        tls_id: str = "C",
        log_cycles: bool = False,
    ) -> None:
        super().__init__(tls_id=tls_id)

        if method not in {"optimizer", "optimizer_v2", "optimizer_v3", "proportional"}:
            raise ValueError(
                f"Unknown method '{method}'. Choose 'optimizer', 'optimizer_v2', 'optimizer_v3', or 'proportional'."
            )
        if yellow <= 0:
            raise ValueError(f"yellow must be strictly positive, got {yellow}.")
        if not (0.0 < ema_alpha <= 1.0):
            raise ValueError(f"ema_alpha must be in (0, 1], got {ema_alpha}.")
        if max_change is not None and max_change < 0:
            raise ValueError(f"max_change must be non-negative or None, got {max_change}.")

        self.method = method
        self.C = int(C)
        self.yellow = int(yellow)
        self.L = 2 * self.yellow
        self.g_min = int(g_min)
        self.g_max = int(g_max)
        self.s = float(s)
        self.ema_alpha = float(ema_alpha)
        self.max_change = int(max_change) if max_change is not None else None
        self.log_cycles = bool(log_cycles)

        total_green = self.C - self.L
        if total_green <= 0 or not (2 * self.g_min <= total_green <= 2 * self.g_max):
            raise ValueError(
                f"Infeasible cycle parameters: C={self.C}, yellow={self.yellow}, "
                f"g_min={self.g_min}, g_max={self.g_max}."
            )

        self._phase_states = [
            PHASE_NS_GREEN,
            PHASE_NS_YELLOW,
            PHASE_EW_GREEN,
            PHASE_EW_YELLOW,
        ]
        # Updated at the start of every cycle; defaults to even split.
        self._phase_durations = [
            total_green // 2,
            self.yellow,
            total_green - (total_green // 2),
            self.yellow,
        ]

        self._current_index = 0
        self._elapsed_in_phase = 0
        self._cycle_number = 0
        self._initialized = False

        # Arrival-rate estimation state (unique vehicle IDs seen per group).
        self._seen_ids: Dict[str, Set[str]] = {"NS": set(), "EW": set()}
        self._new_ids_this_cycle: Dict[str, Set[str]] = {"NS": set(), "EW": set()}
        self._lambda_est: Dict[str, float] = {"NS": 0.0, "EW": 0.0}

        # Cycle-by-cycle log exported by simulation/runner.py.
        self.decisions: List[Dict[str, object]] = []

    def _install_program(self) -> None:
        """Install our 4-phase definition in SUMO so state strings always match."""
        traci = self.traci
        phases = [
            traci.trafficlight.Phase(_MANUAL_HOLD_SECONDS, state)
            for state in self._phase_states
        ]
        logic = traci.trafficlight.Logic(
            programID="traffiq_controller",
            type=0,
            currentPhaseIndex=0,
            phases=phases,
        )
        traci.trafficlight.setProgramLogic(self.tls_id, logic)
        traci.trafficlight.setProgram(self.tls_id, "traffiq_controller")

    def _apply_phase(self, phase_index: int) -> None:
        """Switch the traffic light to phase_index and hold it under TraCI."""
        duration = self._phase_durations[phase_index]
        self.traci.trafficlight.setPhase(self.tls_id, phase_index)
        self.traci.trafficlight.setPhaseDuration(self.tls_id, float(duration) + _MANUAL_HOLD_SECONDS)
        self._current_index = phase_index
        self._elapsed_in_phase = 0

    def _record_arrivals(self) -> None:
        """Track new vehicle IDs appearing on each group's incoming edges."""
        for group, edges in GROUP_EDGES.items():
            for edge in edges:
                for vid in self.traci.edge.getLastStepVehicleIDs(edge):
                    if vid not in self._seen_ids[group]:
                        self._seen_ids[group].add(vid)
                        self._new_ids_this_cycle[group].add(vid)

    def _measure_group_state(self) -> tuple[Dict[str, int], Dict[str, float]]:
        """Read halting queue count and accumulated waiting time for NS and EW."""
        queues: Dict[str, int] = {}
        waits: Dict[str, float] = {}

        for group, edges in GROUP_EDGES.items():
            q_total = 0
            w_total = 0.0
            for edge in edges:
                q_total += int(self.traci.edge.getLastStepHaltingNumber(edge))
                for vid in self.traci.edge.getLastStepVehicleIDs(edge):
                    w_total += float(self.traci.vehicle.getAccumulatedWaitingTime(vid))
            queues[group] = q_total
            waits[group] = w_total

        return queues, waits

    def _start_new_cycle(self, t: int) -> None:
        """Measure traffic, optimize NS/EW green split, log decision, start NS green."""
        self._cycle_number += 1
        queues, waits = self._measure_group_state()

        if self._cycle_number == 1:
            # First cycle has no completed previous cycle yet.
            self._lambda_est = {"NS": 0.0, "EW": 0.0}
        else:
            for group in ("NS", "EW"):
                raw_rate = len(self._new_ids_this_cycle[group]) / float(self.C)
                if self._cycle_number == 2:
                    # Initialize from the first full cycle rather than blending with 0.
                    self._lambda_est[group] = raw_rate
                else:
                    self._lambda_est[group] = (
                        self.ema_alpha * raw_rate
                        + (1.0 - self.ema_alpha) * self._lambda_est[group]
                    )

        # Reset arrival counter for the upcoming cycle.
        self._new_ids_this_cycle = {"NS": set(), "EW": set()}

        g_ns, g_ew = optimize_green_split(
            q=queues,
            lam=self._lambda_est,
            w=waits,
            C=self.C,
            L=self.L,
            g_min=self.g_min,
            g_max=self.g_max,
            s=self.s,
            method=self.method,
        )

        # Optional rate-of-change limit to prevent abrupt cycle-to-cycle swings.
        if self.max_change is not None and self._cycle_number > 1:
            prev_g_ns = self._phase_durations[0]
            low = max(self.g_min, prev_g_ns - self.max_change)
            high = min(self.g_max, prev_g_ns + self.max_change)
            g_ns = int(max(low, min(high, g_ns)))
            g_ew = (self.C - self.L) - g_ns

        # Explicit safety invariants before applying the split.
        assert self.g_min <= g_ns <= self.g_max
        assert self.g_min <= g_ew <= self.g_max
        assert g_ns + g_ew == self.C - self.L

        self._phase_durations = [g_ns, self.yellow, g_ew, self.yellow]
        self.decisions.append(
            {
                "cycle": self._cycle_number,
                "time": int(t),
                "q_NS": queues["NS"],
                "q_EW": queues["EW"],
                "lambda_NS": round(self._lambda_est["NS"], 4),
                "lambda_EW": round(self._lambda_est["EW"], 4),
                "g_NS": g_ns,
                "g_EW": g_ew,
            }
        )
        if self.log_cycles:
            print(
                f"[ADAPTIVE] cycle {self._cycle_number} | t={int(t)} | "
                f"q_NS={queues['NS']} q_EW={queues['EW']} | "
                f"lam_NS={self._lambda_est['NS']:.4f} lam_EW={self._lambda_est['EW']:.4f} | "
                f"g_NS={g_ns} g_EW={g_ew}",
                flush=True,
            )
        self._apply_phase(0)

    def step(self, t: int) -> None:
        """Advance the adaptive controller by one simulation second."""
        if self.traci is None:
            raise RuntimeError("TraCI is not attached. Call attach_traci(traci) first.")

        # Track newly arriving vehicles every second so none are missed.
        self._record_arrivals()

        if not self._initialized:
            self._install_program()
            self._start_new_cycle(t)
            self._initialized = True
            return

        self._elapsed_in_phase += 1
        current_duration = self._phase_durations[self._current_index]

        if self._elapsed_in_phase >= current_duration:
            next_index = (self._current_index + 1) % 4
            if next_index == 0:
                # Previous cycle completed (NS green -> NS yellow -> EW green -> EW yellow).
                self._start_new_cycle(t)
            else:
                self._apply_phase(next_index)

    def save_decisions(self, output_path: Path) -> Path:
        """Write cycle-by-cycle optimization decisions to CSV."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=DECISION_COLUMNS)
            writer.writeheader()
            writer.writerows(self.decisions)
        return output_path
