"""Command line interface.

    python -m crewplan plan INPUT.json [--pretty]
    python -m crewplan validate INPUT.json PLAN.json

Exit codes: 0 success, 1 a plan failed validation, 2 bad input or usage.
"""

import argparse
import json
import os
import sys
from typing import Any, List

from .model import InputError, build_snapshots, parse_instance
from .solver import PlanningError, plan_all
from .validator import validate_plan

MAX_FILE_BYTES = 5 * 1024 * 1024  # refuse absurdly large input files


def _load_json(path: str) -> Any:
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            raise InputError("%s is larger than %d bytes" % (path, MAX_FILE_BYTES))
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except OSError as exc:
        raise InputError("cannot read %s: %s" % (path, exc.strerror or exc)) from exc
    except UnicodeDecodeError as exc:
        raise InputError("%s is not valid UTF-8 text: %s" % (path, exc)) from exc
    except RecursionError as exc:
        raise InputError("%s is too deeply nested to parse" % path) from exc
    except json.JSONDecodeError as exc:
        raise InputError("%s is not valid JSON: %s" % (path, exc)) from exc


def _unwrap_input(data: Any) -> Any:
    """Accept either a raw planner input or the wrapped own-example format."""
    if isinstance(data, dict) and isinstance(data.get("input"), dict) and "expected" in data:
        return data["input"]
    return data


def _cmd_plan(args: argparse.Namespace) -> int:
    instance = parse_instance(_unwrap_input(_load_json(args.input)))
    result = plan_all(instance)
    print(json.dumps(result, indent=2 if args.pretty else None))
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    instance = parse_instance(_unwrap_input(_load_json(args.input)))
    submitted = _load_json(args.plan)
    if not isinstance(submitted, dict):
        raise InputError("%s must be a JSON object with a 'plans' list" % args.plan)
    entries = submitted.get("plans")
    if not isinstance(entries, list):
        raise InputError("%s must be an object with a 'plans' list" % args.plan)
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise InputError("%s plans[%d] must be an object" % (args.plan, i))

    snapshots = build_snapshots(instance)
    problems: List[str] = []
    if len(entries) != len(snapshots):
        problems.append(
            "expected %d plan entries (base plus %d updates) but found %d"
            % (len(snapshots), len(snapshots) - 1, len(entries))
        )
    for snapshot, entry in zip(snapshots, entries):
        for message in validate_plan(snapshot, instance.proposals, entry):
            problems.append("[%s] %s" % (snapshot.name, message))

    if problems:
        for line in problems:
            print("INVALID: " + line)
        return 1
    print("VALID: %d plan entries accepted" % len(entries))
    return 0


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(prog="crewplan", description="Two-crew duty planner")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="plan the base timetable and every update")
    p_plan.add_argument("input", help="path to the input JSON file")
    p_plan.add_argument("--pretty", action="store_true", help="indent the JSON output")
    p_plan.set_defaults(func=_cmd_plan)

    p_val = sub.add_parser("validate", help="check a plan file against an input file")
    p_val.add_argument("input", help="path to the input JSON file")
    p_val.add_argument("plan", help="path to a JSON file shaped like the planner output")
    p_val.set_defaults(func=_cmd_validate)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except InputError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except PlanningError as exc:
        print("internal error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
