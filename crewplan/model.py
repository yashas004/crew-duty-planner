"""Data model, constants and input parsing for the crew planner."""

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Tuple

# Business rules from the brief.
BASE_SNAPSHOT = "base"
MIN_CONNECTION = 15   # minutes between an arrival and the next departure
MAX_DUTY_SPAN = 90    # minutes from first departure to final arrival
MAX_CREWS = 2
MAX_DUTY_LEGS = 3

# Defensive limits. The brief promises at most 10 legs, 12 duties and 5
# updates, so these are far above real inputs. They only exist so that an
# oversized or hostile file fails fast instead of exhausting time or memory.
HARD_MAX_LEGS = 1000
HARD_MAX_DUTIES = 2000
HARD_MAX_UPDATES = 1000
# Minutes are within a single day in the brief. This cap rejects absurd or
# hostile values (including huge integers) while leaving real inputs room.
HARD_MAX_MINUTE = 24 * 60 * 10


class InputError(ValueError):
    """The input file does not match the documented format."""


@dataclass(frozen=True)
class Leg:
    id: str
    origin: str
    destination: str
    depart: int
    arrive: int


@dataclass(frozen=True)
class Update:
    name: str
    leg: str
    depart: int
    arrive: int


@dataclass(frozen=True)
class Snapshot:
    """The timetable at one point in time, with the label used in the output."""

    name: str
    legs: Mapping[str, Leg]  # insertion order is the input order


@dataclass(frozen=True)
class Instance:
    legs: Tuple[Leg, ...]
    proposals: Dict[str, Tuple[str, ...]]
    updates: Tuple[Update, ...]


def _require_int(value: Any, where: str) -> int:
    # bool is a subclass of int in Python, so exclude it explicitly.
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError("%s must be an integer" % where)
    if abs(value) > HARD_MAX_MINUTE:
        raise InputError("%s is outside the supported range" % where)
    return value


def _require_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or value == "":
        raise InputError("%s must be a non-empty string" % where)
    return value


def _check_times(depart: int, arrive: int, where: str) -> None:
    if depart < 0 or arrive < 0:
        raise InputError("%s: times must not be negative" % where)
    if depart >= arrive:
        raise InputError("%s: depart must be before arrive" % where)


def parse_instance(data: Any) -> Instance:
    """Validate raw decoded JSON and turn it into an Instance.

    Missing top-level keys are treated as empty, because the brief allows the
    legs list, the proposals map and the updates list to be empty.
    """
    if not isinstance(data, dict):
        raise InputError("top level of the input must be a JSON object")

    raw_legs = data.get("legs", [])
    raw_proposals = data.get("proposals", {})
    raw_updates = data.get("updates", [])

    if not isinstance(raw_legs, list):
        raise InputError("'legs' must be a list")
    if not isinstance(raw_proposals, dict):
        raise InputError("'proposals' must be an object")
    if not isinstance(raw_updates, list):
        raise InputError("'updates' must be a list")
    if len(raw_legs) > HARD_MAX_LEGS:
        raise InputError("too many legs (limit %d)" % HARD_MAX_LEGS)
    if len(raw_proposals) > HARD_MAX_DUTIES:
        raise InputError("too many proposals (limit %d)" % HARD_MAX_DUTIES)
    if len(raw_updates) > HARD_MAX_UPDATES:
        raise InputError("too many updates (limit %d)" % HARD_MAX_UPDATES)

    legs: List[Leg] = []
    seen_legs = set()
    for i, raw in enumerate(raw_legs):
        where = "legs[%d]" % i
        if not isinstance(raw, dict):
            raise InputError("%s must be an object" % where)
        leg_id = _require_str(raw.get("id"), where + ".id")
        if leg_id in seen_legs:
            raise InputError("duplicate leg id %r" % leg_id)
        seen_legs.add(leg_id)
        depart = _require_int(raw.get("depart"), where + ".depart")
        arrive = _require_int(raw.get("arrive"), where + ".arrive")
        _check_times(depart, arrive, where)
        legs.append(
            Leg(
                id=leg_id,
                origin=_require_str(raw.get("origin"), where + ".origin"),
                destination=_require_str(raw.get("destination"), where + ".destination"),
                depart=depart,
                arrive=arrive,
            )
        )

    proposals: Dict[str, Tuple[str, ...]] = {}
    for duty_id, raw_ids in raw_proposals.items():
        where = "proposals[%r]" % duty_id
        if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= MAX_DUTY_LEGS:
            raise InputError("%s must be a list of 1 to %d leg ids" % (where, MAX_DUTY_LEGS))
        ids = tuple(_require_str(x, where + " entry") for x in raw_ids)
        if len(set(ids)) != len(ids):
            raise InputError("%s lists a leg more than once" % where)
        for leg_id in ids:
            if leg_id not in seen_legs:
                raise InputError("%s refers to unknown leg %r" % (where, leg_id))
        proposals[duty_id] = ids

    updates: List[Update] = []
    seen_names = {BASE_SNAPSHOT}
    for i, raw in enumerate(raw_updates):
        where = "updates[%d]" % i
        if not isinstance(raw, dict):
            raise InputError("%s must be an object" % where)
        name = _require_str(raw.get("name"), where + ".name")
        if name in seen_names:
            raise InputError("update name %r is not unique (or equals 'base')" % name)
        seen_names.add(name)
        leg_id = _require_str(raw.get("leg"), where + ".leg")
        if leg_id not in seen_legs:
            raise InputError("%s refers to unknown leg %r" % (where, leg_id))
        depart = _require_int(raw.get("depart"), where + ".depart")
        arrive = _require_int(raw.get("arrive"), where + ".arrive")
        _check_times(depart, arrive, where)
        updates.append(Update(name=name, leg=leg_id, depart=depart, arrive=arrive))

    return Instance(legs=tuple(legs), proposals=proposals, updates=tuple(updates))


def build_snapshots(instance: Instance) -> List[Snapshot]:
    """Return the base timetable followed by one cumulative snapshot per update."""
    current: Dict[str, Leg] = {leg.id: leg for leg in instance.legs}
    snapshots = [Snapshot(BASE_SNAPSHOT, dict(current))]
    for upd in instance.updates:
        old = current[upd.leg]
        current[upd.leg] = Leg(old.id, old.origin, old.destination, upd.depart, upd.arrive)
        snapshots.append(Snapshot(upd.name, dict(current)))
    return snapshots
