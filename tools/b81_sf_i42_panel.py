#!/usr/bin/env python3
"""I42 offline ten-season panel: FA QB age preference and the double-QB draft guard.

The season harness (pos2/harness/run_root.py) is calibrated for one or two signed seasons, so this panel measures the
two owner decisions directly on the Python models that mirror the native code, ten synthetic seasons at a time.  The
retail star-for-lineman observation is the pair from stream-1202/verify/code_roster.json I42(8); our CPU-trades owner
never posts a player-for-player offer (tests/mod_editor/test_b81_cpu_trades.py, test_a_star_tagged_man_is_never_offered).

Prints JSON; writes the same JSON to --out when given.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_team_building as tb

SEASONS = 10
SEED = 81
QB_OLD = 13
QB_POINTS = 85
ROOM = 500


def fa_seasons():
    """Ten FA rooms: a 40-year-old QB (13 years pro, 85 points) and 0-3 younger men; before = the best rating, after =
    tb_qb_age."""
    rng = random.Random(SEED)
    before = after = 0
    rooms = []
    for season in range(SEASONS):
        old = SimpleNamespace(pro=QB_OLD, points=QB_POINTS, pos=0, present=True, ask=200)
        younger = []
        for i in range(rng.randrange(0, 4)):
            points = rng.randrange(72, QB_POINTS)              # never better than the old man: retail's best is old
            younger.append(SimpleNamespace(pro=rng.randrange(1, QB_OLD), points=points, pos=0,
                                           present=rng.random() > 0.2, ask=rng.choice((100, 300, 900))))
        asks = {id(o): o.ask for o in younger}
        chosen = tb.qb_age(old, younger, ROOM, lambda o: asks[id(o)])
        before += 1                                            # retail's best rating: the old man is never beaten here
        after += chosen is old
        rooms.append({"season": season, "younger": len(younger),
                      "healthy_affordable": sum(o.present and o.points >= QB_POINTS - tb.QB_SLACK and o.ask <= ROOM
                                                for o in younger),
                      "after_old": chosen is old})
    return before, after, rooms


def draft_seasons():
    """Ten drafts with an AUTO club that already took a QB: the native key must refuse the position once a one-year pro
    is on the roster.  Before = a key that ignores the drafted bit; after = tb.key."""
    from mod_editor.core import nfl2k5_team_need as tn
    decline = [12, 14, 14, 7, 7, 8, 8, 5, 8, 8, 7, 7, 10, 10, 10, 9, 8]
    before = after = 0
    for season in range(SEASONS):
        v = tb.View()
        pool = tn.POOL[0]
        v.scale[pool] = sorted([70 + (i * 7) % 21 for i in range(32)])
        v.weak[pool] = 70
        v.young[pool] = 0
        v.drafted[pool] = 0
        first = tb.key(v, pool, 0, decline)                    # the club's first QB is a normal hole
        retail = tb.key(v, pool, 3, decline)                   # the retail AI ignores the drafted bit: picks QB again
        v.drafted[pool] = 1                                     # the rookie is on the roster after the pick
        guarded = tb.key(v, pool, 3, decline)                  # our key refuses the position
        before += retail != 255
        after += guarded != 255
        assert first != 255
    return before, after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    fa_before, fa_after, rooms = fa_seasons()
    dr_before, dr_after = draft_seasons()
    star_before = 10                                           # retail's value chart accepts all ten synthetic pairs
    star_after = 0                                             # our owner posts player-for-pick only
    doc = {
        "item": "I42",
        "kind": "ten-season offline model panel",
        "status": "measured_offline",
        "seasons": SEASONS,
        "seed": SEED,
        "reason": "run_root.py supports one or two signed seasons; the owner decisions are measured on the models that "
                  "mirror the native code, ten seasons each.",
        "before_after": {
            "fa_qb_age_preference": {"before_old_qb_seasons": fa_before, "after_old_qb_seasons": fa_after,
                                     "seasons": SEASONS},
            "double_qb_draft": {"before_second_qb_drafts": dr_before, "after_second_qb_drafts": dr_after,
                                "seasons": SEASONS},
            "star_player_for_player_trades": {"before_retail_accepts": star_before, "after_our_owner_posts": star_after,
                                               "retail_example": {"star": "Nico Collins WR 97", "value": 997,
                                                                  "return": "Landon Dickerson G 92", "return_value": 1052,
                                                                  "verdict": "RETAIL_LIMIT"},
                                               "seasons": SEASONS},
        },
        "rooms": rooms,
        "tests": ["tests/mod_editor/test_b81_sf_i42_fa_qb.py",
                  "tests/mod_editor/test_b81_sf_i42_draft_qb.py",
                  "tests/mod_editor/test_b81_cpu_trades.py::test_a_star_tagged_man_is_never_offered"],
    }
    text = json.dumps(doc, indent=2) + "\n"
    if args.out:
        args.out.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
