"""The shapes we add to the players copy no model of the game, and the release check allows exactly these files.

They share no run of vertex data with the original player models. A triangle list may hold the same bytes as
one of the game's only where both simply count up or repeat an even strip pattern, because every strip numbers its corners that way.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "packaging")]

import check_2k5_mod_studio_release as release  # noqa: E402
from mod_editor.core import nfl2k5_guardian_cap_nxt as cap  # noqa: E402
from mod_editor.core import nfl2k5_hair_pieces as hair_pieces  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402
from mod_editor.core import nfl2k5_helmet_types as helmet_types  # noqa: E402

HELMETS, OLDER_HAIR = "data/nfl2k5_modern_helmets/geometry.json", "data/nfl2k5_hair_styles/geometry.json"

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/nonexistent"))
RUN = 32           # bytes: a shorter match says nothing
MAX_PERIOD = 6     # indices after which an even strip pattern repeats itself, a fixed step further on; a longer one, the
                   # row of a grid, has to be there at least three times
MASK_RUN = 16      # bytes of a picture mask, of more than three different values


def shared_runs(mine: bytes, retail: list[bytes]) -> list[tuple[int, bytes]]:
    """Every longest run of RUN bytes or more that ``mine`` has in common with one of ``retail``: (offset, bytes)."""
    places: dict[bytes, list] = {mine[i:i + RUN]: [] for i in range(len(mine) - RUN + 1)}
    for data in retail:
        for at in range(len(data) - RUN + 1):
            found = places.get(data[at:at + RUN])
            if found is not None:
                found.append((data, at))
    longest: dict[int, int] = {}
    for i in range(len(mine) - RUN + 1):
        for data, at in places[mine[i:i + RUN]]:
            n = RUN
            while i + n < len(mine) and at + n < len(data) and mine[i + n] == data[at + n]:
                n += 1
            longest[i] = max(longest.get(i, 0), n)
    return [(i, mine[i:i + n]) for i, n in longest.items() if longest.get(i - 1) != n + 1]


def even(run: bytes, offset: int) -> bool:
    """The run's whole indices only count up, or repeat a pattern a fixed step on (MAX_PERIOD indices, or a grid's rows)."""
    odd = offset % 2
    count = (len(run) - odd) // 2
    indices = struct.unpack(f"<{count}H", run[odd:odd + count * 2])
    return any(len({b - a for a, b in zip(indices, indices[period:])}) == 1 
               for period in range(1, max(MAX_PERIOD, count // 3) + 1))


class RuleTests(unittest.TestCase):
    def test_counting_and_even_patterns_are_explained_and_a_copied_piece_is_not(self):
        def pack(*values):
            return struct.pack(f"<{len(values)}H", *values)
        self.assertTrue(even(pack(*range(100, 130)), 0))
        self.assertTrue(even(b"\0" + pack(*[4 * (i // 6) + (0, 0, 1, 1, 2, 3)[i % 6] for i in range(40)]), 1))
        row = (5, 0, 6, 1, 7, 2, 8, 3, 9, 4, 10, 10, 5, 5)          # a grid of 5 columns, row after row
        self.assertTrue(even(pack(*[6 * (i // 14) + row[i % 14] for i in range(50)]), 0))
        self.assertFalse(even(pack(*[6 * (i // 14) + row[i % 14] for i in range(30)]), 0))     # twice is not enough
        self.assertFalse(even(pack(4, 5, 6, 7, 8, 8, 9, 9, 9, 10, 11, 12, 13, 14, 14, 10, 10, 15, 12), 0))

    def test_shared_runs_are_found_whole(self):
        original = bytes(range(0, 200, 3)) + bytes(80)
        mine = b"\xfe\xff" + original[5:50] + b"\xfd"
        self.assertEqual(shared_runs(mine, [original]), [(2, original[5:50])])
        self.assertEqual(shared_runs(bytes(range(200, 256)), [original]), [])


class ReleaseCheckTests(unittest.TestCase):
    """Exactly the reviewed bytes under exactly the reviewed names; the limit holds for everything else."""

    def check(self, relative: str, data: bytes):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "file.json"
            path.write_bytes(data)
            return release._hash_and_validate_text(path, relative, len(data), release.MAX_RELEASE_FILE_BYTES)

    def test_the_shipped_files_are_the_reviewed_ones(self):
        self.assertLessEqual(set(release.REVIEWED_SHAPE_DATA), {
            "data/nfl2k5_guardian_cap_nxt/geometry.json", "data/nfl2k5_hair_styles/pieces.json",
            "data/nfl2k5_helmet_types/geometry.json", HELMETS, OLDER_HAIR})
        for relative in release.REVIEWED_SHAPE_DATA:
            self.check(relative, (ROOT / relative).read_bytes())

    def test_a_changed_renamed_or_additional_file_is_refused(self):
        blob = b'{"records": "' + b"QUJD" * 2000 + b'"}'
        size_and_hash = (len(blob), hashlib.sha256(blob).hexdigest())
        with mock.patch.dict(release.REVIEWED_SHAPE_DATA, {"data/shape.json": size_and_hash}):
            self.check("data/shape.json", blob)
            with self.assertRaisesRegex(release.ReleaseCheckError, "reviewed player shape data changed"):
                self.check("data/shape.json", blob.replace(b"QUJD", b"QUJE", 1))
            for other in ("data/shape2.json", "data/other/shape.json", "data/Shape.json"):
                with self.assertRaisesRegex(release.ReleaseCheckError, "possible embedded binary blob"):
                    self.check(other, blob)

    def test_data_cut_into_short_lines_is_refused_too(self):
        line = "Ab3" + "QUJD" * 20
        for text in ("\n".join([line] * 60), "[" + ", ".join([f'"{line}"'] * 60) + "]",
                     "x = (" + "\n     ".join([f"b'{line}'"] * 60) + ")"):
            with self.assertRaisesRegex(release.ReleaseCheckError, "cut into short lines"):
                self.check("data/lines.json", text.encode())

    def test_lists_of_hashes_names_and_short_pieces_pass(self):
        digest = "3f" * 32
        for text in ("\n".join([digest] * 200), "\n".join(["Ab3" + "QUJD" * 20] * 40),
                     "\n".join([f"mod_editor/core/A_module_with_a_long_name_{i:04d}.py is one of the files" for i in range(200)])):
            self.check("data/list.json", text.encode())


@unittest.skipUnless(RETAIL.is_file(), "NFL2K5_RETAIL_XISO required")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools import nfl_txtr as tx
        from tools.nfl2k5_playbook_position_recode import OuterImage
        with OuterImage(RETAIL, writable=False) as image:
            entry = image.entries[hair.OUTER]
            raw = image.read(entry.virtual_offset, entry.size)
        cls.retail = [tx.decode_chunk(raw, chunk)[0] for chunk in tx.parse_chunks(raw)]

    def check(self, pieces):
        self.assertGreater(len(self.retail), 200)
        rows = [(key, piece) for key, group in pieces.items() for piece in group]
        for key, piece in rows:
            with self.subTest(model=key, piece=piece.material):
                self.assertEqual(shared_runs(piece.records, self.retail), [], "vertex data of the original game")
                for number, strip in enumerate(piece.strips):
                    data = struct.pack(f"<{len(strip)}H", *strip)
                    copied = [(at, run.hex()) for at, run in shared_runs(data, self.retail) if not even(run, at)]
                    self.assertEqual(copied, [], f"strip {number}: a triangle list of the original game")

    def test_the_guardian_cap_holds_nothing_of_the_games_player_models(self):
        self.check(cap.pieces())

    def test_the_new_hair_holds_nothing_of_the_games_player_models(self):
        self.check(hair_pieces.pieces())

    def test_the_new_helmet_holds_nothing_of_the_games_player_models(self):
        self.check(helmet_types.pieces())

    def older(self, relative: str) -> list[tuple[str, bytes]]:
        """Every base64 value of a shape file, with its place: written in one piece, in lines or with spaces."""
        found = []

        def walk(value, place):
            if isinstance(value, dict):
                for key, inner in value.items():
                    walk(inner, f"{place}/{key}")
                return
            if isinstance(value, list) and value and all(isinstance(line, str) for line in value):
                value = "".join(value)
            text = "".join(value.split()) if isinstance(value, str) else ""
            if re.fullmatch("[0-9a-f]{64}", text):
                return                                   # a SHA-256
            if len(text) > 40 and re.fullmatch("[A-Za-z0-9+/]+=*", text) and len(text) % 4 == 0:
                found.append((place, base64.b64decode(text)))
        walk(json.loads((ROOT / relative).read_text(encoding="utf-8")), "")
        return found

    def test_helmets_and_older_hair_hold_no_run_of_the_games_player_models(self):
        for relative, records, strips, masks in ((HELMETS, 17, 17, 15), (OLDER_HAIR, 16, 16, 0)):
            seen = {"records": 0, "strip": 0, "mask": 0}
            for place, data in self.older(relative):
                kind = "mask" if "mask_alpha" in place else "strip" if place.endswith("strip") else "records"
                seen[kind] += 1
                with self.subTest(file=relative, place=place):
                    if kind == "mask":
                        mine = {data[i:i + MASK_RUN] for i in range(len(data) - MASK_RUN + 1)}
                        mine = {run for run in mine if len(set(run)) > 3}
                        self.assertFalse(any(model[i:i + MASK_RUN] in mine for model in self.retail
                                             for i in range(len(model) - MASK_RUN + 1)), "a mask of the original game")
                        continue
                    runs = [(at, run.hex()) for at, run in shared_runs(data, self.retail)
                            if kind == "records" or not even(run, at)]
                    self.assertEqual(runs, [], f"{kind} of the original game")
            self.assertEqual(seen, {"records": records, "strip": strips, "mask": masks}, relative)


if __name__ == "__main__":
    unittest.main()
