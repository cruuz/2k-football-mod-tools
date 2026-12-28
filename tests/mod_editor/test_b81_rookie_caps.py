"""b81 rookie caps: the table of draft class ranges on every generated prospect.

The table is repeated below (DT pass rush ends at 79), so a wrong number in the module fails. The class tests run the game's own class
generator under Unicorn and compare each prospect right before and right after the added step."""
from __future__ import annotations

import inspect
import unittest

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_draft_class as draft_class
from mod_editor.core import nfl2k5_lineman_rating as lineman
from mod_editor.core import nfl2k5_rookie_caps as caps
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, Machine, retail_bytes, retail_roster

LIST = """
QB OVR 82-58 SPD 92-44 AGL 94-40 STR 57-20 PST 97-75 PAC 84-63 PRC 74-42 SCR 97-40 BTK 84-5 COM 74-42 CON 49-1 AGG 97-40 STM 15
HB OVR 82-58 SPD 99-78 AGL 100-75 STR 72-48 SEC 89-68 BTK 94-65 CAT 80-50 RRT 72-30 COM 72-40 CON 19-0 AGG 94-50 PBK 39-5 RBK 20-0 STM speed
WR OVR 83-58 SPD 100-80 AGL 100-83 JMP 98-70 STR 62-28 CAT 89-70 RRT 92-63 BTK 72-42 SEC 89-70 COM 72-40 AGG 87-30 CON 49-1 RBK 44-10 STM speed
TE OVR 82-58 SPD 92-68 AGL 87-63 CAT 85-65 RRT 77-50 SEC 85-65 COM 72-40 AGG 87-60 CON 49-1 RBK 64-35 PBK 54-25 STM speed
T OVR 82-58 SPD 65-28 AGL 62-32 STR 97-77 PBK 88-65 RBK 86-63 CON 49-1 COM 72-40 AGG 84-54 STM 100
G OVR 82-58 SPD 65-28 AGL 62-32 STR 97-77 PBK 84-59 RBK 90-67 COM 69-38 CON 29-0 AGG 90-67 STM 100
C OVR 79-55 SPD 65-28 AGL 62-32 STR 95-77 PBK 77-56 RBK 90-67 COM 65-35 CON 39-0 AGG 90-67 STM 100
DT OVR 83-58 SPD 72-35 AGL 69-35 STR 98-75 RCOV 90-68 PRSH 79-54 TAK 94-80 COM 69-38 CON 19-0 AGG 92-67 STM speed-25
EDGE OVR 83-58 SPD 92-65 AGL 84-65 STR 82-62 RCOV 86-63 PRSH 89-65 TAK 86-74 CVR 66-30 COM 69-35 CON 29-0 AGG 82-60 STM speed-15
LB OVR 83-58 SPD 92-70 AGL 87-70 STR 72-54 RCOV 89-67 PRSH 74-47 TAK 89-72 CVR 72-40 COM 72-40 CON 49-0 AGG 72-50 STM speed
SS OVR 83-58 SPD 95-80 AGL 93-80 STR 74-48 CVR 85-63 RCOV 72-40 PRSH 54-10 TAK 80-58 COM 72-40 CON 49-0 AGG 54-35 STM speed
FS OVR 83-58 SPD 95-80 AGL 93-80 STR 74-42 CVR 85-63 RCOV 67-30 PRSH 54-10 TAK 76-54 COM 72-40 CON 39-0 AGG 54-35 STM speed
CB OVR 83-58 CVR 88-67 SPD 100-85 AGL 99-85 STR 56-25 RCOV 49-15 PRSH 40-0 TAK 68-35 COM 72-40 CON 49-0 AGG 30-5 STM speed
"""
CLASS, SPECIALISTS = 380, (1, 2, 8)          # K, P, FB


class ListTests(unittest.TestCase):
    def test_the_table_is_the_list(self):
        seen = set()
        for line in LIST.strip().splitlines():
            name, *words = line.split()
            row = dict(zip(words[::2], words[1::2]))
            rule = row.pop("STM")
            wanted = {k: tuple(map(int, v.split("-"))) for k, v in row.items()}
            mine = {k: v for k, v in caps.CAPS[name].items() if k != "STM" and k not in caps.ADDED.get(name, {})}
            self.assertEqual(mine, wanted, name)
            self.assertEqual(caps.CAPS[name]["STM"],
                             int(rule) if rule.isdigit() else (caps.SPEED_LESS, int(rule.partition("-")[2] or 0)), name)
            seen.add(name)
        self.assertEqual(seen, set(caps.CAPS))
        self.assertEqual(caps.ADDED, {"TE": {"STR": (76, 52)}})       # the one range that is ours
        self.assertEqual([p for p, n in zip(draft_class.POSITIONS, caps.BY_CODE) if n is None], ["K", "P", "FB"])

    def test_only_ratings_that_count_for_the_overall_move(self):
        from mod_editor.core import nfl2k5_my_career_prospects as prospects
        for code, name in enumerate(caps.BY_CODE):
            if name:
                fields = {o for row in prospects._SCALES[code][2] for o, _share in prospects._GROUPS[row[3]][4]}
                self.assertEqual({k for k in caps.CAPS[name] if k in caps.FIELDS and caps.FIELDS[k] in fields},
                                 set(caps.DRIVERS[name]), name)

    def test_the_options(self):
        self.assertEqual({k: v["rookie_caps"] for k, v in mod_build.PRESETS.items()},
                         {"softdrink_basic": False, "softdrink_advanced": False, "softdrink_experimental": False})
        source = inspect.getsource(mod_build._build)
        self.assertLess(source.index("_apply_rookie_caps("), source.index("_apply_majestic13_rig_in_place("))
        self.assertLess(space.LATE_OWNERS.index(caps.OWNER), space.LATE_OWNERS.index("nfl2k5_majestic13_rig"))
        self.assertIn(caps.REQUESTS[0], (space.ROOKIE_CAPS_REQUEST,))
        self.assertLessEqual(len(caps.BUILD_CAPTION), 60)


class OwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.built, cls.receipt = caps.apply(cls.retail)

    def test_on_again_and_off(self):
        self.assertEqual((caps.status(self.retail), caps.status(self.built)), ("retail", "applied"))
        self.assertEqual(caps.apply(self.built)[0], self.built)
        self.assertFalse(self.receipt["runtime_witnessed"])
        off = caps.apply(self.built, enabled=False)[0]
        self.assertEqual((caps.status(off), XbeImage(off).read(caps.HOOK_VA, 5)), ("retail", caps.HOOK_BEFORE))
        self.assertEqual(caps.apply(off)[0], self.built)

    def test_outside_its_own_code_only_the_one_call_changes(self):
        old, new = XbeImage(self.retail), XbeImage(self.built)
        text = [va for va in range(0x11000, 0x3F0000, 0x1000) if old.read(va, 0x1000) != new.read(va, 0x1000)]
        self.assertEqual(text, [caps.HOOK_VA & ~0xFFF])
        a, b = old.read(text[0], 0x1000), new.read(text[0], 0x1000)
        spots = {text[0] + i for i in range(0x1000) if a[i] != b[i]}
        self.assertLessEqual(spots, set(range(caps.HOOK_VA + 1, caps.HOOK_VA + 5)))

    def test_a_foreign_generator_is_refused(self):
        for va in (0x2BE84B, 0x2BE8D7, 0x246D85):
            broken = bytearray(self.retail)
            broken[XbeImage(self.retail).offset(va, 1)] ^= 0xFF
            self.assertEqual(caps.status(bytes(broken)), "foreign", hex(va))
            with self.assertRaises(caps.RookieCapsError):
                caps.apply(bytes(broken))

    def test_it_stands_beside_the_other_generator_owners(self):
        from mod_editor.core import nfl2k5_season_length as season, nfl2k5_star_career as stars
        payload = lineman.apply(draft_class.apply(season.apply(self.retail, groups=("year",))[0])[0])[0]
        payload = caps.apply(stars.apply(payload)[0])[0]
        self.assertEqual([m.status(payload) for m in (caps, lineman, draft_class, stars)], ["applied"] * 4)


def _class(payload, body, seed):
    """[(record before the step, after it, overall before, overall after)] of a second class, and the random state."""
    m = Machine(payload, trace_writes=False)
    size = len(body) - 0x40
    m.uc.mem_write(m.ARENA + 0x300, body)
    for address, value in ((0xB72804, m.ARENA + 0x300), (0xB72808, max(size, 0x91000)), (0xB7280C, size)):
        m.put(address, value)
    m.fixup_roster(m.ARENA + 0x340)
    m.seed(seed)
    for address, value in ((0xE5FF80, 4), (0xE60120, 0), (0xE6000C, 5), (0xE60010, 5)):
        m.put(address, value)
    m.leaf(0x177990, lambda: m.ret(pop=4), reason="progress renderer only")
    m.leaf(0x14E520, lambda: m.ret(), reason="informational dialog only")
    m.call(0x13EE10, budget=2_000_000_000)
    m.call(0x2BDB00, budget=4_000_000_000)
    m.call(0x2BDA90, budget=2_000_000_000)
    before, after = [], []
    for at, rows in ((caps.HOOK_VA, before), (caps.HOOK_VA + 5, after)):
        m.uc.hook_add(m.u.UC_HOOK_CODE, lambda *_a, rows=rows: rows.append(bytes(m.uc.mem_read(m.reg("ESI"), 84))),
                      begin=at, end=at)
    m.call(0x2BE940, ecx=CLASS, budget=4_000_000_000)
    spare = m.ARENA + 0x1F0000

    def overall(raw):
        m.uc.mem_write(spare, raw)
        return m.call(0x246D90, ecx=spare)
    root = m.get(0xB72918)
    count, first = m.get(root), m.get(root + 4)
    records = bytes(m.uc.mem_read(first, 84 * count))
    others = {i: records[84 * i:84 * i + 84] for i in range(count) if not records[84 * i + 8] & 0x10}
    return [(b, a, overall(b), overall(a)) for b, a in zip(before, after)], others


@unittest.skipUnless(HAVE_UC, "unicorn is not installed")
class ClassTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = lineman.apply(draft_class.apply(retail_bytes())[0])[0]
        body = retail_roster()
        cls.plain, cls.others_plain = _class(base, body, 7)
        cls.rows, cls.others = _class(caps.apply(base)[0], body, 7)

    def test_every_prospect_is_inside_the_ranges(self):
        self.assertGreater(len(self.rows), 300)
        outside = lambda rows: sum(  # noqa: E731
            not low <= raw[field] <= high for _b, raw, _x, _y in rows if caps.BY_CODE[raw[0x35]]
            for field, (low, high) in caps.limits(caps.BY_CODE[raw[0x35]]).items())
        self.assertGreater(outside(self.plain), 1000)                 # the game's own class
        self.assertEqual(outside(self.rows), 0)
        for _before, raw, _was, overall in self.rows:
            name = caps.BY_CODE[raw[0x35]]
            if name:
                high, low = caps.CAPS[name]["OVR"]
                self.assertTrue(low <= overall <= high, (name, overall))
                self.assertEqual(raw[caps.STAMINA], caps.stamina(name, raw[caps.SPEED]))

    def test_a_better_prospect_stays_the_better_one(self):
        for code, name in enumerate(caps.BY_CODE):
            rows = [(was, now) for raw, _a, was, now in self.rows if name and raw[0x35] == code]
            # whole points shown; under one point two prospects may meet or pass by the rounding
            self.assertEqual([(x, y) for x in rows for y in rows if x[0] > y[0] + 1 and x[1] < y[1]], [], name)
            self.assertTrue(not rows or len({now for _was, now in rows}) > 3, name)

    def test_nobody_piles_up_on_a_limit(self):
        at = total = 0
        for _before, raw, _was, _now in self.rows:
            name = caps.BY_CODE[raw[0x35]]
            for low, high, value in ((lo, hi, raw[f]) for f, (lo, hi) in caps.limits(name).items()) if name else ():
                if low < high:
                    total += 1
                    at += value in (low, high)
        self.assertLess(at / total, 0.10)

    def test_players_already_in_the_franchise_keep_their_bytes(self):
        """So a disc update changes no rating in a running franchise; only the next class is new."""
        self.assertGreater(len(self.others), 1500)
        self.assertEqual(self.others, self.others_plain)

    def test_nothing_else_changes(self):
        """Names, faces, hair, portrait, body, position and the random numbers after him are the game's own."""
        same = lambda raw: raw[:0x36] + raw[0x3A:0x3C] + raw[0x4A:0x4E]  # noqa: E731
        self.assertEqual([b for b, _a, _x, _y in self.rows], [b for b, _a, _x, _y in self.plain])
        for before, after, _was, _now in self.rows:
            self.assertEqual(same(before), same(after))
            if before[0x35] in SPECIALISTS:
                self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
