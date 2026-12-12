"""b81 L (12/11): the Hi-res pack's consumer check accepts the presentation load guard when it is installed exactly.

Every SOFTDRINK preset turns on resource_load_guard. Its "empty_heap" site re-encodes the last 90 bytes
(0x48699..0x486F3) of the heap initializer whose 179 bytes (0x48640) the pack pins as a "memory" consumer. Preflight
reads the unmodified source and passed; the late Hi-res step reads the composed executable and refused with
"Foreign memory consumer at 0x00048640", so a preset build with the pack ticked failed near its end (since beta 76).

For a heap with nonzero capacity the guarded initializer leaves registers, heap record, bins and free-block header
byte-identical to retail (test_nfl2k5_resource_load_guard.test_empty_heap_does_not_write_its_boundary_and_nonempty_heaps_match
runs both natively); only a zero-capacity heap keeps its bins empty. The pack therefore compares the guard's exact bytes
as the retail bytes, like K128's arena hook, and only when the whole guard owner reads "applied". Anything else inside the
range (one flipped byte, the tail alone, a partial guard) still refuses with the same reason.
"""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import replace
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_hires_pack as pack
from mod_editor.core import nfl2k5_hires_texture as texture
from mod_editor.core import nfl2k5_k128 as k128
from mod_editor.core import nfl2k5_rdata_sites as rdata
from mod_editor.core import nfl2k5_resource_load_guard as guard

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE",
    "/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe"))
RETAIL_SHA256 = "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9"
REFUSAL = "Foreign memory consumer at 0x00048640"
EMPTY_HEAP = next(site for site in guard.SITES if site[0] == "empty_heap")
KEYS = tuple(texture.BY_KEY)


def _retail():
    if not RETAIL_XBE.is_file():
        raise unittest.SkipTest("retail default.xbe absent (NFL2K5_RETAIL_XBE)")
    data = RETAIL_XBE.read_bytes()
    if texture.sha(data) != RETAIL_SHA256:
        raise unittest.SkipTest("NFL2K5_RETAIL_XBE is not the retail executable")
    return data


def _flip(payload, va):
    bad = bytearray(payload)
    bad[rdata.offset_of(payload, va)] ^= 1
    return bytes(bad)


class GuardTail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retail = _retail()
        cls.guarded, _ = guard.apply(cls.retail)
        assert guard.status(cls.guarded) == "applied"

    def reason(self, payload, *, before_l=False):
        with ExitStack() as stack:
            if before_l:     # the check as it was before b81 L: no load-guard substitution
                stack.enter_context(patch.object(pack, "_load_guard_tail", return_value=None, create=True))
            with self.assertRaises(ValueError) as caught:
                pack.validate_consumer_xbe(payload, KEYS)
        return str(caught.exception)

    def refuses(self, payload, expected=REFUSAL):
        """Refused, with the reason the check gave before b81 L for the same bytes."""
        got = self.reason(payload)
        self.assertEqual(got, expected)
        self.assertEqual(got, self.reason(payload, before_l=True))

    def test_retail_reads_neither_owner(self):
        result = pack.validate_consumer_xbe(self.retail, KEYS)
        self.assertFalse(result["k128_hook_accepted"])
        self.assertFalse(result["load_guard_accepted"])

    def test_the_exact_guard_passes_every_family_64_mib_form(self):
        self.assertEqual(k128.status(self.guarded), "retail")
        families = {pack.asset_family(a) for a in pack.ASSETS}
        for family in sorted(families):
            keys = tuple(a.key for a in pack.ASSETS if pack.asset_family(a) == family)
            with self.subTest(family=family):
                result = pack.validate_consumer_xbe(self.guarded, keys)
                self.assertTrue(result["load_guard_accepted"])
                self.assertFalse(result["k128_hook_accepted"])
                self.assertIn((0x48640, 179), [(r["address"], r["size"]) for r in result["ranges"]])
        result = pack.validate_consumer_xbe(self.guarded, KEYS)
        self.assertEqual(result["xbe_sha256"], texture.sha(self.guarded))
        self.assertFalse(result["exhaustive_runtime_consumers_proved"])

    def test_the_guard_and_the_k128_hook_compose_on_a_128_mb_executable(self):
        for roster_heap in (False, True):
            guard_first, _ = k128.apply(self.guarded, roster_heap=roster_heap)       # the build's order
            k128_first, _ = guard.apply(k128.apply(self.retail, roster_heap=roster_heap)[0])
            for label, payload in (("guard then K128", guard_first), ("K128 then guard", k128_first)):
                with self.subTest(order=label, roster_heap=roster_heap):
                    self.assertEqual((guard.status(payload), k128.status(payload)), ("applied", "applied"))
                    result = pack.validate_consumer_xbe(payload, KEYS)
                    self.assertTrue(result["k128_hook_accepted"])
                    self.assertTrue(result["load_guard_accepted"])
                    self.refuses(_flip(payload, k128.HOOK2_VA - 1), "Foreign memory consumer at 0x000326e0")
                    self.refuses(_flip(payload, EMPTY_HEAP[1] + 7), "Foreign memory consumer at 0x000326e0")

    def test_one_flipped_byte_anywhere_in_the_pinned_initializer_refuses_with_the_same_reason(self):
        # the guard's 90 bytes and the 89 retail bytes before them, on the 64 MiB and the 128 MB form. K128's own
        # pins cover this initializer too, so on the 128 MB form its hook is no longer accepted and the arena window
        # (0x326E0, checked first) refuses: the same reason the check gave before b81 L.
        k128_form, _ = k128.apply(self.guarded, roster_heap=True)
        for label, payload in (("64 MiB", self.guarded), ("128 MB", k128_form)):
            for va in range(0x48640, 0x48640 + 179):
                with self.subTest(form=label, va=hex(va)):
                    bad = _flip(payload, va)
                    self.assertEqual(guard.status(bad), "foreign")
                    if label == "64 MiB":
                        self.refuses(bad)
                    else:
                        self.assertNotEqual(k128.status(bad), "applied")
                        self.refuses(bad, "Foreign memory consumer at 0x000326e0")

    def test_the_guard_tail_without_the_rest_of_the_guard_refuses(self):
        alone = bytearray(self.retail)
        at = rdata.offset_of(self.retail, EMPTY_HEAP[1])
        alone[at:at + len(EMPTY_HEAP[3])] = EMPTY_HEAP[3]
        self.assertEqual(guard.status(bytes(alone)), "foreign")
        self.refuses(bytes(alone))

    def test_a_partial_guard_refuses(self):
        # every loader site but one installed, the empty-heap tail installed: the owner reads foreign
        for label, va, retail_bytes, _ in guard.SITES[:-1]:
            with self.subTest(site=label):
                partial = bytearray(self.guarded)
                at = rdata.offset_of(self.guarded, va)
                partial[at:at + len(retail_bytes)] = retail_bytes
                self.assertEqual(guard.status(bytes(partial)), "foreign")
                self.refuses(bytes(partial))

    def test_a_guard_beside_a_changed_pinned_neighbour_refuses(self):
        # 0x48700 is pinned by both the guard and the pack; a change there makes the owner foreign, so the guard's
        # window (checked before 0x48700) refuses, as it did before b81 L
        bad = _flip(self.guarded, 0x48700)
        self.assertEqual(guard.status(bad), "foreign")
        self.refuses(bad)
        # and on an executable without the guard the neighbour's own window refuses
        self.assertEqual(self.reason(_flip(self.retail, 0x48700)), "Foreign memory consumer at 0x00048700")


class PresetExecutable(unittest.TestCase):
    """The executable mod_build composes for the Basic preset (every executable step, the always-on owners included)."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import mod_build
        cls.mod_build = mod_build
        retail = _retail()
        cls.temp = tempfile.TemporaryDirectory(prefix="b81-hires-guard-")
        cls.addClassCleanup(cls.temp.cleanup)
        target = Path(cls.temp.name) / "basic.xbe"
        plan = mod_build.apply_preset(mod_build.BuildPlan(source=str(RETAIL_XBE), target=str(target)), "softdrink_basic")
        # team-coloured sleeves need a disc image; with the pack they are already refused up front for the jerseys family
        plan = replace(plan, team_sleeves=False)
        cls.plan = plan
        cls.receipt = mod_build.build(plan)
        cls.composed = target.read_bytes()
        assert RETAIL_XBE.read_bytes() == retail

    def test_the_preset_installs_the_guard(self):
        self.assertTrue(self.plan.resource_load_guard)
        self.assertEqual(guard.status(self.composed), "applied")
        self.assertEqual(self.mod_build.inspect(Path(self.temp.name) / "basic.xbe")["resource_load_guard"], "applied")

    def test_the_hires_consumer_check_accepts_the_composed_preset_executable(self):
        result = pack.validate_consumer_xbe(self.composed, KEYS)
        self.assertTrue(result["load_guard_accepted"])
        self.assertFalse(result["k128_hook_accepted"])
        self.assertEqual(result["xbe_sha256"], texture.sha(self.composed))

    def test_the_disc_plan_with_the_pack_has_no_refusal_left_but_the_sleeves_rule(self):
        disc = replace(self.plan, source="/nonexistent/retail.xiso.iso", team_sleeves=True, hires_pack=True,
                       hires_folder="/nonexistent/art")
        problems = self.mod_build._option_rule_problems(disc)
        self.assertEqual([p for p in problems if "Hi-res" in p],
                         ["Team-coloured sleeves change the player texture binding table that the Hi-res jerseys "
                          "family pins; turn one of the two options off"])
        others = tuple(f for f in pack.FAMILIES if f != "jerseys")
        self.assertEqual([p for p in self.mod_build._option_rule_problems(replace(disc, hires_families=others))
                          if "Hi-res" in p], [])


class HiresOwnerRules(unittest.TestCase):
    """b81 L2: two owners rewrite code inside a Hi-res family's pinned consumer window. The reader does not accept
    them (they change what the family's code does), so the plan refuses them up front, like sleeves + jerseys:
    number kerning + the numbers family, the practice field's team logo + the field logos family."""

    RULES = (
        (dict(number_kerning=True), "numbers",
         "Jersey number kerning changes the number drawing code that the Hi-res numbers family pins; turn one of the "
         "two options off"),
        (dict(modern_practice_field=True, modern_practice_field_team_logo=True), "field_logos",
         "The practicing team's logo at midfield changes the field logo table that the Hi-res field logos family pins; "
         "turn one of the two options off"),
    )

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import mod_build
        cls.mod_build = mod_build
        sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]
        from test_mod_build_performance import synthetic_disc
        cls.folder = tempfile.TemporaryDirectory(prefix="b81-hires-rules-")
        cls.addClassCleanup(cls.folder.cleanup)
        cls.source = Path(cls.folder.name) / "in.iso"
        synthetic_disc(cls.source)          # a disc image, so the engine's own disc-image checks pass

    def plan(self, **fields):
        return replace(self.mod_build.BuildPlan(str(self.source), str(Path(self.folder.name) / "out.iso")), **fields)

    def test_each_owner_with_its_family_is_refused_by_the_page_check_and_the_engine_alike(self):
        for owner, family, sentence in self.RULES:
            for families in ((family,), pack.FAMILIES[:4] + ("numbers",) if family == "numbers" else (family, "helmets")):
                with self.subTest(owner=owner, families=families):
                    plan = self.plan(hires_pack=True, hires_folder="art", hires_families=families, **owner)
                    self.assertEqual(self.mod_build.validate_plan(plan), [sentence])
                    self.assertIn(sentence, self.mod_build._option_rule_problems(plan))
                    with patch.object(self.mod_build, "validate_plan", return_value=[]):
                        with self.assertRaises(ValueError) as caught:
                            self.mod_build._build(plan, lambda *_: None)
                    self.assertEqual(str(caught.exception), sentence)

    def test_the_rules_fire_only_with_the_pack_the_family_and_the_owner(self):
        others = {"numbers": tuple(f for f in pack.FAMILIES if f not in ("numbers", "jerseys")),
                  "field_logos": tuple(f for f in pack.FAMILIES if f not in ("field_logos", "jerseys"))}
        for owner, family, sentence in self.RULES:
            with self.subTest(owner=owner):
                for plan in (self.plan(**owner),                                                  # no pack
                             self.plan(hires_pack=True, hires_folder="art", hires_families=others[family], **owner),
                             self.plan(hires_pack=True, hires_folder="art", hires_families=(family,))):  # owner off
                    self.assertNotIn(sentence, self.mod_build._option_rule_problems(plan))
                    self.assertNotIn(sentence, self.mod_build.validate_plan(plan))
        # the team logo without the practice facility is the facility's own refusal, not this one
        plan = self.plan(modern_practice_field_team_logo=True, hires_pack=True, hires_folder="art",
                         hires_families=("field_logos",))
        self.assertNotIn(self.RULES[1][2], self.mod_build._option_rule_problems(plan))

    def test_a_direct_callers_r62_team_logo_swap_cannot_slip_past_the_engine(self):
        # review L trap 1: the owner is r62["team_logo_swap"]; a Python caller may pass it without the plan's sub-option
        plan = self.plan(hires_pack=True, hires_folder="art", hires_families=("field_logos",))
        r62 = {**self.mod_build._validated_r62_plan_options(plan), "team_logo_swap": True}
        with self.assertRaises(ValueError) as caught:
            self.mod_build._build(plan, lambda *_: None, r62_options=r62)
        self.assertEqual(str(caught.exception), self.RULES[1][2])
        # the page check cannot see r62; it reads the plan, whose sub-option is off
        self.assertNotIn(self.RULES[1][2], self.mod_build._option_rule_problems(plan))

    def test_no_preset_or_release_gate_plan_gains_a_problem(self):
        import json
        from mod_editor.core import modpack_sources
        plans = {name: self.mod_build.apply_preset(self.plan(), name) for name in self.mod_build.PRESETS}
        for gate in json.loads((ROOT / "data/nfl2k5_release_gates.json").read_text(encoding="utf-8"))["gates"]:
            overrides = {k: v for k, v in (gate.get("overrides") or {}).items()
                         if not (isinstance(v, dict) and v.get("given"))}
            plans["gate " + gate["id"]] = replace(modpack_sources.build_plan({"preset": gate["preset"], "overrides": overrides}),
                                                  source=str(self.source), target=str(Path(self.folder.name) / "out.iso"))
        sentences = {rule[2] for rule in self.RULES}
        for name, plan in plans.items():
            with self.subTest(plan=name):
                self.assertFalse(plan.hires_pack)
                self.assertFalse(sentences & set(self.mod_build._option_rule_problems(plan)))


class HiresSpaceCheck(unittest.TestCase):
    """b81 L2 (review L 5.3): the Hi-res step writes a second full copy (image size + 64 MiB, archive.transactional_copy)
    beside the staged one, so the check before the build asks for it when, and only when, the pack is ticked."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import mod_build
        cls.mod_build = mod_build
        sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/mod_editor")]
        from nfl2k5_xiso_fixture import SyntheticXiso
        cls.tmp = tempfile.TemporaryDirectory(prefix="b81-hires-space-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.source = SyntheticXiso(Path(cls.tmp.name), []).path
        cls.target = Path(cls.tmp.name) / "out" / "built.iso"
        cls.target.parent.mkdir()
        cls.size = cls.source.stat().st_size

    def problem(self, free, **kwargs):
        with patch.object(self.mod_build.platform_compat, "available_bytes", return_value=free):
            return self.mod_build.output_space_problem(self.source, self.target, **kwargs)

    def test_the_pack_asks_for_its_second_copy(self):
        plain = self.size + self.mod_build.STAGE_SPACE_MARGIN
        hires = plain + self.size + 64 * 1024**2
        self.assertEqual(self.problem(hires, hires_pack=True), "")
        for free in (plain, hires - 1):            # enough for the build without the pack, not with it
            with self.subTest(free=free):
                got = self.problem(free, hires_pack=True)
                self.assertEqual(got, (
                    f"The output folder does not have enough free space for the build: {self.target.parent} has "
                    f"{free / 1024**3:.2f} GiB free; writing the disc copy and the Hi-res pack's second copy needs at "
                    f"least {hires / 1024**3:.2f} GiB (the {self.size / 1024**3:.2f} GiB source twice plus 512 MiB of "
                    f"working room and 64 MiB for the Hi-res pack). Free another {(hires - free) / 1024**3:.2f} GiB or "
                    f"choose another folder. Nothing was written."))

    def test_a_plan_without_the_pack_reads_exactly_as_before(self):
        plain = self.size + self.mod_build.STAGE_SPACE_MARGIN
        for free in (0, plain - 1, plain, plain + 1, 10 * 1024**3):
            with self.subTest(free=free):
                got = self.problem(free)
                self.assertEqual(got, self.problem(free, hires_pack=False))
                expected = "" if free >= plain else (
                    f"The output folder does not have enough free space for the build: {self.target.parent} has "
                    f"{free / 1024**3:.2f} GiB free; writing the disc copy needs at least {plain / 1024**3:.2f} GiB "
                    f"(the {self.size / 1024**3:.2f} GiB source plus 512 MiB of working room). Free another "
                    f"{(plain - free) / 1024**3:.2f} GiB or choose another folder. Nothing was written.")
                self.assertEqual(got, expected)

    def test_build_stops_before_any_work_when_the_second_copy_does_not_fit(self):
        plain = self.size + self.mod_build.STAGE_SPACE_MARGIN
        plan = self.mod_build.BuildPlan(str(self.source), str(self.target), hires_pack=True, hires_folder="art")
        with patch.object(self.mod_build.platform_compat, "available_bytes", return_value=plain):
            with self.assertRaisesRegex(ValueError, "the Hi-res pack's second copy needs at least"):
                self.mod_build.build(plan)
        self.assertEqual(list(self.target.parent.iterdir()), [])     # no stage folder, nothing written


RETAIL_ISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))


@unittest.skipUnless(RETAIL_ISO.is_file(), "retail XISO absent (NFL2K5_RETAIL_XISO)")
class PresetExecutable128(unittest.TestCase):
    """The 128 MB form of each preset: mod_build's own executable step (its first-pass writer with the arguments
    mod_build passes for the preset on the retail disc), then K128 as its late step applies it. mod_build cannot run a
    K128 plan on a bare executable (extra patch space needs a disc image), so the build is stopped at the writer call,
    which then runs for real on the retail executable; the consumer check itself is not touched."""

    @classmethod
    def setUpClass(cls):
        cls.retail = _retail()

    def composed(self, preset):
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_throw_tuning as tt

        class Stop(Exception):
            pass
        captured = {}

        def writer(source, target, **kwargs):
            captured.update(kwargs)
            raise Stop()
        with tempfile.TemporaryDirectory(prefix="b81-hires-guard-") as temp:
            plan = mod_build.apply_preset(mod_build.BuildPlan(source=str(RETAIL_ISO), target=str(Path(temp) / "never.iso"),
                                                              console_memory=128), preset)
            with patch.object(tt, "write_copy", side_effect=writer):
                try:
                    mod_build.build(plan)
                except Exception:
                    pass
            self.assertTrue(captured, f"{preset}: mod_build stopped before its executable step")
            self.assertTrue(captured["resource_load_guard"])
            kwargs = {k: v for k, v in captured.items()
                      if k not in ("progress", "_consume_source", "overwrite", "_defer_image_resources")}
            target = Path(temp) / "default.xbe"
            tt.write_copy(RETAIL_XBE, target, **kwargs)
            payload = target.read_bytes()
        payload, _ = k128.apply(payload, roster_heap=bool(plan.k128_roster_heap))
        return payload

    def test_every_preset_with_k128_passes_every_family(self):
        for preset in ("softdrink_basic", "softdrink_advanced", "softdrink_experimental"):
            with self.subTest(preset=preset):
                payload = self.composed(preset)
                self.assertEqual((guard.status(payload), k128.status(payload)), ("applied", "applied"))
                with patch.object(pack, "_load_guard_tail", return_value=None, create=True):      # before b81 L
                    with self.assertRaises(ValueError) as caught:
                        pack.validate_consumer_xbe(payload, KEYS)
                self.assertEqual(str(caught.exception), REFUSAL)
                result = pack.validate_consumer_xbe(payload, KEYS)
                self.assertTrue(result["load_guard_accepted"] and result["k128_hook_accepted"])


if __name__ == "__main__":
    unittest.main()
