"""Readiness checker for the crew planner submission.

This script only reports PASS/FAIL checks. It never writes content and never
fixes anything.

Usage:
    python3 scripts/check_submission.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


REQUIRED_FILES = [
    "README.md",
    "DECISIONS.md",
    "examples/example_input.json",
    "examples/own_example.json",
]


def _load_tests(repo: Path) -> set[str]:
    """Return test method names found under tests/ by scanning Python files."""
    names: set[str] = set()
    tests_dir = repo / "tests"
    if not tests_dir.is_dir():
        return names
    for path in tests_dir.rglob("*.py"):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("def test_"):
                name = line[len("def "):].split("(", 1)[0].strip()
                if name:
                    names.add(name)
    return names


def _has_tracked_junk(repo: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=str(repo),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    bad = []
    for line in result.stdout.splitlines():
        name = line.strip()
        if not name:
            continue
        base = os.path.basename(name)
        if base == ".DS_Store" or base.endswith(".pyc") or "/__pycache__/" in ("/" + name) or name.startswith("__pycache__/"):
            bad.append(name)
    return bad


def run_checks(repo: Path) -> list[tuple[bool, str]]:
    checks: list[tuple[bool, str]] = []

    for rel in REQUIRED_FILES:
        exists = (repo / rel).is_file()
        checks.append((exists, f"required file exists: {rel}"))

    decisions_path = repo / "DECISIONS.md"
    decisions_text = ""
    if decisions_path.is_file():
        decisions_text = decisions_path.read_text(encoding="utf-8")
        checks.append((bool(decisions_text.strip()), "DECISIONS.md is non-empty"))
        for marker in ["2a", "2b", "2c"]:
            checks.append((marker in decisions_text, f"DECISIONS.md mentions {marker}"))
    else:
        checks.append((False, "DECISIONS.md is non-empty"))
        for marker in ["2a", "2b", "2c"]:
            checks.append((False, f"DECISIONS.md mentions {marker}"))

    own_path = repo / "examples" / "own_example.json"
    own_ok = False
    own_data = None
    if own_path.is_file():
        try:
            own_data = json.loads(own_path.read_text(encoding="utf-8"))
            own_ok = (
                isinstance(own_data, dict)
                and "input" in own_data
                and "expected" in own_data
                and isinstance(own_data["expected"], dict)
                and isinstance(own_data["expected"].get("before"), list)
                and isinstance(own_data["expected"].get("after"), list)
            )
        except Exception:
            own_ok = False
    checks.append((own_ok, "own_example.json is valid JSON with input/expected.before/expected.after"))

    if own_ok and own_data is not None:
        expected_ids = list(own_data["expected"].get("before", [])) + list(own_data["expected"].get("after", []))
        missing = [d for d in expected_ids if not isinstance(d, str) or d not in decisions_text]
        checks.append((len(expected_ids) > 0 and len(missing) == 0, "every duty ID in own_example expected appears in DECISIONS.md"))
    else:
        checks.append((False, "every duty ID in own_example expected appears in DECISIONS.md"))

    referenced = []
    for token in decisions_text.replace("`", " ").replace("(", " ").replace(")", " ").replace(",", " ").split():
        token = token.strip().strip(".:")
        if token.startswith("test_"):
            referenced.append(token)
    known_tests = _load_tests(repo)
    missing_tests = [name for name in referenced if name not in known_tests]
    checks.append((len(referenced) > 0, "DECISIONS.md references at least one test name"))
    checks.append((len(missing_tests) == 0, "every test name written in DECISIONS.md exists in tests"))
    if missing_tests:
        checks.append((False, f"missing referenced tests: {', '.join(sorted(set(missing_tests)))}"))

    if (repo / ".git").exists():
        bad = _has_tracked_junk(repo)
        checks.append((len(bad) == 0, "no tracked __pycache__ or .DS_Store files"))
        if bad:
            checks.append((False, f"tracked junk: {', '.join(bad[:5])}"))
    else:
        checks.append((True, "no tracked __pycache__ or .DS_Store files (not a git repo)"))

    try:
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
            cwd=str(repo),
            capture_output=True,
            text=True,
        )
        passed = result.returncode == 0
        detail = "\n".join((result.stdout + "\n" + result.stderr).strip().splitlines()[-10:])
    except OSError:
        # Fallback for constrained environments where subprocess spawning fails.
        import io
        import unittest as _unittest

        loader = _unittest.TestLoader()
        suite = loader.discover(str(repo / "tests"), top_level_dir=str(repo))
        buf = io.StringIO()
        runner = _unittest.TextTestRunner(stream=buf, verbosity=0)
        run_result = runner.run(suite)
        passed = run_result.wasSuccessful()
        detail = "\n".join(buf.getvalue().strip().splitlines()[-10:])
    checks.append((passed, "unit test suite passes"))
    if not passed and detail:
        checks.append((False, f"unit test failure details:\n{detail}"))

    return checks


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) == 1:
        repo = Path(argv[0]).resolve()
    elif len(argv) > 1:
        print("Usage: python3 scripts/check_submission.py [repo]", file=sys.stderr)
        return 2
    else:
        repo = Path(__file__).resolve().parent.parent

    checks = run_checks(repo)
    ok = True
    for passed, message in checks:
        status = "PASS" if passed else "FAIL"
        print(f"{status}: {message}")
        if not passed:
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
