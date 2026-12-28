"""b81 (12/22): the stadium light's executable step (nfl2k5_stadium_sun) and Majestic 13 (its name rule and its light rig)
write the same three places of default.xbe. The game's own light selector (0x641C0) and shadow routine (0x9A220) run here in
Unicorn, in all four combinations: which light table and which shadow strength they pick at Majestic 13 and elsewhere.
Both on is the recommended build."""
import hashlib
import itertools
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for entry in (str(ROOT), str(ROOT / "tests/mod_editor")):
    if entry not in sys.path:
        sys.path.insert(0, entry)
from mod_editor.core import (nfl2k5_majestic13_rig as rig, nfl2k5_majestic13_xbe as rule, nfl2k5_modern_color as colour,  # noqa: E402
                             nfl2k5_stadium_sun as sun, nfl2k5_xbe_space as space)
from test_b81_stadium_sun import retail_xbe  # noqa: E402

DAY, AFTERNOON, NIGHT = 0, 1, 2
MAJESTIC = ("s49", "Majestic 13", 1)
#: (asset code, row name, roofed): the light table goes by number, retail's rule by name
OTHERS = [("s10", "Lambeau Field", 0), ("s03", "Highmark Stadium", 0), ("s15", "U.S. Bank Stadium", 1), ("s07", "Texas Stadium", 1),
          ("s37", "Reliant Stadium", 1), ("s37", "NRG Stadium", 1), ("s44", "Alien Arena", 1), ("h42", "Super Bowl", 1),
          ("a26", "Moment", 0), ("s60", "Beyond", 1), ("s", "Short", 0)]


class Machine:
    """One executable; ``run`` gives (shadow mode, strength bits, the 0x120 bytes of the light table the game installs)."""

    def __init__(self, xbe):
        try:
            import unicorn
        except ImportError:
            raise unittest.SkipTest("unicorn is not installed")
        from unicorn import x86_const
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        self.x, self.u = x86_const, unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        image = XbeImage(xbe)
        end = max(max(s.start + max(s.raw_size, getattr(s, "size", 0)) for s in image.sections), 0x1800000)
        self.top = (end + 0xFFFFF) & ~0xFFFFF
        self.u.mem_map(0x10000, self.top - 0x10000)
        self.u.mem_map(self.top + 0x100000, 0x20000)
        for s in image.sections:
            self.u.mem_write(s.start, xbe[s.raw:s.raw + s.raw_size])
        self.clean = self.u.context_save()

    def run(self, code, name, roofed, tod=DAY, rain=0.0, snow=0.0, roof=False):
        u, x, row = self.u, self.x, self.top + 0x100000
        data = bytearray(0x80)
        struct.pack_into("<I", data, 0, row + 0x1000)
        struct.pack_into("<I", data, 0xC, row + 0x2000)
        struct.pack_into("<I", data, 0x18, roofed)
        u.mem_write(row, bytes(data))
        u.mem_write(row + 0x1000, name.encode("utf-16le") + b"\0\0")
        u.mem_write(row + 0x2000, code.encode("utf-16le") + b"\0\0" * 3)
        for at, value in ((0xE5FE64, row), (0xE60184, tod), (0xB66554, 0), (0xB34774, 0)):
            u.mem_write(at, struct.pack("<I", value))
        for at, value in ((0xE5FFAC, rain), (0xE5FFA4, 20.0 if snow else 60.0), (0xE600C4, snow),
                          (0xB30858, 0.0 if roof else rain), (0xB30854, 20.0 if snow else 60.0)):   # the weather the rule reads
            u.mem_write(at, struct.pack("<f", value))

        def go(start, stop):
            u.context_restore(self.clean)
            u.reg_write(x.UC_X86_REG_ESP, row + 0x1F000)
            u.reg_write(x.UC_X86_REG_FPCW, 0x37F)
            u.emu_start(start, stop, count=100000)
            assert u.reg_read(x.UC_X86_REG_EIP) == stop, hex(u.reg_read(x.UC_X86_REG_EIP))
            return struct.unpack("<I", u.mem_read(u.reg_read(x.UC_X86_REG_ESP), 4))[0]
        strength = go(0x9A220, 0x9A35C)
        mode = struct.unpack("<I", u.mem_read(0xB66554, 4))[0]
        go(0x641C0, 0xF2360)
        table = struct.unpack("<I", u.mem_read(0xB34774, 4))[0]
        assert u.reg_read(x.UC_X86_REG_ECX) == table
        return mode, strength, bytes(u.mem_read(table, 0x120))


#: (time of day, rain, snow, the roof keeps the weather out: the game then clears the pair the rule reads)
WHEN = {"day": (DAY, 0, 0), "afternoon": (AFTERNOON, 0, 0), "night": (NIGHT, 0, 0), "rain": (DAY, .5, 0), "snow": (DAY, .5, 1.),
        "late rain": (AFTERNOON, .5, 0), "late snow": (AFTERNOON, .5, 1.), "night rain": (NIGHT, .5, 0), "night snow": (NIGHT, .5, 1.),
        "rain, roof": (DAY, .5, 0, True), "snow, roof": (DAY, .5, 1., True), "late rain, roof": (AFTERNOON, .5, 0, True)}


class LightWithMajestic13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retail = retail_xbe()
        cls.off = space.apply(retail, (), scaleout=True)[0]
        cls.light = sun.apply(cls.off)[0]
        cls.venue = rig.apply(rule.apply(cls.off)[0])[0]
        cls.both = rig.apply(rule.apply(cls.light)[0])[0]                 # the build's order
        cls.images = dict(off=cls.off, light=cls.light, venue=cls.venue, both=cls.both)
        cls.m = {k: Machine(v) for k, v in cls.images.items()}

    def table(self, name, which="off"):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        return XbeImage(self.images[which]).read(next(va for n, va, _d in colour.LIGHT_TABLES if n == name), 0x120)

    def test_a_day_game_in_all_four_combinations(self):
        """The project's check: the light table and the shadow strength at Majestic 13 and at a normal stadium."""
        full, faint = 0x3F10A3D7, struct.unpack("<I", struct.pack("<f", .09))[0]
        own = rig.composed_tables(self.off)["day"]
        want = {"off": (2, faint, self.table("night_indoor")),            # an unknown roofed row: retail's indoor light
                "light": (1, full, self.table("alt_day")),                # the row is not on such a disc; its number is served
                "venue": (1, full, own), "both": (1, full, own)}
        for name, machine in self.m.items():
            self.assertEqual(machine.run(*MAJESTIC), want[name], name)
            self.assertEqual(machine.run("s10", "Lambeau Field", 0), (1, full, self.table("day")), name)

    def test_majestic_13_is_the_same_with_and_without_the_light_step(self):
        own = rig.composed_tables(self.off)
        for name, when in WHEN.items():
            both = self.m["both"].run(*MAJESTIC, *when)
            self.assertEqual(both, self.m["venue"].run(*MAJESTIC, *when), name)
            if name in ("day", "night", "rain", "snow"):
                self.assertEqual(both[2], own["day" if name == "day" else "night"], name)
        self.assertEqual(self.m["both"].run(*MAJESTIC, AFTERNOON)[1], 0x3EE6E979)    # the game's own 0.451

    def test_every_other_stadium_is_as_with_the_light_step_alone(self):
        rows = OTHERS + [(f"s{k:02d}", "Any Field", roofed) for k in range(60) if k != 49 for roofed in (0, 1)]
        for row, (name, when) in itertools.product(rows, WHEN.items()):
            self.assertEqual(self.m["both"].run(*row, *when), self.m["light"].run(*row, *when), (row, name))

    def test_the_light_step_changes_only_the_stadiums_in_its_table_and_the_two_old_names(self):
        rows = [r for r in OTHERS if r[0] not in ("s15", "s07", "s37")] + [("s12", "Any Field", r) for r in (0, 1)]
        for row, (name, when) in itertools.product(rows, WHEN.items()):
            self.assertEqual(self.m["light"].run(*row, *when), self.m["off"].run(*row, *when), (row, name))
            self.assertEqual(self.m["venue"].run(*row, *when), self.m["off"].run(*row, *when), (row, name))
        self.assertEqual(self.m["both"].run("s15", "U.S. Bank Stadium", 1)[2], self.table("day"))

    def test_states_and_the_colour_steps_guard(self):
        want = dict(off=("retail",) * 4, light=("applied", "retail", "retail", "retail"),
                    venue=("retail", "applied", "applied", "retail"), both=("applied", "applied", "applied", "retail"))
        for name, image in self.images.items():
            def states(data):
                return sun.status(data), rule.status(data), rig.status(data), colour.xbe_status(data)
            self.assertEqual(states(image), want[name], name)
            coloured = colour.apply(image, enabled=True)[0]
            self.assertEqual(states(coloured), want[name][:3] + ("applied",), name)
            self.assertEqual(colour.apply(coloured, enabled=False)[0], image, name)
        # the picture does not depend on the colour step at Majestic 13
        bright = Machine(colour.apply(self.both, enabled=True)[0])
        for name, when in WHEN.items():
            self.assertEqual(bright.run(*MAJESTIC, *when), self.m["both"].run(*MAJESTIC, *when), name)

    def test_a_finished_disc_is_recognised_and_either_order_gives_the_same_bytes(self):
        self.assertEqual(sun.apply(self.both)[0], self.both)
        self.assertEqual(rule.apply(self.both)[0], self.both)
        self.assertEqual(rig.apply(self.both)[0], self.both)
        self.assertEqual(sun.apply(self.venue)[0], self.both)               # the light added to a finished Majestic 13 disc
        self.assertEqual(rig.apply(sun.apply(rule.apply(self.off)[0])[0])[0], self.both)
        self.assertEqual(sun.restore_sun(sun.restore_turf(self.both)), self.venue)
        self.assertEqual(rule.revert(rig.revert(self.both)[0])[0], rule.revert(rig.revert(sun.apply(self.venue)[0])[0])[0])
        self.assertEqual(sun.status(rule.revert(rig.revert(self.both)[0])[0]), "applied")
        self.assertEqual(sun.restore_sun(sun.restore_turf(self.light)), self.off)

    def test_nothing_else_is_accepted(self):
        def poke(data, va, new):
            out, at = bytearray(data), sun._offset(data, va, len(new))
            out[at:at + len(new)] = new
            return bytes(out)
        # a call that is not the rig's, on the day load
        for name in ("light", "both"):
            stray = poke(self.images[name], sun.DAY_HOOK_VA, b"\xe8\0\0\0\0")
            self.assertEqual(sun.status(stray), "foreign", name)
            self.assertEqual(colour.xbe_status(stray), "foreign", name)
        # Majestic 13 without its table entry, and one byte of each shared place
        self.assertEqual(rule.status(poke(self.both, sun.TABLE_VA + 49, b"\0")), "foreign")
        with self.assertRaises(sun.StadiumSunError):
            sun.apply_sun(self.venue, {15: 113})
        for va in (0x63FB0, 0x63FB8, 0x9A1E0, 0x9A230, 0x64256):
            flipped = poke(self.both, va, bytes([sun._at(self.both, va, 1)[0] ^ 1]))
            self.assertEqual((sun.status(flipped), rule.status(flipped)), ("foreign", "foreign"), hex(va))
            with self.assertRaises(ValueError):
                sun.apply(flipped)
        # the light step's jump without the rest of it is not a selector the colour step knows
        self.assertEqual(colour.xbe_status(poke(self.off, 0x64256, bytes.fromhex("e95dfdffff"))), "foreign")

    def test_no_two_owners_claim_the_same_bytes(self):
        rows = sun.xbe_reservations(self.both) + rule.reservations(self.both) + rig.reservations(self.both)
        spans = sorted((int(r["start"], 16), int(r["end"], 16), r["owner"]) for r in rows)
        for (a, b, one), (c, _d, two) in zip(spans, spans[1:]):
            self.assertLessEqual(b, c, (hex(a), one, hex(c), two))
        for name, image in self.images.items():
            from mod_editor.core import nfl2k5_bump_strength as strength
            for section in strength._sections(image):
                self.assertEqual(strength.section_digest(image, section), section.stored_digest, (name, section.index))


if __name__ == "__main__":
    unittest.main()
