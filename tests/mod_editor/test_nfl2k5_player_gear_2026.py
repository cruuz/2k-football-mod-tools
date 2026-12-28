"""Player gear 2026: the roster edits file matches its photo table and holds only known gear values."""
import csv
import inspect
import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_equipment_pieces as eq
from mod_editor.core import nfl2k5_player_gear as step
from mod_editor.core import nfl2k5_roster_records as records
from tools import nfl2k5_player_gear_2026 as gear
from tools.b81 import b81_visors_by_photo as visors


DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", ""))
BUILT = Path(os.environ.get("NFL2K5_B81_BUILT_DISC", ""))


class SleevePerArmTests(unittest.TestCase):
    def test_labels_and_bits_are_those_of_the_build_step(self):
        self.assertEqual(records.ARM_SLEEVES, eq.ARMS)
        self.assertEqual(records.ARM_SLEEVE_COLOURS, eq.COLOURS)
        record = records.PlayerRecord.decode(bytes(records.PLAYER_SIZE))
        for field, value in (("left_arm_sleeve", 3), ("right_arm_sleeve", 1), ("arm_sleeve_colour", 4)):
            record.set(field, value)
        self.assertEqual(record.encode()[eq.RECORD_OFFSET], 3 | 1 << 2 | 4 << 4)
        self.assertRaises(records.RosterRecordError, record.set, "arm_sleeve_colour", 8)

    def test_the_old_field_and_a_sleeve_per_arm_take_turns(self):
        record = records.PlayerRecord.decode(bytes(records.PLAYER_SIZE))
        record.set("sleeves", 2)
        record.set("left_arm_sleeve", 1)
        self.assertEqual((record.get("sleeves"), record.sleeves_twice), (0, False))
        record.values["unknown_0e"] |= 0x80                     # the free bit stays
        record.set("sleeves", 3)
        self.assertEqual((record.values["unknown_0e"], record.sleeves_twice), (0x80, False))
        record.values["unknown_0e"] = 1
        self.assertTrue(record.sleeves_twice)


def roster(disc: Path) -> bytes:
    return step._resource(disc)[records.RESOURCE_HEADER_SIZE:]


def by_name(body: bytes, name: str):
    return next(p for p in records.RosterDocument(body).players if p.display == name and p.pool == "primary" and p.teams)


@unittest.skipUnless(DISC.is_file(), "NFL2K5_B81_CANDIDATE_DISC is needed")
class BuildStepTests(unittest.TestCase):
    """The step the build runs, on the roster of a real disc (its own copy in memory)."""
    @classmethod
    def setUpClass(cls):
        cls.before = roster(DISC)
        cls.drawn, cls.receipt = step.apply_body(cls.before, True)
        cls.plain, cls.plain_receipt = step.apply_body(cls.before, False)

    def test_every_listed_value_gets_there_and_only_records_change(self):
        self.assertEqual(self.receipt["status"], "applied")
        self.assertLess(len(self.receipt["missing"]), 10)       # six men came with the roster of 12/22; the test disc is older
        self.assertEqual(step.apply_body(self.drawn, True)[0], self.drawn)
        spans = [(p.offset, p.offset + records.PLAYER_SIZE) for p in records.RosterDocument(self.before).players]
        covered = bytearray(len(self.before))
        for start, end in spans:
            covered[start:end] = b"\1" * (end - start)
        self.assertTrue(all(covered[i] for i in range(len(self.before)) if self.before[i] != self.drawn[i]))
        mahomes = by_name(self.drawn, "Patrick Mahomes").record
        self.assertEqual([mahomes.get(f) for f in ("sleeves", "left_arm_sleeve", "right_arm_sleeve")], [0, 3, 1])
        players = records.RosterDocument(self.drawn).players
        self.assertEqual([p.display for p in players if p.record.sleeves_twice or p.record.get("neck_roll")], [])

    def test_without_the_pieces_nobody_loses_his_sleeves(self):
        """64 MB: the old sleeve stays, or the nearest one comes; record byte +0x0E stays empty."""
        before = {(p.pool, p.index): p.record.get("sleeves") for p in records.RosterDocument(self.before).players}
        arms = {(e["pool"], e["index"]) for e in step.load() if any(e["research"]["set"].get(f) for f in step.ARM_FIELDS[:2])}
        self.assertTrue(arms)
        for player in records.RosterDocument(self.plain).players:
            self.assertEqual(player.record.values["unknown_0e"], 0, player.display)
            if (player.pool, player.index) in arms and before[player.pool, player.index]:
                self.assertTrue(player.record.get("sleeves"), player.display)
        self.assertTrue(by_name(self.plain, "Patrick Mahomes").record.get("sleeves"))

    def test_a_one_arm_choice_of_the_user_becomes_an_old_sleeve(self):
        body = bytearray(self.before)
        player = by_name(self.before, "Lamar Jackson")
        player.record.set("left_arm_sleeve", 1)
        player.record.set("arm_sleeve_colour", 2)
        self.assertEqual(player.record.get("sleeves"), 0)
        body[player.offset:player.offset + records.PLAYER_SIZE] = player.record.encode()
        out, receipt = step.apply_body(bytes(body), False)
        # on a finished disc the men the step itself gave one sleeve are replaced too, with and without his choice
        others = self.plain_receipt["replaced_by_old_sleeves"]
        self.assertNotIn("Lamar Jackson", others)
        self.assertEqual(by_name(out, "Lamar Jackson").record.get("sleeves"), 2)
        self.assertEqual(sorted(receipt["replaced_by_old_sleeves"]), sorted([*others, "Lamar Jackson"]))
        self.assertEqual(by_name(step.apply_body(bytes(body), True)[0], "Lamar Jackson").record.get("left_arm_sleeve"), 1)

    def test_a_different_value_was_somebodys_choice(self):
        body = bytearray(self.before)
        player = by_name(self.before, "Patrick Mahomes")
        player.record.set("sleeves", 1)
        body[player.offset:player.offset + records.PLAYER_SIZE] = player.record.encode()
        out, receipt = step.apply_body(bytes(body), True)
        after = by_name(out, "Patrick Mahomes").record
        self.assertEqual((after.get("sleeves"), after.get("left_arm_sleeve"), after.get("left_wrist")), (1, 0, 13))
        self.assertIn("Patrick Mahomes: sleeves", receipt["kept"])

    def test_the_final_check_names_a_lost_value(self):
        body = bytearray(self.drawn)
        player = by_name(self.drawn, "Patrick Mahomes")
        body[player.offset + 0x0E] = 0
        with self.assertRaisesRegex(step.PlayerGearError, "Patrick Mahomes: left_arm_sleeve"):
            step.check(records.RosterDocument(bytes(body)), self.receipt)

    def test_another_roster_is_left_alone(self):
        body = bytearray(self.before)
        rows = [dict(e, last=e["last"] + "x") for e in step.load()]
        with mock.patch.object(step, "load", return_value=rows):
            out, receipt = step.apply_body(bytes(body), True)
        self.assertEqual((out, receipt["status"]), (self.before, "skipped"))


class BuildCallsTheStepTests(unittest.TestCase):
    def test_step_comes_after_the_code_and_is_checked_on_the_finished_disc(self):
        source = inspect.getsource(mod_build)
        code, gear_step = (source.index(f"    {name}(plan, target, receipt, progress)") for name in ("_apply_player_parts_code", "_apply_player_gear"))
        self.assertLess(code, gear_step)
        self.assertLess(source.index('    _apply_roster_refresh(plan, target, receipt, progress)'), gear_step)
        self.assertLess(gear_step, source.index('_core_module("nfl2k5_player_gear").verify_final(target, gear_step)'))

    @unittest.skipUnless(BUILT.is_file(), "NFL2K5_B81_BUILT_DISC (the untouched output of a build) is needed")
    def test_the_untouched_output_of_a_build_has_the_gear(self):
        from mod_editor.core import nfl2k5_throw_tuning as tt
        body, pieces = roster(BUILT), eq.code_status(mod_build._xbe_bytes(BUILT)) == "applied"
        self.assertTrue(tt.is_disc_image(BUILT))
        state = step.plan(records.RosterDocument(body), pieces)
        self.assertTrue(state["league"], state["missing"][:5])
        if pieces:
            self.assertEqual(state["missing"], [])
        self.assertEqual([p.display for p, _want, there in state["players"] if not there], [])
        # 64 MB: the smaller roster made new records for two of them, and Mendoza keeps the old sleeve he has
        self.assertLessEqual({row.split(":")[0] for row in state["kept"]},
                             set() if pieces else {"A.J. Terrell", "Zach Charbonnet", "Fernando Mendoza"})
        mahomes = by_name(body, "Patrick Mahomes").record
        self.assertEqual([mahomes.get(f) for f in ("left_arm_sleeve", "right_arm_sleeve")], [3, 1] if pieces else [0, 0])
        self.assertEqual(bool(mahomes.get("sleeves")), not pieces)


class VisorListTests(unittest.TestCase):
    """tools/b81/b81_visors_by_photo.py: which readings of the photo list reach the gear table."""
    @staticmethod
    def man(index, first, last, visor=0, year=2000):
        record = records.PlayerRecord.decode(bytes(records.PLAYER_SIZE))
        for field, value in (("birth_month", 2), ("birth_day", 3), ("face_shield", visor), ("face_mask", 18)):
            record.set(field, value)
        return SimpleNamespace(pool="primary", index=index, first=first, last=last,
                               record=SimpleNamespace(birth_year=year, values=record.values, get=record.get))

    @staticmethod
    def reading(first, last, visor, **more):
        return dict(dict(club="X", first=first, last=last, born=[2000, 2, 3], visor=visor, sure=True, date="2026-10-01",
                         photo="https://club/t_x/abc.jpg?w=1"), **more)

    def test_only_certain_readings_of_this_season_change_a_visor(self):
        players = [self.man(0, "No", "Visor"), self.man(1, "Old", "Dark", 2), self.man(2, "Real", "Dark", 2), self.man(3, "Not", "Sure"),
                   self.man(4, "Last", "Season"), self.man(5, "Two", "Games"), self.man(6, "Same", "Name", 0, 1990), self.man(7, "Same", "Name"),
                   self.man(8, "Has", "Clear", 1), self.man(9, "In", "Table")]
        men = [self.reading("No", "Visor", "clear"), self.reading("Old", "Dark", "none"), self.reading("Real", "Dark", "clear"),
               self.reading("Not", "Sure", "clear", sure=False), self.reading("Last", "Season", "clear", date="2025-12-01"),
               self.reading("Two", "Games", "dark"), self.reading("Same", "Name", "clear"), self.reading("Has", "Clear", "clear"),
               self.reading("In", "Table", "clear"), self.reading("Gone", "Man", "clear")]
        table = [dict(pool="primary", index="9", field="face_shield", new="0", status="single", reason="no visor, other photo")]
        new, notes = visors.visor_rows(table, players, men)
        self.assertEqual([(r["index"], r["old"], r["new"], r["photos"]) for r in new],
                         [("0", "0", "1", "abc"), ("1", "2", "0", "abc"), ("7", "0", "1", "abc")])
        self.assertEqual([note.split(":")[0] for note in notes], ["X Real Dark", "X In Table", "X Gone Man"])

    def test_the_rows_of_the_list_are_in_the_table_and_need_one_photo(self):
        with gear.SOURCE.open(newline="", encoding="utf-8") as handle:
            rows = [r for r in csv.DictReader(handle) if visors.MARK in r["reason"]]
        self.assertGreater(len(rows), 80)
        self.assertEqual({(r["field"], r["status"], r["old"], r["new"]) for r in rows},
                         {("face_shield", "single", "0", "1"), ("face_shield", "single", "2", "0")})
        self.assertTrue(all(r["reason"].rsplit(" ", 1)[-1] >= visors.SEASON for r in rows))

    def test_a_new_visor_leaves_every_other_field_alone(self):
        """The build's write: his face mask, helmet and guardian cap are the same afterwards."""
        for old, new in ((0, 1), (2, 0)):
            data = bytearray(b"\xa5" * records.PLAYER_SIZE)
            record = records.PlayerRecord.decode(bytes(data))
            record.set("face_shield", old)
            before = dict(record.values)
            step._write(data, SimpleNamespace(offset=0, record=record), [("face_shield", new)])
            after = records.PlayerRecord.decode(bytes(data)).values
            self.assertEqual({k for k in after if after[k] != before[k]}, {"face_shield"})


class PlayerGear2026Tests(unittest.TestCase):
    def setUp(self):
        self.edits = json.loads(gear.OUTPUT.read_text(encoding="utf-8"))

    def test_output_is_built_from_the_table(self):
        self.assertEqual(gear.build(), self.edits)
        self.assertEqual(records.read_edits(gear.OUTPUT)["edits"], self.edits["edits"])

    def test_only_gear_fields_with_values_the_game_has(self):
        self.assertTrue(self.edits["edits"])
        for edit in self.edits["edits"]:
            for field, value in edit["research"]["set"].items():
                self.assertIn(field, gear.FIELDS)
                names = getattr(records, {"turtleneck": "TURTLENECKS", "left_wrist": "WRISTS", "right_wrist": "WRISTS", "left_elbow": "ELBOWS",
                                          "right_elbow": "ELBOWS", "sleeves": "SLEEVES", "left_glove": "GLOVES",
                                          "right_glove": "GLOVES", "face_shield": "FACE_SHIELDS",
                                          "left_arm_sleeve": "ARM_SLEEVES", "right_arm_sleeve": "ARM_SLEEVES",
                                          "arm_sleeve_colour": "ARM_SLEEVE_COLOURS", "neck_roll": "NECK_ROLLS",
                                          "white_gloves": "YES_NO"}[field])
                self.assertLess(value, len(names), (edit["last"], field))
                self.assertNotEqual(value, edit["research"]["was"][field], (edit["last"], field))
            if set(edit["research"]["set"]) - {"neck_roll", "face_shield"}:
                self.assertGreaterEqual(len(edit["research"]["photos"]), 2, edit["last"])

    def test_every_field_is_one_the_edits_format_can_write(self):
        """The format drops a name it does not know with only a log line (left_wrist did that on 12/22)."""
        for edit in self.edits["edits"]:
            record = records.PlayerRecord.decode(bytes(records.PLAYER_SIZE))
            for field, value in edit["fields"].items():
                self.assertTrue(field in records.FIELD_BY_NAME or field in records.EDITABLE_NAMES, (edit["last"], field))
                record.set(field, value)
            for field, value in edit["research"]["set"].items():
                self.assertEqual(record.get(field), value, (edit["last"], field))

    def test_rows_seen_in_one_game_are_left_out(self):
        with gear.SOURCE.open(newline="", encoding="utf-8") as handle:
            waiting = {(r["index"], r["last"], r["field"]) for r in csv.DictReader(handle) if r["status"] not in gear.USED}
        used = {(str(e["index"]), e["last"], f) for e in self.edits["edits"] for f in e["research"]["set"]}
        self.assertTrue(waiting)
        with gear.SOURCE.open(newline="", encoding="utf-8") as handle:
            rows = [r for r in csv.DictReader(handle) if r["field"] == "face_shield"]
        self.assertGreater(sum(r["new"] == "1" and r["status"] == "single" for r in rows), 450)      # one clear photo is enough
        self.assertEqual([r["last"] for r in rows if r["new"] == "2" and int(r["games_seen"]) < 2 and r["status"] in gear.USED], [])
        single = {(r["index"], r["last"], r["field"]) for r in csv.DictReader(gear.SOURCE.open(newline="", encoding="utf-8")) if r["status"] == "single"}
        self.assertEqual({field for _index, _last, field in single}, {"face_shield"})
        self.assertFalse(waiting & used)


if __name__ == "__main__":
    unittest.main()
