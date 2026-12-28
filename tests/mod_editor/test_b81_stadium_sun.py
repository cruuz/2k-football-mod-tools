"""Day shadows by stadium number and the field shadow shader words (nfl2k5_stadium_sun), run natively."""
import hashlib
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_stadium_sun as sun  # noqa: E402

RETAIL_SHA256 = "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9"


def retail_xbe():
    roots = [os.environ.get("NFL2K5_RETAIL_EXTRACTION", ""), str(ROOT / "extracted")]
    for root in roots:
        path = Path(root) / "ESPN NFL 2K5 (USA)" / "default.xbe"
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == RETAIL_SHA256:
            return path.read_bytes()
    raise unittest.SkipTest("pinned USA retail default.xbe is absent")


class Machine:
    """The two setup routines with a stadium row, the time of day and the weather."""

    def __init__(self, xbe):
        try:
            import unicorn
        except ImportError:
            raise unittest.SkipTest("unicorn is not installed")
        self.uc = unicorn
        self.xbe = xbe

    def run(self, code, indoor, tod=0, rain=False, name="Any Field"):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        from unicorn import x86_const as x
        u = self.uc.Uc(self.uc.UC_ARCH_X86, self.uc.UC_MODE_32)
        u.mem_map(0x10000, 0x1800000 - 0x10000)
        u.mem_map(0x2000000, 0x20000)
        for s in XbeImage(self.xbe).sections:
            u.mem_write(s.start, self.xbe[s.raw:s.raw + s.raw_size])
        row = bytearray(0x80)
        struct.pack_into("<I", row, 0, 0x2001000)
        struct.pack_into("<I", row, 0xC, 0x2002000)
        struct.pack_into("<I", row, 0x18, indoor)
        u.mem_write(0x2000000, bytes(row))
        u.mem_write(0x2001000, name.encode("utf-16le") + b"\0\0")
        u.mem_write(0x2002000, code.encode("utf-16le") + b"\0\0")
        put = lambda a, v: u.mem_write(a, struct.pack("<I", v))
        flt = lambda a, v: u.mem_write(a, struct.pack("<f", v))
        put(0xE5FE64, 0x2000000)
        put(0xE60184, tod)
        flt(0xE5FFAC, 0.5 if rain else 0.0)
        flt(0xE5FFA4, 60.0)
        flt(0xE600C4, 0.0)
        flt(0xB30858, 0.0)

        def go(start, stop):
            u.reg_write(x.UC_X86_REG_ESP, 0x201F000)
            u.reg_write(x.UC_X86_REG_FPCW, 0x37F)
            u.emu_start(start, stop, count=100000)
            self.fpu_tag = u.reg_read(x.UC_X86_REG_FPTAG)
            return struct.unpack("<I", u.mem_read(u.reg_read(x.UC_X86_REG_ESP), 4))[0]
        strength = struct.unpack("<f", struct.pack("<I", go(0x9A220, 0x9A35C)))[0]    # pushed for 0x1C3770
        mode = struct.unpack("<I", u.mem_read(0xB66554, 4))[0]
        go(0x641C0, 0xF2360)
        rig = struct.unpack("<I", u.mem_read(0xB34774, 4))[0]
        return mode, round(strength, 3), rig


class StadiumSun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.old = Machine(cls.retail)
        cls.new = Machine(sun.apply_sun(cls.retail, {15: 113 | 0x80, 37: 113, 59: 60 | 0x80})[0])

    def test_minnesota_by_day(self):
        self.assertEqual(self.old.run("s15", 1), (2, 0.09, 0x4E74D0))
        self.assertEqual(self.new.run("s15", 1), (1, 0.565, 0x4E73B0))
        # the afternoon factor is the game's own ratio (0.451 to 0.565) since 12/22, so Majestic 13's rule stays exact
        self.assertEqual(self.new.run("s15", 1, tod=1)[:2], (1, 0.451))
        self.assertEqual(self.new.run("s59", 1), (1, 0.3, 0x4E73B0))

    def test_reliant_stadium_keeps_what_its_name_gave_it(self):
        for tod in (0, 1, 2):
            for rain in (False, True):
                old = self.old.run("s37", 1, tod, rain, name="Reliant Stadium")
                new = self.new.run("s37", 1, tod, rain, name="Reliant Stadium")
                self.assertEqual((old[0], old[2]), (new[0], new[2]))
                self.assertAlmostEqual(old[1], new[1], delta=0.0021)

    def test_night_stays(self):
        for tod in (2,):
            self.assertEqual(self.new.run("s15", 1, tod=tod), self.old.run("s15", 1, tod=tod))

    def test_everything_else_stays(self):
        codes = [f"s{k:02d}" for k in range(60) if k not in (15, 37, 59)]
        for code in codes + ["s60", "s77", "s99", "h15", "a15", "s1", "s", "", "s1x", "sxx", "s150", "S15", "15", "s\uffff5",
                             "s1\uffff"]:
            for indoor in (0, 1):
                for tod in ((0, 1, 2) if code in ("s13", "s17", "h15", "s60") else (0,)):
                    for rain in ((False, True) if code in ("s13", "s17", "s60") else (False,)):
                        self.assertEqual(self.new.run(code, indoor, tod, rain), self.old.run(code, indoor, tod, rain),
                                         (code, indoor, tod, rain))

    def test_old_names_no_longer_decide(self):
        self.assertEqual(self.old.run("s07", 1, name="Texas Stadium")[0], 1)
        self.assertEqual(self.new.run("s07", 1, name="Texas Stadium")[0], 2)

    def test_round_trip_and_guards(self):
        done, receipt = sun.apply_sun(self.retail)
        self.assertEqual(sun.sun_status(done), "applied")
        self.assertEqual(sun.restore_sun(done), self.retail)
        self.assertEqual(sun.apply_sun(done)[0], done)
        turf, _ = sun.apply_turf(done)
        self.assertEqual((sun.sun_status(turf), sun.turf_status(turf)), ("applied", "applied"))
        self.assertEqual(sun.restore_sun(sun.restore_turf(turf)), self.retail)
        bad = bytearray(self.retail)
        bad[sun._offset(self.retail, 0x9A1E0, 1)] ^= 1
        with self.assertRaises(sun.StadiumSunError):
            sun.apply_sun(bytes(bad))
        for table in ({60: 1}, {-1: 1}, {15: 256}, {15: 0x80}, {"s15": 1}):
            with self.assertRaises(sun.StadiumSunError):
                sun.table_bytes(table)
        rows = sun.xbe_reservations(turf)
        self.assertEqual(len(rows), 7)


if __name__ == "__main__":
    unittest.main()
