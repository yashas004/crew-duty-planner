# Decisions

## 2a. What I chose to cover and what I left out

I focused on making the planner correct, easy to verify, and safe to run on untrusted input.

- Covered: strict input validation, legality rules (station continuity, 15-minute minimum connection, 90-minute maximum duty span), deterministic plan selection with the required tie-break order, cumulative replanning per update, and a standalone validator that checks feasibility and reporting.
- Covered: a command line that always returns clean one-line errors for bad input (exit code 2), a machine-readable JSON output format, and a small test suite including a random cross-check against an independent reference solver.
- Left out: optimization beyond exhaustive search over the legal duty subsets. The brief limits the problem size (at most 10 legs, 12 duties, 2 crews), so exhaustive search is simple and guarantees the documented selection order.
- Left out: modifying duty proposals (reordering or shortening). The planner only evaluates duties exactly as listed, which matches the assignment and keeps behaviour predictable.
- Left out: persistence, scheduling UI, or airline-specific rules not stated in the brief (crew bases, rest rules, aircraft constraints).

## 2b. A concrete changed-time example

This example is in `examples/own_example.json`.

Input (one leg per line: id, origin, destination, depart, arrive):
- L1, AMS, BRU, 0, 20
- L2, BRU, AMS, 35, 55
- L3, AMS, CDG, 70, 90
- L4, RTM, LGW, 10, 40

Duties (duty id and ordered leg ids):
- D1: L1, L2, L3
- D2: L1, L2
- D4: L4

The one update:
- delay-L3: leg L3 changes to depart 70, arrive 95

Chosen duties before the update:
- D1, D4 (covers all 4 legs)

Chosen duties after the update:
- D2, D4 (covers L1, L2, L4; L3 is uncovered)

Why the plan changes: before the update, duty D1 is legal (connections L1-L2 and L2-L3 are both 15 minutes, and the span from L1 depart 0 to L3 arrive 90 is exactly 90 minutes). After delay-L3, D1 becomes illegal because its span becomes 95 minutes (0 to 95), which exceeds the 90-minute limit. The planner then selects D2 and D4, which are the best legal combination under the same selection rules: they cover 3 legs (the most possible), use 2 crews, and leave only L3 uncovered. The status becomes PARTIAL.

## 2c. How I know the result is correct and which tests matter most

I relied on executable checks rather than manual inspection.

- The planner validates every plan it returns with the standalone validator (`crewplan.validator.validate_plan`) before emitting it. If a plan is invalid, planning fails instead of returning a bad result.
- Unit tests cover the rule boundaries, selection tie-breaks, replanning, validator rejections, and CLI/input error handling. The full suite passes.
- `scripts/check_submission.py` is a readiness check that confirms required files exist, DECISIONS.md mentions 2a/2b/2c, the example matches its expected IDs, referenced tests exist, and the unit suite passes.

The three tests that matter most:

1. `test_matches_the_expected_output_in_the_brief` in `tests/test_replanning.py` (and the same file's accumulation cases such as `test_each_update_builds_on_the_previous_ones`). It proves the planner follows the worked example exactly and that updates are cumulative, which is the core replanning behaviour.
2. `test_gap_of_exactly_15_is_legal` and `test_gap_of_14_is_illegal` in `tests/test_rules.py` (boundary cases for 15-minute connections and the 90-minute span, including `test_span_of_exactly_90_is_legal`). It proves legality is enforced at the exact edges stated in the brief, including single-leg duties and station mismatches.
3. `test_duty_that_is_illegal_in_the_current_timetable` in `tests/test_validator.py` (and related rejection cases such as `test_two_duties_sharing_a_leg` and `test_complete_status_with_uncovered_legs`). It proves bad plans are rejected for the right reasons, so a "legal looking" but incorrect output cannot pass as valid.

I also consider `tests/test_random_crosscheck.py` important as a safety net: it compares 400 random small instances against an independent reference solver, which helps catch selection/tie-break regressions that hand-picked cases might miss.
