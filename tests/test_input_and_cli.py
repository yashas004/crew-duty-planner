"""Input checking and the command line interface."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from crewplan import InputError, parse_instance

from .helpers import EXAMPLE_PATH, REPO_ROOT


def good_data():
    return {
        "legs": [
            {"id": "L1", "origin": "A", "destination": "B", "depart": 0, "arrive": 20},
            {"id": "L2", "origin": "B", "destination": "C", "depart": 35, "arrive": 55},
        ],
        "proposals": {"P1": ["L1", "L2"]},
        "updates": [{"name": "u1", "leg": "L2", "depart": 40, "arrive": 60}],
    }


class InputChecking(unittest.TestCase):
    def assert_input_error(self, data):
        with self.assertRaises(InputError):
            parse_instance(data)

    def test_good_input_is_accepted(self):
        inst = parse_instance(good_data())
        self.assertEqual(len(inst.legs), 2)
        self.assertEqual(inst.proposals["P1"], ("L1", "L2"))

    def test_legs_proposals_and_updates_may_all_be_empty(self):
        inst = parse_instance({"legs": [], "proposals": {}, "updates": []})
        self.assertEqual((inst.legs, inst.proposals, inst.updates), ((), {}, ()))

    def test_top_level_must_be_an_object(self):
        self.assert_input_error([])

    def test_duplicate_leg_id(self):
        data = good_data()
        data["legs"][1]["id"] = "L1"
        self.assert_input_error(data)

    def test_proposal_with_unknown_leg(self):
        data = good_data()
        data["proposals"]["P1"] = ["L1", "L9"]
        self.assert_input_error(data)

    def test_proposal_with_repeated_leg(self):
        data = good_data()
        data["proposals"]["P1"] = ["L1", "L1"]
        self.assert_input_error(data)

    def test_proposal_with_four_legs(self):
        data = good_data()
        data["proposals"]["P1"] = ["L1", "L2", "L1", "L2"]
        self.assert_input_error(data)

    def test_update_named_base(self):
        data = good_data()
        data["updates"][0]["name"] = "base"
        self.assert_input_error(data)

    def test_duplicate_update_name(self):
        data = good_data()
        data["updates"].append(dict(data["updates"][0]))
        self.assert_input_error(data)

    def test_update_for_unknown_leg(self):
        data = good_data()
        data["updates"][0]["leg"] = "L9"
        self.assert_input_error(data)

    def test_departure_must_be_before_arrival(self):
        data = good_data()
        data["legs"][0]["arrive"] = 0
        self.assert_input_error(data)

    def test_times_must_be_integers_not_booleans_or_strings(self):
        for bad in (True, "10", 10.5, None):
            data = good_data()
            data["legs"][0]["depart"] = bad
            self.assert_input_error(data)


class CommandLine(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "crewplan", *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def write_temp(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    def test_plan_prints_the_expected_json(self):
        proc = self.run_cli("plan", EXAMPLE_PATH)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        plans = json.loads(proc.stdout)["plans"]
        self.assertEqual([p["snapshot"] for p in plans], ["base", "delay-L3"])
        self.assertEqual(plans[0]["selected"], ["P1", "P4"])
        self.assertEqual(plans[1]["uncovered"], ["L3"])

    def test_validate_accepts_the_planner_output(self):
        output = self.write_temp(self.run_cli("plan", EXAMPLE_PATH).stdout)
        proc = self.run_cli("validate", EXAMPLE_PATH, output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("VALID", proc.stdout)

    def test_validate_rejects_a_tampered_plan(self):
        plans = json.loads(self.run_cli("plan", EXAMPLE_PATH).stdout)
        plans["plans"][1]["selected"] = ["P1", "P4"]   # P1 is illegal after the delay
        proc = self.run_cli("validate", EXAMPLE_PATH, self.write_temp(json.dumps(plans)))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("INVALID", proc.stdout)

    def test_validate_rejects_a_missing_snapshot_entry(self):
        plans = json.loads(self.run_cli("plan", EXAMPLE_PATH).stdout)
        plans["plans"].pop()
        proc = self.run_cli("validate", EXAMPLE_PATH, self.write_temp(json.dumps(plans)))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("expected 2 plan entries", proc.stdout)

    def test_missing_file_is_a_clean_error(self):
        proc = self.run_cli("plan", os.path.join(REPO_ROOT, "does-not-exist.json"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_malformed_json_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp("{not json"))
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)

    def test_structurally_wrong_input_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp(json.dumps({"legs": "nope"})))
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)

    def test_invalid_utf8_is_a_clean_error(self):
        path = tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False)
        path.write(b'{"legs": "\xff"}\xff')
        path.close()
        self.addCleanup(os.remove, path.name)
        proc = self.run_cli("plan", path.name)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_deeply_nested_json_is_a_clean_error(self):
        deep = "[" * 100000 + "1" + "]" * 100000
        proc = self.run_cli("plan", self.write_temp(deep))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_empty_file_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp(""))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_directory_instead_of_file_is_a_clean_error(self):
        d = tempfile.mkdtemp()
        self.addCleanup(os.rmdir, d)
        proc = self.run_cli("plan", d)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_top_level_number_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp("123"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_top_level_string_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp('"hello"'))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_top_level_null_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp("null"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_huge_integer_is_a_clean_error(self):
        data = {"legs": [{"id": "L1", "origin": "A", "destination": "B", "depart": 0, "arrive": 10**100}], "proposals": {}, "updates": []}
        proc = self.run_cli("plan", self.write_temp(json.dumps(data)))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_nan_token_is_a_clean_error(self):
        # NaN is not valid JSON, but Python's decoder may accept it; either way no traceback.
        proc = self.run_cli("plan", self.write_temp('{"legs":[{"id":"L1","origin":"A","destination":"B","depart":0,"arrive":NaN}]}'))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_infinity_token_is_a_clean_error(self):
        proc = self.run_cli("plan", self.write_temp('{"legs":[{"id":"L1","origin":"A","destination":"B","depart":0,"arrive":Infinity}]}'))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_binary_file_is_a_clean_error(self):
        path = tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False)
        path.write(b"\x00\x01\x02\x03\x04")
        path.close()
        self.addCleanup(os.remove, path.name)
        proc = self.run_cli("plan", path.name)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_validate_rejects_plan_that_is_not_an_object(self):
        proc = self.run_cli("validate", EXAMPLE_PATH, self.write_temp("123"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_validate_rejects_plans_not_a_list(self):
        proc = self.run_cli("validate", EXAMPLE_PATH, self.write_temp(json.dumps({"plans": "nope"})))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_validate_rejects_plan_entries_not_objects(self):
        proc = self.run_cli("validate", EXAMPLE_PATH, self.write_temp(json.dumps({"plans": [1, 2]})))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
