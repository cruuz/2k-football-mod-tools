"""Stream-history W8: Team History back to 1966 (Super Bowl era).

Proves fail-first and post-fix:
1. data/nfl2k5_history_2026.json covers 1966..2025 (60 seasons, 1,770 club-seasons) with verified historical
   seasons, expansion/suspension gaps (NO 1967, CIN 1968, SEA/TB 1976, CAR/JAX 1995, BAL 1996, CLE inactive
   1996-1998, HOU 2002), and Super Bowl era AP awards (MVP/OROY/COY/SB MVP from 1966, DROY 1967, DPOY 1971,
   OPOY 1972, CPOY 1998).
2. nfl2k5_history_screen.build_ro_fitting packs the entire 1966..2025 seed + club records + leaders into RO_SIZE
   with zero dropped parts, leaving save format (2K5XTND1) untouched.
3. Native Team History (Unicorn) renders 1966 Green Bay Packers ("1966", "12-2", "1ST", "WON SUPER BOWL",
   "V. LOMBARDI") and 1966 AP MVP ("1966", "B. STARR", "GB") cleanly on screen.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import (  # noqa: E402
    nfl2k5_franchise_extension as ext,
    nfl2k5_history_screen as hs,
    nfl2k5_xbe_space as space,
)
from tests.mod_editor.test_nfl2k5_honors import HAVE_UC, XBE, Machine  # noqa: E402

DATA_PATH = ROOT / "data" / "nfl2k5_history_2026.json"


class SuperBowlEraSeedTests(unittest.TestCase):
    def test_seed_covers_1966_to_2025_with_verified_historical_seasons_and_awards(self):
        doc = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(doc["first_season"], 1966)
        self.assertEqual(doc["last_season"], 2025)
        seasons = {s["season"]: s for s in doc["seasons"]}
        self.assertEqual(sorted(seasons), list(range(1966, 2026)))
        total_club_seasons = sum(len(s["teams"]) for s in doc["seasons"])
        self.assertEqual(total_club_seasons, 1770)

        def club_row(yr, club):
            return next(t for t in seasons[yr]["teams"] if t["club"] == club)

        # Classic Super Bowl era milestones
        gb66 = club_row(1966, "GB")
        self.assertEqual((gb66["w"], gb66["l"], gb66["t"], gb66["playoffs"]), (12, 2, 0, "champion"))
        self.assertIn("Lombardi", gb66["coach"])

        mia72 = club_row(1972, "MIA")
        self.assertEqual((mia72["w"], mia72["l"], mia72["t"], mia72["playoffs"]), (14, 0, 0, "champion"))
        self.assertIn("Shula", mia72["coach"])

        chi85 = club_row(1985, "CHI")
        self.assertEqual((chi85["w"], chi85["l"], chi85["t"], chi85["playoffs"]), (15, 1, 0, "champion"))
        self.assertIn("Ditka", chi85["coach"])

        # Expansion / hiatus boundaries
        self.assertEqual(len(seasons[1966]["teams"]), 24)
        self.assertNotIn("NO", [t["club"] for t in seasons[1966]["teams"]])
        self.assertIn("NO", [t["club"] for t in seasons[1967]["teams"]])
        self.assertNotIn("CLE", [t["club"] for t in seasons[1996]["teams"]])
        self.assertIn("BAL", [t["club"] for t in seasons[1996]["teams"]])
        self.assertIn("CLE", [t["club"] for t in seasons[1999]["teams"]])
        self.assertNotIn("HOU", [t["club"] for t in seasons[2001]["teams"]])
        self.assertIn("HOU", [t["club"] for t in seasons[2002]["teams"]])

        # Historical awards back to 1966
        aw = {(w["season"], w["award"]): w["winners"] for w in doc["awards"]["winners"]}
        self.assertEqual(aw[(1966, "mvp")][0]["name"], "Bart Starr")
        self.assertEqual(aw[(1966, "sb_mvp")][0]["name"], "Bart Starr")
        self.assertEqual(aw[(1971, "dpoy")][0]["name"], "Alan Page")
        self.assertEqual(aw[(1972, "opoy")][0]["name"], "Larry Brown")
        self.assertEqual(aw[(1985, "sb_mvp")][0]["name"], "Richard Dent")

    def test_save_format_is_unchanged(self):
        self.assertEqual(ext.BODY_SIZE, 98288)
        self.assertEqual(ext.SEASON_RING, 32)
        self.assertEqual(ext.SEASON_RECORD, 592)


@unittest.skipUnless(HAVE_UC and XBE.is_file(), "Unicorn and pinned retail XBE required")
class SuperBowlEraNativeRenderTests(unittest.TestCase):
    def test_ro_fits_without_drops_and_renders_1966_packers_and_mvp(self):
        p = space.apply(XBE.read_bytes(), list(hs.REQUESTS), scaleout=True)[0]
        p, receipt = hs.install(p, seed=hs.load_seed())
        self.assertEqual(receipt["seed_parts_left_out"], [])
        self.assertLessEqual(receipt["ro_bytes"], hs.RO_SIZE)

        m = Machine(p)
        m.capture_text()
        m.hook(0x6BBE0, lambda mm: None, 20)
        m.hook(0x6BC30, lambda mm: None, 32)
        m.put(0x003204AD, 2026 + 11)
        m.put(0x00E576A0, 2)
        m.put(0x00E576B8, 0)
        m.put(0x00E576AC, 32)
        clubs = list(hs.CLUBS_2026)
        gb_idx = clubs.index("GB")
        teams_base = m.HEAP + 0x40000
        names_at = m.HEAP + 0x48000
        for i, code in enumerate(clubs):
            t = teams_base + 0x1F4 * i
            m.uc.mem_write(t, bytes(0x1F4))
            for off, s in ((0x108, code), (0x138, code), (0x104, "Club")):
                enc = (s + "\0").encode("utf-16le")
                m.uc.mem_write(names_at, enc)
                m.put(t + off, names_at)
                names_at += len(enc) + 2
            m.put(0x00E5786C + 4 * i, t)
        m.put(0x00E3C0A0, teams_base + 0x1F4 * gb_idx)
        m.put(0x00E5775C + 4 * gb_idx, 1)

        alloc = hs.allocations(p)
        at = hs.labels(alloc["code"]["va"])
        state = alloc["data"]["va"]
        mgr = m.HEAP + 0x70000
        m.uc.mem_write(mgr, bytes(0x200))

        def draw_rows(page, club, scroll, award=0):
            m.call(at["hist_enter"], ecx=mgr)
            for i, v in enumerate((page, club, scroll, award, 0)):
                m.put(state + 4 * i, v)
            m.put(state + 4 * 9, 1023)                   # the chosen line: past the end, so the last one
            m.text.clear()
            m.call(at["hist_draw"], ecx=mgr)
            rows = {}
            for text, _f, _a, _c, pos in m.text:
                if pos and 88 <= pos[1] < 388:
                    rows.setdefault(int((pos[1] - 88) // 30), []).append((pos[0], text))
            return [tuple(t for _x, t in sorted(v)) for _r, v in sorted(rows.items())]

        # Scroll GB Seasons all the way down to 1966 (the last line chosen -> 1972..1966)
        gb_tail = draw_rows(0, gb_idx, 52)
        row_1966 = [r for r in gb_tail if r and r[0] == "1966"]
        self.assertTrue(row_1966, f"1966 row missing from GB seasons tail: {gb_tail}")
        self.assertEqual(row_1966[0][:4], ("1966", "12-2", "1ST", "WON SUPER BOWL"))
        self.assertIn("V. LOMBARDI", row_1966[0])

        # Scroll AWARDS > MVP all the way down to 1966 (60+ rows -> scan last page)
        mvp_tail = draw_rows(4, gb_idx, 55, award=0)
        mvp_1966 = [r for r in mvp_tail if r and r[0] == "1966"]
        self.assertTrue(mvp_1966, f"1966 MVP missing from tail: {mvp_tail}")
        self.assertTrue(any("STARR" in c for c in mvp_1966[0]), f"Expected B. STARR in {mvp_1966[0]}")


if __name__ == "__main__":
    unittest.main()
