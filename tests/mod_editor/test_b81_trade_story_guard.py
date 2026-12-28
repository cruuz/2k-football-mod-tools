"""b81: SportsCenter's trade story at 64 MB (nfl2k5_trade_story_guard).

The synthetic cases need nothing: a made-up program with the retail bytes of every place. The game's own code runs in
Unicorn with fixtures from the environment (copyrighted game data, never in the repository): NFL2K5_RETAIL_XBE (the retail
default.xbe), NFL2K5_B81_SC_XBE and NFL2K5_B81_SC_IMAGE as in test_b81_sportscenter_news, and, where there is one,
NFL2K5_B81_LITE_XBE and NFL2K5_B81_FULL_XBE (the programs of finished 64 MB and 128 MB discs, with or without the repair).
"""
from __future__ import annotations

import contextlib
from pathlib import Path
import os
import struct
import tempfile
import types
import unittest
from unittest import mock

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_sportscenter_news as sc
from mod_editor.core import nfl2k5_trade_story_guard as guard
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor import test_b81_sportscenter_news as news
from tests.mod_editor.test_mod_build_performance import SyntheticProject, synthetic_disc

ROOT = Path(__file__).resolve().parents[2]
BASE, HEADERS, CODE = 0x10000, 0x1000, 0x11000


def _made_up() -> bytes:
    """The smallest program with one code section that reaches every place, each with the game's own bytes."""
    size = max(va + len(old) for _l, va, old, _n in guard.sites()) - CODE + 64
    out = bytearray(HEADERS + size)
    out[:4] = b"XBEH"
    struct.pack_into("<I", out, 0x104, BASE)
    struct.pack_into("<I", out, 0x108, HEADERS)
    struct.pack_into("<I", out, 0x10C, HEADERS + size)
    struct.pack_into("<II", out, 0x11C, 22, BASE + 0x400)
    for i in range(22):                                       # the game's 22 sections, only the code has any bytes
        struct.pack_into("<5I", out, 0x400 + 56 * i, 0x16, CODE if not i else CODE + size, 0 if i else size, HEADERS, 0 if i else size)
    for _label, va, old, _new in guard.sites():
        out[va - BASE:va - BASE + len(old)] = old
    from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
    section = _sections(bytes(out))[0]
    out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    return bytes(out)


class PlacesTests(unittest.TestCase):
    def setUp(self):
        self.program = _made_up()

    def test_on_twice_and_off_again(self):
        self.assertEqual(guard.status(self.program), "retail")
        on, receipt = guard.apply(self.program)
        self.assertEqual((guard.status(on), receipt["status"], receipt["already_applied"]), ("applied", "applied", False))
        again, receipt = guard.apply(on)
        self.assertEqual((again, receipt["already_applied"], receipt["changed_bytes"]), (on, True, 0))
        self.assertEqual(guard.remove(on), self.program)

    def test_only_the_places_and_the_section_checksum_change(self):
        on, _receipt = guard.apply(self.program)
        places = set(range(0x400 + 36, 0x400 + 56))
        for _label, va, old, _new in guard.sites():
            places |= set(range(va - BASE, va - BASE + len(old)))
        self.assertLessEqual({i for i, (a, b) in enumerate(zip(self.program, on)) if a != b}, places)
        self.assertEqual(len(on), len(self.program))

    def test_a_foreign_or_mixed_program_is_refused(self):
        for _label, va, old, new in guard.sites():
            for raw in (b"\xcc" * len(old), new):
                bad = bytearray(self.program)
                bad[va - BASE:va - BASE + len(old)] = raw
                with self.subTest(va=hex(va), raw=raw.hex()):
                    self.assertEqual(guard.status(bytes(bad)), "foreign")
                    with self.assertRaises(guard.TradeStoryGuardError):
                        guard.apply(bytes(bad))
                    with self.assertRaises(guard.TradeStoryGuardError):
                        guard.remove(bytes(bad))
        self.assertEqual(guard.status(b"not a program"), "foreign")

    def test_every_new_place_was_filler_and_no_place_meets_another(self):
        spans = sorted((va, va + len(old)) for _l, va, old, _n in guard.sites())
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])))
        for label, _va, old, _new in guard.sites():
            if label in ("badge_check", "badge_entry") or "filler" in label:
                self.assertEqual(set(old), {0x90}, label)

    def test_the_places_are_free_in_the_full_build(self):
        import json
        table = json.loads((ROOT / "data/nfl2k5_cave_reservations.json").read_text(encoding="utf-8"))
        filler = [(va, va + len(old), label) for label, va, old, _new in guard.sites() if set(old) == {0x90}]
        self.assertEqual(len(filler), 4)
        own = []
        for span in table["spans"]:
            start, end = int(span["start"], 16), int(span["end"], 16)
            for a, b, label in filler:
                if start < b and a < end:
                    self.assertEqual(span["owner"], guard.OWNER, (label, span))
                    own.append((start, end))
        self.assertEqual(sorted(own), sorted((a, b) for a, b, _label in filler), "the step's own rows, and nobody else's")


class _LeftOut:
    """The optional step without a disc: keeps the error instead of putting the file back."""
    error = None

    def __init__(self, _receipt, _target, _progress, name):
        assert name == "trade_story_guard"

    def __enter__(self):
        return self

    def __exit__(self, kind, error, _trace):
        type(self).error = error
        return isinstance(error, Exception)


class BuildStepTests(unittest.TestCase):
    """mod_build._apply_trade_story_guard on a file that holds only a program."""

    def _run(self, payload, news_state="retail", ticked=True):
        box = {"xbe": payload, "writes": 0}
        plan = types.SimpleNamespace(console_memory=64, wants_xbe_patch=lambda: ticked)
        receipt = {"steps": [], "result": {}}

        def write(_target, data):
            box["xbe"], box["writes"] = bytes(data), box["writes"] + 1
        with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: box["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", write), \
                mock.patch.object(sc, "status", lambda _p: news_state):
            mod_build._apply_trade_story_guard(plan, "disc", "source", receipt, lambda *_: None)
        return box, receipt

    def test_a_build_without_the_news_page_gets_it_once(self):
        box, receipt = self._run(_made_up())
        self.assertEqual(guard.status(box["xbe"]), "applied")
        self.assertEqual(receipt["result"], {"trade_story_guard": "applied"})
        self.assertEqual([s["step"] for s in receipt["steps"]], ["trade_story_guard"])
        again, _receipt = self._run(box["xbe"])
        self.assertEqual((again["xbe"], again["writes"]), (box["xbe"], 0))

    def test_where_the_news_is_installed_nothing_happens(self):
        for state in ("applied", "previous"):
            box, receipt = self._run(_made_up(), state)
            self.assertEqual((box["xbe"], box["writes"], receipt), (_made_up(), 0, {"steps": [], "result": {}}))

    def test_a_build_that_leaves_the_program_alone_stays_the_source(self):
        box, receipt = self._run(_made_up(), ticked=False)
        self.assertEqual((box["xbe"], box["writes"], receipt), (_made_up(), 0, {"steps": [], "result": {}}))

    def test_the_step_is_known(self):
        self.assertIn("trade_story_guard", mod_build.OPTIONAL_STEPS)
        self.assertIn("trade_story_guard", build_steps.STEP_LABELS)
        self.assertIn("trade_story_guard", build_steps.KEPT)

    def test_a_foreign_program_is_left_as_it_is_with_a_note(self):
        bad = bytearray(_made_up())
        bad[0x2BFF00 - BASE] ^= 1
        with mock.patch.dict(os.environ, {build_steps.STRICT_ENV: "0"}), mock.patch.object(mod_build, "_optional", _LeftOut):
            box, receipt = self._run(bytes(bad), "foreign")
        self.assertEqual((box["xbe"], box["writes"], receipt["result"], receipt["steps"]), (bytes(bad), 0, {}, []))
        self.assertIsInstance(_LeftOut.error, guard.TradeStoryGuardError)



@unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE"), "no retail default.xbe")
class WholeBuildTests(unittest.TestCase):
    """The Studio's own two ways to a finished disc (build, build_with_project), with the game's own program on a small
    disc. A project build moves its private copy onto the target, so only the chosen disc can be compared with."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.shared = Path(folder.name)
        cls.retail = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        synthetic_disc(cls.shared / "retail.iso", cls.retail)
        # the small disc has no play books and no uniforms
        for patcher in (mock.patch.object(mod_build, "_check_playbook_scoring", return_value={"synthetic": True}),
                        mock.patch("mod_editor.core.nfl2k5_unc_bowl_uniforms.apply_to_image",
                                   return_value={"synthetic": True})):
            cls.enterClassContext(patcher)
        # a build of the game's own disc always writes the NFL Moments name; a disc that has it stays as it is
        with mock.patch.object(mod_build, "_apply_trade_story_guard"):
            mod_build.build(mod_build.BuildPlan(str(cls.shared / "retail.iso"), str(cls.shared / "built_once.iso")))
        cls.once = mod_build._xbe_bytes(cls.shared / "built_once.iso")
        synthetic_disc(cls.shared / "once.iso", cls.once)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def _build(self, chosen, project=False, **options):
        source, target = self.shared / chosen, self.folder / "built.iso"
        plan = mod_build.BuildPlan(str(source), str(target), **options)
        if project:
            service = SyntheticProject(source)
            receipt = mod_build.build_with_project(plan, service, None, None)
            self.assertEqual(service.calls, 1)
        else:
            receipt = mod_build.build(plan)
        return receipt, mod_build._xbe_bytes(target)

    def test_the_disc_built_once_has_no_repair_yet(self):
        self.assertNotEqual(self.once, self.retail)
        self.assertEqual(guard.status(self.once), "retail")

    def test_a_program_no_step_changes_stays_the_chosen_discs(self):
        for project in (False, True):                  # nothing ticked; a project with pictures only
            with self.subTest(project=project):
                (self.folder / "built.iso").unlink(missing_ok=True)
                receipt, program = self._build("once.iso", project)
                self.assertEqual(program, self.once)
                self.assertNotIn("trade_story_guard", receipt["result"])

    def test_the_games_own_disc_gets_it_with_the_name_every_build_writes(self):
        for project in (False, True):
            with self.subTest(project=project):
                (self.folder / "built.iso").unlink(missing_ok=True)
                receipt, program = self._build("retail.iso", project)
                self.assertEqual(program, guard.apply(self.once)[0])
                self.assertEqual(receipt["result"]["trade_story_guard"], "applied")

    def test_a_program_option_brings_the_repair(self):
        for project in (False, True):
            with self.subTest(project=project):
                (self.folder / "built.iso").unlink(missing_ok=True)
                receipt, program = self._build("once.iso", project, quick_long_release=True)
                self.assertEqual(guard.status(program), "applied")
                self.assertEqual(receipt["result"]["trade_story_guard"], "applied")

    def test_a_single_program_file_with_nothing_ticked_is_an_unchanged_copy(self):
        source, target = self.folder / "default.xbe", self.folder / "built.xbe"
        source.write_bytes(self.retail)
        receipt = mod_build.build(mod_build.BuildPlan(str(source), str(target)))
        self.assertEqual(target.read_bytes(), self.retail)
        self.assertEqual(receipt["outcome"]["status"], "unchanged")

    def test_a_chosen_disc_that_cannot_be_read_does_not_stop_the_step(self):
        receipt = {"steps": [], "result": {}, "left_out": []}
        built = self.folder / "default.xbe"
        built.write_bytes(self.retail)
        plan = types.SimpleNamespace(console_memory=64, wants_xbe_patch=lambda: False)
        mod_build._apply_trade_story_guard(plan, built, self.folder / "gone.xbe", receipt, lambda *_: None)
        self.assertEqual(built.read_bytes(), guard.apply(self.retail)[0])


@unittest.skipUnless(Path(os.environ.get("NFL2K5_V09_RELEASED_XBE", "") or "missing").is_file(), "no released v0.9 program")
class V09UpdateTests(unittest.TestCase):
    """The update of a v0.9 disc has its own way (_update_v09_disc): it always installs the news, whose page has the
    repairs, so the in-place ones never come beside it."""

    def test_the_update_repairs_the_story_with_the_news(self):
        box = {"xbe": Path(os.environ["NFL2K5_V09_RELEASED_XBE"]).read_bytes()}
        self.assertNotEqual(sc.status(box["xbe"]), "applied")
        plan = types.SimpleNamespace(console_memory=128, wants_xbe_patch=lambda: True)
        receipt = {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: box["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", lambda _t, data: box.update(xbe=bytes(data))):
            mod_build._apply_sportscenter_news_in_place("disc", receipt, lambda *_: None)
            updated = box["xbe"]
            self.assertEqual(sc.status(updated), "applied")
            mod_build._apply_trade_story_guard(plan, "disc", "source", receipt, lambda *_: None)
        self.assertEqual(box["xbe"], updated)
        self.assertNotIn("trade_story_guard", receipt["result"])

    def test_a_v09_update_never_reaches_the_step(self):
        plan = mod_build._ReleasedV09Update("source.iso", "target.iso")
        with mock.patch.object(mod_build, "_update_v09_disc", return_value={"update": True}) as update, \
                mock.patch.object(mod_build, "_apply_trade_story_guard") as step:
            self.assertEqual(mod_build._build(plan), {"update": True})
        update.assert_called_once()
        step.assert_not_called()


class NeighbourTests(unittest.TestCase):
    """MyCareer checks whole functions of the game, and other owners ask it: it must know itself beside the repair."""

    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE"), "no retail default.xbe")
    def test_mycareer_goes_in_before_or_after_the_repair(self):
        from mod_editor.core import nfl2k5_my_career_mode as mode
        retail = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        both = guard.apply(mode.apply(retail)[0])[0]
        self.assertEqual((mode.status(both), guard.status(both)), ("applied", "applied"))
        self.assertEqual(mode.apply(guard.apply(retail)[0])[0], both)

    @unittest.skipUnless(os.environ.get("NFL2K5_B81_FULL_XBE"), "no program of a finished 128 MB disc")
    def test_a_finished_disc_without_the_news(self):
        from mod_editor.core import nfl2k5_history_screen as history, nfl2k5_my_career_mode as mode
        both = guard.apply(sc.remove(Path(os.environ["NFL2K5_B81_FULL_XBE"]).read_bytes())[0])[0]
        self.assertEqual((mode.status(both), history.status(both)), ("applied", "applied"))


@unittest.skipUnless(news._have_unicorn(), "unicorn is not installed")
class TradeStoryTests(unittest.TestCase):
    """The game's own story, badges and news walk, on the retail program and on a finished 64 MB disc's."""

    @classmethod
    def setUpClass(cls):
        from tools import franchise_invariants as fi
        _path, cls.original = news._fixture("NFL2K5_B81_SC_XBE", news.CANDIDATE_SHA)
        image, _ = news._fixture("NFL2K5_B81_SC_IMAGE", news.IMAGE_SHA)
        cls.regions = fi.load_memory(image).regions
        cls.programs = {"retail": news._fixture("NFL2K5_RETAIL_XBE")[1]}
        if os.environ.get("NFL2K5_B81_LITE_XBE"):
            lite = news._fixture("NFL2K5_B81_LITE_XBE")[1]        # a released 64 MB disc has the repair: compare with it taken out
            cls.programs["finished 64 MB disc"] = guard.remove(lite) if guard.status(lite) == "applied" else lite
        cls.help = news.TradeSegmentAndLedgerTests("test_ledger_iterators_terminate_when_cursor_is_zero")

    def _machine(self, program):
        """The kept league in memory, the code section of ``program``."""
        from tests.nfl2k5_supersim_draft_fixture import Machine
        f = news._Franchise.__new__(news._Franchise)
        f.m = m = Machine(self.original, trace_writes=False)
        for lo, data in self.regions:
            if lo < 0x3000000:
                m.uc.mem_write(lo, data)
        code = next(s for s in XbeImage(program).sections if s.start == CODE)
        m.uc.mem_write(CODE, XbeImage(program).read(CODE, code.raw_size))
        m.uc.mem_map(0x02F00000, 0x10000)
        m.uc.ctl_flush_tb()
        return f

    def _each(self):
        for name, program in self.programs.items():
            on = guard.apply(program)[0]
            with self.subTest(program=name):
                yield self._machine(program), self._machine(on)

    def _story(self, f, rows, start=100):
        self.help._clear_ledger(f)
        self.help._write_rows(f, start, rows)
        f.m.call(0x21B1F0, ecx=0, budget=20_000_000)
        return [f.get(at) for at in (0xC12F68, 0xC12F70, 0xC12F74, 0xC12FA0, 0xC12FA4)]

    def test_every_badge_kind_with_and_without_a_player(self):
        from unicorn import UcError
        from unicorn.x86_const import UC_X86_REG_EIP
        for old, new in self._each():
            club = old.clubs()[0]
            man = old.roster(club)[0]
            for kind in (0, 1, 2, 3, 0xFFFFFFFF):
                for player in (0, 1, man):
                    if kind and not player:
                        with self.assertRaises(UcError):
                            self.help._call_badge(old, kind, player, club)
                        self.assertEqual(old.m.uc.reg_read(UC_X86_REG_EIP), 0x6C367 if kind == 1 else 0x6C241)
                        for high in (False, True):
                            self.assertEqual(self.help._call_badge(new, kind, player, club, hi_stack=high), (False, 12))
                    else:
                        self.assertTrue(self.help._call_badge(new, kind, player, club)[0], (kind, player))

    def test_the_badge_begins_as_the_game_s_own(self):
        """Every register and the stack at 0x6C0B6 are the same with and without the detour."""
        from unicorn import x86_const as x
        names = ("EAX", "EBX", "ECX", "EDX", "ESI", "EDI", "EBP", "ESP")
        for old, new in self._each():
            club = old.clubs()[0]
            man = old.roster(club)[0]
            for kind, player in ((0, 0), (0, man), (1, man), (2, man)):
                seen = []
                for f in (old, new):
                    for i, name in enumerate(names[:2] + names[4:7]):
                        f.m.reg(name, 0x1111 * (i + 1))
                    self.assertTrue(self.help._call_badge(f, kind, player, club)[0])
                    esp = f.m.reg("ESP")
                    seen.append(([f.m.uc.reg_read(getattr(x, "UC_X86_REG_" + n)) for n in names], bytes(f.m.uc.mem_read(esp, 32))))
                self.assertEqual(seen[0], seen[1])

    def test_the_story_with_picks_on_one_side_and_with_two_men(self):
        for old, new in self._each():
            a, b = old.clubs()[:2]
            p, q = old.roster(a)[0], old.roster(b)[0]
            pick, last = 4 << 5, 1 << 31
            for rows, men in (([(7, p, a), (7 | pick | last, 0, b)], (p, 0)),
                              ([(7 | pick, 0, a), (7 | last, q, b)], (0, q)),
                              ([(7 | pick, 0, a), (7 | pick | last, 0, b)], (0, 0)),
                              ([(7, p, a), (7 | last, q, b)], (p, q))):
                before, after = self._story(old, rows), self._story(new, rows)
                self.assertEqual(before, after)
                self.assertEqual(after, [1, a, men[0], b, men[1]])
                for kind, man, club in ((0, men[1], a), (1, men[1], a), (2, men[1], a), (0, men[0], b), (1, men[0], b), (2, men[0], b)):
                    drawn, taken = self.help._call_badge(new, kind, man, club)
                    self.assertEqual((drawn, taken), (True, 0) if man or not kind else (False, 12))

    def test_the_best_of_several_trades_in_a_week(self):
        for old, new in self._each():
            clubs = old.clubs()
            men = sorted(((old.m.call(0xE6670, ecx=p, budget=2_000_000), p, i) for i in range(6) for p in old.roster(clubs[i])[:5]))
            low = men[0]
            high = next(m for m in reversed(men) if m[2] != low[2])
            middle = next(m for m in men if low[0] < m[0] < high[0] and m[2] not in (low[2], high[2]))
            trade = lambda m: [(7, m[1], clubs[m[2]]), (7 | (5 << 5) | (1 << 31), 0, clubs[m[2] + 6])]
            two = self._story(new, trade(low) + trade(high), 300)
            self.assertEqual(two[1:3], [clubs[high[2]], high[1]])
            three = trade(middle) + trade(low) + trade(high)
            self.assertEqual(self._story(old, three, 300)[2], middle[1])          # the game loses the third
            self.assertEqual(self._story(new, three, 300)[1:], [clubs[high[2]], high[1], clubs[high[2] + 6], 0])

    def test_the_walk_through_the_news_ends_at_the_ring_s_end(self):
        for old, new in self._each():
            for f in (old, new):
                self.help._clear_ledger(f)
                for at, value in ((news.THIS_WINDOW, 580), (news.LAST_WINDOW, 560), (news.CURSOR, 0)):
                    f.m.put(at, value)
            with self.assertRaisesRegex(AssertionError, "instruction budget exhausted"):
                old.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000)
            self.assertEqual(new.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000), 0)
            for slot in (580, 599):
                self.help._clear_ledger(new)
                at = news.LEDGER + 12 * slot
                new.m.uc.mem_write(at, struct.pack("<III", 7 | (1 << 31), 0, 0x164457C))
                self.assertEqual(new.m.call(0x2BFED0, ecx=7, edx=0, budget=200_000), at)
                self.assertEqual(new.m.call(0x2BFF40, ecx=at, budget=200_000), 0)

    def test_the_news_after_the_guard_is_the_news_alone(self):
        """A 128 MB build over a program that has the guard: the build takes it off first (mod_build._apply_sportscenter_news)."""
        from mod_editor.core import nfl2k5_sim_rb_injuries as rb
        base = rb.apply(self.original)[0]
        alone = sc.apply(base)[0]
        for source in (base, guard.apply(base)[0]):
            box, receipt = {"xbe": source}, {"steps": [], "result": {}}
            plan = types.SimpleNamespace(console_memory=128, season_2026=True, modern_injured_reserve=False)
            with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: box["xbe"]), \
                    mock.patch.object(mod_build, "_optional", lambda *_a: contextlib.nullcontext()), \
                    mock.patch.object(mod_build, "_write_xbe_bytes", lambda _t, data: box.update(xbe=bytes(data))):
                mod_build._apply_sportscenter_news(plan, "disc", receipt, lambda *_: None)
                mod_build._apply_trade_story_guard(plan, "disc", "source", receipt, lambda *_: None)
            self.assertEqual(box["xbe"], alone)
            self.assertEqual([s["step"] for s in receipt["steps"]], ["sportscenter_news"])

    def test_every_other_walk_is_the_game_s_own(self):
        """Both walks, every window, over a ring with news here and there: the same entries in the same order."""
        for old, new in self._each():
            for start, last, cursor in ((100, 80, 140), (595, 580, 5), (590, 570, 1), (0, 0, 12), (12, 0, 12), (599, 598, 2)):
                for window in (0, 1, 2):
                    found = []
                    for f in (old, new):
                        self.help._clear_ledger(f)
                        for slot in (0, 3, 4, 9, 85, 101, 139, 140, 575, 596, 599):
                            f.m.uc.mem_write(news.LEDGER + 12 * slot, struct.pack("<III", 7 | (1 << 31), 0, 0x164457C))
                        for at, value in ((news.THIS_WINDOW, start), (news.LAST_WINDOW, last), (news.CURSOR, cursor)):
                            f.m.put(at, value)
                        at, seen = f.m.call(0x2BFED0, ecx=7, edx=window, budget=200_000), []
                        while at and len(seen) < 20:
                            seen.append((at - news.LEDGER) // 12)
                            at = f.m.call(0x2BFF40, ecx=at, edx=window, budget=200_000)
                        found.append(seen)
                    self.assertEqual(found[0], found[1], (start, last, cursor, window))


if __name__ == "__main__":
    unittest.main()
