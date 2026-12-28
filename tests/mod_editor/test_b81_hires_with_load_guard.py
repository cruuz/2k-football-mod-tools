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
sha = texture.sha

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE",
    "/media/user/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe"))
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

    def test_the_clear_visor_of_the_equipment_owner_passes_and_nothing_else_in_its_table(self):
        from mod_editor.core import nfl2k5_equipment_pieces as pieces
        built = pieces.install_code(k128.apply(self.guarded, roster_heap=True)[0])[0]
        result = pack.validate_consumer_xbe(built, KEYS)
        self.assertTrue(result["clear_visor_accepted"] and result["load_guard_accepted"] and result["k128_hook_accepted"])
        self.assertFalse(pack.validate_consumer_xbe(self.guarded, KEYS)["clear_visor_accepted"])
        table = "Foreign helmet consumer at 0x004ef390"
        small = pieces.install_code(self.guarded)[0]     # 64 MB: no K128 hook, whose own pins would refuse first
        self.assertTrue(pack.validate_consumer_xbe(small, KEYS)["clear_visor_accepted"])
        for va in range(0x4EF390, 0x4EF390 + 64):
            with self.subTest(va=hex(va)):
                self.assertEqual(self.reason(_flip(small, va)), table)
                self.assertIsNotNone(self.reason(_flip(built, va)))
        alone = bytearray(self.guarded)                 # the colour without the rest of its owner
        at = rdata.offset_of(self.guarded, pieces.CLEAR_VISOR_VA)
        alone[at:at + 4] = pieces.CLEAR_VISOR.to_bytes(4, "little")
        self.assertEqual(self.reason(bytes(alone)), table)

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
        (dict(season_2026=True), "stock_fields",
         "The 2026 Franchise season repaints the playoff logos in the stadium field scenes that the Hi-res stock "
         "midfield logos family replaces; turn one of the two options off"),
        (dict(classic_teams=True, historic_teams_quick_game=True), "stock_fields",
         "Classic teams paint the Seamen's field into the stadium field scenes that the Hi-res stock midfield logos "
         "family replaces; turn one of the two options off"),
        (dict(modern_surfaces=True), "stock_fields",
         "Modern playing surfaces repaint the stadium field scenes that the Hi-res stock midfield logos family "
         "replaces; turn one of the two options off"),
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
        others = {family: tuple(f for f in pack.FAMILIES if f not in (family, "jerseys"))
                  for family in ("numbers", "field_logos", "stock_fields")}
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

    def test_the_per_pack_form_also_asks_for_its_moved_packs(self):
        plain = self.size + self.mod_build.STAGE_SPACE_MARGIN
        sliding = plain + self.size + 64 * 1024**2
        per_pack = sliding + self.size
        self.assertEqual(self.problem(per_pack, hires_pack=True, hires_per_pack=True), "")
        got = self.problem(sliding, hires_pack=True, hires_per_pack=True)
        self.assertEqual(got, (
            f"The output folder does not have enough free space for the build: {self.target.parent} has "
            f"{sliding / 1024**3:.2f} GiB free; writing the disc copy and the Hi-res pack's second copy with its moved "
            f"archive packs needs at least {per_pack / 1024**3:.2f} GiB (the {self.size / 1024**3:.2f} GiB source three "
            f"times plus 512 MiB of working room and 64 MiB for the Hi-res pack). Free another "
            f"{(per_pack - sliding) / 1024**3:.2f} GiB or choose another folder. Nothing was written."))
        # without the pack the per-pack flag changes nothing; the sliding form keeps its own sentence
        for free in (0, plain - 1, plain):
            self.assertEqual(self.problem(free, hires_per_pack=True), self.problem(free))
        self.assertEqual(self.problem(sliding - 1, hires_pack=True, hires_per_pack=False),
                         self.problem(sliding - 1, hires_pack=True))

    def test_a_later_full_copy_step_asks_for_one_more_source(self):
        # b81 L4: roster arena growth, the Crib cut, the intro trim and the custom intro copy the uncompacted image again
        three = 3 * self.size + self.mod_build.STAGE_SPACE_MARGIN + 64 * 1024**2
        four = three + self.size
        self.assertEqual(self.problem(four, hires_pack=True, hires_per_pack=True, later_full_copy=True), "")
        got = self.problem(three, hires_pack=True, hires_per_pack=True, later_full_copy=True)
        self.assertIn(f"needs at least {four / 1024**3:.2f} GiB (the {self.size / 1024**3:.2f} GiB source four times plus "
                      "512 MiB of working room and 64 MiB for the Hi-res pack)", got)
        # only with the per-pack form, and never without the pack
        self.assertEqual(self.problem(three - 1, hires_pack=True, hires_per_pack=True, later_full_copy=False),
                         self.problem(three - 1, hires_pack=True, hires_per_pack=True))
        self.assertEqual(self.problem(0, later_full_copy=True), self.problem(0))
        plan = self.mod_build.BuildPlan(str(self.source), str(self.target), hires_pack=True, hires_folder="art",
                                        classic_teams=True, crib_reclaim=True)
        self.assertTrue(self.mod_build._hires_later_full_copy(plan))
        with patch.object(self.mod_build.platform_compat, "available_bytes", return_value=three):
            with self.assertRaisesRegex(ValueError, "source four times"):
                self.mod_build.build(plan)
        for field in ("reserves_16", "trim_intro_videos"):
            self.assertTrue(self.mod_build._hires_later_full_copy(replace(plan, crib_reclaim=False, **{field: True})))
        self.assertTrue(self.mod_build._hires_later_full_copy(replace(plan, crib_reclaim=False, created_teams_extra=2)))
        self.assertTrue(self.mod_build._hires_later_full_copy(replace(plan, crib_reclaim=False, custom_intro="x.xmv")))
        self.assertFalse(self.mod_build._hires_later_full_copy(replace(plan, crib_reclaim=False)))

    def test_build_asks_for_the_per_pack_space_only_with_a_follower(self):
        sliding = self.size + self.mod_build.STAGE_SPACE_MARGIN + self.size + 64 * 1024**2
        plan = self.mod_build.BuildPlan(str(self.source), str(self.target), hires_pack=True, hires_folder="art",
                                        classic_teams=True)
        with patch.object(self.mod_build.platform_compat, "available_bytes", return_value=sliding):
            with self.assertRaisesRegex(ValueError, "second copy with its moved archive packs needs at least"):
                self.mod_build.build(plan)
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_build_stops_before_any_work_when_the_second_copy_does_not_fit(self):
        plain = self.size + self.mod_build.STAGE_SPACE_MARGIN
        plan = self.mod_build.BuildPlan(str(self.source), str(self.target), hires_pack=True, hires_folder="art")
        with patch.object(self.mod_build.platform_compat, "available_bytes", return_value=plain):
            with self.assertRaisesRegex(ValueError, "the Hi-res pack's second copy needs at least"):
                self.mod_build.build(plan)
        self.assertEqual(list(self.target.parent.iterdir()), [])     # no stage folder, nothing written


def _single_pack(geometry, index):
    """historic_styles.rewrite_plan's rule on a computed geometry: the outer lies inside the pack of its first byte."""
    from tools.nfl_outer import align_up
    e = geometry["entries"][index]
    p = next(p for p in geometry["packs"] if p["virtual_start"] <= e["offset"] < p["virtual_start"] + p["size"])
    return e["offset"] + align_up(e["size"]) <= p["virtual_start"] + p["size"]


def _crossing(geometry):
    from tools.nfl_outer import align_up
    bounds = [p["virtual_start"] for p in geometry["packs"][1:]]
    return sorted({e["index"] for e in geometry["entries"] for b in bounds
                   if e["offset"] < b < e["offset"] + align_up(e["size"])})


class PerPackLayoutSynthetic(unittest.TestCase):
    """b81 L3: an earlier outer grows by one sector; the sliding layout pushes the next pack's neighbour across the
    boundary, and the later single-pack writer (historic_styles.rewrite_plan) refuses it; the per-pack layout grows the
    pack instead, so the outer stays whole in its pack and the writer accepts it. The written image re-reads outer for
    outer."""

    def build(self, per_pack):
        import os
        import shutil
        from mod_editor.core import nfl2k5_music_archive as archive
        from mod_editor.core import nfl2k5_music_banks as transport
        sys.path[:0] = [str(ROOT / "tests")]
        from nfl2k5_xiso_fixture import SyntheticXiso
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="b81-per-pack-")))
        payloads = [bytes([1]) * 0x800, bytes([2]) * 0x2000, bytes([3]) * 0x1000, bytes([4]) * 0x100]
        fixture = SyntheticXiso(root, list(zip((101, 102, 103, 104), payloads)), pack_sizes=(0x4000,) * 16,
                                pack_sectors=tuple(64 + 16 * i for i in range(16)))
        grown = bytes([9]) * 0x1000                      # outer 0 grows by one sector
        staged = root / "staged.iso"
        shutil.copyfile(fixture.path, staged)
        with archive.Disc(fixture.path, descriptors=()) as disc:
            before = [disc.read_entry_range(e, 0, e.size) for e in disc.archive_entries]
            geometry = archive.layout(disc, {0: len(grown)}, **({"per_pack": True} if per_pack else {}))
            fd = os.open(staged, os.O_RDWR | getattr(os, "O_BINARY", 0))
            try:
                transport._write_archive(fd, disc, geometry, {0: grown}, {}, lambda *_: None)
            finally:
                os.close(fd)
        return archive, staged, geometry, [grown] + before[1:]

    def test_the_sliding_form_puts_the_neighbour_across_and_the_later_writer_refuses(self):
        from mod_editor.core import nfl2k5_historic_styles as hs
        archive, staged, geometry, expected = self.build(per_pack=False)
        self.assertNotIn("layout_form", geometry)
        self.assertFalse(_single_pack(geometry, 2))
        with archive.Disc(staged, descriptors=()) as disc:
            self.assertEqual([disc.read_entry_range(e, 0, e.size) for e in disc.archive_entries], expected)
            with self.assertRaisesRegex(ValueError, "^outer 2 crosses its pack or is emptied$"):
                hs.rewrite_plan(disc, {2: bytes([7]) * 0x1000}, ())

    def test_the_per_pack_form_keeps_it_whole_and_the_later_writer_accepts_it(self):
        from mod_editor.core import nfl2k5_historic_styles as hs
        archive, staged, geometry, expected = self.build(per_pack=True)
        self.assertEqual(geometry["layout_form"], "per_pack")
        self.assertEqual([p["size"] for p in geometry["packs"]], [0x4800] + [0x4000] * 15)
        self.assertTrue(_single_pack(geometry, 2))
        with archive.Disc(staged, descriptors=()) as disc:
            self.assertEqual([(p.virtual_start, p.size) for p in disc.packs][:2], [(0, 0x4800), (0x4800, 0x4000)])
            self.assertEqual([disc.read_entry_range(e, 0, e.size) for e in disc.archive_entries], expected)
            plan = hs.rewrite_plan(disc, {2: bytes([7]) * 0x1000}, ())
            self.assertEqual(plan["edits"], [2])

    def test_the_per_pack_form_refuses_spill_and_reference(self):
        from mod_editor.core import nfl2k5_music_archive as archive
        sys.path[:0] = [str(ROOT / "tests")]
        from nfl2k5_xiso_fixture import SyntheticXiso
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="b81-per-pack-")))
        fixture = SyntheticXiso(root, [(101, bytes(0x800)), (102, bytes(0x100))], pack_sizes=(0x4000,) * 16,
                                pack_sectors=tuple(64 + 16 * i for i in range(16)))
        with archive.Disc(fixture.path, descriptors=()) as disc:
            for kwargs in (dict(spill=True), dict(reference=[0x4000] * 16)):
                with self.subTest(**{k: str(v) for k, v in kwargs.items()}):
                    with self.assertRaisesRegex(ValueError, "per-pack layout takes no spill or reference"):
                        archive.layout(disc, {0: 0x1000}, per_pack=True, **kwargs)


@unittest.skipUnless(Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso")).is_file(),
                     "retail XISO absent (NFL2K5_RETAIL_XISO)")
class PerPackLayoutRetail(unittest.TestCase):
    """Computed only (no disc write): growth of an earlier outer (a field logo container, outer 400) lands inside the
    window that puts 19H7.IFF (outer 3777) or 19A7.IFF (outer 4094) across its pack boundary."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_music_archive as archive
        cls.archive = archive
        cls.disc = archive.Disc(os.environ.get("NFL2K5_RETAIL_XISO",
                                               "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"),
                                descriptors=())
        cls.disc.__enter__()
        cls.addClassCleanup(cls.disc.__exit__, None, None, None)
        cls.retail = cls.archive.layout(cls.disc, {})

    def windows(self, index):
        from tools.nfl_outer import align_up
        e = self.disc.archive_entries[index]
        boundary = next(p.virtual_start + p.size for p in self.disc.packs
                        if p.virtual_start <= e.virtual_offset < p.virtual_start + p.size)
        end = e.virtual_offset + align_up(e.size)
        return boundary - end, boundary - e.virtual_offset          # straddles for growth strictly inside

    def test_retail_has_its_thirteen_crossing_outers(self):
        self.assertEqual(_crossing(self.retail), [581, 966, 2779, 3105, 3123, 3130, 3190, 3625, 3832, 4136, 4290, 4304, 4321])
        self.assertNotIn("layout_form", self.retail)

    def test_growth_inside_each_window(self):
        donor = self.disc.archive_entries[400]
        for name, index in (("19H7.IFF", 3777), ("19A7.IFF", 4094)):
            low, high = self.windows(index)
            for growth in (low + 0x800, (low + high) // 2 // 0x800 * 0x800, high - 0x800):
                with self.subTest(outer=name, growth=growth):
                    self.assertTrue(low < growth < high)
                    sizes = {400: donor.size + growth}
                    sliding = self.archive.layout(self.disc, sizes)
                    self.assertFalse(_single_pack(sliding, index))
                    self.assertEqual([p["size"] for p in sliding["packs"][:-1]],
                                     [p.size for p in self.disc.packs[:-1]])          # 0..E keep their sizes
                    per_pack = self.archive.layout(self.disc, sizes, per_pack=True)
                    self.assertTrue(_single_pack(per_pack, index))
                    self.assertEqual(_crossing(per_pack), _crossing(self.retail))
                    self.assertEqual(sum(p["size"] for p in per_pack["packs"]), per_pack["virtual_size"])
                    self.assertEqual(per_pack["packs"][0]["size"], self.disc.packs[0].size + growth)


class HiresPerPackDecision(unittest.TestCase):
    """mod_build passes the per-pack keyword to the Hi-res writer only with a later single-pack step."""

    def setUp(self):
        from mod_editor.core import mod_build
        self.mod_build = mod_build

    def call(self, plan):
        calls = []

        class Hires:
            @staticmethod
            def build_image(*args, **kwargs):
                calls.append(kwargs)
                return {"verification": {"status": "verified"}}
        rec, form = self.mod_build._hires_build_image(Hires, plan, Path("t.iso"), Path("d.iso"), lambda *_: None)
        self.assertEqual(len(calls), 1)
        return calls[0], form

    def test_followers_pass_it_and_other_plans_do_not(self):
        base = self.mod_build.BuildPlan("in.iso", "out.iso", hires_pack=True, hires_folder="art")
        for name in self.mod_build.HIRES_PER_PACK_FOLLOWERS:
            with self.subTest(follower=name):
                kwargs, form = self.call(replace(base, **{name: True}))
                self.assertIs(kwargs.get("per_pack"), True)
                self.assertEqual(form, "per_pack")
        for label, plan in (("bare", base), ("basic", self.mod_build.apply_preset(base, "softdrink_basic")),
                            ("append-only steps", replace(base, classic_crowd=True, rookie_faces=True,
                                                          historic_stock_books=True, historic_rosters_2026=True))):
            with self.subTest(plan=label):
                kwargs, form = self.call(replace(plan, hires_pack=True, hires_folder="art"))
                self.assertNotIn("per_pack", kwargs)
                self.assertEqual(form, "slide")
        for preset in ("softdrink_advanced", "softdrink_experimental"):
            with self.subTest(preset=preset):
                plan = replace(self.mod_build.apply_preset(base, preset), hires_pack=True, hires_folder="art")
                self.assertIs(self.call(plan)[0].get("per_pack"), True)

    def test_without_the_pack_the_followers_change_nothing(self):
        plan = self.mod_build.BuildPlan("in.iso", "out.iso", season_2026=True, classic_teams=True)
        self.assertFalse(self.mod_build._hires_per_pack(plan))


_RETAIL_XISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))


@unittest.skipUnless(_RETAIL_XISO.is_file(), "retail XISO absent (NFL2K5_RETAIL_XISO)")
class UniformFixesWithHiresArt(unittest.TestCase):
    """b81 L4: the 2026 Falcons swoosh / Ravens smooth digits step runs after the Hi-res step on every 2026 season build.
    A Ravens digit the numbers family made 128x128 raised "expected 64x64 P8 digit" (late); a 1024x512 Falcons jersey was
    repainted with 512x256 coordinates. Now a texture that is not its native size is kept as supplied and listed under
    skipped_hires; native textures are fixed exactly as before. The real outers of the retail disc (10H0 donor, 01H0,
    02H0), the 2x ones made by the Hi-res compiler itself, in a small disc."""

    @staticmethod
    def fixture(root, hires):
        from PIL import Image
        from mod_editor.core import nfl2k5_music_archive as archive
        from mod_editor.core import nfl2k5_historic_styles as hs
        sys.path[:0] = [str(ROOT / "tests")]
        from nfl2k5_xiso_fixture import SyntheticXiso
        keys = [next(a.key for a in pack.ASSETS if (a.kit or "").lower() == kit and a.chunk == chunk)
                for kit, chunk in (("02h0", 13), ("01h0", 1))] if hires else []
        art = root / "art"
        art.mkdir()
        for key in keys:
            a = texture.BY_KEY[key]
            for mud in ((False, True) if a.kind == "TSET" else (False,)):
                Image.new("RGBA", (a.native * 2, a.height * 2), (200, 40, 40, 255)).save(
                    art / (key + (".mud" if mud else "") + ".png"))
        with archive.Disc(_RETAIL_XISO, descriptors=()) as disc:
            containers = {}
            if keys:
                sources = pack.load_folder(art)
                spans, _ = pack._read(disc, sources)
                containers = pack._rewrite(disc, pack._compile(spans, sources, 2, "xemu-64")[0])
            outers = []
            for name in ("10H0.IFF", "01H0.IFF", "02H0.IFF"):
                e = next(x for x in disc.archive_entries if x.name_id == hs.name_id(name))
                outers.append((e.name_id, containers.get(e.table_index) or disc.read_entry_range(e, 0, e.size)))
        return SyntheticXiso(root, outers + [(0x1234, bytes(2048))], pack_sizes=(1024 * 1024,) * 16,
                             pack_sectors=tuple(64 + 512 * i for i in range(16))).path

    def test_hires_textures_are_kept_and_listed(self):
        from mod_editor.core import nfl2k5_uniform_fixes_b81s as uf
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="b81-uf-hires-")))
        image = self.fixture(root, hires=True)
        result = uf.apply_to_image(image)
        self.assertEqual(result["skipped_hires"], ["01H0:jersey00", "02H0:48"])
        self.assertNotIn("01H0:jersey00", result["slots"])
        self.assertNotIn("02H0:48", result["slots"])
        self.assertGreater(result["written"], 0)          # the native digits of the same kit are still smoothed

    def test_native_textures_are_fixed_exactly_as_before(self):
        import subprocess
        import types
        from mod_editor.core import nfl2k5_uniform_fixes_b81s as uf
        src = subprocess.run(["git", "-C", str(ROOT), "show", "9a0f7fb2f:mod_editor/core/nfl2k5_uniform_fixes_b81s.py"],
                             capture_output=True, text=True)
        if src.returncode:
            self.skipTest("the pre-L4 module is not readable from git here")
        old = types.ModuleType("mod_editor.core._uf_before_l4")
        old.__package__ = "mod_editor.core"
        old.__file__ = uf.__file__
        sys.modules[old.__name__] = old
        self.addCleanup(sys.modules.pop, old.__name__, None)
        exec(compile(src.stdout, uf.__file__, "exec"), old.__dict__)
        images = []
        for module in (old, uf):
            root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="b81-uf-native-")))
            image = self.fixture(root, hires=False)
            images.append((module.apply_to_image(image), texture.sha(image.read_bytes())))
        self.assertEqual(images[0], images[1])
        self.assertNotIn("skipped_hires", images[1][0])


class ScorebugNameLabelWithHires(unittest.TestCase):
    """b81 L5: the scorebug player name label needs the scorebug scene the Hi-res scorebug replaces. Refused in the
    checks before the build with the same folder condition as the ESPN scorebar conflict (a folder with scorebug art);
    a folder without scorebug art is not refused for it."""

    def run_build(self, assets):
        import shutil
        from contextlib import ExitStack
        from mod_editor.core import mod_build
        from mod_editor.core import nfl2k5_throw_tuning as tt
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            source, target = Path(directory) / "source.iso", Path(directory) / "output.iso"
            source.write_bytes(b"source")
            stack.enter_context(patch.object(tt, "is_disc_image", return_value=True))
            stack.enter_context(patch.object(pack, "preflight_budget", return_value={"whole_game_fit_proved": False}))
            stack.enter_context(patch.object(pack, "inspect_image", return_value={"assets": assets}))
            stack.enter_context(patch.object(shutil, "copyfile", side_effect=AssertionError("copied before preflight")))
            plan = mod_build.BuildPlan(str(source), str(target), hires_pack=True, hires_folder="art",
                                       indicator_names_style="scorebug",
                                       indicator_names_folder=str(ROOT / "data/nfl2k5_indicator_names"))
            with self.assertRaises(Exception) as caught:
                mod_build.build(plan)
            self.assertFalse(target.exists())
            return str(caught.exception)

    def test_a_folder_with_scorebug_art_is_refused_before_any_disc_work(self):
        from mod_editor.core import mod_build
        got = self.run_build([{"key": "scorebug", "family": "scorebug"}])
        self.assertIn(mod_build.HIRES_SCOREBUG_NAME_LABEL, got)

    def test_a_folder_without_scorebug_art_is_not_refused_for_it(self):
        from mod_editor.core import mod_build
        got = self.run_build([{"key": "helmet", "family": "helmets"}])
        self.assertNotIn(mod_build.HIRES_SCOREBUG_NAME_LABEL, got)


@unittest.skipUnless(_RETAIL_XISO.is_file(), "retail XISO absent (NFL2K5_RETAIL_XISO)")
class SidelineWithHiresJersey(unittest.TestCase):
    """b81 L5: the 2026 sideline atlas repair measures native boxes on the kit's field textures. A jersey00 the Hi-res
    jerseys family made 1024x512 was cropped with 512x256 coordinates; now any field texture not at its native size
    returns the existing clean "field_differs" for that kit. The real 06H0 package; its jersey made 2x by the Hi-res
    compiler; the row's audited colours set to the measured ones so only the size decides."""

    def plan(self, module, hires):
        from PIL import Image
        from mod_editor.core import nfl2k5_historic_styles as hs
        from mod_editor.core import nfl2k5_music_archive as archive
        row = dict(next(r for r in module._sideline_rows(None) if r["selector"] == "06H0" and "field" in r))
        row.pop("field_sha256", None)
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="b81-sideline-")))
        with archive.Disc(_RETAIL_XISO, descriptors=()) as disc:
            by_name = {e.name_id: e for e in disc.archive_entries}

            def outer(selector):
                e = by_name[hs.name_id(selector + ".IFF")]
                return e, disc.read_entry_range(e, 0, e.size)
            entry, raw = outer("06H0")
            if hires:
                key = next(a.key for a in pack.ASSETS if (a.kit or "").lower() == "06h0" and a.chunk == 1)
                a = texture.BY_KEY[key]
                art = root / "art"
                art.mkdir()
                for mud in ("", ".mud"):
                    Image.new("RGBA", (a.native * 2, a.height * 2), (120, 20, 30, 255)).save(art / (key + mud + ".png"))
                sources = pack.load_folder(art)
                spans, _ = pack._read(disc, sources)
                raw = pack._rewrite(disc, pack._compile(spans, sources, 2, "xemu-64")[0])[entry.table_index]
            chunks = {c.index: c for c in module.parse_chunks(raw)}
            textures = module._sideline_field_textures(raw, chunks, "06H0", row["parts"])
            row["field"] = {p: [int(v) for v in module._sideline_field_mode(textures[p], p)] for p in row["parts"]}
            splayer = raw[chunks[51].offset:chunks[51].end_offset]
            alt = module._sideline_rgba(splayer, "txtr", "splayer")
            try:
                result = module._sideline_measured_plan(row, entry, raw, chunks, splayer, alt, outer)
            except Exception as exc:          # the pre-L5 path on 2x art may raise instead of repainting
                return ("raised", type(exc).__name__)
        return (result[2]["state"], result[2].get("size_differs", False), [(at, sha(span)) for at, span in result[1]])

    def test_a_2x_jersey_leaves_the_atlas_as_it_is(self):
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        self.assertEqual(self.plan(kf, hires=True), ("field_differs", True, []))

    def test_native_textures_plan_exactly_as_before(self):
        import subprocess
        import types
        from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
        src = subprocess.run(["git", "-C", str(ROOT), "show", "9a0f7fb2f:mod_editor/core/nfl2k5_kit_fixes_2026.py"],
                             capture_output=True, text=True)
        if src.returncode:
            self.skipTest("the pre-L5 module is not readable from git here")
        old = types.ModuleType("mod_editor.core._kf_before_l5")
        old.__package__ = "mod_editor.core"
        old.__file__ = kf.__file__
        sys.modules[old.__name__] = old
        self.addCleanup(sys.modules.pop, old.__name__, None)
        exec(compile(src.stdout, kf.__file__, "exec"), old.__dict__)
        self.assertEqual(self.plan(old, hires=False), self.plan(kf, hires=False))
        self.assertNotEqual(self.plan(old, hires=True), ("field_differs", True, []))


RETAIL_ISO = Path(os.environ.get("NFL2K5_RETAIL_XISO", "/media/user/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"))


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
