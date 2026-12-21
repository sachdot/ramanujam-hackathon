"""Smoke test for simulation/runner.py and FixedTimeController."""

import csv
import json

from algorithms.fixed_controller import FixedTimeController
from simulation.runner import RESULTS_DIR, TIMESERIES_COLUMNS, VEHICLES_DIR, run_simulation

EXPECTED_SUMMARY_KEYS = {
    "avg_waiting_time",
    "avg_travel_time",
    "avg_queue_length",
    "max_queue_length",
    "throughput",
    "vehicles_still_in_network_at_end",
    "max_waiting_per_direction",
}


def test_runner_short_fixed_simulation():
    tag = "pytest_runner_smoke"
    rates = {"N": 400, "S": 400, "E": 400, "W": 400}
    controller = FixedTimeController(green_ns=30, green_ew=30, yellow=3)

    timeseries_file = RESULTS_DIR / f"{tag}_timeseries.csv"
    summary_file = RESULTS_DIR / f"{tag}_summary.json"
    tripinfo_file = RESULTS_DIR / f"{tag}_tripinfo.xml"
    route_file = VEHICLES_DIR / f"{tag}.rou.xml"

    try:
        summary = run_simulation(
            controller=controller,
            rates=rates,
            duration=120,
            seed=42,
            gui=False,
            tag=tag,
        )

        # Verify timeseries CSV exists, has expected columns, and non-negative queues.
        assert timeseries_file.is_file()
        with timeseries_file.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            assert reader.fieldnames == TIMESERIES_COLUMNS
            rows = list(reader)

        assert len(rows) == 120
        for row in rows:
            for col in ("queue_N", "queue_S", "queue_E", "queue_W", "total_queue"):
                assert int(row[col]) >= 0
            # Verify total_queue matches sum of individual approaches.
            assert int(row["total_queue"]) == (
                int(row["queue_N"])
                + int(row["queue_S"])
                + int(row["queue_E"])
                + int(row["queue_W"])
            )

        # Verify fixed-time controller cycled phases 0 -> 1 -> 2 -> 3.
        phases_seen = {int(row["current_phase"]) for row in rows}
        assert phases_seen == {0, 1, 2, 3}

        # Verify summary JSON exists and contains all required keys.
        assert summary_file.is_file()
        with summary_file.open("r", encoding="utf-8") as fh:
            loaded_summary = json.load(fh)

        assert EXPECTED_SUMMARY_KEYS.issubset(loaded_summary.keys())
        assert EXPECTED_SUMMARY_KEYS.issubset(summary.keys())
        assert set(loaded_summary["max_waiting_per_direction"].keys()) == {"N", "S", "E", "W"}
        assert loaded_summary["throughput"] > 0
    finally:
        # Keep workspace clean after smoke test finishes.
        for path in (timeseries_file, summary_file, tripinfo_file, route_file):
            path.unlink(missing_ok=True)
