"""b81: on a 16:9 display the 3D picture is round, menus and HUD keep their bytes' worth, and v3 discs are upgraded."""
import struct
import unittest

from mod_editor.core import nfl2k5_widescreen as wide
from mod_editor.core import nfl2k5_widescreen_menus as menus
from tests.mod_editor import test_nfl2k5_widescreen_polish as polish


def v3(payload, aspect="16:9"):
    """The executable as betas up to 80 built it."""
    out = bytearray(payload)
    for (_label, at, _old, new) in wide._sites(payload, aspect, True):
        out[at:at + len(new)] = new
    for section in polish.strength._sections(bytes(out)):
        out[section.header_offset + 36:section.header_offset + 56] = polish.strength.section_digest(bytes(out), section)
    return bytes(out)


@unittest.skipUnless(polish.XBE.is_file(), "retail executable unavailable")
class ShapeTests(polish.RetailExecutionTests):
    @classmethod
    def setUpClass(cls):
        cls.retail = polish.XBE.read_bytes()
        cls.patched = {a: wide.apply(cls.retail, a)[0] for a in wide.ASPECTS}
        cls.older = {a: v3(cls.retail, a) for a in wide.ASPECTS}

    def picture(self, payload, setup, stamp=0, window=None):
        """(units of m00 to m11, the whole active camera) after the game's own camera set-up."""
        uc = self.load(payload)
        uc.mem_write(0xA6A9C4, bytes(4))                                  # 480i
        self.execute(uc, setup, ecx=self.SRC)
        uc.mem_write(self.SRC + wide.STAMP_OFFSET, struct.pack("<I", stamp))
        if window:
            uc.mem_write(self.SRC + 0x250, struct.pack("<2f", *window[:2]))
            uc.mem_write(self.SRC + 0x260, struct.pack("<2f", *window[2:]))
        active = self.activate(uc)
        m = struct.unpack_from("<16f", active)
        return abs(m[0] / m[5]), active

    def test_the_world_is_round(self):
        for aspect, display in wide.ASPECTS.items():
            pixel = display / 1.5                                         # width/height of a frame pixel on the display
            for name, window, retail_shape in (("whole picture", None, None), ("window", (60, 120, 260, 260), 640 / 448)):
                with self.subTest(aspect=aspect, view=name):
                    new, old = (self.picture(p[aspect], 0x66B20, window=window)[0] for p in (self.patched, self.older))
                    self.assertAlmostEqual(new / old, 48 / 55, places=5)
                    if window is None:
                        self.assertAlmostEqual(new * pixel, 1.0, delta=0.001)
                        self.assertAlmostEqual(old * pixel, 55 / 48, delta=0.001)

    def test_menus_diagrams_and_the_2d_layout_do_not_change(self):
        for aspect in wide.ASPECTS:
            for name, setup, stamp in (("2D", 0x66930, 0), ("menu 3D", 0x66B20, wide.STAMP_DIAGRAM), ("exempt", 0x66B20, wide.STAMP_NONE)):
                with self.subTest(aspect=aspect, view=name):
                    self.assertEqual(self.picture(self.patched[aspect], setup, stamp)[1], self.picture(self.older[aspect], setup, stamp)[1])

    def test_an_older_disc_is_upgraded_in_place(self):
        for aspect in wide.ASPECTS:
            with self.subTest(aspect=aspect):
                older = self.older[aspect]
                self.assertEqual((wide.status(older), wide.applied_aspect(older)), ("applied", aspect))
                self.assertTrue(wide.older_form(older, aspect))
                result, receipt = wide.apply(older, aspect)
                self.assertEqual(result, self.patched[aspect])
                self.assertEqual({e["label"] for e in receipt["edits"]} - {"constants", "code_cave"},
                                 {f"hud_project_{va:x}" for va in wide.HUD_PROJECT_CALLS} | {"pixel_camera", "sky_horizontal_lens"})
                self.assertFalse(wide.older_form(result, aspect))

    def test_the_menus_owner_survives_the_upgrade(self):
        older, _ = menus.apply(self.older["16:9"])
        result, _ = wide.apply(older)
        self.assertEqual((wide.status(result), menus.status(result)), ("applied", "applied"))
        self.assertEqual(result, menus.apply(self.patched["16:9"])[0])


# only the helpers of the widescreen test class are used here, not its tests
for _name in [n for n in dir(polish.RetailExecutionTests) if n.startswith("test_")]:
    if _name not in ShapeTests.__dict__:
        setattr(ShapeTests, _name, None)

if __name__ == "__main__":
    unittest.main()
