"""Hotfix 81.2: the v0.9 disc update renews the computer teams' hurry-up numbers in both places (the coach's roster record and the
playbook's coach profile). The released v0.9 disc let Washington hurry to the line on every fifth snap."""
import contextlib
import hashlib
import json
import os
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mod_editor.core import mod_build, nfl2k5_coach_ai as coach_ai, nfl2k5_coach_staff as staff
from mod_editor.core import nfl2k5_playbook_pack as packs

ROOT = Path(__file__).resolve().parents[2]
V09 = Path(os.environ.get("NFL2K5_V09_RELEASED_DISC", ""))
UPDATED = Path(os.environ.get("NFL2K5_V09_UPDATED_DISC", ""))
TAG = 32 + coach_ai.PROFILE_OFFSET
MAY_CHANGE = {*range(20, 24), *range(96, 128), 894, 895}      # the tag's checksum, source digest and share


def data(team):
    return json.loads((ROOT / "data/vip/coaches" / f"{team}.json").read_text(encoding="utf-8"))


def made_up_book(club, row, share):
    """An empty PLAY resource with a valid profile tag of this club (no game data)."""
    book = bytearray(32 + coach_ai.BODY_SIZE)
    book[32 + 12:32 + 16] = b"PLAY"
    tag = bytearray(coach_ai.PROFILE_SIZE)
    tag[:8] = coach_ai.MAGIC
    struct.pack_into("<4H", tag, 8, 1, row["book_index"], row["asset"], row["portrait"])
    struct.pack_into("<4I", tag, 16, coach_ai.fnv(book[32 + 0x30:TAG]), 0, row["identity"], 0)
    tag[32:64] = hashlib.sha256(book).digest()
    name = row["name"].encode("utf-16le")
    tag[64:64 + len(name)] = name
    tag[128:892] = bytes(i % 251 for i in range(764))         # plays and the other shares: must stay
    struct.pack_into("<HH", tag, 892, 10000, share)
    struct.pack_into("<I", tag, 20, coach_ai.tag_checksum(tag))
    book[TAG:TAG + coach_ai.PROFILE_SIZE] = tag
    return bytes(book)


class Archive:
    """The outer archive as the step uses it, in memory."""
    def __init__(self, entries):
        self.data, self.entries = bytearray(), {}
        for key, value in entries.items():
            self.entries[key] = SimpleNamespace(virtual_offset=len(self.data), size=len(value))
            self.data += value

    def read(self, at, size):
        return bytes(self.data[at:at + size])

    def read_entry(self, key):
        return self.read(self.entries[key].virtual_offset, self.entries[key].size)

    def write(self, at, value):
        self.data[at:at + len(value)] = value
        return len(value)


@contextlib.contextmanager
def made_up_disc(shares, moved=(), own=()):
    """32 clubs with ``shares`` {team: (roster percent, share of 10000)}; ``moved``: clubs with another head coach."""
    clubs = staff.clubs()[:32]
    rows = coach_ai.default_table()
    books = {club.book: 100 + i for i, club in enumerate(clubs)}
    body = bytearray(32 * 0x200)
    teams = [SimpleNamespace(coach_offset=i * 0x200) for i in range(32)]
    entries = {}
    for i, club in enumerate(clubs):
        percent, share = shares.get(club.team, (1, 100))
        body[i * 0x200 + coach_ai.ROSTER_HURRY_UP] = percent
        entries[books[club.book]] = made_up_book(club, rows[i], share)
    archive = Archive({coach_ai.ROSTER_ENTRY: bytes(32) + bytes(body), **entries})
    bindings = [None if club.team in moved else SimpleNamespace(tendency=club.team, profile_name=rows[i]["name"])
                for i, club in enumerate(clubs)]
    image = SimpleNamespace(BOOK_ENTRIES=books, OuterImage=lambda *_a, **_k: contextlib.nullcontext(archive))
    with mock.patch.object(packs, "_outer_image", return_value=image), \
            mock.patch.object(coach_ai, "_final_roster", side_effect=lambda a: SimpleNamespace(
                body=a.read_entry(coach_ai.ROSTER_ENTRY)[32:], teams=teams)), \
            mock.patch.object(staff, "profile_bindings", return_value=(bindings, [])):
        yield archive, books, teams


class HurryUpStep(unittest.TestCase):
    def test_both_places_are_renewed_and_nothing_else(self):
        with made_up_disc({"WAS": (23, 2297), "TEN": (1, 114)}) as (archive, books, teams):
            before = {key: archive.read_entry(key) for key in archive.entries}
            planned = coach_ai.plan_hurry_up("disc")
            self.assertEqual(planned["kept"], [])
            coach_ai.write_hurry_up("disc", planned)
            rows = {row["team"]: row for row in planned["clubs"]}
            self.assertEqual((rows["WAS"]["roster_before"], rows["WAS"]["roster_after"]), (23, 2))
            self.assertEqual((rows["TEN"]["roster_before"], rows["TEN"]["roster_after"]), (1, 10))
            for i, club in enumerate(staff.clubs()[:32]):
                share, percent = coach_ai.hurry_up_numbers(data(club.team))
                old, new = before[books[club.book]], archive.read_entry(books[club.book])
                self.assertEqual(struct.unpack_from("<HH", new, TAG + 892), (10000, share), club.team)
                self.assertLessEqual({at - TAG for at in range(len(old)) if old[at] != new[at]}, MAY_CHANGE, club.team)
                coach_ai.inspect_profile(new)                 # the tag is valid and still this club's coach
                record = archive.read_entry(coach_ai.ROSTER_ENTRY)[32 + i * 0x200:][:0x200]
                self.assertEqual(record[coach_ai.ROSTER_HURRY_UP], percent, club.team)
                self.assertEqual(sum(record), percent, club.team)
            self.assertEqual(coach_ai.plan_hurry_up("disc")["writes"], [])        # a second time there is nothing to do

    def test_another_coach_and_a_number_of_ones_own_stay(self):
        with made_up_disc({"WAS": (23, 2297), "TEN": (40, 114)}, moved=("WAS",)) as (archive, books, _teams):
            before = {key: archive.read_entry(key) for key in archive.entries}
            planned = coach_ai.plan_hurry_up("disc")
            coach_ai.write_hurry_up("disc", planned)
            self.assertEqual([line.split(":")[0] for line in planned["kept"]].count("WAS"), 1)
            self.assertEqual(len(planned["kept"]), 2)
            for club in staff.clubs()[:32]:
                if club.team in ("WAS", "TEN"):
                    self.assertEqual(archive.read_entry(books[club.book]), before[books[club.book]], club.team)
            record = archive.read_entry(coach_ai.ROSTER_ENTRY)
            index = {club.team: i for i, club in enumerate(staff.clubs()[:32])}
            self.assertEqual([record[32 + index[t] * 0x200 + coach_ai.ROSTER_HURRY_UP] for t in ("WAS", "TEN")], [23, 40])

    def test_a_disc_that_changed_in_between_is_refused(self):
        with made_up_disc({"WAS": (23, 2297)}) as (archive, _books, _teams):
            planned = coach_ai.plan_hurry_up("disc")
            archive.data[planned["writes"][0][1] + archive.entries[planned["writes"][0][0]].virtual_offset + 20] ^= 1
            with self.assertRaises(coach_ai.CoachAIError):
                coach_ai.write_hurry_up("disc", planned)

    def test_the_numbers_are_the_full_builds(self):
        """The same formula as nfl2k5_vip.build_coach, and the whole percent the 2026 roster holds."""
        roster = json.loads((ROOT / "data/nfl2k5_coaches_2026.json").read_text(encoding="utf-8"))["coaches"]
        for club in staff.clubs()[:32]:
            share, percent = coach_ai.hurry_up_numbers(data(club.team))
            self.assertEqual(percent, roster[club.team]["tendencies"]["no_huddle"], club.team)
            self.assertLessEqual(abs(share / 100 - percent), 0.51, club.team)

    def test_every_v09_update_names_the_step(self):
        self.assertIn(("hurry_up", "every", ()), [row[:3] for row in mod_build.V09_UPDATE_TRUTH])


@unittest.skipUnless(V09.is_file(), "the released v0.9 disc is absent (NFL2K5_V09_RELEASED_DISC)")
class ReleasedV09Disc(unittest.TestCase):
    def test_the_fifteen_clubs_and_only_their_numbers(self):
        planned = coach_ai.plan_hurry_up(V09)
        self.assertEqual(planned["kept"], [])
        moved = {row["team"]: (row["roster_before"], row["roster_after"]) for row in planned["clubs"]
                 if row["roster_before"] != row["roster_after"]}
        self.assertEqual(len(moved), 15)
        self.assertEqual((moved["WAS"], moved["TEN"]), ((23, 2), (1, 10)))
        for _entry, offset, before, after in planned["writes"]:
            if len(before) > 1:
                self.assertEqual(offset, TAG)
                self.assertLessEqual({i for i in range(len(before)) if before[i] != after[i]}, MAY_CHANGE)


@unittest.skipUnless(UPDATED.is_file(), "no v0.9 disc updated by this release (NFL2K5_V09_UPDATED_DISC)")
class UpdatedV09Disc(unittest.TestCase):
    def test_the_updated_disc_has_the_new_numbers_in_both_places(self):
        planned = coach_ai.plan_hurry_up(UPDATED)
        self.assertEqual((planned["writes"], planned["kept"]), ([], []))


if __name__ == "__main__":
    unittest.main()
