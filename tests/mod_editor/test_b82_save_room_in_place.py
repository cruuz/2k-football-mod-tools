"""The room check before a league is saved over an older one, in the builds without franchise history (nfl2k5_save_room).

The larger roster, MyCareer and the Player Progress screen let the save list load older, smaller leagues. The game's own
FUN_0016BE80 runs in Unicorn on such programs, first without the check (the old league is lost), then with it.
"""
from __future__ import annotations

import contextlib
import functools
import json
import os
import struct
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_franchise_autosave as autosave
from mod_editor.core import nfl2k5_franchise_footer as footer
from mod_editor.core import nfl2k5_k128 as k128
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_player_progress_screen as progress
from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_arena_growth as growth
from mod_editor.core import nfl2k5_save_room as room
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.mod_editor.test_b82_save_room import LEAGUE, LITE, SLOT, SaveRoomCases, blocks
from tests.mod_editor.test_mod_build_performance import SyntheticProject, synthetic_disc
from tests.nfl2k5_my_career_fixture import HAVE_UC, XBE

ROOT = Path(__file__).resolve().parents[2]
ROSTER = arena.save_size()                             # a league with the larger roster
V078 = arena.save_size(arena.LEGACY_CAPACITY_ARENA_SIZE)
GAME = unittest.skipUnless(XBE.is_file(), "the pinned USA retail XBE is required")


@functools.lru_cache(maxsize=None)
def program(name):
    """The three ways to a widened save list without the footer, and what such a build has beside them."""
    retail = XBE.read_bytes()
    if name == "retail":
        return retail
    if name == "roster":                                                   # Basic with our rosters
        base = space.apply(retail, (*k128.REQUESTS, *growth.REQUESTS, *autosave.REQUESTS), scaleout=True)[0]
        base = k128.apply(base, roster_heap=True, require=True)[0]
        return growth.apply(base, reserves_16=False, created_teams_extra=0, capacity=True)[0]
    if name == "roster and MyCareer":
        base = space.apply(retail, (*k128.REQUESTS, *growth.REQUESTS, *mode.REQUESTS, *autosave.REQUESTS), scaleout=True)[0]
        base = mode.apply(k128.apply(base, roster_heap=True, require=True)[0])[0]
        return growth.apply(base, reserves_16=False, created_teams_extra=0, capacity=True)[0]
    assert name == "Player Progress"
    base = space.apply(retail, (*progress.REQUESTS, *autosave.REQUESTS), scaleout=True)[0]
    return progress.apply(base)[0]


WIDENED = ("roster", "roster and MyCareer", "Player Progress")


class Plain:
    """The program's bytes and nothing else; every service is a stub of SaveRoomCases.unit."""

    STACK, STOP, BODIES = 0x3008000, 0x3100000, 0x2200000

    def __init__(self, payload):
        import unicorn as u
        from unicorn import x86_const as x
        self.x, self.u, self.hooks = x, u, {}
        self.uc = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32)
        image = XbeImage(payload)
        self.uc.mem_map(0x10000, 0x1700000 - 0x10000)
        for s in image.sections:
            if s.raw_size:
                self.uc.mem_write(s.start, image.read(s.start, s.raw_size))
        for at, size in ((self.BODIES, 0x10000), (0x3000000, 0x10000), (self.STOP, 0x1000), (0x80000000, 0x1000)):
            self.uc.mem_map(at, size)

    def close(self):
        self.uc = None

    def get(self, va):
        return struct.unpack("<I", self.uc.mem_read(va, 4))[0]

    def put(self, va, value):
        self.uc.mem_write(va, struct.pack("<I", value & 0xFFFFFFFF))

    def reg(self, name, value=None):
        at = getattr(self.x, "UC_X86_REG_" + name)
        return self.uc.reg_read(at) if value is None else self.uc.reg_write(at, value)

    def ret(self, value=0, pop=0):
        sp = self.reg("ESP")
        self.reg("EIP", self.get(sp)), self.reg("ESP", sp + 4 + pop), self.reg("EAX", value)

    def replace_stub(self, va, action):
        if va in self.hooks:
            self.uc.hook_del(self.hooks.pop(va))
        self.hooks[va] = self.uc.hook_add(self.u.UC_HOOK_CODE, lambda *_: action(), begin=va, end=va)

    def call(self, entry, *, args=(), budget=200_000, **registers):
        for i, value in enumerate((self.STOP, *args)):
            self.put(self.STACK + 4 * i, value)
        given = dict(EAX=0, ECX=0, EDX=0, EBX=0x11111111, ESI=0x22222222, EDI=0x33333333, EBP=0x44444444, ESP=self.STACK, EFLAGS=0x202)
        given.update({k.upper(): v for k, v in registers.items()})
        for name, value in given.items():
            self.reg(name, value)
        self.uc.emu_start(entry, self.STOP, count=budget)
        assert self.reg("EIP") == self.STOP, hex(self.reg("EIP"))
        return self.reg("EAX")


@unittest.skipUnless(HAVE_UC, "Unicorn is required")
@GAME
class GameTests(SaveRoomCases, unittest.TestCase):
    """The cases of the footer's check that do not depend on its own sizes are asked again on each of the three programs."""

    # SaveRoomCases' own tests speak of the footer's sizes; test_b82_save_room runs them
    for _name in [n for n in vars(SaveRoomCases) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    payload = None

    def machine(self):
        m = Plain(self.payload)
        self.addCleanup(m.close)
        return m

    def sizes(self, name):
        """(older leagues the list lets in, the size this build writes, the roster's size)."""
        if name == "Player Progress":
            return (LITE,), LITE + progress.FOOTER_SIZE, 0x91000
        return (LITE, V078), ROSTER, arena.CAPACITY_ARENA_SIZE

    def saved(self, old, new, free, size, kind=LEAGUE, old_kind=LEAGUE):
        m = self.machine()
        self.unit(m, free=free, saves={SLOT: (old_kind, old)}, arena=size)
        return self.save(m, size=new, kind=kind)

    def test_the_old_league_is_lost_without_and_stays_with_the_check(self):
        for name in WIDENED:
            olds, new, size = self.sizes(name)
            for old in olds:
                needed = blocks(new) - blocks(old)
                self.assertGreater(needed, 1)
                for free in (0, 1, needed - 1, needed, needed + 1):
                    with self.subTest(program=name, old=old, free=free):
                        self.payload = program(name)
                        self.assertEqual(self.saved(old, new, free, size), (True, ["old save deleted"]))     # the loss
                        self.payload = room.apply(program(name))[0]
                        expected = ((True, ["old save deleted"]) if free >= needed else
                                    (False, [("refused, blocks missing", needed - free)]))
                        self.assertEqual(self.saved(old, new, free, size), expected)

    def test_the_same_size_needs_no_free_block(self):
        for name in WIDENED:
            olds, new, size = self.sizes(name)
            self.payload = room.apply(program(name))[0]
            for old, now in ((new, new), (olds[0], olds[0]), (olds[0], olds[0] + 1)):       # the last: the same blocks
                with self.subTest(program=name, old=old, now=now):
                    self.assertEqual(self.saved(old, now, 0, size), (True, ["old save deleted"]))

    def test_every_other_question_has_the_old_answer(self):
        """The place itself, for every type of save on the unit and every type written over it."""
        for name in WIDENED:
            olds, new, size = self.sizes(name)
            self.payload = room.apply(program(name))[0]
            m, answers = self.machine(), set()
            for old_kind in range(11):
                for old in (0, 16, *olds, new, new + 16):
                    self.unit(m, free=0, saves={SLOT: (old_kind, old)}, arena=size)
                    original = m.call(0x16AB70, eax=SLOT)
                    for kind in range(11):
                        for now in (*olds, new):
                            got = self.ask(m, room.FIRST, now, kind)
                            larger = old_kind == kind == LEAGUE and old < now
                            self.assertEqual(got, 1 if larger else original, (name, old_kind, old, kind, now))
                            answers.add((larger, original))
            self.assertEqual(answers, {(False, 0), (False, 1), (True, 0), (True, 1)})

    def test_the_games_own_list_never_loses_one(self):
        self.payload = program("retail")
        for free, expected in ((3, [("refused, blocks missing", 1)]), (4, ["old save deleted"])):
            self.assertEqual(self.saved(LITE - 4 * 16384, LITE, free, 0x91000)[1], expected)


@GAME
class PlacesTests(unittest.TestCase):
    def test_wanted_where_the_list_is_widened_and_nobody_asks(self):
        self.assertFalse(room.wanted(program("retail")))
        for name in WIDENED:
            with self.subTest(program=name):
                self.assertTrue(room.wanted(program(name)))
                self.assertFalse(room.wanted(room.apply(program(name))[0]))

    def test_on_twice_and_off_again(self):
        for name in WIDENED:
            base = program(name)
            on, receipt = room.apply(base)
            self.assertEqual((room.status(base), room.status(on), receipt["already_applied"]), ("retail", "applied", False))
            self.assertEqual(room.apply(on)[0], on)
            self.assertEqual(room.remove(on), base)
            self.assertEqual(len(on), len(base))

    def test_a_foreign_or_mixed_program_is_refused(self):
        base = program("retail")
        image = XbeImage(base)
        for _label, va, old, new in room.sites():
            for raw in (b"\xcc" * len(old), new):
                bad = bytearray(base)
                at = image.offset(va, len(old))
                bad[at:at + len(old)] = raw
                self.assertEqual(room.status(bytes(bad)), "foreign")
                for step in (room.apply, room.remove):
                    with self.assertRaises(room.SaveRoomError):
                        step(bytes(bad))

    def test_the_filler_is_free_in_the_full_build(self):
        table = json.loads((ROOT / "data/nfl2k5_cave_reservations.json").read_text(encoding="utf-8"))
        filler = [(va, va + len(old)) for _label, va, old, _new in room.sites() if set(old) == {0x90}]
        self.assertEqual(len(filler), 3)
        own = []
        for span in table["spans"]:
            for a, b in filler:
                if int(span["start"], 16) < b and a < int(span["end"], 16):
                    self.assertEqual(span["owner"], room.OWNER, span)
                    own.append((int(span["start"], 16), int(span["end"], 16)))
        self.assertEqual(sorted(own), sorted(filler), "the step's own rows, and nobody else's")

    def test_the_owners_around_it_know_it_in_either_order(self):
        """Auto Save checks the whole of FUN_0016BE80; the others check the save list and their own places."""
        for name, owners in (("roster", (growth, k128)), ("roster and MyCareer", (growth, k128, mode)), ("Player Progress", (progress,))):
            with self.subTest(program=name):
                base = program(name)
                expected = [o.status(base) for o in owners]
                self.assertNotIn("foreign", expected)
                self.assertEqual([o.status(room.apply(base)[0]) for o in owners], expected)
                if mode in owners:
                    first = room.apply(autosave.apply(base)[0])[0]
                    self.assertEqual(autosave.apply(room.apply(base)[0])[0], first)
                    self.assertEqual([o.status(first) for o in (*owners, autosave, room)], [*expected, "applied", "applied"])

    def test_the_footer_takes_its_place(self):
        """A build with franchise history over a disc that was built without it."""
        source = program("roster and MyCareer")
        plan = types.SimpleNamespace(franchise_history=True, k128_memory=True, k128_roster_heap=True, season_2026=False)
        programs = []
        for payload in (source, room.apply(source)[0]):
            box, receipt = {"xbe": payload}, {"steps": [], "result": {}}
            with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: box["xbe"]), \
                    mock.patch.object(mod_build, "_write_xbe_bytes", lambda _t, data: box.update(xbe=bytes(data))):
                mod_build._apply_franchise_history(plan, "disc", receipt, lambda *_: None)
            self.assertEqual(footer.status(box["xbe"]), "applied")
            self.assertFalse(room.wanted(box["xbe"]))
            programs.append(box["xbe"])
        self.assertEqual(*programs)


@GAME
class AutoSaveTests(unittest.TestCase):
    """Auto Save beside the same owners. It took their places in the save list and the league's load for MyCareer's and read
    "foreign" without MyCareer, although the disc was right; a program that had them first was refused."""

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def both(name):
        """(the owners, Auto Save last, Auto Save first)"""
        steps, requests = [], [*k128.REQUESTS, *autosave.REQUESTS]
        if name != "Player Progress":
            steps.append(AutoSaveTests.grow), requests.extend(growth.REQUESTS)
        if name != "roster":
            steps.append(AutoSaveTests.follow), requests.extend(progress.REQUESTS)
        base = k128.apply(space.apply(XBE.read_bytes(), requests, scaleout=True)[0], roster_heap=True, require=True)[0]
        last, first = base, autosave.apply(base)[0]
        for step in steps:
            last, first = step(last), step(first)
        return last, autosave.apply(last)[0], first

    @staticmethod
    def grow(payload):
        return growth.apply(payload, reserves_16=False, created_teams_extra=0, capacity=True)[0]

    @staticmethod
    def follow(payload):
        return progress.apply(payload)[0]

    @staticmethod
    def seal(program_bytes):
        for s in _sections(program_bytes):
            program_bytes[s.header_offset + 36:s.header_offset + 56] = section_digest(program_bytes, s)

    def test_in_either_order_and_with_the_check(self):
        for name, owners in (("roster", (growth, k128)), ("Player Progress", (progress,)), ("both", (growth, k128, progress))):
            with self.subTest(program=name):
                without, last, first = self.both(name)
                self.assertEqual(last, first)
                self.assertEqual(autosave.status(without), "retail")
                self.assertEqual([o.status(last) for o in (*owners, autosave)], [*(o.status(without) for o in owners), "applied"])
                self.assertNotIn("foreign", [o.status(last) for o in owners])
                self.assertEqual(autosave.apply(last)[0], last)
                with_check = room.apply(last)[0]
                self.assertEqual([m.status(with_check) for m in (autosave, room)], ["applied", "applied"])

    def test_beside_the_footer(self):
        """Franchise history without MyCareer: the roster keeps its own two places."""
        plan = types.SimpleNamespace(franchise_history=True, k128_memory=True, k128_roster_heap=True, season_2026=False)
        box, receipt = {"xbe": self.both("roster")[1]}, {"steps": [], "result": {}}
        with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: box["xbe"]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", lambda _t, data: box.update(xbe=bytes(data))):
            mod_build._apply_franchise_history(plan, "disc", receipt, lambda *_: None)
        self.assertEqual([m.status(box["xbe"]) for m in (footer, growth, autosave)], ["applied"] * 3)

    def test_a_changed_or_missing_place_stays_foreign(self):
        for name in ("roster", "Player Progress"):
            built = self.both(name)[1]
            places = autosave._save_companions_without_career(built)
            self.assertEqual(len(places), 2 if name == "roster" else 4)
            for label, va, before, after in places:
                if label == "capacity_load_size":               # the game's own call there is the roster owner's fault, not Auto Save's
                    before = after[:4] + bytes([after[4] ^ 0x40])
                for raw in (before, after[:-1] + bytes([after[-1] ^ 1]), after[:1] + bytes([after[1] ^ 1]) + after[2:]):
                    bad = bytearray(built)
                    at = XbeImage(built).offset(va, len(raw))
                    bad[at:at + len(raw)] = raw
                    self.seal(bad)
                    with self.subTest(program=name, place=label, raw=raw.hex()):
                        self.assertEqual(autosave.status(bytes(bad)), "foreign")

    def test_their_bytes_without_their_owner_stay_foreign(self):
        """The same jumps in the game's own program."""
        for name in ("roster", "Player Progress"):
            for label, va, before, after in autosave._save_companions_without_career(self.both(name)[1]):
                if va == 0x16ABCF:
                    continue                                    # not one of Auto Save's places; the code of the roster needs it
                bad = bytearray(program("retail"))
                at = XbeImage(bytes(bad)).offset(va, len(after))
                bad[at:at + len(after)] = after
                self.seal(bad)
                with self.subTest(program=name, place=label):
                    self.assertEqual(autosave.status(bytes(bad)), "foreign")

    def test_with_mycareer_these_places_are_mycareers(self):
        self.assertEqual(autosave._save_companions_without_career(program("roster and MyCareer")), [])


class _LeftOut:
    """The optional step without a disc: keeps the error instead of putting the file back."""
    error = None

    def __init__(self, _receipt, _target, _progress, name):
        assert name == "save_room"

    def __enter__(self):
        return self

    def __exit__(self, kind, error, _trace):
        type(self).error = error
        return isinstance(error, Exception)


@GAME
class BuildStepTests(unittest.TestCase):
    """mod_build._apply_save_room on a program alone."""

    def run_step(self, payload, ticked=True):
        box = {"xbe": payload, "writes": 0}
        receipt = {"steps": [], "result": {}}

        def write(_target, data):
            box["xbe"], box["writes"] = bytes(data), box["writes"] + 1
        with mock.patch.object(mod_build, "_xbe_bytes", lambda _t: box["xbe"]), mock.patch.object(mod_build, "_write_xbe_bytes", write):
            mod_build._apply_save_room(types.SimpleNamespace(wants_xbe_patch=lambda: ticked), "disc", "source", receipt, lambda *_: None)
        return box["xbe"], box["writes"], receipt

    def test_each_widened_program_gets_it_once(self):
        for name in WIDENED:
            built, writes, receipt = self.run_step(program(name))
            self.assertEqual((room.status(built), writes, receipt["result"]), ("applied", 1, {"save_room": "applied"}))
            self.assertEqual(self.run_step(built), (built, 0, {"steps": [], "result": {}}))

    def test_the_games_own_list_and_an_untouched_disc_stay(self):
        for payload, ticked in ((program("retail"), True), (program("roster"), False)):
            self.assertEqual(self.run_step(payload, ticked), (payload, 0, {"steps": [], "result": {}}))

    def test_the_finished_discs_stay(self):
        """Not one byte of the released programs: the 64 MB list is the game's own, the full build has the footer's check."""
        for name in ("NFL2K5_B81_LITE_XBE", "NFL2K5_B81_FULL_XBE"):
            if not os.environ.get(name):
                continue
            payload = Path(os.environ[name]).read_bytes()
            if "FULL" in name:
                payload = footer.apply(payload)[0]
            with self.subTest(name):
                self.assertEqual(self.run_step(payload), (payload, 0, {"steps": [], "result": {}}))

    def test_a_foreign_program_is_left_as_it_is_with_a_note(self):
        bad = bytearray(program("roster"))
        bad[XbeImage(bytes(bad)).offset(room.SECOND, 1)] ^= 1
        with mock.patch.object(mod_build, "_optional", _LeftOut):
            self.assertEqual(self.run_step(bytes(bad)), (bytes(bad), 0, {"steps": [], "result": {}}))
        self.assertIsInstance(_LeftOut.error, room.SaveRoomError)

    def test_the_step_is_known(self):
        self.assertIn("save_room", mod_build.OPTIONAL_STEPS)
        self.assertIn("save_room", build_steps.STEP_LABELS)
        self.assertIn("save_room", build_steps.KEPT)


@GAME
class WholeBuildTests(unittest.TestCase):
    """The Studio's own two ways to a finished disc, with the game's own program on a small disc."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patcher in (mock.patch.object(mod_build, "_check_playbook_scoring", return_value={"synthetic": True}),
                        mock.patch("mod_editor.core.nfl2k5_unc_bowl_uniforms.apply_to_image", return_value={"synthetic": True})):
            self.enterContext(patcher)
        synthetic_disc(self.folder / "retail.iso", program("retail"))

    def build(self, project, **options):
        source, target = self.folder / "retail.iso", self.folder / "built.iso"
        with contextlib.suppress(FileNotFoundError):
            target.unlink()
        plan = mod_build.BuildPlan(str(source), str(target), **options)
        receipt = mod_build.build_with_project(plan, SyntheticProject(source), None, None) if project else mod_build.build(plan)
        return receipt, mod_build._xbe_bytes(target)

    def test_player_progress_alone_brings_it(self):
        for project in (False, True):
            with self.subTest(project=project):
                receipt, built = self.build(project, player_progress=True)
                self.assertEqual((room.status(built), receipt["result"]["save_room"]), ("applied", "applied"))
                self.assertEqual(progress.status(built), "applied")

    def test_auto_save_beside_player_progress_reads_right(self):
        for project in (False, True):
            with self.subTest(project=project):
                _receipt, built = self.build(project, player_progress=True, franchise_autosave=True)
                self.assertEqual([m.status(built) for m in (autosave, progress, room)], ["applied"] * 3)

    def test_with_franchise_history_the_footer_does_it(self):
        receipt, built = self.build(False, player_progress=True, franchise_history=True)
        self.assertEqual(footer.status(built), "applied")
        self.assertNotIn("save_room", receipt["result"])

    def test_without_an_owner_of_the_list_nothing_comes(self):
        receipt, built = self.build(False, quick_long_release=True)
        self.assertEqual(room.status(built), "retail")
        self.assertNotIn("save_room", receipt["result"])


if __name__ == "__main__":
    unittest.main()
