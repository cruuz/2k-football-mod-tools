"""Hotfix 81.1, Studio part (hf811): certificates, the Install page notes, the retired OLB row and the doctor.

- S2: the GitHub download adds certifi's certificate list to the system's own; the certificate words name the file and the
  button; that button is a real button while they show.
- S3/S4: the Install page names the internal drive and where the Redskins are; the retired "Keep Outside Linebackers"
  row is hidden from the start.
- The doctor compares with the release disc as built: Extra patch space, a ticked Modern jersey numbers box and the three
  folders of the release recipe are not "untried".
"""
from __future__ import annotations

import os
from pathlib import Path
import ssl
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build, nfl2k5_project_check as pc, softdrink_pack as sp, web_access  # noqa: E402


class Certificates(unittest.TestCase):
    def test_certifi_list_is_added_to_the_system_list(self):
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder) / "cacert.pem"
            bundle.write_text("")
            calls = []
            with mock.patch.object(web_access, "certifi_bundle", return_value=str(bundle)), \
                    mock.patch.object(ssl.SSLContext, "load_verify_locations", lambda self, *a, **k: calls.append(k or a)), \
                    mock.patch.object(ssl.SSLContext, "load_default_certs") as system:
                web_access.secure_context()
            self.assertTrue(system.called, "the system's own list stays")
            self.assertIn({"cafile": str(bundle)}, calls)

    def test_a_damaged_certifi_list_leaves_the_system_list(self):
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder) / "cacert.pem"
            bundle.write_text("-----BEGIN CERTIFICATE-----\nnot a certificate\n-----END CERTIFICATE-----\n")
            with mock.patch.object(web_access, "certifi_bundle", return_value=str(bundle)):
                self.assertIsInstance(web_access.secure_context(), ssl.SSLContext)

    def test_without_certifi_the_system_list_alone_is_used(self):
        calls = []
        with mock.patch.object(web_access, "certifi_bundle", return_value=None), \
                mock.patch.object(web_access, "system_bundle", return_value=None), \
                mock.patch.object(ssl.SSLContext, "load_verify_locations", lambda self, *a, **k: calls.append(k or a)):
            context = web_access.secure_context()
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertEqual([c for c in calls if isinstance(c, dict) and c.get("cafile")], [])

    def test_certifi_bundle_is_found_when_installed(self):
        try:
            import certifi
        except ImportError:
            self.skipTest("certifi is not installed in this Python")
        self.assertEqual(web_access.certifi_bundle(), certifi.where())

    def test_the_words_name_the_file_and_the_button(self):
        name = sp.EDITIONS[sp.FULL].file_name
        error = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))
        words = sp._plain(error, name)
        self.assertTrue(words.startswith(sp.CERTIFICATE_PROBLEM))
        self.assertIn(name, words)
        self.assertIn(sp.RELEASE_PAGE, words)
        self.assertIn('"I already have the file…"', words)
        self.assertIn("the .2k5patch file of your edition", sp._plain(error, "The list of releases"))

    def test_the_windows_runtime_and_the_requirements_pin_certifi(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("win_builder_hf811", ROOT / "packaging/windows/build_windows_installer.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        self.assertIn("certifi==2026.11.20", builder.WHEELS)
        self.assertEqual(builder.WHEEL_SHA256["certifi-2026.11.20-py3-none-any.whl"],
                         "7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f")
        self.assertIn("certifi==2026.11.20", (ROOT / "packaging/requirements-studio.txt").read_text().splitlines())


class Doctor(unittest.TestCase):
    def _release_plan(self):
        gate = next(g for g in pc.release_gates() if g["id"] == "softdrink")
        plan = mod_build.apply_preset(mod_build.BuildPlan("a.iso", "b.iso"), "softdrink_experimental")
        for key, value in gate["options"].items():
            if not isinstance(value, dict) and hasattr(plan, key):
                setattr(plan, key, value)
        return plan

    def test_extra_patch_space_and_ticked_numbers_are_what_the_release_built(self):
        plan = self._release_plan()
        plan.xbe_space = True            # Jovia's diagnostic: "Extra patch space: yours on; release builds off"
        plan.modern_numbers = True       # the Build tab's ticked box; the build reads it as "modern"
        plan.main_menu_film = "C:\\Users\\x\\film"
        plan.player_heads_bank = "C:\\Users\\x\\heads"
        plan.prospect_heads_bank = "C:\\Users\\x\\prospects"
        named = {item["option"] for item in pc.untested_options(plan, platform="linux")["options"]}
        self.assertFalse(named & {"xbe_space", "modern_numbers", "main_menu_film", "player_heads_bank", "prospect_heads_bank"},
                         named)

    def test_the_build_switches_extra_patch_space_on_like_the_doctor_says(self):
        self.assertTrue(pc._as_built({"season_cap": True})["xbe_space"])
        self.assertTrue(pc._as_built({"cpu_money_downs": "modern2"})["xbe_space"])
        self.assertTrue(pc._as_built({"momentum": 50})["xbe_space"])
        self.assertNotIn("xbe_space", pc._as_built({"cpu_money_downs": "retail", "momentum": 0}))

    def test_a_retail_numbers_choice_is_still_named(self):
        plan = self._release_plan()
        plan.modern_numbers = "retail"
        named = {item["option"] for item in pc.untested_options(plan, platform="linux")["options"]}
        self.assertIn("modern_numbers", named)


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_install_page_names_the_drive_and_the_redskins(self):
        from mod_editor.gui.home_qt import HomePage
        page = HomePage()
        self.assertIn("internal drive", page.drive_note.text())
        # 12/31: the note became the Keep Washington Redskins box under the editions, off at the start
        self.assertFalse(hasattr(page, "redskins_note"))
        self.assertEqual(page.redskins_box.text(), "Keep Washington Redskins")
        self.assertFalse(page.redskins_box.isChecked())
        self.assertIn("Redskins name and logo", page.redskins_help.text())

    def test_the_have_file_button_is_a_button_after_a_certificate_problem(self):
        from mod_editor.gui import softdrink_setup_qt as setup_qt
        from mod_editor.gui.home_qt import HomePage
        page = HomePage()
        setup = setup_qt.SoftdrinkSetup.__new__(setup_qt.SoftdrinkSetup)
        setup.page = page
        self.assertEqual(page.choose_file_button.objectName(), "linkButton")
        setup._problem(sp.CERTIFICATE_PROBLEM + ", so nothing was downloaded.")
        self.assertEqual(page.choose_file_button.objectName(), "")
        setup._problem("")
        self.assertEqual(page.choose_file_button.objectName(), "linkButton")

    def test_the_retired_outside_linebacker_row_is_hidden_from_the_start(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel(available={})
        keep = panel.position_pools_keep_olb_check
        self.assertFalse(keep.isChecked())
        self.assertTrue(keep.isHidden())
        self.assertTrue(keep.parentWidget().isHidden())


class BenchArithmetic(unittest.TestCase):
    """S1: the bench picture of 10H0 came out other than pinned on some computers, because a single colour's brightness
    went through BLAS (sdot), whose routine depends on the processor."""

    def test_luma_is_the_pinned_arithmetic_without_blas(self):
        import numpy as np
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        rng = np.random.default_rng(11)
        colours = rng.integers(0, 256, (4000, 3)).astype(np.float32) / 255.0
        for rgb in colours:
            p = rgb * kf.SIDELINE_LUMA                       # what the Haswell and Zen kernels compute
            self.assertEqual(kf._luma(rgb), np.float32((float(p[0]) + float(p[1])) + float(p[2])))
        plane = colours.reshape(40, 100, 3)
        want = (plane[..., 0] * kf.SIDELINE_LUMA[0] + plane[..., 1] * kf.SIDELINE_LUMA[1]) + plane[..., 2] * kf.SIDELINE_LUMA[2]
        self.assertTrue((kf._luma(plane) == want).all())
        self.assertEqual(kf._luma(plane).dtype, np.float32)

    def test_no_sideline_brightness_goes_through_blas_any_more(self):
        import re
        source = (ROOT / "mod_editor/core/nfl2k5_kit_fixes_2026.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"[^`]@ SIDELINE_LUMA", re.sub(r"``[^`]*``", "", source)), [])

    def test_a_build_page_build_keeps_a_bench_picture_its_computer_made_differently(self):
        import numpy as np
        from mod_editor.core import nfl2k5_uniform_art_2026 as U
        package = b"kit"
        row = {"big": {"before": "B", "sources": "S", "after": "A"}}
        made = np.zeros((128, 256, 4), np.uint8)
        with mock.patch.object(U, "_rebuild_field", return_value=(None, dict(written=[], already=0, kept=[]))), \
                mock.patch.object(U, "far_picture", return_value="atlas"), \
                mock.patch.object(U, "sha_rgba", side_effect=lambda a: "B" if isinstance(a, str) else "other"), \
                mock.patch.object(U, "far_sources", return_value={}), mock.patch.object(U, "sources_sha", return_value="S"), \
                mock.patch.object(U, "rebuild_far", return_value=(b"new", made)):
            with mock.patch.dict(os.environ, {"NFL2K5_BUILD_STRICT": "0"}):
                new, note = U._rebuild_both(package, {"splayer": row}, None, True, None, None, None, None)
                self.assertEqual(new, b"new")
                self.assertTrue(note["bench_unpinned"])
                self.assertIn("splayer", note["written"])
            with mock.patch.dict(os.environ, {"NFL2K5_BUILD_STRICT": "1"}):
                with self.assertRaisesRegex(ValueError, "the bench picture did not come out as pinned"):
                    U._rebuild_both(package, {"splayer": row}, None, True, None, None, None, None)


if __name__ == "__main__":
    unittest.main()
