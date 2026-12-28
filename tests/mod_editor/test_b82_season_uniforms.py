"""The historic teams' own uniform reads their season (nfl2k5_season_uniforms), on made-up team files."""
from pathlib import Path
from types import SimpleNamespace
import struct
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_season_uniforms as season  # noqa: E402

TEAM = 0x40


def file(style, pairs):
    raw = bytearray(b"\x5a" * (32 + TEAM + 0x1F4))
    at = 32 + TEAM
    for k in range(hs.MAX_STYLE):
        struct.pack_into("<HH", raw, at + hs.TABLE + 4 * k, *pairs.get(k + 1, (0, 0)))
    raw[at + hs.STYLE] = style
    return bytes(raw)


def shown(raw):
    style = raw[32 + TEAM + hs.STYLE]
    return style, struct.unpack_from("<HH", raw, 32 + TEAM + hs.TABLE + 4 * (style - 1))


class SeasonUniforms(unittest.TestCase):
    def disc(self, copies=True, without=()):
        """Every team of the table as the disc has it, with the copies of the season rosters."""
        self.store, self.names, entries = {}, {}, []
        for name, (style, pair, new, _years) in season.TEAMS.items():
            pairs = {style: pair, 13: (1999, 2)} | ({new: (1950, 1951)} if new != style else {})
            for prefix in ("", season.COPY) if copies else ("",):
                at = len(self.store) * 4096
                self.store[at], self.names[prefix + name] = bytearray(file(style, pairs)), at
                entries.append(SimpleNamespace(name_id=hs.name_id(f"{prefix}{name}.iff"), virtual_offset=at, size=len(self.store[at])))
            for side in "ha":
                kit = f"{name[2:4]}{side}{new}.iff"
                if kit not in without:
                    entries.append(SimpleNamespace(name_id=hs.name_id(kit), virtual_offset=0, size=0))
        base = lambda at: at - at % 4096
        archive = SimpleNamespace(entries=entries, read=lambda at, n: bytes(self.store[base(at)][at % 4096:at % 4096 + n]),
                                  write=lambda at, b: self.store[base(at)].__setitem__(slice(at % 4096, at % 4096 + len(b)), b) or len(b))
        return archive, mock.patch.object(season.hs, "team_records", lambda _raw: [(TEAM, self.club)])

    def plan(self, archive):
        """plan() with the club of each file: the made-up files carry none."""
        real = season.edit

        def edit(raw, name):
            self.club = name[2:4]
            return real(raw, name)
        with mock.patch.object(season, "edit", edit):
            return season.plan(archive)

    def test_every_team_reads_its_season_and_nothing_else_changes(self):
        archive, patch = self.disc()
        before = {name: bytes(self.store[at]) for name, at in self.names.items()}
        with patch:
            rows, done, other = self.plan(archive)
            self.assertEqual((len(rows), done, other), (2 * len(season.TEAMS), [], []))
            for at, old, new, _name in rows:
                self.assertEqual(archive.read(at, len(old)), old)
                archive.write(at, new)
            for name, at in self.names.items():
                team = season.TEAMS[name.removeprefix(season.COPY)]
                now = bytes(self.store[at])
                style, years = shown(now)
                self.assertEqual((style, years), team[2:], name)
                self.assertTrue(years[0] <= int(name.removeprefix(season.COPY)[5:9]) <= years[1], name)
                self.assertLessEqual(sum(a != b for a, b in zip(before[name], now)), 5, name)   # one pair, one number
            rows, done, other = self.plan(archive)
            self.assertEqual((rows, len(done), other), ([], 2 * len(season.TEAMS), []))

    def test_a_file_with_another_list_or_start_uniform_stays(self):
        archive, patch = self.disc(copies=False)
        at = self.names["h-05-1985-bears-1"]
        self.store[at][:] = file(1, {1: (1985, 1986)})
        at = self.names["h-02-2000-ravens-0"]
        self.store[at][:] = file(0, {4: (2004, 2004)})
        with patch:
            rows, _done, other = self.plan(archive)
        self.assertEqual(sorted(other), ["h-02-2000-ravens-0", "h-05-1985-bears-1"])
        self.assertEqual(len(rows), len(season.TEAMS) - 2)

    def test_no_team_starts_in_a_uniform_the_disc_does_not_have(self):
        archive, patch = self.disc(copies=False, without=("18h9.iff",))
        with patch:
            rows, _done, other = self.plan(archive)
        self.assertEqual(other, ["h-18-2010-giants-9"])
        self.assertEqual(len(rows), len(season.TEAMS) - 1)

    def test_the_three_teams_without_a_right_uniform_are_not_in_the_table(self):
        for name in ("h-09-1953-lions-6", "h-22-1995-steelers-0", "h-09-2015-lions-9"):
            self.assertNotIn(name, season.TEAMS)


if __name__ == "__main__":
    unittest.main()
