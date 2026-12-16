"""Small builders so each test can state its timetable in a few lines."""

import os

from crewplan import build_snapshots, parse_instance

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE_PATH = os.path.join(REPO_ROOT, "examples", "example_input.json")


def make_instance(legs, proposals, updates=()):
    """legs: (id, origin, destination, depart, arrive); updates: (name, leg, depart, arrive)."""
    return parse_instance(
        {
            "legs": [
                {"id": i, "origin": o, "destination": d, "depart": dep, "arrive": arr}
                for (i, o, d, dep, arr) in legs
            ],
            "proposals": {k: list(v) for k, v in proposals.items()},
            "updates": [
                {"name": n, "leg": leg, "depart": dep, "arrive": arr}
                for (n, leg, dep, arr) in updates
            ],
        }
    )


def base_snapshot(instance):
    return build_snapshots(instance)[0]


def leg_objects(instance, *leg_ids):
    by_id = {leg.id: leg for leg in instance.legs}
    return [by_id[x] for x in leg_ids]
