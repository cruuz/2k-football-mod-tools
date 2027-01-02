"""hf812 (Andy, 12/31): the depth chart page can be left while a position has fewer men than starting places.

The game's own check 0x243B50 under Unicorn, on the executable with this mod's pools and rows (three linebacker places), first as
released (beta 81.1), then with mod_editor/core/nfl2k5_roster_refusals.py's chart sites.
"""
from __future__ import annotations

import itertools
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tools")]
import nfl2k5_depth_chart_rows_test as chart  # noqa: E402
from mod_editor.core import mod_build  # noqa: E402
from mod_editor.core import nfl2k5_modern_positions as modern  # noqa: E402
from mod_editor.core import nfl2k5_practice_squad as squad  # noqa: E402
from mod_editor.core import nfl2k5_rdata_sites as rdata  # noqa: E402
from mod_editor.core import nfl2k5_roster_refusals as owner  # noqa: E402

REFUSE = owner.CHART_REFUSE


@unittest.skipUnless(chart.XBE.is_file() and chart.HAVE_UNICORN, "private retail default.xbe and Unicorn required")
class ChartTests(chart.ExecutionTests):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.released = cls.patched
        cls.patched = rdata.apply(cls.released, owner.chart_sites(), owner.OWNER)[0]

    def refused(self, unit, players, payload=None):
        """Who the page names when it refuses to close; None when it closes."""
        from unicorn import UC_HOOK_CODE, x86_const as x
        uc, named = self.boot(players, payload), []
        self.unit(uc, unit)

        def told(machine, address, _size, _data):
            if address == REFUSE:
                named.append((machine.reg_read(x.UC_X86_REG_ESI) - self.player(0)) // 0x54)
                machine.emu_stop()
        uc.hook_add(UC_HOOK_CODE, told)
        regs = dict(ebx=0x11111111, esi=0x22222222, edi=0x33333333, ebp=0x44444444)
        try:
            self.call(uc, 0x243B50, ecx=self.TEAM + 0x8000, limit=400000, **regs)
        except AssertionError:
            if not named:
                raise
            return named[0]
        for name, value in regs.items():                                    # the check hands back the caller's registers
            self.assertEqual(uc.reg_read(getattr(x, "UC_X86_REG_" + name.upper())), value, name)
        self.assertEqual(uc.reg_read(x.UC_X86_REG_ESP), self.STACK + 0x8004)
        return None

    def places(self, unit, position):
        """The chains of the chart's places for a position."""
        out = []
        for slot in range(11):
            record = modern.read_record(self.patched, unit, slot)
            if record["position"] == position:
                out.append(record["chain"])
        return out

    def test_two_linebackers_for_three_places(self):
        unit, position = next((u, p) for u in (1, 2) for p in range(17) if len(self.places(u, p)) >= 3)
        two = [(position, 0, 1), (position, 1, 0)]
        self.assertIsNotNone(self.refused(unit, two, self.released))        # beta 81.1: the page never closes
        self.assertIsNone(self.refused(unit, two))

    def test_every_short_position_in_every_order_closes(self):
        seen = 0
        for unit in range(3):
            for position in range(17):
                places = len(self.places(unit, position))
                for men in range(1, places):
                    for rank in itertools.permutations(range(men)):
                        for side in itertools.permutations(range(men)):
                            players = [(position, rank[i], side[i]) for i in range(men)]
                            self.assertIsNone(self.refused(unit, players), (unit, players))
                            seen += 1
        self.assertGreater(seen, 8)

    def test_a_double_starter_who_can_be_cured_is_still_refused(self):
        # X and Z held by one receiver while another one sits
        self.assertEqual(self.refused(0, [(3, 0, 0), (3, 1, 1)], self.released), 0)
        self.assertEqual(self.refused(0, [(3, 0, 0), (3, 1, 1)]), 0)
        for unit, position in ((u, p) for u in (1, 2) for p in range(17) if len(self.places(u, p)) >= 3):
            places = len(self.places(unit, position))
            men = [(position, i, i) for i in range(places + 1)]              # enough men, the same one first in both chains
            old, new = self.refused(unit, men, self.released), self.refused(unit, men)
            self.assertEqual(new, old, (unit, position))

    def test_a_chart_in_order_closes_as_before(self):
        men = [(3, 0, 2), (3, 1, 0), (3, 2, 1)]
        self.assertIsNone(self.refused(0, men, self.released))
        self.assertIsNone(self.refused(0, men))


@unittest.skipUnless(chart.XBE.is_file(), "private retail default.xbe required")
class SiteTests(unittest.TestCase):
    def build_step(self, before):
        """What a build makes of an executable at this step, and the labels of the places it wrote."""
        after, receipt = mod_build._roster_refusals_with_squad(before)
        return after, [site["label"] for site in receipt["sites"]] if receipt else []

    def test_every_preset_gets_the_exit_where_its_chart_can_lock_and_nothing_else_changes(self):
        """A chart locks with the modern positions (three linebacker places), with or without the practice squad. The first fix of 81.2
        came with the squad only, so the Advanced preset kept the lock (Basic has neither)."""
        retail = chart.XBE.read_bytes()
        programs, seen = {}, {}
        for pools in (False, True):
            plain = chart.prepare(retail) if pools else retail
            programs[pools, False], programs[pools, True] = plain, squad.apply(plain)[0]
        for name, preset in mod_build.PRESETS.items():
            key = bool(preset["position_pools"]), bool(preset["practice_squad"])
            before = programs[key]
            after, labels = self.build_step(before)
            if key[1]:                                                      # as accepted for Full and LITE: the squad's messages and the chart
                sites = owner.offer_sites() + owner.trade_sites(owner._checked(owner.XbeImage(before))) + owner.chart_sites()
            else:
                sites = owner.chart_sites() if key[0] else []
            self.assertEqual(labels, [site[0] for site in sites], name)
            self.assertEqual(after, rdata.apply(before, sites, owner.OWNER)[0] if sites else before, name)
            self.assertEqual(self.build_step(after), (after, []), name)     # a second time changes nothing
            self.assertEqual(owner.status(after), "applied" if sites else "not_needed", name)
            seen[name] = key
        self.assertEqual([seen["softdrink_" + name] for name in ("basic", "advanced", "experimental")],
                         [(False, False), (True, False), (True, True)])

    def test_an_executable_with_an_empty_chart_is_left_alone(self):
        payload = bytearray(chart.XBE.read_bytes())
        for unit in range(3):
            for slot in range(11):
                at = rdata.offset_of(bytes(payload), modern.record_va(unit, slot, modern.layout_stride(payload), table_va=modern.layout_table(payload)))
                payload[at:at + modern.SLOT_RECORD_STRIDE] = bytes(modern.SLOT_RECORD_STRIDE)
        self.assertFalse(owner.three_places(bytes(payload)))
        self.assertEqual(self.build_step(bytes(payload)), (bytes(payload), []))

    def test_a_released_disc_only_gets_the_two_chart_places(self):
        retail = chart.XBE.read_bytes()
        for with_squad in (False, True):                                    # beta 81.1: Advanced; Experimental and LITE
            before = chart.prepare(retail)
            if with_squad:
                before = squad.apply(before)[0]
                before = rdata.apply(before, owner.offer_sites() + owner.trade_sites(owner._checked(owner.XbeImage(before))), "beta 81")[0]
            self.assertEqual(owner.status(before), "previous")
            after, labels = self.build_step(before)
            self.assertEqual((labels, after), (["chart_check", "chart_leave"], rdata.apply(before, owner.chart_sites(), owner.OWNER)[0]))

    def test_the_getters_it_replaces_are_called_from_nowhere(self):
        import struct
        retail = chart.XBE.read_bytes()
        image = owner.XbeImage(retail)
        start, end = owner.CHART_VA, owner.CHART_VA + len(owner.CHART_RETAIL)
        self.assertEqual(image.read(start, end - start), owner.CHART_RETAIL)
        self.assertEqual(image.read(start - 1, 1)[0] in (0x90, 0xC3), True)
        for section in image.sections:
            if not section.raw_size:
                continue
            raw = image.read(section.start, section.raw_size)
            if section.start < 0x420000:
                for at in range(len(raw) - 5):
                    if raw[at] in (0xE8, 0xE9):
                        target = section.start + at + 5 + struct.unpack_from("<i", raw, at + 1)[0]
                        self.assertFalse(start <= target < end, hex(section.start + at))
            for at in range(0, len(raw) - 3):
                value = struct.unpack_from("<I", raw, at)[0]
                self.assertFalse(start <= value < end, hex(section.start + at))


del chart.ExecutionTests, chart.LayoutTests, chart.RetailTests                  # their own file runs them
if __name__ == "__main__":
    unittest.main()
