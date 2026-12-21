"""Unit tests for AdaptiveController smoothing and scenario flow segments."""

from types import SimpleNamespace
import xml.etree.ElementTree as ET

from algorithms.adaptive_controller import AdaptiveController
from simulation.scenarios import SCENARIOS
from simulation.traffic_simulation import generate_routes


class _FakeTraCI:
    """Minimal mock of TraCI API for testing AdaptiveController without SUMO."""

    def __init__(self) -> None:
        self.queues = {"N2C": 0, "S2C": 0, "E2C": 0, "W2C": 0}
        self.veh_ids = {"N2C": [], "S2C": [], "E2C": [], "W2C": []}
        self.waits = {}
        self.edge = SimpleNamespace(
            getLastStepHaltingNumber=lambda e: self.queues[e],
            getLastStepVehicleIDs=lambda e: list(self.veh_ids[e]),
        )
        self.vehicle = SimpleNamespace(
            getAccumulatedWaitingTime=lambda vid: self.waits.get(vid, 0.0),
        )
        self.trafficlight = SimpleNamespace(
            Phase=lambda dur, state: (dur, state),
            Logic=lambda **kwargs: kwargs,
            setProgramLogic=lambda *args: None,
            setProgram=lambda *args: None,
            setPhase=lambda *args: None,
            setPhaseDuration=lambda *args: None,
        )


def test_adaptive_max_change_limit_is_respected():
    fake = _FakeTraCI()
    ctrl = AdaptiveController(
        method="optimizer",
        C=66,
        g_min=10,
        g_max=50,
        yellow=3,
        max_change=10,
    )
    ctrl.attach_traci(fake)

    # Alternate extreme queues between NS and EW across multiple cycles.
    cycle_seconds = 66
    for t in range(cycle_seconds * 6):
        cycle_idx = t // cycle_seconds
        if cycle_idx % 2 == 1:
            fake.queues = {"N2C": 25, "S2C": 25, "E2C": 0, "W2C": 0}
            fake.veh_ids = {"N2C": [f"n_{t}"], "S2C": [f"s_{t}"], "E2C": [], "W2C": []}
        else:
            fake.queues = {"N2C": 0, "S2C": 0, "E2C": 25, "W2C": 25}
            fake.veh_ids = {"N2C": [], "S2C": [], "E2C": [f"e_{t}"], "W2C": [f"w_{t}"]}
        ctrl.step(t)

    assert len(ctrl.decisions) >= 5
    for prev, curr in zip(ctrl.decisions, ctrl.decisions[1:]):
        delta = abs(curr["g_NS"] - prev["g_NS"])
        assert delta <= 10, f"Exceeded max_change=10: {prev['g_NS']} -> {curr['g_NS']}"
        assert 10 <= curr["g_NS"] <= 50
        assert 10 <= curr["g_EW"] <= 50
        assert curr["g_NS"] + curr["g_EW"] == 60


def test_surge_scenario_generates_segmented_flows(tmp_path):
    route_file = tmp_path / "surge_test.rou.xml"
    surge = SCENARIOS["surge"]
    generate_routes(surge["rates"], surge["duration"], seed=7, output_file=route_file)

    root = ET.parse(route_file).getroot()
    n_flows = [f.attrib for f in root.findall("flow") if f.attrib["id"].startswith("flow_N")]
    assert len(n_flows) == 3
    assert [(f["begin"], f["end"], f["vehsPerHour"]) for f in n_flows] == [
        ("0", "600", "300"),
        ("600", "1200", "900"),
        ("1200", "1800", "300"),
    ]
    # All <flow> elements must be sorted by begin time so SUMO loads every direction.
    all_begins = [int(f.attrib["begin"]) for f in root.findall("flow")]
    assert all_begins == sorted(all_begins)
