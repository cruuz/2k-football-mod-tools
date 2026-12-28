"""Franchise History table cells measured with the game's own menu fonts (review job b81-rev-menus).

beta 81 fitted the column headings (test_headers_fit_with_the_retail_menu_fonts). The data rows use the same
fit rule: the largest of the menu fonts 4, 3 and 8 whose width fits the cell, else the narrowest. When even the
narrowest font is wider than the cell, the text runs into the next column. This draws every page of the real
2026 history seed with the retail FONT archive loaded and checks each table row for overlapping cells.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests" / "mod_editor")]

from mod_editor.core import nfl2k5_history_screen as hist  # noqa: E402
import tests.mod_editor.test_b780_j4_history_screen as j4  # noqa: E402
from tests.mod_editor.test_nfl2k5_honors import HAVE_UC, XBE  # noqa: E402


def load_fonts(m, pack):
    """The screen's three real fonts in the game's slots; returns {font object: (font, glyphs)}."""
    from tools.nfl2k5_scorebug_projection import read_fonts
    arena = 0x3200000
    m.uc.mem_map(arena, 0x40000)
    fonts = {}
    for font in read_fonts(pack):
        if font.slot not in (3, 4, 8):
            continue
        obj = arena + font.object_offset
        m.uc.mem_write(arena, font.decoded)
        m.put(obj + 8, arena + font.range_offset)
        for row in font.ranges:
            m.put(arena + row["record_offset"] + 4, arena + row["glyph_records_offset"])
        m.put(0xA90ECC + 4 * font.slot, obj)
        fonts[obj] = font, {g.codepoint: g for g in font.glyphs}
        arena += (len(font.decoded) + 4095) & -4096
    return fonts


@unittest.skipUnless(HAVE_UC and XBE.is_file() and (XBE.parent / "vc_53450030/0").is_file(),
                     "retail executable, FONT archive and Unicorn required")
class HistoryCellsFitTests(j4.NativeTests):
    """Reuses the j4 native machine; only the cell-fit checks below are new."""

    def setUp(self):
        seed = hist.load_seed()
        if seed is None:
            self.skipTest("no real-history seed in this tree")
        self.payload, _ = hist.install(self.retail, seed=seed, xtnd_ptr_va=self.WORDS)

    def _machine_with_fonts(self):
        m = self.machine()
        m._hooks.clear()                       # native selection, measurement, alignment and positioning
        fonts = load_fonts(m, XBE.parent / "vc_53450030/0")
        m.hook(0x6BBE0, lambda mm: None, 20)
        m.cells = []

        def capture(mm):
            ctx = mm.reg("ECX")
            label = mm.wide(mm.reg("EDX"))
            font, glyphs = fonts[mm.get(ctx)]
            x, y = mm.float_at(ctx + 16), mm.float_at(ctx + 20)
            pen, left, right = 0, 0, 0
            for char in label:
                glyph = glyphs.get(ord(char))
                if char == " " or glyph is None:
                    pen += font.space_advance
                else:
                    left, right = min(left, pen + glyph.left), max(right, pen + glyph.right)
                    pen += glyph.advance
            align = mm.get(ctx + 0x64)
            if align == 2:
                x -= pen
            elif align == 3:
                x -= pen / 2.0
            mm.cells.append((round(y), x + left, x + right, label, font.slot))
        m.hook(0xF1C70, capture)
        m.subbars = []

        def record_subbar(_uc, _addr, _size, _data):
            sp = m.reg("ESP")
            text = m.wide(m.reg("ECX"))
            style = m.reg("EDX")
            x = m.float_at(sp + 4)
            y = m.float_at(sp + 8)
            min_w = m.float_at(sp + 16)
            color = m.get(sp + 32)
            m.subbars.append((text, style, x, y, min_w, color))
        m.uc.hook_add(m.u.UC_HOOK_CODE, record_subbar, begin=0x6BC30, end=0x6BC30)
        return m

    def _overlaps(self, m, **page):
        m.cells.clear()
        m.subbars.clear()
        self.draw(m, **page)
        rows = {}
        for y, left, right, label, _slot in m.cells:
            if 88 <= y < 388:
                rows.setdefault(y, []).append((left, right, label))
        bad = []
        for y, cells in rows.items():
            cells.sort()
            for (l1, r1, a), (l2, r2, b) in zip(cells, cells[1:]):
                if r1 > l2:
                    bad.append((tuple(sorted(page.items())), a, b, round(r1 - l2, 1)))
        return bad

    def test_record_rows_fit_their_columns_for_every_club(self):
        m = self._machine_with_fonts()
        bad = []
        for tab in range(4):
            for scroll in (0, 5, 8):
                bad += self._overlaps(m, page=3, tab=tab, scroll=scroll)
        for club in range(32):
            for tab in range(3):
                for scroll in (0, 5):
                    bad += self._overlaps(m, page=1, club=club, tab=tab, scroll=scroll)
        self.maxDiff = None
        self.assertEqual(sorted(set(bad), key=str), [])

    def test_record_book_sacks_display_actual_records_not_doubled(self):
        # I11: NFL RECORDS sack lines from the real 2026 seed must show 7 (game), 23 (season), 200 (career).
        m = self.machine()
        seen = {}
        for tab in range(3):
            for scroll in range(0, 60, 5):
                for row in self.draw_rows(m, page=3, tab=tab, scroll=scroll).values():
                    if row and row[0] == "SACKS":
                        seen[tab] = tuple(row[1:3])
        self.assertEqual(seen, {0: ("23", "M. GARRETT"), 1: ("7", "D. THOMAS"), 2: ("200", "1. B. SMITH")})

    def test_every_club_shows_its_guide_records(self):
        """The clubs' own printed lists fill what the statistics since 1999 cannot know (nfl2k5_club_records_guides)."""
        m = self.machine()
        club = [m.wide(m.get(va + 0x108)) for va in m.club_va].index("CIN")
        rows = {row[0]: row for scroll in (0, 5) for row in self.draw_rows(m, page=1, club=club, tab=1, scroll=scroll).values()}
        self.assertEqual(rows["RUSH YARDS"], ["RUSH YARDS", "278", "C. DILLON", "HB", "2000"])
        self.assertEqual(rows["RUSH TD"][1], "4")

    def test_quoted_nicknames_do_not_cut_the_surname(self):
        self.assertEqual(hist.short_name('Dick "Night Train" Lane'), "D. LANE")
        self.assertEqual(hist.short_name('Harold "Red" Grange'), "H. GRANGE")
        self.assertEqual(hist.short_name("Steve Smith Sr."), "S. SMITH SR.")

    def test_season_rows_fit_their_columns_for_every_club(self):
        m = self._machine_with_fonts()
        bad = []
        for club in range(32):
            for scroll in range(0, 24, 8):
                bad += self._overlaps(m, page=0, club=club, scroll=scroll)
        self.maxDiff = None
        self.assertEqual(sorted(set(bad), key=str), [])

    def test_award_and_hall_rows_fit_their_columns(self):
        m = self._machine_with_fonts()
        bad = []
        for award in range(8):
            for scroll in range(0, 80, 8):
                bad += self._overlaps(m, page=4, award=award, scroll=scroll)
        for scroll in range(0, 400, 8):
            bad += self._overlaps(m, page=5, scroll=scroll)
        self.maxDiff = None
        self.assertEqual(sorted(set(bad), key=str), [])

    def test_leader_rows_fit_their_columns_for_every_club(self):
        m = self._machine_with_fonts()
        bad = []
        for club in range(32):
            for scroll in (0, 6):
                for tab in range(4):
                    bad += self._overlaps(m, page=2, club=club, tab=tab, scroll=scroll)
        self.maxDiff = None
        self.assertEqual(sorted(set(bad), key=str), [])

    def test_page_strip_tabs_have_clean_gaps_and_stay_within_table_bounds(self):
        # I09: AWARDS and HALL OF FAME ran together at y=391 ("AWARDSHALL OF FAME").
        m = self._machine_with_fonts()
        m.cells.clear()
        self.draw(m, page=0, club=0)
        tabs = sorted([(left, right, label) for y, left, right, label, _slot in m.cells if y == 391])
        self.assertEqual([label for _l, _r, label in tabs],
                         ["SEASONS", "RECORDS", "LEADERS", "NFL RECORDS", "AWARDS", "HALL OF FAME"])
        self.assertGreaterEqual(tabs[0][0], 40.0)
        self.assertLessEqual(tabs[-1][1], 604.0)
        for (_l1, r1, a), (l2, _r2, b) in zip(tabs, tabs[1:]):
            self.assertGreaterEqual(l2 - r1, 8.0, f"tab gap too tight between {a!r} and {b!r}: {l2 - r1:.1f}px")

    def test_subtitle_uses_retail_subbar_with_arrows_and_fits_silver_bar(self):
        # I09: Team History must draw its subtitle through retail 0x6BC30 at y=73 (silver sub-bar center)
        # with L/R arrows (style=1) on L/R pages and no arrows (style=0) on Record Book.
        m = self._machine_with_fonts()
        for page, want_style in ((0, 1), (1, 1), (2, 1), (3, 0), (4, 1), (5, 1)):
            m.cells.clear()
            m.subbars.clear()
            self.draw(m, page=page, club=0, award=5)
            self.assertEqual(len(m.subbars), 1, f"page {page} did not call retail sub-bar 0x6BC30")
            text, style, x, y, _min_w, _color = m.subbars[0]
            self.assertEqual(style, want_style, f"page {page} ({text}) arrow style")
            self.assertEqual((x, y), (320.0, 73.0), f"page {page} ({text}) sub-bar position")
        # Every award header (including longest: COMEBACK PLAYER OF THE YEAR) stays inside the silver bar (x 147..636)
        for award in range(8):
            m.cells.clear()
            m.subbars.clear()
            self.draw(m, page=4, award=award)
            sub_cells = [(l, r, lbl) for y, l, r, lbl, _s in m.cells if y < 88]
            self.assertEqual(len(sub_cells), 1, f"award {award}: {sub_cells}")
            l, r, lbl = sub_cells[0]
            self.assertGreaterEqual(l, 160.0, f"award {lbl} clipped left at {l}")
            self.assertLessEqual(r, 620.0, f"award {lbl} clipped right at {r}")

    def test_table_uses_uniform_font_across_all_pages(self):
        # I09: table rows and headers must not mix giant font 4 and small font 3 across adjacent cells.
        m = self._machine_with_fonts()
        for page in range(6):
            m.cells.clear()
            self.draw(m, page=page, club=0, award=0)
            slots = {slot for y, _l, _r, _lbl, slot in m.cells if 88 <= y < 388}
            self.assertEqual(slots, {3}, f"page {page} mixed table fonts: {slots}")


# The inherited j4 cases run in their own file; keep only the cases above here.
for _name in [n for n in vars(j4.NativeTests) if n.startswith("test_")]:
    setattr(HistoryCellsFitTests, _name, None)


if __name__ == "__main__":
    unittest.main()
