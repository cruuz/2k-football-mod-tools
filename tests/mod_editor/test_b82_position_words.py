"""One list of position words for all menus (tools/menu_look/positions.h): no page writes its own, and nobody uses a word of 2004."""
from __future__ import annotations

import os
import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "tools/menu_look/positions.h"
AREAS = ("menu_look", "main_menu", "mynfl_pages", "rest_pages", "roster_table", "player_card", "create_pages", "profile_pages", "gamecast_live",
         "moments_look", "league_ticker", "loading_show", "pause_look", "last_play_look", "play_call_look")
OLD = re.compile(r"\b(LDE|RDE|ROLB|LOLB|RILB|LILB|ILB|OLB|HBS?|LWR|RWR|HALF ?BACKS?|DEF(ENSIVE)? ENDS?|(IN|OUT)SIDE LINE ?BACKERS?|LINE BACKERS?)\b", re.I)
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def literals(path):
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    return LITERAL.findall(text)


def table(name):
    body = re.search(rf"#define {name}\s+\{{(.*?)\}}", LIST.read_text(encoding="utf-8"), re.S).group(1)
    return re.findall(r'u"([^"]*)"', body)


class Words(unittest.TestCase):
    def sources(self):
        for area in AREAS:
            for path in sorted((ROOT / "tools" / area).glob("*.[chsS]")):
                if path != LIST:
                    yield path

    def test_the_list_itself(self):
        short, long, many, few = (table(n) for n in ("POSITION_SHORT", "POSITION_LONG", "POSITION_MANY", "POSITION_FEW"))
        self.assertEqual([len(x) for x in (short, long, many, few)], [17] * 4)
        self.assertEqual((short[7], long[7], short[10:12], short[16], long[16]), ("RB", "RUNNING BACK", ["LB", "LB"], "EDGE", "EDGE RUSHER"))
        for word in short + long + many + few:
            self.assertIsNone(OLD.search(word), word)

    def test_no_word_of_2004_in_any_page(self):
        found = [(p.relative_to(ROOT).as_posix(), s) for p in self.sources() for s in literals(p) if OLD.search(s)]
        self.assertEqual(found, [])

    def test_no_second_list(self):
        """three or more position words side by side in one file are a list of their own"""
        words = set(table("POSITION_LONG")) | set(table("POSITION_MANY")) | {"QB", "WR", "CB", "TE", "EDGE", "DT"}
        # groups of a team's drills and of a coach's grades, not positions of a player; fantasy line-up places
        groups = {"tools/mynfl_pages/week.c", "tools/rest_pages/lineup.c", "tools/profile_pages/profile.c"}
        for path in self.sources():
            name = path.relative_to(ROOT).as_posix()
            if name not in groups:
                self.assertLess(len({s.upper() for s in literals(path)} & words), 3, name)

    @unittest.skipUnless(os.environ.get("NFL2K5_COMMON_XBE"), "NFL2K5_COMMON_XBE: the executable of a finished disc with every area")
    def test_the_depth_chart_of_the_disc(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(Path(os.environ["NFL2K5_COMMON_XBE"]).read_bytes())
        base = struct.unpack("<I", image.read(0x242C13, 4))[0]
        word = lambda at, n: image.read(at, 2 * n).decode("utf-16le").split("\0")[0]
        rows = [(word(base + 0x48 * i, 5), word(base + 0x48 * i + 10, 27)) for i in range(4 * 11)]
        self.assertEqual([r for r in rows if OLD.search(r[0]) or OLD.search(r[1])], [])
        self.assertTrue({"SAM", "MIKE", "WILL", "NT", "EDGE", "X", "Z"} <= {r[0] for r in rows})


if __name__ == "__main__":
    unittest.main()
