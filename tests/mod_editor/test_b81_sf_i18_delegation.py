"""b81 stream-franchise I18: Front Office delegation restores Auto Sign / Auto Sign and Cut.

Retail's stage 2/3 delegation sets [0xE60138] / [0xE6013C] and calls the stage advance without saving the old value;
stage 6 (Rookie Signings) does save and restore [0xE60134]. The stream left 2028 Free Agency on AUTO after a 2027
delegation. These tests fail before the owner exists.
"""
from __future__ import annotations

import struct
import unittest

from mod_editor.core import nfl2k5_front_office_delegation as delegation
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import Machine, retail_bytes

try:
    import unicorn  # noqa: F401
    HAVE_UC = True
except ImportError:
    HAVE_UC = False


class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_bytes()
        if cls.retail is None:
            raise unittest.SkipTest("private USA retail XBE is absent")

    def test_every_site_is_retail_and_the_owner_reads_back(self):
        image = XbeImage(self.retail)
        for _name, va, before, _after in delegation.sites(0x1000000):
            self.assertEqual(image.read(va, len(before)), before)
        patched, receipt = delegation.apply(self.retail)
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(delegation.status(patched), "applied")
        again, second = delegation.apply(patched)
        self.assertEqual((again, second["status"]), (patched, "already_applied"))

    def test_no_retail_branch_lands_inside_a_hooked_range(self):
        """integrator round 3 (witness 12/10): retail jumps to 0x24CF56, the stage advance inside the Free Agency block,
        from the Retirement Period case (0x24CE58) and from 0x24CFD2; a 13-byte hook there NOPed it and "Allow
        retirements of all exiting veterans" never advanced the stage. No rel8/rel32 jump or call in retail code, and no
        entry of the stage jump table 0x24D190, may land strictly inside a range a hook overwrites."""
        image = XbeImage(self.retail)
        ranges = [(va, va + len(before), name) for name, va, before, _after in delegation.sites(0x1000000)]
        lo, hi = 0x11000, 0x400000
        data = image.read(lo, hi - lo)
        hits = []
        for i in range(len(data) - 6):
            va, b = lo + i, data[i]
            targets = []
            if b in (0xE8, 0xE9):
                targets.append(va + 5 + struct.unpack_from("<i", data, i + 1)[0])
            if b == 0x0F and 0x80 <= data[i + 1] <= 0x8F:
                targets.append(va + 6 + struct.unpack_from("<i", data, i + 2)[0])
            if 0x70 <= b <= 0x7F or b == 0xEB:
                targets.append(va + 2 + struct.unpack_from("<b", data, i + 1)[0])
            hits += [(name, hex(t), hex(va)) for t in targets for a, e, name in ranges if a < t < e]
        hits += [(name, hex(t), "jump table") for k in range(6)
                 for t in [struct.unpack("<I", image.read(0x24D190 + 4 * k, 4))[0]] for a, e, name in ranges if a < t < e]
        self.assertEqual(hits, [])

    def test_the_retirement_stage_advance_stays_retail(self):
        patched, _receipt = delegation.apply(self.retail)
        self.assertEqual(XbeImage(patched).read(0x24CF56, 7), XbeImage(self.retail).read(0x24CF56, 7))
        self.assertEqual(XbeImage(patched).read(0x24CF56, 7), bytes.fromhex("8bcde853b1ffff"))   # mov ecx,ebp; call 0x2480B0

    def test_the_cave_fits_and_has_all_four_paths(self):
        self.assertLessEqual(len(delegation._build(0)[0]), delegation.CODE_SIZE)
        labels = delegation._build(0)[1]
        self.assertEqual(set(labels), {"sign", "sign_no", "fa", "fa_set0", "fa_restore", "ledger", "depth", "injury_seen", "injury_type"})


@unittest.skipUnless(HAVE_UC, "unicorn is needed")
class GameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = retail_bytes()
        if data is None:
            raise unittest.SkipTest("private USA retail XBE is absent")
        cls.payload, _ = delegation.apply(data)

    def invoke(self, site, *, esi, sign, fa, probe=None):
        """Run only the patched decision site, returning at the common tail.

        The retail tail continues into menu/UI code that needs I/O services, so the substituted
        COMMON_TAIL leaf is the evidence boundary: the cave and the flag restore are the claim.
        """
        m = Machine(self.payload, trace_writes=False)
        noted = []
        m.uc.mem_write(m.STACK, struct.pack("<I", m.STOP))
        for name, value in dict(EAX=0, EBX=0x11111111, ECX=0, EDX=0, ESI=esi, EDI=0x33333333,
                                EBP=0, ESP=m.STACK, EFLAGS=0x202).items():
            m.reg(name, value)
        m.put(delegation.FLAG_SIGN, sign)
        m.put(delegation.FLAG_FA, fa)

        def stage():
            if probe is not None:
                noted.append(probe(m))
            m.ret()

        m.leaf(delegation.STAGE_ADVANCE, stage, reason="stage advance")
        m.leaf(delegation.COMMON_TAIL, lambda: m.ret(), reason="common tail")
        m.uc.emu_start(site, m.STOP, count=100_000)
        self.assertEqual(m.reg("EIP"), m.STOP)
        return m, noted

    def test_resigning_yes_and_no_restore_auto_sign(self):
        # ESI is 1 at both sites in the game (retail sets it at 0x24CE65 and the menu call keeps it).
        for site, esi in ((0x24CEC4, 1), (0x24CED6, 1)):
            with self.subTest(site=hex(site)):
                m, _ = self.invoke(site, esi=esi, sign=3, fa=5)
                self.assertEqual(m.get(delegation.FLAG_SIGN), 3)
                self.assertEqual(m.get(delegation.FLAG_FA), 5)

    def test_free_agency_yes_restores_auto_sign_and_cut(self):
        m, _ = self.invoke(0x24CF50, esi=1, sign=3, fa=5)
        self.assertEqual(m.get(delegation.FLAG_SIGN), 3)
        self.assertEqual(m.get(delegation.FLAG_FA), 5)

    def test_free_agency_no_leaves_auto_cut_off_and_auto_sign_alone(self):
        # Saying no is the user turning Auto Sign and Cut off; retail's 0 is intentional.
        m, _ = self.invoke(0x24CF62, esi=0, sign=3, fa=5)
        self.assertEqual((m.get(delegation.FLAG_SIGN), m.get(delegation.FLAG_FA)), (3, 0))

    def test_declining_resigning_delegation_never_auto_signs_during_the_stage(self):
        # FIX-FIRST review I18: the "no" branch shared the "yes" cave, which stores ESI (1 in the game), so declining
        # turned Auto Sign ON for the stage advance itself. Retail's value there is 0; the old value comes back after.
        for old in (0, 1):
            with self.subTest(old=old):
                m, noted = self.invoke(0x24CED6, esi=1, sign=old, fa=5,
                                       probe=lambda machine: machine.get(delegation.FLAG_SIGN))
                self.assertEqual(noted, [0])
                self.assertEqual(m.get(delegation.FLAG_SIGN), old)

    def test_the_flag_is_changed_during_the_stage_advance(self):
        m, noted = self.invoke(0x24CEC4, esi=1, sign=3, fa=5,
                               probe=lambda machine: machine.get(delegation.FLAG_SIGN))
        self.assertEqual(noted, [1])
        self.assertEqual(m.get(delegation.FLAG_SIGN), 3)


class SettingsTests(unittest.TestCase):
    def test_a_saved_project_with_the_owner_restores(self):
        # FIX-FIRST (final run): BuildPlan grew front_office_delegation but the Build settings schema did not, so
        # from_plan(to_plan(...)) raised "Unsupported Build settings" when the Studio restored a project.
        from mod_editor.core import nfl2k5_build_settings as settings
        self.assertIn("front_office_delegation", settings.FEATURE_KEYS)
        choices = settings.from_plan(settings.to_plan({}, "", ""))
        self.assertIn("front_office_delegation", choices)


class ProviderBundleTests(unittest.TestCase):
    """FIX-FIRST review I18 (2): mod_build loads this owner by name (_core_module) and every preset turns it on, but it
    was neither pinned nor in the provider import closure, so the isolated provider bundle a release build runs from
    had no copy and _apply_front_office_delegation raised. Fails on 795452ba4 (no pin, not imported)."""

    def test_the_owner_is_pinned_and_staged_in_the_isolated_provider_bundle(self):
        import subprocess
        import sys
        from pathlib import Path
        from mod_editor.core.providers import Nfl2k5UnifiedVisualProvider, _pinned_execution_bundle
        root = Path(__file__).resolve().parents[2]
        provider = Nfl2k5UnifiedVisualProvider()
        relative = "mod_editor/core/nfl2k5_front_office_delegation.py"
        self.assertIn(relative, provider.module_pins)
        with _pinned_execution_bundle(root, {**provider.module_pins, **provider.data_pins}, provider.backend_module,
                                      "NFL unified visual backend") as entry:
            bundle = next(p for p in entry.parents if (p / relative).is_file())
            self.assertEqual((bundle / relative).read_bytes(), (root / relative).read_bytes())
            # CI fixer 12/10: compare resolved paths. Hosted Windows hands tempfile an 8.3 name (C:\Users\RUNNER~1\...)
            # while a module path can come back long (runneradmin), so a plain prefix test said False with the owner
            # loaded from the bundle (under Wine, with the installer's CPython, the owner imports from the bundle).
            # On a real import failure the traceback is printed, so the assertion message names it.
            probe = ("import importlib, os, sys, traceback; sys.path.insert(0, sys.argv[1]); from mod_editor.core import mod_build\n"
                     "try:\n importlib.import_module('mod_editor.core.nfl2k5_front_office_delegation')\n"
                     "except Exception:\n traceback.print_exc()\n"
                     "m = mod_build._core_module('nfl2k5_front_office_delegation')\n"
                     "norm = lambda p: os.path.normcase(os.path.realpath(p))\n"
                     "print('owner file:', None if m is None else m.__file__, file=sys.stderr)\n"
                     "print(m is not None and norm(m.__file__).startswith(norm(sys.argv[1]) + os.sep))")
            # integrator round 3: without the caller's PYTHONPATH, or the repository's mod_editor package (a regular
            # package on PYTHONPATH) shadows the bundle's and the probe reads the repository copy
            import os
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            done = subprocess.run((sys.executable, "-B", "-c", probe, str(bundle)), capture_output=True, text=True,
                                  cwd="/", timeout=600, env=env)
            self.assertEqual(done.stdout.strip().splitlines()[-1:], ["True"], done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
