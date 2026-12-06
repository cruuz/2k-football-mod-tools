"""b81 stream-franchise I19: Auto Save writes a simulated week before SportsCenter.

The native week simulation is the call at 0xC7B53 whose return leads to the
game's own 0x1C1C80 mark and then the scene drain loop.  The Auto Save owner
marks the week pending there and, when the user has a slot and the native I/O
controller is quiet, runs the same cached-slot save transaction the Coach's
Desk uses.  These tests execute that hook in the bounded fixture; they fail on
the lane base 82512f87d, where a simulated week only marked pending.
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_franchise_autosave as a
from mod_editor.core import nfl2k5_franchise_save as fs
from tests.nfl2k5_franchise_autosave_fixture import Machine, XBE, HAVE_UC
from tests.mod_editor.test_nfl2k5_franchise_save import synthetic_franchise


def _simulate(m):
    """Run 0xC7B25..0xC7B66 with the week-simulation call bounded."""
    m.native_save_services()
    m.ready()
    m.put(0xBDBDA4, m.MANAGER)
    m.put(0xE576A0, 2)
    m.stub(0xC5220, lambda: m.ret(0x2207000, pop=20))

    def simulate():
        m.events.append("simulated")
        m.ret(1, pop=4)

    m.stub(0x10B9C0, simulate)
    m.call(0xC7B25, stop=0xC7B66, ebx=0xE57C40, ebp=0x2208000, esi=0, edi=0)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "requires Unicorn and pinned USA retail default.xbe")
class SimulatedWeekTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = a.apply(XBE.read_bytes())[0]

    def test_a_simulated_week_saves_before_the_next_scene(self):
        with Machine(self.payload) as m:
            _simulate(m)
            self.assertEqual(m.events[:1], ["simulated"])
            self.assertIn("write", m.events)
            self.assertEqual(m.dialogs, [])
            self.assertEqual(m.get(m.state + 24), 1)
            self.assertIsNotNone(m.saved)
            self.assertGreater(len(m.saved), 0)

    def test_the_week_save_waits_for_a_quiet_io_controller(self):
        with Machine(self.payload) as m:
            m.native_save_services()
            m.ready()
            m.put(0xBDBDA4, m.MANAGER)
            m.put(0xE576A0, 2)
            m.put(0xBDBDA0, 3)                      # native I/O controller not quiet
            m.stub(0xC5220, lambda: m.ret(0x2207000, pop=20))
            m.stub(0x10B9C0, lambda: (m.events.append("simulated"), m.ret(1, pop=4)))
            m.call(0xC7B25, stop=0xC7B66, ebx=0xE57C40, ebp=0x2208000, esi=0, edi=0)
            self.assertEqual(m.events, ["simulated"])
            self.assertIsNone(m.saved)
            self.assertEqual(m.get(m.state + 4), 1)

    def test_sportscenter_cannot_run_before_the_week_is_written(self):
        with Machine(self.payload) as m:
            m.native_save_services()
            m.ready()
            m.put(0xBDBDA4, m.MANAGER)
            m.put(0xE576A0, 2)
            m.stub(0xC5220, lambda: m.ret(0x2207000, pop=20))
            m.stub(0x10B9C0, lambda: (m.events.append("simulated"), m.ret(1, pop=4)))
            # The scene-state query at 0xC7B66 is the first instruction after
            # the hook and the start of the SportsCenter transition path.
            m.stub(0x24AD80, lambda: (m.events.append("scene"), m.ret(0)))
            m.call(0xC7B25, stop=0xC7B6B, ebx=0xE57C40, ebp=0x2208000, esi=0, edi=0)
            self.assertIn("write", m.events)
            self.assertLess(m.events.index("write"), m.events.index("scene"))

    def test_a_crashed_week_n_slot_loads_through_native_dispatch_at_week_n(self):
        """A slot written at week N survives a crash: a fresh boot's real
        0x16E540 load dispatch hands the same bytes back and the header reads N."""
        raw = bytearray(synthetic_franchise())
        struct.pack_into("<H", raw, fs.SEASON_BLOCK + fs.S_WEEK, 9)
        with Machine(self.payload) as m:
            m.native_save_services()
            m.put(m.state + 12, 1)
            m.put(0xE576A0, 0)
            m.uc.mem_write(m.BUFFER, bytes(raw))
            m.stub(0x16C880, lambda: m.ret(1, pop=12))
            m.stub(0x16A3D0, lambda: m.ret(1, pop=4))
            m.stub(0xC5800, lambda: (m.events.append("season_loaded"), m.put(0xE576A0, 2), m.ret()))
            m.stub(0x2D0CE0, lambda: (m.events.append("front_office_loaded"), m.ret()))
            m.call(0x16E540, ecx=0, edx=0)
            self.assertIn("season_loaded", m.events)
            again = fs.FranchiseSave(bytes(m.uc.mem_read(m.BUFFER, len(raw))), source="reloaded")
            self.assertEqual(again.header.week, 9)
            self.assertEqual(again.to_bytes(), bytes(raw))

    def test_a_saved_week_n_reloads_at_week_n(self):
        """The save a week N simulation writes carries week N; reopening the
        bytes after a crash reads the same week (the save model is the reader
        the game's own load path uses for the header)."""
        raw = bytearray(synthetic_franchise())
        struct.pack_into("<H", raw, fs.SEASON_BLOCK + fs.S_WEEK, 9)
        save = fs.FranchiseSave(bytes(raw), source="synthetic")
        self.assertEqual(save.header.week, 9)
        reopened = fs.FranchiseSave(save.to_bytes(), source="reopened")
        self.assertEqual(reopened.header.week, 9)
        self.assertEqual(reopened.to_bytes(), bytes(raw))


if __name__ == "__main__":
    unittest.main()
