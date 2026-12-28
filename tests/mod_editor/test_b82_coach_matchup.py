"""Coach Matchup (tools/rest_pages/coach.c) with two people, one of them without a VIP, on the page bench. The game takes the coach off
every person's side (0x366E20); without a VIP nobody was left there, and the page said NO HEAD COACH of a club that has one."""
import importlib.util
import sys
import unittest
from pathlib import Path

from tests.mod_editor._elf32 import needs_elf32

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/menu_look"), str(ROOT)]
PAGE, SET_UP, AWAY, HOME = 0x585474, 0x366E20, 0xCC2468, 0xCC24C0
CONNECTED, SIDE_OF, VIP_OF, VIP, GUEST = 0xB37A70, 0xE5FE88, 0xE5FE98, 0xBDFCF0, 0xE601FC


@needs_elf32
class TwoPeople(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import preview
        except Exception as error:                # noqa: BLE001 - no emulator, no imaging library
            raise unittest.SkipTest(f"needs the page bench: {error}")
        if not all(p.exists() for p in (preview.XBE, preview.ROSTER, preview.FONTS)):
            raise unittest.SkipTest("needs an executable, a roster body and the menus' fonts")
        spec = importlib.util.spec_from_file_location("rest_build_coach", ROOT / "tools/rest_pages/build.py")
        rest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rest)
        page = cls.page = preview.Page()
        body, page.labels = rest.code(preview.CODE, preview.STATE)
        page.uc.mem_write(preview.CODE, body)
        page.uc.hook_add(page.u.UC_HOOK_CODE, page.own_label, begin=page.labels["write_label"], end=page.labels["write_label"])
        page.season("SF", 1)
        clubs = [t.abbreviation for t in page.doc.teams[:32]]
        cls.away, cls.home = clubs.index("SEA"), clubs.index("SF")
        cls.asked = []
        page.trap(0xE71E0, lambda: cls.asked.append(page.reg("EDX")) or 0)       # a head coach's picture
        page.trap(0x366DC0, lambda: None, 8)                                     # the playbook a VIP brings along: nothing of this page
        page.put(page.menu, PAGE), page.put(page.menu + 0x100, 0)
        page.uc.mem_write(VIP + 4, "TESTER\0".encode("utf-16le"))

    def sides(self, away_vip, home_vip, people=2, guest=0):
        """The words of the page: the visitor plays with controller 2, the host with controller 1, and the game sets the page up."""
        page = self.page
        page.put(0xE5FE68, page.team(self.home)), page.put(0xE5FE6C, page.team(self.away))
        for pad, side, vip in ((0, 1, home_vip), (1, 2, away_vip)):
            page.put(CONNECTED + 0x244 * pad, int(pad < people))
            page.put(SIDE_OF + 0x1C * pad, side), page.put(VIP_OF + 0x1C * pad, VIP if vip else 0)
        page.put(GUEST, guest)
        page.call(SET_UP)
        self.asked.clear(), page.log.clear()
        page.call(page.labels["coach_matchup"], ecx=0, args=(page.menu,), budget=90_000_000)
        return [e[1] for e in page.log if e[0] == "word"]

    def coach(self, club):
        page = self.page
        man = page.get(page.team(club) + 0x14C)
        return man, [page.text_at(page.get(man + 4 * i)).upper() for i in (0, 1)]

    def test_a_person_without_a_vip_stands_under_his_clubs_head_coach(self):
        words = self.sides(away_vip=False, home_vip=True)
        man, name = self.coach(self.away)
        self.assertEqual(0, self.page.get(AWAY + 16), "the game itself has nobody on his side")
        self.assertNotIn("NO HEAD COACH", words)
        at = words.index("SEAHAWKS, AWAY")
        self.assertEqual([*name, "SEAHAWKS, AWAY", "HEAD COACH"], words[at - 2:at + 2])
        self.assertEqual([man], self.asked)                                      # and his picture, asked for as the game does
        at = words.index("49ERS, HOME")
        self.assertEqual(["TESTER", "49ERS, HOME", "VIP"], words[at - 1:at + 2])

    def test_two_people_without_vips(self):
        words = self.sides(away_vip=False, home_vip=False)
        self.assertEqual([self.coach(self.away)[0], self.coach(self.home)[0]], self.asked)
        self.assertEqual(2, words.count("HEAD COACH"))
        self.assertIn(self.coach(self.home)[1][1], words)

    def test_the_other_sides_stay(self):
        words = self.sides(away_vip=True, home_vip=True)
        self.assertEqual((2, 0, []), (words.count("VIP"), words.count("HEAD COACH"), self.asked))
        computer = self.sides(away_vip=False, home_vip=True, people=1)           # the computer's side: the game puts the coach there
        self.assertEqual(self.coach(self.away)[0], self.page.get(AWAY + 16))
        self.assertEqual(computer, self.sides(away_vip=False, home_vip=True))    # the same words now for a person without a VIP

    def test_a_club_without_a_coach_says_so(self):
        page = self.page
        at = page.team(self.away) + 0x14C
        man = page.get(at)
        page.put(at, 0)
        try:
            self.assertIn("NO HEAD COACH", self.sides(away_vip=False, home_vip=True))
        finally:
            page.put(at, man)


if __name__ == "__main__":
    unittest.main()
