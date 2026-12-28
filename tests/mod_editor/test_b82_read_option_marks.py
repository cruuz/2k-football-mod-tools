"""b82: "Read option mesh controls" and the marks at the players (the name label, the energy bars) know each other: in either
order, added to a finished program that has the other one, and applied again. Any other change there is still foreign.
Needs the retail executable and, for the marks' scenes, the retail disc (``NFL2K5_RETAIL_XISO``); both are only read.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_broadcast_look as look, nfl2k5_camera as camera, nfl2k5_field_bars_look as bars  # noqa: E402
from mod_editor.core import nfl2k5_kick_meter_2026 as kick, nfl2k5_player_marker_look as marks  # noqa: E402
from mod_editor.core import nfl2k5_read_option_runtime as controls, nfl2k5_screen_hooks as screen  # noqa: E402
from mod_editor.core import nfl2k5_throw_tuning as tt, nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

PROGRAM = Path(os.getenv("NFL2K5_GAME_DIR", ROOT / "extracted/ESPN NFL 2K5 (USA)")) / "default.xbe"
DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso"))


def reseal(payload):
    out = bytearray(payload)
    for section in controls._sections(out):
        out[section.header_offset + 36:section.header_offset + 56] = controls.section_digest(out, section)
    return bytes(out)


@unittest.skipUnless(PROGRAM.is_file() and DISC.is_file(), "The retail USA executable and disc image are required")
class ReadOptionAndMarks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, _ = space.apply(PROGRAM.read_bytes(), tuple(camera.REQUESTS) + tuple(controls.REQUESTS) + tuple(screen.REQUESTS), scaleout=True)
        with look._archive(DISC) as archive:
            cls.scenes = look._bundle(archive)[1]
        cls.label_first = cls.put_controls(cls.put_marks(cls.base))
        cls.controls_first = cls.put_marks(cls.put_controls(cls.base))

    @classmethod
    def put_marks(cls, payload):
        return look.apply_xbe(payload, "player_marker_look", cls.scenes)[0]

    @staticmethod
    def put_controls(payload, **options):
        return controls.apply(payload, **options)[0]

    def states(self, payload):
        return controls.status(payload), marks.status(payload)

    def test_either_order_gives_the_same_program_and_both_are_read_as_applied(self):
        self.assertEqual(self.states(self.label_first), ("applied", "applied"))
        self.assertEqual(self.states(self.controls_first), ("applied", "applied"))
        self.assertEqual(self.label_first, self.controls_first)

    def test_a_finished_program_with_one_of_them_offers_the_other(self):
        labelled = self.put_marks(self.base)
        self.assertEqual(self.states(labelled), ("retail", "applied"))
        self.assertEqual(self.states(self.put_controls(self.base)), ("applied", "retail"))
        self.assertEqual(tt._grown_status_fields(labelled)["read_option_runtime"], "retail")      # what the Build page reads

    def test_applied_again_nothing_moves(self):
        again, receipt = controls.apply(self.label_first)
        self.assertEqual((again, receipt["status"]), (self.label_first, "already_applied"))
        payload, receipt = look.apply_xbe(self.put_controls(self.base), "player_marker_look", self.scenes)
        self.assertEqual(look.apply_xbe(payload, "player_marker_look", receipt["scenes"])[0], payload)
        self.assertIsNotNone(controls.read_settings(self.label_first))

    def test_the_diagnostic_and_the_screen_hooks_go_along(self):
        for order in ((self.put_marks, lambda p: self.put_controls(p, diagnostic=True), lambda p: screen.apply(p)[0]),
                      (lambda p: screen.apply(p)[0], lambda p: self.put_controls(p, diagnostic=True), self.put_marks)):
            out = self.base
            for step in order:
                out = step(out)
            self.assertEqual((*self.states(out), screen.status(out)), ("applied", "applied", "applied"))

    def test_over_the_older_kick_meter_too(self):
        out = self.put_marks(self.put_controls(kick.apply_xbe(self.base)[0]))
        self.assertEqual(self.states(out), ("applied", "applied"))

    def test_any_other_change_in_those_functions_is_still_foreign(self):
        for start, payload in ((0xF97F0, self.label_first), (0xFA0B0, self.label_first), (0xF97F0, self.base), (0xFA0B0, self.base)):
            with self.subTest(hex(start)):
                out = bytearray(payload)
                out[XbeImage(payload).offset(start + 40, 1)] ^= 1
                self.assertEqual(controls.status(reseal(out)), "foreign")
        half = bytearray(self.base)      # one redrawn function alone is not the marks
        code = bars.program()[0xFA0B0]
        at = XbeImage(self.base).offset(0xFA0B0, len(code))
        half[at:at + len(code)] = code
        self.assertEqual(controls.status(reseal(half)), "foreign")


if __name__ == "__main__":
    unittest.main()
