"""Hair, equipment and Guardian Cap in one set of player models, as the build puts them together.

The game skips a bone list whose number is the one it sent last (0x24731). So two parts one player can show at the same
time must never share a number while their lists differ: the second one would hang on a wrong bone. This holds for every
part a later step adds. NFL2K5_B81_CANDIDATE_DISC (a beta 81 standard build, read only) is needed."""
from __future__ import annotations

import os
import struct
import unittest
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from mod_editor.core import nfl2k5_equipment_pieces as equipment
from mod_editor.core import nfl2k5_guardian_cap_nxt as cap
from mod_editor.core import nfl2k5_hair_pieces as pieces
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_player_parts as parts
from mod_editor.core import nfl2k5_player_scenes as scenes

DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", ""))
OWNERS = (pieces, equipment, cap)


def one_hair(name: str) -> bool:
    """A player has one hair style, so of these at most one is drawn: the game's dreads and the seven older models, and
    the new styles as they look from far away. Close up a do-rag, a headband and hair can come together: no exception."""
    return name.startswith("HAIR_") or (name.startswith("HAIR2_") and name.endswith("_far"))


@lru_cache(maxsize=1)
def outer() -> bytes:
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(DISC, writable=False) as image:
        entry = image.entries[hair.OUTER]
        return image.read(entry.virtual_offset, entry.size)


@lru_cache(maxsize=1)
def together() -> bytes:
    return scenes.compose(outer(), OWNERS, captains=True)[0]


def submeshes(key: str, decoded: bytes) -> list[tuple[str, int, bytes]]:
    """Name, number of the bone list and the list itself, for every submesh of one model."""
    out = []
    for row in hair.layout(key, decoded).submesh_rows:
        first, last = struct.unpack_from("<HH", decoded, row["record"] + 4)
        at = row["record"] + 8
        out.append((row["name"], struct.unpack_from("<H", decoded, row["record"] + 2)[0],
                    struct.pack("<HH", first, last) + decoded[at + 2 * first:at + 2 * (last + 1)]))
    return out


def clashes(rows: list[tuple[str, int, bytes]]) -> list[tuple[str, str, int]]:
    return sorted({(a[0], b[0], a[1]) for a, b in combinations(rows, 2)
                   if a[1] == b[1] and a[2] != b[2] and not (one_hair(a[0]) and one_hair(b[0]))})


class RuleTests(unittest.TestCase):
    def test_the_rule_sees_a_shared_number(self):
        rows = [("NECKROLL1", 42, b"a"), ("NECKROLL3", 42, b"a"), ("NEW", 42, b"b"), ("OTHER", 43, b"b")]
        self.assertEqual(clashes(rows), [("NECKROLL1", "NEW", 42), ("NECKROLL3", "NEW", 42)])
        self.assertEqual(clashes([("HAIR_dreads", 35, b"a"), ("HAIR_bun", 35, b"b")]), [])


@unittest.skipUnless(DISC.is_file(), "NFL2K5_B81_CANDIDATE_DISC required")
class TogetherTests(unittest.TestCase):
    def test_no_two_parts_on_one_player_share_a_number_with_other_bones(self):
        for key in (parts.LO_BODY, parts.HI_BODY, hair.HI):
            with self.subTest(model=key):
                self.assertEqual(clashes(submeshes(key, parts.scene(together(), key))), [])

    def test_every_owner_is_really_in_the_models_checked(self):
        for key in (parts.LO_BODY, parts.HI_BODY):
            names = {row[0] for row in submeshes(key, parts.scene(together(), key))}
            for owner in OWNERS:
                wanted = {p.material for p in scenes._pieces(owner, outer()).get(key, ()) if p.records}    # with its own points
                with self.subTest(model=key, owner=owner.OWNER):
                    self.assertTrue(wanted)
                    self.assertLessEqual(wanted, names)

    def test_the_side_numbers_still_read_applied_with_all_the_players_code(self):
        """The cap hooks a place the side numbers check: a finished disc must not call them foreign (12/22)."""
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_helmet_side_numbers as sides
        xbe = bytes(mod_build._xbe_bytes(DISC))
        if hair.status(xbe) != "applied":
            xbe = bytes(hair.apply(xbe)[0])
        self.assertEqual(sides.status(xbe), "applied")
        for owner in scenes.with_code(OWNERS):
            xbe = bytes(owner.install_code(xbe)[0])
        self.assertEqual(cap.status(xbe), "applied")
        self.assertEqual(sides.status(xbe), "applied")
        self.assertEqual(bytes(sides.apply(xbe)[0]), xbe)
        # somebody else's bytes in the same place are still refused
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        at = xbe.index(XbeImage(xbe).read(cap.HOOK_VA, 0x34))
        broken = bytearray(xbe)
        broken[at + 1] ^= 1
        self.assertEqual(sides.status(bytes(broken)), "foreign")

    def test_the_game_starts_every_model_without_a_last_number(self):
        """Numbers are compared inside one model only: the drawing code forgets the last one at the start."""
        from mod_editor.core import mod_build
        self.assertIn(bytes.fromhex("34030000ffff0000"), mod_build._xbe_bytes(DISC))


if __name__ == "__main__":
    unittest.main()
