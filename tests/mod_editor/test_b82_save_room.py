"""A league saved over an older, smaller one on a nearly full unit: the old save stays when the new one has no room.

The game asks FUN_0016AB70 whether the old save has another size (0x16BEBD) and compares the free blocks only then. Our
save-list admission answers "same size" for every league that can be loaded, so an old league was deleted before the
new, larger one had room. The game's own FUN_0016BE80 runs here in Unicorn with a small storage unit of our own: its
free blocks, the size of the saves on it, the window with the missing blocks and the delete are what is checked.
"""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_franchise_extension as ext  # noqa: E402
from mod_editor.core import nfl2k5_franchise_footer as footer  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from tests.mod_editor.test_nfl2k5_franchise_footer_transaction import _compose  # noqa: E402
from tests.nfl2k5_my_career_fixture import XBE, HAVE_UC, draft_save  # noqa: E402

BLOCK = 16384
LEAGUE, SLOT = 9, 2
LITE, V09, FULL = 720_044, 987_836, 1_086_124      # a 64 MB (or v0.7) league, a v0.9 one, this release's
SLOTS = 0xBDC1C8                                   # 24 bytes a slot: blocks on the unit, file size, name, type
FULL_XBE = os.environ.get("NFL2K5_B81_FULL_XBE", "")


def blocks(size):
    """What a save of this many bytes takes: its file, and four blocks for the name, the picture and the signature."""
    return -(-size // BLOCK) + 4


class SaveRoomCases:
    """The same questions to a composed program and to a finished 128 MB disc's."""

    def machine(self):
        from tests.nfl2k5_my_career_mode_fixture import Machine
        m = Machine(self.payload)
        self.addCleanup(m.close)
        return m

    def unit(self, m, *, free, saves, arena=0xCA000):
        """A storage unit with ``free`` blocks and ``saves`` = {slot: (type, bytes)}; the game's own arithmetic on it."""
        table, unit, services, size_of = m.BODIES + 0x8000, m.BODIES + 0x8100, m.BODIES + 0x8400, 0x80000200
        m.uc.mem_write(table, bytes(0x100))
        m.uc.mem_write(unit, bytes(0x200))
        m.put(0xB72808, arena)                                            # the roster's size, which the admission reads
        m.put(0xBDBDBC, table)
        m.put(0xBDBDB8, 0)
        m.put(0xBDBDB4, 1)
        m.put(table, unit)
        m.put(table + 8, 1)
        m.put(table + 0x1C, 8)
        m.put(unit + 8, free * BLOCK)
        m.put(unit + 0x14, BLOCK)
        m.put(unit + 0x188, services)
        m.put(services + 0x38, size_of)
        for slot, (kind, size) in saves.items():
            m.uc.mem_write(SLOTS + 24 * slot, struct.pack("<4I", blocks(size) * BLOCK, size, m.BODIES + 0x8800, kind))
        m.seen = []
        m.replace_stub(size_of, lambda: m.ret(blocks(m.reg("EDX")) * BLOCK, pop=4))
        for va, pop in ((0x16A5F0, 0), (0x30AB0, 0), (0x3A790, 0), (0x3A750, 0), (0x4A400, 4)):
            m.replace_stub(va, lambda pop=pop: m.ret(pop=pop))
        m.replace_stub(0x14E440, lambda: m.ret(2, pop=24))                # every window is answered with "yes"
        m.replace_stub(0x3B4B0, lambda: (m.seen.append("old save deleted"), m.ret(pop=8)))

        def failed():
            m.seen.append(("refused, blocks missing", m.get(m.reg("ESP") + 8)))
            m.ret(pop=8)
        m.replace_stub(0x16BD70, failed)

    def save(self, m, *, size, kind=LEAGUE, slot=SLOT):
        """FUN_0016BE80 as FUN_0016E3F0 calls it. Returns (goes on to write, what happened)."""
        name = m.BODIES + 0x8800
        saved = dict(ebx=0x1234567, esi=0x7654321)
        answer = m.call(0x16BE80, ecx=slot, eax=size, args=(kind, 0, name, name, 0, 0), budget=200_000, **saved)
        self.assertEqual({k: m.reg(k.upper()) for k in saved}, saved)
        self.assertEqual((m.reg("EDI"), m.reg("EBP")), (0x33333333, 0x44444444))
        return bool(answer), m.seen

    def over(self, old, new, free, **kw):
        m = self.machine()
        self.unit(m, free=free, saves={SLOT: (LEAGUE, old)})
        return self.save(m, size=new, **kw)

    def test_a_larger_league_needs_its_blocks_before_the_old_one_goes(self):
        for old in (V09, LITE):
            needed = blocks(FULL) - blocks(old)
            self.assertEqual(needed, {V09: 6, LITE: 23}[old])
            for free in sorted({*range(7), needed - 1, needed, needed + 1}):
                with self.subTest(old=old, free=free):
                    expected = ((True, ["old save deleted"]) if free >= needed else
                                (False, [("refused, blocks missing", needed - free)]))
                    self.assertEqual(self.over(old, FULL, free), expected)

    def test_a_career_goes_the_same_way(self):
        career = 128                                                       # MyCareer's block in the league's file
        for old in (V09, V09 + career):
            self.assertEqual(self.over(old, FULL + career, 5), (False, [("refused, blocks missing", 1)]))
            self.assertEqual(self.over(old, FULL + career, 6), (True, ["old save deleted"]))
        for old in (FULL + career, FULL):                                  # as it is, and a league that a career replaces
            self.assertEqual(self.over(old, FULL + career, 0), (True, ["old save deleted"]))
        self.assertEqual(self.over(FULL + career, FULL, 0), (True, ["old save deleted"]))

    def test_the_same_size_and_a_smaller_league_need_no_free_block(self):
        for new in (FULL, V09, LITE):
            with self.subTest(new=new):
                self.assertEqual(self.over(FULL, new, 0), (True, ["old save deleted"]))

    def test_one_byte_more_in_the_same_blocks_needs_no_free_block(self):
        self.assertEqual(blocks(V09), blocks(V09 + 1))
        self.assertEqual(self.over(V09, V09 + 1, 0), (True, ["old save deleted"]))

    def test_a_new_place_is_asked_by_the_game_itself(self):
        m = self.machine()
        self.unit(m, free=70, saves={})
        self.assertEqual(self.save(m, size=FULL, slot=8), (False, [("refused, blocks missing", 1)]))

    def test_every_other_question_has_the_old_answer(self):
        """The hook beside FUN_0016AB70 for every type of save on the unit and every type written over it."""
        m = self.machine()
        hook = footer.labels(footer.allocations(self.payload)["code"]["va"])["xt_overwrite_hook"]
        answers = set()
        for old_kind in range(12):
            for size in (0, 16, LITE, V09, FULL, FULL + 16):
                self.unit(m, free=0, saves={SLOT: (old_kind, size)})
                original = m.call(0x16AB70, eax=SLOT)
                for new_kind in range(12):
                    for new in (LITE, V09, FULL):
                        with self.subTest(old_kind=old_kind, size=size, new_kind=new_kind, new=new):
                            got = self.ask(m, hook, new, new_kind)
                            larger = old_kind == new_kind == LEAGUE and size < new
                            self.assertEqual(got, 1 if larger else original)
                            answers.add((larger, original))
        self.assertEqual(answers, {(False, 0), (False, 1), (True, 0), (True, 1)})

    def ask(self, m, hook, new, kind):
        """The hook with the registers of its place: eax and ebx the slot, edi the new size, ebp the new type, esi the unit."""
        m.put(m.STACK, m.STOP)
        given = dict(EAX=SLOT, EBX=SLOT, EDI=new, EBP=kind, ESI=0x777, ESP=m.STACK, ECX=5, EDX=6)
        for name, value in given.items():
            m.reg(name, value)
        m.uc.emu_start(hook, m.STOP, count=5000)
        self.assertEqual({k: m.reg(k) for k in ("EBX", "EDI", "EBP", "ESI", "ESP")},
                         {**{k: given[k] for k in ("EBX", "EDI", "EBP", "ESI")}, "ESP": m.STACK + 4})
        return m.reg("EAX")

    def test_the_list_and_the_load_keep_their_answer(self):
        image = XbeImage(self.payload)
        # the list asks the admission itself: the only call of its routine 0x16B1C0..0x16B210 (0x16B1ED in 2004, 0x16B1E0 since
        # the column TYPE says MyCareer)
        raw = image.read(0x16B1C0, 80)
        calls = [0x16B1C0 + i + 5 + struct.unpack_from("<i", raw, i + 1)[0] for i in range(75) if raw[i] == 0xE8]
        self.assertEqual([hex(va) for va in calls if 0x20000 <= va < 0x500000], ["0x16ab70"])
        m = self.machine()
        for size in (LITE, LITE + 128, V09, V09 + 128, FULL, FULL + 128):
            self.unit(m, free=0, saves={SLOT: (LEAGUE, size)})
            self.assertEqual(m.call(0x16AB70, eax=SLOT), 0)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and the pinned USA retail XBE are required")
class ComposedTests(SaveRoomCases, unittest.TestCase):
    """The original program with MyCareer, Player Progress and the footer host, as a build composes them; no Auto Save."""

    @classmethod
    def setUpClass(cls):
        cls.payload = _compose()

    def test_without_the_cure_the_old_league_is_lost(self):
        """The fault itself: the game's own call at 0x16BEBD put back."""
        m = self.machine()
        m.uc.mem_write(0x16BEBD, bytes.fromhex("e8aeecffff"))
        self.unit(m, free=5, saves={SLOT: (LEAGUE, V09)})
        self.assertEqual(self.save(m, size=FULL), (True, ["old save deleted"]))

    def test_the_games_whole_save_keeps_the_old_league(self):
        """FUN_0016E3F0 with every writer: it asks with the size it really writes, and stops before writing."""
        with_body = 720_044 + ext.BODY_SIZE + ext.PP_SIZE
        needed = blocks(with_body) - blocks(LITE)
        for free in (needed - 1, needed):
            with self.subTest(free=free):
                m = self.machine()
                m.native_load(draft_save(), requested=False)
                self.assertEqual(len(m.native_save()), with_body)
                m.replace_stub(0x16BE80, None)
                self.unit(m, free=free, saves={0: (LEAGUE, LITE)}, arena=0x91000)
                m.saved = None
                m.call(0x16E3F0, ecx=0, budget=50_000_000)
                if free < needed:
                    self.assertEqual((m.saved, m.seen), (None, [("refused, blocks missing", 1)]))
                else:
                    self.assertEqual((len(m.saved), m.seen), (with_body, ["old save deleted"]))

    def test_the_place_is_named_and_a_foreign_one_is_refused(self):
        code_va = footer.allocations(self.payload)["code"]["va"]
        row = next(r for r in footer.sites(code_va) if r[0] == "overwrite")
        self.assertEqual(row[1:3], (0x16BEBD, bytes.fromhex("e8aeecffff")))
        self.assertIn("0x16bebd", [r["start"] for r in footer.reservations(self.payload)])
        image = XbeImage(footer.underlying_view(self.payload))
        self.assertEqual(image.read(0x16BEBD, 5), row[2])
        broken = bytearray(XBE.read_bytes())
        broken[XbeImage(bytes(broken)).offset(0x16BEBE, 1)] ^= 1
        self.assertEqual(footer.status(bytes(broken)), "foreign")

    def test_a_disc_from_before_the_check_is_known_and_gets_it_in_place(self):
        code_va = footer.allocations(self.payload)["code"]["va"]
        config, admission = footer.read_config(XbeImage(self.payload).read(code_va, footer.CODE_SIZE))
        earlier, _ = space.install_code(self.payload, footer.OWNER,
                                        footer.code_for(code_va, config, admission, previous=True),
                                        previous=XbeImage(self.payload).read(code_va, footer.CODE_SIZE))
        earlier = bytearray(earlier)
        at = XbeImage(self.payload).offset(0x16BEBD, 5)
        earlier[at:at + 5] = bytes.fromhex("e8aeecffff")
        for section in _sections(earlier):
            earlier[section.header_offset + 36:section.header_offset + 56] = section_digest(earlier, section)
        earlier = bytes(earlier)
        self.assertEqual(footer.status(earlier), "previous")
        self.assertEqual([r[0] for r in footer.installed_sites(earlier)],
                         [r[0] for r in footer.installed_sites(self.payload) if r[0] != "overwrite"])
        self.assertEqual(XbeImage(footer.underlying_view(earlier)).read(0x16AA26, 5),
                         XbeImage(footer.underlying_view(self.payload)).read(0x16AA26, 5))
        result, receipt = footer.apply(earlier)
        self.assertEqual((receipt["status"], receipt["upgraded_from"], receipt["file_growth"]), ("applied", "previous", 0))
        self.assertEqual(result, self.payload)
        self.assertEqual(footer.apply(result)[1]["status"], "already_applied")


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and the pinned USA retail XBE are required")
class BesideAutoSaveTests(unittest.TestCase):
    """Auto Save pins the whole of FUN_0016BE80, MyCareer the admission: all three know each other in either order."""

    def test_either_order_reads_applied_and_gives_the_same_places(self):
        from mod_editor.core import nfl2k5_franchise_autosave as autosave
        from mod_editor.core import nfl2k5_my_career_mode as mode
        from mod_editor.core import nfl2k5_player_progress_screen as progress
        base = space.apply(XBE.read_bytes(), (*mode.REQUESTS, *autosave.REQUESTS), scaleout=True)[0]
        base = progress.apply(mode.apply(base)[0], hosted=True)[0]
        host = lambda payload: footer.apply(payload, static_body=True)[0]
        save = lambda payload: autosave.apply(payload)[0]
        first, second = save(host(base)), host(save(base))
        for payload in (first, second):
            self.assertEqual([m.status(payload) for m in (footer, autosave, mode)], ["applied"] * 3)
            self.assertNotEqual(XbeImage(payload).read(0x16BEBD, 5).hex(), "e8aeecffff")
        self.assertEqual(first, second)


@unittest.skipUnless(HAVE_UC and FULL_XBE and Path(FULL_XBE).is_file(), "no program of a finished 128 MB disc")
class FinishedDiscTests(SaveRoomCases, unittest.TestCase):
    """A finished disc's program; one from before the check gets it in place first."""

    @classmethod
    def setUpClass(cls):
        cls.payload = footer.apply(Path(FULL_XBE).read_bytes())[0]

    def test_auto_save_knows_the_place(self):
        from mod_editor.core import nfl2k5_franchise_autosave as autosave
        self.assertEqual(autosave.status(self.payload), "applied")


if __name__ == "__main__":
    unittest.main()
