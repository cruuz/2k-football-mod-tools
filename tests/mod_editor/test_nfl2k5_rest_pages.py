"""Playoff Tree, Awards, the picture before kickoff and the Super Bowl marks: installing, places, the stored program. No console."""
import importlib.util
import json
import os
import re
from pathlib import Path
import struct
import subprocess
import sys
import unittest

from tests.mod_editor._elf32 import needs_elf32

from mod_editor.core import nfl2k5_historic_styles as styles
from mod_editor.core import nfl2k5_rest_pages as rest
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]
HAVE_UC = importlib.util.find_spec("unicorn") is not None
RETAIL = Path("/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)")


class Module(unittest.TestCase):
    def test_off_is_the_same_file(self):
        self.assertEqual((b"anything", {"state": "off", "changed": False}), rest.apply(b"anything"))

    def test_owner_and_room(self):
        self.assertIn(rest.OWNER, space.LATE_OWNERS)
        self.assertLessEqual(len(rest.BODY), rest.CODE_SIZE)

    def test_the_marks(self):
        marks = rest.marks()
        self.assertEqual(sorted(f"logo_{y}_0" for y in "LXI LXII LXIII LXIV LXV LXVI LXVII LXVIII LXIX LXX SB".split()), sorted(marks))
        for name, blocks in marks.items():
            slot = rest.slot(name, blocks, 66816)
            self.assertEqual((66816, name), (len(slot), styles.slot_name(slot)))

    @needs_elf32
    def test_stored_program_is_the_source(self):
        run = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import make\n"
                              "from mod_editor.core import nfl2k5_rest_pages as p\n"
                              "assert make.program() == (p.BODY, p.LABELS, p.PLACES, p.CAREER_PLACES)\n"
                              "assert make.build.CAREER == p.CAREER_NAMES", str(ROOT / "tools/rest_pages")],
                             cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT)})
        self.assertEqual(0, run.returncode, run.stderr[-600:])


@unittest.skipUnless((RETAIL / "default.xbe").exists(), "the game's own files are absent")
class Game(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_widescreen as widescreen
        cls.plain = (RETAIL / "default.xbe").read_bytes()
        cls.wide, _ = widescreen.apply(cls.plain, widescreen.DEFAULT_ASPECT)

    def test_the_games_places(self):
        image = XbeImage(self.plain)
        read = lambda va: struct.unpack("<I", image.read(va, 4))[0]
        for name, va, old, new in rest._edits(0x1577000):
            self.assertEqual(old, image.read(va, len(old)), name)
            self.assertEqual(len(old), len(new))
        # every action of the messages 7, 8 and 9 of our pages, and nothing else, is what drew the old page
        found = {}
        for page in rest.PAGES.values():
            row = read(page + 4)
            while read(row):
                action = read(row + 4)
                while read(row) in (7, 8, 9) and read(action):
                    found[action + 4 * read(action)] = read(action + 4 * read(action))
                    action += 0x24
                row += 8
        self.assertEqual({va: old for rows in rest.DRAWINGS.values() for va, old in rows.items()} | {0x57CF6C: 0x36E920, 0x57CDA4: 0x36E7E0}, found)   # these two also write the names: only their last two calls go

    def test_only_128_mb_and_wide(self):
        self.assertEqual("retail", rest.status(self.plain))
        self.assertEqual(self.plain, rest.apply(self.plain)[0])
        with self.assertRaisesRegex(ValueError, "128 MB"):
            rest.apply(self.plain, enabled=True)
        with self.assertRaisesRegex(ValueError, "128 MB"):
            rest.apply(self.wide, enabled=True, memory_mb=64)
        narrow, _ = space.apply(self.plain, rest.REQUESTS, scaleout=True)
        with self.assertRaisesRegex(ValueError, "16:9"):
            rest.apply(narrow, enabled=True)

    def test_alone_and_with_the_loading_show(self):
        from mod_editor.core import nfl2k5_loading_show as show
        from mod_editor.core import nfl2k5_widescreen_menus as menus
        alone, _ = space.apply(self.wide, rest.REQUESTS, scaleout=True)
        on, receipt = rest.apply(alone, enabled=True)
        self.assertEqual(("applied", [name for name in rest.PAGES if name != "Playoff Tree"]), (rest.status(on), receipt["pages"]))        # six clubs a side: the game's own tree stays
        self.assertEqual(on, rest.apply(on, enabled=True)[0])
        broken = bytearray(on)
        broken[on.index(rest.BODY[:16]) + 5000] ^= 1
        self.assertEqual("foreign", rest.status(bytes(broken)))
        both, _ = space.apply(self.wide, menus.REQUESTS + show.REQUESTS + rest.REQUESTS, scaleout=True)
        both, _ = show.apply(menus.apply(both)[0], enabled=True)
        first = rest.apply(both, enabled=True)[0]
        self.assertEqual(("applied", "applied", "applied"), (rest.status(first), show.status(first), menus.status(first)))
        self.assertNotEqual(rest._where(on), rest._where(first))         # another place, the same program
        image = XbeImage(first)
        for page in [va for name, va in rest.PAGES.items() if name != "Playoff Tree"]:
            self.assertEqual(rest._where(first)[0] + rest.LABELS["rest_page"], struct.unpack("<I", image.read(page + 8, 4))[0])

    def test_team_ratings_as_team_select_prints_them(self):
        """The picture before kickoff asks the modern ratings where they are on the disc, else the game's own three functions."""
        from mod_editor.core import nfl2k5_modern_positions as modern
        from mod_editor.core import nfl2k5_position_pools as pools
        from mod_editor.core import nfl2k5_team_ratings as ratings
        read = lambda p: struct.unpack("<3I", XbeImage(p).read(rest._where(p)[0] + rest.LABELS["rating_calls"], 12))
        plain = rest.apply(space.apply(self.wide, rest.REQUESTS, scaleout=True)[0], enabled=True)[0]
        self.assertEqual((0xC4830, 0xC4860, 0xC48A0), read(plain))
        first, _ = ratings.apply(space.apply(pools.apply(modern.apply(self.wide)[0])[0], (), scaleout=True)[0])
        both = rest.apply(first, enabled=True)[0]
        self.assertEqual(("applied", "applied"), (rest.status(both), ratings.status(both)))
        self.assertEqual(ratings.entrypoints(both), read(both))
        self.assertNotIn(0xC4830, read(both))
        at = XbeImage(both).offset(rest._where(both)[0] + rest.LABELS["rating_calls"])
        self.assertEqual("foreign", rest.status(both[:at] + struct.pack("<I", 0xC4830) + both[at + 4:]))

    def test_the_tree_comes_with_the_season_of_2026(self):
        from unittest import mock
        from mod_editor.core import nfl2k5_playoff_picture as picture
        room, _ = space.apply(self.wide, rest.REQUESTS, scaleout=True)
        with mock.patch.object(picture, "status", return_value="applied"):
            on, receipt = rest.apply(room, enabled=True)
            self.assertEqual((list(rest.PAGES), "applied"), (receipt["pages"], rest.status(on)))
        self.assertEqual("foreign", rest.status(on))

    def test_the_club_logos_stay(self):
        """The marks join the archive; every logo that was there is still found by its name, byte for byte."""
        row = styles.AGGREGATES[0]
        with styles.Source(RETAIL / "vc_53450030") as source:
            state, record, body, want = rest._archive(source)
            self.assertEqual("retail", state)
            count, room, hashes = styles.parse_record(record)
            new_record, new_body = styles.grow_aggregate(record, body, want)
        self.assertEqual((count + 11, room), styles.parse_record(new_record)[:2])
        both = {h: i for i, h in enumerate(styles.parse_record(new_record)[2])}
        for i, h in enumerate(hashes):
            self.assertEqual(body[i * room:(i + 1) * room], new_body[both[h] * room:(both[h] + 1) * room])
        for name in want:
            self.assertEqual(want[name], styles.member_slot(new_record, new_body, name))
        self.assertEqual(row["name"], "logos")


@unittest.skipUnless((RETAIL / "default.xbe").exists(), "the game's own files are absent")
class Career(unittest.TestCase):
    """MyCareer's pages: the hook comes only with Career Home, alone and beside the creator's own."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_my_career_home as home
        from mod_editor.core import nfl2k5_my_career_mode as mode
        from mod_editor.core import nfl2k5_widescreen as widescreen
        cls.plain, _ = widescreen.apply((RETAIL / "default.xbe").read_bytes(), widescreen.DEFAULT_ASPECT)
        cls.career = home.apply(mode.apply(cls.plain)[0])[0]
        cls.on, cls.receipt = rest.apply(cls.career, enabled=True)
        cls.va, cls.old, _name = rest.CAREER_LOOK

    def test_only_with_career_home(self):
        alone, receipt = rest.apply(space.apply(self.plain, rest.REQUESTS, scaleout=True)[0], enabled=True)
        self.assertEqual((False, self.old), (receipt["my_career"], XbeImage(alone).read(self.va, 7)))
        self.assertEqual("applied", rest.status(alone))
        self.assertTrue(self.receipt["my_career"])
        base = rest._where(self.on)[0]
        jump = b"\xe9" + struct.pack("<i", base + rest.LABELS["career_look"] - self.va - 5) + b"\x90\x90"
        self.assertEqual(("applied", jump), (rest.status(self.on), XbeImage(self.on).read(self.va, 7)))
        self.assertEqual(self.on, rest.apply(self.on, enabled=True)[0])
        self.assertEqual("retail", rest.status(self.career))

    def test_the_rows_of_the_hub_in_their_order(self):
        """AROUND THE LEAGUE is a row of its own above SETTINGS + SAVE; the rows are read from the installed program."""
        source = (ROOT / "tools/rest_pages/career.c").read_text(encoding="utf-8")
        rows = lambda name: re.findall(r'(?:CALLS|OPENS)\(u"([^"]+)"', source[source.index(name):].split("};", 1)[0])
        self.assertEqual(["PLAY NEXT GAME", "SCHEDULE", "PRACTICE", "MyPlayer", "UPGRADES", "TRADE + RELEASE", "AROUND THE LEAGUE", "SETTINGS + SAVE"], rows("home_rows[]"))
        self.assertNotIn("CLASSIC", " ".join(rows("option_rows[]")))
        image = XbeImage(self.on)
        base = rest._where(self.on)[0]
        body = image.read(base, rest.CODE_SIZE)
        at = [body.find(f"{word}\0".encode("utf-16le")) for word in ("AROUND THE LEAGUE", "LEAGUE HISTORY", "FANTASY LEADERS")]
        self.assertTrue(all(a > 0 for a in at), at)

    def test_controller_setup_and_the_loading_page_share_mycareers_rows(self):
        """No SWITCH PLAYER in a MyCareer game, and CALL FOR THE BALL, stand in controls.c alone: one line there changes both pages."""
        shared = (ROOT / "tools/menu_look/controls.c").read_text(encoding="utf-8")
        own = (ROOT / "tools/rest_pages/setup.c").read_text(encoding="utf-8")
        self.assertEqual(1, shared.count('u"CALL FOR THE BALL"'))
        self.assertNotIn('u"CALL FOR THE BALL"', own)
        for rule in ("mine = career();", "if (mine && m[i].event == 0x01) { y -= high; continue; }", "if (!defense && mine == 2) { m = call; n = 1; s = DEFENDER; }"):
            self.assertIn(rule, shared)
            self.assertIn(rule.replace("U mine", "mine"), own)

    def test_a_half_put_in_page_is_foreign(self):
        at = XbeImage(self.on).offset(self.va)
        self.assertEqual("foreign", rest.status(self.on[:at] + self.old + self.on[at + 7:]))

    def test_the_creators_pages_beside_it(self):
        from mod_editor.core import nfl2k5_create_pages as create
        from mod_editor.core import nfl2k5_my_career_home as home
        from mod_editor.core import nfl2k5_my_career_mode as mode
        room = space.apply(self.plain, mode.REQUESTS + create.REQUESTS + rest.REQUESTS, scaleout=True)[0]    # as the build: all places first, then the owners
        both = rest.apply(create.apply(home.apply(mode.apply(room)[0])[0], enabled=True)[0], enabled=True)[0]
        self.assertEqual(("applied", "applied"), (rest.status(both), create.status(both)))
        image = XbeImage(both)
        self.assertEqual((0xE9, 0xE9), (image.read(0x14D310, 1)[0], image.read(self.va, 1)[0]))

    @unittest.skipUnless(HAVE_UC, "needs unicorn")
    def test_other_pages_pass_with_every_register_and_flag(self):
        """The seven bytes of the game against our way round them, MyCareer in memory or not, none of its pages asking."""
        import random
        import unicorn as u
        import unicorn.x86_const as x
        names, dice = rest._career(self.on), random.Random(5)
        regs = [getattr(x, f"UC_X86_REG_{n}") for n in "EAX EBX ECX EDX ESI EDI EBP ESP EFLAGS EIP".split()]

        def machine(payload):
            uc, image = u.Uc(u.UC_ARCH_X86, u.UC_MODE_32), XbeImage(payload)
            uc.mem_map(0x10000, 0x1900000)
            for s in image.sections:
                uc.mem_write(s.start, image.read(s.start, s.raw_size))
            return uc
        old, new = machine(self.career), machine(self.on)
        for loaded in (0, 1):
            new.mem_write(names["career_loaded"], struct.pack("<I", loaded))
            for _ in range(60):
                start = [dice.choice((0, 0x40, dice.getrandbits(32))), *(dice.getrandbits(32) for _ in range(6)), 0x1880000]
                ends = []
                for uc in (old, new):
                    for r, v in zip(regs, start):
                        uc.reg_write(r, v)
                    uc.reg_write(x.UC_X86_REG_EFLAGS, 0x202)
                    stop = uc.hook_add(u.UC_HOOK_CODE, lambda m, at, *_: at in (0x14D31C, 0x14D365) and m.emu_stop())
                    uc.emu_start(self.va, 0, count=20000)
                    uc.hook_del(stop)
                    ends.append([uc.reg_read(r) for r in regs])
                self.assertIn(ends[0][-1], (0x14D31C, 0x14D365))
                self.assertEqual(*ends)

    @needs_elf32
    def test_every_name_of_mycareer_lands_where_the_linker_puts_it(self):
        base, state = rest._where(self.on)
        run = subprocess.run([sys.executable, "-c", "import json, sys; sys.path.insert(0, sys.argv[1]); import build\n"
                              "names = json.loads(sys.stdin.read())\n"
                              "sys.stdout.buffer.write(build.code(int(sys.argv[2]), int(sys.argv[3]), career=names)[0])",
                              str(ROOT / "tools/rest_pages"), str(base), str(state)], cwd=ROOT, capture_output=True,
                             input=json.dumps(rest._career(self.on)).encode(), env={**os.environ, "PYTHONPATH": str(ROOT)})
        self.assertEqual(0, run.returncode, run.stderr[-600:])
        self.assertEqual(run.stdout, XbeImage(self.on).read(base, len(run.stdout)))


if __name__ == "__main__":
    unittest.main()
