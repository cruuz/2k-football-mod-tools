"""b81 squads, PS5 (Noah 11/29 "Go with recs": "Practice squads go to 16 (real 16 + 1 international if the layout allows):
rebuild the roster capacity layout"): the roster capacity layout carries 16 reserves a club, the international pathway's
17th for every club, and composes with the two extra created teams.

Before: the capacity arena (0xCA000, 4,096 records; every SOFTDRINK build since beta 79) wrote the reserve schema's
overflow block with its reserves OFF (12 a club) and refused both 16 reserves and the extra created teams
("capacity growth composes with neither ..."). On that code these tests fail: nfl2k5_roster_arena.capacity_layout does not
exist, migrate(capacity_records=..., created_teams_extra=2) raises, and the executable options refuse the composition.

The roster tests need the private v0.9 RC main roster (env.sh NFL2K5_V09_ROST_BODY, a 4,096-record capacity arena) or the
retail extraction; the executable tests the released and RC v0.9 executables (NFL2K5_V09_RELEASED_XBE, NFL2K5_V09_XBE).
"""
from __future__ import annotations

import hashlib
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_arena_growth as growth
from mod_editor.core import nfl2k5_practice_squad as ps
from mod_editor.core.nfl2k5_save_rost import decode

V09_BODY = Path(os.environ.get("NFL2K5_V09_ROST_BODY", "/home/noah/2k-worktrees/.b77-scratch/b81/fixtures/v09rc/rost_body.bin"))
V09_BODY_SHA = "3c0c3cb6"
V09_XBE = Path(os.environ.get("NFL2K5_V09_RELEASED_XBE", "/home/noah/2k-worktrees/.b77-scratch/b81/fixtures/v09/default.xbe"))
V09_RC_XBE = Path(os.environ.get("NFL2K5_V09_XBE", "/home/noah/2k-worktrees/.b77-scratch/b81/fixtures/v09rc/default.xbe"))
EXTRACTION = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", "/media/noah/Storage/for codex 1.0/extracted")) / "ESPN NFL 2K5 (USA)"


def v09_body(test):
    if not V09_BODY.is_file():
        test.skipTest("the v0.9 RC main roster (NFL2K5_V09_ROST_BODY) is absent")
    data = V09_BODY.read_bytes()
    if not hashlib.sha256(data).hexdigest().startswith(V09_BODY_SHA):
        test.skipTest("the v0.9 RC main roster differs from its pin")
    return data


def retail_rost(test):
    if not (EXTRACTION / "vc_53450030/0").is_file():
        test.skipTest("the retail extraction's ROST pack is absent")
    from mod_editor.core import nfl2k5_team_history as history
    from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
    require_nfl_retail_packs(EXTRACTION)
    with history._outer_image()(EXTRACTION) as archive:
        entry = history._entry(archive)
        return archive.read(entry.virtual_offset, entry.size)


def owners(document):
    """Primary indices on any team (active or reserve) or on the free-agent list."""
    pool = document.tables["primary"]
    held = set()
    for team in document.teams:
        held.update((offset - pool.offset) // 84 for offset in team.player_offsets)
    squads = ps.validate_roster(document.original)
    for indices in squads.values():
        held.update(indices)
    fa = document.tables["free_agents"]
    for i in range(fa.count):
        target = document.rel(fa.offset + 4 * i)
        held.add((target - pool.offset) // 84)
    return held


def text(document, field):
    target = document.rel(field)
    if target is None:
        return None
    raw = document.original[target:target + 80]
    out = []
    for i in range(0, 80, 2):
        c = raw[i] | raw[i + 1] << 8
        if not c:
            break
        out.append(chr(c))
    return "".join(out)


class LayoutTests(unittest.TestCase):
    def test_an_earlier_capacity_arena_had_its_reserves_off(self):
        # the problem (PS5): every capacity roster before this change carries the block with its reserves off: 12 a club
        doc = decode(v09_body(self))
        self.assertIsNotNone(arena.capacity_descriptor(doc.original, doc.layout))
        self.assertFalse(doc.overflow.reserves_enabled)
        self.assertEqual({doc.overflow.limit(c) for c in range(32)}, {12})

    def test_the_capacity_layout_carries_sixteen_and_every_clubs_international_seventeenth(self):
        before = v09_body(self)
        after, receipt = arena.capacity_layout(before)
        doc = decode(after)
        self.assertEqual((len(after), doc.layout.arena_size), (len(before), arena.CAPACITY_ARENA_SIZE))
        self.assertTrue(doc.overflow.reserves_enabled)
        self.assertEqual(doc.overflow.eligible_mask, arena.CAPACITY_ELIGIBLE_MASK)
        self.assertEqual({doc.overflow.limit(c) for c in range(32)}, {17})
        self.assertEqual(receipt["changed"], ["reserves"])
        # in place: only the block's flag, mask and seal change (the clubs' metadata takes the overflow-aware form with
        # a club's next squad change)
        block = doc.layout.root + arena.block_offset(doc.layout.arena_size)
        changed = [i - block for i in range(len(before)) if before[i] != after[i]]
        self.assertTrue(changed)
        self.assertTrue(all(20 <= i < 32 for i in changed), changed)
        again, receipt = arena.capacity_layout(after)
        self.assertEqual((again, receipt["already_applied"]), (after, True))
        ps.validate_save(after)

    def test_extra_created_teams_compose_and_every_player_keeps_his_record_and_names(self):
        before = v09_body(self)
        after, receipt = arena.capacity_layout(before, created_teams_extra=2)
        self.assertEqual(receipt["changed"], ["reserves", "created_teams_extra"])
        a, b = decode(before), decode(after)
        self.assertEqual((len(a.teams), len(b.teams)), (52, 54))
        self.assertEqual(b.overflow.extra_teams, 2)

        def view(d):
            pool = d.tables["primary"]
            teams = []
            for team in d.teams[:52]:
                players = []
                for off in team.player_offsets:
                    record = bytearray(d.original[off:off + 84])
                    for f in arena.TABLE_POINTERS["primary"]:
                        record[f:f + 4] = bytes(4)
                    players.append((bytes(record), text(d, off + 0x10), text(d, off + 0x14)))
                teams.append((team.asset_id, text(d, team.offset + 0x104), text(d, team.offset + 0x108), players))
            fa = d.tables["free_agents"]
            free = [(d.rel(fa.offset + 4 * i) - pool.offset) // 84 for i in range(fa.count)]
            names = [(text(d, pool.offset + 84 * i + 0x10), text(d, pool.offset + 84 * i + 0x14)) for i in range(pool.count)]
            return teams, free, names

        self.assertEqual(view(a), view(b))
        self.assertEqual([(t.asset_id, text(b, t.offset + 0x104), text(b, t.offset + 0x108)) for t in b.teams[52:]],
                         [(250, "Created 3", "USER3"), (251, "Created 4", "USER4")])
        labels = b.tables["team_labels"]
        self.assertEqual([text(b, labels.offset + 8 * i) for i in (36, 37)], ["User C", "User D"])
        records, old_end = arena.capacity_descriptor(after, b.layout)
        self.assertEqual(records, arena.capacity_descriptor(before, a.layout)[0])
        self.assertEqual(old_end, arena.capacity_descriptor(before, a.layout)[1] + 1016)
        self.assertGreaterEqual(arena.capacity_spare(after), 0)
        self.assertEqual(b.to_bytes(), after)                  # the codec writes the same bytes back
        ps.validate_save(after)

    def test_the_worst_case_every_club_full_plus_the_extra_teams(self):
        # all 32 clubs at 53 active + 17 reserves (65 physical slots + 5 overflow rows), both extra created teams at 53.
        # The players come off the free-agent list (eligible men: active record, not retired, not a prospect).
        payload = bytearray(arena.capacity_layout(v09_body(self), created_teams_extra=2)[0])
        doc = decode(bytes(payload))
        pool, fa = doc.tables["primary"], doc.tables["free_agents"]
        free = [(doc.rel(fa.offset + 4 * i) - pool.offset) // 84 for i in range(fa.count)]
        squads = ps.validate_roster(bytes(payload))
        need = sum(max(0, 53 - len(t.player_offsets)) for t in doc.teams[:32]) + 32 * 17 + 2 * 53 \
            - sum(len(v) for c, v in squads.items() if c < 32)
        self.assertGreaterEqual(len(free), need + 1)
        taken = free[:need + 1]
        kept = free[need + 1:]
        for i in range(fa.count):                               # the free-agent list without them (field-relative)
            field = fa.offset + 4 * i
            struct.pack_into("<i", payload, field, pool.offset + 84 * kept[i] - field + 1 if i < len(kept) else 0)
        struct.pack_into("<I", payload, doc.layout.root + 0x38, len(kept))
        self.assertEqual(decode(bytes(payload)).tables["free_agents"].count, len(kept))
        take = iter(taken)
        for c, team in enumerate(doc.teams):
            if 32 <= c < 52:
                continue
            active = [(o - pool.offset) // 84 for o in team.player_offsets]
            reserves = list(squads.get(c, ())) if c < 32 else []
            while len(active) < 53:
                active.append(next(take))
            while c < 32 and len(reserves) < 17:
                reserves.append(next(take))
            arena.repack(payload, decode(bytes(payload)), c, active[:53], reserves)
        extra = next(take)
        full = bytes(payload)
        doc = decode(full)
        squads = ps.validate_save(full)
        self.assertEqual([len(squads[c]) for c in range(32)], [17] * 32)
        self.assertEqual([len(doc.teams[c].player_offsets) for c in list(range(32)) + [52, 53]], [53] * 34)
        self.assertTrue(all(len([i for i in doc.overflow.rows[c] if i != arena.EMPTY]) == 5 for c in range(32)))
        held = [i for c in range(32) for i in squads[c]] + \
               [(o - pool.offset) // 84 for t in doc.teams[:32] + doc.teams[52:] for o in t.player_offsets]
        self.assertEqual(len(held), len(set(held)))
        self.assertEqual(doc.to_bytes(), full)                 # round trip through the codec
        self.assertEqual(len(full), len(v09_body(self)))       # no growth: the arena keeps its size
        # nothing past the arena's own storage: the 18th reserve and the 71st player are refused
        actives = [(o - pool.offset) // 84 for o in doc.teams[0].player_offsets]
        with self.assertRaises(arena.ArenaError):
            arena.repack(bytearray(full), doc, 0, actives, list(squads[0]) + [extra])
        with self.assertRaises(arena.ArenaError):
            arena.repack(bytearray(full), doc, 0, actives + [extra], list(squads[0]))
        # the tail (descriptor, block header, the champions history after the block, a save's auxiliary bytes) stays put
        root, size = doc.layout.root, doc.layout.arena_size
        block = root + arena.block_offset(size)
        layout_only = arena.capacity_layout(v09_body(self), created_teams_extra=2)[0]
        self.assertEqual(full[block - 16:block + 20], layout_only[block - 16:block + 20])
        self.assertEqual(full[block + 24:block + 32], layout_only[block + 24:block + 32])
        self.assertEqual(full[block + arena.BLOCK_SIZE:root + size], layout_only[block + arena.BLOCK_SIZE:root + size])

    def test_retail_growth_composes_with_the_extra_teams_by_giving_up_class_records(self):
        raw = retail_rost(self)
        plain, receipt = arena.migrate(raw, reserves_16=False, capacity_records=612)
        teams, receipt2 = arena.migrate(raw, reserves_16=False, capacity_records=612, created_teams_extra=2)
        a, b = decode(plain), decode(teams)
        self.assertEqual((len(a.teams), len(b.teams)), (52, 54))
        self.assertTrue(a.overflow.reserves_enabled and b.overflow.reserves_enabled)
        fewer = a.tables["primary"].count - b.tables["primary"].count
        self.assertEqual(fewer, -(-(arena.CREATED_TEAMS_BYTES - arena.capacity_spare(plain)) // arena.CAPACITY_RECORD_BYTES))
        self.assertGreaterEqual(arena.capacity_spare(teams), 0)
        self.assertEqual(receipt2["squads_layout"]["changed"], ["created_teams_extra"])   # the growth wrote the reserves on
        self.assertTrue(arena.migrate(teams, reserves_16=False, capacity_records=612, created_teams_extra=2)[1]["already_applied"])
        ps.validate_save(teams)


class ExecutableTests(unittest.TestCase):
    def test_capacity_growth_implies_sixteen_reserves_and_composes_with_extra_teams(self):
        self.assertEqual(growth.options(False, 0, True), 0x300)
        self.assertEqual(growth.options(True, 2, True), 0x302)
        self.assertEqual(growth.options(True, 0, False), 0x100)

    def test_the_runtime_turns_the_reserves_on_when_an_arena_loads(self):
        from mod_editor.core import nfl2k5_roster_arena_code as code
        from mod_editor.core import nfl2k5_roster_arena_code_b81 as frozen
        self.assertNotEqual(code.CAPACITY_CODE, frozen.PRE_SQUADS_CAPACITY_CODE)
        source = (ROOT / "tools/roster_arena/lifecycle.h").read_text()
        self.assertIn("reserves_on();", source)
        self.assertLessEqual(growth.CAPACITY_OPTION_OFFSET + 4, growth.CODE_SIZE)

    def _upgrade(self, path):
        if not path.is_file():
            self.skipTest(f"{path} is absent")
        before = path.read_bytes()
        self.assertEqual(growth.status(before), "previous")
        settings = growth.read_settings(before)
        self.assertEqual((settings["capacity"], settings["reserves_16"], settings["pre_squads"]), (True, False, True))
        after, receipt = growth.apply(before, reserves_16=False, capacity=True)
        self.assertTrue(receipt["upgraded"])
        self.assertEqual(growth.status(after), "applied")
        settings = growth.read_settings(after)
        self.assertEqual((settings["capacity"], settings["reserves_16"], settings["pre_squads"]), (True, True, False))
        self.assertEqual(growth.apply(after, reserves_16=False, capacity=True)[1]["already_applied"], True)
        self.assertEqual(ps.status(after), ps.status(before))
        # only the runtime's own allocation, the hooks and bridges that name its labels and section digests change
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        from mod_editor.core.nfl2k5_bump_strength import _sections
        site = growth.allocation(after)
        allowed = [(rdata.offset_of(after, site["va"]), rdata.offset_of(after, site["va"]) + growth.CODE_SIZE)]
        allowed += [(rdata.offset_of(after, va), rdata.offset_of(after, va) + len(b))
                    for _, va, b, _ in growth.sites(site["va"], True, growth._my_career_present(after))]
        allowed += [(s.header_offset + 36, s.header_offset + 56) for s in _sections(after)]
        from mod_editor.core import nfl2k5_xbe_space as space
        allowed += [(space.DIRECTORY, space.PAGE)]               # the allocator directory's code digests
        if space.is_scaleout(after):                             # and the scale-out directory's
            allowed += [(space.SCALE_DIRECTORY, space.SCALE_DIRECTORY + space.PAGE)]
        stray = [i for i in range(len(before)) if before[i] != after[i] and not any(a <= i < b for a, b in allowed)]
        self.assertEqual(stray, [])
        return after

    def test_the_released_v09_runtime_upgrades_in_place(self):
        self._upgrade(V09_XBE)

    def test_the_v09_rc_runtime_league_one_form_upgrades_in_place(self):
        self._upgrade(V09_RC_XBE)


if __name__ == "__main__":
    unittest.main()
