"""ESPN 25th Anniversary mode is called NFL Moments: every text in its own place, nothing else touched."""
import os
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest

from mod_editor.core import mod_build, nfl2k5_moments_name as name, platform_compat
from tests.mod_editor.test_nfl2k5_espn25_more_moments import outer_image, retail_available


def _u16(text):
    return text.encode("utf-16le")


def situation(title=name.TITLE[0]):
    """A small moments file: the list chunk, then a page chunk with the title in the retail room."""
    room = 2 * len(name.TITLE[0]) + 2
    page = bytes(64) + _u16(title).ljust(room, b"\0") + b"\xff\xff" * 20
    return (b"SITU" + struct.pack("<2I", 256, 25) + bytes(20) + bytes(256)
            + b"MRKS" + struct.pack("<I", len(page)) + bytes(24) + page)


def manual():
    return b"MANU" + bytes(28) + _u16("and " + name.MANUAL[2][1] + ". " + name.MANUAL[0][1] + "x" + name.MANUAL[1][1]) + bytes(64)


def disc(folder, situ, manu):
    """A pack 0 with an archive table and the two files, not at their retail places."""
    files, at, body = [], 0x800, bytearray(0x800)
    for identity, raw in ((name.SITUATION_ID, situ), (0x1234, b"other"), (name.MANUAL_ID, manu)):
        files.append((identity, len(raw), at // 0x800))
        body += raw.ljust(-(-len(raw) // 0x800) * 0x800, b"\0")
        at = len(body)
    struct.pack_into("<3I", body, 0, len(files), 0, 1)
    for i, row in enumerate(files):
        struct.pack_into("<3I", body, 12 + 36 * 4 + 12 * i, *row)
    path = Path(folder) / "disc.bin"
    path.write_bytes(b"\x77" * 512 + body)
    return path, {name.PACK0: SimpleNamespace(size=len(body), byte_offset=512)}


class DiscTests(unittest.TestCase):
    def apply(self, path, entries):
        fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
        try:
            return name.apply_disc(fd, entries, platform_compat.pwrite), name.disc_status(fd, entries)
        finally:
            os.close(fd)

    def test_the_page_title_and_the_manual_are_written_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path, entries = disc(folder, situation(), manual())
            before = path.read_bytes()
            receipt, state = self.apply(path, entries)
            after = path.read_bytes()
            self.assertEqual((receipt["before"], receipt["after"], state), ("retail", "applied", "applied"))
            self.assertEqual([row["label"] for row in receipt["written"]],
                             ["list_title", "manual_title", "manual_heading", "manual_welcome"])
            self.assertEqual(len(before), len(after))
            self.assertIn(_u16("NFL MOMENTS") + b"\0\0", after)
            self.assertNotIn(_u16("nniversary"), after)
            self.assertNotIn(_u16("ANNIVERSARY"), after)
            again, _state = self.apply(path, entries)
            self.assertEqual((again["before"], again["written"], path.read_bytes()), ("applied", [], after))

    def test_a_title_somebody_edited_stays(self):
        with tempfile.TemporaryDirectory() as folder:
            path, entries = disc(folder, situation("MY GREAT GAMES"), manual())
            receipt, state = self.apply(path, entries)
            self.assertEqual((receipt["left_alone"], state), (["list_title"], "applied"))
            self.assertIn(_u16("MY GREAT GAMES"), path.read_bytes())

    def test_the_manual_texts_keep_their_length(self):
        for label, old, new in name.MANUAL:
            self.assertEqual(len(old), len(new), label)

    def test_the_moments_checks_read_the_retail_title(self):
        retail = situation()
        room = 2 * len(name.TITLE[0]) + 2
        ours = retail.replace(_u16(name.TITLE[0]) + b"\0\0", _u16(name.TITLE[1]).ljust(room, b"\0"))
        self.assertNotEqual(ours, retail)
        self.assertEqual(name.retail_title(ours), retail)
        self.assertEqual(name.retail_title(retail), retail)
        self.assertEqual(name.retail_title(b"short"), b"short")

    @unittest.skipUnless(retail_available(), "user-owned USA disc folder absent")
    def test_the_retail_moments_file_is_still_recognised(self):
        from mod_editor.core import nfl2k5_espn25_more_moments as moments
        with outer_image() as archive:
            entry = archive.entries[moments.SITU_OUTER]
            situ = archive.read(entry.virtual_offset, entry.size)
        room = 2 * len(name.TITLE[0]) + 2
        at = name._title_at(situ, name.TITLE[0])
        ours = situ[:at] + name._fixed(name.TITLE[1], room) + situ[at + room:]
        self.assertNotEqual(moments.sha(ours), moments.RETAIL_SITU_SHA256)
        self.assertEqual(moments.sha(name.retail_title(ours)), moments.RETAIL_SITU_SHA256)


@unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE"), "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class ExecutableTests(unittest.TestCase):
    def test_six_texts_in_their_own_places(self):
        retail = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        patched, receipt = name.apply(retail)
        self.assertEqual((name.status(retail), name.status(patched), len(patched)), ("retail", "applied", len(retail)))
        self.assertEqual(receipt["sites"], [site[0] for site in name.XBE_SITES])
        for text in ("ESPN25th Anniversary", "ESPN 25th Anniversary"):
            self.assertNotIn(_u16(text), patched)
        self.assertEqual(patched.count(_u16("NFL Moments") + b"\0\0"), 4)
        self.assertIn(_u16("Played an NFL Moment") + b"\0\0", patched)
        for internal in ("espn_25_anniversary", "espn_25_anniversary_select"):      # the game looks its pages up by these
            self.assertEqual(patched.count(_u16(internal)), retail.count(_u16(internal)))
        self.assertEqual(name.apply(patched)[0], patched)

    def test_a_disc_with_our_earlier_words_gets_the_new_ones(self):
        patched = name.apply(Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes())[0]
        at, room = patched.find(_u16("Played an NFL Moment")), 84
        earlier = patched[:at] + name._fixed("Entered an NFL Moment", room) + patched[at + room:]
        self.assertEqual(name.status(earlier), "partial")
        self.assertEqual(name.apply(earlier)[0][at:at + room], patched[at:at + room])

    def test_an_edited_text_stays_and_is_named(self):
        payload = bytearray(Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes())
        at = payload.find(_u16("ESPN25th Anniversary"))
        payload[at:at + 8] = _u16("Best")
        patched, receipt = name.apply(bytes(payload))
        self.assertEqual((receipt["left_alone"], receipt["status"]), (["game_modes_entry"], "applied"))
        self.assertEqual(patched[at:at + 40], bytes(payload[at:at + 40]))


class BuildTests(unittest.TestCase):
    def test_every_update_of_a_released_disc_brings_it(self):
        self.assertIn(("moments_name", "every"), {(step, when) for step, when, *_ in mod_build.V09_UPDATE_TRUTH})


if __name__ == "__main__":
    unittest.main()
