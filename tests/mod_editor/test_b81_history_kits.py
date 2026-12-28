"""b81 history kits (owner's livestream notes): the 2006 Chargers, 2023 49ers and 2008 Cardinals wear their own season.

Unit tests run anywhere. EXPERIMENTAL / UNWITNESSED: offline evidence only.
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from mod_editor.core import nfl2k5_classic_teams as ct  # noqa: E402
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_moment_kits as mk  # noqa: E402
from mod_editor.core import nfl2k5_music_archive as archive  # noqa: E402

RETAIL_TEAMS = {"steelers_2005": 6, "chargers_2006": 12, "lions_2008": 10, "packers_2010": 7, "packers_2011": 7,
                "patriots_2018": 12}


class _Context:
    def __init__(self, *_a, **_k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _inputs_on(kits, spares):
    """classic_teams._inputs on a copy that holds the kit files ``kits``; plan_spares answers ``spares``."""
    data = ct.Data.load()

    class Target(_Context):
        def get(self, name=None, *, identity=None):
            return b""

        def has(self, name):
            return name in kits

    codes = {data.teams[k]["asset_code"] for k in data.teams}
    # the first index past the retail uniform table of the franchises these teams use
    first_free = {"22": 6, "24": 12, "09": 10, "10": 7, "16": 12, "14": 11}
    plan = dict(spares=spares, styles={c: first_free.get(c, 15) for c in codes}, taken={})
    with mock.patch.object(archive, "Disc", _Context), mock.patch.object(hs, "Source", _Context), \
            mock.patch.object(hs, "Target", Target), mock.patch.object(hs, "plan_spares", return_value=plan):
        _main, _templates, found, has_kit, _present = ct._inputs("disc", "source", data)
    return data, found, has_kit


class ClassicRetailKitTests(unittest.TestCase):
    def kits(self):
        data = ct.Data.load()
        return {f"{data.teams[k]['asset_code']}{side}{style}.iff" for k, style in RETAIL_TEAMS.items() for side in "ha"}

    def test_the_installed_2004_kit_is_found_after_the_historic_styles_step(self):
        """Once that step has run no team is left on style 0 and plan_spares names no franchise: the 2006 Chargers and
        five more teams then opened in the 2026 kit."""
        data, spares, has_kit = _inputs_on(self.kits(), {})
        for key, style in RETAIL_TEAMS.items():
            with self.subTest(team=key):
                self.assertEqual(data.presentation[key]["kit"], "retail")
                self.assertEqual(ct.resolve_kit("retail", data.teams[key]["asset_code"], spares, has_kit),
                                 (style, "retail spare"))

    def test_without_the_kit_files_the_current_kit_stays(self):
        data, spares, has_kit = _inputs_on(set(), {})
        self.assertEqual(spares, {})
        self.assertEqual(ct.resolve_kit("retail", "24", spares, has_kit), (0, "modern (no spare)"))

    def test_the_2015_panthers_keep_the_panther_head_of_their_time(self):
        """The 2004 kit has the head the club dropped before 2012, so this team does not take the 2004 kit."""
        self.assertEqual(ct.Data.load().presentation["panthers_2015"]["kit"], "modern")


class ChargersFileTests(unittest.TestCase):
    def file(self, **kwargs):
        raw = bytearray(0x400)
        for index in range(1, 12):
            struct.pack_into("<HH", raw, 0x15A + 4 * (index - 1), 2003, index)
        with mock.patch.object(ct, "_team_offset", return_value=0), mock.patch.object(ct, "_stadium_offset", return_value=0x300):
            out = ct.finish_file(bytes(raw), {"season": 2006}, identity=1, stadium_id=2, style=12, **kwargs)
        return out[0x192], [struct.unpack_from("<HH", out, 0x15A + 4 * k) for k in range(14)]

    def test_the_2026_alternates_are_not_offered(self):
        hide = ct.Data.load().presentation["chargers_2006"]["hide_styles"]
        style, pairs = self.file(hide=hide)
        self.assertEqual((style, pairs[11]), (12, (2006, 2006)))
        self.assertEqual([k + 1 for k, pair in enumerate(pairs) if pair != (0, 0)], [1, 2, 3, 4, 5, 6, 7, 8, 12])

    def test_other_teams_keep_their_list(self):
        self.assertEqual([k + 1 for k, pair in enumerate(self.file()[1]) if pair != (0, 0)], [*range(1, 13)])

    def test_a_hidden_style_is_checked(self):
        for bad in ([0], [15], ["9"], 9):
            data = ct.Data.load()
            data.presentation["chargers_2006"]["hide_styles"] = bad
            with self.subTest(hide=bad), self.assertRaisesRegex(ct.ClassicTeamsError, "hide_styles"):
                data.validate()


NINERS = "h-25-2023-49ers-9.iff"


def _team_file(code, style, pairs):
    """A minimal one-team ROST: only what the style readers look at."""
    body = bytearray(0x400)
    struct.pack_into("<I", body, 0x40 + 0x18, 1)
    struct.pack_into("<i", body, 0x40 + 0x1C, 0x100 - (0x40 + 0x1C) + 1)
    struct.pack_into("<i", body, 0x100 + 0x10C, 0x380 - (0x100 + 0x10C) + 1)
    body[0x380:0x386] = code.encode("utf-16le") + b"\0\0"
    for index, pair in pairs.items():
        struct.pack_into("<HH", body, 0x100 + hs.TABLE + 4 * (index - 1), *pair)
    body[0x100 + hs.STYLE] = style
    return bytes(32) + bytes(body)


class NinersTests(unittest.TestCase):
    """The 2023 49ers opened in the 2004 kit and offered the black 2026 alternate. Their season's kit is style 0."""

    def test_the_historic_styles_step_leaves_them_in_style_0(self):
        raw = _team_file("25", 0, {7: (2026, 1)})
        self.assertEqual(hs.historic_style(raw), ("25", 0))
        other = "h-25-2019-49ers-9.iff"
        with mock.patch.object(hs, "MODERN_FILES", frozenset({NINERS})):
            self.assertEqual(hs.census({NINERS: raw, other: raw}, []), {"25": [other + " style 0"]})
        kept, moved = hs.with_spare(raw, 8, modern=True), hs.with_spare(raw, 8)
        self.assertEqual((hs.historic_style(kept), hs.historic_style(moved)), (("25", 0), ("25", 8)))
        for new in (kept, moved):                      # both list the 2004 kit
            self.assertEqual(mk._team_file_pairs(new)[2][7], (2004, 2004))
        self.assertIn(NINERS, hs.MODERN_FILES)

    def test_the_2026_alternate_is_not_offered(self):
        hidden = mk.hidden_styles(mk.document())
        self.assertEqual(hidden[NINERS], (7,))
        raw = _team_file("25", 0, {1: (1996, 1997), 7: (2026, 1), 8: (2004, 2004)})
        new = mk.file_edit(raw, {}, None, NINERS, hidden[NINERS])
        self.assertEqual({i + 1 for i, pair in enumerate(mk._team_file_pairs(new)[2]) if pair != (0, 0)}, {1, 8})
        self.assertEqual(hs.historic_style(new), ("25", 0))
        self.assertEqual(mk.file_edit(new, {}, None, NINERS, hidden[NINERS]), new)

    def test_a_file_never_hides_the_uniform_it_opens_in(self):
        raw = _team_file("25", 7, {7: (2026, 1)})
        self.assertEqual(mk.file_edit(raw, {}, None, NINERS, (7,)), raw)
        doc = mk.document()
        doc["hidden_styles"] = [{"file": doc["classic_defaults"][0]["file"], "styles": [doc["classic_defaults"][0]["style"]],
                                 "why": "x"}]
        with self.assertRaisesRegex(ValueError, "hidden style"):
            mk.validate_document(doc)


CARDS = "h-00-2008-cardinals-9.iff"


class CardinalsTests(unittest.TestCase):
    """The 2008 Cardinals (Super Bowl XLIII) wore the 2004 kit. Their kit of 2005-2022 is a new one in slot 10."""

    @classmethod
    def setUpClass(cls):
        cls.doc = mk.document()
        cls.kit = next(kit for kit in cls.doc["kits"] if kit["id"] == "HK1-ARZ")

    def test_the_new_slot_and_who_wears_it(self):
        self.assertEqual((self.kit["code"], self.kit["style"], self.kit["label"]), ("00", 10, [2005, 2022]))
        row = [s for s in self.doc["selections"] if (s["row"], s["side"]) == (28, "home")]
        self.assertEqual([(s["file"], s["style"], s["kit"]) for s in row], [(CARDS, 10, "HK1-ARZ")])
        self.assertEqual([c["style"] for c in self.doc["classic_defaults"] if c["file"] == CARDS], [10])
        self.assertEqual(mk.hidden_styles(self.doc)[CARDS], (6, 7))
        self.assertEqual(mk.added_pairs()[CARDS], {10: (2005, 2022)})

    def test_it_is_built_from_the_2004_kit_only(self):
        """Today's kit (00H0, 00A0) changes from build to build; the 2004 kit in slot 9 does not."""
        self.assertEqual(set(mk.donors(dict(self.doc, kits=[self.kit], selections=[]))), {"00H9", "00A9"})

    def test_the_menu_cards_are_its_own(self):
        from mod_editor.core import nfl2k5_classic_art as art
        cards = art.card_art(self.kit)
        self.assertEqual(set(cards), set(mk.card_sources(self.kit)))
        for _key, name in cards.values():
            self.assertTrue((art.CARDS / name).is_file(), name)

    def test_the_official_red_and_no_patch(self):
        """White numbers at home, red on the road, black edge on both; the red worn since 2005 everywhere."""
        for side, fill in (("H", "#FFFFFF"), ("A", "#A0233F")):
            rows = {row["chunk"]: row for row in self.kit["sides"][side]["art"] if "ops" in row}
            for chunk in range(13, 23):
                self.assertEqual(rows[chunk]["ops"][-1]["color"], fill)
                self.assertEqual({op["color"] for op in rows[chunk]["ops"][:-1]}, {"#111111"})
            for chunk in range(33, 43):
                self.assertEqual(rows[chunk]["ops"][-1]["color"], "#FFFFFF")


# {team file: the (row, side) of its Anniversary moments}: the seasons whose photos are closest to today's kit, style 0
TODAY = {
    "h-03-2021-bills-9.iff": {(47, "away")}, "h-03-2022-bills-9.iff": {(31, "home")},
    "h-07-2014-cowboys-9.iff": {(41, "away")}, "h-10-2014-packers-9.iff": {(41, "home")},
    "h-10-2015-packers-9.iff": {(43, "away")}, "h-11-2009-colts-9.iff": {(35, "home")},
    "h-11-2022-colts-9.iff": {(49, "away")}, "h-13-2019-chiefs-9.iff": {(46, "home")},
    "h-13-2021-chiefs-9.iff": {(47, "home")}, "h-13-2023-chiefs-9.iff": {(50, "home")},
    "h-15-2017-vikings-9.iff": {(44, "home")}, "h-15-2022-vikings-9.iff": {(31, "away"), (49, "home")},
    "h-17-2010-saints-9.iff": {(37, "away")}, "h-17-2017-saints-9.iff": {(44, "away")},
    "h-25-2011-49ers-9.iff": {(38, "home")}, "h-25-2012-49ers-9.iff": {(40, "home")},
    "h-25-2019-49ers-9.iff": {(46, "away")}, "h-25-2023-49ers-9.iff": {(50, "away")},
    "h-26-2014-seahawks-9.iff": {(42, "home")}}
# the style the 1990s or older template of these files opens in; the others' templates open in style 0
TEMPLATE = {"03": 2, "07": 2, "11": 5, "13": 2, "17": 2, "26": 1}


class SeasonKitTests(unittest.TestCase):
    """Eighteen more moment teams opened in the 2004 kit or an older one in Quick Game while their moment showed
    today's kit. Both show today's kit now, and no moment team offers a 2026 alternate its season never had."""

    @classmethod
    def setUpClass(cls):
        cls.doc = mk.document()
        cls.defaults = {c["file"]: c for c in cls.doc["classic_defaults"]}
        cls.hidden = mk.hidden_styles(cls.doc)

    def test_the_list_is_the_one_the_photos_confirmed(self):
        today = {name for name, row in self.defaults.items() if row["style"] == 0}
        pairs = {"h-06-2025-bengals-9.iff", "h-22-2025-steelers-9.iff"}      # their moment keeps another kit: OwnCardTests
        self.assertEqual(hs.MODERN_FILES, set(TODAY) | pairs)
        self.assertEqual(mk.opens_today(self.doc), today)
        self.assertLessEqual(today, hs.MODERN_FILES)                         # nobody opens in style 0 without being named
        self.assertEqual({name for name in hs.MODERN_FILES - today if name[2:4] in TEMPLATE}, set())     # and the other way
        self.assertEqual(today - pairs, {name for name in TODAY if name[2:4] in TEMPLATE})
        self.assertLessEqual(pairs, today)
        for name in today - pairs:
            self.assertEqual(self.defaults[name]["before"], TEMPLATE[name[2:4]], name)

    def test_the_historic_styles_alone_know_every_file_the_data_opens_in_style_0(self):
        """12/24: the check after the intro video refused every recommended 128 MB disc, because the 2025 Bengals and
        Steelers opened in style 0 without being in its list. A fresh process that loads only the historic styles."""
        code = ("import json\n"
                "from mod_editor.core import nfl2k5_historic_styles as hs\n"
                "raw = bytes.fromhex(input())\n"
                "names = json.loads(input())\n"
                "print(json.dumps([sorted(hs.census({n: raw for n in names}, [])), sorted(hs.MODERN_FILES)]))\n")
        raw = _team_file("06", 0, {7: (2004, 2004)})
        names = sorted(name for name, row in self.defaults.items() if row["style"] == 0)
        run = subprocess.run([sys.executable, "-B", "-c", code], input=raw.hex() + "\n" + json.dumps(names) + "\n",
                             capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)}, check=True)
        users, listed = json.loads(run.stdout)
        self.assertEqual(users, [])
        self.assertEqual(set(listed), set(hs.MODERN_FILES))

    def test_every_one_opens_in_style_0_after_both_steps(self):
        spares = {"10": 7, "15": 7, "25": 8}
        for name in TODAY:
            code = name[2:4]
            raw = _team_file(code, TEMPLATE.get(code, 0), {2: (1993, 1994), **{i: (2026, 1) for i in self.hidden.get(name, ())}})
            if code in spares:
                raw = hs.with_spare(raw, spares[code], modern=name in hs.MODERN_FILES)
            style = self.defaults[name]["style"] if name in self.defaults else None
            new = mk.file_edit(raw, {}, style, name, self.hidden.get(name, ()))
            with self.subTest(file=name):
                self.assertEqual(hs.historic_style(new), (code, 0))
                left = {i + 1 for i, pair in enumerate(mk._team_file_pairs(new)[2]) if pair != (0, 0)}
                self.assertEqual(left, {2} | ({spares[code]} if code in spares else set()))
                self.assertEqual(mk.file_edit(new, {}, style, name, self.hidden.get(name, ())), new)

    def test_no_selection_moves_their_moment_off_todays_kit(self):
        moved = {(s["row"], s["side"]) for s in self.doc["selections"]}
        for name, rows in TODAY.items():
            self.assertFalse(rows & moved, name)
        self.assertFalse({s["file"] for s in self.doc["selections"]} & set(TODAY))

    def test_style_0_needs_no_year_pair_but_others_do(self):
        raw = _team_file("17", 2, {2: (1999, 2000)})
        self.assertEqual(hs.historic_style(mk.file_edit(raw, {}, 0)), ("17", 0))
        self.assertTrue(mk._has_pair(raw, {}, 0))
        self.assertFalse(mk._has_pair(raw, {}, 14))            # the last pair of the table is empty
        with self.assertRaisesRegex(ValueError, "no year pair"):
            mk.file_edit(raw, {}, 6)

    def test_hidden_alternates_are_never_worn_or_opened(self):
        """validate_document refuses it; here for every file."""
        for name, styles in self.hidden.items():
            worn = {s["style"] for s in self.doc["selections"] if s["file"] == name}
            self.assertFalse((worn | {self.defaults.get(name, {"style": 0})["style"]}) & set(styles), name)

    def test_the_uniforms_of_a_season_stay_offered(self):
        """Close to a uniform of that season, so not taken away: the all-white Saints kit with gold numbers (2017),
        the red Bills kit, the orange Bengals kit, the Rams' yellow and white kits (2021)."""
        for name, style in (("h-17-2017-saints-9.iff", 1), ("h-03-2021-bills-9.iff", 3), ("h-03-2022-bills-9.iff", 3),
                            ("h-23-2021-rams-9.iff", 10), ("h-23-2021-rams-9.iff", 11)):
            self.assertNotIn(style, self.hidden[name], name)
        self.assertNotIn("h-06-2021-bengals-9.iff", self.hidden)
        self.assertNotIn("h-22-2025-steelers-9.iff", self.hidden)

    def test_classic_teams_do_not_offer_them_either(self):
        shown = ct.Data.load().presentation
        for key, styles in (("packers_2010", [5, 6]), ("eagles_2017", [4, 12, 13]), ("colts_2006", [3, 4]),
                            ("patriots_2018", [4, 9]), ("ravens_2019", [3])):
            self.assertEqual(shown[key]["hide_styles"], styles, key)
        for key, team in shown.items():
            kit = team["kit"]
            self.assertNotIn(kit.get("prefer") if isinstance(kit, dict) else kit, team.get("hide_styles", []), key)


class OwnCardTests(unittest.TestCase):
    """Seven kits showed the menu cards of the kit they are built from. The cards show the uniform on the field now."""

    CARDS = {"K1": "unif_a", "K7": "unif_h", "K8": "unif_h", "RK1-CIN": "unif_h", "RK1-LAR": "unif_h unif_a",
             "CT1-TEN": "helm_h helm_a unif_h unif_a mini_h mini_a",
             "CT1-CLE": "helm_h helm_a unif_h unif_a mini_h mini_a"}

    def test_every_card_is_there_and_replaces_a_copied_one(self):
        from mod_editor.core import nfl2k5_classic_art as art
        kits = {kit["id"]: kit for kit in mk.document()["kits"]}
        for name, keys in self.CARDS.items():
            cards = art.card_art(kits[name])
            self.assertEqual({key for key, _file in cards.values()}, set(keys.split()), name)
            self.assertLessEqual(set(cards), set(mk.card_sources(kits[name])), name)
            for _key, file in cards.values():
                self.assertTrue((art.CARDS / file).is_file(), file)

    def test_the_browns_of_2015_to_2019_wear_a_brown_face_mask(self):
        kit = next(kit for kit in mk.document()["kits"] if kit["id"] == "CT1-CLE")
        for side in "HA":
            self.assertEqual(kit["sides"][side]["unif_colours"][0], "#2F1C0A")

    def test_the_broncos_of_2012_and_2015_wear_the_navy_panel_on_their_pants(self):
        """Photos of 1/24/2016: the orange home jersey goes with the same white pants as the road jersey."""
        home = next(kit for kit in mk.document()["kits"] if kit["id"] == "K8")["sides"]["H"]
        self.assertEqual((home["chunks"]["2"], home["chunks"]["47"]), ("08A7", "08A7"))
        self.assertEqual(home["atlas"]["overlays"], [{"donor": "08A7", "boxes": ["pants"]}])

    def test_five_more_teams_have_a_home_and_a_road_uniform(self):
        """Their moment's style is the same uniform at home and on the road; Quick Game opens the season's pair."""
        styles = {c["file"]: c["style"] for c in mk.document()["classic_defaults"]}
        for name, style in (("h-06-2025-bengals", 0), ("h-16-2017-patriots", 12), ("h-21-2010-eagles", 9),
                            ("h-21-2017-eagles", 9), ("h-22-2025-steelers", 0)):
            self.assertEqual(styles[name + "-9.iff"], style, name)
        self.assertEqual(ct.Data.load().presentation["eagles_2017"]["kit"], {"prefer": 9, "fallback": "modern"})


OILERS = "h-28-1979-oilers-2.iff"


class _Copy:
    """The build copy: team files by name, the main roster, and one card per style (its text stands for the picture)."""

    def __init__(self, files, main, cards):
        self.files, self.main, self.cards = dict(files), main, cards

    def has(self, name):
        return name in self.files

    def get(self, name=None, identity=None):
        if name is not None:
            return self.files[name]
        return {hs.ROSTER_OUTER_ID: self.main, hs.SITU_OUTER_ID: b""}.get(identity, self.cards)


class QuickGameCopyTests(unittest.TestCase):
    """With the season rosters on, Quick Game opens HTS- copies made before the kits step. They kept the old uniform and
    the 2026 alternates, while the team file itself was corrected."""

    PAIRS = {1: (1989, 1990), 2: (1974, 1975), 7: (2004, 1), 9: (2004, 2004)}

    def setUp(self):
        self.doc = dict(kits=[], selections=[], classic_defaults=[{"file": OILERS, "style": 2, "before": 1, "why": "x"}],
                        hidden_styles=[{"file": OILERS, "styles": [7], "why": "x"}])
        self.file = _team_file("28", 1, self.PAIRS)
        self.main = _team_file("28", 0, {1: (1989, 1990), 7: (2026, 1)})
        for patch in (mock.patch.object(mk, "compose", return_value={}),
                      mock.patch.object(mk, "_situ_fields", return_value={}),
                      mock.patch.object(hs, "member_slot", side_effect=lambda record, _cdf, name: record[name]),
                      mock.patch.object(mk, "pins", return_value={"original_cards": {"28_7": mk.sha(b"2004")}})):
            patch.start()
            self.addCleanup(patch.stop)

    def run_step(self, files, main=None, card=b"2026"):
        copy = _Copy(files, main or self.main, {"unif_h28_7": card})
        return mk.expected(self.doc, mk.read_inputs(copy, self.doc))[2]

    @staticmethod
    def shows(raw):
        return hs.historic_style(raw)[1], {i + 1 for i, pair in enumerate(mk._team_file_pairs(raw)[2]) if pair != (0, 0)}

    def test_the_copy_gets_what_the_team_file_gets(self):
        copy = "HTS-" + OILERS
        new = self.run_step({OILERS: self.file, copy: _team_file("28", 2, self.PAIRS)})
        self.assertEqual({name: self.shows(raw) for name, raw in new.items()},
                         {OILERS: (2, {1, 2, 9}), copy: (2, {1, 2, 9})})
        self.assertEqual(self.run_step(new), new)              # a second run over the finished files

    def test_a_new_kits_label_reaches_the_copy_too(self):
        copy = "HTS-" + OILERS
        self.doc["classic_defaults"][0]["style"] = 10
        with mock.patch.object(mk, "wanted_labels", return_value={OILERS: {10: (1979, 1979)}}):
            new = self.run_step({OILERS: self.file, copy: self.file})
            self.assertEqual(self.run_step(new), new)
        self.assertEqual({self.shows(raw)[0] for raw in new.values()}, {10})
        self.assertEqual(mk._team_file_pairs(new[copy])[2][9], (1979, 1979))

    def test_without_the_season_rosters_there_is_no_copy(self):
        self.assertEqual(set(self.run_step({OILERS: self.file})), {OILERS})

    def test_the_original_uniform_stays_in_the_list(self):
        """A build without the SOFTDRINK art, or without its roster, still shows the original kit in that slot."""
        for kwargs in (dict(card=b"2004"), dict(main=_team_file("28", 0, {7: (2004, 1)}))):
            with self.subTest(**kwargs):
                self.assertEqual(self.shows(self.run_step({OILERS: self.file}, **kwargs)[OILERS]), (2, {1, 2, 7, 9}))

    def test_every_hidden_slot_has_its_original_card_pinned(self):
        mock.patch.stopall()
        # not Washington's (b82): those go because they show the Commanders mark, whatever their card
        slots = {f"{row['file'][2:4]}_{style}" for row in mk.document()["hidden_styles"] if "only_club" not in row
                 for style in row["styles"]}
        self.assertEqual(set(mk.pins()["original_cards"]), slots)


class OriginalTeamTests(unittest.TestCase):
    """The original 1956-2004 teams: the kit of the file's own season, not that of a moment of another season."""

    def test_the_season_kits_the_photos_confirmed(self):
        styles = {c["file"]: c["style"] for c in mk.document()["classic_defaults"]}
        for name, style in (("h-30-1986-browns-1", 5), ("h-13-1969-chiefs-4", 3), ("h-11-1970-colts-5", 5),
                            ("h-07-1971-cowboys-4", 5), ("h-07-1977-cowboys-3", 10), ("h-28-1979-oilers-2", 2),
                            ("h-10-1996-packers-2", 2), ("h-20-1976-raiders-0", 1), ("h-20-1983-raiders-0", 1),
                            ("h-29-1982-redskins-2", 10), ("h-17-1991-saints-4", 4)):
            self.assertEqual(styles[name + ".iff"], style, name)

    def test_uniforms_close_to_the_season_stay_offered(self):
        """The red Patriots kit (1985), the kelly green Eagles kit (1960, 1980), the creamsicle Buccaneers kit (1979), the
        navy Broncos kit (1998), the powder Chargers kit (1963, 1980), the red Falcons helmet (1980), the Giants' block letters
        (1986, 1990). Washington's list is short since b82: styles 1 to 9 show the Commanders mark (test_b82_commanders_marks)."""
        hidden = mk.hidden_styles(mk.document())
        for name, style in (("h-16-1985-patriots-5", 4), ("h-21-1980-eagles-5", 4), ("h-27-1979-buccaneers-3", 2),
                            ("h-08-1998-broncos-0", 6), ("h-24-1980-chargers-4", 10),
                            ("h-24-1963-chargers-8", 10), ("h-21-1960-eagles-8", 4)):
            self.assertNotIn(style, hidden[name + ".iff"], name)
        for name in ("h-01-1980-falcons-6", "h-18-1986-giants-2", "h-18-1990-giants-2", "h-20-1967-raiders-1"):
            self.assertNotIn(name + ".iff", hidden)
        self.assertEqual({row["file"] for row in mk.document()["hidden_styles"] if "only_club" in row},
                         {f"h-29-{year}-redskins-2.iff" for year in (1982, 1987, 1991)})


if __name__ == "__main__":
    unittest.main()
