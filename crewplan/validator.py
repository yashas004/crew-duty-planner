"""Plan validator (section 1d of the brief).

The validator checks feasibility and reporting only. It does not check that
the plan is the best possible one, so a legal but weaker plan passes.
"""

from typing import Any, Dict, List, Mapping, Sequence

from .model import MAX_CREWS, Snapshot
from .rules import check_duty

COMPLETE = "COMPLETE"
PARTIAL = "PARTIAL"


class InvalidPlanError(Exception):
    """Raised by assert_valid_plan when a plan fails validation."""


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def validate_plan(
    snapshot: Snapshot,
    proposals: Mapping[str, Sequence[str]],
    plan: Any,
    max_crews: int = MAX_CREWS,
) -> List[str]:
    """Check one plan entry against the timetable it claims to describe.

    Returns a list of human-readable problems. An empty list means the plan
    is acceptable. Checks, in the order of the brief:
      1. snapshot label matches the timetable being checked,
      2. every selected duty ID exists and is listed at most once,
      3. no more duties than crews,
      4. no leg is flown by two selected duties,
      5. every selected duty is legal under this timetable,
      6. uncovered lists exactly the legs no selected duty flies, each once,
      7. status is COMPLETE exactly when nothing is uncovered.
    """
    if not isinstance(plan, dict):
        return ["plan entry must be an object"]

    errors: List[str] = []

    # Shape of the entry.
    expected_keys = {"snapshot", "selected", "uncovered", "status"}
    missing = expected_keys - set(plan)
    if missing:
        errors.append("missing field(s): %s" % ", ".join(sorted(missing)))
    selected = plan.get("selected")
    uncovered = plan.get("uncovered")
    if "selected" in plan and not _is_str_list(selected):
        errors.append("'selected' must be a list of duty ids")
        selected = None
    if "uncovered" in plan and not _is_str_list(uncovered):
        errors.append("'uncovered' must be a list of leg ids")
        uncovered = None

    # 1. Snapshot label.
    if "snapshot" in plan and plan["snapshot"] != snapshot.name:
        errors.append(
            "snapshot label is %r but this timetable is %r" % (plan["snapshot"], snapshot.name)
        )

    # 2 to 5 need a usable 'selected' list.
    covered = set()
    if selected is not None:
        seen = set()
        unique_known: List[str] = []
        for duty_id in selected:
            if duty_id in seen:
                errors.append("duty %r is selected more than once" % duty_id)
                continue
            seen.add(duty_id)
            if duty_id not in proposals:
                errors.append("unknown duty id %r" % duty_id)
                continue
            unique_known.append(duty_id)

        # 3. Crew limit (counts every listed entry, repeated or not).
        if len(selected) > max_crews:
            errors.append("%d duties selected but only %d crews" % (len(selected), max_crews))

        # 4. Overlaps, and 5. legality.
        owner: Dict[str, str] = {}
        for duty_id in unique_known:
            leg_ids = list(proposals[duty_id])
            for leg_id in leg_ids:
                if leg_id in owner:
                    errors.append(
                        "leg %s is flown by both %s and %s" % (leg_id, owner[leg_id], duty_id)
                    )
                else:
                    owner[leg_id] = duty_id
                covered.add(leg_id)

            if any(leg_id not in snapshot.legs for leg_id in leg_ids):
                errors.append("duty %s refers to a leg missing from the timetable" % duty_id)
                continue
            result = check_duty([snapshot.legs[leg_id] for leg_id in leg_ids])
            if not result.legal:
                errors.append("duty %s is not legal: %s" % (duty_id, result.reason))

    # 6. Uncovered list: exactly the legs not flown, each once.
    expected_uncovered = [leg_id for leg_id in snapshot.legs if leg_id not in covered]
    if uncovered is not None and selected is not None:
        counts: Dict[str, int] = {}
        for leg_id in uncovered:
            counts[leg_id] = counts.get(leg_id, 0) + 1
        for leg_id, n in counts.items():
            if n > 1:
                errors.append("leg %s appears %d times in 'uncovered'" % (leg_id, n))
            if leg_id not in snapshot.legs:
                errors.append("'uncovered' lists unknown leg %r" % leg_id)
            elif leg_id in covered:
                errors.append("leg %s is in 'uncovered' but is flown by a selected duty" % leg_id)
        for leg_id in expected_uncovered:
            if leg_id not in counts:
                errors.append("leg %s is not flown but missing from 'uncovered'" % leg_id)

    # 7. Status follows from the true coverage, not from the reported list.
    if selected is not None and "status" in plan:
        expected_status = COMPLETE if not expected_uncovered else PARTIAL
        if plan["status"] != expected_status:
            errors.append("status is %r but should be %s" % (plan["status"], expected_status))

    return errors


def assert_valid_plan(
    snapshot: Snapshot,
    proposals: Mapping[str, Sequence[str]],
    plan: Any,
    max_crews: int = MAX_CREWS,
) -> None:
    """Raise InvalidPlanError listing every problem, or return None if valid."""
    errors = validate_plan(snapshot, proposals, plan, max_crews)
    if errors:
        raise InvalidPlanError("; ".join(errors))
