"""Cross-check the planner against a deliberately simple reference solver.

The reference below shares no code with crewplan. It re-implements the duty
rules and the scoring straight from the brief, then tries every set of at most
two duties. The comparison is on the score (legs covered, crews, waiting), not
on duty IDs, because the brief accepts any plan among equally good ones.
A fixed seed keeps the run reproducible.
"""

import random
import unittest
from itertools import combinations

from crewplan import build_snapshots, choose_plan, parse_instance, plan_all, validate_plan


def reference_wait_or_none(legs):
    """Return total waiting minutes if the duty is legal, otherwise None."""
    wait = 0
    for a, b in zip(legs, legs[1:]):
        if a["destination"] != b["origin"]:
            return None
        gap = b["depart"] - a["arrive"]
        if gap < 15:
            return None
        wait += gap
    if legs[-1]["arrive"] - legs[0]["depart"] > 90:
        return None
    return wait


def reference_best_score(legs_by_id, proposals):
    legal = {}
    for duty_id, ids in proposals.items():
        wait = reference_wait_or_none([legs_by_id[i] for i in ids])
        if wait is not None:
            legal[duty_id] = (set(ids), wait)

    best = (0, 0, 0)  # (negated legs covered, crews, waiting)
    for k in (1, 2):
        for combo in combinations(legal, k):
            sets = [legal[d][0] for d in combo]
            union = set().union(*sets)
            if sum(len(s) for s in sets) != len(union):
                continue  # a leg is shared
            score = (-len(union), k, sum(legal[d][1] for d in combo))
            if score < best:
                best = score
    return best


def random_instance(rng):
    stations = "ABC"
    n_legs = rng.randint(0, 8)
    legs = []
    for i in range(n_legs):
        depart = rng.randrange(0, 120, 5)
        legs.append(
            {
                "id": "L%d" % (i + 1),
                "origin": rng.choice(stations),
                "destination": rng.choice(stations),
                "depart": depart,
                "arrive": depart + rng.randrange(5, 60, 5),
            }
        )
    proposals = {}
    if legs:
        for j in range(rng.randint(0, 12)):
            ids = rng.sample([leg["id"] for leg in legs], rng.randint(1, min(3, len(legs))))
            proposals["P%d" % (j + 1)] = ids
    updates = []
    for u in range(rng.randint(0, 3)):
        if not legs:
            break
        leg = rng.choice(legs)
        depart = rng.randrange(0, 120, 5)
        updates.append(
            {
                "name": "u%d" % (u + 1),
                "leg": leg["id"],
                "depart": depart,
                "arrive": depart + rng.randrange(5, 60, 5),
            }
        )
    return {"legs": legs, "proposals": proposals, "updates": updates}


class RandomCrossCheck(unittest.TestCase):
    def test_planner_matches_the_reference_on_random_inputs(self):
        rng = random.Random(20261216)
        checked = 0
        non_trivial = 0
        for _ in range(400):
            instance = parse_instance(random_instance(rng))
            for snapshot in build_snapshots(instance):
                legs_by_id = {
                    leg_id: {
                        "origin": leg.origin,
                        "destination": leg.destination,
                        "depart": leg.depart,
                        "arrive": leg.arrive,
                    }
                    for leg_id, leg in snapshot.legs.items()
                }
                chosen = choose_plan(snapshot, instance.proposals)

                sets = [set(instance.proposals[d]) for d in chosen]
                covered = set().union(*sets) if sets else set()
                wait = sum(
                    reference_wait_or_none([legs_by_id[i] for i in instance.proposals[d]])
                    for d in chosen
                )
                self.assertEqual(
                    (-len(covered), len(chosen), wait),
                    reference_best_score(legs_by_id, instance.proposals),
                )
                checked += 1
                non_trivial += bool(chosen)
            # The full pipeline output must also pass the independent validator.
            result = plan_all(instance)
            for snapshot, entry in zip(build_snapshots(instance), result["plans"]):
                self.assertEqual(validate_plan(snapshot, instance.proposals, entry), [])
        self.assertGreater(checked, 400)
        self.assertGreater(non_trivial, 100)  # make sure the generator is not all empty plans


if __name__ == "__main__":
    unittest.main()
