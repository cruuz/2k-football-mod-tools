"""Majestic 13 (b82): the two per-stadium announcer lines keyed by stadium number 51 are skipped once the row is Majestic.

Row 48 of the main roster ("Alien Arena", asset code s51, stadium number 51) becomes "Majestic 13" (asset code s49,
number still 51). The game picks the pregame welcome (key 14039, stream 18065 "... welcome to Alien Arena.") and
Berman's city intro (key 38800, stream 20565 "... Roswell, New Mexico, alien arena ...") by the stadium NUMBER (context
handler 0x137EC0), so both owners must read "stadium number -> display name" from the u32 at record +0x7C and not from
the digits of the asset code (three rows carry the code s51: Alien Arena 51, Dragon Dome 61, Firecracker Dome 71).

Retail tests read the user-owned USA disc image (env NFL2K5_RETAIL_XISO, default below) and skip without it. No
emulator; nothing in game has been listened to.
"""
from __future__ import annotations

import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for entry in (ROOT, ROOT / "tests", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from mod_editor.core import nfl2k5_modern_metlife as mm  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from mod_editor.core import nfl2k5_stale_speech as s  # noqa: E402
from mod_editor.core import nfl2k5_stadium_welcome as w  # noqa: E402

RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))
HAVE_RETAIL = RETAIL_XISO.is_file()
ROW, DRAGON, FIRECRACKER = 48, 58, 68             # record ordinals of the three rows whose asset code is s51
NUMBER = 51                                         # row 48's stadium number (record +0x7C); 61 and 71 for the others
WELCOME_STREAM, CITY_INTRO_STREAM = 18065, 20565
MAJESTIC = {"name": "Majestic 13", "display_name": "Majestic 13", "location": "Outer Space", "asset_code": "s49"}


def _set_text(body: bytearray, target: int, old: str, new: str) -> None:
    assert len(old) == len(new)                     # same-length edits only: no pointer moves
    assert body[target:target + 2 * len(old)] == old.encode("utf-16-le")
    body[target:target + 2 * len(new)] = new.encode("utf-16-le")


def majestic_entry(entry: bytes, texts: dict[str, str] | None = None) -> bytes:
    """The ROST outer entry with row 48's strings replaced in memory (the build's venue step, same-length)."""
    texts = texts or MAJESTIC
    body = bytearray(entry[rr.RESOURCE_HEADER_SIZE:])
    _offset, fields = mm._stadium_records(bytes(body))[ROW]
    for name, new in texts.items():
        target, old = fields[name]
        _set_text(body, target, old, new)
    return bytes(entry[:rr.RESOURCE_HEADER_SIZE]) + bytes(body)


def old_code_digit_map(body: bytes) -> dict[int, str]:
    """The map both owners built before b82: the digits of each row's asset code, first row with a code wins."""
    names: dict[int, str] = {}
    for _offset, fields in mm._stadium_records(body):
        code = fields["asset_code"][1]
        if len(code) == 3 and code[0] == "s" and code[1:].isdigit():
            names.setdefault(int(code[1:]), fields["display_name"][1])
    return names


def added(before: dict, after: dict) -> dict[int, list[int]]:
    """The (key -> contexts) ``after`` decides that ``before`` did not."""
    return {k: sorted(set(v) - set(before.get(k, {}))) for k, v in after.items() if set(v) - set(before.get(k, {}))}


class FakeImage:
    """Stands in for the disc image class: ``read_entry(5)`` returns the given ROST entry."""
    entry = b""

    def __init__(self, _path, writable=False):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read_entry(self, index):
        assert index == rr.ROST_OUTER_INDEX
        return self.entry


def serving(entry: bytes):
    image = type("Image", (FakeImage,), {"entry": entry})
    return mock.patch.object(rr, "_outer_image", return_value=image)


class Tables(unittest.TestCase):
    """Retail-free: the rule tables themselves."""

    def test_welcome_table_knows_number_51(self):
        self.assertEqual(w.STALE[51], ("Alien Arena", "Alien Arena"))
        self.assertIn(51, w.RETAIL_VALUES)
        self.assertEqual(w.stream_of(51), WELCOME_STREAM)
        self.assertEqual(w.stale_rows({51: "Majestic 13"}), [51])
        self.assertEqual(w.stale_rows({51: "Alien Arena"}), [])
        self.assertEqual(w.stale_rows({51: "ALIEN  ARENA"}), [])                 # case and spaces are not a rename
        self.assertEqual(w.stale_rows({61: "Dragon Dome", 71: "Firecracker Dome"}), [])
        self.assertEqual(w.stale_rows({61: "Majestic 13", 71: "Majestic 13"}), [])   # only the number-51 row is read

    def test_stale_speech_table_knows_context_51(self):
        self.assertEqual(s.RULES[38800][51], s.R)
        self.assertEqual(s.RETAIL_ROWS[51], "Alien Arena")
        self.assertEqual(s.HANDLERS[38800], s.ID_OR_999)                          # 0x137EC0, the stadium number
        rows = {n: n_name for n, n_name in s.RETAIL_ROWS.items()}
        teams = {c: {} for c in s.TEAMS_2004}
        retail = s.decide({"rows": rows, "teams": teams, "season_2026": False})   # the "always" rules hold on any disc
        self.assertNotIn(51, retail.get(38800, {}))
        rows[51] = "Majestic 13"
        edited = s.decide({"rows": rows, "teams": teams, "season_2026": False})
        self.assertEqual(added(retail, edited), {38800: [51]})
        self.assertIn("stadium number 51", edited[38800][51])
        self.assertIn("'Majestic 13'", edited[38800][51])
        self.assertNotIn("s51", edited[38800][51])                                # the code digits are not the number

    def test_club_row_reasons_keep_their_exact_text(self):
        rows = {n: f"Renamed {n}" for n in s.RETAIL_ROWS}
        why = s.decide({"rows": rows, "teams": {}, "season_2026": False})
        self.assertEqual(why[38800][18], "row s18 shows 'Renamed 18'")
        self.assertEqual(why[9453][3], "row s03 shows 'Renamed 3'")

    def test_another_row_name_for_other_numbers_changes_nothing(self):
        rows = {n: name for n, name in s.RETAIL_ROWS.items()}
        teams = {c: {} for c in s.TEAMS_2004}
        retail = s.decide({"rows": rows, "teams": teams, "season_2026": False})
        rows[61], rows[71] = "Majestic 13", "Majestic 13"
        self.assertEqual(added(retail, s.decide({"rows": rows, "teams": teams, "season_2026": False})), {})


@unittest.skipUnless(HAVE_RETAIL, "needs the user-owned USA disc image")
class RetailMajestic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with rr._outer_image()(RETAIL_XISO) as archive:
            cls.entry = archive.read_entry(rr.ROST_OUTER_INDEX)
            outer3 = archive.read_entry(w.SPCI_OUTER_INDEX)
        cls.rost = cls.entry[rr.RESOURCE_HEADER_SIZE:]
        at = w.find_spci(outer3)
        cls.speech = outer3[at + 0x20:at + 0x20 + w.SPCI_STORED]
        cls.edited_entry = majestic_entry(cls.entry)

    # ---- (a) the number map reads +0x7C
    def test_the_retail_rows_are_the_expected_ones(self):
        records = mm._stadium_records(self.rost)
        shown = {i: (f["asset_code"][1], f["display_name"][1], struct.unpack_from("<I", self.rost, o + 0x7C)[0])
                 for i, (o, f) in enumerate(records) if i in (ROW, DRAGON, FIRECRACKER)}
        self.assertEqual(shown, {48: ("s51", "Alien Arena", 51), 58: ("s51", "Dragon Dome", 61),
                                 68: ("s51", "Firecracker Dome", 71)})

    def test_number_map_reads_plus_0x7c_not_the_code(self):
        with serving(self.edited_entry):
            welcome_map = w._stadium_names("any.iso")
            facts = s.disc_facts("any.iso")
        for names in (welcome_map, facts["rows"]):
            self.assertEqual((names.get(51), names.get(61), names.get(71)),
                             ("Majestic 13", "Dragon Dome", "Firecracker Dome"))
        edited = mm._stadium_records(self.edited_entry[rr.RESOURCE_HEADER_SIZE:])[ROW][1]
        self.assertEqual({k: edited[k][1] for k in MAJESTIC}, MAJESTIC)           # location too: Outer Space
        self.assertEqual(edited["location"][1], "Outer Space")

    def test_number_map_follows_a_changed_number_and_first_row_wins(self):
        entry = bytearray(self.edited_entry)
        records = mm._stadium_records(bytes(entry[rr.RESOURCE_HEADER_SIZE:]))
        struct.pack_into("<I", entry, rr.RESOURCE_HEADER_SIZE + records[DRAGON][0] + 0x7C, 200)   # Dragon Dome: 200
        struct.pack_into("<I", entry, rr.RESOURCE_HEADER_SIZE + records[FIRECRACKER][0] + 0x7C, 51)  # a second 51
        with serving(bytes(entry)):
            for names in (w._stadium_names("any.iso"), s.disc_facts("any.iso")["rows"]):
                self.assertEqual(names[200], "Dragon Dome")
                self.assertNotIn(61, names)
                self.assertEqual(names[51], "Majestic 13")                          # first row with the number wins

    def test_every_number_the_rules_read_names_the_same_row_as_before(self):
        """(e) the old code-digit map and the number map agree for every number a rule reads, on the retail rows
        and on the Majestic-edited rows (row 48 changes only number 51's name)."""
        wanted = sorted(set(w.STALE) | set(s.RETAIL_ROWS))
        self.assertEqual(len(wanted), 25)
        for entry, label in ((self.entry, "retail"), (self.edited_entry, "majestic")):
            with serving(entry):
                new_welcome = w._stadium_names("any.iso")
                new_speech = s.disc_facts("any.iso")["rows"]
            old = old_code_digit_map(entry[rr.RESOURCE_HEADER_SIZE:])
            for n in wanted:
                if n == 51 and label == "majestic":
                    self.assertEqual(old.get(51), "Dragon Dome")                    # what the old map would have said
                    self.assertEqual((new_welcome[51], new_speech[51]), ("Majestic 13", "Majestic 13"))
                    continue
                self.assertEqual((n, new_welcome.get(n)), (n, old.get(n)), label)
                self.assertEqual((n, new_speech.get(n)), (n, old.get(n)), label)

    # ---- (b) the welcome
    def test_welcome_skips_number_51_only_on_the_majestic_row(self):
        with serving(self.entry):
            retail_rows = w._stadium_names("any.iso")
        self.assertNotIn(51, w.stale_rows(retail_rows))
        self.assertEqual(w.stale_rows(retail_rows), [])
        with serving(self.edited_entry):
            majestic_rows = w._stadium_names("any.iso")
        self.assertIn(51, w.stale_rows(majestic_rows))
        self.assertEqual(w.stale_rows(majestic_rows), [51])      # Dragon Dome (61) and Firecracker Dome (71) are not stale
        before = w.list_values(self.speech)
        patched, receipt = w.patch_body(self.speech, w.stale_rows(majestic_rows))
        after = w.list_values(patched)
        self.assertEqual([i for i, (a, b) in enumerate(zip(before, after)) if a != b],
                         [w.RETAIL_VALUES.index(51)])
        self.assertEqual(after[w.RETAIL_VALUES.index(51)], 0xFFFF)
        self.assertEqual(w.list_state(patched), ("applied", [51]))
        self.assertEqual(receipt["newly_skipped"], [51])
        self.assertEqual(receipt["changed_bytes"], 2)
        for number in (61, 71):                                   # the other two s51 rows keep their welcome
            self.assertIn(number, after)
            self.assertEqual(after[w.RETAIL_VALUES.index(number)], number)
        self.assertEqual(w.stream_of(51), WELCOME_STREAM)
        first = s.first_streams(self.speech)[w.KEY]
        self.assertEqual(first + w.RETAIL_VALUES.index(51), WELCOME_STREAM)

    def test_welcome_keeps_a_users_recording(self):
        self.assertEqual(w.kept_for_user([51, 20], {WELCOME_STREAM}), [51])

    # ---- (c) the city intro
    def test_city_intro_context_51_is_dropped_on_the_majestic_row_only(self):
        facts_of = {}
        for label, entry in (("retail", self.entry), ("majestic", self.edited_entry)):
            with serving(entry):
                facts_of[label] = {**s.disc_facts("any.iso"), "season_2026": False}
        retail_decisions = s.decide(facts_of["retail"])
        self.assertNotIn(51, retail_decisions.get(38800, {}))
        decisions = s.decide(facts_of["majestic"])
        self.assertEqual(added(retail_decisions, decisions), {38800: [51]})
        self.assertIn("stadium number 51", decisions[38800][51])
        # retail first: the stream the game plays, then nothing
        first = s.first_streams(self.speech)
        self.assertIn(51, s.retail_values(5121))
        self.assertEqual(s.stream_of(first[38800], 38800, 0, 51), CITY_INTRO_STREAM)
        self.assertEqual(s.now_plays(self.speech, 38800, 51), {"home": [CITY_INTRO_STREAM], "visitor": [CITY_INTRO_STREAM]})
        only_51 = {38800: {51: decisions[38800][51]}}
        patched, receipt = s.patch_body(self.speech, only_51)
        self.assertEqual(receipt["changed_bytes"], 2)
        self.assertEqual(s.now_plays(patched, 38800, 51), {"home": [None], "visitor": [None]})
        self.assertEqual([e["context"] for e in receipt["edits"]], [51])
        # Houston (37) still plays its own stream, Dragon Dome (61) and Firecracker Dome (71) keep theirs
        for context in (37, 61, 71):
            before = s.now_plays(self.speech, 38800, context)
            self.assertEqual(s.now_plays(patched, 38800, context), before, context)
            self.assertNotEqual(before["home"], [None], context)
        _by_key, _users, lists = s.context_lists(patched)
        values = s.list_values(patched, lists, 5121)
        self.assertEqual(values.count(0xFFFF), 1)
        self.assertEqual(s.list_state(5121, values), "applied")
        self.assertEqual(s.patch_body(patched, only_51)[0], patched)             # idempotent

    def test_nothing_else_changes_on_a_majestic_disc(self):
        """The welcome list and context list 5121 both carry 51; the Majestic row adds exactly two bytes to each
        owner's retail-disc result and each owner's patch leaves the other's bytes alone."""
        with serving(self.entry):
            retail_decisions = s.decide({**s.disc_facts("any.iso"), "season_2026": False})
        with serving(self.edited_entry):
            facts = {**s.disc_facts("any.iso"), "season_2026": False}
            stale = w.stale_rows(w._stadium_names("any.iso"))
        base, _ = s.patch_body(self.speech, retail_decisions)                      # a retail-named disc
        majestic, _ = s.patch_body(self.speech, s.decide(facts))
        self.assertEqual(sum(1 for a, b in zip(base, majestic) if a != b), 2)
        welcome, _ = w.patch_body(majestic, stale)
        self.assertEqual(w.list_state(welcome), ("applied", [51]))
        self.assertEqual(sum(1 for a, b in zip(majestic, welcome) if a != b), 2)
        self.assertEqual(sum(1 for a, b in zip(base, welcome) if a != b), 4)


def synthetic_body() -> bytes:
    body = bytearray(w.SPCI_STORED)
    body[0x0C:0x10] = b"SPCI"
    name = w.SPCI_NAME.encode("utf-16-le")
    body[0x20:0x20 + len(name)] = name
    struct.pack_into(f"<H{w.LIST_COUNT}H", body, w.LIST_OFFSET, w.LIST_COUNT, *w.RETAIL_VALUES)
    return bytes(body)


def outer3(body: bytes) -> bytes:
    return bytes(0x40) + b"SPCI" + struct.pack("<I", w.SPCI_STORED) + bytes(0x18) + body + bytes(0x10)


class SyntheticDisc(unittest.TestCase):
    def test_apply_to_image_skips_51_on_a_synthetic_disc(self):
        from nfl2k5_xiso_fixture import SyntheticXiso
        with tempfile.TemporaryDirectory() as tmp:
            entries = [(0, b"\x00" * 16), (1, b"\x01" * 16), (2, b"\x02" * 16), (3, outer3(synthetic_body())),
                       (4, b"\x04" * 16)]
            image = SyntheticXiso(Path(tmp), entries, pack_sizes=(0x20000,), pack_sectors=(64,))
            rows = {51: "Majestic 13", 61: "Dragon Dome", 71: "Firecracker Dome"}
            with mock.patch.object(w, "_stadium_names", return_value=rows):
                receipt = w.apply_to_image(image.path)
                self.assertEqual((receipt["state"], receipt["skipped_stadiums"], receipt["changed_bytes"]),
                                 ("applied", [51], 2))
                self.assertEqual(w.status(image.path)["skipped"], [51])
            with mock.patch.object(w, "_stadium_names", return_value={51: "Alien Arena"}):
                self.assertEqual(w.apply_to_image(image.path, keep_streams={WELCOME_STREAM})["state"], "not_needed")


if __name__ == "__main__":
    unittest.main()
