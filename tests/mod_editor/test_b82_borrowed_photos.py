"""Nobody of the 2026 roster shows another man's 2004 photo on a disc without the league artwork.

    python3 -m pytest -q tests/mod_editor/test_b82_borrowed_photos.py

The discs are only read; what the step writes is kept in memory. NFL2K5_BORROWED_DISC: also a finished disc with the 2026 roster.
"""
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]

from mod_editor.core import nfl2k5_modern_coaches as coaches, nfl2k5_real_portraits as rp, nfl2k5_roster_records as rr, nfl2k5_rookie_faces as rf

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_DISC") or "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso")
FINISHED = Path(os.environ.get("NFL2K5_BORROWED_DISC") or "/nowhere")
REAL = rr._outer_image()


class Overlay:
    """A disc whose writes stay in memory, and which has no copied portrait bank yet."""

    def __init__(self, path, kept):
        self.disc, self.kept = REAL(path, writable=False), kept

    def __enter__(self):
        self.archive = self.disc.__enter__()
        self.entries = [e for e in self.archive.entries if e.name_id != rf.name_id(rf.RECORD_NAME)]
        return self

    def __exit__(self, *what):
        return self.disc.__exit__(*what)

    def read(self, at, size):
        data = bytearray(self.archive.read(at, size))
        for start, new in self.kept.items():
            low, high = max(start, at), min(start + len(new), at + size)
            if low < high:
                data[low - at:high - at] = new[low - start:high - start]
        return bytes(data)

    def write(self, at, data):
        self.kept[at] = bytes(data)
        return len(data)


def man(first, last, month, day, photo, pool="primary"):
    values = {"photo_id": photo, "birth_month": month, "birth_day": day}
    return SimpleNamespace(first=first, last=last, pool=pool, offset=0, record=SimpleNamespace(values=values, get=values.get))


@unittest.skipUnless(RETAIL.is_file(), "needs the original disc")
class Borrowed(unittest.TestCase):
    def run_step(self, disc, kept, roster=None):
        """The step on `disc` as the output and the original as the source; `roster` stands for the output's own."""
        real, target = rp._main_roster, str(disc) + " (output)"
        opened = lambda path, writable=False: Overlay(disc, kept) if path == target else REAL(path, writable=False)
        main = lambda archive: (None, SimpleNamespace(players=roster)) if roster and isinstance(archive, Overlay) else real(archive)
        with mock.patch.object(rr, "_outer_image", lambda: opened), mock.patch.object(rp, "_main_roster", main):
            return rp.replace_borrowed(target, RETAIL)

    def setUp(self):
        with REAL(str(RETAIL), writable=False) as archive:
            read, self.place = rp._slots(archive)
            self.men = [p for p in rp._main_roster(archive)[1].players if p.pool == "primary" and read(int(p.record.values["photo_id"]))]
            self.old = {int(p.record.values["photo_id"]): read(int(p.record.values["photo_id"])) for p in self.men[:6]} | {210: read(210)}
            self.blank = coaches.fallback_portrait_span(archive, self.old[210][:rf.SPAN])

    def test_each_kind_of_man(self):
        stays, own, borrows, painted = (int(p.record.values["photo_id"]) for p in self.men[:4])
        who = self.men[0]
        roster = [man(who.first, who.last, *rp._person(who)[2:], stays), man("Brett", "Thorson", 1, 6, own), man("New", "Man", 2, 3, borrows),
                  man("Dexter", "Lawrence", 11, 12, 210), man("Painted", "Man", 4, 5, painted), man("Has", "None", 4, 5, rp.NO_PHOTO_REFRESH),
                  man("In", "Reserve", 4, 5, int(self.men[4].record.values["photo_id"]), pool="secondary")]
        art = {self.place(painted): b"the league artwork".ljust(rf.SLOT, b"\0")}
        kept = dict(art)
        out = self.run_step(RETAIL, kept, roster)
        self.assertEqual((out["status"], out["slots"], out["own_photo"], out["no_photo"]), ("applied", 3, ["Brett Thorson"], 2))
        self.assertTrue(out["user_notes"][0].startswith("2 players show no photo"))
        self.assertEqual(set(kept), {self.place(p) for p in (own, borrows, 210, painted)})
        self.assertEqual(kept[self.place(painted)], art[self.place(painted)])
        self.assertEqual(kept[self.place(210)][:len(self.blank)], self.blank)
        for photo in (own, borrows, 210):                      # the slot keeps its name and length: the game finds it as before
            slot = kept[self.place(photo)]
            self.assertEqual((len(slot), rf.slot_name(slot)), (rf.SLOT, f"{photo:04d}"))
        (indices, palette), = [face for pid, face in rp.faces() if pid == 31114]
        self.assertEqual(kept[self.place(own)], rf.make_slot(self.old[own], f"{own:04d}", indices, palette))
        self.assertEqual(self.run_step(RETAIL, kept, roster)["status"], "nothing_to_do")

    def test_the_original_disc_keeps_every_photo(self):
        kept = {}
        self.assertEqual((self.run_step(RETAIL, kept)["status"], kept), ("nothing_to_do", {}))

    def test_a_disc_with_the_copied_bank_is_left_alone(self):
        with mock.patch.object(rf, "RECORD_NAME", rf.RETAIL_RECORD_NAME):
            self.assertEqual(rp.replace_borrowed(RETAIL, RETAIL, write=False)["status"], "bank_already_copied")

    @unittest.skipUnless(FINISHED.is_file(), "needs NFL2K5_BORROWED_DISC, a finished disc with the 2026 roster")
    def test_a_finished_disc(self):
        kept = {}
        out = self.run_step(FINISHED, kept)
        print(FINISHED.name, out["slots"], "slots, own photo:", out["own_photo"], "no photo:", out["no_photo"])
        self.assertEqual(len(kept), out["slots"])
        self.assertEqual(self.run_step(FINISHED, kept)["status"], "nothing_to_do")


if __name__ == "__main__":
    unittest.main()
