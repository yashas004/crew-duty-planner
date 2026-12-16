"""Replanning when times change (1c), including the brief's worked example."""

import json
import unittest

from crewplan import build_snapshots, check_duty, parse_instance, plan_all

from .helpers import EXAMPLE_PATH, leg_objects, make_instance


class BriefWorkedExample(unittest.TestCase):
    def setUp(self):
        with open(EXAMPLE_PATH, encoding="utf-8") as handle:
            self.instance = parse_instance(json.load(handle))

    def test_matches_the_expected_output_in_the_brief(self):
        expected = {
            "plans": [
                {"snapshot": "base", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"},
                {
                    "snapshot": "delay-L3",
                    "selected": ["P2", "P4"],
                    "uncovered": ["L3"],
                    "status": "PARTIAL",
                },
            ]
        }
        self.assertEqual(plan_all(self.instance), expected)

    def test_p1_is_legal_before_the_update_and_illegal_after(self):
        before, after = build_snapshots(self.instance)
        p1 = self.instance.proposals["P1"]
        self.assertTrue(check_duty([before.legs[x] for x in p1]).legal)
        broken = check_duty([after.legs[x] for x in p1])
        self.assertFalse(broken.legal)
        # Both connections are still 15 minutes. Only the 90 minute limit fails.
        self.assertIn("95", broken.reason)

    def test_p2_and_p3_tie_after_the_delay(self):
        # The brief says P3 + P4 scores the same as P2 + P4, so either is an
        # acceptable answer. Both duties are legal, fly two legs and wait the
        # same total time. Only P4 is shared, so the choice is P2 versus P3.
        _, after = build_snapshots(self.instance)
        checks = {
            duty_id: check_duty([after.legs[x] for x in self.instance.proposals[duty_id]])
            for duty_id in ("P2", "P3")
        }
        self.assertTrue(all(c.legal for c in checks.values()))
        self.assertEqual(checks["P2"].wait, checks["P3"].wait)
        self.assertEqual(len(self.instance.proposals["P2"]), len(self.instance.proposals["P3"]))


class ChangesAccumulate(unittest.TestCase):
    LEGS = [
        ("L1", "A", "B", 0, 20),
        ("L2", "B", "C", 35, 55),
        ("L3", "C", "D", 70, 90),
        ("L4", "X", "Y", 8, 30),
    ]
    PROPOSALS = {"P1": ["L1", "L2", "L3"], "P4": ["L4"]}

    def test_each_update_builds_on_the_previous_ones(self):
        inst = make_instance(
            self.LEGS,
            self.PROPOSALS,
            updates=[
                ("delay-L3", "L3", 70, 95),     # P1 becomes too long
                ("touch-L4", "L4", 8, 31),      # unrelated change, delay must persist
                ("restore-L3", "L3", 70, 90),   # P1 is legal again
            ],
        )
        plans = plan_all(inst)["plans"]
        self.assertEqual([p["snapshot"] for p in plans], ["base", "delay-L3", "touch-L4", "restore-L3"])
        self.assertEqual(plans[0]["selected"], ["P1", "P4"])
        self.assertEqual(plans[1]["selected"], ["P4"])
        self.assertEqual(plans[2]["selected"], ["P4"])   # L3 still delayed
        self.assertEqual(plans[3]["selected"], ["P1", "P4"])
        self.assertEqual(plans[3]["status"], "COMPLETE")

    def test_uncovered_legs_are_each_listed_once_after_a_break(self):
        inst = make_instance(
            self.LEGS, self.PROPOSALS, updates=[("delay-L3", "L3", 70, 95)]
        )
        entry = plan_all(inst)["plans"][1]
        self.assertEqual(sorted(entry["uncovered"]), ["L1", "L2", "L3"])
        self.assertEqual(len(entry["uncovered"]), len(set(entry["uncovered"])))

    def test_an_update_that_changes_nothing_keeps_the_plan(self):
        inst = make_instance(
            self.LEGS, self.PROPOSALS, updates=[("same", "L1", 0, 20)]
        )
        plans = plan_all(inst)["plans"]
        self.assertEqual(plans[0]["selected"], plans[1]["selected"])

    def test_an_update_can_make_a_duty_usable(self):
        inst = make_instance(
            [("L1", "A", "B", 0, 20), ("L2", "B", "C", 30, 50)],   # gap 10, illegal
            {"D": ["L1", "L2"]},
            updates=[("later-L2", "L2", 35, 55)],                    # gap 15, legal
        )
        plans = plan_all(inst)["plans"]
        self.assertEqual(plans[0]["selected"], [])
        self.assertEqual(plans[1]["selected"], ["D"])

    def test_snapshots_do_not_modify_the_original_timetable(self):
        inst = make_instance(self.LEGS, self.PROPOSALS, updates=[("delay-L3", "L3", 70, 95)])
        build_snapshots(inst)
        self.assertEqual(leg_objects(inst, "L3")[0].arrive, 90)


if __name__ == "__main__":
    unittest.main()
