"""Base interface for all TRAFFIQ traffic signal controllers.

Any controller (fixed-time today, adaptive tomorrow) implements this small
interface so simulation/runner.py can swap controllers without changing a
single line of the simulation loop.
"""


class BaseController:
    """Abstract base class for traffic light controllers."""

    def __init__(self, tls_id: str = "C") -> None:
        self.tls_id = tls_id
        # Attached by simulation/runner.py right after traci.start().
        self.traci = None

    def attach_traci(self, traci_module) -> None:
        """Provide the active TraCI module to this controller."""
        self.traci = traci_module

    def step(self, t: int) -> None:
        """Called once per simulation second (t = 0, 1, 2, ...).

        Subclasses read live traffic state (if needed) via self.traci and
        control self.tls_id.
        """
        raise NotImplementedError("Subclasses must implement step(t).")
