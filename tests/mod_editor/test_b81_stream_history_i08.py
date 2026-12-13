"""Stream-history I08: enable franchise_history in softdrink_experimental and prove end-to-end composition,
beta-81 preview save compatibility (squads 0xCA000 arena + MyCareer + hosted Player Progress), and 2-season
dynamic updates in Team History (Seasons, SINCE 2026 totals, Club Records Chase 2,008 replacing 1,708,
NFL Record Book, and All-Time Leaders).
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
    mod_build as mb,
    nfl2k5_awards as aw,
    nfl2k5_franchise_extension as ext,
    nfl2k5_franchise_footer as ff,
    nfl2k5_history as hist,
    nfl2k5_history_pool as hp,
    nfl2k5_history_screen as hs,
    nfl2k5_k128 as k128,
    nfl2k5_memory_budget as budget,
    nfl2k5_my_career_mode as mc,
    nfl2k5_player_progress_screen as pp,
    nfl2k5_roster_arena as arena,
    nfl2k5_roster_arena_growth as ra,
    nfl2k5_throw_tuning as tt,
    nfl2k5_xbe_space as space,
)
from tests.mod_editor.test_nfl2k5_honors import HAVE_UC, XBE  # noqa: E402


class PresetAndBudgetTests(unittest.TestCase):
    def test_every_preset_with_history_screen_enables_franchise_history_at_128mb_and_clears_at_64mb(self):
        self.assertIn("franchise_history", budget.REQUIRES_128)
        self.assertIs(mb.PRESETS["softdrink_basic"]["history_screen"], False)
        self.assertIs(mb.PRESETS["softdrink_basic"]["franchise_history"], False)
        self.assertIs(mb.PRESETS["softdrink_advanced"]["history_screen"], True)
        self.assertIs(mb.PRESETS["softdrink_advanced"]["franchise_history"], True)
        self.assertIs(mb.PRESETS["softdrink_experimental"]["history_screen"], True)
        self.assertIs(mb.PRESETS["softdrink_experimental"]["franchise_history"], True)
        for name, preset in mb.PRESETS.items():
            with self.subTest(preset=name):
                want = bool(preset.get("history_screen"))
                self.assertIs(preset["franchise_history"], want)
                plan128 = mb.apply_preset(mb.BuildPlan(source=Path("s"), target=Path("t")), name)
                self.assertIs(plan128.franchise_history, want)
                self.assertEqual(mb.validate_plan(plan128), [])
                plan64 = mb.apply_preset(mb.BuildPlan(source=Path("s"), target=Path("t"), console_memory=64), name)
                self.assertIs(plan64.franchise_history, False)
        exp128 = mb.apply_preset(mb.BuildPlan(source=Path("s"), target=Path("t")), "softdrink_experimental")
        rec64 = budget.recommended_64_profile(exp128)
        self.assertIs(rec64.get("franchise_history"), False)

    @unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and pinned retail XBE required")
    def test_softdrink_advanced_static_body_composition_links_history_screen_to_footer(self):
        """softdrink_advanced has history_screen=True, franchise_history=True, k128_memory=False -> static_body=True."""
        reqs = list(tt._selected_space_requests(
            history_screen=True, franchise_history=True, franchise_history_static_body=True,
            honors_page=True, pass_rush_stats=True, standings_records=True,
        ))
        p = space.apply(XBE.read_bytes(), reqs, scaleout=True)[0]
        p = aw.apply(p)[0]
        p = ff.apply(p, static_body=True)[0]
        p = hist.apply(p, seeds=hist.real_retiree_seeds())[0]
        p = hp.apply(p, club=True)[0]
        p = hs.install(p, seed=hs.load_seed(), xtnd_ptr_va=hs.footer_pointer_va(p))[0]
        self.assertEqual(ff.status(p), "applied")
        self.assertEqual(hist.status(p), "applied")
        self.assertEqual(hp.status(p), "applied")
        self.assertEqual(hp.variant(p), "club")
        self.assertEqual(hs.status(p), "applied")
        self.assertEqual(hs.footer_pointer_va(p), ff.body_pointer_va(p))
        self.assertNotEqual(ff.body_pointer_va(p), 0)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and pinned retail XBE required")
class ComposedDynamicHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reqs = list(ra.REQUESTS) + list(k128.REQUESTS) + list(tt._selected_space_requests(
            my_career=True, my_career_home=True, module_loader=True, player_progress=True,
            history_screen=True, franchise_history=True, franchise_history_static_body=False,
            honors_page=True, defensive_try=True, music_shuffle=True, practice_squad_screen=True,
            pass_rush_stats=True, standings_records=True,
        ))
        p = space.apply(XBE.read_bytes(), reqs, scaleout=True)[0]
        p = ra.apply(p, capacity=True)[0]
        p = k128.apply(p, roster_heap=True)[0]
        p = mc.apply(p)[0]
        p = pp.apply(p, hosted=True)[0]
        p = aw.apply(p)[0]
        p = ff.apply(p, static_body=False)[0]
        p = hist.apply(p, seeds=hist.real_retiree_seeds())[0]
        p = hp.apply(p, club=True)[0]
        p = hs.install(p, seed=hs.load_seed(), xtnd_ptr_va=hs.footer_pointer_va(p))[0]
        cls.payload = p

    def test_composed_image_links_history_screen_to_footer_with_squads_mycareer_and_hosted_pp(self):
        p = self.payload
        self.assertEqual(ra.status(p), "applied")
        self.assertEqual(k128.status(p), "applied")
        self.assertEqual(mc.status(p), "applied")
        self.assertEqual(pp.status(p), "hosted")
        self.assertEqual(pp.variant(p), "hosted")
        self.assertEqual(aw.status(p), "applied")
        self.assertEqual(ff.status(p), "applied")
        self.assertEqual(hist.status(p), "applied")
        self.assertEqual(hp.status(p), "applied")
        self.assertEqual(hp.variant(p), "club")
        self.assertEqual(hs.status(p), "applied")
        self.assertEqual(hs.footer_pointer_va(p), ff.body_pointer_va(p))
        self.assertNotEqual(ff.body_pointer_va(p), 0)

    def test_preview_b81_saves_with_squads_arena_and_mycareer_admit_load_and_resave(self):
        """A beta 81 preview franchise save (0xCA000 arena + PP footer, with or without MyCareer 128 B,
        and NO 2K5XTND1 footer yet) must be admitted, loaded preserving PP, and resaved with 2K5XTND1."""
        from tests.mod_editor.test_nfl2k5_honors import Machine
        m = Machine(self.payload)
        ff_code = ff.allocations(self.payload)["code"]["va"]
        ff_at = ff.labels(ff_code)
        m.put(0x00B72808, arena.CAPACITY_ARENA_SIZE)  # 0xCA000 (squads 16-man arena)
        native_sz = arena.CAPACITY_SAVE_SIZE          # 953,516
        # Check xt_admit on preview saves (PP only, with/without MyCareer) and new saves (Body + PP, with/without MyCareer)
        for sz in (
            native_sz,
            native_sz + ext.CAREER_SIZE,
            native_sz + ext.PP_SIZE,
            native_sz + ext.CAREER_SIZE + ext.PP_SIZE,
            native_sz + ext.BODY_SIZE,
            native_sz + ext.CAREER_SIZE + ext.BODY_SIZE,
            native_sz + ext.BODY_SIZE + ext.PP_SIZE,
            native_sz + ext.CAREER_SIZE + ext.BODY_SIZE + ext.PP_SIZE,
        ):
            self.assertEqual(m.call(ff_at["xt_admit"], ecx=sz), 1, f"rejected save size {sz}")
        # Reject an invalid size
        self.assertEqual(m.call(ff_at["xt_admit"], ecx=native_sz + 777), 0)

        # Simulate loading a preview save (0xCA000 + MyCareer + PPGF0001, no 2K5XTND1)
        # Provide an extra-memory heap region at 0x4000000 for xt_body(1)
        extra_heap = 0x3800000
        m.uc.mem_map(extra_heap, 0x40000)
        m.put(extra_heap + 0x98, 0x50414548)  # "HEAP"
        m.put(0x00B018B8, extra_heap)
        body_buf = extra_heap + 0x10000
        m.hook(0x00048700, lambda mm: body_buf)
        # Build a valid preview save buffer in memory: native (with ROST wrapper header) + MyCareer + PPGF0001
        save_va = 0x6000000
        save_sz = native_sz + ext.CAREER_SIZE + ext.PP_SIZE
        m.uc.mem_map(save_va, (save_sz + ext.BODY_SIZE + 0xFFFF) & ~0xFFF)
        m.uc.mem_write(save_va + 0x2E0, b"ROST" + struct.pack("<I", arena.save_declared(arena.CAPACITY_ARENA_SIZE)))
        pp_tag = bytearray(ext.PP_SIZE)
        struct.pack_into("<4s4sHHI", pp_tag, 0, b"PPGF", b"0001", 1, 32, 34287)
        pp_tag[32:40] = b"B81PREV!"
        m.uc.mem_write(save_va + native_sz + ext.CAREER_SIZE, bytes(pp_tag))
        m.put(0x00E576A0, 2)  # LEAGUE_MODE = Franchise
        # Load the preview save -> hosted PP must receive pp_tag, xt_load_footer records result=1 (no body -> fresh)
        m.call(ff_at["xt_load_footer"], ecx=save_va, edx=save_sz)
        pp_ram_va, _pp_base = pp.hosted_addresses(self.payload)
        self.assertEqual(bytes(m.uc.mem_read(pp_ram_va + 32, 8)), b"B81PREV!")
        # Now compute save size and save -> body is allocated & written before PP footer
        extra = m.call(ff_at["xt_size_extra"])
        self.assertEqual(extra, ext.BODY_SIZE + ext.PP_SIZE)
        new_total = native_sz + ext.CAREER_SIZE + extra
        m.call(ff_at["xt_save_footer"], ecx=save_va, edx=new_total)
        written_body = bytes(m.uc.mem_read(save_va + native_sz + ext.CAREER_SIZE, ext.BODY_SIZE))
        written_pp = bytes(m.uc.mem_read(save_va + new_total - ext.PP_SIZE, ext.PP_SIZE))
        self.assertTrue(ext.read_body(written_body)["header_ok"])
        self.assertEqual(written_pp[32:40], b"B81PREV!")

    def test_two_closed_seasons_update_team_history_seasons_records_chase_2008_and_leaders(self):
        """Run native history_close for 2026 (Chase 2,008 rec yds) and 2027, then draw Team History natively
        from that live 2K5XTND1 body and prove Seasons, SINCE 2026 totals, Club Records, Record Book, and Leaders update."""
        from tests.mod_editor.test_nfl2k5_honors import Machine, word
        m = Machine(self.payload)
        m.capture_text()
        m.rects = []
        m.hook(0x6BBE0, lambda mm: None, 20)
        m.hook(0x6BC30, lambda mm: None, 32)
        # Map extra body in RAM and point franchise_footer's body pointer word directly at a fresh sealed body
        body_va = 0x3800000
        m.uc.mem_map(body_va, 0x20000)
        m.uc.mem_write(body_va, ext.empty_body())
        m.put(ff.body_pointer_va(self.payload), body_va)

        # Build a 32-club league with CIN at slot 6 ("CIN", "Cincinnati", "Bengals")
        m.put(0x003204AD, 2026 + 11)  # base_year = 2026
        m.put(0x00E576A0, 2)          # Franchise mode
        m.put8(0x005151C4, 18)        # 18-week regular season
        m.put8(0x00133A41, 21)        # SB_ROW_IMM = 0x15 (18-week schedule)
        m.put(0x00E576B8, 0)          # SEASONS = 0 (closing 2026)
        clubs = list(hs.CLUBS_2026)
        cin_idx = clubs.index("CIN")
        teams_base = m.HEAP + 0x40000
        names_at = m.HEAP + 0x48000
        team_vas = []
        for i, code in enumerate(clubs):
            t = teams_base + 0x200 * i
            m.uc.mem_write(t, bytes(0x200))
            for off, s in ((0x108, code), (0x138, "Cincinnati" if i == cin_idx else code),
                           (0x104, "Bengals" if i == cin_idx else "Club")):
                enc = (s + "\0").encode("utf-16le")
                m.uc.mem_write(names_at, enc)
                m.put(t + off, names_at)
                names_at += len(enc) + 2
            m.put(0x00E576D4 + 4 * i, i // 4)  # DIVISIONS[i]
            # Head coach pointer at t + 0x110 -> coach name at +0x00/+0x04
            coach = names_at
            m.uc.mem_write(coach, bytes(0x20))
            names_at += 0x20
            for off, s in ((0x00, "Zac"), (0x04, "Taylor")):
                enc = (s + "\0").encode("utf-16le")
                m.uc.mem_write(names_at, enc)
                m.put(coach + off, names_at)
                names_at += len(enc) + 2
            m.put(t + 0x14C, coach)
            m.put(0x00E5786C + 4 * i, t)
            team_vas.append(t)
        m.put(0x00E576AC, 32)

        # Put Ja'Marr Chase on CIN with prior 2021-2025 Bengals career (6,837 rec yds, 54 rec TD) in slots 0..4
        # plus 2,008 receiving yards (field 13) and 140 receptions (field 12) in 2026 (slot 5)
        prior = []
        for yr, (rec, yds, td) in enumerate(((81, 1455, 13), (87, 1046, 9), (100, 1216, 7), (127, 1708, 17), (105, 1412, 8))):
            prior.extend((word(0, yr, 17), word(12, yr, rec), word(13, yr, yds), word(14, yr, td), word(87, yr, cin_idx + 1)))
        chase = m.roster([(5, prior + [word(0, 5, 17), word(12, 5, 140), word(13, 5, 2008), word(14, 5, 16),
                                       word(87, 5, cin_idx + 1)])])[0]
        m.put8(chase + 0x35, 3)  # WR
        for off, s in ((0x10, "Ja'Marr"), (0x14, "Chase")):
            enc = (s + "\0").encode("utf-16le")
            m.uc.mem_write(names_at, enc)
            m.put(chase + off, names_at)
            names_at += len(enc) + 2
        # Add Chase to CIN's team roster list (0x54*k at +0..+0x11B, count at +0x11C)
        m.put(team_vas[cin_idx] + 0, chase)
        m.put8(team_vas[cin_idx] + 0x11C, 1)
        m.put(0x00E5775C + 4 * cin_idx, 1)  # human controls CIN
        m.put(0x00E3C0A0, team_vas[cin_idx])

        # Hook retail league getters used by history_close and history_screen
        m.hook(0x000C6430, lambda mm: 32)
        m.hook(0x000C4C50, lambda mm: team_vas[mm.reg("ECX")] if mm.reg("ECX") < 32 else 0)
        m.hook(0x000C4CA0, lambda mm: team_vas.index(mm.reg("ECX")) if mm.reg("ECX") in team_vas else 0xFF)
        m.hook(0x000C4D70, lambda mm: team_vas[cin_idx])  # COACHED()
        m.hook(0x0013ED70, lambda mm: None)               # displaced contract ring

        # Write a 17-game schedule grid for 2026: CIN goes 12-5 and wins Super Bowl (row 21 = weeks+3)
        def write_grid(cin_wins, win_sb):
            grid = bytearray(22 * 17 * 8)
            scores = bytearray(22 * 17 * 10)
            for wk in range(17):
                # Pair CIN against another club each week
                opp = (cin_idx + 1 + wk) % 32
                cell = (wk * 17 + 0) * 8
                sc = (wk * 17 + 0) * 10
                grid[cell:cell + 3] = bytes((3, cin_idx, opp))
                if wk < cin_wins:
                    scores[sc:sc + 10] = bytes((7, 7, 7, 7, 0, 3, 7, 0, 7, 0))  # 28-17 CIN win
                else:
                    scores[sc:sc + 10] = bytes((3, 7, 0, 7, 0, 7, 7, 7, 7, 0))  # 17-28 CIN loss
            # Super Bowl at row 21 (weeks=18 -> 18+3=21), slot 0
            sb_cell = (21 * 17 + 0) * 8
            sb_sc = (21 * 17 + 0) * 10
            grid[sb_cell:sb_cell + 3] = bytes((3, cin_idx, 0))
            if win_sb:
                scores[sb_sc:sb_sc + 10] = bytes((10, 7, 7, 7, 0, 7, 7, 3, 7, 0))  # 31-24 CIN wins SB
            else:
                scores[sb_sc:sb_sc + 10] = bytes((7, 7, 3, 7, 0, 10, 7, 7, 7, 0))  # 24-31 CIN loses SB
            m.uc.mem_write(0x00E57C40, bytes(grid))
            m.uc.mem_write(0x00E587F0, bytes(scores))

        # Close season 2026 (SEASONS = 0): CIN 12-5, WON SUPER BOWL, Chase 2,008 rec yds
        write_grid(12, True)
        hist_at = hist.labels(hist.allocations(self.payload)["code"]["va"])
        m.call(hist_at["history_close"])

        # Advance to 2027 (SEASONS = 1): CIN 11-6, LOST SUPER BOWL, Chase adds 1,500 rec yds in slot 6
        m.put(0x00E576B8, 1)
        m.put(chase + 0x24, (m.get(chase + 0x24) & ~(31 << 8)) | (6 << 8))
        # Append 2027 words to Chase's history stream via native HIST_SET (0x14F430)
        m.call(0x0014EDB0, ecx=0)
        for fld, val in ((0, 17), (12, 110), (13, 1500), (14, 12), (87, cin_idx + 1)):
            m.call(0x0014F430, ecx=chase, edx=fld, stack=(val,))
        write_grid(11, False)
        m.call(hist_at["history_close"])

        # Now draw Team History natively from the live body!
        hs_alloc = hs.allocations(self.payload)
        hs_at = hs.labels(hs_alloc["code"]["va"])
        hs_state = hs_alloc["data"]["va"]
        mgr = m.HEAP + 0x70000
        m.uc.mem_write(mgr, bytes(0x200))

        def draw_rows(page, club=cin_idx, scroll=0):
            m.call(hs_at["hist_enter"], ecx=mgr)
            for i, v in enumerate((page, club, scroll, 0, 0)):
                m.put(hs_state + 4 * i, v)
            m.text.clear()
            m.call(hs_at["hist_draw"], ecx=mgr)
            out = {}
            for text, _f, _a, _c, pos in m.text:
                if pos and 88 <= pos[1] < 388:
                    out.setdefault(int((pos[1] - 88) // 30), []).append((pos[0], text))
            return {r: [t for _x, t in sorted(v)] for r, v in sorted(out.items())}

        # 1) SEASONS page: SINCE 2026 totals + 2027 + 2026 + seeded 2025
        seasons_rows = draw_rows(0)
        self.assertEqual(seasons_rows[0], ["SINCE 2026: 23-11   PLAYOFFS 2   DIVISION TITLES 2   SUPER BOWLS 1"])
        self.assertEqual(seasons_rows[2][:2], ["2027", "11-6"])
        self.assertIn("LOST SUPER BOWL", seasons_rows[2])
        self.assertIn("Z. TAYLOR", seasons_rows[2])
        self.assertEqual(seasons_rows[3][:2], ["2026", "12-5"])
        self.assertIn("WON SUPER BOWL", seasons_rows[3])
        self.assertIn("Z. TAYLOR", seasons_rows[3])
        self.assertIn(4, seasons_rows, f"seasons_rows={seasons_rows}")
        self.assertEqual(seasons_rows[4][0], "2025")

        # 2) CLUB RECORDS page: Chase 2,008 NEW 2026 replaces seeded 1,708 (2024)
        rec_rows = []
        for sc in (0, 8, 16):
            rec_rows.extend(draw_rows(1, scroll=sc).values())
        rec_yds_season = [r for r in rec_rows if r[:2] == ["REC. YARDS", "SEASON"]]
        self.assertTrue(rec_yds_season, f"REC. YARDS SEASON missing: {rec_rows}")
        self.assertEqual(rec_yds_season[0], ["REC. YARDS", "SEASON", "2,008", "J. CHASE", "NEW 2026"])

        # 3) NFL RECORD BOOK: Chase 2,008 NEW 2026 replaces Calvin Johnson's 1,964
        book_rows = []
        for sc in range(0, 60, 8):
            book_rows.extend(draw_rows(3, scroll=sc).values())
        nfl_rec_season = [r for r in book_rows if r[:2] == ["REC. YARDS", "SEASON"]]
        self.assertTrue(nfl_rec_season, f"NFL REC. YARDS SEASON missing: {book_rows}")
        self.assertEqual(nfl_rec_season[0][2], "2,008")
        self.assertIn("J. CHASE", nfl_rec_season[0][3])
        self.assertEqual(nfl_rec_season[0][4], "NEW 2026")

        # 4) CLUB LEADERS: Chase (6,837 prior + 2,008 + 1,500 = 10,345 rec yds) jumps into Bengals top-3 all-time!
        leader_rows = []
        for sc in range(0, 30, 8):
            leader_rows.extend(draw_rows(2, scroll=sc).values())
        chase_leaders = [r for r in leader_rows if any("J. CHASE" in c for c in r)]
        self.assertTrue(chase_leaders, f"J. CHASE not in Bengals leaders: {leader_rows}")
        self.assertTrue(any("10,345" in c for r in chase_leaders for c in r), f"Expected 10,345 in {chase_leaders}")


if __name__ == "__main__":
    unittest.main()
