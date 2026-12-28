"""The Commanders show the W whatever uniform they wear; the classic Redskins keep their own logo (12/25).

The pregame board, the scorebar, halftime and SportsCenter read the logo out of the worn kit package. Without Keep
Washington Redskins the Commanders offer 0, 1993-1994 and the 2026 alternate, all with their own mark; 1993-1994 loses the
round patch and the word on the helmet's bumper. The older uniforms stay as they are for the classic teams of 1982, 1987
and 1991. With the option nothing of this happens. The disc tests read the original disc; the last class writes small files.
"""
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf  # noqa: E402
from mod_editor.core import nfl2k5_moment_kits as mk  # noqa: E402
from mod_editor.core import nfl2k5_team_sleeves as ts  # noqa: E402
from mod_editor.core import nfl2k5_uniform_art_2026 as art  # noqa: E402
from mod_editor.core import nfl2k5_washington_alt_logos as wa  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))
TEAMS = {1982: 10, 1987: 11, 1991: 11}


class Target:
    """The original disc with another nickname for Washington in the main roster."""

    def __init__(self, source, name=None):
        self.source, self.name = source, name

    def has(self, name):
        return self.source.has(name)

    def get(self, name=None, *, identity=None):
        data = self.source.get(name, identity=identity) if name is None else self.source.get(name)
        if identity == hs.ROSTER_OUTER_ID and self.name:
            body = bytearray(data)
            at = next(at for at, code in hs.team_records(data) if code == "29")
            text = 32 + hs.rel(data[32:], at + mk.NICKNAME)
            assert len(self.name) <= len(hs.utf16(data, text))
            raw = self.name.encode("utf-16le") + b"\0\0"
            body[text:text + len(raw)] = raw
            data = bytes(body)
        return data


def kit(doc):
    return [k["id"] for k in doc["kits"] if k["code"] == "29"]


class Data(unittest.TestCase):
    def test_the_classic_redskins_wear_an_index_the_commanders_mark_never_reaches(self):
        doc = mk.document()
        defaults = {c["file"]: c["style"] for c in doc["classic_defaults"]}
        for year, style in TEAMS.items():
            name = f"h-29-{year}-redskins-2.iff"
            self.assertEqual(defaults[name], style)
            self.assertEqual(mk.hidden_styles(doc)[name], wa.ALT_STYLES)          # 2 to 8 stay offered
        self.assertEqual(sorted((0, *wa.ALT_STYLES, *wa.OLD_STYLES)), list(range(10)))
        for s in doc["selections"]:
            if s["file"].startswith("h-29-"):
                self.assertNotIn(s["style"], wa.ALT_STYLES)
        self.assertEqual({k["style"] for k in doc["kits"] if k["code"] == "29"}, {10, 11})

    def test_the_new_index_is_painted_like_the_uniform_it_copies(self):
        doc = art.document()
        for new, old in (("29H11", "29H2"), ("29A11", "29A2")):
            for part in ("kits", "sheets", "widths"):
                self.assertEqual(doc[part][new], doc[part][old])
            self.assertEqual((art.ART / f"{new}.png").read_bytes(), (art.ART / f"{old}.png").read_bytes())
            self.assertIn(new, art.HISTORIC_SPARES & art.COMMANDERS_SPARES)

    def test_the_new_index_gets_the_sleeves_of_the_uniform_it_copies(self):
        kits = {k["style"]: k for k in mk.document()["kits"] if k["code"] == "29"}
        self.assertEqual(ts.TWINS, {f"29{side}11": kits[11]["donors"][side] for side in "HA"} if "donors" in kits[11]
                         else {"29H11": "29H2", "29A11": "29A2"})
        by_id, groups = ts.load_targets()
        selectors = ts._package_selectors(by_id)
        for kit, twin in ts.TWINS.items():
            self.assertNotIn(kit, selectors)                  # the ordinary pass never writes it
            self.assertIn((selectors[twin], ts.CHUNK), groups)

    def test_a_kit_that_is_left_out_leaves_the_team_its_list(self):
        doc = mk.without_kits(mk.document(), {"K3B": "test"})
        self.assertFalse([c for c in doc["classic_defaults"] if c.get("kit") == "K3B"])
        self.assertFalse([h for h in doc["hidden_styles"] if h["file"].startswith("h-29-")])


@unittest.skipUnless(RETAIL.is_file(), "the original disc is absent")
class Disc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = hs.Source(RETAIL)

    @classmethod
    def tearDownClass(cls):
        cls.src.__exit__(None, None, None)

    def test_only_a_disc_with_the_commanders_gets_the_index(self):
        full = mk.document()
        self.assertEqual(kit(mk.fitted(full, Target(self.src))), ["K3"])          # the original: Redskins
        kept = mk.fitted(full, Target(self.src))
        row = next(s for s in kept["selections"] if (s["row"], s["side"]) == (6, "away"))
        self.assertEqual((row["style"], row["reuse"], "kit" in row), (2, "29H2", False))
        self.assertFalse([h for h in kept["hidden_styles"] if h["file"].startswith("h-29-")])
        mk.validate_document(kept)

    def test_with_the_commanders_the_team_files_open_in_their_own_index(self):
        # "Redskins" has 8 letters, "Commanders" does not fit in its place: the rule is read with a short stand-in
        doc = mk.document()
        for key in ("kits", "selections", "classic_defaults", "hidden_styles"):
            for row in doc[key]:
                if "only_club" in row:
                    row["only_club"] = "Command"
        fitted = mk.fitted(doc, Target(self.src, "Command"))
        self.assertEqual(kit(fitted), ["K3", "K3B"])
        labels, hidden = mk.added_pairs(), mk.hidden_styles(fitted)
        defaults = {c["file"]: c["style"] for c in fitted["classic_defaults"]}
        for year, style in TEAMS.items():
            name = f"h-29-{year}-redskins-2.iff"
            raw = self.src.get(name)
            new = mk.file_edit(raw, labels[name], defaults[name], name, hidden[name])
            _code, at, pairs = mk._team_file_pairs(new)
            self.assertEqual(new[at + hs.STYLE], style)
            self.assertEqual([i + 1 for i, p in enumerate(pairs) if p != (0, 0)],
                             [*wa.OLD_STYLES, *([10, 11] if year == 1982 else [11])])
            changed = {i for i in range(len(raw)) if raw[i] != new[i]}
            self.assertLessEqual(changed, {at + hs.STYLE, *range(at + hs.TABLE, at + hs.TABLE + 56)})

    def test_1993_carries_known_old_marks(self):
        for style in wa.ERA_STYLES:
            for side in "HA":
                raw = self.src.get(f"29{side}{style}.IFF")
                chunks = kf.parse_chunks(raw)
                for index in wa.KIT_CHUNKS:
                    span = raw[chunks[index].offset:chunks[index].end_offset]
                    self.assertIn(wa.sha(wa._picture(span).tobytes()), wa.ERA_ART, (side, style, index))

    def test_the_patch_leaves_the_sleeve_dry_and_muddy_and_nothing_else_changes(self):
        for name in wa.PATCH_KITS:
            raw = self.src.get(name + ".IFF")
            plan, kept = wa.patch_plan(name, raw)
            self.assertEqual((len(plan), kept), (3, []))
            new = bytearray(raw)
            for at, before, after, _label in plan:
                self.assertEqual((len(before), raw[at:at + len(before)]), (len(after), before))
                new[at:at + len(after)] = after
            self.assertEqual(wa.patch_plan(name, bytes(new)), ([], []))          # a second run knows its own work
            old_chunks, new_chunks = kf.parse_chunks(raw), kf.parse_chunks(bytes(new))
            self.assertEqual([(c.kind, c.offset, c.end_offset) for c in old_chunks],
                             [(c.kind, c.offset, c.end_offset) for c in new_chunks])
            for a, b in zip(old_chunks, new_chunks):
                if a.index not in (3, 46, 51):
                    self.assertEqual(raw[a.offset:a.end_offset], bytes(new[b.offset:b.end_offset]), a.index)
            for (index, texture), row in wa.PATCH.items():
                a, b = old_chunks[index], new_chunks[index]
                before, after = kf.decode_chunk(raw, a)[0], kf.decode_chunk(bytes(new), b)[0]
                self.assertEqual((len(before), before[:a.system_bytes]), (len(after), after[:b.system_bytes]))
                names = (texture, texture + "_mud") if a.kind == "TSET" else (texture,)
                for each in names:
                    if a.kind == "TSET":
                        old, now = art.picture(before, a, each), art.picture(after, b, each)
                    else:
                        old = wa._picture(raw[a.offset:a.end_offset])
                        now = wa._picture(bytes(new[b.offset:b.end_offset]))
                    _filled, mask = wa.without_patch(old[..., :3], row["spots"])
                    self.assertTrue(np.array_equal(old[~mask], now[~mask]), each)
                    if index == 3:                      # no gold, white or black left on the burgundy, no colour on the white
                        cloth = old[~mask][:, :3].astype(int)
                        spot = now[mask][:, :3].astype(int)
                        self.assertTrue((spot >= cloth.min(0) - 2).all() and (spot <= cloth.max(0) + 2).all(), each)

    def test_other_art_on_the_sleeve_stays(self):
        raw = bytearray(self.src.get("29H1.IFF"))
        chunk = kf.parse_chunks(bytes(raw))[3]
        span = bytes(raw[chunk.offset:chunk.end_offset])
        raw[chunk.offset:chunk.end_offset] = wa.clear_patch(span, "sleeve00", ((57, 26, 6, 6, 0),))
        self.assertEqual(wa.patch_plan("29H1", bytes(raw)), ([], ["29H1.IFF:sleeve00"]))

    def test_only_the_word_leaves_the_bumper(self):
        for name in wa.PATCH_KITS:
            raw = self.src.get(name + ".IFF")
            chunks = kf.parse_chunks(raw)
            for index, known in wa.WORD_CHUNKS.items():
                span = raw[chunks[index].offset:chunks[index].end_offset]
                before = wa._picture(span)
                self.assertIn(wa.sha(before[..., :3][wa.WORD_BOX].tobytes()), known)
                new = wa.clear_word(span)
                self.assertEqual(len(new), len(span))
                after = wa._picture(new)
                self.assertEqual({tuple(c) for c in after[wa.WORD_BOX].reshape(-1, 4)}, {(233, 233, 233, 255)})
                same = np.ones(before.shape[:2], bool)
                same[wa.WORD_BOX] = False
                self.assertTrue(np.array_equal(before[same], after[same]))

    def test_finish_parts_the_lists_of_the_commanders_and_the_classic_redskins(self):
        """On a small archive: the main roster and the two kits, once with the original's name, once with today's."""
        class Archive:
            files = {}

            def __init__(self, _path, writable=False):
                self.entries = [SimpleNamespace(name_id=key, virtual_offset=n << 24, size=len(body))
                                for n, (key, body) in enumerate(self.files.items())]

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                pass

            def read(self, at, size):
                return bytes(list(self.files.values())[at >> 24][(at & 0xFFFFFF):(at & 0xFFFFFF) + size])

            def write(self, at, data):
                body = list(self.files.values())[at >> 24]
                body[at & 0xFFFFFF:(at & 0xFFFFFF) + len(data)] = data
                return len(data)

        def years(body):
            at = next(at for at, code in hs.team_records(bytes(body)) if code == "29")
            return struct.unpack_from("<28H", body, 32 + at + hs.TABLE)

        kits = {hs.name_id(k + ".IFF"): self.src.get(k + ".IFF") for k in wa.PATCH_KITS}
        teams = {hs.name_id(k): self.src.get(k) for k in wa.CLASSIC_FILES[:3]}
        kits.update(teams)
        with mock.patch("tools.nfl2k5_playbook_position_recode.OuterImage", Archive), mock.patch.object(wa, "CLUB", "Command"):
            for name in (None, "Command"):
                roster = Target(self.src, name).get(identity=hs.ROSTER_OUTER_ID)
                Archive.files = {hs.ROSTER_OUTER_ID: bytearray(roster), **{k: bytearray(v) for k, v in kits.items()}}
                done = wa.finish("disc")
                now = Archive.files[hs.ROSTER_OUTER_ID]
                if name is None:
                    self.assertEqual((done["state"], bytes(now)), ("other_club", roster))
                    self.assertTrue(all(bytes(Archive.files[k]) == v for k, v in kits.items()))
                    continue
                self.assertEqual((len(done["written"]), done["kept_art"]), (5 + 3 * 2, []))
                before, after = years(roster), years(now)
                self.assertEqual([i // 2 + 1 for i in range(0, 28, 2) if any(after[i:i + 2])], [1, 9])
                self.assertEqual((after[:2], after[16:]), (before[:2], before[16:]))
                self.assertEqual(sum(a != b for a, b in zip(roster, now)), sum(1 for b in struct.pack("<14H", *before[2:16]) if b))
                for key, raw in teams.items():                              # the classic teams: the other way round
                    before, after = years(raw), years(Archive.files[key])
                    self.assertEqual((after[:2], after[2:16], after[16:18], after[18:]), ((0, 0), before[2:16], (0, 0), before[18:]))
                self.assertEqual(wa.finish("disc")["written"], [])          # a second run finds nothing to do

    def test_the_team_select_cards_lose_the_edge_of_the_patch(self):
        record, cdf = (self.src.get(identity=hs.AGGREGATES[0][k]) for k in ("record", "cdf"))
        for name, original in wa.CARD_ART.items():
            before = hs.member_slot(record, cdf, name)
            old = wa._slot_rgba(before)
            self.assertEqual(wa.sha(old.tobytes()), original)
            after = wa.clear_card(before)
            now = wa._slot_rgba(after)
            self.assertEqual(len(before), len(after))
            self.assertEqual(wa.sha(now.tobytes()), wa.CARD_CLEARED[name])
            _picture, mask = wa.card_without_patch(old)
            self.assertTrue(np.array_equal(old[~mask], now[~mask]))
            rgb = now[mask][:, :3].astype(int)
            self.assertLess((rgb[:, 0] - rgb[:, 2]).max(), 45)       # the gold rim is gone


if __name__ == "__main__":
    unittest.main()
