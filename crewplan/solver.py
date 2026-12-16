"""Plan selection (1b) and replanning (1c)."""

from dataclasses import dataclass
from itertools import combinations
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from .model import MAX_CREWS, Instance, Snapshot, build_snapshots
from .rules import check_duty
from .validator import COMPLETE, PARTIAL, assert_valid_plan


class PlanningError(Exception):
    """The planner produced a result that its own validator rejects (a bug)."""


@dataclass(frozen=True)
class Candidate:
    """A duty that is legal under the current timetable."""

    duty_id: str
    mask: int   # bit i is set when the duty flies the i-th leg of the snapshot
    legs: int   # number of legs flown
    wait: int   # total waiting minutes between its consecutive legs


def legal_candidates(snapshot: Snapshot, proposals: Mapping[str, Sequence[str]]) -> List[Candidate]:
    """Keep only the duties that are legal now, sorted by duty ID.

    A duty that was legal in an earlier snapshot is simply dropped here if a
    time change has made it illegal. Nothing is carried over between
    snapshots, so replanning always starts from the current timetable.
    """
    bit = {leg_id: 1 << i for i, leg_id in enumerate(snapshot.legs)}
    out: List[Candidate] = []
    for duty_id in sorted(proposals):
        leg_ids = proposals[duty_id]
        result = check_duty([snapshot.legs[leg_id] for leg_id in leg_ids])
        if not result.legal:
            continue
        mask = 0
        for leg_id in leg_ids:
            mask |= bit[leg_id]
        out.append(Candidate(duty_id, mask, len(leg_ids), result.wait))
    return out


def choose_plan(
    snapshot: Snapshot,
    proposals: Mapping[str, Sequence[str]],
    max_crews: int = MAX_CREWS,
) -> Tuple[str, ...]:
    """Return the IDs of the best set of duties for this timetable.

    Exhaustive search. Every subset of the legal duties with at most
    max_crews members and no shared leg is scored, and the best score wins.
    The score is compared as a tuple, so the brief's three rules apply in
    priority order:
      1. most legs covered (so the first element is the negated count),
      2. fewest crews,
      3. least total waiting time.
    The sorted duty IDs are the last element, which makes the answer
    deterministic when the brief says any remaining tie is acceptable.
    """
    candidates = legal_candidates(snapshot, proposals)

    best_key: Tuple[Any, ...] = (0, 0, 0, ())  # the empty plan
    best_ids: Tuple[str, ...] = ()

    for size in range(1, max_crews + 1):
        for combo in combinations(candidates, size):
            used = 0
            disjoint = True
            for cand in combo:
                if used & cand.mask:
                    disjoint = False
                    break
                used |= cand.mask
            if not disjoint:
                continue
            ids = tuple(c.duty_id for c in combo)  # already in sorted order
            key = (-sum(c.legs for c in combo), len(combo), sum(c.wait for c in combo), ids)
            if key < best_key:
                best_key, best_ids = key, ids
    return best_ids


def describe_plan(
    snapshot: Snapshot, proposals: Mapping[str, Sequence[str]], selected: Sequence[str]
) -> Dict[str, Any]:
    """Build one output entry: selected duties, uncovered legs and status."""
    covered = {leg_id for duty_id in selected for leg_id in proposals[duty_id]}
    uncovered = [leg_id for leg_id in snapshot.legs if leg_id not in covered]
    return {
        "snapshot": snapshot.name,
        "selected": list(selected),
        "uncovered": uncovered,
        "status": COMPLETE if not uncovered else PARTIAL,
    }


def plan_all(instance: Instance) -> Dict[str, Any]:
    """Plan the base timetable, then each update in order (changes accumulate).

    Every entry is run through the validator before it is returned.
    """
    plans = []
    for snapshot in build_snapshots(instance):
        selected = choose_plan(snapshot, instance.proposals)
        entry = describe_plan(snapshot, instance.proposals, selected)
        try:
            assert_valid_plan(snapshot, instance.proposals, entry)
        except Exception as exc:  # the planner must never emit an invalid plan
            raise PlanningError("snapshot %r failed validation: %s" % (snapshot.name, exc)) from exc
        plans.append(entry)
    return {"plans": plans}
