"""Player Progress and Preparation Results show a hurt man's healthy rating, but the game went on ordering the list by the lowered one:
74, 92, 67 (running game, 12/26). Our own column record orders by what the page shows; the record all other pages share stays the game's."""
import importlib.util
from pathlib import Path
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

HERE = Path(__file__).resolve().parents[2]
TOOLS = HERE / "tools/mynfl_pages"
SHARED, TURN = 0x540BA8, 0x2B83E0                  # the game's OVERALL column; Y of these pages


@needs_elf32
class ProgressOrder(unittest.TestCase):
    def test_hurt_men_stand_where_their_shown_rating_belongs(self):
        from mod_editor.core import nfl2k5_mynfl_pages as pages
        sys.path.insert(0, str(TOOLS))
        try:
            spec = importlib.util.spec_from_file_location("view_progress", TOOLS / "view_progress.py")
            view = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(view)
            m = view.Progress("SF")
        except (FileNotFoundError, ImportError) as exc:
            raise unittest.SkipTest(f"private game data is not here: {exc}")

        def overall(man, healthy):
            word = m.get(man + 0x28)
            if healthy:
                m.put(man + 0x28, word & ~0x3FF)
            value = m.call(0xE6660, ecx=man) & 0xFF
            m.put(man + 0x28, word)
            return value

        def shown():
            return [overall(p, True) for p in m.men()]
        sheet = next(k for k in range(17) if (m.open(view.PROGRESS, k), len(m.men()))[1] >= 6)
        men = m.men()
        for man in (men[0], men[len(men) // 2], men[-1]):       # food poisoning, doubtful: a pair of the game's own table of injuries
            m.put(man + 0x28, m.get(man + 0x28) & ~0x3FF | 0x60)
            m.put(man + 0x20, m.get(man + 0x20) & 0x3FFFFF | 0xC0800000)
            m.put(man + 0x24, m.get(man + 0x24) & ~(7 << 28) | 3 << 28)
            self.assertLess(overall(man, False), overall(man, True))
        m.open(view.PROGRESS, sheet)
        self.assertNotEqual(shown(), sorted(shown(), reverse=True), "the game's own order is by the lowered rating")

        record = bytes(m.uc.mem_read(SHARED, 176))
        base, state = m.alloc(pages.CODE_SIZE), m.alloc(pages.built.STATE_SIZE)
        m.uc.mem_write(base, pages.code_for(base, state, 0x1776A0))
        for va, (old, name) in pages.ORDER.items():
            self.assertEqual(m.get(va), old)
            m.put(va, base + pages.built.LABELS[name])
        ours = bytes(m.uc.mem_read(base + pages.built.LABELS["healthy_column"], 176))
        self.assertEqual(ours[:8] + ours[12:], record[:8] + record[12:])        # only the function that is asked differs
        before = [bytes(m.uc.mem_read(p, 84)) for p in men]
        for page in (view.PROGRESS, view.PREPARED):
            with self.subTest(page=hex(page)):
                m.open(page, sheet)
                down = shown()
                self.assertEqual(sorted(m.men()), sorted(men))
                self.assertEqual(down, sorted(down, reverse=True))
                m.call(TURN, ecx=m.table, budget=50_000_000)
                self.assertEqual(shown(), sorted(down))
                m.call(TURN, ecx=m.table, budget=50_000_000)
                self.assertEqual(shown(), down)
        self.assertEqual([bytes(m.uc.mem_read(p, 84)) for p in men], before)
        self.assertEqual(bytes(m.uc.mem_read(SHARED, 176)), record)


if __name__ == "__main__":
    unittest.main()
