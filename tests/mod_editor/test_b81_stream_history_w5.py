"""Stream-history W5: Comeback Player of the Year (CPOY) for played franchise seasons.

Proves fail-first and post-fix:
1. Calling 0x115A30 runs the modern NFL-style CPOY vote and writes {player*, team*} to AWARDS + 0x57F8/0x57FC:
   - excludes rookies (years_pro < 2) and consistent non-comeback superstars;
   - prefers veteran injury comebacks (prev_games <= 6, years_pro >= 3) over generic 2nd-year breakouts;
   - supports defensive injury comebacks and multi-game resurgence comebacks.
2. Season Awards menu (0x358127 / 0x358208 / 0x358569 / 0x358780 / 0x3587B0 / 0x358C6E) cycles 8 awards (0..7)
   with index 5 = "Comeback Player of the Year" wired to getter 0x116530 (AWARDS + 0x57F8) and gold trophy meshes.
3. history_close records AWARDS + 0x57F8 into 2K5XTND1 season record slot 5 (cpoy), and Team History > AWARDS >
   COMEBACK PLAYER OF THE YEAR renders the played season winner above historical seeded winners.
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import (  # noqa: E402
    nfl2k5_awards as aw,
    nfl2k5_franchise_extension as ext,
    nfl2k5_franchise_footer as ff,
    nfl2k5_history as hist,
    nfl2k5_history_screen as hs,
    nfl2k5_xbe_space as space,
)
from tests.mod_editor.test_nfl2k5_honors import HAVE_UC, XBE, Machine, word  # noqa: E402

AWARDS = 0x00E5A2F0
CPOY_SLOT = AWARDS + 0x57F8


def _make_image() -> bytes:
    reqs = list(aw.REQUESTS) + list(ff.requests(static_body=True)) + list(hist.REQUESTS) + list(hs.REQUESTS)
    p = space.apply(XBE.read_bytes(), reqs, scaleout=True)[0]
    p = aw.apply(p)[0]
    p = ff.apply(p, static_body=True)[0]
    p = hist.apply(p)[0]
    p = hs.install(p, seed=hs.load_seed(), xtnd_ptr_va=hs.footer_pointer_va(p))[0]
    return p


def _setup_league(m: Machine, rosters_by_club: dict[int, list[tuple[int, int, str, str, list[int]]]],
                  records: dict[int, tuple[int, int, int]] | None = None):
    """Build 32 clubs and attach synthetic players (years_pro, pos, first, last, history_words)."""
    records = records or {}
    m.put(0x003204AD, 2026 + 11)
    m.put(0x00E576A0, 2)
    m.put8(0x005151C4, 18)
    m.put8(0x00133A41, 21)
    m.put(0x00E576B8, 0)
    m.put(0x00E576AC, 32)
    clubs = list(hs.CLUBS_2026)
    teams_base = m.HEAP + 0x40000
    names_at = m.HEAP + 0x48000
    flat_specs = []
    club_slices = {}
    for cidx, plist in sorted(rosters_by_club.items()):
        start = len(flat_specs)
        for yp, pos, first, last, words in plist:
            flat_specs.append((yp, words))
        club_slices[cidx] = (start, len(flat_specs), plist)
    players = m.roster(flat_specs) if flat_specs else []
    team_vas = []
    club_players: dict[int, list[int]] = {i: [] for i in range(32)}
    for cidx, (start, end, plist) in club_slices.items():
        for p, (yp, pos, first, last, _words) in zip(players[start:end], plist):
            m.put8(p + 0x35, pos)
            for off, s in ((0x10, first), (0x14, last)):
                enc = (s + "\0").encode("utf-16le")
                m.uc.mem_write(names_at, enc)
                m.put(p + off, names_at)
                names_at += len(enc) + 2
            club_players[cidx].append(p)
    for i, code in enumerate(clubs):
        t = teams_base + 0x1F4 * i
        m.uc.mem_write(t, bytes(0x1F4))
        for off, s in ((0x108, code), (0x138, code), (0x104, "Club")):
            enc = (s + "\0").encode("utf-16le")
            m.uc.mem_write(names_at, enc)
            m.put(t + off, names_at)
            names_at += len(enc) + 2
        m.put(0x00E576D4 + 4 * i, i // 4)
        m.put(0x00E5786C + 4 * i, t)
        team_vas.append(t)
    m.put(0x00E3C0A0, team_vas[0])
    m.put(0x00E5775C, 1)
    by_team = {team_vas[i]: club_players[i] for i in range(32)}
    rec_by_team = {team_vas[i]: records.get(i, (9, 8, 0)) for i in range(32)}
    m.hook(0x000C3E70, lambda mm: (by_team.get(mm.reg("ECX")) or [0])[0])
    def _next(mm):
        lst = by_team.get(mm.reg("ECX"), [])
        cur = mm.reg("EDX")
        try:
            k = lst.index(cur)
            return lst[k + 1] if k + 1 < len(lst) else 0
        except ValueError:
            return 0
    m.hook(0x000C3E80, _next)
    m.hook(0x00246E50, lambda mm: 0)
    m.hook(0x00246EC0, lambda mm: 0)
    m.hook(0x000C7720, lambda mm: rec_by_team.get(mm.reg("ECX"), (9, 8, 0))[0])
    m.hook(0x000C7750, lambda mm: rec_by_team.get(mm.reg("ECX"), (9, 8, 0))[1])
    m.hook(0x000C7780, lambda mm: rec_by_team.get(mm.reg("ECX"), (9, 8, 0))[2])
    m.hook(0x000C4D70, lambda mm: team_vas[0])
    m.hook(0x0013ED70, lambda mm: None)
    return team_vas, club_players


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and pinned retail XBE required")
class ComebackPlayerOfTheYearTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = _make_image()

    def test_season_awards_menu_includes_comeback_player_of_the_year(self):
        m = Machine(self.payload)
        # Next/prev wrap must cover 8 awards (0..7) on the Season Awards tab (0xCBFAF4 == 1)
        m.put(0x00CBFAF4, 1)
        m.put(0x00CBFAF8, 0)
        seen = [0]
        for _ in range(8):
            m.call(0x00358780)
            seen.append(m.get(0x00CBFAF8))
        self.assertEqual(seen, [0, 1, 2, 3, 4, 5, 6, 7, 0])
        # Prev from 0 wraps to 7
        m.call(0x003587B0)
        self.assertEqual(m.get(0x00CBFAF8), 7)

        # Read patched table bases from instructions at 0x35812A, 0x35820B, 0x35856C, 0x358C71
        getters_va = m.get(0x0035812A)
        titles_va = m.get(0x0035820B)
        self.assertEqual(titles_va, m.get(0x00358C71))
        trophies_va = m.get(0x0035856C)
        # Index 5 must be Comeback Player of the Year -> getter 0x116530 (AWARDS + 0x57F8)
        self.assertEqual(m.get(getters_va + 5 * 4), 0x00116530)
        title_ptr = m.get(titles_va + 5 * 4)
        title = bytes(m.uc.mem_read(title_ptr, 64)).decode("utf-16le").split("\x00")[0]
        self.assertEqual(title, "Comeback Player of the Year")
        # Trophy row 5 must hold 4 valid retail mesh pointers
        for col in range(4):
            ptr = m.get(trophies_va + (5 * 4 + col) * 4)
            self.assertGreaterEqual(ptr, 0x00EB4C00)
            self.assertLess(ptr, 0x00EB5000)

    def test_cpoy_vote_picks_veteran_injury_comeback_over_rookie_and_non_comeback(self):
        m = Machine(self.payload)
        # Club 6 (CIN): Veteran QB Joe Burrow returning from 4-game injury year (years_pro=5 -> slots 4=prev, 5=now)
        burrow = [
            word(0, 4, 4), word(8, 4, 900), word(9, 4, 6), word(10, 4, 3),
            word(0, 5, 17), word(8, 5, 4500), word(9, 5, 38), word(10, 5, 8),
        ]
        # Club 3 (BUF): Consistent superstar QB (17 games last year 4600/36 -> 17 games this year 4800/40: NOT a comeback)
        superstar = [
            word(0, 5, 17), word(8, 5, 4600), word(9, 5, 36), word(10, 5, 7),
            word(0, 6, 17), word(8, 6, 4800), word(9, 6, 40), word(10, 6, 6),
        ]
        # Club 0 (ARI): Monster rookie QB (years_pro=1 -> excluded from CPOY)
        rookie = [
            word(0, 1, 17), word(8, 1, 4700), word(9, 1, 41), word(10, 1, 5),
        ]
        # Club 1 (ATL): 2nd-year backup who became average starter (years_pro=2, prev 2g -> 3200/18/12)
        sophomore = [
            word(0, 1, 2), word(8, 1, 120), word(9, 1, 1), word(10, 1, 1),
            word(0, 2, 17), word(8, 2, 3200), word(9, 2, 18), word(10, 2, 12),
        ]
        teams, club_p = _setup_league(m, {
            6: [(5, 0, "Joe", "Burrow", burrow)],
            3: [(6, 0, "Josh", "Allen", superstar)],
            0: [(1, 0, "Rookie", "Star", rookie)],
            1: [(2, 0, "Second", "Year", sophomore)],
        }, records={6: (11, 6, 0), 3: (13, 4, 0), 0: (10, 7, 0), 1: (8, 9, 0)})

        m.put(CPOY_SLOT, 0)
        m.put(CPOY_SLOT + 4, 0)
        m.call(0x00115A30)
        self.assertEqual(m.get(CPOY_SLOT), club_p[6][0])
        self.assertEqual(m.get(CPOY_SLOT + 4), teams[6])

        # Calling awards_vote must NOT clobber CPOY slot
        aw_at = aw.labels(aw.CODE_VA)
        m.call(aw_at["awards_vote"])
        self.assertEqual(m.get(CPOY_SLOT), club_p[6][0])
        self.assertEqual(m.get(CPOY_SLOT + 4), teams[6])

    def test_cpoy_vote_supports_defensive_injury_comeback_and_resurgence(self):
        # 1) Defensive injury comeback: DE tears Achilles in Week 2 (prev 2g, 1 sack), rebounds with 16.0 sacks (32 half)
        m = Machine(self.payload)
        edge = [
            word(0, 5, 2), word(19, 5, 2), word(18, 5, 4),
            word(0, 6, 17), word(19, 6, 32), word(107, 6, 24), word(21, 6, 3), word(18, 6, 58),
        ]
        steady_wr = [
            word(0, 4, 17), word(12, 4, 100), word(13, 4, 1400), word(14, 4, 10),
            word(0, 5, 17), word(12, 5, 105), word(13, 5, 1450), word(14, 5, 11),
        ]
        teams, club_p = _setup_league(m, {
            9: [(6, 16, "Aidan", "Hutchinson", edge)],
            6: [(5, 3, "Steady", "Receiver", steady_wr)],
        }, records={9: (12, 5, 0), 6: (10, 7, 0)})
        m.call(0x00115A30)
        self.assertEqual(m.get(CPOY_SLOT), club_p[9][0])
        self.assertEqual(m.get(CPOY_SLOT + 4), teams[9])

        # 2) Resurgence comeback: played 13 games poorly last year, 2x+ bounceback this year
        m2 = Machine(self.payload)
        resurg = [
            word(0, 6, 13), word(8, 6, 1100), word(9, 6, 5), word(10, 6, 11),
            word(0, 7, 17), word(8, 7, 4300), word(9, 7, 35), word(10, 7, 8),
        ]
        teams2, club_p2 = _setup_league(m2, {
            15: [(7, 0, "Sam", "Darnold", resurg)],
        }, records={15: (12, 5, 0)})
        m2.call(0x00115A30)
        self.assertEqual(m2.get(CPOY_SLOT), club_p2[15][0])
        self.assertEqual(m2.get(CPOY_SLOT + 4), teams2[15])

    def test_history_close_records_cpoy_and_team_history_awards_tab_displays_it(self):
        m = Machine(self.payload)
        m.capture_text()
        m.hook(0x6BBE0, lambda mm: None, 20)
        m.hook(0x6BC30, lambda mm: None, 32)
        body_va = 0x3800000
        m.uc.mem_map(body_va, 0x20000)
        m.uc.mem_write(body_va, ext.empty_body())
        m.put(ff.body_pointer_va(self.payload), body_va)

        burrow = [
            word(0, 4, 3), word(8, 4, 600), word(9, 4, 4), word(10, 4, 2),
            word(0, 5, 17), word(8, 5, 4600), word(9, 5, 40), word(10, 5, 7),
        ]
        teams, club_p = _setup_league(m, {6: [(5, 0, "Joe", "Burrow", burrow)]}, records={6: (12, 5, 0)})
        # Vote CPOY at 0x115A30 -> AWARDS + 0x57F8
        m.call(0x00115A30)
        self.assertEqual(m.get(CPOY_SLOT), club_p[6][0])

        # Write minimal played schedule and close season 2026
        grid = bytearray(22 * 17 * 8)
        scores = bytearray(22 * 17 * 10)
        grid[0:3] = bytes((3, 6, 0))
        scores[0:10] = bytes((7, 7, 7, 7, 0, 3, 7, 0, 7, 0))
        m.uc.mem_write(0x00E57C40, bytes(grid))
        m.uc.mem_write(0x00E587F0, bytes(scores))
        hist_at = hist.labels(hist.allocations(self.payload)["code"]["va"])
        m.call(hist_at["history_close"])

        # Check 2K5XTND1 season record slot 5 (cpoy) directly in footer body (block 1 at 0x200; Adler-32 sealed at save)
        body_bytes = bytes(m.uc.mem_read(body_va, ext.BODY_SIZE))
        seasons = ext.decode_seasons(body_bytes[0x200:0x200 + 18960])
        self.assertEqual(len(seasons), 1)
        self.assertEqual(seasons[0]["year"], 2026)
        cpoy_rec = seasons[0]["awards"]["cpoy"]
        self.assertIn("BURROW", str(cpoy_rec))
        self.assertEqual(cpoy_rec["club"], 6)

        # Draw Team History > AWARDS (page 4), award #5 (COMEBACK PLAYER OF THE YEAR)
        hs_alloc = hs.allocations(self.payload)
        hs_at = hs.labels(hs_alloc["code"]["va"])
        hs_state = hs_alloc["data"]["va"]
        mgr = m.HEAP + 0x70000
        m.uc.mem_write(mgr, bytes(0x200))
        m.call(hs_at["hist_enter"], ecx=mgr)
        for i, v in enumerate((4, 0, 0, 5, 0)):  # page=4 (AWARDS), award=5 (CPOY)
            m.put(hs_state + 4 * i, v)
        m.text.clear()
        m.call(hs_at["hist_draw"], ecx=mgr)
        rows = {}
        for text, _f, _a, _c, pos in m.text:
            if pos and 88 <= pos[1] < 388:
                rows.setdefault(int((pos[1] - 88) // 30), []).append((pos[0], text))
        rendered = {r: [t for _x, t in sorted(v)] for r, v in sorted(rows.items())}
        self.assertIn(2, rendered, f"rendered={rendered}")          # after the count and the headings
        self.assertEqual(rendered[2][0], "2026")
        self.assertTrue(any("BURROW" in c for c in rendered[2]), f"Expected BURROW in 2026 CPOY row: {rendered[2]}")
        self.assertIn("CIN", rendered[2])


if __name__ == "__main__":
    unittest.main()
