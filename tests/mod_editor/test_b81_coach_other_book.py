"""b81-playbooks: a computer team whose book is not its own club's book calls plays the original way.

The 2026 CPU coaches carry a call list written for one exact book (entries are positions in that book). Used on another book
it names other plays, and an offense can end up with a defensive call and never line up (seen in the lab on 12/22, when a book
was exchanged behind the game's back). The kernel therefore ties the list to the book, the club and its coach. Everything here
runs the game's own setup (0xF7B30) and its own CPU selection (0x20B670) in an emulated processor; nothing is stubbed there."""
from __future__ import annotations

import json
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]
from mod_editor.core import nfl2k5_coach_ai as ai
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, retail_bytes

IMAGE = os.environ.get("NFL2K5_RETAIL_XISO")


@unittest.skipUnless(HAVE_UC and IMAGE and Path(IMAGE).is_file(), "needs unicorn and NFL2K5_RETAIL_XISO")
class AnotherBook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_cpu_money_downs as money_downs, nfl2k5_play_calling as calling
        from mod_editor.core import nfl2k5_playbook_pack as packs, nfl2k5_roster_records as rr, nfl2k5_xbe_space as space
        from nfl2k5_playbook_position_recode import OuterImage, BOOK_ENTRIES
        base = space.apply(retail_bytes(), money_downs.REQUESTS + ai.REQUESTS, scaleout=True)[0]
        cls.xbe = calling.apply(ai.apply(money_downs.apply(base, level="modern2")[0])[0])[0]
        cls.books, cls.coach = {}, {}
        with OuterImage(IMAGE) as archive:
            roster = rr.RosterDocument(archive.read_entry(5)[32:])
            for club in ("SEA", "PHI"):
                pack = packs.load_pack(ROOT / f"data/playbooks/softdrink_{club.lower()}_modern.2k5book")
                raw = packs.apply_pack_to_resource(archive.read_entry(BOOK_ENTRIES[club]), pack, xbe=retail_bytes()).replacement
                tagged, receipt = ai.build_profile(raw, json.loads((ROOT / f"data/vip/coaches/{club}.json").read_text()))
                at = roster.teams[receipt["book_index"]].coach_offset
                cls.books[club] = (raw, tagged, receipt)
                # the retail roster has the coaches of 2004: give the club the picture its 2026 coach has in the kernel's table
                coach = bytearray(roster.body[at:at + 0xA8])
                struct.pack_into("<H", coach, 0x40, receipt["automatic_profile"]["portrait"])
                cls.coach[club] = bytes(coach)

    def world(self, book, *, club="SEA", chosen="SEA", front=0, asset=None, picture=None):
        """``club`` with the resource ``book`` in its buffer, picked as the book of ``chosen``."""
        from tools.b77.vp2_native import AutoWorld
        w = AutoWorld(self.xbe)
        w.load(book)
        self.attach(w, club, chosen, front, asset, picture)
        return w

    def attach(self, w, club, chosen, front=0, asset=None, picture=None):
        info = dict(self.books[club][2]["automatic_profile"])
        info["book_index"] = self.books[chosen][2]["book_index"]        # which book the menu or the franchise chose
        if asset is not None:
            info["asset"] = asset
        coach = bytearray(self.coach[club])
        if picture is not None:
            struct.pack_into("<H", coach, 0x40, picture)
        w.install_roster(info, bytes(coach))
        w.put(0xB30A58 + 0x128, front)
        w.put(0xE5FF80, 4)
        w.put(0xE5FC20 + 0x30, 1)
        w.put(0xE5FC60 + 0x30, 0)
        w.call(0xF7B30)
        w.put(0xE60280, 0xE5FC60)
        w.put(0xE60284, 0xE5FC20)
        w.configure()

    def calls(self, w, count=12):
        """(draws from a coach's list, draws the original way) of ``count`` first and ten calls of this computer team; every call
        has to be an offensive play of the book it holds, linked to its formation."""
        from mod_editor.core import nfl2k5_play_scoring as s, nfl2k5_playbook_inspector as ip
        from tools.b77.vp1_verify import settings
        seen = {"list": 0, "stock": 0}
        stock = ai.SYMBOLS["offense_continue"]
        hook = w.m.hook_add(w.ucmod.UC_HOOK_CODE, lambda *_: seen.update(stock=seen["stock"] + 1), begin=stock, end=stock)
        w.configure(**{**settings(0), "seconds": 360})
        w.call(0x1B2D40, ecx=0xE5FC60)
        out = s.SOURCE + 0x19100
        for _ in range(count):
            before = w.visits["0x17f1d0"]
            w.call(0x20B670, ecx=0xE5FC60, edx=out)
            seen["list"] += w.visits["0x17f1d0"] - before
            _category, formation, play, _coverage = struct.unpack("<4I", w.m.mem_read(out, 16))
            fi, a = divmod(formation - s.BOOK - ip.FORMATION_BASE, ip.FORMATION_SIZE)
            pi, b = divmod(play - s.BOOK - ip.PLAY_BASE, ip.PLAY_SIZE)
            self.assertEqual((a, b), (0, 0))
            self.assertLess(w.get(formation + 4) >> 8 & 7, 4, "a defense called by the offense")
            links = struct.unpack("<36H", w.m.mem_read(s.BOOK + 0x245C + 0x50 * fi, 72))
            self.assertIn(pi, [v & 0x1FF for v in links])
        w.m.hook_del(hook)
        return seen["list"], seen["stock"]

    def test_the_clubs_own_book_uses_its_list(self):
        w = self.world(self.books["SEA"][1])
        self.assertNotEqual(w.get(0xBA04B4), 0)
        listed, stock = self.calls(w)
        self.assertGreaterEqual(listed, 12)
        self.assertEqual(stock, 0)

    def test_every_other_book_is_called_the_original_way(self):
        sea, phi = self.books["SEA"], self.books["PHI"]
        edited = bytearray(sea[1])
        edited[32 + 0x3400] ^= 1                                         # one play changed in an editor, the list still in the file
        cases = {
            "another club's book, with that club's list": dict(book=phi[1], chosen="PHI"),
            "the club's own book without a list (Studio book, saved book)": dict(book=sea[0]),
            "the club's book, changed after the list was written": dict(book=bytes(edited)),
            "a created or historic team with a club's book": dict(book=sea[1], front=1),
            "a team outside the 32 clubs": dict(book=sea[1], asset=60),
            "a club moved to another place by an edited roster": dict(book=sea[1], asset=phi[2]["automatic_profile"]["asset"]),
            "a new head coach": dict(book=sea[1], picture=1),
        }
        for name, case in cases.items():
            with self.subTest(name):
                w = self.world(**case)
                self.assertEqual((w.get(0xBA04B0), w.get(0xBA04B4)), (0, 0))
                if name.startswith("the club's book, changed"):
                    continue                                             # the changed byte is a play header: not a playable book
                listed, stock = self.calls(w)
                self.assertEqual(listed, 0)
                self.assertGreaterEqual(stock, 12)

    def test_a_book_changed_between_two_games(self):
        w = self.world(self.books["SEA"][1])
        self.assertNotEqual(w.get(0xBA04B4), 0)
        w.load(self.books["PHI"][1])
        self.attach(w, "SEA", "PHI")
        self.assertEqual(w.get(0xBA04B4), 0)
        self.assertEqual(self.calls(w)[0], 0)
        w.load(self.books["SEA"][1])                                     # and back: its own list again, freshly read
        self.attach(w, "SEA", "SEA")
        self.assertNotEqual(w.get(0xBA04B4), 0)
        self.assertGreaterEqual(self.calls(w)[0], 12)

    def test_the_release_check_sees_every_way_a_list_is_lost(self):
        from unittest.mock import patch
        from mod_editor.core import nfl2k5_coach_staff as staff, nfl2k5_playbook_pack as packs
        module = packs._outer_image()
        entries = {module.BOOK_ENTRIES[club]: self.books[club][1] for club in self.books}
        plain = self.books["SEA"][0]
        clubs = staff.clubs()
        pictures = {i: ai.default_table()[i]["portrait"] for i in range(32)}

        class Archive:
            def __init__(self, *_a, **_k): pass
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read_entry(self, index): return entries.get(index, plain)

        class Roster:
            teams = [type("T", (), {"coach_offset": 0x100 * i})() for i in range(32)]

        def check():
            Roster.body = b"".join(bytes(0x40) + struct.pack("<H", pictures[i]) + bytes(0xBE) for i in range(32))
            with patch.object(module, "OuterImage", Archive), patch.object(ai, "_final_roster", lambda _a: Roster), \
                    patch.object(ai, "_image_xbe", lambda _i: b""), patch.object(ai, "installed_table", lambda _x: ai.default_table()):
                return ai.call_lists("disc")
        names = {club: self.books[club][2]["automatic_profile"]["book_index"] for club in ("SEA", "PHI")}
        both = {clubs[i].team for i in names.values()}
        result = check()
        self.assertEqual(set(result["on"]), both)
        self.assertEqual(len(result["off"]), 30)                          # books without a list
        at, sea = module.BOOK_ENTRIES["SEA"], clubs[names["SEA"]].team
        changed = bytearray(entries[at])
        changed[32 + 0x200] ^= 1                                          # a formation spot, as a later step would write it
        entries[at] = bytes(changed)
        self.assertIn("exact compiled book", check()["off"][sea])
        entries[at] = self.books["SEA"][1]
        pictures[names["SEA"]] = 1
        self.assertIn("picture", check()["off"][sea])

    def test_a_book_of_ones_own_that_cannot_carry_a_list_goes_through(self):
        """The 2004 books stand for a user's own books here: too few calls of a kind for a 2026 call list."""
        from unittest.mock import patch
        from mod_editor.core import nfl2k5_coach_staff as staff
        table, bindings = ai.default_table(), []
        by_index = {r["book_index"]: r["team"] for r in ai.portrait_rows()}
        for i, c in enumerate(staff.clubs()):
            coach = json.loads((ROOT / f"data/vip/coaches/{by_index[i]}.json").read_text())["coach"]
            row = table[i]
            bindings.append(staff.Binding(c, by_index[i], row["name"], row["identity"], row["legacy_identity"], row["portrait"],
                                          row.get("alternate_portrait") or 0, c.book, coach))
        bindings[3:] = [None] * 29                                       # three clubs are enough (a compile takes half a minute)
        said = []
        with patch.object(staff, "profile_bindings", lambda *_a, **_k: (list(bindings), [])):
            prepared = ai.plan_profiles(IMAGE, progress=said.append)
        self.assertEqual(len(prepared), 32)
        own = [r for *_, r in prepared if "user_note" in r]
        self.assertGreater(len(own), 0)
        for row in own:
            self.assertRegex(row["user_note"], r"^Custom playbook for .+, original play calling\.$")
            self.assertIn(row["user_note"][:-1], said)
            self.assertIsNone(prepared.table[row["book_index"]]["name"])
        for _i, before, after, row in prepared:
            if row.get("status") == "native":
                self.assertEqual(after[-0x390:], bytes(0x390))


class LastCheckOfABuild(unittest.TestCase):
    """Only a step of ours that breaks a list stops a build; what somebody chose himself never does."""

    def run_check(self, off, photos=None, native=(), listed=None):
        from unittest.mock import patch
        from mod_editor.core import mod_build
        on = [t for t in ("A", "B", "C") if t not in off]
        receipt = {"steps": [{"step": "coach_ai_resources", "native_clubs": [{"team": t} for t in native],
                              "profiles": [{"team": t, "roster_portrait": p} for t, p in (listed or {}).items()]}], "result": {}}
        said = []
        lists = dict(on=on, off=off, photos=photos or {}, places={t: f"Place {t}" for t in "ABC"})
        with patch.object(mod_build.tt.coach_ai_patch, "call_lists", lambda _i: lists):
            mod_build._check_call_lists(Path("disc"), receipt, lambda m, *_a: said.append(m))
        return receipt, said

    def test_all_lists_on(self):
        receipt, said = self.run_check({})
        self.assertEqual((receipt["result"]["coach_ai_lists_on"], said), (3, []))

    def test_a_club_without_a_list_from_the_start_goes_through(self):
        receipt, said = self.run_check({"B": "no list"}, native=("B",))
        self.assertEqual((receipt["result"]["coach_ai_lists_on"], said), (2, []))

    def test_an_edited_coach_goes_through_with_one_line(self):
        receipt, said = self.run_check({"B": "picture"}, photos={"B": 9}, listed={"B": 9})
        self.assertEqual(said, ["Edited coach for Place B, original play calling."])
        self.assertEqual(receipt["user_notes"], said)

    def test_a_later_step_that_changes_the_picture_or_the_book_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "no longer fits: B: picture"):
            self.run_check({"B": "picture"}, photos={"B": 9}, listed={"B": 7})
        with self.assertRaisesRegex(ValueError, "no longer fits: B: book"):
            self.run_check({"B": "book"}, listed={"B": 7})


if __name__ == "__main__":
    unittest.main()
