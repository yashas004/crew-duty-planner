"""Plan selection: coverage first, then fewer crews, then least waiting (1b)."""

import unittest

from crewplan import check_duty, choose_plan, plan_all

from .helpers import base_snapshot, leg_objects, make_instance


def select(legs, proposals):
    inst = make_instance(legs, proposals)
    return choose_plan(base_snapshot(inst), inst.proposals)


class LongestDutyFirstLoses(unittest.TestCase):
    """A greedy planner that always grabs the longest duty covers 3 legs here.

    LONG flies L1, L2, L3 and nothing else on offer is free of those legs, so
    a longest-first choice stops at 3 legs. The two shorter duties S1 and S2
    together fly all four legs.
    """

    LEGS = [
        ("L1", "A", "B", 0, 10),
        ("L2", "B", "C", 25, 35),
        ("L3", "C", "D", 50, 60),
        ("L4", "B", "E", 30, 50),
    ]
    PROPOSALS = {
        "LONG": ["L1", "L2", "L3"],
        "S1": ["L1", "L4"],
        "S2": ["L2", "L3"],
    }

    def test_all_three_duties_are_legal(self):
        inst = make_instance(self.LEGS, self.PROPOSALS)
        for duty_id, leg_ids in inst.proposals.items():
            self.assertTrue(check_duty(leg_objects(inst, *leg_ids)).legal, duty_id)

    def test_longest_first_would_stop_at_three_legs(self):
        inst = make_instance(self.LEGS, self.PROPOSALS)
        long_legs = set(inst.proposals["LONG"])
        others_free_of_long = [
            k for k, v in inst.proposals.items() if k != "LONG" and not long_legs & set(v)
        ]
        self.assertEqual(others_free_of_long, [])  # nothing can join LONG

    def test_planner_covers_all_four_legs(self):
        self.assertEqual(select(self.LEGS, self.PROPOSALS), ("S1", "S2"))

    def test_end_to_end_status_is_complete(self):
        entry = plan_all(make_instance(self.LEGS, self.PROPOSALS))["plans"][0]
        self.assertEqual(entry["status"], "COMPLETE")
        self.assertEqual(entry["uncovered"], [])


class TieBreaks(unittest.TestCase):
    def test_fewer_crews_beats_less_waiting(self):
        # Same two legs covered either by one crew (waits 15) or by two crews
        # (waits 0). Rule 2 comes before rule 3, so the single crew wins.
        legs = [("L1", "A", "B", 0, 10), ("L2", "B", "C", 25, 35)]
        chosen = select(legs, {"ONE": ["L1", "L2"], "SOLO1": ["L1"], "SOLO2": ["L2"]})
        self.assertEqual(chosen, ("ONE",))

    def test_least_total_waiting_decides_when_crews_tie(self):
        # Both duties fly two legs with one crew; Q1 waits 15, Q2 waits 30.
        legs = [
            ("L1", "A", "B", 0, 10),
            ("L2", "B", "C", 25, 35),
            ("L3", "B", "C", 40, 50),
        ]
        chosen = select(legs, {"Q2": ["L1", "L3"], "Q1": ["L1", "L2"]})
        self.assertEqual(chosen, ("Q1",))

    def test_more_coverage_beats_fewer_crews(self):
        # Two crews covering three legs beat one crew covering two.
        legs = [
            ("L1", "A", "B", 0, 10),
            ("L2", "B", "C", 25, 35),
            ("L3", "X", "Y", 0, 10),
        ]
        chosen = select(legs, {"BIG": ["L1", "L2"], "SIDE": ["L3"]})
        self.assertEqual(chosen, ("BIG", "SIDE"))

    def test_remaining_tie_is_resolved_deterministically(self):
        legs = [("L1", "A", "B", 0, 10)]
        self.assertEqual(select(legs, {"B": ["L1"], "A": ["L1"]}), ("A",))


class ConstraintsOnThePlan(unittest.TestCase):
    def test_at_most_two_crews(self):
        legs = [("L1", "A", "B", 0, 10), ("L2", "C", "D", 0, 10), ("L3", "E", "F", 0, 10)]
        proposals = {"D1": ["L1"], "D2": ["L2"], "D3": ["L3"]}
        inst = make_instance(legs, proposals)
        entry = plan_all(inst)["plans"][0]
        self.assertEqual(len(entry["selected"]), 2)
        self.assertEqual(len(entry["uncovered"]), 1)
        self.assertEqual(entry["status"], "PARTIAL")

    def test_a_leg_is_flown_once_only(self):
        legs = [("L1", "A", "B", 0, 10), ("L2", "B", "C", 25, 35), ("L3", "C", "D", 50, 60)]
        # The first two duties share L2 and so cannot both be chosen.
        chosen = select(legs, {"X": ["L1", "L2"], "Y": ["L2", "L3"]})
        self.assertEqual(len(chosen), 1)

    def test_illegal_duties_are_never_chosen(self):
        legs = [("L1", "A", "B", 0, 10), ("L2", "B", "C", 20, 30)]  # gap of only 10
        self.assertEqual(select(legs, {"BAD": ["L1", "L2"]}), ())

    def test_leg_in_no_proposal_is_reported_uncovered(self):
        inst = make_instance(
            [("L1", "A", "B", 0, 10), ("L2", "C", "D", 0, 10)], {"D1": ["L1"]}
        )
        entry = plan_all(inst)["plans"][0]
        self.assertEqual(entry["selected"], ["D1"])
        self.assertEqual(entry["uncovered"], ["L2"])


class EmptyInputs(unittest.TestCase):
    def test_empty_timetable_is_complete(self):
        entry = plan_all(make_instance([], {}))["plans"][0]
        self.assertEqual(
            entry, {"snapshot": "base", "selected": [], "uncovered": [], "status": "COMPLETE"}
        )

    def test_legs_without_proposals_are_all_uncovered(self):
        inst = make_instance([("L1", "A", "B", 0, 10), ("L2", "B", "C", 30, 40)], {})
        entry = plan_all(inst)["plans"][0]
        self.assertEqual(entry["selected"], [])
        self.assertEqual(entry["uncovered"], ["L1", "L2"])
        self.assertEqual(entry["status"], "PARTIAL")

    def test_no_updates_gives_exactly_one_entry(self):
        inst = make_instance([("L1", "A", "B", 0, 10)], {"D": ["L1"]})
        self.assertEqual([p["snapshot"] for p in plan_all(inst)["plans"]], ["base"])


if __name__ == "__main__":
    unittest.main()
