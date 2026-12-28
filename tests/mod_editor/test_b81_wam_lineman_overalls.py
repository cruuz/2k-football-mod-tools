"""b81: the1wam's own overall lists (12/22) against the game's overall routine with his weight rule installed.

The ratings are the ones of his sheet (tools/b81/b81_wam_linemen_20261222.json, as the roster carries them), the weights
and overalls below are from the same sheet and his three lists (Orlando Brown Jr. with his corrected 78). The overall is
computed by the executable itself under Unicorn, the lineman wrapper installed: PROVED OFFLINE, not seen in game."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[2]
for entry in (REPO, REPO / "tools", REPO / "tools" / "ratings_v2"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import nfl2k5_lineman_rating as lineman  # noqa: E402
from mod_editor.core import nfl2k5_my_career_prospects as prospects  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION",
                          "/media/user/Storage/for codex 1.0/extracted")) / "ESPN NFL 2K5 (USA)" / "default.xbe"
SHEET = REPO / "tools" / "b81" / "b81_wam_linemen_20261222.json"
# name: (weight in his sheet, overall in his lists)
LISTS = {
    "T": {
        "Penei Sewell": (335, 100), "Trent Williams": (320, 100), "Tristan Wirfs": (320, 100),
        "Lane Johnson": (325, 99), "Laremy Tunsil": (313, 97), "Garett Bolles": (300, 96),
        "Jordan Mailata": (365, 95), "Rashawn Slater": (315, 95), "Dion Dawkins": (320, 95),
        "Darnell Wright": (325, 94), "Andrew Thomas": (315, 93), "Bernhard Raimann": (303, 92),
        "Zach Bako-Bewele": (304, 92), "Brian O'Neill": (310, 91), "Kolton Miller": (326, 92), "Joe Alt": (322, 91),
        "Charles Cross": (317, 87), "Christian Darrisaw": (315, 90), "Alaric Jackson": (338, 86),
        "Jake Matthews": (310, 88), "Spencer Brown": (311, 86), "Taylor Moton": (316, 87),
        "Mike McGlinchey": (315, 84), "Luke Goedeke": (312, 85), "Ronnie Stanley": (310, 85),
        "Morgan Moses": (320, 84), "Colton McKivitz": (301, 82), "Warren McClendon Jr.": (316, 77),
        "Roger Rosengarten": (310, 78), "Abraham Lucas": (322, 80), "Jermaine Eluemunor": (338, 80),
        "Orlando Brown Jr.": (350, 78), "Paris Johnson Jr.": (325, 89), "Ikem Ekwonu": (335, 83),
        "Anton Harrison": (315, 78),
    },
    "G": {
        "Quinn Meinerz": (320, 100), "Quenton Nelson": (330, 100), "Joe Thuney": (301, 99),
        "Chris Lindstrom": (310, 99), "Tyler Smith": (328, 96), "Trey Smith": (321, 94),
        "Landon Dickerson": (332, 91), "Kevin Dotson": (328, 93), "Sam Cosmi": (309, 91), "Mike Onwenu": (350, 90),
        "Damien Lewis": (335, 89), "Peter Skoronski": (330, 87), "Dominick Puni": (313, 85),
        "Isaac Seumalo": (310, 86), "Joe Tippmann": (313, 83), "Ezra Cleveland": (312, 82), "John Simpson": (330, 81),
        "Kevin Zeitler": (314, 90), "Robert Hunt": (335, 89), "Alijah Vera-Tucker": (308, 84),
        "Matthew Bergeron": (315, 85), "Steve Avila": (332, 85),
    },
    "C": {
        "Creed Humphrey": (302, 100), "Tyler Linderbaum": (305, 97), "Aaron Brewer": (290, 95),
        "Erik McCoy": (303, 93), "Zach Frazier": (310, 91), "Cam Jurgens": (303, 89), "Connor McGovern": (318, 90),
        "Hjalte Froholdt": (310, 88), "Tanor Bortolini": (303, 87), "Elgton Jenkins": (310, 86),
        "Coleman Shelton": (292, 85), "Luke Wattenburg": (300, 85), "Jake Brendel": (299, 84),
        "Ted Karras": (310, 83), "Ryan Neuzil": (305, 82), "Cooper Beebe": (320, 80), "Garrett Bradbury": (305, 81),
        "Cade Mays": (325, 78), "Graham Barton": (314, 77), "Jalen Sundell": (301, 75),
    },
}
# Where the game's routine lands one point beside his list (ours minus his), by its own rounding or, for Lindstrom, a run
# blocking of 100 the roster stores as 99.
DIFFERENCES = {"Charles Cross": 1, "Cam Jurgens": 1, "Chris Lindstrom": -1}


def linemen():
    for row in json.loads(SHEET.read_text(encoding="utf-8")):
        name = f"{row['first']} {row['last']}"
        weight, overall = LISTS[row["position"]][name]
        record = bytearray(0x54)
        record[lineman.WEIGHT_FIELD] = weight - lineman.WEIGHT_BIAS
        record[0x2B] = 76
        record[lineman.POSITION_FIELD] = rr.POSITIONS.index(row["position"])
        for key, value in row["ratings"].items():
            record[rr.RATING_OFFSETS[key]] = min(99, value)
        yield name, row["position"], bytes(record), overall


class ListTests(unittest.TestCase):
    def test_the_editors_model_shows_his_overalls(self) -> None:
        got = {name: prospects.native_overall(rr.PlayerRecord.decode(record), lineman=True) - overall
               for name, _position, record, overall in linemen()}
        self.assertEqual(len(got), 77)
        self.assertEqual({name: d for name, d in got.items() if d}, DIFFERENCES)

    def test_only_the_men_he_rates_100_reach_100(self) -> None:
        at_100 = {name for name, _position, record, _overall in linemen()
                  if prospects.native_overall(rr.PlayerRecord.decode(record), lineman=True) >= 100}
        self.assertEqual(at_100, {name for rows in LISTS.values() for name, (_w, overall) in rows.items()
                                  if overall == 100})


class EditorTests(unittest.TestCase):
    def test_the_grid_tooltip_gives_the_games_overall_with_and_without_the_rule(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PyQt5.QtCore import Qt
            from mod_editor.gui import roster_editor_panel_qt as panel
        except ImportError as exc:                          # pragma: no cover - environment probe
            raise unittest.SkipTest("PyQt5 is required") from exc
        record = rr.PlayerRecord.decode(next(r for name, _p, r, _o in linemen() if name == "Orlando Brown Jr."))
        note = panel._OverallItem("70", record).data(Qt.ToolTipRole)
        self.assertEqual(note, f"In-game overall: 78 with the lineman rating adjustment, "
                               f"{prospects.native_overall(record)} without it")
        record.values["position"] = rr.POSITIONS.index("QB")
        self.assertEqual(panel.game_overall_note(record), f"In-game overall: {prospects.native_overall(record)}")


@unittest.skipUnless(XBE.is_file(), "the private USA default.xbe is not on this machine")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import unicorn  # noqa: F401
        except ImportError as exc:                          # pragma: no cover - environment probe
            raise unittest.SkipTest("unicorn is required") from exc
        from ovr import OvrEmu
        cls.game = OvrEmu(XBE)
        for _label, va, _before, after in lineman.sites():
            cls.game.mu.mem_write(va, after)

    def test_the_games_routine_shows_his_overalls(self) -> None:
        got = {}
        for name, _position, record, overall in linemen():
            got[name] = self.game.display(record) - overall
            self.assertEqual(bytes(self.game.mu.mem_read(self.game.REC, 0x54)), record, "the record must be put back")
            self.assertEqual(self.game.display(record),
                             prospects.native_overall(rr.PlayerRecord.decode(record), lineman=True), name)
        self.assertEqual(len(got), 77)
        self.assertEqual({name: d for name, d in got.items() if d}, DIFFERENCES)


if __name__ == "__main__":
    unittest.main()
