# Two-crew duty planner

Chooses which supplied duties two crews should fly, replans after each timetable
change, and validates every plan it produces. Written for the Polaris Aviation
backend assignment ("Plan a day with two crews").

Python 3.9 or newer, standard library only. Verified on Python 3.9.6 on macOS.
There is nothing to install for runtime use.

## Run the planner

From the repository root:

```
python -m crewplan plan examples/example_input.json
```

This prints the plan for the base timetable followed by one plan per update, in
input order. Add `--pretty` for indented output:

```
python -m crewplan plan examples/example_input.json --pretty
```

For the supplied example the output is:

```
{"plans": [{"snapshot": "base", "selected": ["P1", "P4"], "uncovered": [], "status": "COMPLETE"},
           {"snapshot": "delay-L3", "selected": ["P2", "P4"], "uncovered": ["L3"], "status": "PARTIAL"}]}
```

## Run the validator on its own

The validator can be applied to any plan file, not only the planner's own output:

```
python -m crewplan plan examples/example_input.json > plan.json
python -m crewplan validate examples/example_input.json plan.json
```

It prints `VALID` and exits 0, or prints one `INVALID` line per problem and exits 1.
It checks the snapshot label, duty IDs, crew limit, overlapping legs, duty
legality against that snapshot's timetable, the uncovered list and the status.
It checks feasibility and reporting only, so a legal plan passes even if a better
one exists.

From Python, the same checks are available as a function:

```python
from crewplan import parse_instance, build_snapshots, validate_plan

instance = parse_instance(data)                 # data is the decoded input JSON
snapshots = build_snapshots(instance)           # base, then one per update
errors = validate_plan(snapshots[0], instance.proposals, plan_entry)
# errors is an empty list when the plan is acceptable
```

The planner calls this validator on every result before returning it, and
raises `PlanningError` if its own output ever fails.

## Run the tests

```
python -m unittest discover -s tests -t . -v
```

The suite uses `unittest` only and finishes in about a second. A random
cross-check uses a fixed seed, so results are reproducible.

| File | What it covers |
| --- | --- |
| `tests/test_rules.py` | Exact boundaries: 15 minute connection, 90 minute span (including a single leg), station match, listed order |
| `tests/test_selection.py` | A case where taking the longest duty first loses coverage, the three tie-break rules in priority order, the two-crew limit, empty inputs |
| `tests/test_replanning.py` | The brief's worked example, a duty that becomes illegal after an update, changes accumulating across several updates |
| `tests/test_validator.py` | Acceptance of legal plans (including weaker ones), one rejection test per check, and that the planner is wired to the validator |
| `tests/test_input_and_cli.py` | Input validation and the command line, including clean errors for bad files |
| `tests/test_random_crosscheck.py` | 400 random instances compared with an independent reference solver |
| `tests/test_own_example.py` | The changed-time example from `DECISIONS.md` (data in `examples/own_example.json`) |
| `tests/test_check_submission.py` | The submission readiness checker (`scripts/check_submission.py`) using temporary directories |

## Submission readiness check

Run the readiness checker from the repository root:

```
python3 scripts/check_submission.py
```

It prints one PASS or FAIL line per check and exits 1 if any check fails. It does not write files and does not fix anything.

## Layout

```
crewplan/
  model.py       data classes, constants, strict input parsing, snapshot building
  rules.py       duty legality (connection gap, span, station match)
  solver.py      plan selection and replanning
  validator.py   standalone plan validator
  __main__.py    command line interface
tests/           unit tests
examples/        example input and the own changed-time example
scripts/         submission readiness checker
DECISIONS.md     design decisions and the 2b example explanation
```

## Input and output format

Input is the JSON format from the brief: `legs` (id, origin, destination,
depart, arrive in minutes), `proposals` (duty ID to an ordered list of 1 to 3 leg
IDs) and `updates` (name, leg, depart, arrive). Updates are cumulative. A missing
top-level key is treated as empty.

Output is `{"plans": [...]}` with one entry per snapshot: `snapshot`, `selected`
(sorted duty IDs), `uncovered` (leg IDs in input order) and `status`
(`COMPLETE` or `PARTIAL`).

## Behaviour worth knowing

- Duties are used exactly as listed. A duty is never reordered or shortened.
- A gap of exactly 15 minutes and a span of exactly 90 minutes are legal.
- Selection compares, in order: most legs covered, fewest crews, least total
  waiting between consecutive legs. If plans still tie, the one whose sorted duty
  IDs come first alphabetically is returned, so the output is deterministic.
- Each snapshot is planned from its own timetable. Nothing is carried over from
  the previous plan.
- Bad input (invalid JSON, unknown leg IDs, duplicate IDs, departure not before
  arrival, non-integer times) stops with a one-line error and exit code 2. The
  program also refuses input files over 5 MB and inputs far larger than the
  brief allows. It never executes anything from the input.

Exit codes: 0 success, 1 a plan failed validation, 2 bad input or usage.
