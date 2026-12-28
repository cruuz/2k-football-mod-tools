"""12/28: a bubble screen is never an audible; the audibles are normal runs and normal passes (pb/v2/audible_plays.py)."""
import copy
import json
import lzma
import os
import struct
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from pb.v2 import audible_plays as audibles, hurry_b778 as hurry, rebuild_shipped, run_order  # noqa: E402
from pb.v2.toss_side import books  # noqa: E402

IMAGE = Path(os.environ.get("NFL2K5_RETAIL_IMAGE") or os.environ.get("NFL2K5_RETAIL_XISO") or "/nonexistent")
#: menus with fewer than three normal plays: a quarterback run or sneak stays, never a screen or a trick
SHORT = {("CIN", "I-Form Tight"): ["QB Keep"], ("MIA", "Gun Empty Trey"): ["QB Power"], ("MIN", "Gun Empty Trey"): ["QB Power"],
         ("SEA", "Gun Empty Trey"): ["QB Draw"]} | {(t, "Full House Sneak"): ["Tush Push", "QB Sneak"] for t in ("CLE", "DET", "OAK", "WAS")}


def shipped():
    return [json.loads(p.read_text(encoding="utf-8")) for p in books(ROOT / "data/playbooks")]


def bad_choices(doc):
    """[(formation or "No Huddle", play)] that are no normal run or pass, told from the play's own fields and name."""
    plays = {p["id"]: p for p in doc["plays"]}
    rows = [(f["custom_name"], pid) for f in doc["formations"] for pid in doc["menus"][f["id"]][:3]]
    rows += [("No Huddle", pid) for _f, pid in doc.get("no_huddle", [])]
    words = ("screen", "bubble", "reverse", "end around", "flea", "fake", "direct snap", "option", "kneel", "spike")
    return [(f, plays[p]["custom_name"]) for f, p in rows if plays[p]["play_type"] not in ("run", "pass", "pa_pass")
            or any(w in f"{plays[p]['custom_name']} {plays[p]['concept']}".lower() for w in words)]


class ShippedAudibles(unittest.TestCase):
    def test_every_audible_is_a_normal_run_or_pass(self):
        found, sets = {}, 0
        for doc in shipped():
            sets += len(doc["formations"])
            for form, play in bad_choices(doc):
                found.setdefault((doc["book"]["team"], form), []).append(play)
        self.assertEqual(sets, 1044)
        self.assertEqual(found, SHORT)

    def test_the_books_before_fail(self):
        before = [json.loads(text) for name, text in json.loads(lzma.decompress(rebuild_shipped.BEFORE.read_bytes())).items()
                  if name.endswith("_modern.2k5book")]
        self.assertEqual(len(before), 32)
        names = Counter(play for doc in before for _form, play in bad_choices(doc))
        self.assertGreater(sum(n for play, n in names.items() if "Bubble" in play), 50)
        self.assertGreater(sum(names.values()), 400)

    def test_every_set_has_a_pass_and_a_run_where_its_menu_has_one(self):
        for doc in shipped():
            plays = {p["id"]: p for p in doc["plays"]}
            for form in doc["formations"]:
                menu = doc["menus"][form["id"]]
                kinds = [audibles.kind(plays[p], form) for p in menu]
                for group in (audibles.RUNS, audibles.PASSES):
                    if set(kinds) & set(group):
                        with self.subTest(team=doc["book"]["team"], formation=form["custom_name"], group=group):
                            self.assertTrue(set(kinds[:3]) & set(group))

    def test_the_screens_stay_in_the_books(self):
        for doc in shipped():
            plays = {p["id"]: p for p in doc["plays"]}
            listed = {p for menu in doc["menus"].values() for p in menu}
            self.assertTrue(any("Bubble" in plays[p]["custom_name"] for p in listed), doc["book"]["team"])

    def test_nothing_is_left_to_do(self):
        for doc in shipped():
            catalog = json.loads((ROOT / f"pb/v2/catalogs/{doc['book']['team']}.json").read_text(encoding="utf-8"))
            same = copy.deepcopy(doc)
            self.assertEqual(audibles.fix_doc(doc), [])
            self.assertEqual(hurry.fix_no_huddle(doc, catalog), [])
            self.assertEqual(doc, same)

    @unittest.skipUnless(IMAGE.is_file(), "Retail image unavailable")
    def test_the_game_reads_these_plays(self):
        """Baltimore had bubble screens in both places: the compiled book, by link group and by the No Huddle table."""
        from mod_editor.core import nfl2k5_playbook_inspector as insp, nfl2k5_playbook_pack as packs
        from mod_editor.core.nfl2k5_complete_offense import compile_offense
        from nfl2k5_playbook_position_recode import BOOK_ENTRIES, OuterImage
        path = ROOT / "data/playbooks/softdrink_bal_modern.2k5book"
        doc, pack = json.loads(path.read_text(encoding="utf-8")), packs.load_pack(path)
        with OuterImage(IMAGE) as image:
            retail = image.read_entry(BOOK_ENTRIES["BAL"])
        raw = compile_offense(retail, pack, asset_id="nfl.play.resource:BAL").replacement
        self.assertEqual(len(raw), len(retail))
        book, names = insp.parse_playbook_resource(raw), {p["id"]: p["custom_name"] for p in doc["plays"]}
        plays, forms = {p.index: p.name for p in book.plays}, {f.name: f for f in book.formations}
        for form in doc["formations"]:
            links = {link.group: plays[link.play_index] for link in forms[form["custom_name"]].play_links if link.group < 3}
            self.assertEqual([links[g] for g in range(3)], [names[p] for p in doc["menus"][form["id"]][:3]], form["custom_name"])
        picks = []
        for n in range(5):
            fi, slot = raw[32 + 0x4C + 2 * n], raw[32 + 0x4D + 2 * n]
            word = struct.unpack_from("<H", raw, 32 + insp.FORMATION_AUX_BASE + fi * insp.FORMATION_AUX_SIZE + 2 * slot)[0]
            picks.append(plays[word & 0x1FF])
        self.assertEqual(picks, [names[p] for _f, p in doc["no_huddle"]])


class Choice(unittest.TestCase):
    FORM = dict(slot_positions=[[0, -457]] + [[0, 0]] * 10, position_codes=[0] * 11)

    def menu(self, *rows):
        plays = {f"p{i}": dict(custom_name=n, concept=c, play_type=t, assignments=[[]] * 11, play_flags=0x8000 if t != "pass" else 0)
                 for i, (n, c, t) in enumerate(rows)}
        return [plays[p]["custom_name"] for p in audibles.fix_menu(list(plays), plays, self.FORM)]

    def test_a_pass_for_a_screen_and_a_run_for_a_quarterback_run(self):
        self.assertEqual(self.menu(("Bubble Screen", "Bubble Screen", "pass"), ("QB Power", "QB Power", "keeper"), ("Dig", "Dig", "pass"),
                                   ("RB Toss", "HB Toss", "run"), ("Dive", "HB Dive", "run"), ("Post", "Post", "pass")),
                         ["Dive", "Post", "Dig", "RB Toss", "Bubble Screen", "QB Power"])

    def test_the_kind_of_run_the_set_lacks(self):
        self.assertEqual(self.menu(("Dive", "HB Dive", "run"), ("QB Draw", "QB Draw", "keeper"), ("Dig", "Dig", "pass"),
                                   ("Iso", "HB Iso", "run"), ("Outside Zone", "Outside Zone", "run"))[:3], ["Dive", "Outside Zone", "Dig"])

    def test_a_good_set_stays(self):
        rows = (("Crack Toss", "Crack Toss", "run"), ("Dig", "Dig", "pass"), ("Post", "Post", "pass"), ("Dive", "HB Dive", "run"))
        self.assertEqual(self.menu(*rows), [r[0] for r in rows])

    def test_never_a_screen_while_anything_else_is_left(self):
        self.assertEqual(self.menu(("FB Screen", "FB Screen", "pass"), ("Dig", "Dig", "pass"), ("Bubble Screen", "Bubble Screen", "pass"),
                                   ("QB Sneak", "QB Sneak", "sneak"), ("End Around", "End Around", "reverse")),
                         ["QB Sneak", "Dig", "End Around", "FB Screen", "Bubble Screen"])


if __name__ == "__main__":
    unittest.main()
