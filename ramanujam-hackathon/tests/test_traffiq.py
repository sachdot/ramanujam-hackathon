"""Tests for the TRAFFIQ reference engine (run: python -m unittest or pytest)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from traffiq.model import (
    CAPACITY,
    FIXED_SPLIT,
    G_MAX,
    G_MIN,
    SLOTS,
    cycle_law,
    main_departures,
    queue_cost,
    queue_only_split,
    safe_split,
)
from traffiq.simulate import SCENARIOS, WORKED_SCENARIO, make_inputs, simulate
from traffiq.verify import TRIPLES, one_cycle_loss_bound, verify_all

ROOT = Path(__file__).resolve().parent.parent


class TestOneCycleMath(unittest.TestCase):
    def test_worked_example_from_deck(self):
        law = cycle_law(main_queue=32, side_queue=22, link_occupancy=23, release=0, error=-1, margin=2)
        self.assertEqual(law["room"], 7)
        self.assertEqual(law["reading"], 6)
        self.assertEqual(law["upper_bound"], 8)
        self.assertEqual(law["g0"], 20)
        self.assertEqual(law["g_star"], 8)
        self.assertEqual(law["green"]["queue_only"], (40, 20))
        self.assertEqual(law["green"]["traffic"], (16, 44))
        self.assertEqual(law["departures"]["queue_only"], {"main": 7, "side": 10})
        self.assertEqual(law["departures"]["traffic"], {"main": 7, "side": 22})
        self.assertEqual(law["departures"]["fixed"], {"main": 7, "side": 15})
        self.assertEqual(law["loss_vs_queue_only"], 0)
        self.assertEqual(law["loss_bound"], 0)

    def test_cost_table_matches_deck(self):
        self.assertEqual(queue_cost(5, 32, 22), 729)
        self.assertEqual(queue_cost(20, 32, 22), 288)
        self.assertEqual(queue_cost(25, 32, 22), 338)
        for g in range(G_MIN, G_MAX + 1):
            self.assertLessEqual(queue_cost(20, 32, 22), queue_cost(g, 32, 22))

    def test_split_bounds(self):
        for main_q in range(0, 61, 3):
            for side_q in range(0, 61, 3):
                g0 = queue_only_split(main_q, side_q)
                self.assertGreaterEqual(g0, G_MIN)
                self.assertLessEqual(g0, G_MAX)
                for upper in range(0, CAPACITY + 1):
                    g = safe_split(g0, main_q, upper)
                    self.assertGreaterEqual(g, G_MIN)
                    self.assertLessEqual(g, g0)

    def test_safe_split_takes_the_largest_safe_transfer(self):
        self.assertEqual(safe_split(20, 32, 0), 5)
        self.assertEqual(safe_split(20, 32, 8), 8)
        self.assertEqual(safe_split(20, 12, 30), 12)
        self.assertEqual(safe_split(3, 32, 30), 5)  # the 5-slot floor always applies

    def test_release_happens_before_a_serves(self):
        law = cycle_law(main_queue=30, side_queue=10, link_occupancy=25, release=20, error=0, margin=0)
        # B removes 20 vehicles: 5 remain, 25 free spaces.
        self.assertEqual(law["link_after_release"], 5)
        self.assertEqual(law["room"], 25)

    def test_exhaustive_guarantee(self):
        result = verify_all()
        self.assertEqual(result["triples"], TRIPLES)
        self.assertEqual(result["triples"], 115351)
        self.assertEqual(result["guarantee_failures"], 0)
        self.assertEqual(result["minimality_failures"], 0)
        self.assertEqual(result["cost_failures"], 0)
        self.assertEqual(result["bound_violations"], 0)

    def test_loss_bound_helper(self):
        for main_q in (0, 12, 32, 60):
            for side_q in (0, 7, 22, 60):
                for upper in (0, 5, 12, 30):
                    self.assertTrue(one_cycle_loss_bound(main_q, side_q, upper)["holds"])

    def test_past_the_bound_loss_is_at_most_r_minus_u(self):
        # g0 = 20, M = 32, U = 8. At R = 12 the queue-only flow is 12, TRAFFIQ gets 8: loss 4 = R - U.
        self.assertEqual(main_departures(20, 32, 12) - main_departures(8, 32, 12), 4)
        self.assertEqual(main_departures(20, 32, 8) - main_departures(8, 32, 8), 0)


class TestSimulation(unittest.TestCase):
    def test_worked_scenario_one_cycle(self):
        scenario = WORKED_SCENARIO
        inputs = make_inputs(0, scenario, 2)
        expected = {"fixed": (15, 7, 15), "queue_only": (20, 7, 10), "traffic": (8, 7, 22)}
        for controller, (g, x_main, x_side) in expected.items():
            result = simulate(controller, scenario, inputs, margin=2, record_trace=True)
            row = result.trace[0]
            self.assertEqual((row["g"], row["x_main"], row["x_side"]), (g, x_main, x_side))
        self.assertEqual(simulate("fixed", scenario, inputs).crossed_side, 15)

    def test_invariants_on_bottleneck(self):
        scenario = SCENARIOS["bottleneck"]
        for seed in range(5):
            inputs = make_inputs(seed, scenario, error_range=2)
            for controller in ("fixed", "queue_only", "traffic"):
                result = simulate(controller, scenario, inputs, margin=2, record_trace=True)
                self.assertEqual(len(result.trace), scenario.cycles)
                for row in result.trace:
                    self.assertLessEqual(row["link_after"], CAPACITY)
                    self.assertGreaterEqual(row["main_after"], 0)
                    self.assertGreaterEqual(row["side_after"], 0)
                    self.assertEqual(row["queue_after"], row["main_after"] + row["side_after"])
                    self.assertEqual(row["link_after"], row["link_before"] + row["x_main"])
                    if controller == "traffic":
                        self.assertLessEqual(row["loss"], max(0, row["room"] - row["upper_bound"]))
                    self.assertGreaterEqual(row["g"], G_MIN)
                    self.assertLessEqual(row["g"], G_MAX)

    def test_margin_equal_to_error_range_gives_no_loss(self):
        scenario = SCENARIOS["bottleneck"]
        for seed in range(10):
            inputs = make_inputs(seed, scenario, error_range=2)
            result = simulate("traffic", scenario, inputs, margin=2)
            self.assertEqual(result.cycles_with_loss, 0)
            self.assertEqual(result.total_loss, 0)

    def test_missing_margin_costs_main_departures(self):
        scenario = SCENARIOS["bottleneck"]
        losses = sum(simulate("traffic", scenario, make_inputs(seed, scenario, 2), margin=0).cycles_with_loss for seed in range(20))
        self.assertGreater(losses, 0)

    def test_traffic_beats_queue_only_in_bottleneck(self):
        scenario = SCENARIOS["bottleneck"]
        qo = sum(simulate("queue_only", scenario, make_inputs(seed, scenario, 2)).mean_queue for seed in range(20))
        tf = sum(simulate("traffic", scenario, make_inputs(seed, scenario, 2)).mean_queue for seed in range(20))
        self.assertLess(tf, qo)

    def test_open_road_adaptive_rules_tie(self):
        scenario = SCENARIOS["open_road"]
        qo = sum(simulate("queue_only", scenario, make_inputs(seed, scenario, 2)).mean_queue for seed in range(10))
        tf = sum(simulate("traffic", scenario, make_inputs(seed, scenario, 2)).mean_queue for seed in range(10))
        self.assertAlmostEqual(tf, qo, places=6)


class TestPublishedResults(unittest.TestCase):
    def test_results_json_is_consistent_with_engine(self):
        path = ROOT / "app" / "data" / "results.json"
        if not path.is_file():
            self.skipTest("app/data/results.json not generated yet")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["verification"]["triples"], 115351)
        self.assertEqual(data["verification"]["guarantee_failures"], 0)
        self.assertEqual(data["worked_example"]["law"]["g_star"], 8)
        self.assertEqual(len(data["cost_table"]), 21)
        bn = data["benchmark"]["scenarios"]["bottleneck"]["controllers"]
        self.assertLess(bn["traffic"]["mean_queue"], bn["queue_only"]["mean_queue"])
        self.assertEqual(bn["traffic"]["cycles_with_loss"], 0)
        margins = {(r["error_range"], r["margin"]): r for r in data["sensor_error"]}
        self.assertEqual(margins[(2, 2)]["loss_cycles"], 0)
        self.assertEqual(margins[(5, 5)]["loss_cycles"], 0)
        self.assertGreater(margins[(2, 0)]["loss_cycles"], 0)


if __name__ == "__main__":
    unittest.main()
