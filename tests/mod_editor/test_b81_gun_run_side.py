"""b81-playbooks: a shotgun back never crosses the quarterback on an inside handoff or a draw, in any of the 32 books, and
the inside zone's back runs at his blocking (pb/v2/gun_run_side.py)."""
import json
import unittest
from collections import Counter
from pathlib import Path

from mod_editor.core import nfl2k5_offense_concepts as oc
from mod_editor.core import nfl2k5_offense_modern as om
from pb.v2 import gun_counters
from pb.v2 import gun_run_side as side

ROOT = Path(__file__).resolve().parents[2]
TEAMS = {Path(r["pack"]).name: r["team"]
         for r in json.loads((ROOT / "pb/v2/manifest.json").read_text(encoding="utf-8"))["teams"]}


class ShippedBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {TEAMS[p.name]: json.loads(p.read_text(encoding="utf-8")) for p in side.books(ROOT / "data/playbooks")}

    def test_no_inside_handoff_or_draw_crosses(self):
        self.assertEqual(len(self.docs), 32)
        self.assertEqual({t: side.crossings(d) for t, d in self.docs.items() if side.crossings(d)}, {})
        self.assertEqual(side.EXCEPTIONS, frozenset())

    def crossing_places(self, doc):
        """[(form, play, carrier, side of the hole)] of every shotgun inside handoff or draw that crosses, the counters too."""
        plays, out = {p["id"]: p for p in doc["plays"]}, []
        for form in doc["formations"]:
            for pid in doc["menus"].get(form["id"], []):
                hit = side.inside_run(side.context(form), plays[pid]["assignments"])
                if hit and hit[1] != hit[2]:
                    out.append((form, plays[pid], hit[0], hit[1]))
        return out

    def test_only_the_named_plain_counters_cross(self):
        places, used = 0, {}
        for team, doc in self.docs.items():
            for form, play, carrier, hole_side in self.crossing_places(doc):
                where = (team, form["custom_name"], play["custom_name"])
                self.assertIn(play["concept"], ("HB Counter", "Counter GT"), where)
                self.assertEqual(next(n for n in play["assignments"][0] if n[0] == 0x13)[1][1], gun_counters.PLAIN, where)
                take = next(n for n in play["assignments"][carrier] if n[0] == 0x16)
                self.assertEqual(take[1][2], gun_counters.NEAR if hole_side > 0 else 9 - gun_counters.NEAR, where)
                places += 1
                used.setdefault(team, set()).add(play["custom_name"])
        self.assertEqual(places, 107)
        self.assertEqual({t: set(names) for t, names in side.PLAIN_COUNTERS.items()}, used)      # no name on the list without need

    def test_a_run_that_crosses_by_mistake_is_found(self):
        """An inside run turned to the far side, and a counter no one named: both show, in a club with named counters."""
        for concept in ("Inside Zone", "HB Dive", "HB Draw", "Counter"):
            team = next(t for t, d in self.docs.items() if t in side.PLAIN_COUNTERS and self.own_side_run(d, concept))
            doc = json.loads(json.dumps(self.docs[team]))
            self.assertEqual(side.crossings(doc), {})
            form, play, carrier = self.own_side_run(doc, concept)
            if concept == "Counter":
                play["custom_name"] = "Counter Nobody Named"
            else:
                take = next(n for n in play["assignments"][carrier] if n[0] == 0x16)
                take[1][2] = 9 - take[1][2]
            self.assertIn(form["id"], side.crossings(doc).get(play["id"], []), (team, concept))

    def own_side_run(self, doc, concept):
        """(form, play, carrier) of a shotgun run of the concept to the back's own side; of a named counter for "Counter"."""
        if concept == "Counter":
            return next(((f, p, c) for f, p, c, _side in self.crossing_places(doc)), None)
        plays = {p["id"]: p for p in doc["plays"]}
        for form in doc["formations"]:
            for pid in doc["menus"].get(form["id"], []):
                hit = plays[pid]["concept"] == concept and side.inside_run(side.context(form), plays[pid]["assignments"])
                if hit and hit[1] == hit[2]:
                    return form, plays[pid], hit[0]
        return None

    def test_every_book_has_shotgun_backs_on_both_sides(self):
        # the game also mirrors a called play by itself (97 to 58 for one play in the lab), so no club runs to one side only
        for team, doc in self.docs.items():
            sides = Counter()
            for form in doc["formations"]:
                ctx, carriers = side.context(form), [s for s, c in enumerate(form["position_codes"]) if c & 31 == 10]
                if form["slot_positions"][0][1] < -450 and carriers:
                    sides[oc.toss_own_side(ctx, carriers[0])] += 1
            self.assertLessEqual({1, -1}, set(sides), team)

    def test_inside_zone_runs_at_the_play_side_guard(self):
        for team, doc in self.docs.items():
            for play in doc["plays"]:
                if side.is_inside_zone(play):
                    path = side.path_node(play)
                    self.assertEqual((path[1][0], path[1][-1]), (2, 1), (team, play["custom_name"]))

    def test_the_catalog_says_what_the_book_says(self):
        for team, doc in self.docs.items():
            cat = json.loads((ROOT / f"pb/v2/catalogs/{team}.json").read_text(encoding="utf-8"))
            rows = {r["play"]: r for r in cat["plays"]}
            forms = {f["id"]: f["custom_name"] for f in doc["formations"]}
            names = {p["id"]: p["custom_name"] for p in doc["plays"]}
            for play in doc["plays"]:
                if play["concept"] in om.RUN_SCHEMES and side.lane(play) is not None and play["id"] in rows:
                    row = rows[play["id"]]
                    self.assertEqual((row["name"], row["lane"]), (play["custom_name"], side.lane(play)), (team, play["id"]))
            menus = {r["formation"]: Counter(r["menu"]) for r in cat["formations"]}
            for fid, menu in doc["menus"].items():
                if forms[fid] in menus:
                    self.assertEqual(menus[forms[fid]], Counter(names[p] for p in menu), (team, forms[fid]))


class Generator(unittest.TestCase):
    #: Gun Doubles as shipped: the back 2.5 yards to one side of the quarterback
    SPOTS = [[0, -482], [302, 0], [-302, 0], [0, 0], [155, 0], [-155, 0], [457, 0], [1463, -137], [-823, -137], [-1554, 0],
             [-229, -482]]
    CODES = [0, 5, 37, 6, 7, 39, 8, 41, 73, 9, 10]

    def test_the_generator_refuses_the_far_side(self):
        for x in (-229, 229):
            ctx = oc.FormationContext.build([(float(a), float(b)) for a, b in (*self.SPOTS[:10], (x, -482))], self.CODES)
            own = 1 if x > 0 else -1
            for scheme in ("Inside Zone", "HB Dive", "HB Draw"):
                om.run_design(ctx, scheme, direction=own, codes=self.CODES)
                with self.assertRaises(oc.ConceptUnavailable):
                    om.run_design(ctx, scheme, direction=-own, codes=self.CODES)
                om.run_design(ctx, scheme, direction=-own, codes=self.CODES, own_side_only=False)

    def test_counters_may_cross(self):
        ctx = oc.FormationContext.build([(float(a), float(b)) for a, b in self.SPOTS], self.CODES)
        for direction in (1, -1):
            om.run_design(ctx, "HB Counter", direction=direction, codes=self.CODES)


if __name__ == "__main__":
    unittest.main()
