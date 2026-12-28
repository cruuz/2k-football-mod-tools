"""b81: the built-in award history reaches the men the dated roster refresh signs (Myles Garrett had no award on the card).

The honors step runs with the other history owners, before the refresh, and passed over the later men without a word. A
second pass after the refresh adds what is missing. The first class uses a small made-up roster; the second makes the
release roster with the build's own steps in order and draws the card's honors page with the game's own code."""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import json
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import build_steps, mod_build  # noqa: E402
from mod_editor.core import nfl2k5_honors as honors  # noqa: E402
from mod_editor.core import nfl2k5_honors_history as hh  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as records  # noqa: E402
from tests.mod_editor import test_nfl2k5_honors as page  # noqa: E402  (as a module: its tests are not run twice)
from tests.mod_editor.test_b779_ch2_champions_seed import FakeOuterImage, install  # noqa: E402
from tests.mod_editor.test_nfl2k5_honors_history import body_with, doc  # noqa: E402

EDITS = Path(os.environ.get("NFL2K5_B81_ROSTER_EDITS", "") or "missing")
RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", "") or "missing")


def man(index, first, last, born, *won):
    return {"pool": "primary", "index": index, "first": first, "last": last, "birth_date": born,
            "honors": [{"season": season, "honor": honor, "source": "src"} for season, honor in won]}


@contextlib.contextmanager
def disc(data, console_memory=128, strict=False, refresh=True, **changes):
    """(plan, run) with the disc archive, the roster document and the award list replaced by small ones."""
    plan = mod_build.apply_preset(mod_build.BuildPlan("source.iso", "target.iso"), "softdrink_experimental")
    plan = mod_build.replace(plan, roster_edits="edits.json", console_memory=console_memory, **changes)
    edits = {"free_agent_capacity": {"records": 612}, **({"roster_refresh": {}} if refresh else {})}

    def run():
        receipt = {"steps": [], "result": {}}
        mod_build._apply_honors_after_refresh(plan, "disc.iso", receipt, lambda *_a: None)
        return receipt
    with mock.patch.object(records, "_outer_image", lambda: FakeOuterImage), \
            mock.patch.object(records, "read_edits", lambda _path: edits), \
            mock.patch.object(hh, "load", lambda *_a: copy.deepcopy(data)), \
            mock.patch.dict(os.environ, {build_steps.STRICT_ENV: "1" if strict else ""}):
        yield run


class SecondPassTests(unittest.TestCase):
    def setUp(self):
        FakeOuterImage.archives.clear()
        FakeOuterImage.layouts.clear()
        self.early = man(0, "Pat", "Star", "1995-09-17", (2018, "mvp"), (2022, "mvp"))
        self.later = man(1, "Late", "Comer", "1995-12-29", (2023, "dpoy"), (2023, "pro_bowl"))
        body = body_with([dict(first="Pat", last="Star", birth=dt.date(1995, 9, 17), count=9, stream=None),
                          dict(first="Late", last="Comer", birth=dt.date(1995, 12, 29), count=10, stream=None)])
        self.first_pass, _ = hh.apply_body(body, doc([self.early]))
        install("disc.iso", self.first_pass)

    @staticmethod
    def disc_bytes():
        return bytes(FakeOuterImage.archives["disc.iso"])

    def test_it_adds_the_later_men_and_three_runs_give_the_same_bytes(self):
        with disc(doc([self.early, self.later]), strict=True) as run:
            step = run()["steps"][0]
            once = self.disc_bytes()
            run()
            again = run()["steps"][0]
        self.assertEqual((step["step"], step["status"], step["added"], step["already_present"]),
                         ("honors_after_refresh", "applied", 2, 2))
        self.assertEqual((again["status"], again["added"], again["already_present"]), ("unchanged", 0, 4))
        self.assertEqual(self.disc_bytes(), once)
        rows = {(r["last"], r["season"], r["honor"]) for r in hh.read_body(once[-records.BODY_SIZE:], 2026)}
        self.assertEqual(rows, {("Star", 2018, "mvp"), ("Star", 2022, "mvp"), ("Comer", 2023, "dpoy"), ("Comer", 2023, "pro_bowl")})

    def test_a_disc_without_later_men_and_every_other_choice_stay_byte_for_byte(self):
        before = self.disc_bytes()
        with disc(doc([self.early])) as run:
            self.assertEqual(run()["steps"][0]["status"], "unchanged")
        for changes in (dict(honors_history=""), dict(honors_history="mine.csv"), dict(season_2026=False), dict(refresh=False)):
            with self.subTest(changes), disc(doc([self.early, self.later]), **changes) as run:
                self.assertEqual(run(), {"steps": [], "result": {}})
        self.assertEqual(self.disc_bytes(), before)

    def test_the_lite_and_basic_editions_have_no_award_history(self):
        self.assertEqual(mod_build.PRESETS["softdrink_basic"]["honors_history"], "")

    def test_a_listed_man_without_a_place_is_named_and_stops_a_release_build(self):
        gone = man(7, "Not", "Here", "1990-01-01", (2020, "pro_bowl"))
        early_bird = man(1, "Late", "Comer", "1995-12-29", (2010, "pro_bowl"))     # before his first season
        with disc(doc([self.early, gone, early_bird])) as run:
            receipt = run()
        step = receipt["steps"][0]
        self.assertEqual(step["not_on_the_roster"], ["Not Here"])
        self.assertEqual(step["no_season"], ["Late Comer, pro_bowl 2010"])
        self.assertEqual(receipt["user_notes"], step["user_notes"])
        self.assertIn("Not Here; Late Comer, pro_bowl 2010", receipt["user_notes"][0])
        with disc(doc([self.early, gone]), strict=True) as run, self.assertRaisesRegex(ValueError, "Not Here"):
            run()

    def test_a_64_mb_build_names_them_in_the_receipt_only(self):
        gone = man(7, "Not", "Here", "1990-01-01", (2020, "pro_bowl"))
        with disc(doc([self.early, gone]), console_memory=64, strict=True) as run:
            receipt = run()
        self.assertEqual(receipt["steps"][0]["not_on_the_roster"], ["Not Here"])
        self.assertNotIn("user_notes", receipt)

    def test_the_build_runs_it_right_after_the_refresh(self):
        source = Path(mod_build.__file__).read_text(encoding="utf-8")
        self.assertIn("    _apply_roster_refresh(plan, target, receipt, progress)\n"
                      "    _apply_honors_after_refresh(plan, target, receipt, progress)\n", source)
        self.assertLess(source.index("tt._finish_roster_arena_image(target"),
                        source.index("    _apply_honors_after_refresh(plan, target, receipt, progress)\n"))


class LaterMenDataTests(unittest.TestCase):
    def test_the_first_410_men_are_unchanged(self):
        import hashlib
        later = {k for k in hh.load()["sources"] if k.endswith("_20261224")}
        # places 2454 and up are the later men's, but for one man of the first list at 2457
        early = [p for p in hh.load()["players"] if p["index"] < 2454 or p["index"] == 2457]
        self.assertEqual((len(early), len(later)), (410, 22))
        self.assertEqual(hashlib.sha256(json.dumps(early, sort_keys=True).encode()).hexdigest(),
                         "e748298fcf0e94f8d4bb5786b38d34b0bb877e06ecb54f0ef4b5e2ea32aa3151")

    def test_the_men_checked_without_an_award_are_not_winners(self):
        data = hh.load()
        won = {p["index"] for p in data["players"]}
        checked = [row[0] for row in data["checked_none"]["players"]]
        self.assertEqual(len(checked), len(set(checked)))
        self.assertFalse(won & set(checked))
        self.assertTrue(all(len(row) == 5 and row[4].startswith("00-") for row in data["checked_none"]["players"]))


@unittest.skipUnless(EDITS.is_file() and RETAIL_XISO.is_file(),
                     "the release roster document (NFL2K5_B81_ROSTER_EDITS) or the retail XISO is absent")
class ReleaseRosterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """The build's steps in order: roster edits, first award pass, growth, refresh with the careers, second pass."""
        from mod_editor.core import nfl2k5_college_check, nfl2k5_created_history, nfl2k5_roster_arena as arena, nfl2k5_roster_refresh as refresh
        from tools.franchise_economy import release_contracts
        document = json.loads(EDITS.read_text(encoding="utf-8"))
        cls.data = hh.load()
        base = release_contracts.users_dump_base(document)
        first, cls.first = hh.apply_body(base, cls.data, strict=False)
        grown, _ = arena.migrate(first, reserves_16=False, capacity_records=document["free_agent_capacity"]["records"])
        body, _ = refresh.apply_body(grown, document["roster_refresh"])
        body, _ = nfl2k5_college_check.heal_null_references(body, source="colleges")
        cls.before, _ = nfl2k5_created_history.apply_body(bytes(body), nfl2k5_created_history.load_data())
        FakeOuterImage.archives.clear()
        install("disc.iso", cls.before)
        with mock.patch.object(records, "_outer_image", lambda: FakeOuterImage):
            cls.results = [hh.apply_after_refresh("disc.iso") for _ in range(3)]
        cls.after = bytes(FakeOuterImage.archives["disc.iso"])[-len(cls.before):]

    def test_every_listed_man_has_exactly_his_awards(self):
        self.assertEqual((self.results[0]["not_on_the_roster"], self.results[0]["no_season"]), ([], []))
        self.assertEqual([r["added"] for r in self.results[1:]], [0, 0])
        got = {}
        for row in hh.read_body(self.after, 2026):
            got.setdefault(row["index"], set()).add((row["season"], row["honor"]))
        self.assertEqual(got, {p["index"]: {(h["season"], h["honor"]) for h in p["honors"]} for p in self.data["players"]})
        self.assertGreater(self.results[0]["added"], 200)

    def test_career_numbers_and_the_room_for_the_first_season_stay(self):
        def careers(body):
            document = hh._decode(body, 2026)
            return {k: sorted(w & 0x7FFFFFFF for w in words if not 96 <= w >> 16 & 127 <= 105)
                    for k, words in document.history_words.items()}
        self.assertEqual(careers(self.before), careers(self.after))
        # measured in nine ten-year simulations: a season writes 13,700 to 14,800 entries, about 800 a week, so the first
        # season always fills the pool and the game folds its old rows; 4,500 is at most a week earlier than the career
        # import's own target of 5,000
        self.assertGreaterEqual(self.results[0]["free_after"], 4500)

    @unittest.skipUnless(page.XBE.is_file() and page.HAVE_UC, "pinned USA XBE and unicorn required")
    def test_the_games_own_page_shows_the_awards_of_ten_later_men(self):
        native = page.NativeTests()
        page.NativeTests.setUpClass()
        payload = bytearray(page.NativeTests.patched)
        struct.pack_into("<I", payload, 0x3204AD - 0x10000, 2026 + 11)     # the build's season
        document = hh._decode(self.after, 2026)
        listed = {(p["first"], p["last"], p["birth_date"]): p for p in self.data["players"]}
        for first, last, born in (("Myles", "Garrett", "1995-12-29"), ("Micah", "Parsons", "1999-05-26"),
                                  ("Josh", "Jacobs", "1998-02-11"), ("Landon", "Dickerson", "1998-09-30"),
                                  ("Justin", "Tucker", "1989-11-21"), ("Trevon", "Diggs", "1998-09-20"),
                                  ("Laremy", "Tunsil", "1994-08-02"), ("A.J.", "Brown", "1997-06-30"),
                                  ("Tyler", "Smith", "2001-04-03"), ("Kerby", "Joseph", "2000-11-14")):
            with self.subTest(last):
                row = listed[first, last, born]
                player = document.by_key["primary", row["index"]]
                machine = native.machine(bytes(payload))
                machine.put(0xE576B8, 0)
                native.card_player(machine, [w & 0x7FFFFFFF for w in document.history_words[player.key]],
                                   player.record.values["years_pro"])
                _calls, text = native.draw(machine, 1)
                shown = {t[0]: int(v[0]) for t, v in zip(text[:20:2], text[1:20:2])}
                want = {label: sum(h["honor"] == honor for h in row["honors"])
                        for honor, label in zip(honors.HONORS, honors.LABELS_SHOWN)}
                self.assertEqual(shown, want)
                if last == "Garrett":
                    self.assertEqual((shown["DEF. POY"], shown["PRO BOWLS"], shown["ALL-PRO"]), (2, 7, 5))


if __name__ == "__main__":
    unittest.main()
