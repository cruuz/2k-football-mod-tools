"""A fixed VC-LZ span must fit the art down, not refuse it anonymously.

Reported against Beta 40, on a build with many staged edits::

    The modded XISO could not be built. VC-LZ stream needs more than the
    34416-byte bound
    Nothing was changed in your source XISO.

34,416 is the stored size of a live helmet TXTR. Two things were wrong.

**The importer gave up.** ``quantize_levels_to_vc_lz_bound`` has shipped for a
while and is what the sleeve, digit, all-texture and Crib importers use: it
tries palettes from 256 down to 2 and returns the first that fits the retail
span. Four importers that compress into a bounded span still called the plain
256-entry quantizer and hard-failed -- live helmet, jersey, scorebug, and the
compressed create-team field art. The ladder starts at 256, so art that already
fit is byte-for-byte unchanged; only art that used to fail now steps down.

**The build did not say which edit.** ``build_one_import`` knows the edit's kind
and selector and did not attach either, so the message above names no team, no
slot, and no image in a build carrying dozens of edits.

The three P8 importers that write *uncompressed* fixed spans -- team select
card, player portrait, Crib team photo -- have no VC-LZ bound to overflow and
are deliberately left on the plain quantizer.
"""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import unittest


WORKSPACE = Path(__file__).resolve().parents[2]
if str(WORKSPACE / "tools") not in sys.path:
    sys.path.insert(0, str(WORKSPACE / "tools"))

import nfl2k5_visual_mod_project as backend  # noqa: E402
import nfl_tset_png_import as palette_tools  # noqa: E402
from nfl_txtr import TxtrError  # noqa: E402


#: Importers whose every target compresses into a fixed VC-LZ span. None of
#: them may reach the plain quantizer at all.
ALWAYS_COMPRESSED_IMPORTERS = (
    "nfl_live_helmet_txtr_png_import",
    "nfl_jersey_tset_png_import",
    "nfl_pants_tset_png_import",
    "nfl_scorebug_png_import",
    "nfl_sleeve_tset_png_import",
    "nfl_live_numbers_nameplate_png_import",
)

#: Writers with both compressed and uncompressed targets. Each uses the bounded
#: ladder on the compressed branch and keeps the plain quantizer on the other,
#: where there is no VC-LZ stream to overflow.
CONDITIONAL_IMPORTERS = ("nfl_create_team_field_art_png_import",)

BOUNDED_IMPORTERS = ALWAYS_COMPRESSED_IMPORTERS + CONDITIONAL_IMPORTERS

#: Same conditional shape, addressed by path because they are not all in tools/.
CONDITIONAL_PATHS = frozenset({
    "tools/nfl_create_team_field_art_png_import.py",
    "tools/nfl_all_texture_xiso_workflow.py",
    "mod_editor/core/nfl2k5_crib_standalone_texture_writer.py",
})

#: Modules that compress but are not PNG importers -- the library that defines
#: both quantizers, and writers that quantize into a *decoded* allocation and
#: own their compression separately. Named so the discovery test cannot be
#: quietly widened: anything new has to be classified on purpose.
NOT_PNG_IMPORTERS = frozenset({
    # Read-only Coach Edwards study measures unbounded sizes at every tier;
    # it never writes a replacement or a disc.
    "tools/inspect_coach_digit_slots.py",
    "tools/nfl_tset_png_import.py",
    "mod_editor/core/nfl2k5_stadium_texture_writer.py",
    "tools/nfl_crib_bar_monitor_png_xiso.py",
    # The 2x hi-res compiler (beta 62) recomputes the wrapper, stored and scratch
    # sizes and publishes through the archive growth transaction, so its VC-LZ
    # stream has no fixed span to overflow; the plain 256-entry quantizer is the
    # intended output and the bounded ladder would lower quality for no reason.
    "mod_editor/core/nfl2k5_hires_texture.py",
    # The modern Arrowhead compiler (beta 71) paints fourteen shipped, authored
    # PNGs into their retail P8 allocations inside the decoded scene and refits
    # the whole scene in its fixed span through the stadium texture writer's
    # scene refit, the same shape as that writer: it quantizes into a decoded
    # allocation and owns its compression separately. The art is fixed data,
    # not a user import, and every applied bundle is pinned, so the fit is
    # proved once at author time rather than stepped down per build.
    "mod_editor/core/nfl2k5_modern_arrowhead.py",
    # Modern MetLife (beta 76 u2) has Arrowhead's shape: shipped authored PNGs and palette rules painted
    # into the retail P8 allocations of the decoded s18/s19 scenes, then the whole scene refit in its
    # fixed span with the retail wrapper (scratch word included) kept; every applied bundle is pinned.
    # When a full 256-entry palette misses the span it steps the authored textures down its own ladder.
    "mod_editor/core/nfl2k5_modern_metlife.py",
    # The static SCNE builder (beta 76 u5) quantizes the MetLife model's authored textures (fixed data drawn by
    # tools/nfl2k5_metlife_model_art.py, never a user import) into P8 records of a scene it writes from scratch,
    # then fits the whole scene in the retail stored span with a literal fill; every applied bundle is pinned
    # (data/nfl2k5_metlife_model/pins.json), so the fit is proved once at author time.
    "mod_editor/core/nfl2k5_scne_builder.py",
    # The 2026 head coaches (beta 77 co1/co2) have Arrowhead's shape too: shipped authored PNGs written into the
    # retail P8 allocations of the decoded coach scene (shared model writer write_p8, palette size pinned per club),
    # then the whole scene refit in its fixed span by the module's own _refit with the retail wrapper and scratch
    # word kept; every applied span is pinned (data/nfl2k5_modern_coaches/pins.json). Its one plain
    # quantize_levels call fills the two raw, uncompressed 128x128 portrait spans, where nothing can overflow.
    "mod_editor/core/nfl2k5_modern_coaches.py",
    # The champions' board pictures (beta 81) have a ladder of their own: fewer colours and transparency steps until
    # the picture fits its place, and a plain refusal when none does.
    "mod_editor/core/nfl2k5_champion_props.py",
    # The 2026 uniform pictures (beta 81) are fixed data with pinned results. The whole kit package is encoded again
    # inside its own size: the tightest encoding first, a refusal when it does not fit, never a longer package.
    "mod_editor/core/nfl2k5_uniform_art_2026.py",
})


def _modules_that_compress() -> set[str]:
    """Every non-harness module that encodes into a bounded VC-LZ stream.

    Derived from the tree rather than listed by hand. The first attempt at this
    fix missed the pants importer because the sweep that found the offenders
    was truncated and the resulting list was then hard-coded into a test, so
    the test agreed with the omission. Discovering the set here means a new or
    overlooked importer fails instead of being trusted.
    """

    found: set[str] = set()
    for root in ("tools", "mod_editor"):
        for path in sorted((WORKSPACE / root).rglob("*.py")):
            name = path.name
            if (
                "dynamic_validate" in name
                or name.startswith("test_")
                or name.endswith("_verify.py")
                or name == "nfl_txtr.py"
            ):
                continue
            text = path.read_text(encoding="utf-8")
            if "rebuild_compressed_chunk_fixed_span(" in text \
                    or "compress_vc_lz(" in text:
                found.add(path.relative_to(WORKSPACE).as_posix())
    return found

#: Importers that write an uncompressed fixed span. Nothing to overflow, so
#: wiring the bounded quantizer here would change output for no reason.
UNCOMPRESSED_IMPORTERS = (
    "nfl_team_select_card_png_import",
    "nfl_player_portrait_png_import",
    "nfl_crib_team_photo_png_import",
)


def _source(module_name: str) -> str:
    return (WORKSPACE / "tools" / f"{module_name}.py").read_text(encoding="utf-8")


class BoundedQuantizerWiringTests(unittest.TestCase):
    def test_the_declared_set_is_the_set_that_actually_compresses(self) -> None:
        """Derive the offenders from the tree; do not trust a hand-written list.

        This is the test that would have caught the pants importer. Anything
        that compresses and is not classified here fails, so a new importer
        cannot inherit the bug by being forgotten.
        """

        discovered = _modules_that_compress()
        classified = {f"tools/{name}.py" for name in ALWAYS_COMPRESSED_IMPORTERS}
        classified |= {f"tools/{name}.py" for name in UNCOMPRESSED_IMPORTERS}
        classified |= CONDITIONAL_PATHS
        classified |= NOT_PNG_IMPORTERS
        # Every discovered module must be one we have made a decision about.
        # Modules that only re-export or wrap are allowed to be neither by
        # having no quantizer call at all.
        unclassified = {
            path for path in discovered - classified
            if "quantize_levels(" in (WORKSPACE / path).read_text(encoding="utf-8")
        }
        self.assertEqual(
            unclassified,
            set(),
            "these compress into a VC-LZ span and still quantize unbounded: "
            f"{sorted(unclassified)}",
        )

    def test_every_compressing_importer_uses_the_bounded_quantizer(self) -> None:
        for name in BOUNDED_IMPORTERS:
            with self.subTest(importer=name):
                self.assertIn("quantize_levels_to_vc_lz_bound", _source(name))

    @staticmethod
    def _plain_calls(text: str) -> list[str]:
        tree = ast.parse(text)
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        plain = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name != "quantize_levels":
                continue
            parent = parents.get(node)
            callback = None
            while parent is not None and not isinstance(parent, (ast.keyword, ast.FunctionDef)):
                if isinstance(parent, ast.Lambda):
                    callback = parent
                parent = parents.get(parent)
            bounded = parents.get(parent)
            bounded_name = (bounded.func.attr if isinstance(bounded, ast.Call) and
                            isinstance(bounded.func, ast.Attribute) else
                            getattr(getattr(bounded, "func", None), "id", ""))
            # A custom quantizer is still bounded when the ladder supplies its
            # current palette maximum. Hard-coded 256 callbacks remain errors.
            if (isinstance(parent, ast.keyword) and parent.arg == "quantizer" and
                    bounded_name == "quantize_levels_to_vc_lz_bound" and callback is not None and
                    len(callback.args.args) == 2 and len(node.args) >= 2 and
                    isinstance(node.args[1], ast.Name) and node.args[1].id == callback.args.args[1].arg):
                continue
            plain.append(ast.get_source_segment(text, node) or "quantize_levels call")
        return plain

    def test_palette_callback_uses_the_ladder_maximum(self) -> None:
        self.assertEqual(self._plain_calls(
            "p.quantize_levels_to_vc_lz_bound(mips, build, "
            "quantizer=(lambda levels, maximum: p.quantize_levels(levels, maximum, locked_colors=colors)) "
            "if colors else None)"), [])

    def test_hardcoded_palette_callback_is_not_bounded(self) -> None:
        self.assertEqual(len(self._plain_calls(
            "p.quantize_levels_to_vc_lz_bound(mips, build, "
            "quantizer=lambda levels, maximum: p.quantize_levels(levels, 256))")), 1)

    def test_callback_outside_the_ladder_is_not_bounded(self) -> None:
        self.assertEqual(len(self._plain_calls(
            "other(quantizer=lambda levels, maximum: p.quantize_levels(levels, maximum))")), 1)

    def test_an_always_compressed_importer_never_hard_quantizes_at_256(self) -> None:
        """A leftover plain call is exactly how this bug shipped."""

        for name in ALWAYS_COMPRESSED_IMPORTERS:
            with self.subTest(importer=name):
                self.assertEqual(
                    self._plain_calls(_source(name)),
                    [],
                    f"{name} still calls the unbounded quantizer",
                )

    def test_the_conditional_importer_keeps_one_uncompressed_branch(self) -> None:
        """Its plain call is deliberate, and must stay behind the compressed test."""

        for name in CONDITIONAL_IMPORTERS:
            with self.subTest(importer=name):
                text = _source(name)
                self.assertEqual(len(self._plain_calls(text)), 1)
                bounded_at = text.index("quantize_levels_to_vc_lz_bound(")
                guard_at = text.rindex('if bool(target["compressed"]):', 0, bounded_at)
                plain_at = text.index("palette_tools.quantize_levels(mips)")
                else_at = text.index("    else:", guard_at)
                self.assertLess(guard_at, bounded_at)
                self.assertLess(else_at, plain_at)

    def test_uncompressed_importers_are_left_alone(self) -> None:
        for name in UNCOMPRESSED_IMPORTERS:
            with self.subTest(importer=name):
                text = _source(name)
                self.assertNotIn("rebuild_compressed_chunk_fixed_span", text)
                self.assertNotIn("quantize_levels_to_vc_lz_bound", text)


class BoundedQuantizerBehaviourTests(unittest.TestCase):
    """The ladder's contract, so a switched importer cannot change good output."""

    def _level(self, colours: int) -> palette_tools.MipLevel:
        pixels = bytearray()
        for index in range(64 * 64):
            value = (index * 7) % max(1, colours)
            pixels += bytes((value * 4 % 256, value * 9 % 256, value * 13 % 256, 255))
        return palette_tools.MipLevel(0, 64, 64, bytes(pixels))

    def test_a_generous_bound_returns_the_plain_256_quantization(self) -> None:
        """Art that already fits must be byte-for-byte what it always was."""

        level = self._level(200)
        plain_palette, plain_levels, _ = palette_tools.quantize_levels([level])
        bounded = palette_tools.quantize_levels_to_vc_lz_bound(
            [level],
            lambda palette, levels: b"".join(levels)
            + palette_tools.palette_bytes(palette),
            stream_tag=1,
            offset_bits=12,
            max_encoded_size=1 << 20,
        )
        self.assertEqual(bounded.palette, plain_palette)
        self.assertEqual(bounded.index_levels, plain_levels)
        self.assertEqual(len(bounded.attempts), 1)
        self.assertEqual(bounded.attempts[0]["result"], "fit")

    def test_a_tight_bound_steps_down_instead_of_refusing(self) -> None:
        level = self._level(200)
        generous = palette_tools.quantize_levels_to_vc_lz_bound(
            [level],
            lambda palette, levels: b"".join(levels)
            + palette_tools.palette_bytes(palette),
            stream_tag=1, offset_bits=12, max_encoded_size=1 << 20,
        )
        tight = palette_tools.quantize_levels_to_vc_lz_bound(
            [level],
            lambda palette, levels: b"".join(levels)
            + palette_tools.palette_bytes(palette),
            stream_tag=1, offset_bits=12,
            max_encoded_size=len(generous.compressed) - 512,
        )
        self.assertLess(len(tight.palette), len(generous.palette))
        self.assertLessEqual(len(tight.compressed), len(generous.compressed) - 512)
        self.assertTrue(
            any(item["result"] == "vc_lz_overflow" for item in tight.attempts)
        )

    def test_an_impossible_bound_says_what_to_do(self) -> None:
        with self.assertRaises(TxtrError) as caught:
            palette_tools.quantize_levels_to_vc_lz_bound(
                [self._level(200)],
                lambda palette, levels: b"".join(levels)
                + palette_tools.palette_bytes(palette),
                stream_tag=1, offset_bits=12, max_encoded_size=64,
            )
        message = str(caught.exception)
        self.assertIn("two-color", message)
        self.assertIn("simplify the image", message)


class FailingEditIsNamedTests(unittest.TestCase):
    def test_an_importer_failure_names_its_edit(self) -> None:
        edit = {"kind": "live_helmet", "selector": "live-helmet:NE:home:0:helmet00"}
        with self.assertRaises(backend.ProjectError) as caught:
            with backend._naming_the_failing_edit(edit):
                raise backend.ProjectError(
                    "VC-LZ stream needs more than the 34416-byte bound"
                )
        message = str(caught.exception)
        self.assertIn("live_helmet", message)
        self.assertIn("live-helmet:NE:home:0:helmet00", message)
        self.assertIn("34416-byte bound", message)

    def test_a_non_project_error_is_still_named(self) -> None:
        with self.assertRaises(backend.ProjectError) as caught:
            with backend._naming_the_failing_edit({"kind": "torso"}):
                raise ValueError("decoder blew up")
        self.assertIn("torso", str(caught.exception))
        self.assertIn("decoder blew up", str(caught.exception))

    def test_an_already_named_message_is_not_doubled(self) -> None:
        edit = {"kind": "scorebug", "selector": "down"}
        with self.assertRaises(backend.ProjectError) as caught:
            with backend._naming_the_failing_edit(edit):
                raise backend.ProjectError("scorebug down: already named")
        self.assertEqual(str(caught.exception).count("scorebug down"), 1)

    def test_a_uniform_edit_is_named_by_the_coordinates_it_was_picked_by(self) -> None:
        """A uniform edit has no selector, and "pants:" alone told nobody anything."""

        label = backend.describe_edit({
            "kind": "pants", "asset_code": "NE", "side": "home", "variant": 0,
            "clean_png": "x.png", "mud_png": None, "mud_mode": "identity",
        })
        self.assertIn("pants", label)
        self.assertIn("NE", label)
        self.assertIn("home", label)
        self.assertIn("variant=0", label)

    def test_a_selector_still_wins_when_a_kind_has_one(self) -> None:
        self.assertEqual(
            backend.describe_edit({"kind": "p8_texture", "selector": "p8:1:2"}),
            "p8_texture p8:1:2",
        )

    def test_an_edit_with_nothing_to_say_falls_back_to_its_kind(self) -> None:
        self.assertEqual(backend.describe_edit({"kind": "unif_color"}), "unif_color")

    def test_the_reported_pants_failure_now_names_its_target(self) -> None:
        edit = {"kind": "pants", "asset_code": "NE", "side": "home", "variant": 0}
        with self.assertRaises(backend.ProjectError) as caught:
            with backend._naming_the_failing_edit(edit):
                raise backend.ProjectError(
                    "VC-LZ stream needs more than the 75472-byte bound"
                )
        message = str(caught.exception)
        self.assertIn("pants", message)
        self.assertIn("NE", message)
        self.assertIn("75472-byte bound", message)

    def test_the_dispatcher_actually_wraps_the_importer(self) -> None:
        import inspect

        source = inspect.getsource(backend.build_project_imports) \
            if hasattr(backend, "build_project_imports") else _source(
                "nfl2k5_visual_mod_project")
        self.assertIn("_naming_the_failing_edit", source)


if __name__ == "__main__":
    unittest.main()
