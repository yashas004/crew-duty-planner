"""Duty legality rules (section 1a of the brief)."""

from dataclasses import dataclass
from typing import Sequence

from .model import MAX_DUTY_LEGS, MAX_DUTY_SPAN, MIN_CONNECTION, Leg


@dataclass(frozen=True)
class DutyCheck:
    legal: bool
    wait: int      # total minutes waiting between consecutive legs (0 if illegal)
    reason: str    # empty when legal


def check_duty(legs: Sequence[Leg]) -> DutyCheck:
    """Decide whether this exact ordered sequence of legs is a legal duty.

    The order is used exactly as supplied. A duty is legal when:
      * it has one to three legs,
      * every consecutive pair meets at one station with a gap of at least
        MIN_CONNECTION minutes (a gap of exactly 15 is allowed),
      * the time from the first departure to the final arrival, waits
        included, is at most MAX_DUTY_SPAN minutes (exactly 90 is allowed).
        This also applies to a duty with a single leg.
    """
    if not 1 <= len(legs) <= MAX_DUTY_LEGS:
        return DutyCheck(False, 0, "a duty must have 1 to %d legs" % MAX_DUTY_LEGS)

    wait = 0
    for prev, nxt in zip(legs, legs[1:]):
        if prev.destination != nxt.origin:
            return DutyCheck(
                False,
                0,
                "%s ends at %s but %s starts at %s" % (prev.id, prev.destination, nxt.id, nxt.origin),
            )
        gap = nxt.depart - prev.arrive
        if gap < MIN_CONNECTION:
            return DutyCheck(
                False,
                0,
                "only %d minutes between %s and %s (need at least %d)"
                % (gap, prev.id, nxt.id, MIN_CONNECTION),
            )
        wait += gap

    span = legs[-1].arrive - legs[0].depart
    if span > MAX_DUTY_SPAN:
        return DutyCheck(False, 0, "duty spans %d minutes (limit %d)" % (span, MAX_DUTY_SPAN))

    return DutyCheck(True, wait, "")
