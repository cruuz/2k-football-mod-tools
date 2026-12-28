"""beta 81: practice outdoors or in the hall, and rain now and then (nfl2k5_practice_places), run in Unicorn."""
from __future__ import annotations

import collections
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:
    import unicorn
    from unicorn import x86_const as x86
except Exception:  # noqa: BLE001
    unicorn = None

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", "") or ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe")
ROW, STACK, TABLE = 0x2000000, 0x2100000, 0x2010000


@unittest.skipUnless(RETAIL_XBE.is_file() and unicorn, "needs the retail default.xbe and unicorn")
class PracticePlaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import (nfl2k5_contract_college_guard as small_owner, nfl2k5_practice_places as places,
                                     nfl2k5_xbe_space as space)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        cls.places, cls.space, cls.Image = places, space, XbeImage
        cls.retail = RETAIL_XBE.read_bytes()
        cls.base = space.apply(cls.retail, small_owner.REQUESTS, scaleout=True)[0]
        cls.applied, cls.receipt = places.apply(cls.base)

    def machine(self, payload, prefix="s32"):
        """The match loader's call in the patched program; a stadium row of our own, the state empty."""
        places, image = self.places, self.Image(payload)
        code, state = places._allocations(payload)
        mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for lo, size in ((0x30000, 0x3000), (0x62000, 0x3000), (0xE5F000, 0x2000), (ROW, 0x20000), (STACK, 0x10000)):
            mu.mem_map(lo, size)
        for lo, size in ((0x30CF0, 0x80), (0x64590, 0x40)):
            mu.mem_write(lo, image.read(lo, size))
        for page in {code & ~0xFFF, state & ~0xFFF}:
            mu.mem_map(page, 0x1000)
        mu.mem_write(code, image.read(code, places.CODE_SIZE))
        mu.mem_write(state, image.read(state, places.STATE_SIZE))
        row = bytearray(struct.pack("<32I", *range(0x100, 0x120)))
        struct.pack_into("<I", row, 0x0C, TABLE)
        struct.pack_into("<I", row, 0x18, 0)
        mu.mem_write(ROW, bytes(row))
        mu.mem_write(TABLE, (prefix + "\0").encode("utf-16le"))
        self.clock = 0x1234567
        return mu, state, bytes(row)

    def load(self, mu, *, mode=1, preset=0, tod=2, precipitation=0.0, temperature=20.0, reset=True, clock=None):
        """One match load up to the bundle namer: (prefix, roof, time, precipitation, temperature)."""
        p = self.places
        word = lambda va, v: mu.mem_write(va, struct.pack("<I", v))      # noqa: E731
        real = lambda va, v: mu.mem_write(va, struct.pack("<f", v))      # noqa: E731
        if reset:
            word(p.ROW_POINTER, ROW)
        word(p.MODE, mode); word(0xE601D0, preset); word(p.TIME, tod)
        real(p.PRECIPITATION, precipitation); real(p.TEMPERATURE, temperature)
        self.clock = clock if clock is not None else (self.clock * 1103515245 + 12345) & 0xFFFFFFFF

        def step(uc, at, size, _):
            if uc.mem_read(at, 2) == b"\x0f\x31":                       # rdtsc
                uc.reg_write(x86.UC_X86_REG_EAX, self.clock)
                uc.reg_write(x86.UC_X86_REG_EIP, at + 2)
        hook = mu.hook_add(unicorn.UC_HOOK_CODE, step)
        keep = {x86.UC_X86_REG_EBX: 11, x86.UC_X86_REG_ESI: 12, x86.UC_X86_REG_EDI: 13, x86.UC_X86_REG_EBP: 14}
        for reg, value in keep.items():
            mu.reg_write(reg, value)
        mu.reg_write(x86.UC_X86_REG_ESP, STACK + 0x8000)
        mu.emu_start(p.SITE_VA, p.NAMER_VA, count=4000)
        mu.hook_del(hook)
        self.assertEqual(mu.reg_read(x86.UC_X86_REG_EIP), p.NAMER_VA)
        self.assertEqual(mu.reg_read(x86.UC_X86_REG_ESP), STACK + 0x8000 - 4)
        self.assertEqual(struct.unpack("<I", mu.mem_read(STACK + 0x7FFC, 4))[0], p.SITE_VA + 5)
        self.assertEqual({r: mu.reg_read(r) for r in keep}, keep)
        rd = lambda va, f="<I": struct.unpack(f, mu.mem_read(va, 4))[0]   # noqa: E731
        row = rd(p.ROW_POINTER)
        name = bytes(mu.mem_read(rd(row + 0x0C), 8)).decode("utf-16le").split("\0")[0]
        return name, rd(row + 0x18), rd(p.TIME), rd(p.PRECIPITATION, "<f"), rd(p.TEMPERATURE, "<f")

    def test_the_two_places_take_turns_by_lot(self):
        mu, _state, row = self.machine(self.applied)
        seen = [self.load(mu) for _ in range(600)]
        names = "".join("H" if s[0] == "p32" else "o" for s in seen)
        self.assertEqual({s[0] for s in seen}, {"s32", "p32"})
        self.assertNotIn("HHH", names); self.assertNotIn("ooo", names)
        self.assertIn("HH", names); self.assertIn("oo", names); self.assertIn("HoH", names)
        self.assertAlmostEqual(names.count("H") / 600, 0.5, delta=0.06)
        for name, roof, tod, rain, _t in seen:
            if name == "p32":
                self.assertEqual((roof, tod, rain), (1, 0, 0.0))
            else:
                self.assertEqual((roof, tod), (0, 2))                    # the time of day the game chose stays
        self.assertEqual(bytes(mu.mem_read(ROW, 0x80)), row)             # the game's own row is never written

    def test_rain_comes_about_once_in_four_and_is_never_snow(self):
        mu, _state, _row = self.machine(self.applied)
        out = [s for s in (self.load(mu, temperature=20.0) for _ in range(1600)) if s[0] == "s32"]
        wet = [s for s in out if s[3] > 0]
        self.assertAlmostEqual(len(wet) / len(out), 0.25, delta=0.05)
        for _n, _r, _t, rain, warm in wet:
            self.assertTrue(0.25 <= rain < 0.45 or 0.5 <= rain <= 1.0, rain)
            self.assertEqual(warm, 60.0)
        heavy = sum(s[3] >= 0.5 for s in wet)
        self.assertAlmostEqual(heavy / len(wet), 0.25, delta=0.12)

    def test_weather_left_over_from_an_earlier_game_does_not_count(self):
        mu, _state, _row = self.machine(self.applied)
        for preset, rain, cold in ((2, 0.75, 50.0), (4, 0.75, 25.0)):
            seen = [self.load(mu, preset=preset, precipitation=rain, temperature=cold) for _ in range(400)]
            out = [s for s in seen if s[0] == "s32"]
            self.assertAlmostEqual(len(out) / 400, 0.5, delta=0.08)
            self.assertAlmostEqual(sum(s[3] > 0 for s in out) / len(out), 0.25, delta=0.09)
            self.assertEqual({s[4] for s in out}, {60.0})
            self.assertEqual({s[3] for s in seen if s[0] == "p32"}, {0.0})
            self.assertEqual(struct.unpack("<I", mu.mem_read(0xE601D0, 4))[0], preset)

    def test_basic_training_is_dry_and_outdoors(self):
        mu, _state, _row = self.machine(self.applied)
        self.assertEqual({self.load(mu, mode=3, precipitation=0.8)[:4] for _ in range(30)}, {("s32", 0, 2, 0.0)})

    def test_games_and_other_stadiums_are_left_alone(self):
        for prefix, mode in (("s32", 4), ("s32", 5), ("s32", 8), ("s17", 1), ("s17", 5)):
            mu, state, _row = self.machine(self.applied, prefix)
            for _ in range(20):
                self.assertEqual(self.load(mu, mode=mode, precipitation=0.5, temperature=20.0), (prefix, 0, 2, 0.5, 20.0))
            self.assertEqual(bytes(mu.mem_read(state, 0xA0)), bytes(0xA0))

    def test_a_game_after_the_hall_and_a_reload_on_the_halls_row(self):
        mu, _state, _row = self.machine(self.applied)
        while self.load(mu)[0] != "p32":
            pass
        self.assertIn(self.load(mu, reset=False)[0], ("s32", "p32"))     # reloaded without a menu: chosen again
        self.assertEqual(self.load(mu, mode=5, precipitation=0.0)[0], "s32")

    def spectators(self, row_va, seats, mode):
        """(people, crowd volume at a setting of 0.5) from the game's own counter and volume routine, for one stadium row."""
        import unicorn
        from unicorn import x86_const as x86
        p, mu = self.places, unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        mu.mem_map(0, 0x2200000)
        for section in self.Image(self.applied).sections:
            mu.mem_write(section.start, self.applied[section.raw:section.raw + section.raw_size])
        stop, put = STACK + 0x100, lambda va, v, f="<I": mu.mem_write(va, struct.pack(f, v))      # noqa: E731
        put(row_va + 4, seats & 0xFFFFFFFF); put(p.ROW_POINTER, row_va); put(p.MODE, mode)
        for team in (0xB30864, 0xB30A58):                                  # two clubs rated 85
            put(team + 0x11D, 85, "<B")
        for setting in range(0xE601B4, 0xE601CC, 4):
            put(setting, 0.5, "<f")
        for routine in (0x97F10, 0xD0410):
            put(STACK + 0x8000, stop); mu.reg_write(x86.UC_X86_REG_ESP, STACK + 0x8000)
            mu.emu_start(routine, stop, count=20000)
            self.assertEqual(mu.reg_read(x86.UC_X86_REG_EIP), stop)
        rd = lambda va, f: struct.unpack(f, mu.mem_read(va, 4))[0]         # noqa: E731
        self.assertEqual([rd(va, "<f") for va in range(0xE601B4, 0xE601CC, 4)], [0.5] * 6)      # no setting is touched
        others = [rd(va, "<f") for va in (0xB72D40, 0xB72D64, 0xB72DA0, 0xB72DD0, 0xB72E18)]
        self.assertEqual(others, [0.5] * 5)                                # players, whistle, announcers, music
        return rd(0xB66354, "<i") + rd(0xB66358, "<i"), rd(0xB72CD4, "<f")

    def test_the_hall_has_no_crowd_to_hear(self):
        """12/28: only the outdoor field has people around it, so the hall stays without a crowd."""
        p, (mu, _state, row) = self.places, self.machine(self.applied)
        read = lambda: struct.unpack("<i", mu.mem_read(struct.unpack("<I", mu.mem_read(p.ROW_POINTER, 4))[0] + 4, 4))[0]   # noqa: E731
        here, seen = struct.unpack_from("<i", row, 4)[0], set()
        for _ in range(60):
            seen.add((self.load(mu)[0], read()))
        self.assertEqual(seen, {("s32", here), ("p32", -1)})
        for mode in range(10):                                             # 8: the 2-Minute Drill
            self.assertEqual(self.spectators(ROW, -1, mode), (0, 0.0), mode)
        people, volume = self.spectators(ROW, 12086, 8)
        self.assertGreater(people, 6000); self.assertEqual(volume, 0.5)    # outdoors: as it was

    def test_without_the_hall_only_the_weather_varies(self):
        payload, _ = self.places.apply(self.base, hall=False)
        mu, _state, _row = self.machine(payload)
        seen = [self.load(mu) for _ in range(400)]
        self.assertEqual({s[0] for s in seen}, {"s32"})
        self.assertAlmostEqual(sum(s[3] > 0 for s in seen) / 400, 0.25, delta=0.07)
        self.places.verify(payload, hall=False)

    def test_install_remove_and_refusals(self):
        p = self.places
        self.assertEqual((p.status(self.retail), p.can_install(self.retail)), ("retail", False))
        with self.assertRaises(p.PracticePlacesError):
            p.apply(self.retail)
        self.assertEqual(p.status(self.applied), "applied")
        self.assertEqual(p.apply(self.applied)[0], self.applied)
        with self.assertRaises(p.PracticePlacesError):
            p.apply(self.applied, hall=False)
        back, _ = p.revert(self.applied)
        self.assertEqual(p.status(back), "retail")
        self.assertEqual(p.apply(back)[0], self.applied)
        bad = bytearray(self.applied)
        bad[self.Image(self.applied).offset(p._allocations(self.applied)[0] + 20, 1)] ^= 1
        self.assertEqual(p.status(bytes(bad)), "foreign")

    def test_majestic_13s_tables_still_go_behind_it(self):
        from mod_editor.core import nfl2k5_majestic13_rig as rig, nfl2k5_majestic13_xbe as sites
        done = rig.apply(sites.apply(self.applied)[0])[0]
        self.assertEqual((rig.status(done), self.places.status(done)), ("applied", "applied"))
        self.assertEqual(self.places._allocations(done), self.places._allocations(self.applied))

    def test_nothing_else_moves(self):
        before = [r for r in self.space.layout(self.base)["allocations"]]
        after = self.space.layout(self.applied)["allocations"]
        own = {self.places.OWNER, self.places.STATE_OWNER}
        self.assertEqual({r["owner"] for r in after} - {r["owner"] for r in before}, own)
        self.assertTrue(all(r in after for r in before if "directory" not in r["owner"].lower()))
        code, state = self.places._allocations(self.applied)
        self.assertNotEqual(code >> 12, state >> 12, "written state and code never share a page")


if __name__ == "__main__":
    unittest.main()
