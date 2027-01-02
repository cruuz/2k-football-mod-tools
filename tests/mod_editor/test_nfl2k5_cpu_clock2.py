"""b780 b-clock: modern CPU clock management (nfl2k5_cpu_clock2), the owner's bytes, refusals and Studio wiring.

The game behaviour (the native clock routines replayed before and after the owner) is in
``test_nfl2k5_cpu_clock2_unicorn.py``. Tests that need the pinned USA retail default.xbe skip without it.
"""
from pathlib import Path
import hashlib
import shutil
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import build_choices, nfl2k5_cpu_clock2 as clock2  # noqa: E402
from mod_editor.core import nfl2k5_cpu_clock2_code as assembly  # noqa: E402
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import repin_edit, retail_xbe  # noqa: E402

CODE, RELOCATIONS, LABELS = clock2._template("current")           # the form build_choices.LEADING_CLUB_CLOCK chooses


class TemplateTests(unittest.TestCase):
    def test_owner_is_the_last_late_owner_with_one_code_allocation(self):
        self.assertEqual(clock2.OWNER, "nfl2k5_cpu_clock2")
        self.assertEqual(clock2.REQUESTS, ((clock2.OWNER, "code", clock2.CODE_SIZE, 16),))
        # b780-int: several wave owners append after the b779 tail; each must come after every owner v0.8 carries
        self.assertEqual(space.LATE_OWNERS.count(clock2.OWNER), 1)
        self.assertGreater(space.LATE_OWNERS.index(clock2.OWNER), space.LATE_OWNERS.index("nfl2k5_sim_realism_state"))
        self.assertLessEqual(max(len(assembly.CODE), len(assembly.CODE_LEAD811)), clock2.CODE_SIZE)
        self.assertEqual(clock2.CODE_SIZE % 16, 0)

    def test_relocations_and_labels_are_complete(self):
        names = {r[2] for r in assembly.RELOCATIONS} - {"code"}
        older = {r[2] for r in assembly.RELOCATIONS_HF811} - {"code"}
        self.assertEqual(older - names, {"permit_fn"})     # hf812: its two questions are asked in place, with the timeouts left
        self.assertEqual(names | older, set(clock2.SYMBOLS))
        for _, _, _, _, label in clock2.SITES + (clock2.OT_SITE,):
            self.assertIn(label, assembly.LABELS)
        for offset, kind, _, _ in assembly.RELOCATIONS:
            self.assertIn(kind, (1, 2))
            self.assertLessEqual(offset + 4, len(assembly.CODE))

    def test_code_relocates_to_each_call_target(self):
        va = 0x14DA000
        code = clock2.code_for(va)
        self.assertEqual(len(code), clock2.CODE_SIZE)
        self.assertEqual(code[len(CODE):], b"\xcc" * (clock2.CODE_SIZE - len(CODE)))
        symbols = dict(clock2.SYMBOLS, code=va)
        for offset, kind, symbol, _ in RELOCATIONS:
            value = struct.unpack_from("<I", code, offset)[0]
            if kind == 2:
                target = (va + offset + 4 + struct.unpack("<i", struct.pack("<I", value))[0]) & 0xFFFFFFFF
                self.assertEqual(target, symbols[symbol], (offset, symbol))
            else:
                self.assertTrue(va <= value < va + len(CODE) or value == symbols[symbol], (offset, symbol))
        # the constants block at the end of the template (hf812: 120 and 0 are the game's own, read where the displaced code did)
        tail = struct.unpack("<7f", CODE[-28:])
        self.assertEqual(tail[:3], (600.0, 14.0, struct.unpack("<f", struct.pack("<f", 5486.4))[0]))      # ten minutes, half kneel, own 40
        self.assertAlmostEqual(tail[3], 8412.48, places=2)
        self.assertEqual(tail[4:], (170.0, 200.0, 5.0))                     # the leading offense's clock

    def test_the_two_minute_warning_repair_is_two_words_inside_the_allocation(self):
        """The revision before it differs in the early timeout's one operand and the word behind the constants, nothing else."""
        va = 0x155CA00
        old, new = clock2.code_for(va, revision="early120"), clock2.code_for(va, revision="hf811")
        self.assertEqual([i for i in range(0, clock2.CODE_SIZE, 4) if old[i:i + 4] != new[i:i + 4]], [0x134, 0x47C])
        self.assertEqual((old[0x134:0x138], new[0x134:0x138]), (struct.pack("<I", va + 0x464), struct.pack("<I", va + 0x47C)))
        self.assertEqual((old[0x47C:], new[0x47C:]), (b"\xcc" * 4, struct.pack("<f", 125.0)))
        self.assertEqual(struct.unpack_from("<f", old, 0x464), (120.0,))

    def test_the_leading_club_clock_can_be_switched_off(self):
        """build_choices.LEADING_CLUB_CLOCK False: the released rule for the leading offense, every other routine of hf812 as it is."""
        from unittest import mock
        va, lead = 0x155CA00, ("four_minute_route", "four_minute", "early_timeout")
        forms = {}
        for on in (True, False):
            with mock.patch.object(build_choices, "LEADING_CLUB_CLOCK", on):
                forms[on] = clock2.code_for(va)
        self.assertEqual((forms[True], forms[False]), (clock2.code_for(va, revision="lead812"), clock2.code_for(va, revision="lead811")))
        new, old, released = (getattr(assembly, "LABELS" + x) for x in ("", "_LEAD811", "_HF811"))
        cut = lambda code, labels, first, last: code[labels[first]:labels[last]]
        self.assertEqual(len(cut(assembly.CODE_LEAD811, old, lead[0], lead[2])), len(cut(assembly.CODE_HF811, released, lead[0], lead[2])))
        def body(name, labels, relocations):
            """A form without its leading offense routines: bytes, and calls and constants by name or distance from the block's end."""
            code, a, b = bytearray(getattr(assembly, "CODE" + name)), labels[lead[0]], labels[lead[2]]
            for offset, _kind, _symbol, _value in relocations:
                code[offset:offset + 4] = bytes(4)
            names = [(o if o < a else o - b, k, s) for o, k, s, _v in relocations if not a <= o < b]
            return bytes(code[:a]), bytes(code[b:-28]).rstrip(b"\x66\x90"), bytes(code[-28:]), names      # (the padding before the constants)
        self.assertEqual(body("", new, assembly.RELOCATIONS), body("_LEAD811", old, assembly.RELOCATIONS_LEAD811))

    def test_sites_are_jumps_or_calls_into_the_allocation(self):
        va = 0x14DA000
        rows = clock2.sites(va, overtime=True)
        self.assertEqual([r[0] for r in rows], [s[0] for s in clock2.SITES] + ["overtime_window"])
        for (name, site, before, after), (_, _, pin, opcode, label) in zip(rows, clock2.SITES + (clock2.OT_SITE,)):
            self.assertEqual(before, bytes.fromhex(pin))
            self.assertEqual(len(after), len(before))
            self.assertEqual(after[0], opcode, name)
            self.assertEqual(site + 5 + struct.unpack_from("<i", after, 1)[0], va + LABELS[label], name)
            self.assertEqual(after[5:], b"\x90" * (len(before) - 5), name)
        self.assertEqual(len(clock2.sites(va)), len(clock2.SITES))

    def test_template_matches_the_assembler_when_available(self):
        from tests.i386_toolchain import gnu_as_elf32
        reason = gnu_as_elf32()   # GNU as writing ELF32 (macOS `as` is clang's; Windows MinGW `as --32` writes PE/COFF)
        if reason:
            self.skipTest(reason)
        result = subprocess.run([sys.executable, str(ROOT / "tools/nfl2k5_cpu_clock2_assemble.py"), "--check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = retail_xbe()
        cls.patched, cls.receipt = clock2.apply(cls.retail)
        cls.overtime, cls.ot_receipt = clock2.apply(cls.retail, overtime=True)

    def test_site_bytes_and_guards_match_retail(self):
        image = XbeImage(self.retail)
        for _, site, pin, _, _ in clock2.SITES + (clock2.OT_SITE,):
            self.assertEqual(image.read(site, len(pin) // 2), bytes.fromhex(pin), hex(site))
        for va, size, digest in clock2.GUARDS:
            self.assertEqual(hashlib.sha256(image.read(va, size)).hexdigest(), digest, hex(va))
        self.assertEqual(clock2.status(self.retail), "retail")
        self.assertIsNone(clock2.read_settings(self.retail))

    def test_apply_status_settings_and_idempotence(self):
        self.assertEqual(clock2.status(self.patched), "applied")
        self.assertEqual(clock2.read_settings(self.patched), {"overtime": False})
        self.assertEqual(clock2.read_settings(self.overtime), {"overtime": True})
        self.assertEqual([e["label"] for e in self.receipt["edits"]], [s[0] for s in clock2.SITES])
        self.assertEqual(self.ot_receipt["edits"][-1]["label"], "overtime_window")
        again, receipt = clock2.apply(self.patched)
        self.assertEqual(again, self.patched)
        self.assertEqual(receipt["changed_bytes"], 0)
        self.assertEqual(clock2.verify(self.overtime, overtime=True)["settings"], {"overtime": True})
        with self.assertRaises(clock2.CpuClock2Error):
            clock2.verify(self.patched, overtime=True)

    def test_verified_beta80_clock_upgrades_without_moving_its_allocation(self):
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        for overtime, current in ((False, self.patched), (True, self.overtime)):
            allocated, _ = space.apply(self.retail, clock2.REQUESTS, scaleout=True)
            va = clock2.allocations(allocated)["va"]
            old, _ = space.install_code(allocated, clock2.OWNER, clock2.code_for(va, beta80=True))
            old, _ = rdata.apply(old, clock2.sites(va, overtime=overtime, beta80=True), clock2.OWNER)
            self.assertEqual(clock2.read_settings(old), {"overtime": overtime})
            self.assertEqual(clock2.apply(old, overtime=overtime)[0], current)

    def test_first_beta81_clock_upgrades_without_moving_its_allocation(self):
        """The shipped first beta 81 revision (16-point rule only), the one with early timeouts down to 2:00 and the one of v0.10 and
        v0.10.1 upgrade in place; a foreign byte refuses."""
        from mod_editor.core import nfl2k5_rdata_sites as rdata
        for overtime, current, revision in ((False, self.patched, "b81"), (True, self.overtime, "b81"),
                                            (False, self.patched, "early120"), (True, self.overtime, "early120"),
                                            (False, self.patched, "hf811"), (True, self.overtime, "hf811")):
            allocated, _ = space.apply(self.retail, clock2.REQUESTS, scaleout=True)
            va = clock2.allocations(allocated)["va"]
            old, _ = space.install_code(allocated, clock2.OWNER, clock2.code_for(va, revision=revision))
            old, _ = rdata.apply(old, clock2.sites(va, overtime=overtime, revision=revision), clock2.OWNER)
            self.assertEqual(clock2.read_settings(old), {"overtime": overtime})
            self.assertEqual(clock2.status(old), "previous")      # hf812: the Studio offers the update
            upgraded, receipt = clock2.apply(old, overtime=overtime)
            self.assertEqual(upgraded, current)
            self.assertEqual(clock2.apply(upgraded, overtime=overtime)[1]["status"], "already_applied")
            bad = bytearray(old)
            bad[XbeImage(old).offset(va + assembly.LABELS_B81["estimate_score"] + 2, 1)] ^= 1
            self.assertEqual(clock2.status(bytes(bad)), "foreign")
            with self.assertRaises(ValueError):
                clock2.apply(bytes(bad), overtime=overtime)

    def test_the_clock_needs_the_scale_out_sections_and_refuses_the_small_layout(self):
        """LITE keeps the small code pages of the 64 MB layout: the owner refuses them, so a change of its code never reaches such a disc."""
        from mod_editor.core import nfl2k5_memory_budget as budget
        self.assertIn("cpu_clock2", budget.SCALEOUT_FIELDS)
        small, _ = space.apply(self.retail, (("nfl2k5_accelerated_clock", "code", 1024, 16),), scaleout=False)
        self.assertFalse(space.is_scaleout(small))
        self.assertEqual(clock2.status(small), "retail")
        with self.assertRaisesRegex(clock2.CpuClock2Error, "scale-out"):
            clock2.apply(small)

    def test_both_forms_of_the_leading_club_clock_turn_into_each_other(self):
        from unittest import mock
        made = {}
        for on in (True, False):
            with mock.patch.object(build_choices, "LEADING_CLUB_CLOCK", on):
                made[on] = clock2.apply(self.retail)[0]
        for on in (True, False):
            with mock.patch.object(build_choices, "LEADING_CLUB_CLOCK", on):
                self.assertEqual((clock2.status(made[on]), clock2.status(made[not on])), ("applied", "previous"))
                self.assertEqual(clock2.apply(made[not on])[0], made[on])

    def test_overtime_choice_needs_a_clean_base(self):
        with self.assertRaises(clock2.CpuClock2Error):
            clock2.apply(self.patched, overtime=True)
        with self.assertRaises(clock2.CpuClock2Error):
            clock2.apply(self.overtime, overtime=False)

    def test_only_the_sites_and_the_allocation_change(self):
        row = clock2.allocations(self.overtime)
        image, base = XbeImage(self.overtime), XbeImage(self.retail)
        self.assertEqual(image.read(row["va"], clock2.CODE_SIZE), clock2.code_for(row["va"]))
        for name, site, before, after in clock2.sites(row["va"], overtime=True):
            self.assertEqual(image.read(site, len(after)), after, name)
        # every guarded routine outside the sites is still byte-identical to retail
        for va, size, _ in clock2.GUARDS:
            blob, retail = bytearray(image.read(va, size)), base.read(va, size)
            for _, site, before, _ in clock2.sites(row["va"], overtime=True):
                if va <= site < va + size:
                    blob[site - va:site - va + len(before)] = before
            self.assertEqual(bytes(blob), retail, hex(va))

    def test_foreign_site_guard_or_code_refuses(self):
        row = clock2.allocations(self.patched)
        cases = {"site": (0x206ED9, b"\x90" * 5),                      # a hook site
                 "guard": (0x2D3420, b"\x90"),                        # inside a guarded routine, not a site
                 "code": (row["va"] + 3, b"\x90"),                    # the owner's own code
                 "late window": (0x205FE0, bytes.fromhex("e9fbffffff"))}   # an overtime hook that is not ours
        for label, (va, content) in cases.items():
            bad = repin_edit(self.patched, va, content)
            self.assertEqual(clock2.status(bad), "foreign", label)
            with self.assertRaises(ValueError, msg=label):   # CpuClock2Error, or the allocator's own seal refusal
                clock2.apply(bad)
        half = repin_edit(self.retail, 0x188614, clock2.sites(0x14DA000)[6][3])
        self.assertEqual(clock2.status(half), "foreign")
        mixed = repin_edit(self.patched, 0x20A79B, bytes.fromhex("e840b8ffff"))   # one hook back to retail
        self.assertEqual(clock2.status(mixed), "foreign")

    def test_normalized_sites(self):
        self.assertEqual(clock2.normalized_sites(self.retail), [])
        rows = clock2.normalized_sites(self.overtime)
        self.assertEqual(len(rows), len(clock2.SITES) + 1)

    def test_cli_status(self):
        import io
        import contextlib
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "default.xbe"
            path.write_bytes(self.patched)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(clock2.main(["status", str(path)]), 0)
        self.assertIn('"applied"', out.getvalue())


class CompositionTests(unittest.TestCase):
    """The clock neighbours: Modern 2 (and its late companion), the coach AI, the third-down owner, Decided clock and
    Accelerated clock. One canonical request union; every order leaves every owner applied and replays exactly."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_cpu_money_downs as money
        from mod_editor.core import nfl2k5_coach_ai as coach_ai
        from mod_editor.core import nfl2k5_cpu_third_down as third_down
        from mod_editor.core import nfl2k5_decided_clock as decided
        from mod_editor.core import nfl2k5_accelerated_clock as accelerated
        retail = retail_xbe()
        union = (money.REQUESTS + money.LATE_REQUESTS + coach_ai.REQUESTS + third_down.REQUESTS + decided.REQUESTS
                 + accelerated.REQUESTS + clock2.REQUESTS)
        cls.seed, _ = space.apply(retail, union, scaleout=True)

        class Money:
            OWNER = money.OWNER
            status = staticmethod(money.status)

            @staticmethod
            def apply(payload):
                return money.apply(payload, level="modern2")

        class Accelerated:
            OWNER = accelerated.OWNER
            status = staticmethod(accelerated.status)

            @staticmethod
            def apply(payload):
                return accelerated.apply(payload, enabled=True, minimum_seconds=20)

        class Clock:
            OWNER = clock2.OWNER
            status = staticmethod(clock2.status)

            @staticmethod
            def apply(payload):
                return clock2.apply(payload, overtime=True)

        cls.owners = (Money, coach_ai, third_down, decided, Accelerated, Clock)

    def compose(self, order):
        result = self.seed
        for owner in order:
            result, _ = owner.apply(result)
        for owner in self.owners:
            self.assertEqual(owner.status(result), "applied", owner.OWNER)
            self.assertEqual(owner.apply(result)[0], result, owner.OWNER)
        return result

    def test_clock_owner_first_or_last_gives_the_same_image(self):
        first = self.compose(self.owners[-1:] + self.owners[:-1])
        last = self.compose(self.owners)
        self.assertEqual(hashlib.sha256(first).digest(), hashlib.sha256(last).digest())
        self.assertEqual(clock2.read_settings(last), {"overtime": True})


class StudioWiringTests(unittest.TestCase):
    def test_presets_settings_and_validation(self):
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_build_settings as settings
        self.assertIn("cpu_clock2", settings.FEATURE_KEYS)
        self.assertIn("cpu_clock2_overtime", settings.FEATURE_KEYS)
        values = {name: (preset["cpu_clock2"], preset["cpu_clock2_overtime"]) for name, preset in mod_build.PRESETS.items()}
        # b780-int: the overtime piece stays off in every preset until its emulator gate (the coordinator's call)
        self.assertEqual(values, {"softdrink_basic": (False, False), "softdrink_advanced": (True, False),
                                  "softdrink_experimental": (True, False)})
        self.assertIn(("nfl2k5_cpu_clock2", "Modern CPU clock management"),
                      [(m, label) for m, label, _ in mod_build._LATE_OWNER_OPTIONS])
        plan = mod_build.BuildPlan(Path("in.iso"), Path("out.iso"), cpu_clock2=False, cpu_clock2_overtime=True)
        self.assertEqual(mod_build.validate_plan(plan),
                         ["Modern CPU clock management in overtime needs Modern CPU clock management: turn it on too."])
        self.assertEqual(mod_build.validate_plan(mod_build.BuildPlan(Path("in.iso"), Path("out.iso"), cpu_clock2=True,
                                                                     cpu_clock2_overtime=True)), [])
        state = settings.build_settings(dict(cpu_clock2=True, cpu_clock2_overtime=False))
        self.assertEqual((state["cpu_clock2"], state["cpu_clock2_overtime"]), (True, False))

    def test_build_panel_offers_both_choices(self):
        try:
            from mod_editor.gui import build_panel_qt as panel
        except ImportError as exc:      # pragma: no cover - Qt missing
            self.skipTest(f"Qt build panel unavailable: {exc}")
        options = {key: (caption, text) for key, caption, text in panel.BUILD_OPTIONS}
        self.assertEqual(options["cpu_clock2"], (clock2.BUILD_CAPTION, clock2.HELP_TEXT))
        self.assertEqual(options["cpu_clock2_overtime"], (clock2.OT_CAPTION, clock2.OT_HELP_TEXT))
        self.assertEqual(panel.ANNIVERSARY_DEPENDENCIES["cpu_clock2_overtime"], ("cpu_clock2",))
        for caption, text in options.values():
            self.assertNotIn("—", caption + text)

    def test_plain_text_has_no_em_dash(self):
        for text in (clock2.BUILD_CAPTION, clock2.HELP_TEXT, clock2.OT_CAPTION, clock2.OT_HELP_TEXT):
            self.assertNotIn("—", text)
            self.assertNotIn("–", text)


if __name__ == "__main__":
    unittest.main()
