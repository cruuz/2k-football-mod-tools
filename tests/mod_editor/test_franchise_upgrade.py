"""Synthetic migration, history ownership, signing and Studio command regressions."""
import copy
import datetime as dt
import json
import os
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile
import zlib

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import nfl2k5_franchise_save as fs
from mod_editor.core import nfl2k5_franchise_upgrade as up
from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_save_rost as sr
from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_franchise_upgrade_io as service
from tests.mod_editor.test_nfl2k5_franchise_save import synthetic_franchise
from tests.mod_editor.test_nfl2k5_roster_records import synthetic_save_v0
from tests.mod_editor.test_nfl2k5_team_history import PLAYERS_OFF, entry, games, synthetic_body


def fixture(*, current=False, shared=False):
    data = bytearray(synthetic_franchise(year_field=1))
    roster = sr.decode(data)
    first, second = roster.players[:2]
    pool = 0x70000
    words = [entry(1 if current else 0, 8, 321),
             entry(2 if current else 1, 96, 1, end=True, deleted=True, post=True, folded=True)]
    struct.pack_into("<I", data, roster.layout.root + 0x40, len(words))
    def pointer(field, target):
        struct.pack_into("<i", data, field, target - field + 1)
    pointer(roster.layout.root + 0x44, pool)
    pointer(first.offset + 0x2C, pool)
    if shared:
        pointer(second.offset + 0x2C, pool + 4)
    struct.pack_into("<2I", data, pool, *words)
    cohort = {"schema": "nfl2k5_b77_f12_cohort/v1",
              "columns": ["index", "first", "last", "birth_date", "old_years_pro", "basis"],
              "basis_codes": {"synthetic": "test identity"}, "counts": {"records": 2}, "records": []}
    for player in (first, second):
        old = player.record.values["years_pro"]
        cohort["records"].append([9999, *up.identity(player), old - 1, "synthetic"])
        if current:
            data[player.offset + 0x25] += 1
    return bytes(data), cohort


CAPACITY_TOTAL = arena.LEGACY_CAPACITY_SAVE_SIZE      # 847,020: tc2's fixture is a beta-78 / v0.7 save
BLANK = "****************"


def capacity_fixture(*, first="Test", last="Player", birth=dt.date(1980, 1, 1), count=5,
                     slots=(1, 2, 3, 4), year_field=1, disc_team=True):
    """A synthetic franchise grown to the v0.7 capacity arena, plus a disc body whose same player has
    the last season's club (SF) in history. The save's 2026 row must stay without a TEAM word."""
    pattern = BLANK.encode("utf-16le") + b"\0\0"

    def save(disc=False):
        extra = [entry(slots[-1], 87, 1)] if disc and disc_team else []
        stream = games(list(slots), extra=extra)
        players = [
            {"first": first, "last": last, "birth": birth, "position": 0, "count": count,
             "stream": stream},
            {"first": BLANK, "last": BLANK, "birth": None, "position": 0, "count": 0, "stream": None},
        ]
        body = bytearray(synthetic_body(players))
        struct.pack_into("<i", body, 0x14, 0x40 - 0x14 + 1)
        body[PLAYERS_OFF + 0x54 + 8] = 1                      # the blank Create Player template
        out = bytearray(synthetic_save_v0(
            bytes(body), suffix=synthetic_franchise(year_field=year_field)[fs.SEASON_BLOCK:]))
        document = sr.decode(bytes(out))
        at = document.tables["primary"].offset + 0x54
        name_at = document.rel(at + 0x10)
        out[name_at + 34:name_at + 68] = pattern              # retail blank names are adjacent 34-byte buffers
        struct.pack_into("<i", out, at + 0x14, (name_at + 34) - (at + 0x14) + 1)
        return bytes(out)

    # b779 ag1: a beta-78 / v0.7 save (0xB0000 arena, 612 appended records), the size tc2's report was about;
    # CapacitySaveTests also grows it to the current arena.
    grown, _receipt = arena._migrate_capacity(save(), 612, class_records=0,
                                             arena_size=arena.LEGACY_CAPACITY_ARENA_SIZE)
    disc_save = save(disc=True)
    disc_body = bytearray(bytes(0x40) + disc_save[0x320:0x320 + rr.BODY_SIZE - 0x40])
    disc_body[0x0C:0x10] = b"ROST"
    struct.pack_into("<Ii", disc_body, 0x10, 17, 0x2D)
    return grown, bytes(disc_body)


def signed_folder(root, payload):
    root.mkdir()
    for name, data in {"SAVEGAME.DAT": payload, "EXTRA": rr.sign_save(payload),
                       "TYPE": "FXG\0".encode("utf-16-le"), "SaveMeta.xbx": b"synthetic metadata"}.items():
        (root / name).write_bytes(data)
    return root


def with_coaches(payload, rows):
    data = bytearray(payload)
    root = sr.decode(data).layout.root
    base, cursor = 0x84000, 0x85000
    struct.pack_into("<Ii", data, root + 0x30, len(rows), base - (root + 0x34) + 1)
    for index, (first, last, body, portrait) in enumerate(rows):
        at = base + index * 0xA8
        for field, text in ((at, first), (at + 4, last)):
            raw = text.encode("utf-16-le") + b"\0\0"
            data[cursor:cursor + len(raw)] = raw
            struct.pack_into("<i", data, field, cursor - field + 1)
            cursor += len(raw)
        struct.pack_into("<I", data, at + 0x18, body)
        struct.pack_into("<H", data, at + 0x40, portrait)
        data[at + 0x20] = 83 + index  # unrelated rating sentinel
    return bytes(data)


def disc_roster(payload):
    data = bytearray(bytes(0x40) + payload[0x320:0x320 + rr.BODY_SIZE - 0x40])
    data[0x0C:0x10] = b"ROST"
    struct.pack_into("<Ii", data, 0x10, 17, 0x2D)
    return bytes(data)


def book_fixture():
    from tests.mod_editor.test_nfl2k5_team_history import synthetic_body, TEAM_ABBRS
    from tests.mod_editor.test_nfl2k5_roster_records import synthetic_save_v0
    from tests.mod_editor.test_nfl2k5_playbook_inspector import _fixture, STRING_BASE
    from mod_editor.core import nfl2k5_franchise_save as fs
    body = bytearray(synthetic_body([{"first": "Test", "last": "Player", "birth": None,
                                      "position": 0, "count": 2, "stream": None}]))
    struct.pack_into("<i", body, 0x14, 0x2D)
    labels, strings = 0x4000, 0x80000
    struct.pack_into("<Ii", body, 0x40 + 0x48, 32, labels - (0x40 + 0x4C) + 1)
    resources = {}
    for index, key in enumerate(TEAM_ABBRS[:32]):
        label = labels + index * 8
        text_at = strings + index * 16
        raw = key.encode("utf-16-le") + b"\0\0"
        body[text_at:text_at + len(raw)] = raw
        struct.pack_into("<i", body, label + 4, text_at - (label + 4) + 1)
        team = 0x41C8 + index * 0x1F4
        struct.pack_into("<i", body, team + 0x110, label - (team + 0x110) + 1)
        struct.pack_into("<I", body, team + 0x118, index)
        struct.pack_into("<I", body, team + 0x150, index % 3)
        book = bytearray(_fixture())
        book[0x20 + STRING_BASE:0x20 + STRING_BASE + len(raw)] = raw
        name_id = zlib.crc32(f"{key}-pb.iff".upper().encode("utf-16-le")) & 0xFFFFFFFF
        resources[name_id] = bytes(book)
    save = synthetic_save_v0(bytes(body), suffix=synthetic_franchise(year_field=1)[fs.SEASON_BLOCK:])
    return save, bytes(body), resources


class ExperienceTests(unittest.TestCase):
    def test_identity_migration_keeps_stats_flags_and_generated_records(self):
        before, cohort = fixture()
        after, receipt = up.upgrade_years(before, cohort)
        a, b = sr.decode(before), sr.decode(after)
        self.assertEqual(receipt["changed_players"], 2)
        self.assertEqual(receipt["shifted_honors_words"], 1)
        self.assertEqual(len(receipt["changes"]), 4)
        self.assertEqual(b.history_words[a.players[0].key],
                         tuple(w + (1 << 23) for w in a.history_words[a.players[0].key]))
        allowed = {p.offset + 0x25 for p in a.players[:2]} | {0x70002, 0x70003, 0x70006, 0x70007}
        self.assertTrue(all(x == y or i in allowed for i, (x, y) in enumerate(zip(before, after))))
        for player in a.players[2:]:
            self.assertEqual(before[player.offset:player.offset + 84], after[player.offset:player.offset + 84])
        again, receipt = up.upgrade_years(after, cohort)
        self.assertEqual(again, after)
        self.assertEqual(receipt["changes"], [])

    def test_year_edit_after_an_upgrade_does_not_bump_experience_again(self):
        """fx1 (review r2-franchise MAJOR 1): +1 year on an upgraded save made every player look 'old' again."""
        from mod_editor.core import nfl2k5_franchise_save as fs
        before, cohort = fixture()
        after, _receipt = up.upgrade_years(before, cohort)
        save = fs.FranchiseSave(after)
        save.set_year_field(save.header.year_field + 1)
        edited = save.to_bytes()
        with self.assertRaisesRegex(Exception, "slot 0"):
            up.upgrade_years(edited, cohort)

    def test_current_shared_history_is_read_only_and_idempotent(self):
        before, cohort = fixture(current=True, shared=True)
        after, receipt = up.upgrade_years(before, cohort)
        self.assertEqual(after, before)
        self.assertEqual(receipt["changes"], [])

    def test_old_shared_history_refuses_before_writing(self):
        before, cohort = fixture(shared=True)
        with self.assertRaisesRegex(up.UpgradeRefused, "shared/overlapping"):
            up.upgrade_years(before, cohort)

    def test_mixed_custom_and_unrecognized_identities_refuse(self):
        before, cohort = fixture()
        roster = sr.decode(before)
        for delta in (1, 3):
            data = bytearray(before)
            data[roster.players[0].offset + 0x25] += delta
            with self.assertRaises(up.UpgradeRefused):
                up.upgrade_years(bytes(data), cohort)
        other = copy.deepcopy(cohort)
        for pin in other["records"]:
            pin[1] = "Replacement"
        with self.assertRaisesRegex(up.UpgradeRefused, "none of SOFTDRINK 2K28.s players"):
            up.upgrade_years(before, other)

    def test_slot_overflow_and_non_franchise_refuse(self):
        before, cohort = fixture()
        data = bytearray(before)
        struct.pack_into("<I", data, 0x70000, entry(31, 8, 321))
        with self.assertRaisesRegex(up.UpgradeRefused, "history slot"):
            up.upgrade_years(bytes(data), cohort)
        with self.assertRaises(up.UpgradeRefused):
            up.upgrade_years(bytes(736), cohort)


class ReturnerMarkTests(unittest.TestCase):
    """hf812: two men of a club marked as kick or punt returner are kept, and only an added mark is refused (the whole check on
    a real save: test_b779_up2_zero_footer)."""

    @staticmethod
    def document(*clubs):
        """``clubs``: (team index, [(role, position, row, [player index, ...]), ...])."""
        men = {i: SimpleNamespace(pool="primary", index=i) for i in range(64)}
        conflicts = {index: [{"role": r, "position": p, "row": w, "players": m} for r, p, w, m in rows] for index, rows in clubs}
        return SimpleNamespace(by_offset=men, teams=[SimpleNamespace(index=i) for i in conflicts],
                               depth_lock_conflicts=lambda team: conflicts[team])

    def test_only_the_32_clubs_count_and_only_an_added_man_is_new(self):
        have = up._club_lock_conflicts(self.document((3, [("kr2", None, 0, [5, 9])]), (34, [("pr", None, 0, [1, 2])])))
        self.assertEqual(have, {(3, "kr2", None, 0): frozenset({("primary", 5), ("primary", 9)})})
        same_club_other_man = up._club_lock_conflicts(self.document((3, [("kr2", None, 0, [5, 11])])))
        other_club = up._club_lock_conflicts(self.document((3, [("kr2", None, 0, [5, 9])]), (4, [("pr", None, 0, [20, 21])])))
        self.assertEqual(up._added_lock_conflicts(have, have), [])
        self.assertEqual(up._added_lock_conflicts(have, {}), [])
        self.assertEqual(up._added_lock_conflicts({}, have), [(3, "kr2", None, 0)])
        self.assertEqual(up._added_lock_conflicts(have, same_club_other_man), [(3, "kr2", None, 0)])
        self.assertEqual(up._added_lock_conflicts(have, other_club), [(4, "pr", None, 0)])


class RetiredFreeAgentTests(unittest.TestCase):
    def test_men_who_retired_in_the_league_do_not_come_back(self):
        """hf812, counted in real leagues: 533 of the 533 in a first season, then 425 and 427, 323, 233 after one, two and three
        completed seasons; none at all in leagues from before, which still have the original arena size."""
        cohort = len(up.free_agent_cohort())
        self.assertEqual(cohort, 533)
        retired = lambda year, present, grown=True: up._depth_retired_here(year, present, cohort, grown)
        self.assertEqual([retired(1, 425), retired(1, 427), retired(2, 323), retired(3, 233), retired(8, 55)], [True] * 5)
        self.assertEqual([retired(0, n) for n in (0, 526, 533)], [False] * 3)                # a first season: whoever lacks is added
        self.assertEqual([retired(y, 0, grown=False) for y in (1, 7, 20)], [False] * 3)      # a league from before, however old
        self.assertEqual([retired(1, 0), retired(8, 1)], [False] * 2)                        # the same, enlarged by the game itself
        self.assertEqual([retired(y, n) for y in (9, 12, 25) for n in (0, 1, 26, 27)], [True] * 12)   # nearly all retired

    def test_the_update_asks_it_about_the_league_as_it_was(self):
        """The size counts before the update enlarges the save: a league from before is grown by the same step that adds them."""
        import inspect
        source = inspect.getsource(up.sync_free_agents)
        self.assertLess(source.index("was_grown ="), source.index("arena.migrate("))


class CapacitySaveTests(unittest.TestCase):
    """b779 tc2: Upgrade must understand the capacity roster arena and its moved history pool."""

    def test_capacity_save_reads_its_year_and_upgrades_pre_franchise_team_rows(self):
        save, disc_body = capacity_fixture()
        self.assertEqual(len(save), CAPACITY_TOTAL)
        document = sr.decode(save, base_year=up.BASE_YEAR)
        self.assertEqual(document.reference_year, up.BASE_YEAR + 1)
        self.assertEqual(document.layout.arena_size, arena.LEGACY_CAPACITY_ARENA_SIZE)
        save_object, roster = up.franchise(save)
        self.assertEqual(save_object.header.team_count, 32)
        self.assertEqual(roster.layout.arena_size, arena.LEGACY_CAPACITY_ARENA_SIZE)
        out, receipt = up.upgrade_team_history(save, disc_body)
        self.assertEqual([(row["season"], row["after"], row["slot"]) for row in receipt["changes"]],
                         [(2025, "SF", 3)])
        self.assertEqual(receipt["used_after"], receipt["used_before"] + 1)
        words = sr.decode(out, base_year=up.BASE_YEAR).history_words[("primary", 0)]
        teams = [((w >> 23) & 0x1F, w & 0xFFFF) for w in words if ((w >> 16) & 0x7F) == 87]
        self.assertEqual(teams, [(3, 1)])
        self.assertFalse(any(slot == 4 for slot, _value in teams))   # the 2026 row stays '--' on a copied save

    def test_retail_history_csv_fills_a_pre_2004_row_and_leaves_2026_blank(self):
        save, disc_body = capacity_fixture(first="Jeff", last="Blake", birth=dt.date(1970, 12, 4), count=31,
                                           slots=(1,), year_field=0, disc_team=False)
        out, receipt = up.upgrade_team_history(save, disc_body)
        self.assertEqual([(row["season"], row["after"]) for row in receipt["changes"]], [(1996, "CIN")])
        self.assertEqual(receipt["changes"][0]["basis"]["kind"], "retail_csv")
        words = sr.decode(out, base_year=up.BASE_YEAR).history_words[("primary", 0)]
        teams = [((w >> 23) & 0x1F, w & 0xFFFF) for w in words if ((w >> 16) & 0x7F) == 87]
        self.assertEqual(teams, [(1, 3)])                     # CIN is index 2 -> value 3
        self.assertFalse(any(slot == 31 for slot, _value in teams))   # the 2026 row stays '--'

    def test_current_capacity_save_reads_its_year_and_upgrades_the_same_row(self):
        # b779 ag1: the same v0.7 save grown to the current arena (records appended, pool moved again) reads the same
        # year and gets the same TEAM row.
        legacy, disc_body = capacity_fixture()
        save, receipt = arena.migrate(legacy, reserves_16=False, capacity_records=612)
        self.assertEqual(len(save), arena.CAPACITY_SAVE_SIZE)
        self.assertEqual(receipt["source"], "capacity")
        document = sr.decode(save, base_year=up.BASE_YEAR)
        self.assertEqual(document.reference_year, up.BASE_YEAR + 1)
        self.assertEqual(document.layout.arena_size, arena.CAPACITY_ARENA_SIZE)
        self.assertEqual(document.history_words, sr.decode(legacy, base_year=up.BASE_YEAR).history_words)
        out, changes = up.upgrade_team_history(save, disc_body)
        self.assertEqual([(row["season"], row["after"], row["slot"]) for row in changes["changes"]],
                         [(2025, "SF", 3)])

    def test_played_clubs_command_follows_the_capacity_pool(self):
        save, disc_body = capacity_fixture()
        out, receipt = up.infer_played_clubs(save, disc_body)
        self.assertEqual(receipt["operation"], "played_clubs")
        self.assertEqual(len(receipt["changes"]), 1)
        self.assertEqual(len(out), len(save))


class StudioCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_franchise_exposes_upgrade_command(self):
        from mod_editor.gui.franchise_panel_qt import FranchisePanel
        panel = FranchisePanel()
        self.assertEqual(panel.upgrade_button.text(), "Upgrade franchise save to the current build")
        self.assertFalse(panel.upgrade_button.isEnabled())
        panel.deleteLater()

    def test_command_opens_for_saved_source_and_refuses_unwritten_edits(self):
        from mod_editor.gui.franchise_panel_qt import FranchisePanel
        with tempfile.TemporaryDirectory() as td:
            source = signed_folder(Path(td) / "source", fixture()[0])
            container = rr.SaveContainer.load(source)
            panel = FranchisePanel()
            self.assertTrue(panel.load(container, container.document()))
            with patch("mod_editor.gui.franchise_upgrade_dialog_qt.FranchiseUpgradeDialog") as dialog:
                panel.upgrade_button.click()
                dialog.assert_called_once_with(source, panel)
                dialog.return_value.exec_.assert_called_once()
                dialog.reset_mock()
                panel._document.players[0].record.set("speed", 77)
                panel.upgrade_button.click()
                dialog.assert_not_called()
                self.assertIn("Write your edits", panel.status_label.text())
            panel.deleteLater()

    def test_dialog_previews_before_write_and_invalidates_changed_disc(self):
        from mod_editor.gui.franchise_upgrade_dialog_qt import FranchiseUpgradeDialog
        from PyQt5.QtTest import QTest
        import time
        payload, cohort = fixture()
        upgraded, years = up.upgrade_years(payload, cohort)
        receipt = {"steps": [years], "changed_fields": len(years["changes"]),
                   "validation": {"after": {"findings": []}}}
        plan = service.UpgradePlan(None, Path("synthetic.iso"), upgraded, receipt)
        dialog = FranchiseUpgradeDialog(Path("source"))
        def finish():
            deadline = time.monotonic() + 5
            while dialog.worker.isRunning() and time.monotonic() < deadline:
                QTest.qWait(5)
            self.assertFalse(dialog.worker.isRunning())
            self.app.processEvents()
        with patch.object(service, "plan_upgrade", return_value=plan) as preview, \
                patch.object(service, "write_plan", return_value={}) as write:
            dialog.disc_edit.setText("synthetic.iso")
            self.assertFalse(dialog.write_button.isEnabled())
            dialog.preview_button.click()
            finish()
            preview.assert_called_once()
            write.assert_not_called()
            self.assertTrue(dialog.write_button.isEnabled())
            self.assertIn("Players with corrected experience: 2", dialog.details.toPlainText())
            dialog.disc_edit.setText("changed.iso")
            self.assertFalse(dialog.write_button.isEnabled())
            dialog.preview_button.click()
            finish()
            dialog.output_edit.setText("new-save")
            dialog.write_button.click()
            finish()
            write.assert_called_once_with(plan, Path("new-save"), Path("new-save.upgrade.json"))
            self.assertFalse(dialog.write_button.isEnabled())
            self.assertIn("Signed save written", dialog.details.toPlainText())
        dialog.deleteLater()


class CoachTests(unittest.TestCase):
    def test_identity_matched_shuffle_changes_only_body_and_portrait(self):
        source = with_coaches(fixture()[0], [("First", "Coach", 7, 7007),
                                            ("Second", "Coach", 29, 7029), ("Generated", "Coach", 50, 90)])
        target = disc_roster(with_coaches(fixture()[0], [("Second", "Coach", 49, 7034),
                                                      ("First", "Coach", 47, 7031)]))
        result, receipt = up.sync_coaches(source, target)
        self.assertEqual(len(receipt["changes"]), 4)
        self.assertEqual(receipt["unmatched_preserved"][0]["coach"], "Generated Coach")
        allowed = {0x84000 + i * 0xA8 + d for i in (0, 1) for d in (0x18, 0x19, 0x1A, 0x1B, 0x40, 0x41)}
        self.assertTrue(all(a == b or i in allowed for i, (a, b) in enumerate(zip(source, result))))
        self.assertEqual(struct.unpack_from("<H", result, 0x84040)[0], 7031)
        self.assertEqual(struct.unpack_from("<H", result, 0x84000 + 0xA8 + 0x40)[0], 7034)
        self.assertEqual(up.sync_coaches(result, target)[1]["changes"], [])

    def test_duplicate_named_coaches_refuse(self):
        payload = with_coaches(fixture()[0], [("First", "Coach", 7, 7007)] * 2)
        with self.assertRaisesRegex(up.UpgradeRefused, "duplicate coach"):
            up.sync_coaches(payload, disc_roster(payload))


class HairStyleTests(unittest.TestCase):
    """b778-hr3: a franchise keeps its own roster, so one started before hair styles (all +0x0D zero) showed stock
    hair on the v0.6.1 disc. The hair-styles migration copies the disc's style nibble by identity."""

    def disc_with_styles(self, payload, styles):
        body = bytearray(disc_roster(payload))
        target = sr.decode(bytes(body), preamble=0, reference_year=up.BASE_YEAR)
        for player, style in zip(target.players, styles):
            body[player.offset + up.HAIR_STYLE_OFFSET] = (body[player.offset + up.HAIR_STYLE_OFFSET] & 0xF0) | style
        return bytes(body)

    def test_older_franchise_gets_the_disc_styles_by_identity_and_nothing_else(self):
        source = bytearray(fixture()[0])
        players = sr.decode(bytes(source)).players
        first, second = players[:2]
        source[first.offset + 0x0D] = 0x50          # bits 4-7 are another field and must survive
        source = bytes(source)
        target = self.disc_with_styles(source, (4, 3))
        result, receipt = up.sync_hair_styles(source, target)
        self.assertEqual(result[first.offset + 0x0D], 0x54)
        self.assertEqual(result[second.offset + 0x0D] & 0x0F, 3)
        self.assertEqual([c["after"] for c in receipt["changes"]], [4, 3])
        changed = [i for i, (a, b) in enumerate(zip(source, result)) if a != b]
        self.assertEqual(changed, sorted({first.offset + 0x0D, second.offset + 0x0D}))
        self.assertTrue(receipt["outside_declared_fields_identical"])
        self.assertEqual(up.sync_hair_styles(result, target)[1]["changes"], [])   # idempotent

    def test_a_style_set_in_the_franchise_is_kept_and_zero_on_disc_never_clears(self):
        source = bytearray(fixture()[0])
        first, second = sr.decode(bytes(source)).players[:2]
        source[first.offset + 0x0D] = 7
        source[second.offset + 0x0D] = 6
        source = bytes(source)
        result, receipt = up.sync_hair_styles(source, self.disc_with_styles(source, (4, 0)))
        self.assertEqual(result, source)
        self.assertEqual(receipt["kept_user_styles"][0]["kept"], 7)
        self.assertEqual(receipt["changes"], [])

    def test_the_men_the_update_adds_get_their_awards_in_the_same_update(self):
        """hf812: awards came before the free agents, so a league from before the depth got them only from a second update."""
        source, order = fixture()[0], []
        names = ("upgrade_years", "sync_playbooks", "upgrade_team_history", "sync_coaches", "sync_coach_pool", "sync_coach_records",
                 "sync_hair_styles", "sync_honors", "sync_rookie_templates", "sync_free_agents", "sync_champions")

        def step(name):
            def run(payload, *_args, **_kwargs):
                order.append(name)
                return payload, {"operation": name, "changes": []}
            return run
        with tempfile.TemporaryDirectory() as td:
            folder = signed_folder(Path(td) / "source", source)
            disc = Path(td) / "disc.iso"
            disc.write_bytes(b"synthetic disc fingerprint")
            with patch.object(service, "load_disc", return_value=(source, {})), patch.multiple(
                    up, validate_save=lambda *_a: {}, **{name: step(name) for name in names}):
                plan = service.plan_upgrade(folder, disc, game_defaults=False)
        self.assertEqual(sorted(order), sorted(names))
        self.assertLess(order.index("sync_free_agents"), order.index("sync_honors"))
        self.assertEqual([row["operation"] for row in plan.receipt["steps"]], order)

    def test_hair_styles_is_a_command_and_part_of_upgrade(self):
        self.assertIn("hair-styles", service.COMMANDS)
        source = fixture()[0]
        target = self.disc_with_styles(source, (4,))
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = signed_folder(root / "source", source)
            disc = root / "disc.iso"
            disc.write_bytes(b"synthetic disc fingerprint")
            # the synthetic arena has no coaches, so the full Studio validation is covered by the tests above
            with patch.object(service, "load_disc", return_value=(target, {})), \
                    patch.object(up, "validate_save", return_value={}):
                plan = service.plan_upgrade(folder, disc, command="hair-styles")
            self.assertEqual([s["operation"] for s in plan.receipt["steps"]], ["hair_styles"])
            self.assertEqual(plan.receipt["changed_fields"], 1)
            first = sr.decode(source).players[0]
            self.assertEqual(plan.payload[first.offset + 0x0D] & 0x0F, 4)
        from mod_editor.gui.franchise_upgrade_dialog_qt import preview_text
        plan.receipt["validation"] = {"after": {"findings": []}}
        self.assertIn("Hair styles from the disc: 1 players", preview_text(plan))
        import tools.nfl2k5_franchise_upgrade as cli
        with self.assertRaises(SystemExit):
            cli.main(["no-such-command", "--input", "x", "--disc", "y", "--receipt", "z"])
        self.assertEqual(cli.COMMANDS, service.COMMANDS)


class PlaybookTests(unittest.TestCase):
    def test_all_teams_resolve_and_changed_choice_and_scheme_are_restored(self):
        payload, body, resources = book_fixture()
        roster = sr.decode(payload)
        edited = bytearray(payload)
        team = roster.teams[30]
        wrong_label = roster.tables["team_labels"].offset
        struct.pack_into("<i", edited, team.offset + 0x110, wrong_label - (team.offset + 0x110) + 1)
        struct.pack_into("<I", edited, team.offset + 0x150, 2)
        result, receipt = up.sync_playbooks(bytes(edited), body, resources)
        self.assertEqual(result, payload)
        self.assertEqual(len(receipt["teams"]), 32)
        self.assertEqual(len(receipt["changes"]), 2)
        self.assertEqual(receipt["teams"][30]["offense"], "TEN")
        self.assertEqual(receipt["teams"][30]["defense"], "TEN")
        self.assertEqual(up.sync_playbooks(result, body, resources)[1]["changes"], [])

    def test_missing_compiled_book_refuses(self):
        payload, body, resources = book_fixture()
        resources.pop(next(iter(resources)))
        with self.assertRaises(up.UpgradeRefused):
            up.sync_playbooks(payload, body, resources)


class ContainerTests(unittest.TestCase):
    def test_signed_copy_preserves_metadata_and_refuses_stale_input(self):
        payload, cohort = fixture()
        result, years = up.upgrade_years(payload, cohort)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = signed_folder(root / "source", payload)
            disc = root / "disc.iso"
            disc.write_bytes(b"synthetic disc fingerprint")
            container = service.load_container(source)
            plan = service.UpgradePlan(container, disc, result,
                                       {"disc_sha256": service.hash_file(disc), "steps": [years]})
            receipt = service.write_plan(plan, root / "copy", root / "receipt.json")
            written = service.load_container(root / "copy")
            self.assertTrue(written.verified)
            self.assertEqual(written.savegame, result)
            self.assertEqual(written.members["SaveMeta.xbx"], container.members["SaveMeta.xbx"])
            self.assertEqual((source / "SAVEGAME.DAT").read_bytes(), payload)
            self.assertFalse(receipt["dry_run"])
            (source / "SaveMeta.xbx").write_bytes(b"changed since preview")
            with self.assertRaisesRegex(up.UpgradeRefused, "changed since preview"):
                service.write_plan(plan, root / "copy2", root / "receipt2.json")
            self.assertFalse((root / "copy2").exists())
            self.assertFalse((root / "receipt2.json").exists())

    def test_failed_receipt_write_leaves_no_published_copy(self):
        """fx1 (review pr67 nit, r2-franchise MINOR 3): the receipt used to be written after the rename."""
        payload, cohort = fixture()
        result, years = up.upgrade_years(payload, cohort)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = signed_folder(root / "source", payload)
            disc = root / "disc.iso"
            disc.write_bytes(b"synthetic disc fingerprint")
            plan = service.UpgradePlan(service.load_container(source), disc, result,
                                       {"disc_sha256": service.hash_file(disc), "steps": [years]})
            with patch.object(service.json, "dumps", side_effect=OSError(28, "No space left on device")):
                with self.assertRaises(OSError):
                    service.write_plan(plan, root / "copy", root / "receipt.json")
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["disc.iso", "source"])
            with patch.object(Path, "rename", side_effect=OSError(5, "I/O error")):
                with self.assertRaises(OSError):
                    service.write_plan(plan, root / "copy", root / "receipt.json")
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["disc.iso", "source"])
            receipt = service.write_plan(plan, root / "copy", root / "receipt.json")
            on_disk = json.loads((root / "receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(on_disk["write"]["target"], str(root / "copy"))
            self.assertEqual(on_disk, json.loads(json.dumps(receipt)))
            self.assertTrue(service.load_container(root / "copy").verified)

    def test_loose_savegame_means_its_signed_folder(self):
        """fx1 (review r2-franchise MAJOR 2): Studio's Open dialog hands over SAVEGAME.DAT itself."""
        payload, _ = fixture()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = signed_folder(root / "source", payload)
            loose = rr.SaveContainer.load(source / "SAVEGAME.DAT")
            self.assertEqual(loose.kind, "loose")
            self.assertEqual(service.upgrade_source(loose.path), source)
            self.assertEqual(service.upgrade_source(source), source)
            self.assertEqual(len(service.load_container(service.upgrade_source(loose.path)).members), 4)
            from PyQt5.QtWidgets import QApplication
            app = QApplication.instance() or QApplication([])
            from mod_editor.gui.franchise_upgrade_dialog_qt import FranchiseUpgradeDialog
            dialog = FranchiseUpgradeDialog(loose.path)
            self.assertEqual(dialog.source, source)
            self.assertEqual(Path(dialog.output_edit.text()), root / "source-upgraded")
            dialog.plan = object()
            for text in ("", "   ", "/"):
                dialog.output_edit.setText(text)
                with patch.object(service, "write_plan") as write:
                    dialog._write()     # an empty field is a refusal, not an exception in the UI slot
                    write.assert_not_called()
                self.assertIn("Choose a new save folder", dialog.details.toPlainText())
            dialog.deleteLater()
            app.processEvents()

    def test_changed_disc_refuses_and_dry_run_never_writes_a_save(self):
        payload, _ = fixture()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = signed_folder(root / "source", payload)
            disc = root / "disc.iso"
            disc.write_bytes(b"current")
            plan = service.UpgradePlan(service.load_container(source), disc, payload,
                                       {"disc_sha256": service.hash_file(disc)})
            receipt = service.write_plan(plan, None, root / "preview.json")
            self.assertTrue(receipt["dry_run"])
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["disc.iso", "preview.json", "source"])
            disc.write_bytes(b"different")
            with self.assertRaisesRegex(up.UpgradeRefused, "disc changed"):
                service.write_plan(plan, root / "copy", root / "copy.json")
            self.assertFalse((root / "copy").exists())
            self.assertFalse((root / "copy.json").exists())

    def test_zip_export_path_guards_signature_and_type_refusals(self):
        payload, _ = fixture()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = signed_folder(root / "source", payload)
            for output, receipt in ((source / "copy", root / "r.json"),
                                    (root / "copy", source / "receipt.json"),
                                    (root / "copy", root / "copy/receipt.json")):
                with self.assertRaises(up.UpgradeRefused):
                    service.check_paths(source, root / "disc.iso", output, receipt)
            archive = root / "source.zip"
            with zipfile.ZipFile(archive, "w") as handle:
                for member in source.iterdir():
                    handle.writestr("UDATA/test/" + member.name, member.read_bytes())
            container = service.load_container(archive)
            service.write_copy(container, payload, root / "from-zip")
            self.assertEqual(service.load_container(root / "from-zip").members, container.members)
            (source / "TYPE").write_bytes("STG\0".encode("utf-16-le"))
            with self.assertRaisesRegex(up.UpgradeRefused, "TYPE"):
                service.load_container(source)
            (source / "EXTRA").write_bytes(bytes(20))
            with self.assertRaises(ValueError):
                service.load_container(source)



class RookieTemplates(unittest.TestCase):
    """b779-rf3: Franchise > Upgrade copies the disc's 68 class-generator templates (rating bytes) into the save."""

    def test_is_a_command_and_part_of_upgrade(self):
        self.assertIn("rookie-templates", service.COMMANDS)

    def test_refuses_a_save_without_the_68_templates(self):
        payload = fixture()[0]
        with self.assertRaises(up.UpgradeRefused):
            up.sync_rookie_templates(payload, disc_roster(payload))

    def test_real_franchise_gets_the_fitted_templates_and_nothing_else(self):
        from tests.nfl2k5_senior_bowl_fixture import SAVE_PATHS
        from mod_editor.core import nfl2k5_rookie_faces as rf
        if not SAVE_PATHS[0].is_file():
            raise unittest.SkipTest("private signed franchise evidence is absent")
        payload = SAVE_PATHS[0].read_bytes()
        disc = bytearray(disc_roster(payload))
        target = sr.decode(bytes(disc), preamble=0, reference_year=up.BASE_YEAR)
        templates = [p for p in target.players if p.pool == "secondary"]
        order = list(rr.RATING_BYTE_ORDER)
        for row in rf.load_templates()["templates"]:
            for name, value in row["ratings"].items():
                disc[templates[row["index"]].offset + 0x36 + order.index(name)] = value
        result, receipt = up.sync_rookie_templates(payload, bytes(disc))
        self.assertTrue(receipt["outside_declared_fields_identical"])
        self.assertGreater(len(receipt["changes"]), 500)
        roster = sr.decode(payload, base_year=up.BASE_YEAR)
        allowed = set()
        for player in roster.players:
            if player.pool == "secondary":
                allowed |= {player.offset + 0x36 + i for i, n in enumerate(order) if n not in up.TEMPLATE_STYLE}
        changed = {i for i, (a, b) in enumerate(zip(payload, result)) if a != b}
        self.assertTrue(changed and changed <= allowed, "only template rating bytes change; no player is touched")
        for player in roster.players:
            if player.pool != "secondary":
                self.assertEqual(result[player.offset:player.offset + 0x54], payload[player.offset:player.offset + 0x54])
        self.assertEqual(up.sync_rookie_templates(result, bytes(disc))[1]["changes"], [])   # idempotent

if __name__ == "__main__":
    unittest.main()
