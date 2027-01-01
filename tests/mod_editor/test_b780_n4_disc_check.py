"""Check my SOFTDRINK disc (b780 n4): tell a damaged or cut-short copy apart from a real game bug.

The game streams commentary and other resources from the disc through the post-play and play-call screens, so a bad
copy freezes exactly where Smuzz's reports did. ``nfl2k5_disc_check`` hashes the image's files through the disc
directory and compares them with the released disc's file list. These tests use small real XDVDFS images (the
xiso layout test's builder) and a released-disc record made from one of them."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "tools")]

from mod_editor.core import nfl2k5_disc_check as dc  # noqa: E402
from tests.mod_editor.test_xiso_layout_tolerance import build_xdvdfs, write_xdvdfs  # noqa: E402
from tests.nfl2k5_xiso_fixture import SyntheticXiso  # noqa: E402

V08_SHA256 = "b0a72eda50ea9b90c643ed5b36da8450162527a928d949bf0bef60afd5782ad5"


def files(seed: int = 0) -> dict[str, bytes]:
    pattern = bytes((i * 7 + seed) & 0xFF for i in range(4096))
    return {"default.xbe": b"XBEH" + pattern * 3,
            "big.bin": pattern * 600,            # about 2.4 MB: several 512 KiB chunks in these tests
            "small.txt": b"hello"}


class DiscCheckTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.chunk = mock.patch.object(dc, "CHUNK", 512 << 10)
        self.chunk.start()
        self.release = self.root / "release.xiso.iso"
        self.release.write_bytes(build_xdvdfs(files()))
        self.entry = dc.make_entry("Test release", self.release)
        self.releases = [self.entry]

    def tearDown(self):
        self.chunk.stop()
        self.dir.cleanup()

    def write(self, name: str, blob: bytes) -> Path:
        path = self.root / name
        path.write_bytes(blob)
        return path

    def test_the_record_carries_the_whole_image_hash_and_every_file(self):
        self.assertEqual(self.entry["image_sha256"], hashlib.sha256(self.release.read_bytes()).hexdigest())
        self.assertEqual(set(self.entry["files"]), {"default.xbe", "big.bin", "small.txt"})
        self.assertGreater(len(self.entry["files"]["big.bin"]["chunks"]), 3)

    def test_an_identical_copy_matches_even_as_a_raw_dump(self):
        result = dc.check(self.release, releases=self.releases)
        self.assertEqual(result["state"], "matches", result)
        raw = self.root / "raw.iso"
        write_xdvdfs(raw, files(), base_offset=0x18300000)      # redump layout, written sparse
        self.assertEqual(dc.check(raw, releases=self.releases)["state"], "matches")
        self.assertIn("matches Test release", dc.describe(result))

    def test_a_damaged_copy_names_the_file_and_the_place(self):
        blob = bytearray(self.release.read_bytes())
        big = self.entry["files"]["big.bin"]
        image = build_xdvdfs(files())
        start = image.find(files()["big.bin"][:4096 * 2])
        blob[start + (1 << 20) + 5] ^= 0xFF          # one byte inside the third 512 KiB piece of big.bin
        result = dc.check(self.write("bad.iso", bytes(blob)), releases=self.releases)
        self.assertEqual(result["state"], "damaged", result)
        self.assertEqual([d["file"] for d in result["differing"]], ["big.bin"])
        self.assertEqual(result["differing"][0]["mib"], [[1.0, 1.5]])
        text = dc.describe(result)
        self.assertIn("damaged or incomplete copy", text)
        self.assertIn("big.bin differs at 1.0-1.5 MiB", text)
        self.assertNotIn("—", text)
        self.assertEqual(big["size"], len(files()["big.bin"]))

    def test_localized_custom_edit_names_the_file_and_explains_both_causes(self):
        custom = files()
        custom["default.xbe"] = custom["default.xbe"][:-1] + b"x"
        result = dc.check(self.write("custom-code.iso", build_xdvdfs(custom)), releases=self.releases)
        self.assertEqual([row["file"] for row in result["differing"]], ["default.xbe"])
        self.assertEqual(result["cut_short"], [])
        message = dc.describe(result)
        self.assertIn("If you expected the official release", message)
        self.assertIn("Build summary", message)
        self.assertNotIn("is a damaged or incomplete copy", message)

    def test_repacked_nested_game_files_match_legacy_and_new_records(self):
        data = [(17, b"game content" * 100)]
        original = SyntheticXiso(self.root / "original", data)
        repacked = SyntheticXiso(self.root / "repacked", data, pack_sectors=(120, 144, 184))
        record = dc.make_entry("Nested release", original.path)
        for marked in (True, False):
            if not marked:
                record["files"]["vc_53450030"].pop("directory")
            with self.subTest(directory_flag=marked):
                self.assertEqual(dc.check(repacked.path, releases=[record])["state"], "matches")
        with repacked.path.open("r+b") as stream:
            stream.seek(repacked.pack_extent("1"))
            stream.write(b"bad")
        damaged = dc.check(repacked.path, releases=[record])
        self.assertEqual(damaged["state"], "damaged", damaged)
        self.assertEqual([item["file"] for item in damaged["differing"]], ["vc_53450030/1"])

    def test_a_copy_cut_short_says_how_much_can_be_read(self):
        blob = self.release.read_bytes()
        image = build_xdvdfs(files())
        start = image.find(files()["big.bin"][:4096 * 2])
        cut = self.write("cut.iso", blob[:start + 700_000])
        result = dc.check(cut, releases=self.releases)
        self.assertEqual(result["state"], "damaged", result)
        self.assertTrue(any(c["file"] == "big.bin" for c in result["cut_short"]))
        self.assertIn("cut short", dc.describe(result))

    def test_a_different_build_is_not_called_damaged(self):
        other = self.write("custom.iso", build_xdvdfs(files(seed=99)))
        result = dc.check(other, releases=self.releases)
        self.assertEqual(result["state"], "different", result)
        self.assertIn("Customize SOFTDRINK", dc.describe(result))

    def test_not_a_disc_image(self):
        result = dc.check(self.write("junk.iso", b"\0" * 300_000), releases=self.releases)
        self.assertEqual(result["state"], "unreadable")
        self.assertIn("not a readable Xbox disc image", dc.describe(result))

    def test_all_files_resized_are_a_different_build(self):
        resized = {key: value + b"addition" for key, value in files().items()}
        result = dc.check(self.write("resized.iso", build_xdvdfs(resized)), releases=self.releases)
        self.assertEqual(result["state"], "different", result)
        self.assertGreater(result["differing_share"], 0)
        self.assertLessEqual(result["differing_share"], 1)

    def test_the_shipped_list_holds_the_v0_8_release(self):
        discs = dc.load_releases()
        v08 = next(d for d in discs if d["name"] == "SOFTDRINK 2K28 v0.8")
        self.assertEqual(v08["image_sha256"], V08_SHA256)
        self.assertEqual(v08["image_size"], 6_335_561_728)
        self.assertEqual(len(v08["files"]), 20)
        for name, record in v08["files"].items():
            self.assertEqual(len(record["chunks"]), max(1, -(-record["size"] // v08["chunk"])), name)

    def test_published_memory_editions_are_identifiable_from_their_game_files(self):
        catalog = dc.load_releases()
        editions = [
            "SOFTDRINK 2K28 v0.9",
            "SOFTDRINK 2K28 v0.9 (64 MB experimental)",
            # b81 owner pass (review re-check): the 11/18 build's "SOFTDRINK 2K28 v0.10" entry is gone; the v0.10 release
            # step added the final release's entry (--make-entry on the release disc)
            "SOFTDRINK 2K28 v0.10",
            "SOFTDRINK 2K28 v0.10 LITE",
            # hotfix 81.1: the v0.10.1 release step added its four records
            "SOFTDRINK 2K28 v0.10.1",
            "SOFTDRINK 2K28 v0.10.1 LITE",
            "SOFTDRINK 2K28 v0.10.1 Redskins",
            "SOFTDRINK 2K28 v0.10.1 Redskins LITE",
        ]
        by_name = {record["name"]: record for record in catalog}
        self.assertEqual(len({by_name[name]["image_sha256"] for name in editions}), len(editions))
        for name in editions:
            with self.subTest(edition=name):
                image = by_name[name]
                entries = {key.lower(): mock.Mock(size=file["size"], path=key,
                                                  attributes=0x10 if key == "vc_53450030" else 0x80)
                           for key, file in image["files"].items()}
                hashes = {key.lower(): (file["sha256"], file["chunks"], file["size"])
                          for key, file in image["files"].items()}
                matches = [record["name"] for record in catalog
                           if dc._compare(record, None, image["image_size"], 0, entries,
                                          hashes, None)["state"] == "matches"]
                self.assertEqual(matches, [name])

    def test_the_command_line_exit_code(self):
        with mock.patch.object(dc, "load_releases", return_value=self.releases), \
                mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.assertEqual(dc.main([str(self.release)]), 0)
            other = self.write("custom2.iso", build_xdvdfs(files(seed=3)))
            self.assertEqual(dc.main([str(other)]), 1)


class SameNamesReleaseTests(unittest.TestCase):
    """b780: v0.8 and v0.9 have the same 20 file names. The check used to pick the release by name overlap alone, so
    the tie went to the first record (v0.8) and every v0.9 disc read as "damaged" (default.xbe size, vc_53450030)."""

    V09_ENTRY = REPO / "tests/fixtures/nfl2k5_softdrink_v09_disc_entry.json"   # ship10's record of the v0.9 disc

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.chunk = mock.patch.object(dc, "CHUNK", 512 << 10)
        self.chunk.start()
        self.old_image = self.root / "old.xiso.iso"
        self.new_image = self.root / "new.xiso.iso"
        self.old_image.write_bytes(build_xdvdfs(files()))
        self.new_image.write_bytes(build_xdvdfs(files(seed=5)))          # every name and size the same
        self.old = dc.make_entry("Old release", self.old_image)
        self.new = dc.make_entry("New release", self.new_image)

    def tearDown(self):
        self.chunk.stop()
        self.dir.cleanup()

    def test_each_disc_matches_its_own_release_whatever_the_record_order(self):
        self.assertEqual(set(self.old["files"]), set(self.new["files"]))
        self.assertEqual(self.old["image_size"], self.new["image_size"])
        for releases in ([self.old, self.new], [self.new, self.old]):
            for image, name in ((self.old_image, "Old release"), (self.new_image, "New release")):
                result = dc.check(image, releases=releases)
                self.assertEqual((result["state"], result["release"]), ("matches", name), result)

    def test_a_damaged_new_disc_is_damaged_against_the_new_release(self):
        blob = bytearray(self.new_image.read_bytes())
        at = bytes(blob).index(files(seed=5)["big.bin"][:4096]) + 700_000
        blob[at:at + 64] = bytes(64)
        bad = self.root / "bad.iso"
        bad.write_bytes(bytes(blob))
        for releases in ([self.old, self.new], [self.new, self.old]):
            result = dc.check(bad, releases=releases)
            self.assertEqual((result["state"], result["release"]), ("damaged", "New release"), result)
            self.assertEqual([d["file"] for d in result["differing"]], ["big.bin"])

    def test_padding_of_another_release_does_not_mask_matching_game_files(self):
        old_with_padding = self.root / "old-padded.iso"
        old_with_padding.write_bytes(self.old_image.read_bytes() + bytes(2048))
        older = dc.make_entry("Padded old release", old_with_padding)
        damaged = self.root / "damaged-new-padded.iso"
        blob = bytearray(self.new_image.read_bytes())
        blob[blob.index(files(seed=5)["big.bin"][:4096]) + 17] ^= 0xFF
        damaged.write_bytes(blob + bytes(2048))
        checked = dc.check(damaged, releases=[older, self.new])
        self.assertEqual((checked["state"], checked["release"]), ("damaged", "New release"))

    def test_the_real_v0_9_record_outranks_v0_8_for_a_v0_9_disc(self):
        """The shipped v0.8 record and ship10's v0.9 record share all 20 names; without reading a disc, a v0.9 image's
        files (sizes and hashes from its record) rank v0.9 first, whole or with one damaged file."""
        v08 = next(d for d in dc.load_releases() if d["name"] == "SOFTDRINK 2K28 v0.8")
        v09 = json.loads(self.V09_ENTRY.read_text(encoding="utf-8"))
        self.assertEqual(set(v08["files"]), set(v09["files"]))
        entries = {k.lower(): mock.Mock(size=v["size"], path=k, attributes=0x10 if k == "vc_53450030" else 0x80)
                   for k, v in v09["files"].items()}
        for damaged in (None, "big_file"):
            hashed = {k.lower(): (v["sha256"], list(v["chunks"]), v["size"]) for k, v in v09["files"].items()}
            if damaged:
                name = max(v09["files"], key=lambda k: v09["files"][k]["size"])
                digest, chunks, size = hashed[name.lower()]
                hashed[name.lower()] = ("0" * 64, ["0" * len(chunks[0])] + chunks[1:], size)
            ranked = []
            for order, record in enumerate([v08, v09]):
                result = dc._compare(record, None, v09["image_size"], 0, entries, dict(hashed), None)
                ranked.append((dc._rank(result, record, v09["image_size"], order), result))
            best = max(ranked, key=lambda item: item[0])[1]
            self.assertEqual(best["release"], "SOFTDRINK 2K28 v0.9")
            self.assertEqual(best["state"], "damaged" if damaged else "matches")


class RetailDiscTests(unittest.TestCase):
    """b81 ED1 (edwards rehearsal, 11/21): Check my SOFTDRINK disc on the clean retail USA disc (7b4b493b) said "This
    disc's game files differ from SOFTDRINK 2K28 v0.9 (64 MB experimental) ... use Install SOFTDRINK 2K28 with your
    clean disc" instead of saying it is the retail disc. A disc whose default.xbe is the retail executable cannot be
    any SOFTDRINK release (the mod is native code in that file), so it is compared with the retail disc's own record."""

    RETAIL_IMAGE_SHA256 = "7b4b493b9492ecfb353ae97c7243210c8dd4fe1601eb34549eea67ad6ee68bc9"

    @staticmethod
    def disc() -> dict[str, bytes]:
        """As on the retail disc, the large pack comes after default.xbe (files are laid out by name here)."""
        base = files(seed=21)
        return {"default.xbe": base["default.xbe"], "small.txt": base["small.txt"], "vc.bin": base["big.bin"]}

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.chunk = mock.patch.object(dc, "CHUNK", 512 << 10)
        self.chunk.start()
        self.retail_image = self.root / "retail.xiso.iso"
        self.retail_image.write_bytes(build_xdvdfs(self.disc()))
        self.release_image = self.root / "release.xiso.iso"
        mod = self.disc()
        mod["default.xbe"] = mod["default.xbe"] + b"native code"      # a release: grown executable, same packs
        self.release_image.write_bytes(build_xdvdfs(mod))
        self.retail = [dc.make_entry("Retail test disc", self.retail_image)]
        self.releases = [dc.make_entry("Test release", self.release_image)]

    def tearDown(self):
        self.chunk.stop()
        self.dir.cleanup()

    def test_a_clean_retail_disc_is_named_as_retail(self):
        result = dc.check(self.retail_image, releases=self.releases, retail=self.retail)
        self.assertEqual((result["state"], result["reference"], result["release"]),
                         ("matches", "retail", "Retail test disc"), result)
        text = dc.describe(result)
        self.assertIn("retail ESPN NFL 2K5 disc", text)
        self.assertIn("not a SOFTDRINK 2K28 disc", text)
        self.assertIn("Install SOFTDRINK 2K28", text)
        self.assertNotIn("Test release", text)
        self.assertNotIn("Customize SOFTDRINK", text)
        self.assertNotIn("—", text)
        raw = self.root / "retail-raw.iso"
        write_xdvdfs(raw, self.disc(), base_offset=0x18300000)       # a redump-style dump of the same disc
        self.assertEqual(dc.check(raw, releases=self.releases, retail=self.retail)["reference"], "retail")

    def offset(self, name: str) -> int:
        import os
        fd = os.open(self.retail_image, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            base, entries = dc._entries(fd, os.fstat(fd).st_size)
        finally:
            os.close(fd)
        return base + entries[name].sector * 2048

    def test_a_damaged_retail_dump_is_compared_with_retail(self):
        blob = bytearray(self.retail_image.read_bytes())
        start = self.offset("vc.bin")
        blob[start + (1 << 20) + 5] ^= 0xFF          # one byte inside the third 512 KiB piece of vc.bin
        bad = self.root / "retail-bad.iso"
        bad.write_bytes(bytes(blob))
        result = dc.check(bad, releases=self.releases, retail=self.retail)
        self.assertEqual((result["state"], result["reference"]), ("damaged", "retail"), result)
        self.assertEqual([d["file"] for d in result["differing"]], ["vc.bin"])
        text = dc.describe(result)
        self.assertIn("retail ESPN NFL 2K5 disc", text)
        self.assertIn("vc.bin differs at 1.0-1.5 MiB", text)
        self.assertNotIn("Test release", text)
        cut = self.root / "retail-cut.iso"
        cut.write_bytes(self.retail_image.read_bytes()[:start + 700_000])
        result = dc.check(cut, releases=self.releases, retail=self.retail)
        self.assertEqual((result["state"], result["reference"]), ("damaged", "retail"), result)
        self.assertIn("retail ESPN NFL 2K5 disc", dc.describe(result))

    def test_a_softdrink_disc_is_still_compared_with_the_releases(self):
        result = dc.check(self.release_image, releases=self.releases, retail=self.retail)
        self.assertEqual((result["state"], result["reference"], result["release"]),
                         ("matches", "release", "Test release"), result)
        custom = self.disc()
        custom["default.xbe"] = custom["default.xbe"] + b"other code"   # a Customize build: not retail, not the release
        result = dc.check(self.write("custom.iso", build_xdvdfs(custom)), releases=self.releases, retail=self.retail)
        self.assertEqual((result["reference"], result["release"]), ("release", "Test release"), result)
        self.assertNotIn("retail ESPN NFL 2K5 disc", dc.describe(result))

    def write(self, name: str, blob: bytes) -> Path:
        path = self.root / name
        path.write_bytes(blob)
        return path

    @staticmethod
    def with_updaters(disc: dict[str, bytes]) -> dict[str, bytes]:
        """The two Xbox Live update programs every pressed disc carries (nfl2k5_disc_identity.OPTIONAL_FILES)."""
        return {**disc, "update.xbe": b"XBEH update " * 300, "dashupdate.xbe": b"XBEH dash " * 900}

    def test_a_retail_dump_without_the_dashboard_updaters_is_a_clean_retail_copy(self):
        """b81 ED1 review F2: the Studio treats update.xbe and dashupdate.xbe as optional (present on a pressed disc,
        absent from plenty of good dumps or replaced by a small stand-in; 2K5 Mod Studio does not read them, the game
        only in its Xbox Live code) and Install accepts images without them. Check Disc told such a dump "Make a new
        copy of your disc". Missing or resized, one or both: still a clean retail copy, the file is named, and nothing
        tells the user to dump again. (A same-size CHANGED updater is a difference: see the next test.)"""
        full = self.with_updaters(self.disc())
        record = [dc.make_entry("Retail test disc", self.write("retail-full.iso", build_xdvdfs(full)))]
        trimmed = {
            "without dashupdate.xbe": {k: v for k, v in full.items() if k != "dashupdate.xbe"},
            "without update.xbe": {k: v for k, v in full.items() if k != "update.xbe"},
            "without both": {k: v for k, v in full.items() if k not in ("update.xbe", "dashupdate.xbe")},
            "with a shortened dashupdate.xbe": {**full, "dashupdate.xbe": full["dashupdate.xbe"][:2048]},
            "with a stand-in update.xbe": {**full, "update.xbe": b"XBEH stub"},
        }
        for label, disc in trimmed.items():
            with self.subTest(label):
                image = self.write(label.replace(" ", "-") + ".iso", build_xdvdfs(disc))
                result = dc.check(image, releases=self.releases, retail=record)
                self.assertEqual((result["state"], result["reference"]), ("matches", "retail"), result)
                self.assertEqual((result["missing"], result["differing"], result["cut_short"]), ([], [], []), result)
                named = sorted(o["file"] for o in result["optional"])
                self.assertEqual(named, sorted(set(full) - set(disc)) or
                                 sorted(k for k in disc if disc[k] != full[k]), result)
                text = dc.describe(result)
                self.assertTrue(text.startswith("This image is the retail ESPN NFL 2K5 disc (USA)"), text)
                self.assertNotIn("new copy", text)
                self.assertNotIn("damaged", text)
                self.assertIn("Install SOFTDRINK 2K28", text)
                for name in named:
                    self.assertIn(name, text)
                self.assertIn("Xbox Live code", text)
                self.assertNotIn("neither the game", text)                   # review re-check R1: the game does use it
                with mock.patch.object(dc, "load_retail", return_value=record), \
                        mock.patch.object(dc, "load_releases", return_value=self.releases), \
                        mock.patch("sys.stdout"), mock.patch("sys.stderr"):
                    self.assertEqual(dc.main([str(image)]), 0)               # the command line says "matches"
        # a game file that matters is still a problem, and the optional one is still only a note
        bad = {k: v for k, v in full.items() if k not in ("dashupdate.xbe", "small.txt")}
        result = dc.check(self.write("retail-no-small.iso", build_xdvdfs(bad)), releases=self.releases, retail=record)
        self.assertEqual((result["state"], result["reference"], result["missing"]), ("different", "retail", ["small.txt"]))
        self.assertEqual([o["file"] for o in result["optional"]], ["dashupdate.xbe"])
        text = dc.describe(result)
        self.assertIn("Make a new copy of your disc", text)
        self.assertIn("- small.txt is missing.", text)
        self.assertNotIn("- dashupdate.xbe is missing.", text)
        self.assertIn("dashupdate.xbe", text)

    def test_a_release_disc_without_the_dashboard_updaters_still_matches_its_release(self):
        """The same rule for the released discs (v0.8, v0.9 and later): a SOFTDRINK disc installed from a dump that had
        no dashboard updaters has none either. It matches its release; the missing updater is named, nothing else."""
        mod = self.with_updaters(self.disc())
        mod["default.xbe"] = mod["default.xbe"] + b"native code"
        release = [dc.make_entry("Test release", self.write("release-full.iso", build_xdvdfs(mod)))]
        for gone in (("dashupdate.xbe",), ("update.xbe", "dashupdate.xbe")):
            with self.subTest(gone=gone):
                disc = {k: v for k, v in mod.items() if k not in gone}
                result = dc.check(self.write("release-" + "-".join(gone) + ".iso", build_xdvdfs(disc)),
                                  releases=release, retail=self.retail)
                self.assertEqual((result["state"], result["reference"], result["release"]),
                                 ("matches", "release", "Test release"), result)
                self.assertEqual(sorted(o["file"] for o in result["optional"]), sorted(gone))
                text = dc.describe(result)
                self.assertIn("matches Test release", text)
                self.assertIn("Xbox dashboard updater", text)
                self.assertNotIn("Install the game again", text)
                self.assertNotIn("differ", text)
        # a damaged game file next to a missing updater is still damaged, against the release
        disc = {k: v for k, v in mod.items() if k != "dashupdate.xbe"}
        disc["vc.bin"] = disc["vc.bin"][:100] + b"\xff" + disc["vc.bin"][101:]
        result = dc.check(self.write("release-bad.iso", build_xdvdfs(disc)), releases=release, retail=self.retail)
        self.assertEqual((result["state"], [d["file"] for d in result["differing"]]), ("damaged", ["vc.bin"]), result)

    def test_a_changed_updater_of_the_same_size_is_a_difference(self):
        """b81 ED1 review re-check R1: a same-size updater with changed bytes is not a trimmed dump (no dump tool does
        that); it is damage or a deliberate change, and the game's Xbox Live code can restart the console into
        d:\\dashupdate.xbe (retail 0x1C1B2, reached only from the XONLINE library at 0x4ABBF0: it reads the version of
        d:\\dashupdate.xbe, then of y:\\xboxdash.xbe and y:\\XODash\\xonlinedash.xbe, and when either is missing or
        older calls 0x1BDF9, which reboots into the updater through 0x1BC1D / HalReturnToFirmware). So it is reported
        as a difference, against retail and against a release, with a plain note on what the file is."""
        full = self.with_updaters(self.disc())
        record = [dc.make_entry("Retail test disc", self.write("retail-full2.iso", build_xdvdfs(full)))]
        mod = dict(full, **{"default.xbe": full["default.xbe"] + b"native code"})
        release = [dc.make_entry("Test release", self.write("release-full2.iso", build_xdvdfs(mod)))]
        for reference, base, records in (("retail", full, dict(releases=self.releases, retail=record)),
                                         ("release", mod, dict(releases=release, retail=self.retail))):
            for name in ("dashupdate.xbe", "update.xbe"):
                with self.subTest(reference=reference, file=name):
                    changed = dict(base)
                    changed[name] = changed[name][:100] + b"\xff" + changed[name][101:]     # one byte, same size
                    result = dc.check(self.write(f"{reference}-{name}.iso", build_xdvdfs(changed)), **records)
                    self.assertEqual((result["state"], result["reference"]), ("damaged", reference), result)
                    self.assertEqual(([d["file"] for d in result["differing"]], result["optional"]), ([name], []))
                    text = dc.describe(result)
                    self.assertIn(f"- {name} differs at", text)
                    self.assertIn("Xbox Live code", text)
                    self.assertIn("If you did not change it yourself, make a new copy of your disc", text)
                    self.assertNotIn("neither the game", text)
                    if name == "dashupdate.xbe":
                        self.assertIn("restart the console into it when the console's own dashboard is missing or "
                                      "older than it", text)
                    with mock.patch.object(dc, "load_retail", return_value=records["retail"]), \
                            mock.patch.object(dc, "load_releases", return_value=records["releases"]), \
                            mock.patch("sys.stdout"), mock.patch("sys.stderr"):
                        self.assertEqual(dc.main([str(self.root / f"{reference}-{name}.iso")]), 1)

    def test_an_updater_the_image_ends_inside_is_named_once(self):
        """b81 ED1 re-check 2: a same-size updater the image ends inside is in "differing" and in "cut_short", and its
        note was printed once per list. One note per file, in the text and in the JSON result."""
        full = self.with_updaters(self.disc())       # laid out by name: dashupdate, default, small, update, vc
        record = [dc.make_entry("Retail test disc", self.write("retail-full3.iso", build_xdvdfs(full)))]
        mod = dict(full, **{"default.xbe": full["default.xbe"] + b"native code"})
        release = [dc.make_entry("Test release", self.write("release-full3.iso", build_xdvdfs(mod)))]
        for reference, image, records in (("retail", self.write("r3.iso", build_xdvdfs(full)),
                                           dict(releases=self.releases, retail=record)),
                                          ("release", self.write("m3.iso", build_xdvdfs(mod)),
                                           dict(releases=release, retail=self.retail))):
            with self.subTest(reference=reference):
                fd = os.open(image, os.O_RDONLY | getattr(os, "O_BINARY", 0))
                try:
                    base, entries = dc._entries(fd, os.fstat(fd).st_size)
                finally:
                    os.close(fd)
                cut = self.write(f"{reference}-cut-in-update.iso",
                                 image.read_bytes()[:base + entries["update.xbe"].sector * 2048 + 1000])
                result = dc.check(cut, **records)
                self.assertEqual((result["state"], result["reference"]), ("damaged", reference), result)
                self.assertIn("update.xbe", [d["file"] for d in result["differing"]])
                self.assertIn("update.xbe", [c["file"] for c in result["cut_short"]])
                text = dc.describe(result)
                self.assertIn("- update.xbe is cut short", text)
                self.assertEqual(text.count("update.xbe is an Xbox Live update program."), 1, text)   # the text: once
                self.assertEqual([n["file"] for n in result.get("updater_notes", [])], ["update.xbe"])  # the JSON: once
                self.assertEqual(json.loads(json.dumps(result))["updater_notes"], result["updater_notes"])

    def test_the_shipped_records_list_the_optional_files(self):
        """Every shipped record carries both updaters, so the rule above is what keeps a trimmed dump clean."""
        from mod_editor.core import nfl2k5_disc_identity as identity
        for record in dc.load_releases() + dc.load_retail():
            self.assertEqual({f.lower() for f in record["files"]} & identity.OPTIONAL_FILES, identity.OPTIONAL_FILES,
                             record["name"])
        self.assertEqual(dc.OPTIONAL_FILES, identity.OPTIONAL_FILES)

    def test_the_shipped_retail_record(self):
        from mod_editor.core import nfl2k5_disc_identity as identity
        records = dc.load_retail()
        self.assertEqual([r["name"] for r in records], ["ESPN NFL 2K5 (USA) retail disc"])
        retail = records[0]
        self.assertEqual((retail["image_sha256"], retail["image_size"], retail["partition_base"]),
                         (self.RETAIL_IMAGE_SHA256, identity.RETAIL_XISO_SIZE, 0))
        self.assertEqual(retail["files"]["default.xbe"]["sha256"], identity.RETAIL_XBE_SHA256)
        self.assertEqual(retail["files"]["vc_53450030/0"]["sha256"], identity.RETAIL_PACK0_SHA256)
        self.assertEqual({path: size for path, _offset, size in identity.RETAIL_LAYOUT},
                         {path: f["size"] for path, f in retail["files"].items() if path != "vc_53450030"})
        for name, record in retail["files"].items():
            self.assertEqual(len(record["chunks"]), max(1, -(-record["size"] // retail["chunk"])), name)
        # the retail record is never a release: the Build page's release name and the disc identity read load_releases
        releases = dc.load_releases()
        self.assertNotIn(retail["name"], [r["name"] for r in releases])
        self.assertNotIn(identity.RETAIL_XBE_SHA256, [r["files"]["default.xbe"]["sha256"] for r in releases])

    def test_the_real_retail_disc(self):
        import os
        image = os.environ.get("NFL2K5_RETAIL_XISO")
        if not image or not Path(image).is_file():
            self.skipTest("the retail USA disc image (NFL2K5_RETAIL_XISO) is absent")
        with mock.patch.object(dc, "CHUNK", 8 << 20):
            result = dc.check(image)
        self.assertEqual((result["state"], result["reference"], result["release"]),
                         ("matches", "retail", "ESPN NFL 2K5 (USA) retail disc"), result)
        text = dc.describe(result)
        self.assertTrue(text.startswith("This image is the retail ESPN NFL 2K5 disc (USA)"), text)
        self.assertNotIn("SOFTDRINK 2K28 v0.9", text)


if __name__ == "__main__":
    unittest.main()
