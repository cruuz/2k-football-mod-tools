"""b81 history2: records and leaders that move while a season is played (nfl2k5_history, blocks 9 and 10).

A record falls the moment a season passes it, not at the end of the year. The capture used to write season records and
career leaders once, after the Super Bowl. These tests run the installed native code after every game of a synthetic
league (test_nfl2k5_history's machine, whose games are committed into the players' lines first, as the game does).
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_franchise_extension as ext  # noqa: E402
from mod_editor.core import nfl2k5_franchise_footer as footer  # noqa: E402
import tests.mod_editor.test_nfl2k5_history as base  # noqa: E402

WEEKS, SB = 17, 20
REC, YARDS, TDS = 46, 79, 62                      # the game's selectors: receptions, receiving yards, receiving TD
F_REC, F_YARDS = 12, 13                           # the history fields of the same numbers
CIN, SEA, PIT = 2, 5, 7


@unittest.skipIf(base.uc is None, "Unicorn is required")
class LiveRecordTests(unittest.TestCase):
    def setUp(self):
        self.c = c = base.CaptureTests("test_a_season_is_recorded_like_the_model")
        c.setUp()
        c.m.mem_write(0x5151C4, bytes([WEEKS]))
        c.m.mem_write(0x133A41, bytes([SB]))
        c.put(0xE576B8, 0)                        # the franchise's first season, 2026
        for p, d in c.players.items():
            d["season"] = {}
            d["retired"] = False
            c.m.mem_write(p + 8, b"\0")
            c.put(p + 0x24, 0)                    # nobody has an earlier season
            d["stream"] = []
            self.write(p)
        self.chase = self.man(CIN, 2, "J", "Chase")
        self.jsn = self.man(SEA, 2, "J", "Smith-Njigba")

    # ------------------------------------------------------------------------------------------------- helpers
    def man(self, club, k, first, last):
        p = self.c.roster[club][k]
        self.c.put(p + 0x10, self.c.text(first))
        self.c.put(p + 0x14, self.c.text(last))
        return p

    def write(self, p):
        d = self.c.players[p]
        words = [w & 0x7FFFFFFF for w in d["stream"]] or [87 << 16 | d["team"] + 1]
        words[-1] |= 0x80000000
        d["stream"] = words
        self.c.m.mem_write(self.c.get(p + 0x2C), struct.pack(f"<{len(words)}I", *words))

    def game(self, row, home, away, lines, slot=0, kind=4, sheet=None):
        """A game between two clubs in which `lines` ({player: {selector: value}}) happened. `sheet`: what the game's own
        sheet says where that is not what went into the season."""
        c = self.c
        cell = row * 17 + slot
        # as in the running game: a played game's schedule entry (kind 2) is marked 3 (over) before this code runs, a
        # simulated one's (kind 4) only after it
        c.m.mem_write(0xE57C40 + cell * 8, bytes([3 if kind == 2 else 0, home, away, 0, 0, 0, 0, 0]))
        c.m.mem_write(0xE587F0 + cell * 10, bytes([20, 0, 0, 0, 0, 10, 0, 0, 0, 0]))
        c.put(0xE576A4, 8 if row < WEEKS else 9)
        c.put(0xE576B4, row)
        c.put(0xE576BC, slot)
        c.live_roster, c.live_player, c.live_club = {}, {}, {}
        for side, club in ((0, home), (1, away)):
            c.m.mem_write((0xB30864, 0xB30A58)[side] + 0x11C, bytes([len(c.roster[club])]))
            for k, p in enumerate(c.roster[club]):
                node = (0xB30BF8, 0xB3214C)[side] + (k + 1) * 0x54
                c.live_roster[node] = p
                c.live_player[node] = lines.get(p, {})
        if row < WEEKS:
            c.commit()
        for node, p in c.live_roster.items():
            c.live_player[node] = (sheet or {}).get(p, c.live_player[node])
        c.call("history_game", ecx=kind)
        c.m.mem_write(0xE57C40 + cell * 8, bytes([3]))

    def close(self):
        self.c.put(0xE576A4, 9)
        self.c.call("history_season_close")

    def rollover(self):
        c = self.c
        c.put(0xE576B8, c.get(0xE576B8) + 1)
        c.m.mem_write(0xE57C40, bytes(374 * 8))
        c.m.mem_write(0xE587F0, bytes(374 * 10))
        for p, d in c.players.items():
            slot = (c.get(p + 0x24) >> 8 & 31) + 1
            c.put(p + 0x24, slot << 8)
            d["season"] = {}
            c.set_word(d, slot, 87, d["team"] + 1)
            self.write(p)

    def move(self, p, club):
        self.c.roster[self.c.players[p]["team"]].remove(p)
        self.c.players[p]["team"] = club
        self.c.roster[club].append(p)

    def view(self):
        blocks = ext.read_body(self.c.body())["blocks"]
        self.assertEqual(self.c.writes, [])
        self.names = ext.decode_names(blocks[9])
        return ext.decode_records(blocks[3]), ext.decode_live(blocks[10]), ext.decode_leaders(blocks[4])

    def yards(self, club=None):
        """(holder, value, year, club) of the first and the second receiving season of a club, or of the league."""
        records, live, _ = self.view()
        first = records["league"].get(("receiving_yards", "season")) if club is None else \
            records["clubs"].get((club, "receiving_yards", "season"))
        second = live["second"]["league"].get("receiving_yards") if club is None else \
            live["second"]["clubs"].get((club, "receiving_yards"))
        return [r and (r["person"]["last"], r["value"], r["year"], r["club"]) for r in (first, second)]

    # --------------------------------------------------------------------------------------------------- tests
    def test_a_season_record_changes_hands_in_the_week_it_falls_and_keeps_growing(self):
        # 2026: another receiver of the club sets 1,708. 2027: Chase passes it in week 14 and goes on to 2,008.
        old = self.man(CIN, 3, "A", "Green")
        for row in range(14):
            self.game(row, CIN, PIT, {old: {YARDS: 122, REC: 8}})
        self.assertEqual(self.yards(CIN)[0], ("GREEN", 1708, 2026, CIN))
        self.close()
        self.rollover()
        for row in range(13):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 130, REC: 9}})
        self.assertEqual(self.yards(CIN), [("GREEN", 1708, 2026, CIN), ("CHASE", 1690, 2027, CIN)])
        self.game(13, CIN, PIT, {self.chase: {YARDS: 130, REC: 9}})
        self.assertEqual(self.yards(CIN), [("CHASE", 1820, 2027, CIN), ("GREEN", 1708, 2026, CIN)])
        self.game(14, CIN, PIT, {self.chase: {YARDS: 193, REC: 9}})
        self.game(15, CIN, PIT, {self.chase: {YARDS: -5, REC: 1}})          # a season can lose a yard again
        want = [("CHASE", 2008, 2027, CIN), ("GREEN", 1708, 2026, CIN)]
        self.assertEqual(self.yards(CIN), want)
        self.assertEqual(self.yards(), want)
        self.close()
        self.assertEqual(self.yards(CIN), want)
        self.rollover()
        self.game(0, CIN, PIT, {self.chase: {YARDS: 80, REC: 5}})            # the next season starts at 80
        self.assertEqual(self.yards(CIN), want)
        self.assertEqual(self.yards(), want)

    def test_career_leaders_grow_with_each_game_once(self):
        for row in range(3):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}})
            _, _, leaders = self.view()
            self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 100 * (row + 1))
            self.assertEqual(leaders["clubs"][(CIN, "receptions")][0]["value"], 7 * (row + 1))
        self.game(WEEKS, CIN, PIT, {self.chase: {YARDS: 300, REC: 20}})      # the playoffs add nothing
        self.close()
        self.close()
        self.rollover()
        self.game(0, CIN, PIT, {self.chase: {YARDS: 50, REC: 2}})
        self.game(1, CIN, PIT, {self.chase: {YARDS: 25, REC: 2}})
        self.close()
        _, _, leaders = self.view()
        self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 375)
        self.assertEqual(leaders["clubs"][(CIN, "receiving_yards")][0]["value"], 375)

    def test_a_career_follows_the_season_where_a_game_sheet_is_short(self):
        # seen in simulated games on 12/22: two linebackers' sheets had one tackle less than went into their season
        for row in range(3):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}}, sheet={self.chase: {YARDS: 99, REC: 7}})
            _, _, leaders = self.view()
            self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 100 * (row + 1))
            self.assertEqual(leaders["clubs"][(CIN, "receiving_yards")][0]["value"], 100 * (row + 1))
        self.close()
        self.rollover()
        self.game(0, CIN, PIT, {self.chase: {YARDS: 50, REC: 2}}, sheet={self.chase: {YARDS: 48, REC: 2}})
        _, _, leaders = self.view()
        self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 350)
        self.assertEqual(leaders["clubs"][(CIN, "receiving_yards")][0]["value"], 350)

    def test_played_and_simulated_games_both_count_and_a_finished_one_never_again(self):
        for row, kind in enumerate((4, 2, 4, 2)):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}}, kind=kind)
            for _ in range(2):                    # the simulated route entered again for a game that is over
                self.c.call("history_game", ecx=4)
            _, _, leaders = self.view()
            self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 100 * (row + 1))
            self.assertEqual(self.yards(CIN)[0], ("CHASE", 100 * (row + 1), 2026, CIN))

    def test_a_save_updated_in_mid_season_counts_the_games_already_played_once(self):
        c = self.c
        for row in range(4):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}})
        body = c.get(base.FDATA + 4)
        # the body as a build before blocks 9 and 10 left it at the last close: the leaders end with last season
        at = body + ext.BLOCK_BY_NAME["live"].offset
        c.m.mem_write(at, bytes(ext.BLOCK_BY_NAME["live"].size))
        c.m.mem_write(body + ext.BLOCK_BY_NAME["leaders"].offset, bytes(ext.BLOCK_BY_NAME["leaders"].size))
        self.game(4, CIN, PIT, {self.chase: {YARDS: 90, REC: 6}})
        self.game(5, CIN, PIT, {self.chase: {YARDS: 10, REC: 1}})
        records, _, leaders = self.view()
        self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 500)
        self.assertEqual(records["clubs"][(CIN, "receiving_yards", "season")]["value"], 500)

    def test_a_traded_player_counts_per_club_and_whole_for_the_league(self):
        for row in range(9):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}})
        self.move(self.chase, SEA)
        for row in range(9, 17):
            self.game(row, SEA, PIT, {self.chase: {YARDS: 110, REC: 8}})
        want = [("CHASE", 900, 2026, CIN), ("CHASE", 880, 2026, SEA), ("CHASE", 1780, 2026, SEA)]
        self.assertEqual([self.yards(CIN)[0], self.yards(SEA)[0], self.yards()[0]], want)
        self.close()
        self.assertEqual([self.yards(CIN)[0], self.yards(SEA)[0], self.yards()[0]], want)
        _, live, leaders = self.view()
        self.assertEqual(leaders["clubs"][(CIN, "receiving_yards")][0]["value"], 900)
        self.assertEqual(leaders["clubs"][(SEA, "receiving_yards")][0]["value"], 880)
        self.assertEqual(leaders["league"]["receiving_yards"][0]["value"], 1780)
        self.assertEqual([m["before"]["receiving_yards"] for m in live["movers"].values()], [900])
        self.rollover()
        self.game(0, SEA, PIT, {self.chase: {YARDS: 10, REC: 1}})            # a new season forgets the trade
        self.assertEqual(self.view()[1]["movers"], {})

    def test_tackles_the_game_adds_to_the_season_count_without_a_line_of_their_own(self):
        """A cornerback gets tackles straight into the season (nfl2k5_sim_cb_tackles). A game on 12/22 left a man with six
        out of the club record, because his own line of that game showed none."""
        tackles, corner = 50, self.man(CIN, 4, "D", "Turner")
        for row, season, sheet in ((0, 1, 1), (1, 6, 0), (2, 3, 1)):
            self.game(row, CIN, PIT, {corner: {tackles: season}, self.chase: {tackles: 2}},
                      sheet={corner: {tackles: sheet} if sheet else {}})
            total = (1, 7, 10)[row]
            records, _, leaders = self.view()
            first = records["clubs"][(CIN, "tackles", "season")]
            self.assertEqual((first["person"]["last"], first["value"]), ("CHASE", 2) if row == 0 else ("TURNER", total))
            best = leaders["clubs"][(CIN, "tackles")][0]
            self.assertEqual((best["person"]["last"], best["value"]), ("CHASE", 2) if row == 0 else ("TURNER", total))
        game = records["clubs"][(CIN, "tackles", "game")]
        self.assertEqual(game["value"], 2)                            # one game: what the game's own sheet says

    def test_a_split_season_stays_split_in_the_next_one(self):
        """After the rollover the player's lines name one club for the whole season he was traded in."""
        for back, named, want in ((SEA, CIN, (900, 890, 1790)), (SEA, SEA, (900, 890, 1790)),
                                  (CIN, CIN, (910, 880, 1790)), (CIN, SEA, (910, 880, 1790))):
            with self.subTest(next_season_with=back, his_line_names=named):
                self.setUp()
                for row in range(9):
                    self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}})
                self.move(self.chase, SEA)
                for row in range(9, 17):
                    self.game(row, SEA, PIT, {self.chase: {YARDS: 110, REC: 8}})
                self.close()
                if back == CIN:
                    self.move(self.chase, CIN)                       # traded back before the new season begins
                self.c.set_word(self.c.players[self.chase], 0, 87, named + 1)
                self.rollover()
                self.game(0, back, PIT, {self.chase: {YARDS: 10, REC: 1}})
                leaders = self.view()[2]
                got = [leaders["clubs"][(c, "receiving_yards")][0]["value"] for c in (CIN, SEA)]
                self.assertEqual((*got, leaders["league"]["receiving_yards"][0]["value"]), want)

    def test_a_new_man_enters_even_with_an_empty_first_game(self):
        c, d = self.c, self.c.players[self.chase]
        d["stream"] = [0x40000000 | F_YARDS << 16 | 9000, 87 << 16 | CIN + 1]    # earlier seasons, folded
        self.write(self.chase)
        c.roster[CIN].remove(self.chase)
        self.game(0, CIN, PIT, {self.jsn: {}})
        d["team"] = SEA
        c.roster[SEA].append(self.chase)
        self.game(1, SEA, PIT, {self.jsn: {YARDS: 5, REC: 1}})               # he is there, and has no number at all
        rows = self.view()[2]["league"]["receiving_yards"]
        self.assertEqual((rows[0]["person"]["last"], rows[0]["value"]), ("CHASE", 9000))

    def test_a_traded_man_without_a_number_brings_nothing_to_his_new_club(self):
        for signed in ("in the season", "in the playoffs"):
            with self.subTest(signed=signed):
                self.setUp()
                for row in range(9):
                    self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}})
                self.move(self.chase, SEA)
                self.game(9 if signed == "in the season" else WEEKS, SEA, PIT, {self.jsn: {YARDS: 5, REC: 1}})
                self.close()
                self.assertEqual(self.yards(CIN)[0], ("CHASE", 900, 2026, CIN))
                self.assertNotEqual((self.yards(SEA)[0] or ("",))[0], "CHASE")
                self.assertEqual(self.yards()[0][:3], ("CHASE", 900, 2026))
                self.assertNotIn("CHASE", [r["person"]["last"] for r in
                                           self.view()[2]["clubs"].get((SEA, "receiving_yards"), [])])

    def test_a_man_signed_in_the_season_enters_with_his_first_game(self):
        # seen on 12/22: a receiver with 117 touchdowns joined in week 4 and stayed off the list until his next one
        c, d = self.c, self.c.players[self.chase]
        d["stream"] = [0x40000000 | F_YARDS << 16 | 9000, 87 << 16 | CIN + 1]    # earlier seasons, folded
        self.write(self.chase)
        c.roster[CIN].remove(self.chase)
        self.game(0, CIN, PIT, {self.jsn: {}})
        self.assertNotIn("receiving_yards", self.view()[2]["league"])
        d["team"] = SEA
        c.roster[SEA].append(self.chase)
        self.game(1, SEA, PIT, {self.chase: {REC: 1}})                       # one catch for no gain
        rows = self.view()[2]["league"]["receiving_yards"]
        self.assertEqual((rows[0]["person"]["last"], rows[0]["value"]), ("CHASE", 9000))
        self.game(2, SEA, PIT, {self.chase: {REC: 1, YARDS: 10}})
        self.assertEqual(self.view()[2]["league"]["receiving_yards"][0]["value"], 9010)

    def test_a_player_cut_in_the_season_keeps_his_numbers(self):
        for row in range(10):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 120, REC: 7}})
        self.c.roster[CIN].remove(self.chase)                               # on no club at the close
        self.close()
        self.assertEqual(self.yards(CIN)[0], ("CHASE", 1200, 2026, CIN))
        self.assertEqual(self.yards()[0], ("CHASE", 1200, 2026, CIN))
        self.assertEqual(self.view()[2]["clubs"][(CIN, "receiving_yards")][0]["value"], 1200)

    def test_a_week_replayed_from_an_earlier_save_leaves_nothing_behind(self):
        c = self.c
        for row in range(5):
            self.game(row, CIN, PIT, {self.chase: {YARDS: 100, REC: 7}})
        body, words = c.get(base.FDATA + 4), list(c.players[self.chase]["stream"])
        saved, season = bytes(c.m.mem_read(body, ext.BODY_SIZE)), dict(c.players[self.chase]["season"])

        def load():
            c.m.mem_write(body, saved)
            c.players[self.chase]["stream"], c.players[self.chase]["season"] = list(words), dict(season)
            self.write(self.chase)
        self.game(5, CIN, PIT, {self.chase: {YARDS: 401, REC: 21}})
        load()
        self.game(5, CIN, PIT, {self.chase: {YARDS: 12, REC: 1}})
        once = bytes(c.m.mem_read(body, ext.BODY_SIZE))
        self.assertEqual(self.yards()[0], ("CHASE", 512, 2026, CIN))
        self.assertEqual(self.view()[0]["league"][("receiving_yards", "game")]["value"], 100)
        load()
        self.game(5, CIN, PIT, {self.chase: {YARDS: 12, REC: 1}})
        self.assertEqual(bytes(c.m.mem_read(body, ext.BODY_SIZE)), once)

    def test_equal_games_are_counted_beside_the_holder(self):
        self.game(0, CIN, PIT, {self.chase: {YARDS: 200, REC: 12}})
        self.game(1, SEA, PIT, {self.jsn: {YARDS: 200, REC: 11}})
        records, _, _ = self.view()
        league = records["league"][("receiving_yards", "game")]
        self.assertEqual((league["person"]["last"], league["ties"]), ("CHASE", 1))
        self.assertEqual(records["clubs"][(SEA, "receiving_yards", "game")]["ties"], 0)
        self.game(2, SEA, PIT, {self.jsn: {YARDS: 201, REC: 3}})             # a better game ends the tie
        league = self.view()[0]["league"][("receiving_yards", "game")]
        self.assertEqual((league["person"]["last"], league["value"], league["ties"]), ("SMITH-NJI", 201, 0))

    def test_playoff_games_have_their_own_table(self):
        self.game(0, CIN, PIT, {self.chase: {YARDS: 150, REC: 9}})
        self.game(WEEKS, CIN, PIT, {self.chase: {YARDS: 266, REC: 15}})
        self.close()
        records, live, _ = self.view()
        self.assertEqual(records["league"][("receiving_yards", "game")]["value"], 150)
        self.assertEqual(records["league"][("receiving_yards", "season")]["value"], 150)
        best = live["playoffs"]["clubs"][(CIN, "receiving_yards")]
        self.assertEqual((best["value"], best["week_row"], best["year"]), (266, WEEKS, 2026))

    def test_an_older_franchise_gets_the_seasons_its_players_lines_prove(self):
        # a franchise in its fourth season (2029) that never had this history: slots 0..2 are 2026..2028
        c = self.c
        c.put(0xE576B8, 3)
        for p, d in c.players.items():
            c.put(p + 0x24, 3 << 8)
            d["stream"] = [s << 23 | 87 << 16 | (d["team"] + 1) for s in range(4)]
            self.write(p)
        d = c.players[self.chase]
        d["stream"] = [0 << 23 | F_YARDS << 16 | 1500, 1 << 23 | F_YARDS << 16 | 2008,
                       2 << 23 | F_YARDS << 16 | 1300, 0 << 23 | 87 << 16 | CIN + 1, 1 << 23 | 87 << 16 | CIN + 1,
                       2 << 23 | 87 << 16 | PIT + 1, 3 << 23 | 87 << 16 | CIN + 1,
                       1 << 23 | F_REC << 16 | 0x40000000 | 900]             # folded: no single season, not used
        self.write(self.chase)
        veteran = c.players[self.jsn]                                       # 5 years in: slots 0, 1 are before 2026
        c.put(self.jsn + 0x24, 5 << 8)
        veteran["stream"] = [1 << 23 | F_YARDS << 16 | 1900, 1 << 23 | 87 << 16 | SEA + 1,
                             2 << 23 | F_YARDS << 16 | 1100]                 # 2026, no club in the line
        self.write(self.jsn)
        self.game(6, CIN, PIT, {self.chase: {YARDS: 90, REC: 6}})
        self.assertEqual(self.yards(CIN), [("CHASE", 2008, 2027, CIN), ("CHASE", 1500, 2026, CIN)])
        self.assertEqual(self.yards(PIT)[0], ("CHASE", 1300, 2028, PIT))
        self.assertEqual(self.yards(SEA)[0], None)
        records, live, _ = self.view()
        self.assertEqual(records["league"][("receiving_yards", "season")]["value"], 2008)
        self.assertEqual(records["league"][("receptions", "season")]["value"], 6)
        self.assertTrue(live["earlier_seasons_read"])

    def test_long_names_are_whole_and_unused_ones_make_room(self):
        self.game(0, SEA, PIT, {self.jsn: {YARDS: 120, REC: 9}})
        records, _, _ = self.view()
        person = records["league"][("receiving_yards", "season")]["person"]
        self.assertEqual(person["last"] + self.names[bytes(self.raw_person(("receiving_yards")))], "SMITH-NJIGBA")
        self.assertEqual(len(self.names), 1)                                 # one entry however often he is stored
        # a full table of names nothing refers to: they leave when a new one needs the room
        c, at = self.c, self.c.get(base.FDATA + 4) + ext.BLOCK_BY_NAME["names"].offset
        for k in range(1, ext.NAME_TAILS):
            c.m.mem_write(at + 16 + k * ext.NAME_TAIL, struct.pack("<I", 0xA5A50000 + k) + b"\x77" * 10)
        long = self.man(CIN, 3, "M", "Valdes-Scantling")
        self.game(1, CIN, PIT, {long: {YARDS: 130, REC: 9}})
        self.view()
        self.assertEqual(sorted(self.names.values()), ["ANTLING", "GBA"])

    def raw_person(self, category):
        block = ext.read_body(self.c.body())["blocks"][3]
        at = ext.LEAGUE_RECORDS_AT + (ext.RECORD_CATEGORIES.index(category) * 2 + 1) * ext.RECORD_ENTRY
        return block[at:at + 7]

    def test_the_work_after_a_game_is_small(self):
        c = self.c
        lines = {p: {76: 250, 64: 2, 4: 20, 80: 40, 63: 1, 46: 5, 79: 60, 62: 1, 50: 5, 47: 2, 23: 1, 17: 1}
                 for club in (CIN, PIT) for p in c.roster[club]}
        self.game(0, CIN, PIT, lines)
        count = [0]
        hook = c.m.hook_add(base.uc.UC_HOOK_CODE, lambda *_a: count.__setitem__(0, count[0] + 1),
                            begin=base.HCODE, end=base.HCODE + 0x4000)
        self.game(1, CIN, PIT, lines)
        c.m.hook_del(hook)
        # Twelve men with all twelve categories filled: 54,249 steps each (measured 12/22), a case no real game has. Real
        # lines cost 15,900 (defender) to 28,400 (runner), so about ninety men are 1.8 million steps a game and a
        # simulated week of sixteen games 29 million: some hundredths of a second on the console's 733 MHz.
        self.assertLess(count[0] / 12, 60000)


if __name__ == "__main__":
    unittest.main()
