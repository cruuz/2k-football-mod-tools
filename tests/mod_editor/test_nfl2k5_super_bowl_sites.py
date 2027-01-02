"""Franchise Super Bowls LXVI to LXX: the game's own venue lookup (0x1332B0) run in Unicorn for season indexes 0 to 127.

Needs Unicorn, ``NFL2K5_RETAIL_XBE`` and ``NFL2K5_RETAIL_XISO``; ``SB1_BUILT`` (a finished disc) adds the same runs on a
built executable and roster. It shows which row the game's code returns and what that row holds, not a running franchise.
"""
from __future__ import annotations

import os
import random
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_super_bowl_sites as sites
from mod_editor.core import nfl2k5_xbe_space as space

RETAIL_XBE, RETAIL_XISO = os.environ.get("NFL2K5_RETAIL_XBE", ""), os.environ.get("NFL2K5_RETAIL_XISO", "")
BUILT = os.environ.get("SB1_BUILT", "")
try:
    import unicorn  # noqa: F401
except Exception:  # noqa: BLE001
    unicorn = None
HOSTS = {"h45": ("Super Bowl LXVI", "s14"), "h46": ("Super Bowl LXVII", "s00"), "h47": ("Super Bowl LXVIII", "s17"),
         "h49": ("Super Bowl LXIX", "s27"), "h40": ("Super Bowl LXX", "s37")}
LOOKUP, INDEX, ROSTER = 0x1332B0, 0xE576B8, 0xB72918
ROST, HEAD, STACK, RETURN = 0x40000000, 0x50000000, 0x60000000, 0x70000000


class Game:
    """The executable and the loaded roster in one CPU; ``ask(index)`` runs the lookup, memory persists between calls."""

    def __init__(self, xbe, body):
        from unicorn import UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, Uc
        from mod_editor.core import nfl2k5_modern_metlife as mm
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image, page = XbeImage(xbe), lambda n: -(-n // 0x1000) * 0x1000
        rows = mm._stadium_records(bytes(body))
        self.first, self.count, body = rows[0][0], len(rows), bytearray(body)
        for offset, _fields in rows:
            for field, _name in mm.ROST_STRING_FIELDS:
                at = offset + field
                struct.pack_into("<I", body, at, ROST + at + struct.unpack_from("<i", body, at)[0] - 1)
        self.mu = mu = Uc(UC_ARCH_X86, UC_MODE_32)
        mu.mem_map(image.base, page(image.image_size), UC_PROT_ALL)
        for section in image.sections:
            mu.mem_write(section.start, image.data[section.raw:section.raw + min(section.raw_size, section.size)])
        for base, size in ((ROST, len(body)), (HEAD, 0x1000), (STACK, 0x10000), (RETURN, 0x1000)):
            mu.mem_map(base, page(size), UC_PROT_ALL)
        mu.mem_write(ROST, bytes(body))
        mu.mem_write(HEAD + 0x10, struct.pack("<II", self.count, ROST + self.first))
        mu.mem_write(ROSTER, struct.pack("<I", HEAD))
        self.size = len(body)

    def ask(self, index):
        from unicorn import x86_const as r
        mu, esp = self.mu, STACK + 0x8000
        kept = {r.UC_X86_REG_EBX: 0x11111111, r.UC_X86_REG_ESI: 0x22222222, r.UC_X86_REG_EDI: 0x33333333,
                r.UC_X86_REG_EBP: 0x44444444}
        for reg, value in kept.items():
            mu.reg_write(reg, value)
        mu.mem_write(INDEX, struct.pack("<I", index & 0xFFFFFFFF))
        mu.mem_write(esp, struct.pack("<I", RETURN))
        mu.reg_write(r.UC_X86_REG_ESP, esp)
        mu.emu_start(LOOKUP, RETURN, count=2_000_000)
        assert {k: mu.reg_read(k) for k in kept} == kept and mu.reg_read(r.UC_X86_REG_ESP) == esp + 4
        at = mu.reg_read(r.UC_X86_REG_EAX) - ROST - self.first
        assert at >= 0 and at % 0x80 == 0 and at // 0x80 < self.count
        return at // 0x80

    def roster(self):
        return bytes(self.mu.mem_read(ROST, self.size))

    def row(self, number):
        body, at = self.roster(), self.first + 0x80 * number

        def text(field):
            p = q = struct.unpack_from("<I", body, at + field)[0] - ROST
            while body[q:q + 2] != b"\0\0":
                q += 2
            return body[p:q].decode("utf-16le")
        return dict(name=text(0), location=text(8), code=text(12), display=text(16), label=text(20),
                    words=struct.unpack_from("<I", body, at + 4) + struct.unpack_from("<2I", body, at + 0x18),
                    climate=body[at + 0x28:at + 0x7C])


def _disc(path):
    from mod_editor.core import mod_build, nfl2k5_modern_metlife as mm, nfl2k5_roster_records as rr
    with mm._outer_image()(str(path)) as image:
        e = image.entries[mm.ROST_OUTER_INDEX]
        body = image.read(e.virtual_offset, e.size)[rr.RESOURCE_HEADER_SIZE:]
    return mod_build._xbe_bytes(Path(path)), body


class Lookup:
    """The checks, on ``cls.xbe`` / ``cls.body``."""

    def setUp(self):
        self.table = sites.table_for(self.body, HOSTS)
        self.patched = sites.apply(self.xbe, self.table)[0]
        self.old = Game(self.xbe, self.body)
        self.before = [self.old.ask(i) for i in range(6)]
        self.old.ask(10)     # a finished disc has the table already and wrote LXVI into the row: back to the neutral stadium

    def check(self, game, index):
        row = game.ask(index)
        if index < 5:
            self.assertEqual(row, self.before[index], index)
            return
        self.assertEqual(row, self.before[5], index)
        have, plain = game.row(row), self.old.row(self.before[5])
        if index >= 10:
            self.assertEqual(have, plain, index)
            return
        event, source = HOSTS[sites.CODES[index - 5]]
        from mod_editor.core import nfl2k5_modern_metlife as mm
        number = next(i for i, (_o, f) in enumerate(mm._stadium_records(bytes(self.body))) if f["asset_code"][1] == source)
        want = dict(self.old.row(number), name=event, code=sites.CODES[index - 5], label="")
        self.assertEqual(have, want, index)

    def test_every_season_index_from_0_to_127(self):
        for index in range(128):
            with self.subTest(fresh=index):
                self.check(Game(self.patched, self.body), index)
        game = Game(self.patched, self.body)
        order = list(range(128)) + list(range(127, -1, -1)) + random.Random(66).choices(range(12), k=200)
        for index in order:        # one session: new seasons, another franchise loaded, back again
            self.check(game, index)

    def test_only_the_one_row_and_its_strings_change(self):
        from mod_editor.core import nfl2k5_modern_metlife as mm
        game = Game(self.patched, self.body)
        start = game.roster()
        offset, fields = next((o, f) for o, f in mm._stadium_records(bytes(self.body)) if f["asset_code"][1] == "s45")
        block = fields["name"][0]
        allowed = set(range(offset, offset + 0x7C)) | set(range(block, block + 132))
        for index in range(5, 10):
            game.ask(index)
            now = game.roster()
            self.assertLessEqual({i for i in range(len(now)) if now[i] != start[i]}, allowed)
        game.ask(10)
        self.assertEqual(game.roster(), start)

    def test_a_season_without_its_bundles_keeps_the_neutral_stadium(self):
        if self.patched == self.xbe:
            self.skipTest("a finished disc keeps its own table; the original's run checks this")
        some = {k: v for k, v in HOSTS.items() if k != "h47"}
        game = Game(sites.apply(self.xbe, sites.table_for(self.body, some))[0], self.body)
        for index in (6, 7, 8, 7):
            self.assertEqual(game.row(game.ask(index))["code"], {6: "h46", 7: "s45", 8: "h49"}[index])

    def test_a_roster_with_another_row_layout_is_left_alone(self):
        from mod_editor.core import nfl2k5_modern_metlife as mm
        offset = next(o for o, f in mm._stadium_records(bytes(self.body)) if f["asset_code"][1] == "s45")
        body = bytearray(self.body)
        struct.pack_into("<i", body, offset + 0x14, struct.unpack_from("<i", body, offset + 0x14)[0] - 2)
        game = Game(self.patched, body)
        start = game.roster()
        for index in (5, 9, 40):
            self.assertEqual(game.ask(index), self.before[5])
        self.assertEqual(game.roster(), start)

    def test_install_is_idempotent_and_refuses_another_table(self):
        again, receipt = sites.apply(self.patched, self.table)
        self.assertEqual((again, receipt["status"]), (self.patched, "already_applied"))
        with self.assertRaises(sites.SuperBowlSitesError):
            sites.apply(self.patched, sites.table_for(self.body, {}))
        self.assertEqual(space.status(self.patched), "applied")


@unittest.skipUnless(unicorn is not None and RETAIL_XBE and RETAIL_XISO, "Unicorn, NFL2K5_RETAIL_XBE and NFL2K5_RETAIL_XISO needed")
class RetailLookup(Lookup, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xbe, cls.body = Path(RETAIL_XBE).read_bytes(), _disc(RETAIL_XISO)[1]

    def test_the_season_0_venue_gives_the_same_bytes_in_either_order(self):
        from mod_editor.core import nfl2k5_season_length as season
        ready = space.apply(self.xbe, sites.REQUESTS, scaleout=True)[0]
        one = season.apply(sites.apply(ready, self.table)[0], groups=season.XBE_GROUPS, year=2026)[0]
        two = sites.apply(season.apply(ready, groups=season.XBE_GROUPS, year=2026)[0], self.table)[0]
        self.assertEqual(one, two)


@unittest.skipUnless(unicorn is not None and BUILT, "Unicorn and SB1_BUILT needed")
class BuiltLookup(Lookup, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xbe, cls.body = _disc(BUILT)


class Placement(unittest.TestCase):
    def test_only_the_weather_the_light_rig_and_the_broadcast_look_follow(self):
        from mod_editor.core import nfl2k5_menu_areas as areas
        from mod_editor.core import nfl2k5_broadcast_look as look   # behind every other owner, by design
        self.assertEqual(look.REQUEST_OWNERS[-1:], ("audible_look",))
        at = space.LATE_OWNERS.index(sites.OWNER)
        self.assertEqual(space.LATE_OWNERS[at + 1:], (
            "nfl2k5_rain_snow", "nfl2k5_rain_snow_tables", "nfl2k5_rain_snow_state", "nfl2k5_snow_ground",
            "nfl2k5_majestic13_rig", *look.REQUEST_OWNERS[:-1],
            *dict.fromkeys(r[0] for area in areas.AREAS if area.program for r in area.module.REQUESTS),   # b82: the areas of the menus
            "audible_look",                                                 # b82: the broadcast look's last piece, behind the areas
            "nfl2k5_new_league", "nfl2k5_new_league_state", "nfl2k5_open_catch", "nfl2k5_qb_break",
            "nfl2k5_overturn_log", "nfl2k5_suggested_call", "nfl2k5_career_starter", "nfl2k5_fantasy_pool"))                 # hotfix 81.1: the score fix; 81.2: the suggested call, the career starter, last of all

    def test_the_audible_panel_moves_only_the_new_league(self):
        union = list(space.dormant_union())
        self.assertTrue({sites.OWNER, "nfl2k5_majestic13_rig", "audible_look", "nfl2k5_new_league"} <= {r[0] for r in union})
        place = lambda rows: {(a["owner"], a["kind"], a.get("owner_offset", 0)): a["va"] for a in space.plan(rows)["allocations"]  # noqa: E731
                              if a["owner"] != space.DIRECTORY_OWNER}
        whole, without = place(union), place([r for r in union if r[0] != "audible_look"])
        self.assertEqual({key[0] for key in whole if key not in without}, {"audible_look"})
        self.assertLessEqual({key[0] for key, va in without.items() if whole[key] != va}, {"nfl2k5_new_league", "nfl2k5_new_league_state", "nfl2k5_open_catch", "nfl2k5_qb_break",
                                                                                                  "nfl2k5_overturn_log", "nfl2k5_suggested_call", "nfl2k5_career_starter", "nfl2k5_fantasy_pool"})


if __name__ == "__main__":
    unittest.main()
