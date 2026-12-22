"""Who plays at Majestic 13 by default (beta 81): only a team the user creates in the second created-team slot.

Row 48, which becomes Majestic 13, is the home row of USER2, the second created-team slot. The coordinator's question
(2026-12-10): can any reachable flow send a classic or historic team home to Majestic 13 by default? No:

* the game's team importer points the slot at the first main-roster row whose asset CODE equals the code of the
  stadium record in the team's own file (0xBFB60, called from 0xC1030), and leaves the slot's row alone only when no
  row has that code;
* every one-team file names a club's code or s48, each of which has a row, and none names s51 or s49;
* Create a Team finds the row by stadium NUMBER (its list at 0x531B70 holds 51, 61 and 71), so a team created in
  slot 2 starts on Majestic 13 and the user can step to any other stadium.

So USER2 is left as it is. Needs ``NFL2K5_RETAIL_XBE`` / ``NFL2K5_RETAIL_XISO`` (skipped otherwise); the built-disc
class needs ``B82_MAJESTIC13_BUILT`` (a disc with the venue step applied).
"""
from __future__ import annotations

import hashlib
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_majestic13_venue as venue
from mod_editor.core import nfl2k5_modern_metlife as ml
from mod_editor.core import nfl2k5_roster_records as rr

RETAIL_XBE = os.environ.get("NFL2K5_RETAIL_XBE", "")
RETAIL_XISO = os.environ.get("NFL2K5_RETAIL_XISO", "")
BUILT = os.environ.get("B82_MAJESTIC13_BUILT", "")
HEADER = rr.RESOURCE_HEADER_SIZE
USER1, USER2 = 32, 33
CLUB_CODES = {f"s{n:02d}" for n in range(31)}


def _rows(body):
    return [(f["asset_code"][1], struct.unpack_from("<I", body, o + 0x7C)[0], f["display_name"][1])
            for o, f in ml._stadium_records(body)]


def _homes(body):
    doc = rr.RosterDocument(body, base=0)
    return {t.index: (t.abbreviation, t.stadium_index) for t in doc.teams}


@unittest.skipUnless(RETAIL_XBE and Path(RETAIL_XBE).is_file(), "NFL2K5_RETAIL_XBE not set")
class RetailCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        cls.image = XbeImage(Path(RETAIL_XBE).read_bytes())

    def test_the_importer_finds_the_row_by_asset_code_and_keeps_the_slot_on_no_match(self):
        body = self.image.read(0xBFB60, 0x64)
        self.assertEqual(hashlib.sha256(body).hexdigest(),
                         "1924fa6fbd11bd6492da9147d5ffd260c7643d7840a534e066fa0781e20ed879")
        # mov edx,[ebx+0xC] / mov ecx,[esi+0xC] / call 0x30C40: the file's stadium code against each row's code
        self.assertEqual(body[0x31:0x3C].hex(), "8b530c" "8b4e0c" "e8a410f7ff")
        self.assertEqual(0xBFB97 + 5 + struct.unpack_from("<i", body, 0x38)[0], 0x30C40)
        # on a match: mov eax,[esp+0x18] / mov [eax+0x114],esi (the slot team's stadium row); it is the only store
        self.assertEqual(body[0x54:0x5E].hex(), "8b442418" "89b014010000")
        self.assertEqual(body.count(bytes.fromhex("14010000")), 1)
        # the one caller is the team import: push slot team, file stadium, slot stadium; call 0xBFB60
        self.assertEqual(self.image.read(0xC10EA, 0x14).hex(), "8b8b14010000" "8b9614010000" "565152" "e862eaffff")
        self.assertEqual(0xC10F9 + 5 + struct.unpack("<i", self.image.read(0xC10FA, 4))[0], 0xBFB60)

    def test_create_a_team_finds_the_row_by_stadium_number(self):
        # 0x3191B0: the first row whose number byte (+0x7C) equals list[entry]
        row_for_entry = self.image.read(0x3191B0, 0x43)
        self.assertEqual(hashlib.sha256(row_for_entry).hexdigest(),
                         "a3f9fe9acdca4baf21f739332b29d58b493a3a0a683010725c16dc3625a0b648")
        self.assertIn(bytes.fromhex("38507c"), row_for_entry)              # cmp [eax+0x7C], dl
        # 0x3192B0: the entry whose number is the edited team's current stadium number (team +0x114 -> +0x7C)
        entry_of_team = self.image.read(0x3192B0, 0x2D)
        self.assertEqual(hashlib.sha256(entry_of_team).hexdigest(),
                         "5ed85ee26f696fa52e2dc7b7bc82556f2e2cc32250b9d9b594d0e61a02ab346a")
        self.assertIn(bytes.fromhex("8b9114010000" "8a527c"), entry_of_team)
        # the new-team path calls both: the slot's own number preselects the stadium
        self.assertEqual(0x319F06 + 5 + struct.unpack("<i", self.image.read(0x319F07, 4))[0], 0x3192B0)
        self.assertEqual(0x319F2B + 5 + struct.unpack("<i", self.image.read(0x319F2C, 4))[0], 0x3192E0)

    def test_create_a_teams_list_offers_majestic_13_and_both_domes(self):
        numbers = list(self.image.read(0x531B70, 0x43))
        self.assertEqual(numbers, [*range(31), 37, *range(51, 72), *range(73, 86), 31])
        for number in (venue.NUMBER, 61, 71):
            self.assertIn(number, numbers)
        # the mod's own longer list (all 82 stadiums) keeps the retail 67 in front
        from mod_editor.core import nfl2k5_roster_storage as storage
        self.assertEqual(list(storage.STADIUM_IDS[:0x43]), numbers)


@unittest.skipUnless(RETAIL_XISO and Path(RETAIL_XISO).is_file(), "NFL2K5_RETAIL_XISO not set")
class RetailFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rost = venue._read_rost(RETAIL_XISO)
        cls.after = venue.rost_row(cls.rost)[0]
        cls.files = venue.imported_team_stadiums(RETAIL_XISO)

    def test_user2_is_the_only_team_at_row_48_and_it_now_points_at_majestic_13(self):
        homes = _homes(self.after[HEADER:])
        self.assertEqual(homes[USER2], ("USER2", venue.ROW_INDEX))
        self.assertEqual(homes[USER1], ("USER1", 57))
        self.assertEqual([i for i, (_abbr, row) in homes.items() if row == venue.ROW_INDEX], [USER2])
        self.assertEqual([i for i, (_abbr, row) in homes.items() if row in (58, 68)], [])    # the two domes: nobody's home
        rows = _rows(self.after[HEADER:])
        self.assertEqual(rows[venue.ROW_INDEX], ("s49", 51, "Majestic 13"))
        self.assertEqual((rows[58], rows[68]), (("s51", 61, "Dragon Dome"), ("s51", 71, "Firecracker Dome")))

    def test_every_historic_team_file_names_a_club_stadium_that_has_a_row(self):
        self.assertEqual(len(self.files), 75)
        codes = {f["code"] for f in self.files}
        self.assertLessEqual(codes, CLUB_CODES)
        row_codes = {code for code, _number, _name in _rows(self.after[HEADER:])}
        self.assertLessEqual(codes, row_codes)                              # the importer always finds a row
        self.assertFalse(codes & {"s51", "s49"})                             # and never Alien Arena's old or new code
        self.assertFalse([f for f in self.files if f["number"] == venue.NUMBER])
        for f in self.files:
            self.assertEqual(int(f["code"][1:]), f["number"], f)

    def test_the_importer_rule_sends_no_file_to_row_48(self):
        """The rule of 0xBFB60 applied to every file: the first row with the file's code, else the slot's own row."""
        rows = _rows(self.after[HEADER:])
        first = {}
        for index, (code, _number, _name) in enumerate(rows):
            first.setdefault(code, index)
        for slot_row in (57, venue.ROW_INDEX):                              # USER1's and USER2's own rows
            landed = {first.get(f["code"], slot_row) for f in self.files}
            self.assertNotIn(venue.ROW_INDEX, landed)
            self.assertLessEqual(landed, set(range(31)))
        # the control: a file whose code no row has would stay on the slot's row, which for USER2 is Majestic 13
        self.assertEqual(first.get("s77", venue.ROW_INDEX), venue.ROW_INDEX)
        # and a file naming Alien Arena's old code would now go to Dragon Dome, the same building
        self.assertEqual(first["s51"], 58)


@unittest.skipUnless(BUILT and Path(BUILT).is_file(), "B82_MAJESTIC13_BUILT not set")
class BuiltDisc(unittest.TestCase):
    """A disc with the venue step applied (a Studio build, or the route B trial disc)."""

    @classmethod
    def setUpClass(cls):
        cls.body = venue._read_rost(BUILT)[HEADER:]
        cls.rows = _rows(cls.body)
        cls.files = venue.imported_team_stadiums(BUILT)

    def test_the_venue_is_on_the_disc(self):
        self.assertEqual(venue.status(BUILT), "applied")
        self.assertEqual(self.rows[venue.ROW_INDEX], ("s49", 51, "Majestic 13"))
        self.assertEqual((self.rows[58][:2], self.rows[68][:2]), (("s51", 61), ("s51", 71)))

    def test_user2_is_the_only_team_at_row_48(self):
        homes = _homes(self.body)
        self.assertEqual([i for i, (_abbr, row) in homes.items() if row == venue.ROW_INDEX], [USER2])

    def test_every_importable_team_file_goes_to_a_stadium_of_its_own(self):
        self.assertGreaterEqual(len(self.files), 75)
        first = {}
        for index, (code, _number, _name) in enumerate(self.rows):
            first.setdefault(code, index)
        missing = sorted({f["code"] for f in self.files} - set(first))
        self.assertEqual(missing, [])                                        # no file keeps a slot's default row
        self.assertFalse([f for f in self.files if f["code"] in ("s51", "s49") or f["number"] == venue.NUMBER])
        self.assertNotIn(venue.ROW_INDEX, {first[f["code"]] for f in self.files})

    def test_the_importer_is_retails_on_this_disc(self):
        from mod_editor.core import mod_build
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        image = XbeImage(mod_build._xbe_bytes(Path(BUILT)))
        self.assertEqual(hashlib.sha256(image.read(0xBFB60, 0x64)).hexdigest(),
                         "1924fa6fbd11bd6492da9147d5ffd260c7643d7840a534e066fa0781e20ed879")
        self.assertEqual(0xC10F9 + 5 + struct.unpack("<i", image.read(0xC10FA, 4))[0], 0xBFB60)


if __name__ == "__main__":
    unittest.main()
