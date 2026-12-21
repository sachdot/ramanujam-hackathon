"""Fixed-time baseline traffic signal controller controlled via TraCI.

Even though this controller uses fixed timings, it actively manages the
traffic light through TraCI (phase + phase duration) rather than relying on
the static program in intersection.net.xml. Adaptive controllers later use
the exact same control mechanism for a fair, apples-to-apples comparison.
"""

from algorithms.base_controller import BaseController

# Exact 12-character phase state strings matching simulation/network/tll.tll.xml.
# Order of links: N(r,s,l) E(r,s,l) S(r,s,l) W(r,s,l)
PHASE_NS_GREEN = "GGgrrrGGgrrr"
PHASE_NS_YELLOW = "yyyrrryyyrrr"
PHASE_EW_GREEN = "rrrGGgrrrGGg"
PHASE_EW_YELLOW = "rrryyyrrryyy"

# Keep SUMO's internal phase timer huge so SUMO never switches on its own;
# Python's step(t) decides every transition explicitly.
_MANUAL_HOLD_SECONDS = 10_000.0


class FixedTimeController(BaseController):
    """Cycles N-S green -> N-S yellow -> E-W green -> E-W yellow on fixed times."""

    def __init__(
        self,
        green_ns: int = 30,
        green_ew: int = 30,
        yellow: int = 3,
        tls_id: str = "C",
        log_cycles: bool = False,
    ) -> None:
        super().__init__(tls_id=tls_id)

        if green_ns <= 0 or green_ew <= 0 or yellow <= 0:
            raise ValueError("green_ns, green_ew, and yellow must all be strictly positive.")

        self.green_ns = int(green_ns)
        self.green_ew = int(green_ew)
        self.yellow = int(yellow)
        self.log_cycles = bool(log_cycles)

        # (phase_index, state_string, duration_seconds)
        self.phase_plan = [
            (0, PHASE_NS_GREEN, self.green_ns),
            (1, PHASE_NS_YELLOW, self.yellow),
            (2, PHASE_EW_GREEN, self.green_ew),
            (3, PHASE_EW_YELLOW, self.yellow),
        ]

        self._current_index = 0
        self._elapsed_in_phase = 0
        self._cycle_number = 0
        self._initialized = False

    def _install_program(self) -> None:
        """Install our 4-phase definition in SUMO so state strings always match."""
        traci = self.traci
        phases = [
            traci.trafficlight.Phase(_MANUAL_HOLD_SECONDS, state)
            for _, state, _ in self.phase_plan
        ]
        logic = traci.trafficlight.Logic(
            programID="traffiq_controller",
            type=0,  # static/manual (TraCI sets transitions)
            currentPhaseIndex=0,
            phases=phases,
        )
        traci.trafficlight.setProgramLogic(self.tls_id, logic)
        traci.trafficlight.setProgram(self.tls_id, "traffiq_controller")

    def _apply_phase(self, phase_index: int) -> None:
        """Switch the traffic light to the given phase and hold it under TraCI."""
        _, _, duration = self.phase_plan[phase_index]
        self.traci.trafficlight.setPhase(self.tls_id, phase_index)
        # Keep the reported duration aligned with the configured phase length
        # while preventing premature automatic switching.
        self.traci.trafficlight.setPhaseDuration(self.tls_id, float(duration) + _MANUAL_HOLD_SECONDS)
        self._current_index = phase_index
        self._elapsed_in_phase = 0

    def step(self, t: int) -> None:
        """Advance the fixed-time cycle by one simulation second."""
        if self.traci is None:
            raise RuntimeError("TraCI is not attached. Call attach_traci(traci) first.")

        if not self._initialized:
            self._install_program()
            self._cycle_number = 1
            if self.log_cycles:
                print(
                    f"[FIXED] cycle {self._cycle_number} | "
                    f"g_NS={self.green_ns} g_EW={self.green_ew}",
                    flush=True,
                )
            self._apply_phase(0)
            self._initialized = True
            return

        self._elapsed_in_phase += 1
        _, _, phase_duration = self.phase_plan[self._current_index]

        if self._elapsed_in_phase >= phase_duration:
            next_index = (self._current_index + 1) % len(self.phase_plan)
            if next_index == 0:
                self._cycle_number += 1
                if self.log_cycles:
                    print(
                        f"[FIXED] cycle {self._cycle_number} | "
                        f"g_NS={self.green_ns} g_EW={self.green_ew}",
                        flush=True,
                    )
            self._apply_phase(next_index)
