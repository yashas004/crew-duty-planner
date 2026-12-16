"""The validator accepts legal plans, rejects broken ones, and guards the planner."""

import copy
import json
import unittest
from unittest import mock

from crewplan import (
    InvalidPlanError,
    PlanningError,
    assert_valid_plan,
    build_snapshots,
    parse_instance,
    plan_all,
    validate_plan,
)

from .helpers import EXAMPLE_PATH, make_instance


class ExampleFixture(unittest.TestCase):
    def setUp(self):
        with open(EXAMPLE_PATH, encoding="utf-8") as handle:
            self.instance = parse_instance(json.load(handle))
        self.base, self.delayed = build_snapshots(self.instance)
        self.good_base = {
            "snapshot": "base",
            "selected": ["P1", "P4"],
            "uncovered": [],
            "status": "COMPLETE",
        }

    def check(self, plan, snapshot=None):
        return validate_plan(snapshot or self.base, self.instance.proposals, plan)

    def assert_rejected(self, plan, fragment, snapshot=None):
        errors = self.check(plan, snapshot)
        self.assertTrue(errors, "plan was accepted but should be rejected")
        self.assertTrue(
            any(fragment in e for e in errors), "no error mentioning %r in %r" % (fragment, errors)
        )


class Acceptance(ExampleFixture):
    def test_accepts_the_planner_output_for_every_snapshot(self):
        result = plan_all(self.instance)
        for snapshot, entry in zip(build_snapshots(self.instance), result["plans"]):
            self.assertEqual(validate_plan(snapshot, self.instance.proposals, entry), [])

    def test_accepts_a_legal_plan_even_when_a_better_one_exists(self):
        weaker = {
            "snapshot": "base",
            "selected": ["P2"],
            "uncovered": ["L3", "L4", "L5"],
            "status": "PARTIAL",
        }
        self.assertEqual(self.check(weaker), [])

    def test_accepts_an_empty_plan_when_it_is_reported_honestly(self):
        empty = {
            "snapshot": "base",
            "selected": [],
            "uncovered": ["L1", "L2", "L3", "L4", "L5"],
            "status": "PARTIAL",
        }
        self.assertEqual(self.check(empty), [])

    def test_order_within_selected_and_uncovered_is_free(self):
        plan = {
            "snapshot": "delay-L3",
            "selected": ["P4", "P2"],
            "uncovered": ["L3"],
            "status": "PARTIAL",
        }
        self.assertEqual(self.check(plan, self.delayed), [])


class Rejection(ExampleFixture):
    def test_wrong_snapshot_label(self):
        plan = dict(self.good_base, snapshot="delay-L3")
        self.assert_rejected(plan, "snapshot label")

    def test_unknown_duty_id(self):
        plan = dict(self.good_base, selected=["P1", "P99"])
        self.assert_rejected(plan, "unknown duty id")

    def test_duty_selected_twice(self):
        plan = dict(self.good_base, selected=["P4", "P4"])
        self.assert_rejected(plan, "more than once")

    def test_more_duties_than_crews(self):
        inst = make_instance(
            [("L1", "A", "B", 0, 10), ("L2", "C", "D", 0, 10), ("L3", "E", "F", 0, 10)],
            {"D1": ["L1"], "D2": ["L2"], "D3": ["L3"]},
        )
        plan = {"snapshot": "base", "selected": ["D1", "D2", "D3"], "uncovered": [], "status": "COMPLETE"}
        errors = validate_plan(build_snapshots(inst)[0], inst.proposals, plan)
        self.assertTrue(any("crews" in e for e in errors), errors)

    def test_two_duties_sharing_a_leg(self):
        # P1 and P2 both fly L1 and L2.
        plan = {"snapshot": "base", "selected": ["P1", "P2"], "uncovered": ["L4", "L5"], "status": "PARTIAL"}
        self.assert_rejected(plan, "flown by both")

    def test_duty_that_is_illegal_in_the_current_timetable(self):
        plan = {"snapshot": "delay-L3", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"}
        self.assert_rejected(plan, "not legal", snapshot=self.delayed)

    def test_uncovered_list_missing_a_leg(self):
        plan = {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": [], "status": "PARTIAL"}
        self.assert_rejected(plan, "missing from 'uncovered'", snapshot=self.delayed)

    def test_uncovered_list_with_a_leg_that_is_flown(self):
        plan = dict(self.good_base, uncovered=["L1"], status="PARTIAL")
        self.assert_rejected(plan, "flown by a selected duty")

    def test_uncovered_list_with_a_repeated_leg(self):
        plan = {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3", "L3"], "status": "PARTIAL"}
        self.assert_rejected(plan, "appears 2 times", snapshot=self.delayed)

    def test_uncovered_list_with_an_unknown_leg(self):
        plan = {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3", "L42"], "status": "PARTIAL"}
        self.assert_rejected(plan, "unknown leg", snapshot=self.delayed)

    def test_complete_status_with_uncovered_legs(self):
        plan = {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3"], "status": "COMPLETE"}
        self.assert_rejected(plan, "should be PARTIAL", snapshot=self.delayed)

    def test_partial_status_with_nothing_uncovered(self):
        plan = dict(self.good_base, status="PARTIAL")
        self.assert_rejected(plan, "should be COMPLETE")

    def test_missing_fields(self):
        plan = copy.deepcopy(self.good_base)
        del plan["status"]
        self.assert_rejected(plan, "missing field")

    def test_wrong_types(self):
        self.assert_rejected(dict(self.good_base, selected="P1"), "'selected' must be a list")
        self.assertTrue(self.check("not an object"))
        self.assertTrue(self.check(None))


class WiredIntoThePlanner(unittest.TestCase):
    def test_plan_all_refuses_to_return_a_plan_the_validator_rejects(self):
        inst = make_instance([("L1", "A", "B", 0, 10)], {"D": ["L1"]})
        with mock.patch(
            "crewplan.solver.assert_valid_plan", side_effect=InvalidPlanError("forced failure")
        ) as validator:
            with self.assertRaises(PlanningError):
                plan_all(inst)
        self.assertTrue(validator.called)

    def test_plan_all_validates_once_per_snapshot(self):
        inst = make_instance(
            [("L1", "A", "B", 0, 10)],
            {"D": ["L1"]},
            updates=[("u1", "L1", 0, 11), ("u2", "L1", 0, 12)],
        )
        with mock.patch("crewplan.solver.assert_valid_plan") as validator:
            plan_all(inst)
        self.assertEqual(validator.call_count, 3)

    def test_assert_valid_plan_raises_with_all_problems(self):
        inst = make_instance([("L1", "A", "B", 0, 10)], {"D": ["L1"]})
        snapshot = build_snapshots(inst)[0]
        bad = {"snapshot": "nope", "selected": ["Z"], "uncovered": [], "status": "COMPLETE"}
        with self.assertRaises(InvalidPlanError) as ctx:
            assert_valid_plan(snapshot, inst.proposals, bad)
        message = str(ctx.exception)
        self.assertIn("snapshot label", message)
        self.assertIn("unknown duty id", message)


if __name__ == "__main__":
    unittest.main()
