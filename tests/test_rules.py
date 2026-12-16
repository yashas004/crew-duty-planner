"""Duty legality: exact boundaries and the other rules in section 1a."""

import unittest

from crewplan import check_duty

from .helpers import leg_objects, make_instance


def two_leg_duty(gap, second_duration=20):
    """L1 runs 0 to 20 at A to B. L2 starts `gap` minutes later at B."""
    inst = make_instance(
        [
            ("L1", "A", "B", 0, 20),
            ("L2", "B", "C", 20 + gap, 20 + gap + second_duration),
        ],
        {"D": ["L1", "L2"]},
    )
    return check_duty(leg_objects(inst, "L1", "L2"))


class ConnectionGapBoundary(unittest.TestCase):
    def test_gap_of_exactly_15_is_legal(self):
        self.assertTrue(two_leg_duty(15).legal)

    def test_gap_of_14_is_illegal(self):
        result = two_leg_duty(14)
        self.assertFalse(result.legal)
        self.assertIn("14", result.reason)

    def test_gap_of_zero_is_illegal(self):
        self.assertFalse(two_leg_duty(0).legal)


class SpanBoundary(unittest.TestCase):
    def test_span_of_exactly_90_is_legal(self):
        # 0 -> 20, wait 15, 35 -> 90 : first departure 0, final arrival 90.
        self.assertTrue(two_leg_duty(15, second_duration=55).legal)

    def test_span_of_91_is_illegal_even_though_the_gap_is_fine(self):
        result = two_leg_duty(15, second_duration=56)
        self.assertFalse(result.legal)
        self.assertIn("91", result.reason)

    def test_single_leg_of_exactly_90_is_legal(self):
        inst = make_instance([("L1", "A", "B", 10, 100)], {"D": ["L1"]})
        self.assertTrue(check_duty(leg_objects(inst, "L1")).legal)

    def test_single_leg_of_91_is_illegal(self):
        inst = make_instance([("L1", "A", "B", 10, 101)], {"D": ["L1"]})
        self.assertFalse(check_duty(leg_objects(inst, "L1")).legal)


class OtherRules(unittest.TestCase):
    def test_legs_must_meet_at_the_same_station(self):
        inst = make_instance(
            [("L1", "A", "B", 0, 20), ("L2", "C", "D", 40, 60)], {"D": ["L1", "L2"]}
        )
        result = check_duty(leg_objects(inst, "L1", "L2"))
        self.assertFalse(result.legal)
        self.assertIn("starts at C", result.reason)

    def test_order_is_used_exactly_as_listed(self):
        # L1 then L2 is fine, but the duty lists L2 first, so the gap is negative.
        inst = make_instance(
            [("L1", "A", "B", 0, 20), ("L2", "B", "A", 40, 60)], {"D": ["L2", "L1"]}
        )
        self.assertFalse(check_duty(leg_objects(inst, "L2", "L1")).legal)

    def test_three_legs_report_total_waiting_time(self):
        inst = make_instance(
            [
                ("L1", "A", "B", 0, 10),
                ("L2", "B", "C", 25, 35),   # waits 15
                ("L3", "C", "D", 55, 65),   # waits 20
            ],
            {"D": ["L1", "L2", "L3"]},
        )
        result = check_duty(leg_objects(inst, "L1", "L2", "L3"))
        self.assertTrue(result.legal)
        self.assertEqual(result.wait, 35)

    def test_single_leg_duty_has_no_waiting(self):
        inst = make_instance([("L1", "A", "B", 0, 20)], {"D": ["L1"]})
        self.assertEqual(check_duty(leg_objects(inst, "L1")).wait, 0)


if __name__ == "__main__":
    unittest.main()
