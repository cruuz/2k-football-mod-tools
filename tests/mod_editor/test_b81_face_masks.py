"""The dated roster's face masks: what they may touch, and the builds they may go into."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mod_editor import core
from mod_editor.core import mod_build, nfl2k5_roster_refresh as refresh

DATA = json.loads((Path(__file__).resolve().parents[2] / "tools/b81/b81_face_masks_20261222.json").read_text())


class _Record:
    def __init__(self, mask):
        self.values = {"face_mask": mask, "helmet": 1}

    def set(self, key, value):
        self.values[key] = value


def _man(pool, index, first, last, mask=3):
    return SimpleNamespace(pool=pool, index=index, first=first, last=last, record=_Record(mask))


def _run_roster_step(dated, modern_helmets, fit):
    """mod_build's dated roster step with the disc writers replaced: (the plan it hands over, the receipt)."""
    records = SimpleNamespace(EDITS_SCHEMA="edits", read_edits=lambda _p: {"roster_refresh": dated},
                              load_image=lambda _t: SimpleNamespace(to_body=lambda: b""))
    seen = {}
    records.apply = lambda target, directive, **_k: seen.update(directive) or {}
    console = SimpleNamespace(fit_roster_edits=lambda doc, base, **_k: (doc, {}), roster_fit_note=lambda _r: "fit")
    modules = {"nfl2k5_roster_records": records, "nfl2k5_roster_refresh": refresh}
    plan = SimpleNamespace(roster_edits=__file__, position_pools=True, modern_helmets=modern_helmets,
                           espn25_more_moments=False, historic_teams_quick_game=False)
    receipt = {"steps": []}
    with mock.patch.object(mod_build, "_core_module", modules.get), \
            mock.patch.object(mod_build, "_roster_fit_applies", lambda _p: fit), \
            mock.patch.dict(sys.modules, {"mod_editor.core.nfl2k5_console_memory": console}), \
            mock.patch.object(core, "nfl2k5_console_memory", console, create=True):
        mod_build._apply_roster_refresh(plan, "disc", receipt, lambda *_a: None)
    return seen["roster_refresh"], receipt


class FaceMaskTests(unittest.TestCase):
    PLAN = {"face_masks": {"new_shapes": [13, 16, 18, 20, 21], "rows": [
        ["primary", 0, "Listed", "Man", 18], ["primary", 1, "Old", "Occupant", 12], ["primary", 2, "Other", "Man", 14]]}}

    def test_only_the_listed_man_and_only_his_mask(self):
        listed = _man("primary", 0, "Listed", "Man")
        created = _man("primary", 1, "Created", "Player", 7)        # MyCareer / created player in a listed slot
        prospect = _man("primary", 9, "Draft", "Prospect", 8)       # a franchise draft class man, not listed
        other_pool = _man("secondary", 2, "Other", "Man", 5)
        self.assertEqual(refresh.apply_face_masks([listed, created, prospect, other_pool], self.PLAN), 1)
        self.assertEqual(listed.record.values, {"face_mask": 18, "helmet": 1})
        self.assertEqual([p.record.values["face_mask"] for p in (created, prospect, other_pool)], [7, 8, 5])

    def test_option_on_without_the_new_shapes_stops(self):
        shapes = SimpleNamespace(load_reused=lambda: {"slots": [13, 16, 18, 20, 21]})
        for edition in ("128", "64"):
            plan = {"face_masks": {"new_shapes": DATA["new_shapes"], "rows": DATA[edition]}}
            self.assertIsNone(refresh.face_mask_shape_problem(plan, True, shapes))
            self.assertIsNone(refresh.face_mask_shape_problem(plan, False, None))
            for module in (SimpleNamespace(), None, SimpleNamespace(load_reused=lambda: {"slots": [13]})):
                self.assertIn("new mask shapes", refresh.face_mask_shape_problem(plan, True, module))

    def test_option_off_leaves_only_the_masks_out_and_says_so(self):
        for edition, fit in (("128", False), ("64", True)):
            plan = {"players": [], "face_masks": {"new_shapes": DATA["new_shapes"], "rows": DATA[edition]}}
            for on in (False, True):
                with self.subTest(edition=edition, modern_helmets=on):
                    written, receipt = _run_roster_step(plan, on, fit)
                    self.assertEqual("face_masks" in written, on)
                    self.assertEqual(written["players"], [])
                    notes = receipt.get("user_notes", [])
                    self.assertEqual(refresh.FACE_MASK_OFF_NOTE in notes, not on)

    def test_the_disc_check_wants_every_listed_mask(self):
        men = [_man("primary", 0, "Listed", "Man", 18), _man("primary", 1, "Old", "Occupant", 3)]
        plan = {"face_masks": {"rows": [["primary", 0, "Listed", "Man", 18], ["primary", 1, "Old", "Occupant", 12],
                                        ["primary", 2, "Other", "Man", 14]]}}
        self.assertEqual([(m[1], m[5]) for m in refresh.face_mask_misses(men, plan)], [(1, 3), (2, None)])

    def test_the_data_names_each_record_once(self):
        for edition in ("128", "64"):
            keys = [(r[0], r[1]) for r in DATA[edition]]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertTrue(all(0 <= r[4] < 27 for r in DATA[edition]))


class PhotoMaskTests(unittest.TestCase):
    """tools/b81/b81_face_masks_by_photo.py: the photo list goes by man, not by record number."""
    TOOL = Path(__file__).resolve().parents[2] / "tools/b81"

    def setUp(self):
        sys.path.insert(0, str(self.TOOL))
        self.addCleanup(sys.path.remove, str(self.TOOL))
        import b81_face_masks_by_photo as tool
        self.tool = tool

    @staticmethod
    def man(index, first, last, year=1):
        record = SimpleNamespace(birth_year=year, values={"birth_month": 2, "birth_day": 3})
        return SimpleNamespace(pool="primary", index=index, first=first, last=last, record=record)

    def test_the_list_names_each_man_once_with_a_modern_mask(self):
        men = json.loads(self.tool.PHOTOS.read_text(encoding="utf-8"))["men"]
        self.assertEqual(len(men), len({(m["first"], m["last"], *m["born"]) for m in men}))
        for m in men:
            self.assertTrue(12 <= m["mask"] <= 26 and m["visor"] in ("none", "clear", "dark") and m["date"] >= "2025", m)

    def test_a_man_is_found_at_any_record_and_his_namesake_is_not_touched(self):
        men = [{"club": "X", "first": "A", "last": "Man", "born": [1, 2, 3], "mask": 18},
               {"club": "X", "first": "No", "last": "Record", "born": [1, 2, 3], "mask": 12}]
        rows = [["primary", 4, "A", "Man", 12], ["primary", 5, "A", "Man", 14]]
        players = [self.man(4, "A", "Man", 9), self.man(5, "A", "Man")]
        out, missing, changed = self.tool.set_rows(rows, players, men)
        self.assertEqual(out, [["primary", 4, "A", "Man", 12], ["primary", 5, "A", "Man", 18]])
        self.assertEqual((missing, changed), (["X No Record"], 1))
        self.assertEqual(self.tool.set_rows(out, players, men)[2], 0)
        reused = {"slots": [18], "confirmed": [], "typical": [["primary", 5, "Man", 18]]}
        listed = self.tool.set_wearers(reused, [(out, players)], men)
        self.assertEqual(listed, {"confirmed": [["primary", 5, "Man", 18]], "typical": []})

    def test_the_second_list_wins_and_namesakes_stay_apart(self):
        man = lambda year, mask: {"club": "X", "first": "A", "last": "Man", "born": [year, 2, 3], "mask": mask}
        joined = self.tool.join([man(1, 12), man(9, 14)], [man(1, 18)])
        self.assertEqual([(m["born"][0], m["mask"]) for m in joined], [(1, 18), (9, 14)])
        with self.assertRaises(AssertionError):
            self.tool.join([man(1, 12), man(1, 14)], [])

    def test_a_man_not_found_stops_with_his_name(self):
        men = [{"club": "X", "first": "A", "last": "Man", "born": [1, 2, 3], "mask": 18}]
        here, other = [self.man(4, "A", "Man")], [self.man(4, "A", "Man", 9)]
        self.assertEqual(self.tool.lost(men, here), [])
        for players in ([], other, here * 2):
            self.assertIn("X A Man", self.tool.lost(men, players)[0])
        self.assertEqual(self.tool.lost(men, [], here), [])                         # the small edition has fewer men
        self.assertEqual(self.tool.lost(men, other, here + other), [])              # only his namesake is in it
        self.assertIn("X A Man", self.tool.lost(men, other, here)[0])               # his birthday differs there

    def test_the_run_writes_nothing_when_somebody_is_missing(self):
        with mock.patch.object(self.tool.rr, "RosterDocument", lambda *_a, **_k: SimpleNamespace(players=[])), \
                mock.patch.object(Path, "read_bytes", lambda _p: b""), mock.patch.object(Path, "write_text") as write, \
                mock.patch("builtins.print"):
            self.assertEqual(self.tool.main(["a.body", "b.body"]), 2)
        write.assert_not_called()

    def test_the_joined_list_keeps_the_agreed_masks(self):
        first, second = (json.loads(p.read_text(encoding="utf-8"))["men"] for p in (self.tool.PHOTOS, self.tool.SECOND))
        joined = {(m["club"], m["first"], m["last"]): m["mask"] for m in self.tool.join(first, second)}
        self.assertEqual(joined["MIA", "Patrick", "Paul"], 21)
        for man in (("IND", "Johnathan", "Edwards"), ("LAC", "Isas", "Waxter"), ("DET", "Isiah", "Pacheco"),
                    ("CAR", "Ja'Tavion", "Sanders")):
            self.assertEqual(joined[man], 18, man)


if __name__ == "__main__":
    unittest.main()
