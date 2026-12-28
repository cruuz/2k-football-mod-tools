"""b82: every function of the menus that stands in a game function's stead leaves the stack and the saved registers as the game's own does.

A question window that took one argument too few off the stack stopped the game at the first open question (December 2026).
Set MENU_AREAS_XBE to a finished 128 MB executable; without it only the check's own two halves are tried on made-up code."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools/menu_look")]
try:
    import capstone  # noqa: F401
    import unicorn  # noqa: F401
    import stack_check
except ImportError:
    stack_check = None
from mod_editor.core import nfl2k5_main_menu_film as film, nfl2k5_menu_areas as areas, nfl2k5_menu_look as menu, nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core import nfl2k5_broadcast_look as look  # noqa: E402

XBE = os.environ.get("MENU_AREAS_XBE")


@unittest.skipUnless(stack_check and XBE and os.path.exists(XBE), "needs capstone, unicorn and MENU_AREAS_XBE, a finished 128 MB executable")
class Stack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = Path(XBE).read_bytes()
        built, _ = look.apply_xbe(cls.before, "menu_look")
        built = film.install_page(built)
        for area in areas.AREAS:
            if area.program:
                built, _ = areas.apply_xbe(built, area.key)
        cls.built = built

    def test_every_function_in_a_game_functions_stead(self):
        number, faults, left = stack_check.check(self.before, self.built)
        self.assertGreaterEqual(number, 60)
        self.assertEqual(faults, [])
        # Their ends agree with the game's (faults above), but these three could not be RUN here: 0x1022E1 steps into the middle of a game function (the
        # simulated play's spot, proven in GameCast's own test over whole games), the two of the menus' look need a real page in memory.
        # A new one stops the test, so somebody looks at it.
        self.assertLessEqual({row.split()[1] for row in left}, {"0xf1c80:", "0x6e260:", "0x1022e1:"})

    def test_the_fault_of_december_would_be_found(self):
        """the question window's own end, `ret 4`, made a plain `ret`: both halves must say so"""
        row = next(r for r in space.layout(self.built)["allocations"] if (r["owner"], r["kind"]) == (menu.OWNER, "code"))
        program = stack_check.Program(self.built)
        start = row["va"] + menu.LABELS["question"]
        body = bytearray(program.bytes_at(row["va"], row["size"]))
        ends = [at for at in range(start - row["va"], min(start - row["va"] + 6000, len(body) - 3)) if body[at:at + 3] == b"\xc2\x04\x00"]
        self.assertTrue(ends)
        self.assertEqual(program.ends(start), {4})
        body[ends[0]:ends[0] + 3] = b"\xc3\x90\x90"
        broken, _ = space.install_code(self.built, menu.OWNER, bytes(body), previous=program.bytes_at(row["va"], row["size"]))
        wrong = stack_check.Program(broken)
        self.assertIn(0, wrong.ends(start))
        self.assertIn("the stack moved by 0", stack_check.run(stack_check.Program(self.before), wrong, start, {4}))

    def test_going_on_inside_the_games_picture_function(self):
        """MyCareer's page of the season before stands before 0x6E6E0, does its first three instructions itself and goes on at the fourth: right as it is,
        for its own menu too, and each way of doing it wrong is found"""
        his, before = 0x6E6E0, stack_check.Program(self.before)
        mine = next(row[3] for row in stack_check.pairs(self.before, self.built) if row[1] == his)
        program = stack_check.Program(self.built)
        head = program.bytes_at(mine, 20)
        self.assertEqual((head[:2], head[6:8], head[8:]), (b"\x81\xf9", b"\x74\x0c", bytes.fromhex("5589e583e4f068e6e60600c3")))
        self.assertEqual(stack_check.run(before, program, mine, {0}, his=his), "")
        self.assertEqual(stack_check.run(before, program, mine, {0}, his=his, ecx=int.from_bytes(head[2:6], "little")), "")
        row = next(r for r in space.layout(self.built)["allocations"] if r["kind"] == "code" and r["va"] <= mine < r["va"] + r["size"])
        whole, at = program.bytes_at(row["va"], row["size"]), mine - row["va"]
        for name, place, wrong, words in (("no push ebp", 8, "90", "esp is not the game's"), ("no mov ebp, esp", 9, "9090", "ebp is not the game's"),
                                          ("not aligned", 11, "909090", "esp is not the game's"), ("aligned twice", 14, "68e3e60600", "esp is not the game's"),
                                          ("inside an instruction", 14, "68e2e60600", "inside one of the game's instructions")):
            with self.subTest(name):
                body = bytearray(whole)
                body[at + place:at + place + len(wrong) // 2] = bytes.fromhex(wrong)
                broken, _ = space.install_code(self.built, row["owner"], bytes(body), previous=whole)
                self.assertIn(words, stack_check.run(before, stack_check.Program(broken), mine, {0}, his=his))


if __name__ == "__main__":
    unittest.main()
