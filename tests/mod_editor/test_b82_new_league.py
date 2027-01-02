"""b82 new MyNFL settings: the row "Existing Injuries" and Auto Save On (nfl2k5_new_league).

The league tests run the game's own league start (0x13EE10) under Unicorn. ``NFL2K5_NEW_LEAGUE_XBE`` and
``NFL2K5_NEW_LEAGUE_ROSTER`` (program and main roster body of a finished 128 MB disc) add the 32 clubs of a real build."""
from __future__ import annotations

import inspect
import os
from pathlib import Path
import struct
import unittest

from mod_editor.core import mod_build
from mod_editor.core import nfl2k5_franchise_autosave as autosave
from mod_editor.core import nfl2k5_new_league as league
from mod_editor.core import nfl2k5_new_league_code as assembly
from mod_editor.core import nfl2k5_open_catch as catch
from mod_editor.core import nfl2k5_career_starter as starter
from mod_editor.core import nfl2k5_fantasy_pool as fantasy
from mod_editor.core import nfl2k5_overturn_log as overturn
from mod_editor.core import nfl2k5_suggested_call as suggested
from mod_editor.core import nfl2k5_qb_break as qb_break
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import HAVE_UC, Machine, retail_bytes, retail_roster

BUILT, ROSTER = os.environ.get("NFL2K5_NEW_LEAGUE_XBE", ""), os.environ.get("NFL2K5_NEW_LEAGUE_ROSTER", "")
BUDGET = 3_000_000_000
STARTERS = (1, 1, 1, 3, 3, 1, 1, 1, 1, 1, 2, 2, 1, 2, 2, 2, 2)
PRESEASON, STAGE = 0xE60120, 0xE576A4
KICKERS, SAFETIES, CENTER = (1, 2), (5, 6), 12
HALFBACK = 7                                       # 12/28: one more than the game's own cut wants, three


def word(image, va):
    return struct.unpack("<I", image.read(va, 4))[0]


class League:
    """A program and a roster in memory, with the page's three handlers called as the game's screen manager calls them."""

    def __init__(self, payload, body=None):
        self.m = m = Machine(payload, trace_writes=False)
        if body is None:
            m.load_retail_roster(retail_roster())
        else:
            at, size = m.ARENA + 0x300, len(body) - 0x40
            m.uc.mem_write(at, body)
            m.put(0xB72804, at), m.put(0xB72808, size), m.put(0xB7280C, size)
            m.fixup_roster(at + 0x40)
        m.configure_fresh_franchise(seed=2501, quarter_minutes=7, preseason=True)
        # the question "start a new MyNFL?" is answered with yes; a page put on the stack is only counted
        m.uc.mem_write(0x148AB0, b"\xb8\x01\x00\x00\x00\xc3")
        m.uc.mem_write(0x6E390, b"\xff\x81" + struct.pack("<I", 0x100) + b"\xc3")
        from unicorn.x86_const import UC_X86_REG_ESP
        self.manager = m.uc.reg_read(UC_X86_REG_ESP) - 0x4000
        image, rows = XbeImage(payload), league._allocations(payload)
        self.state = rows[league.STATE_OWNER]["va"] if rows else 0
        self.code = rows[league.OWNER]["va"] if rows else 0
        self.auto = league.autosave_state(payload)
        self.events = {}
        at = word(image, league.EVENTS_POINTER)
        while word(image, at):
            event, record = word(image, at), word(image, at + 4)
            self.events[event] = word(image, record + (4 if word(image, record) == 1 else 12))
            at += 8
        self.row = word(image, league.ROWS_POINTER) + league.ROW_SIZE * league.AFTER_ROW

    def event(self, number):
        self.m.call(self.events[number], ecx=self.manager, budget=BUDGET)

    def toggle(self):
        self.m.call(self.m.get(self.row + 24), budget=BUDGET)

    def heap(self, room=True):
        """The main heap's two functions stood in for: one block, and a count of what was taken and given back."""
        block, uc = 0x30000000, self.m.uc
        uc.mem_map(block, 0x100000)
        self.block = block
        # what the heap gives is a word, 0 = no room; only a block that was given is counted
        uc.mem_write(0x48700, b"\xa1" + struct.pack("<I", block + 0xFF010) + b"\x85\xc0\x74\x06\xff\x05"
                     + struct.pack("<I", block + 0xFF000) + b"\xc3")
        self.room(room)
        uc.mem_write(0x48870, b"\xff\x05" + struct.pack("<I", block + 0xFF004) + b"\xc3")
        # the notice with one button (ecx = the screen manager, edx = the text): counted, both kept
        uc.mem_write(0x14E520, b"\xff\x05" + struct.pack("<I", block + 0xFF008) + b"\x89\x0d" + struct.pack("<I", block + 0xFF00C)
                     + b"\x56\x57\x89\xd6\xbf" + struct.pack("<I", block + 0xFF100) + b"\xb9\x40\x00\x00\x00\xf3\xa5\x5f\x5e\xc3")

    def room(self, room):
        self.m.put(self.block + 0xFF010, self.block if room else 0)

    def notices(self):
        """How often the notice was shown, for which manager, and its last text."""
        text = bytes(self.m.uc.mem_read(self.block + 0xFF100, 256)).decode("utf-16-le", "replace").split("\0")[0]
        return self.m.get(self.block + 0xFF008), self.m.get(self.block + 0xFF00C), text

    def heap_use(self):
        return self.m.get(self.block + 0xFF000), self.m.get(self.block + 0xFF004)

    def arena(self):
        return bytes(self.m.uc.mem_read(self.m.get(0xB72804), self.m.get(0xB72808)))

    def value(self):
        return self.m.call(self.m.get(self.row + 20), budget=BUDGET)

    def players(self):
        root = self.m.get(0xB72918)
        return bytes(self.m.uc.mem_read(self.m.get(root + 4), 84 * self.m.get(root)))

    def rating(self, player):
        """The game's own depth chart value of a man as he is now (a hurt man's is lower)."""
        at, out = 0x148AB8, self.manager - 0x1000                  # inside the question this class answers itself
        self.m.uc.mem_write(at, b"\xb8" + struct.pack("<I", 0x246D80) + b"\xff\xd0\xd9\x1d" + struct.pack("<I", out) + b"\xc3")
        self.m.call(at, ecx=player, edx=1, budget=BUDGET)
        return struct.unpack("<f", self.m.uc.mem_read(out, 4))[0]

    def clubs(self):
        """32 x (active men, reserves), each man (address, record)."""
        first, out = self.m.get(self.m.get(0xB72918) + 0x1C), []
        for club in range(32):
            raw = bytes(self.m.uc.mem_read(first + 500 * club, 500))
            active, reserves = raw[0x11C], raw[0x1F2] if raw[0x1F3] == 0xA5 else 0
            men = [(p, bytes(self.m.uc.mem_read(p, 84))) for p in struct.unpack_from("<65I", raw)[:active + reserves]]
            out.append((men[:active], men[active:]))
        return out


def hurt(record):
    return struct.unpack_from("<I", record, 0x20)[0] >> 31


def number(record):
    return struct.unpack_from("<I", record, 0x20)[0] >> 3 & 127


def place(record):
    word_ = struct.unpack_from("<H", record, 0x28)[0]
    return word_ >> 10 & 7, word_ >> 13


def marked(record):
    return record[league.MARK_OFFSET] & league.MARK_BIT


def behind(record):
    """Listed behind the starters; the second center is the long snapper and counts with them."""
    return place(record)[0] >= STARTERS[record[0x35]] + (record[0x35] == CENTER)


def returning(men):
    return {p for p, r in men if hurt(r) and behind(r)}


def reserves_in(body):
    """Where a roster file has its hurt men on the last depth place."""
    from mod_editor.core.nfl2k5_roster_records import RosterDocument
    document = RosterDocument(body, scheme="one_pool", reference_year=2026, modern_ir=True)
    out = []
    for player in document.by_pool("primary"):
        record = body[player.offset:player.offset + 84]
        if record[0x20:0x24] != b"\xee" * 4 and hurt(record) and place(record)[0] == 7:
            out.append(player.offset)
    return out


def was_first(old, back, position):
    """The healthy starters of the roster's own chart, without the men it keeps for injured reserve."""
    men = [p for p, _r in sorted((m for m in old[0] if m[1][0x35] == position and m[0] not in back), key=lambda m: place(m[1]))]
    return set(men[:STARTERS[position]])


class OwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        cls.plain, cls.receipt = league.apply(cls.retail)
        cls.saving, _ = autosave.apply(cls.retail)
        cls.full, cls.full_receipt = league.apply(cls.saving)

    def test_on_again_and_off(self):
        self.assertEqual([league.status(p) for p in (self.retail, self.plain, self.saving, self.full)],
                         ["retail", "applied", "retail", "applied"])
        self.assertEqual(league.apply(self.full)[0], self.full)
        off, _ = league.apply(self.full, enabled=False)
        image = XbeImage(off)
        self.assertEqual((league.status(off), word(image, league.EVENTS_POINTER), word(image, league.ROWS_POINTER)),
                         ("retail", league.EVENTS_VA, league.ROWS_VA))
        self.assertEqual(league.apply(off)[0], self.full)
        self.assertEqual((self.receipt["autosave_default"], self.full_receipt["autosave_default"]), (False, True))
        self.assertFalse(self.receipt["runtime_witnessed"])

    def test_only_two_pointers_of_the_game_change(self):
        for before, after in ((self.saving, self.full),):
            old, new = XbeImage(before), XbeImage(after)
            changed = set()
            for section in XbeImage(self.retail).sections:
                size = min(section.raw_size, section.size)
                a, b = old.read(section.start, size), new.read(section.start, size)
                if a != b:
                    changed |= {section.start + i & ~3 for i in range(size) if a[i] != b[i]}
            self.assertEqual(changed, {league.EVENTS_POINTER, league.ROWS_POINTER})

    def test_the_page_has_one_row_more(self):
        image = XbeImage(self.full)
        rows = word(image, league.ROWS_POINTER)
        listed = [image.read(rows + league.ROW_SIZE * i, league.ROW_SIZE) for i in range(league.ROW_COUNT + 2)]
        new = struct.unpack("<13I", listed.pop(league.AFTER_ROW))
        self.assertEqual(b"".join(listed), image.read(league.ROWS_VA, league.ROW_SIZE * (league.ROW_COUNT + 1)))
        self.assertEqual(struct.unpack_from("<I", listed[-1])[0], 3)                          # the end of the list
        neighbour = struct.unpack("<13I", listed[league.AFTER_ROW - 1])                       # Auto Save, an Off | On row
        self.assertEqual([new[i] for i in (0, 2, 3, 4, 9, 10, 11, 12)], [neighbour[i] for i in (0, 2, 3, 4, 9, 10, 11, 12)])
        self.assertEqual(image.read(new[1], 2 * len(league.ROW_TITLE) + 2).decode("utf-16-le"), league.ROW_TITLE + "\0")

    def test_a_changed_row_is_renewed_and_a_foreign_page_refused(self):
        row = league.ROWS_VA + league.ROW_SIZE * 6 + 0x18
        old = XbeImage(self.full).read(row, 4)
        moved, _ = rdata.apply(self.full, [("row", row, old, struct.pack("<I", 0x148730))], "test")
        self.assertEqual(league.status(moved), "previous")
        renewed, _ = league.apply(moved)
        self.assertEqual(league.status(renewed), "applied")
        copy = word(XbeImage(renewed), league.ROWS_POINTER) + league.ROW_SIZE * 7 + 0x18
        self.assertEqual(word(XbeImage(renewed), copy), 0x148730)
        for va in (league.ROWS_POINTER, league.EVENTS_VA, 0xE6680):
            now = XbeImage(self.retail).read(va, 4)
            strange, _ = rdata.apply(self.retail, [("x", va, now, b"\1\2\3\4")], "test")
            self.assertEqual(league.status(strange), "foreign", hex(va))
            with self.assertRaises(league.NewLeagueError):
                league.apply(strange)

    def test_the_options(self):
        self.assertEqual({k: v["new_league_settings"] for k, v in mod_build.PRESETS.items()},
                         {"softdrink_basic": False, "softdrink_advanced": False,
                          "softdrink_experimental": "new_league_settings" in mod_build.MENUS_ON})
        source = inspect.getsource(mod_build._build)
        at = source.index("    _apply_new_league(plan, target")
        for earlier in ("_apply_majestic13_rig_in_place(target", "_apply_broadcast_look(plan, target"):
            self.assertLess(source.index(earlier), at)
        # behind every menu; only the two owners of 12/28 and the hotfixes' owners (81.1's overturn log, 81.2's suggested call, career starter and fantasy draft), installed after it, stand behind it
        self.assertEqual(space.LATE_OWNERS[-8:], (league.OWNER, league.STATE_OWNER, catch.OWNER, qb_break.OWNER, overturn.OWNER, suggested.OWNER, starter.OWNER, fantasy.OWNER))
        behind = catch.REQUESTS + qb_break.REQUESTS + overturn.REQUESTS + suggested.REQUESTS + starter.REQUESTS + fantasy.REQUESTS
        self.assertEqual(space.dormant_union()[-2 - len(behind):], league.REQUESTS + behind)
        self.assertLessEqual(len(league.BUILD_CAPTION), 76)

    def test_the_runtime_uses_no_sse(self):
        try:
            import capstone
        except ImportError:
            self.skipTest("capstone needed")
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        md.detail = True
        end = assembly.LABELS["nl_config"]
        self.assertFalse([i.mnemonic for i in md.disasm(assembly.CODE[:end], 0) if "xmm" in i.op_str or "mm" in i.op_str.split(",")[0]])


@unittest.skipUnless(HAVE_UC, "Unicorn needed")
class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = league.apply(autosave.apply(retail_bytes())[0])[0]

    def test_the_defaults_and_backing_out(self):
        game = League(self.full)
        self.assertEqual(sorted(game.events), [1, 2, 4, 0x0B])
        for before in (0, 1):
            game.m.put(game.auto, before), game.m.put(game.auto + 4, 1)
            game.event(1)
            self.assertEqual((game.m.get(game.auto), game.value()), (1, 1))
            game.toggle()
            self.assertEqual(game.value(), 0)
            game.event(2)                                     # B: nothing was started
            self.assertEqual((game.m.get(game.auto), game.m.get(game.auto + 4), game.value()), (before, 1, 1))

    def test_a_player_can_turn_auto_save_off(self):
        game = League(self.full)
        game.event(1)
        game.m.put(game.auto, 0)
        game.event(0x0B)
        game.event(2)
        self.assertEqual(game.m.get(game.auto), 0)

    def test_a_build_without_the_practice_squad_heals_and_seats(self):
        game = League(self.full)
        active, _ = game.clubs()[4]
        tackles = sorted((m for m in active if m[1][0x35] == 14), key=lambda m: place(m[1]))
        best = max(tackles, key=lambda m: m[1][0x46] + m[1][0x45])
        record = bytearray(best[1])                            # the best tackle, as the rosters keep a man on injured reserve
        struct.pack_into("<I", record, 0x20, struct.unpack_from("<I", record, 0x20)[0] & 0x3FFFFF | 3 << 30 | 12 << 22)
        struct.pack_into("<H", record, 0x28, 63 << 10 | 0x21)
        game.m.uc.mem_write(best[0], bytes(record))
        sizes = [len(a) for a, _r in game.clubs()]
        game.heap()
        game.event(1), game.toggle(), game.event(0x0B)
        after = game.clubs()
        self.assertFalse(any(hurt(r) for a, _ in after for _p, r in a))
        self.assertEqual([len(a) for a, _r in after], sizes)
        healed = dict(after[4][0])[best[0]]
        self.assertLess(place(healed)[0], 2)
        self.assertEqual(struct.unpack_from("<H", healed, 0x28)[0] & 1023, 0)


@unittest.skipUnless(HAVE_UC and BUILT and ROSTER, "NFL2K5_NEW_LEAGUE_XBE and NFL2K5_NEW_LEAGUE_ROSTER needed")
class BuiltLeagueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payload, cls.body = Path(BUILT).read_bytes(), Path(ROSTER).read_bytes()
        cls.base = league.apply(payload, enabled=False)[0]
        cls.new = league.apply(payload)[0]

    def fresh(self, preseason, payload=None, room=True, body=None):
        game = League(payload or self.new, body or self.body)
        game.before, game.pristine = game.clubs(), game.arena()
        game.heap(room)
        game.event(1)
        game.m.put(PRESEASON, preseason)
        game.toggle()
        game.event(0x0B)
        return game

    def test_off_nobody_is_hurt_and_nobody_is_lost(self):
        for preseason in (1, 0):
            game = self.fresh(preseason)
            self.assertGreater(sum(hurt(r) for a, b in game.before for _p, r in a + b), 200)
            for old, (active, reserves) in zip(game.before, game.clubs()):
                self.assertFalse([1 for _p, r in active + reserves if hurt(r)])
                self.assertEqual({p for p, _r in old[0] + old[1]}, {p for p, _r in active + reserves})
                self.assertLessEqual(len(active), 53)
                self.assertLessEqual(len(reserves), 16)
                numbers = [number(r) for _p, r in active]
                self.assertEqual(len(numbers), len(set(numbers)))
            self.assertFalse([1 for i in range(0, len(game.players()), 84)
                              if hurt(game.players()[i:i + 84]) and game.players()[i + 0x20:i + 0x24] != b"\xee" * 4])
            self.assertEqual(game.m.get(STAGE), 7 if preseason else 8)

    def test_off_the_depth_charts(self):
        game = self.fresh(1)
        returned = 0
        for old, (active, _reserves) in zip(game.before, game.clubs()):
            back = returning(old[0])
            for position in range(17):
                was = [m for m in old[0] if m[1][0x35] == position and m[0] not in back]
                men = sorted((place(r), p) for p, r in active if r[0x35] == position)
                self.assertEqual(len({s for s, _p in men}), len(men))
                self.assertEqual([s[0] for s, _p in men[:7]], list(range(len(men[:7]))))
                first = {p for _s, p in men[:STARTERS[position]]}
                returned += len(first & back)
                if not back & {p for _s, p in men}:            # no man came back: the chart keeps its order
                    kept = [p for p, _r in sorted(was, key=lambda m: place(m[1])) if p in {q for _s, q in men}]
                    ranks = [place(r) for _p, r in was]
                    if len(set(ranks)) == len(ranks):
                        self.assertEqual([p for _s, p in men], kept)
        self.assertGreater(returned, 40)

    def test_off_a_returning_man_starts_when_he_is_three_points_better(self):
        """Rated healthy, by the margin of the depth chart locks: nobody who came back sits behind a starter 3 points worse,
        a man better by less is the first backup, and nobody lost his place for less."""
        game, close, won = self.fresh(1), 0, 0
        margin = struct.unpack("<f", game.m.uc.mem_read(0x4F0F48, 4))[0]
        self.assertAlmostEqual(margin, 0.03)
        for old, (active, _reserves) in zip(game.before, game.clubs()):
            back = returning(old[0])
            for position in {r[0x35] for p, r in active if p in back}:
                men = [p for _s, p in sorted((place(r), p) for p, r in active if r[0x35] == position)]
                rated = {p: game.rating(p) for p in men}
                first, rest = men[:STARTERS[position]], men[STARTERS[position] + (position == CENTER):]
                worst = min(rated[p] for p in first)
                for man in back & set(rest):
                    self.assertLess(rated[man] - worst, margin + 1e-6)
                    if rated[man] > worst:                     # a near tie: behind the starters, only better men before him
                        close += 1
                        self.assertTrue(all(p in back or rated[p] > rated[man] or rated[p] < worst + margin and p in was_first(old, back, position)
                                            for p in rest[:rest.index(man)]), (position, rated[man], worst))
                was = [p for p, _r in sorted((m for m in old[0] if m[1][0x35] == position and m[0] not in back), key=lambda m: place(m[1]))]
                own = {p for p, r in old[0] if hurt(r) and marked(r)}
                for man in set(was[:STARTERS[position]]) - set(first):
                    if position in KICKERS and first[0] in own:
                        continue                           # the club's own kicker is back, whatever the numbers are
                    beaten_by = [rated[p] - (0 if p in own else margin) for p in back & set(first)]
                    self.assertTrue(beaten_by)                 # a man with the roster's mark needs no 3 points
                    self.assertGreater(max(beaten_by) - game.rating(man), -1e-6)
                    won += 1
        self.assertGreater(close, 3)
        self.assertGreater(won, 40)

    def test_off_a_man_with_the_mark_starts_from_a_tie_upwards(self):
        """The mark on everyone who comes back: nobody of them sits behind a starter he is level with; without a mark he needs
        the 3 points."""
        body, close = bytearray(self.body), 0
        for at in reserves_in(self.body):
            body[at + league.MARK_OFFSET] |= league.MARK_BIT
        clean = bytearray(self.body)
        from mod_editor.core.nfl2k5_roster_records import RosterDocument
        for player in RosterDocument(self.body, scheme="one_pool", reference_year=2026, modern_ir=True).by_pool("primary"):
            clean[player.offset + league.MARK_OFFSET] &= ~league.MARK_BIT & 0xFF
        for i, roster in enumerate((body, clean)):
            game = self.fresh(1, body=bytes(roster))
            for old, (active, _reserves) in zip(game.before, game.clubs()):
                back = {p for p, r in old[0] if p in returning(old[0]) and bool(marked(r)) == (not i)}
                for position in {r[0x35] for p, r in active if p in back}:
                    men = [p for _s, p in sorted((place(r), p) for p, r in active if r[0x35] == position)]
                    worst = min(game.rating(p) for p in men[:STARTERS[position]])
                    for man in back & set(men[STARTERS[position] + (position == CENTER):]):
                        if i:
                            close += game.rating(man) > worst
                        else:
                            self.assertLess(game.rating(man), worst)
        self.assertGreater(close, 2)

    def test_off_where_three_start_the_best_man_is_not_the_third(self):
        """WR and CB: a returning starter stands behind nobody he beats by 3 points; the others keep their order."""
        game, moved = self.fresh(1), 0
        for old, (active, _reserves) in zip(game.before, game.clubs()):
            back = returning(old[0])
            for position in (3, 4):
                first = [p for _s, p in sorted((place(r), p) for p, r in active if r[0x35] == position)][:3]
                was = [p for p, r in sorted(old[0], key=lambda m: place(m[1])) if r[0x35] == position and p not in back]
                own = [p for p in first if p not in back]
                self.assertEqual(own, [p for p in was if p in own])
                for at, man in enumerate(first):
                    if man in back:
                        moved += at < 2
                        for other in set(first[:at]) - back:
                            self.assertLess(game.rating(man) - game.rating(other), 0.03 + 1e-6)
        self.assertGreater(moved, 2)

    def test_off_the_mark_is_worth_six_and_a_half_points_behind_the_starters(self):
        """The mark on every second man who comes back. Behind the starters (and the long snapper) nobody rated lower than
        he is with 6.5 points more stands before such a man, except a starter who lost his place or a near tie with one."""
        from mod_editor.core.nfl2k5_roster_records import RosterDocument
        document = RosterDocument(self.body, scheme="one_pool", reference_year=2026, modern_ir=True)
        spots, body = {p.offset for p in document.by_pool("primary")}, bytearray(self.body)
        waits = [at for at in sorted(spots) if hurt(body[at:at + 84]) and behind(body[at:at + 84])]
        for i, at in enumerate(waits):
            body[at + league.MARK_OFFSET] = body[at + league.MARK_OFFSET] & ~league.MARK_BIT & 0xFF | (league.MARK_BIT if i % 2 else 0)
        game, helped, ahead = self.fresh(1, body=bytes(body)), 0, 0
        for old, (active, _reserves) in zip(game.before, game.clubs()):
            back = returning(old[0])
            known = {p for p, r in old[0] if p in back and marked(r)}
            started = {p for p, r in old[0] if p not in back and not behind(r)}
            for position in {r[0x35] for p, r in active if p in known} - set(KICKERS):
                men = [p for _s, p in sorted((place(r), p) for p, r in active if r[0x35] == position)]
                rest = men[STARTERS[position] + (position == CENTER):]
                rated = {p: game.rating(p) for p in men}
                worst = min(rated[p] for p in men[:STARTERS[position]])
                for man in known & set(rest):
                    at = rest.index(man)
                    for other in rest[:at]:
                        if other not in known | started and not (other in back and rated[other] > worst):
                            self.assertGreater(rated[other], rated[man] + 0.065 - 1e-6)
                            ahead += 1
                    helped += any(rated[p] > rated[man] for p in rest[at + 1:] if p not in known)
        self.assertGreater(helped, 5)
        self.assertGreater(ahead, 5)

    def test_off_who_goes_to_the_practice_squad(self):
        """A second kicker or punter or a ninth man, then the lowest of the whole club; never a starter, one of the
        roster's own chart, the long snapper or a returning man with the roster's mark, and every position keeps the men
        the game's own cut wants there. Without any mark a returning man goes only when no healthy backup can."""
        from mod_editor.core.nfl2k5_roster_records import RosterDocument
        plain = bytearray(self.body)
        for player in RosterDocument(self.body, scheme="one_pool", reference_year=2026, modern_ir=True).by_pool("primary"):
            plain[player.offset + league.MARK_OFFSET] &= ~league.MARK_BIT & 0xFF       # a man on a front place can have it too
        body = bytearray(plain)
        for at in reserves_in(self.body)[::2]:                 # every second man on injured reserve gets the mark
            body[at + league.MARK_OFFSET] |= league.MARK_BIT
        for marks, roster in enumerate((plain, body)):
            with self.subTest(marks=marks):
                self.who_goes(self.fresh(1, body=bytes(roster)), marks)

    def who_goes(self, game, marks):
        moved = 0
        wants = [game.m.call(0x2BD410, ecx=q, budget=BUDGET) + (q in SAFETIES or q == HALFBACK) for q in range(17)]
        first = game.m.get(game.m.get(0xB72918) + 0x1C)
        for club, (old, (active, reserves)) in enumerate(zip(game.before, game.clubs())):
            went = {p: r for p, r in reserves if p in dict(old[0])}
            moved += len(went)
            self.assertEqual(len(went), max(0, len(old[0]) - 53))
            count = [sum(r[0x35] == q for _p, r in active) for q in range(17)]
            rated = {p: game.rating(p) for p in [m[0] for m in active] + list(went)}
            safe = {p for p, r in old[0] if not behind(r) or hurt(r) and marked(r)}
            returning = set() if marks else {p for p, r in old[0] if hurt(r) and behind(r) and r[0x35] not in KICKERS}
            for q in KICKERS:                                  # a marked one is back in his place
                for p in {p for p, r in old[0] if r[0x35] == q and hurt(r) and marked(r)}:
                    self.assertEqual([m for m, r in active if r[0x35] == q], [p])
            for man, record in went.items():
                self.assertGreaterEqual(count[record[0x35]], wants[record[0x35]])
                if record[0x35] in KICKERS:
                    stays = next(p for p, r in active if r[0x35] == record[0x35])
                    self.assertTrue(stays in safe or rated[stays] >= rated[man] - 0.03)
                    continue
                self.assertNotIn(man, safe)
                healthy = [p for p, r in active if p not in safe and p not in returning and behind(r)
                           and count[r[0x35]] > wants[r[0x35]] and r[0x35] not in KICKERS]
                if man in returning:
                    self.assertEqual(healthy, [])
                if count[record[0x35]] + sum(r[0x35] == record[0x35] for r in went.values()) > 8:
                    continue                               # a ninth man at his position goes first
                for p in healthy:                          # everybody who could have gone instead is at least as good
                    self.assertGreaterEqual(rated[p], rated[man] - 1e-6, (club, record[0x35]))
            if went:
                self.assertLessEqual(max(count[q] for q in KICKERS), 1)
                self.assertLessEqual(max(count), 8)
            snapper = [next(p for p, r in men if r[0x35] == CENTER and place(r)[0] == 1) for men in (old[0], active)]
            self.assertEqual(*snapper)
            places = struct.unpack("<6b", game.m.uc.mem_read(first + 500 * club + 0x194, 6))
            self.assertTrue(all(0 <= i < len(active) for i in places), (club, places))
            self.assertIn(active[places[0]][1][0x35], (0, 2))      # a quarterback or the punter holds
        self.assertGreater(moved, 150)

    def test_off_the_roster_after_save_and_load(self):
        """The game's own packing for a save (0xC0730), read by a console that has just started (0xC0500)."""
        game = self.fresh(1)
        now, root = game.arena(), game.m.get(0xB72918)
        table = game.m.get(root + 4)
        clubs = [[[(p - table, r) for p, r in men] for men in club] for club in game.clubs()]
        first = game.m.get(root + 0x1C)
        places = [bytes(game.m.uc.mem_read(first + 500 * c + 0x194, 6)) for c in range(32)]
        game.m.call(0xC0730, ecx=root, budget=BUDGET)
        saved = bytes(game.m.uc.mem_read(root - 0x40, len(self.body)))
        cold = League(self.new, saved)
        table = cold.m.get(cold.m.get(0xB72918) + 4)
        first = cold.m.get(cold.m.get(0xB72918) + 0x1C)
        strip = lambda record: record[:0x10] + record[0x18:]       # the two name pointers move with the roster
        self.assertEqual([[[(p - table, strip(r)) for p, r in men] for men in club] for club in cold.clubs()],
                         [[[(p, strip(r)) for p, r in men] for men in club] for club in clubs])
        self.assertEqual([bytes(cold.m.uc.mem_read(first + 500 * c + 0x194, 6)) for c in range(32)], places)
        game.m.call(0xC0500, ecx=root, budget=BUDGET)              # and in the same console: every byte
        self.assertEqual(game.arena(), now)

    def test_on_does_not_see_the_mark(self):
        body = bytearray(self.body)
        for at in reserves_in(self.body):
            body[at + league.MARK_OFFSET] |= league.MARK_BIT
        games = [League(self.new, b) for b in (self.body, bytes(body))]
        for game in games:
            game.event(1), game.m.put(PRESEASON, 1), game.event(0x0B)
        plain, new = (game.players() for game in games)
        different = [i for i in range(len(plain)) if plain[i] != new[i]]
        self.assertTrue(all(i % 84 == league.MARK_OFFSET and plain[i] ^ new[i] == league.MARK_BIT for i in different))
        self.assertGreater(len(different), 50)
        men = [[[[p for p, _r in part] for part in club] for club in game.clubs()] for game in games]
        self.assertEqual(*men)

    def test_going_back_after_off_puts_the_roster_back(self):
        plain = League(self.new, self.body)
        plain.event(1), plain.m.put(PRESEASON, 1), plain.event(0x0B)
        game = self.fresh(1)
        self.assertEqual(game.heap_use(), (1, 0))
        game.event(4), game.toggle(), game.event(0x0B)         # back from Team Select, On, START
        self.assertEqual(game.arena(), plain.arena())
        self.assertEqual(game.heap_use(), (2, 1))
        game = self.fresh(1)
        game.event(4), game.event(2)                                          # back out to Game Modes
        self.assertEqual(game.arena(), game.pristine)
        self.assertEqual(game.heap_use(), (1, 1))
        game.event(1), game.event(2)
        self.assertEqual(game.heap_use(), (1, 1))

    def on(self, room=True):
        game = League(self.new, self.body)
        game.before, game.pristine = game.clubs(), game.arena()
        game.heap(room)
        game.event(1), game.m.put(PRESEASON, 1), game.event(0x0B)
        return game

    def test_on_started_twice_is_the_same_league(self):
        """B on Team Select, then START again: the men on injured reserve are there again (238 were in no club and no list)."""
        game = self.on()
        league_, reserve = game.arena(), bytes(game.m.uc.mem_read(0xE421E0, 640))
        listed = {p for active, squad in game.clubs() for p, _r in active + squad}
        gone = {p for active, squad in game.before for p, _r in active + squad} - listed
        self.assertGreater(len(gone), 100)
        for _ in range(2):
            game.event(4), game.event(0x0B)
            self.assertEqual(game.arena(), league_)
            self.assertEqual(bytes(game.m.uc.mem_read(0xE421E0, 640)), reserve)
        self.assertEqual(game.heap_use(), (3, 2))
        game.event(4), game.event(2)                           # back out to Game Modes: Play Now has every man
        self.assertEqual(game.arena(), game.pristine)
        self.assertEqual(game.heap_use(), (3, 3))

    def test_every_club_keeps_its_men_over_three_starts(self):
        """START, B, START, B, START: per club the men on the 53, the practice squad and injured reserve, by name."""
        from mod_editor.core import nfl2k5_injured_reserve as reserve
        store = next(r for r in space.reservations(self.new) if r["owner"] == reserve.OWNER
                     and int(r["end"], 0) - int(r["start"], 0) == reserve.STORE_SIZE)
        game = League(self.new, self.body)
        game.heap()
        before = [sorted(p for p, _r in active + squad) for active, squad in game.clubs()]
        game.event(1), game.m.put(PRESEASON, 1)
        for start in range(3):
            game.event(0x0B)
            raw, clubs = bytes(game.m.uc.mem_read(int(store["start"], 0), reserve.STORE_SIZE)), []
            for club, (active, squad) in enumerate(game.clubs()):
                at = 64 + 164 * club                           # struct store: 16 words, then 32 x (count, returns, 20 x 8)
                out = [struct.unpack_from("<I", raw, at + 4 + 8 * i)[0] for i in range(raw[at])]
                clubs.append((sorted([p for p, _r in active + squad] + out), len(out)))
            with self.subTest(start=start + 1):
                self.assertEqual([men for men, _out in clubs], before)
                self.assertGreater(sum(out for _men, out in clubs), 100)
            game.event(4)

    def test_on_without_room_starts_all_the_same(self):
        game = self.on(room=False)
        self.assertEqual((game.arena(), game.heap_use(), game.notices()[0]), (self.on().arena(), (0, 0), 0))
        now = game.arena()
        game.event(4), game.event(2)
        self.assertEqual((game.arena(), game.heap_use()), (now, (0, 0)))

    def test_a_running_league_is_never_put_back(self):
        """Loading a save leaves the pages after it is in: a league runs, so the copy is only given back, whatever the roster is."""
        for game in (self.on(), self.fresh(1)):
            now = game.arena()
            game.event(2)
            self.assertEqual((game.arena(), game.heap_use()), (now, (1, 1)))

    def test_a_league_that_went_on_is_never_put_back(self):
        game = self.fresh(1)
        at = game.m.get(0xB72804) + 0x20000
        game.m.put(at, game.m.get(at) ^ 1)                     # one bit of the roster is another one: played, loaded, reloaded
        now = game.arena()
        game.event(4), game.event(2)
        self.assertEqual(game.arena(), now)
        self.assertEqual(game.heap_use(), (1, 1))

    def test_without_room_for_the_copy_nothing_is_changed(self):
        """No league starts: the roster and the league's own memory stay as they are, the page stays, the game says why."""
        sentence = "There isn't enough memory to do this now. Restart the game and try again."
        plain = League(self.new, self.body)
        plain.event(1), plain.m.put(PRESEASON, 1), plain.event(0x0B)
        game = League(self.new, self.body)
        pristine = game.arena()
        game.heap(room=False)
        auto = game.m.get(game.auto)
        game.event(1)
        game.m.put(PRESEASON, 1)
        game.toggle()
        pages, stage = game.m.get(game.manager + 0x100), game.m.get(STAGE)
        writable = [(start, end) for start, end, _ in game.m.uc.mem_regions() if not start <= game.manager < end]
        before = [bytes(game.m.uc.mem_read(start, end + 1 - start)) for start, end in writable]
        for shown in (1, 2):                                   # and again at a second START
            game.event(0x0B)
            self.assertEqual(game.notices(), (shown, game.manager, sentence))
            self.assertEqual((game.arena(), game.heap_use()), (pristine, (0, 0)))
            self.assertEqual((game.m.get(game.manager + 0x100), game.m.get(STAGE), game.value()), (pages, stage, 0))
        # in the whole memory only this owner's own state and the stand-in's notes are different
        free = ((game.state, game.state + league.STATE_SIZE), (game.block + 0xFF000, game.block + 0x100000))
        for (start, _end), old in zip(writable, before):
            new = bytes(game.m.uc.mem_read(start, len(old)))
            if new != old:
                self.assertEqual([hex(start + i) for i in range(len(old)) if new[i] != old[i]
                                  and not any(lo <= start + i < hi for lo, hi in free)], [])
        game.toggle(), game.event(0x0B)                        # On: the league with its injuries, as if Off was never tried
        self.assertEqual(game.arena(), plain.arena())
        self.assertEqual(game.m.get(game.manager + 0x100), pages + 1)
        game = self.fresh(1, room=False)
        game.event(4), game.event(2)                                          # or back out to Game Modes: Auto Save is what it was
        self.assertEqual((game.arena(), game.heap_use(), game.m.get(game.auto)), (pristine, (0, 0), auto))

    def test_a_second_start_without_room_puts_the_first_one_back(self):
        game = self.fresh(1)
        self.assertNotEqual(game.arena(), game.pristine)
        game.room(False)                                       # the memory went to something else in between
        game.event(4), game.event(0x0B)
        self.assertEqual((game.arena(), game.heap_use(), game.notices()[0]), (game.pristine, (1, 1), 1))

    def test_on_is_the_league_of_a_disc_without_the_row(self):
        """Every word of the console's memory, but for this owner's own space, its two pointers and Auto Save's default."""
        for preseason in (1, 0):
            plain, new = League(self.base, self.body), League(self.new, self.body)
            for game in (plain, new):
                game.heap()
                game.event(1)
                game.m.put(PRESEASON, preseason)
                game.event(0x0B)
                game.event(2)
            rows = league._allocations(self.new)
            free = [(r["va"], r["va"] + r["size"]) for r in rows.values()] + [(p, p + 4) for p in (league.EVENTS_POINTER, league.ROWS_POINTER)]
            free.append((new.block, new.block + 0x100000))                             # the copy of the roster, given back
            free += [(new.auto, new.auto + 4), (0x10000, 0x11000)]                      # and the header's section digests
            free += [(int(r["start"], 0), int(r["end"], 0)) for r in space.reservations(self.new) if r["owner"] == space.OWNER]
            stack = new.manager + 0x4000
            free.append((stack - 0x3F00, stack + 0x100))                                # below the stack pointer: used up
            differ = []
            for start, end, _ in plain.m.uc.mem_regions():
                for page in range(start, end + 1, 4096):
                    a, b = plain.m.uc.mem_read(page, 4096), new.m.uc.mem_read(page, 4096)
                    if a != b:
                        differ += [page + i for i in range(0, 4096, 4) if a[i:i + 4] != b[i:i + 4]]
            self.assertEqual([hex(va) for va in differ if not any(lo <= va < hi for lo, hi in free)], [])
            self.assertGreater(sum(hurt(r) for a, _b in new.clubs() for _p, r in a), 30)


if __name__ == "__main__":
    unittest.main()
