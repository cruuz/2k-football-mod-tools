"""Redskins '82, '87 and '91 never wear today's Commanders uniform (12/25).

They share the art code 29 with the Commanders, and the game counts style 0 as always there. On a disc without Keep
Washington Redskins their record has no years for style 1 and the classic crowd's page (nfl2k5_classic_crowd) leaves style 0
out: whatever writes a 0, a game setup, a moment or an old save, they come out in the uniform of their own year. A record
that still has years for style 1 (the option) runs as before. The game's own routines run under Unicorn on the original
executable and the original team files.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]
from mod_editor.core import nfl2k5_classic_crowd as crowd  # noqa: E402
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_moment_kits as mk  # noqa: E402
import test_b81_seamen_kit_colours as native  # noqa: E402

from test_b82_commanders_marks import RETAIL, TEAMS  # noqa: E402

IDENTITY = {1982: 165, 1987: 166, 1991: 167}
READY = native.HAVE_UC and native.HAVE_RETAIL and RETAIL.is_file()
SIDES = {"home": (native.HOME_PREV, native.HOME_NEXT, 0xE3000, 0xB30710, "h"),
         "away": (native.AWAY_PREV, native.AWAY_NEXT, 0xE30E0, 0xB30730, "a")}


def offered(year):
    return [*range(2, 9), *([10, 11] if year == 1982 else [11])]


def name(year):
    return f"h-29-{year}-redskins-2.iff"


def files(option=False):
    """The three team files as the build leaves them; with the option they keep the original's list."""
    doc, labels = mk.document(), mk.added_pairs()
    defaults = {c["file"]: c["style"] for c in doc["classic_defaults"]}
    out = {}
    with hs.Source(RETAIL) as source:
        for year in TEAMS:
            raw = source.get(name(year))
            out[name(year)] = raw if option else mk.file_edit(raw, labels[name(year)], defaults[name(year)], name(year),
                                                              mk.hidden_styles(doc)[name(year)])
    return out


def record(raw):
    (at, code), = hs.team_records(raw)
    assert code == "29"
    return raw[32 + at:32 + at + 0x1F4]


@unittest.skipUnless(READY, "Unicorn and the original disc are required")
class Hooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = native._Machine(native.composed()[3]), native._Machine(native.installed())

    def outputs(self, raw, identity, **change):
        body = bytearray(record(raw))
        self.assertEqual(struct.unpack_from("<H", body, crowd.IDENTITY_FIELD)[0], identity)
        if "own" in change:
            body[crowd.STYLE_FIELD] = change["own"]
        for m in (self.before, self.after):
            m.put_team(bytes(body), change.get("as_team", identity))
        return self.before.paths(), self.after.paths()

    def test_no_number_leads_to_todays_uniform(self):
        for year, raw in ((y, files()[name(y)]) for y in TEAMS):
            before, after = self.outputs(raw, IDENTITY[year])
            own, listed = TEAMS[year], offered(year)
            for slot in range(15):
                valid, step = after["valid", slot], after["step", slot]
                self.assertEqual((valid["eax"], valid["ecx"], valid["edx"]), (int(slot in listed), slot, 0x4444), (year, slot))
                below = max((s for s in listed if s <= slot), default=own)
                self.assertEqual((step["eax"], step["edx"], step["esi"]), (below, below, 0x5555), (year, slot))
                for key in ("home", "away", "managed"):
                    got, was = dict(after[key, slot]), dict(before[key, slot])
                    self.assertEqual(got.pop("eax"), slot if slot in listed else own, (year, key, slot))
                    was.pop("eax")
                    self.assertEqual(got, was)                     # nothing but EAX, as the original's own reader
            for va in native.COLOUR_READERS:
                self.assertEqual(before["colour", va], after["colour", va])

    def test_with_the_option_or_without_an_own_uniform_nothing_changes(self):
        for year in TEAMS:
            before, after = self.outputs(files(option=True)[name(year)], IDENTITY[year])
            self.assertEqual(before, after, year)
            before, after = self.outputs(files()[name(year)], IDENTITY[year], own=0)
            self.assertEqual(before, after, year)
        for identity in (29, 164, 168, 165 + 0x100):               # the Commanders, the neighbours, a wider number
            before, after = self.outputs(files()[name(1982)], IDENTITY[1982], as_team=identity)
            self.assertEqual(before, after, identity)

    def test_a_number_out_of_range_is_the_own_uniform(self):
        self.after.put_team(record(files()[name(1991)]), IDENTITY[1991])
        self.after.w(native.HOME_TEAM, self.after.team)
        for value in (15, 200, 0xFFFFFFFF):
            self.after.w(native.HOME_SLOT, value)
            self.assertEqual(self.after.run(0xE3010)["eax"], TEAMS[1991])


@unittest.skipUnless(READY, "Unicorn and the original disc are required")
class TeamSelect(unittest.TestCase):
    def pick(self, year, side, option=False):
        """Team Select, stepping that side back until it loads this team."""
        cpu = native.kit_cpu(native.installed())
        cpu.extra_files.update(files(option))
        cpu.team_select(cpu.team(0), cpu.team(15))
        for _ in range(151):
            if cpu.press(side, -1)["loaded"][:1] == [name(year)]:
                return cpu
        self.fail(f"Redskins '{year % 100} are not on Team Select")

    def laps(self, cpu, side):
        """(what the team opens in, all it offers from the first to the last)"""
        prev, nxt = SIDES[side][:2]
        first, seen = native.uniform_state(cpu, side), []
        for _ in range(15):
            cpu.run(prev, args=(0,))
        for _ in range(16):
            now = native.uniform_state(cpu, side)
            if not seen or seen[-1] != now:
                seen.append(now)
            cpu.run(nxt, args=(0,))
        return first, seen

    def test_they_open_in_their_own_year_and_offer_no_current_uniform(self):
        for year, side in ((1982, "home"), (1987, "away"), (1991, "home")):
            first, seen = self.laps(self.pick(year, side), side)
            self.assertEqual((first[0], first[2]), (TEAMS[year],) * 2)
            self.assertEqual([s[0] for s in seen], offered(year))
            self.assertTrue(all(s[0] == s[2] for s in seen))
            self.assertNotIn("Current Uniform", [s[1] for s in seen])

    def test_with_the_option_the_current_uniform_stays(self):
        _first, seen = self.laps(self.pick(1987, "away", option=True), "away")
        self.assertEqual(([s[0] for s in seen], seen[0][1]), (list(range(10)), "Current Uniform"))

    def test_a_setup_or_an_old_save_never_puts_them_in_todays_uniform(self):
        for year, side in ((1982, "away"), (1987, "home"), (1991, "away")):
            _prev, _next, writer, kit_name, letter = SIDES[side]
            cpu = self.pick(year, side)
            for number in (0, 1, 9, 14):                           # game setups write 0; the others can come from a save
                cpu.run(writer, ecx=number)
                cpu.run(0x617E0)                                   # the setup goes into the match
                cpu.run(0x615A0)                                   # the kit loader's names
                self.assertEqual(cpu.text(kit_name), f"29{letter}{TEAMS[year]}.iff", (year, number))
                cpu.run(0x2C0B70)                                  # the uniform's card on Team Select
                self.assertEqual(cpu.r(0xAE2B3C if side == "home" else 0xAE2B40), TEAMS[year])
                cpu.looked_up.clear()
                cpu.run(0xF47F0)                                   # the helmets of the loading screen
                self.assertIn(f"_{TEAMS[year]}", [t for t in cpu.looked_up if "29_" in t][0])


if __name__ == "__main__":
    unittest.main()
