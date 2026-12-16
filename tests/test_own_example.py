"""Test for the changed-time example you describe in DECISIONS.md, question 2b.

This test is intentionally FAILING until you add your own example. Create the
file examples/own_example.json with this shape:

    {
      "input": { "legs": [...], "proposals": {...}, "updates": [ ONE update ] },
      "expected": { "before": ["<duty ids>"], "after": ["<duty ids>"] }
    }

"input" uses the same format as any planner input and must contain exactly one
update. "before" is the chosen duty IDs for the base timetable and "after" is
the chosen duty IDs once that one flight time has changed. They must be the
same duty IDs you give in DECISIONS.md. Order inside each list does not matter.
"""

import json
import os
import unittest

from crewplan import parse_instance, plan_all

from .helpers import REPO_ROOT

OWN_EXAMPLE = os.path.join(REPO_ROOT, "examples", "own_example.json")


class OwnChangedTimeExample(unittest.TestCase):
    def test_changing_one_flight_time_switches_the_chosen_duties(self):
        if not os.path.exists(OWN_EXAMPLE):
            self.fail(
                "examples/own_example.json is missing. Add your own example from "
                "DECISIONS.md 2b (format described at the top of this test file)."
            )
        with open(OWN_EXAMPLE, encoding="utf-8") as handle:
            data = json.load(handle)

        instance = parse_instance(data["input"])
        self.assertEqual(len(instance.updates), 1, "the example must change exactly one flight")

        before, after = plan_all(instance)["plans"]
        self.assertEqual(sorted(before["selected"]), sorted(data["expected"]["before"]))
        self.assertEqual(sorted(after["selected"]), sorted(data["expected"]["after"]))
        self.assertNotEqual(
            sorted(before["selected"]),
            sorted(after["selected"]),
            "the point of the example is that the chosen duties change",
        )


if __name__ == "__main__":
    unittest.main()
