"""Tests for scripts/check_submission.py."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "check_submission.py"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import check_submission  # noqa: E402


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_minimal_repo(root: Path, *, decisions: str = None, own=None) -> None:
    import shutil

    for name in ["crewplan", "scripts", "README.md", ".gitignore", "pyproject.toml"]:
        src = REPO_ROOT / name
        dst = root / name
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        else:
            shutil.copy2(src, dst)

    (root / "examples").mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "examples" / "example_input.json", root / "examples" / "example_input.json")
    own_data = own
    if own_data is None:
        own_data = json.loads((REPO_ROOT / "examples" / "own_example.json").read_text(encoding="utf-8"))
    write(root / "examples" / "own_example.json", json.dumps(own_data))

    (root / "tests").mkdir(parents=True, exist_ok=True)
    write(root / "tests" / "__init__.py", "")
    write(
        root / "tests" / "test_smoke.py",
        "import unittest\n\nclass Smoke(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n",
    )

    if decisions is None:
        decisions = """# Decisions

## 2a
Covered the required planner behaviour.

## 2b
Uses duty IDs D1, D2, D4.

## 2c
The key test is test_ok.
"""
    write(root / "DECISIONS.md", decisions)


class CheckSubmissionScript(unittest.TestCase):
    def test_passes_on_a_clean_repo_copy(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_minimal_repo(root)
            checks = check_submission.run_checks(root)
            failed = [msg for ok, msg in checks if not ok]
            self.assertEqual(failed, [])

    def test_fails_when_required_file_missing(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_minimal_repo(root)
            (root / "DECISIONS.md").unlink()
            checks = check_submission.run_checks(root)
            self.assertIn((False, "required file exists: DECISIONS.md"), checks)

    def test_fails_when_decisions_missing_markers(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_minimal_repo(root, decisions="only 2a here")
            checks = check_submission.run_checks(root)
            messages = [msg for ok, msg in checks if not ok]
            self.assertIn("DECISIONS.md mentions 2b", messages)
            self.assertIn("DECISIONS.md mentions 2c", messages)

    def test_fails_when_own_example_has_bad_shape(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_minimal_repo(root, own={"input": {}, "expected": {"before": "nope"}})
            checks = check_submission.run_checks(root)
            messages = [msg for ok, msg in checks if not ok]
            self.assertIn("own_example.json is valid JSON with input/expected.before/expected.after", messages)

    def test_fails_when_referenced_test_name_missing(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad = (REPO_ROOT / "DECISIONS.md").read_text(encoding="utf-8") + "\nMentions test_does_not_exist_anywhere.\n"
            make_minimal_repo(root, decisions=bad)
            checks = check_submission.run_checks(root)
            messages = [msg for ok, msg in checks if not ok]
            self.assertIn("every test name written in DECISIONS.md exists in tests", messages)

    def test_fails_when_tracked_junk_exists(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_minimal_repo(root)
            subprocess.run(["git", "init"], cwd=td, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=td, capture_output=True, check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=td, capture_output=True, check=True)
            # Ensure the junk file is tracked even though .gitignore ignores it.
            (root / "__pycache__").mkdir()
            (root / "__pycache__" / "junk.pyc").write_bytes(b"x")
            subprocess.run(["git", "add", "-A", "-f"], cwd=td, capture_output=True, check=True)

            checks = check_submission.run_checks(root)
            failed = [(ok, msg) for ok, msg in checks if (not ok and "tracked __pycache__" in msg)]
            self.assertTrue(failed, checks)


if __name__ == "__main__":
    unittest.main()
