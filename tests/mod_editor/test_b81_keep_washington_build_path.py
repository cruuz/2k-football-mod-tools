"""b81 stream-redskins W4 (review fix): Keep Washington Redskins through the real build path, with outputs asserted.

These run the code ``_build`` runs, on retail inputs, with the option on and off, and assert what comes out (the
scorebug panel pixels, the disc-state reads, the names and the call arguments of the steps ``build`` drives), not
the text of the source files. Tests that need the retail disc, extraction or executable say so in their skip reason.
"""
from __future__ import annotations

from contextlib import ExitStack
from functools import cache
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
for _extra in (ROOT, ROOT / "tools", ROOT / "tests"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mod_editor.core import mod_build as build, nfl2k5_throw_tuning as tt  # noqa: E402
from tests.mod_editor.test_mod_build_beta62_integration import GROWN, REQUESTS  # noqa: E402,F401
from tests.mod_editor.test_nfl2k5_xbe_space import RETAIL, image_with_xbe_and_pack0 as image_with_xbe  # noqa: E402  (every real disc has pack 0; merge round 3)


@unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe (NFL2K5_RETAIL_EXTRACTION / extracted/ at the repo root)")
class BuildStepArgumentsTests(unittest.TestCase):
    """``build.build`` on a synthetic disc: every Washington-aware step it drives hears the plan's flag, and the
    Washington-only menu helmet step runs only when Washington is converted."""

    SPIED = (("nfl2k5_kit_fixes_2026", "apply_to_image"), ("nfl2k5_kit_fixes_2026", "apply_nameplates"),
             ("nfl2k5_stadium_welcome", "apply_to_image"), ("nfl2k5_stale_speech", "apply_to_image"),
             ("nfl2k5_menu_helmet_w2026", "apply_to_image"),
             ("nfl2k5_pants_hem_2026", "apply_to_image"), ("nfl2k5_glyph_fixes_2026", "apply_digits_b81"),
             ("nfl2k5_relief_2026", "apply_relief_b81u"))

    @classmethod
    def setUpClass(cls):
        cls.runs = {keep: cls._run(keep) for keep in (False, True)}

    @classmethod
    def _run(cls, keep):
        from mod_editor.core import nfl2k5_scorebug_runtime as runtime
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        from mod_editor.core import nfl2k5_dynamic_kickoff_relocated as kickoff
        from mod_editor.core import nfl2k5_xbe_space as space
        scorebug_calls = []

        def scorebug(image, *, with_kickoff=False, extra_requests=(), scorebug_folder=None, widescreen=False, **kwargs):
            scorebug_calls.append(kwargs)
            before = build._xbe_bytes(Path(image))
            grown, rec = space.apply(before, tuple(runtime.REQUESTS) + tuple(extra_requests)
                                     + (tuple(kickoff.REQUESTS) if with_kickoff else ()))
            grown, _ = runtime.apply(grown)
            if with_kickoff:
                grown, _ = kickoff.apply(grown)
            build._write_xbe_bytes(Path(image), grown)
            return rec

        def validate_playlist(image, *, expected):
            return {"installed": True, "revalidated_after_rebuild": True}

        banks = build._core_module("nfl2k5_music_banks")
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            for target, name, kwargs in (
                    (ingame, "runtime_apply_in_place", dict(new=scorebug)),
                    (banks, "read_descriptor_counts", dict(return_value=tt.music_playlist_patch.BANK_COUNTS)),
                    (banks, "revalidate_playlist", dict(side_effect=validate_playlist)),
                    (build, "inspect", dict(return_value={"container": "xiso"})),
                    (build._tools_module("nfl2k5_kickoff_alignment"), "apply",
                     dict(return_value={"status": "applied", "kicker_depth_yd": 5, "changed_bytes": 0, "books": []})),
                    (build._tools_module("nfl2k5_kickoff_returns"), "apply",
                     dict(return_value={"status": "applied", "changed_bytes": 0, "books": []})),
                    (build, "_check_playbook_menus", dict(return_value=None)),
                    (build, "_apply_import_places", {}),      # counts a real roster (test_b81_import_places)
                    (build._core_module("nfl2k5_unc_bowl_uniforms"), "apply_to_image", dict(return_value={"synthetic": True})),
                    (build, "_check_playbook_scoring", dict(return_value={"status": "applied", "books": 0, "faults": 0}))):
                stack.enter_context(patch.object(target, name, **kwargs))
            spies = {}
            for module_name, function in cls.SPIED:
                module = build._core_module(module_name)
                spies[module_name, function] = stack.enter_context(patch.object(module, function, wraps=getattr(module, function)))
            source = Path(directory) / "source.iso"
            source.write_bytes(image_with_xbe(RETAIL.read_bytes()))
            target = Path(directory) / "target.iso"
            result = build.build(build.BuildPlan(str(source), str(target), scorebug_runtime=True, kickoff_relocated=True,
                                                 keep_washington_redskins=keep,
                                                 # this small disc has no packs, so the build can't read its song list
                                                 music_shuffle_selection=tt.music_playlist_patch.default_options(), **GROWN))
        return dict(scorebug=scorebug_calls, spies=spies, steps=[row["step"] for row in result["steps"]])

    def test_the_scorebug_install_hears_the_plan_flag(self):
        for keep in (False, True):
            calls = self.runs[keep]["scorebug"]
            self.assertEqual(len(calls), 1)
            self.assertIs(calls[0]["keep_washington"], keep)

    def test_kit_nameplate_welcome_and_speech_steps_hear_the_plan_flag(self):
        for keep in (False, True):
            spies = self.runs[keep]["spies"]
            for key in (("nfl2k5_kit_fixes_2026", "apply_to_image"), ("nfl2k5_kit_fixes_2026", "apply_nameplates"),
                        ("nfl2k5_stadium_welcome", "apply_to_image"), ("nfl2k5_stale_speech", "apply_to_image")):
                calls = spies[key].call_args_list
                self.assertGreaterEqual(len(calls), 1, key)  # the kit module also calls its own apply_to_image internally
                self.assertIs(calls[0].kwargs["keep_washington"], keep, (key, keep))  # the first call is the build's own

    def test_the_uniform_finish_passes_hear_the_plan_flag(self):
        # review 12/05 item 3: their retail Washington bump and nameplate-width chunks match the passes' input pins
        for keep in (False, True):
            for key in (("nfl2k5_pants_hem_2026", "apply_to_image"), ("nfl2k5_glyph_fixes_2026", "apply_digits_b81"),
                        ("nfl2k5_relief_2026", "apply_relief_b81u")):
                calls = self.runs[keep]["spies"][key].call_args_list
                self.assertEqual(len(calls), 1, key)
                self.assertIs(calls[0].kwargs.get("keep_washington"), keep, (key, keep))

    def test_the_washington_menu_helmet_step_runs_only_when_washington_is_converted(self):
        key = ("nfl2k5_menu_helmet_w2026", "apply_to_image")
        self.assertEqual(len(self.runs[False]["spies"][key].call_args_list), 1)
        self.assertEqual(self.runs[True]["spies"][key].call_args_list, [])

    def test_the_same_steps_ran_on_and_off(self):
        self.assertEqual(self.runs[True]["steps"], self.runs[False]["steps"])


EXTRACTION = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ROOT / "extracted")) / "ESPN NFL 2K5 (USA)"
PACK, XBE = EXTRACTION / "vc_53450030/0", EXTRACTION / "default.xbe"


@unittest.skipUnless(PACK.is_file() and XBE.is_file(),
                     "needs the retail pack 0 and default.xbe (NFL2K5_RETAIL_EXTRACTION / extracted/ at the repo root)")
class ScorebugKeepTests(unittest.TestCase):
    """The shipped (sprite) scorebug through ``runtime_apply_in_place``, the call ``_build`` makes, on a sparse disc
    carrying the retail pack's pinned inputs: Washington's panel with the option off and on."""

    @classmethod
    def setUpClass(cls):
        import shutil
        from mod_editor.core import nfl2k5_scorebug_resources as art, platform_compat as io
        from tests.mod_editor.test_nfl2k5_scorebug_resources import RetailTests
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.art = art
        cls.file = stack.enter_context(PACK.open("rb"))
        cls.before = art.PackView.from_fd(cls.file.fileno(), 0, PACK.stat().st_size)
        cls.xbe = XBE.read_bytes()
        cls._image = RetailTests.image
        real_write = io.pwrite

        def sparse_write(fd, data, offset):
            if offset >= os.fstat(fd).st_size and not bytes(data).strip(b"\0"):
                os.ftruncate(fd, offset + len(data))
                return len(data)
            return real_write(fd, data, offset)

        def sparse_copy(source, target):
            with Path(source).open("rb") as src, Path(target).open("wb") as dst:
                while block := src.read(art.READ_BLOCK):
                    if block.strip(b"\0"):
                        dst.write(block)
                    else:
                        dst.seek(len(block), 1)
                dst.truncate()
            return str(target)

        stack.enter_context(patch.object(io, "pwrite", new=sparse_write))
        stack.enter_context(patch.object(shutil, "copyfile", new=sparse_copy))
        cls.directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        cls.discs = {}
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        for keep in (False, True):
            path = cls.directory / f"keep-{keep}.iso"
            cls._image(cls, path)
            ingame.runtime_apply_in_place(path, keep_washington=keep)
            cls.discs[keep] = path

    def installed(self, path):
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        stream = path.open("rb")
        self.addCleanup(stream.close)
        entries, _ = ingame.layout.xc.parse_xdvdfs(stream.fileno(), path.stat().st_size)
        entry = entries["vc_53450030/0"]
        return self.art.PackView.from_fd(stream.fileno(), entry.byte_offset, entry.size)

    def appended(self, pack):
        from mod_editor.core import nfl2k5_scorebug_sprite as sprite
        added = sprite.probe_sizes()[1]
        start = self.art.HUD_START + self.art.HUD_SIZE
        return bytes(pack[start:start + added]), added

    def panel_pixels(self, data, name):
        """(white, gold, maroon, opaque) pixel counts of the appended panel texture ``name``."""
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        for chunk in ingame.tx.parse_chunks(data):
            decoded = ingame.tx.decode_chunk(data, chunk)[0]
            if chunk.kind == "TXTR" and ingame.tx.parse_texture(decoded, chunk).name == name:
                texture = ingame.tx.parse_texture(decoded, chunk)
                rgba = ingame.tx.texture_to_rgba(decoded, chunk, texture)
                px = [rgba[i:i + 4] for i in range(0, len(rgba), 4)]
                opaque = [p for p in px if p[3] > 200]
                return (sum(1 for p in opaque if min(p[:3]) > 225),
                        sum(1 for p in opaque if p[0] > 220 and 150 < p[1] < 210 and p[2] < 80),
                        sum(1 for p in opaque if 70 < p[0] < 130 and p[1] < 40 and p[2] < 40), len(opaque))
        self.fail(f"no appended texture {name}")

    def test_washingtons_panel_is_the_commanders_w_off_and_the_retail_redskins_mark_on(self):
        off, _ = self.appended(self.installed(self.discs[False]))
        on, _ = self.appended(self.installed(self.discs[True]))
        # sb29h0 is Washington's panel (asset code 29). The Commanders W is burgundy and gold with no white; the retail
        # Redskins mark has the white ring, feathers and face.
        white, gold, maroon, _ = self.panel_pixels(off, "sb29h0")
        self.assertEqual(white, 0)
        self.assertGreater(gold, 500)
        self.assertGreater(maroon, 1000)
        white, gold, maroon, opaque = self.panel_pixels(on, "sb29h0")
        self.assertGreater(white, 100)
        self.assertLess(gold, 300)
        self.assertLess(maroon, 200)
        self.assertGreater(opaque, 500)

    def test_every_other_club_keeps_its_2026_panel_and_the_rest_of_the_scorebug_is_unchanged(self):
        from mod_editor.core import nfl2k5_scorebug_sprite as sprite
        off, _ = self.appended(self.installed(self.discs[False]))
        on, _ = self.appended(self.installed(self.discs[True]))
        _data, receipt = sprite.appendix(self.before)
        at, differing = 0, []
        for row in receipt["components"]:
            if off[at:at + row["size"]] != on[at:at + row["size"]]:
                differing.append(row["name"])
            at += row["size"]
        self.assertEqual(differing, ["sb29h0"])
        self.assertEqual(len(off), len(on))

    def test_disc_state_reads_name_which_washington_the_disc_carries(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame, nfl2k5_scorebug_sprite as sprite
        for keep in (False, True):
            self.assertEqual(ingame.runtime_image_status(self.discs[keep]), "applied", keep)  # either form is the sprite
            pack = self.installed(self.discs[keep])
            self.assertEqual(self.art.runtime_pack_status(pack, probe="sprite"), "applied")
            self.assertEqual(sprite.pack_status(pack, widescreen=False, watermark="auto", keep_washington=keep), "applied")
            self.assertEqual(sprite.pack_status(pack, widescreen=False, watermark="auto", keep_washington=not keep), "foreign")

    def test_the_outer_only_reader_accepts_both_forms_and_refuses_a_damaged_washington_panel(self):
        from mod_editor.core import nfl2k5_scorebug_sprite as sprite
        art = self.art
        for keep in (False, True):
            pack = self.installed(self.discs[keep])
            added = sprite.probe_sizes()[1]
            size = art.HUD_SIZE + added
            read = lambda count, at, pack=pack: bytes(pack[art.HUD_START + at:art.HUD_START + at + count])
            self.assertEqual(sprite.gamedata_status(read, size), "applied", keep)
        pack = self.installed(self.discs[True])
        data, receipt = sprite.appendix(self.before)
        at = next(sum(r["size"] for r in receipt["components"][:i]) for i, r in enumerate(receipt["components"]) if r["name"] == "sb29h0")
        for offset in (art.HUD_SIZE + at + 40, art.HUD_SIZE + at + 82):  # the texture's name, then its plate/wing words
            def read(count, where, pack=pack, offset=offset):
                chunk = bytearray(pack[art.HUD_START + where:art.HUD_START + where + count])
                if where <= offset < where + count:
                    chunk[offset - where] ^= 1
                return bytes(chunk)
            self.assertEqual(sprite.gamedata_status(read, art.HUD_SIZE + sprite.probe_sizes()[1]), "foreign", offset)

    def test_a_rebuild_with_the_other_choice_is_refused_never_silently_converted(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        for keep in (False, True):
            copy = self.directory / f"again-{keep}.iso"
            import shutil
            shutil.copyfile(self.discs[keep], copy)
            # either layer names the refusal: "runtime scorebug files are mixed or foreign" (the strict read) or
            # "Foreign or mixed sprite scorebug resources" (the compiler's own)
            with self.assertRaisesRegex(ValueError, "(?i)mixed or foreign|foreign or mixed"):
                ingame.runtime_apply_in_place(copy, keep_washington=not keep)
            # the same choice again is the idempotent no-op
            self.assertEqual(ingame.runtime_apply_in_place(copy, keep_washington=keep)["image_growth"], 0)

    def test_keeping_needs_washingtons_retail_logo_and_says_so(self):
        from mod_editor.core import nfl2k5_scorebug_ingame as ingame
        was = self.art.TEAM_LOGOS["WAS"]
        path = self.directory / "converted-logo.iso"
        self._image(path)
        with path.open("r+b") as image:
            image.seek(64 * 2048 + was["pack_offset"] + 4000)
            image.write(b"\x5a")  # Washington's team logo is no longer the retail span
        with self.assertRaisesRegex(Exception, "retail team logo"):
            ingame.runtime_apply_in_place(path, keep_washington=True)


#: coord/BASE_DISC.md: the one clean full Studio build (Commanders conversion); override with NFL2K5_B81_BASE_DISC
BASE_DISC = os.environ.get("NFL2K5_B81_BASE_DISC", "/media/user/Storage/2K5-project/pos2-builds/full-20261120-032702/full.xiso.iso")


WITNESS_PROJECT = os.environ.get("NFL2K5_B81_WITNESS_PROJECT", "/media/user/b81work2/b81-stream-redskins-build/project-min.json")


class KeepStateTests(unittest.TestCase):
    """The state of the Keep Washington Redskins box read from a disc (``_inspect``'s names step)."""

    class FakeNames:
        """The two readers of nfl2k5_team_names_2026 for a disc shape: (rost, xbe) for the full conversion and for
        the kept form."""

        def __init__(self, full, kept):
            self.full, self.kept = full, kept

        def image_status(self, source, keep_washington=False):
            return (self.kept if keep_washington else self.full)[0]

        def xbe_status(self, xbe, keep_washington=False):
            return (self.kept if keep_washington else self.full)[1]

    def state(self, full, kept=("foreign", "foreign")):
        return build._names_and_keep_state(self.FakeNames(full, kept), "source", b"xbe")

    def test_only_a_retail_washington_offers_the_box(self):
        self.assertEqual(self.state(("retail", "retail"))[3], "retail")

    def test_a_disc_that_already_converted_washington_is_not_offered_the_box(self):
        # a plain Commanders conversion, and the real Studio build's shape: the ROST reads foreign (other roster
        # edits ride on it) beside an applied executable
        self.assertEqual(self.state(("applied", "applied"))[3], "foreign")
        self.assertEqual(self.state(("foreign", "applied"))[3], "foreign")
        self.assertEqual(self.state(("retail", "applied"))[3], "foreign")   # half converted
        self.assertEqual(self.state(("applied", "retail"))[3], "foreign")
        self.assertEqual(self.state(("foreign", "foreign"))[3], "foreign")   # not a supported source at all

    def test_a_disc_built_with_washington_kept_reads_applied(self):
        rost, xbe, kept, state = self.state(("foreign", "foreign"), kept=("applied", "applied"))
        self.assertEqual((rost, xbe, kept, state), ("applied", "applied", True, "applied"))
        # a kept ROST beside a converted executable is nothing this option wrote
        self.assertEqual(self.state(("foreign", "applied"), kept=("applied", "foreign"))[3], "foreign")

    @unittest.skipUnless(Path(BASE_DISC).is_file(),
                         "needs the shared base disc, a real Studio Commanders build (NFL2K5_B81_BASE_DISC; coord/BASE_DISC.md)")
    def test_the_real_commanders_build_is_not_offered_the_box_and_the_retail_disc_is(self):
        names = build._core_module("nfl2k5_team_names_2026")
        converted = Path(BASE_DISC)
        rost, xbe, kept, state = build._names_and_keep_state(names, converted, build._xbe_bytes(converted))
        self.assertEqual((rost, xbe, kept, state), ("foreign", "applied", False, "foreign"))
        retail = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))
        if not retail.is_file():
            self.skipTest("needs NFL2K5_RETAIL_XISO for the retail half of this check")
        rost, xbe, kept, state = build._names_and_keep_state(names, retail, build._xbe_bytes(retail))
        self.assertEqual((rost, xbe, kept, state), ("retail", "retail", False, "retail"))

    @unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe for a synthetic disc")
    def test_inspect_reads_the_boards_and_fans_with_the_kept_form_and_reports_the_box(self):
        names = build._core_module("nfl2k5_team_names_2026")
        boards = build._core_module("nfl2k5_board_kit")
        fans = build._core_module("nfl2k5_modern_fans")
        venues = build._core_module("nfl2k5_modern_venues_2026")
        calls = {}
        for kept in (True, False):
            def rost(source, keep_washington=False, kept=kept):
                return "applied" if (keep_washington and kept) else "foreign" if kept else "applied"

            def xbe(payload, keep_washington=False, kept=kept):
                return "applied" if (keep_washington and kept) else "foreign" if kept else "applied"
            with tempfile.TemporaryDirectory() as directory:
                disc = Path(directory) / "disc.iso"
                disc.write_bytes(image_with_xbe(RETAIL.read_bytes()))
                with patch.object(names, "image_status", side_effect=rost), patch.object(names, "xbe_status", side_effect=xbe), \
                        patch.object(boards, "image_report", return_value={"state": "applied", "skipped": []}) as board_read, \
                        patch.object(fans, "image_status", return_value="applied") as fan_read, \
                        patch.object(venues, "image_status", return_value="applied") as venue_read:
                    out = build._inspect(disc)
            calls[kept] = (board_read.call_args.kwargs["keep_washington"], fan_read.call_args.kwargs["keep_washington"],
                           venue_read.call_args.kwargs["keep_washington"])
            self.assertEqual(out["keep_washington_redskins"], "applied" if kept else "foreign")
        self.assertEqual(calls, {True: (True, True, True), False: (False, False, False)})


class ProjectBuildTests(unittest.TestCase):
    """The two project routes that reach ``service.build`` hand the plan's Washington filter to it."""

    DOCUMENT = {"edits": [{"kind": "torso", "asset_code": "29"}, {"kind": "torso", "asset_code": "28"},
                          {"kind": "p8_texture", "asset_id": "p8:53:pdalogo"}]}

    class Service:
        built = []

        def __init__(self, *_a, **_k):
            pass

        def preflight_project(self, _project):
            return ProjectBuildTests.DOCUMENT

        def build(self, cache, project, output, progress, **kwargs):
            self.built.append(kwargs)
            return "built"

    def run_plan(self, keep, route):
        from mod_editor.core import modpack_sources, nfl2k5_build_service as service_module, nfl2k5_source_cache as caches
        self.Service.built = []
        plan = build.BuildPlan("source.iso", "target.iso", keep_washington_redskins=keep)

        def fake_build(plan, progress=None, *, _project_builder=None, **_kwargs):
            return {"result": _project_builder("output.iso"), "steps": []}
        with patch.object(service_module, "Nfl2k5BuildService", self.Service), \
                patch.object(caches.Nfl2k5SourceCache, "index", return_value="cache"), \
                patch.object(build, "build", side_effect=fake_build), \
                patch.object(build, "preflight_project_options"), patch.object(build, "preflight_board_source"), \
                patch.object(build, "_edit_survival_snapshot", return_value=None):
            if route == "league":
                receipt = modpack_sources.build_project(plan, "project.json", None)
            else:
                from types import SimpleNamespace
                from mod_editor.core import nfl2k5_own_uniforms as own_uniforms
                session = SimpleNamespace(model_records=(), iter_project_png_edits=lambda: ())
                with patch.object(own_uniforms, "split", return_value=([], [])) as split:      # these edits name no files
                    receipt = build._build_with_project(plan, self.Service(), "cache", session, None)
                put_back = split.call_args.args[0]["edits"]     # what comes back at the end: never what was left out
                self.assertEqual(any(map(build._core_module("nfl2k5_keep_redskins").is_washington_edit, put_back)), not keep)
        return receipt, list(self.Service.built)

    def drops(self, kwargs):
        edit_filter = kwargs[0].get("edit_filter")
        return None if edit_filter is None else [e for e in self.DOCUMENT["edits"] if edit_filter(e)]

    def test_the_league_project_route_drops_washington_edits_only_when_kept(self):
        _, kept = self.run_plan(True, "league")
        self.assertEqual(len(self.drops(kept)), 2)
        _, converted = self.run_plan(False, "league")
        self.assertIsNone(converted[0].get("edit_filter"))

    def test_building_with_the_open_project_follows_the_flag_and_says_so(self):
        receipt, kept = self.run_plan(True, "session")
        self.assertEqual(len(self.drops(kept)), 2)
        note = next(row for row in receipt["steps"] if row["step"] == "keep_washington_project_edits")
        self.assertEqual(note["dropped"], 2)
        self.assertIn("2 Washington identity edits", note["user_notes"][0])
        receipt, converted = self.run_plan(False, "session")
        self.assertNotIn("edit_filter", converted[0])
        self.assertFalse([row for row in receipt["steps"] if row["step"] == "keep_washington_project_edits"])


class ReleaseShipsTheOptionTests(unittest.TestCase):
    """packaging/release-allowlist.txt ships every file the option needs, and the pages it links to."""

    @staticmethod
    def allowlist():
        lines = [line.strip() for line in (ROOT / "packaging/release-allowlist.txt").read_text(encoding="utf-8").splitlines()]
        entries = [line for line in lines if line and not line.startswith("#")]
        return {e for e in entries if not e.endswith("/")}, tuple(e for e in entries if e.endswith("/"))

    def shipped(self, path):
        exact, prefixes = self.allowlist()
        return path in exact or path.startswith(prefixes)

    def test_the_keep_module_the_venue_and_kit_layers_import_ships(self):
        import ast
        exact, _ = self.allowlist()
        importers = []
        for importer in ("mod_editor/core/nfl2k5_modern_venues_2026.py", "mod_editor/core/nfl2k5_kit_fixes_2026.py",
                         "mod_editor/core/modpack_sources.py"):
            self.assertIn(importer, exact)
            names = {name for node in ast.walk(ast.parse((ROOT / importer).read_text(encoding="utf-8")))
                     if isinstance(node, ast.ImportFrom)
                     for name in [alias.name for alias in node.names] + [node.module or ""]}
            if names & {"nfl2k5_keep_redskins", "nfl2k5_keep_redskins "} or any(n.endswith("nfl2k5_keep_redskins") for n in names):
                importers.append(importer)
        self.assertEqual(len(importers), 3)   # all three load it, so a stage without it fails to import
        self.assertTrue(self.shipped("mod_editor/core/nfl2k5_keep_redskins.py"))
        self.assertTrue((ROOT / "mod_editor/core/nfl2k5_keep_redskins.py").is_file())

    def test_every_page_the_shipped_help_links_inside_docs_mod_editor_ships(self):
        import re
        exact, _ = self.allowlist()
        missing = []
        for doc in sorted(e for e in exact if e.startswith("docs/mod_editor/") and e.endswith(".md")):
            for target in re.findall(r"\]\((?![a-z]+:)([^)\s#]+\.md)(?:#[^)]*)?\)", (ROOT / doc).read_text(encoding="utf-8")):
                resolved = os.path.normpath(os.path.join(os.path.dirname(doc), target))
                if resolved.startswith("docs/mod_editor/") and not self.shipped(resolved):
                    missing.append((doc, resolved))
        self.assertEqual(missing, [])
        self.assertTrue(self.shipped("docs/mod_editor/troubleshooting_history_field_art.md"))


@cache
def _available():
    return build.availability()


def _build_panel():
    from mod_editor.gui.build_panel_qt import BuildPanel
    # Each panel copies the same availability map and owns its widgets.
    return BuildPanel(available=_available())


class KeepPanelsAndPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def state(self, panel, value):
        return {"container": "xiso", "path": "/tmp/keep-washington.iso",
                "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                "keep_washington_redskins": value}

    def test_build_panel_says_why_a_converted_disc_cannot_keep(self):
        from mod_editor.gui.ux_text import KEEP_REDSKINS_FOREIGN_TIP, NOT_RECOGNIZED_BADGE
        panel = _build_panel()
        try:
            panel.apply_state(self.state(panel, "foreign"))
            box = panel.keep_washington_redskins_check
            self.assertFalse(box.isEnabled())
            self.assertFalse(box.isChecked())
            self.assertFalse(panel.plan().keep_washington_redskins)
            self.assertEqual(box.toolTip(), KEEP_REDSKINS_FOREIGN_TIP)
            self.assertIn("Commanders", box.toolTip())
            self.assertEqual(panel._badges["keep_washington_redskins"].text(), NOT_RECOGNIZED_BADGE)
            panel.apply_state(self.state(panel, "retail"))
            self.assertTrue(box.isEnabled())
            self.assertNotEqual(box.toolTip(), KEEP_REDSKINS_FOREIGN_TIP)
        finally:
            panel.deleteLater()

    def test_gameplay_page_says_the_same(self):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        from mod_editor.gui.ux_text import KEEP_REDSKINS_FOREIGN_TIP
        panel = GameplayPatchesPanel()
        try:
            panel.apply_state({"container": "xiso", "path": "/tmp/keep-washington.iso", "keep_washington_redskins": "foreign"})
            check = panel.checks["keep_washington_redskins"]
            self.assertFalse(check.isEnabled())
            self.assertEqual(check.toolTip(), KEEP_REDSKINS_FOREIGN_TIP)
        finally:
            panel.deleteLater()

    def test_team_name_details_follow_the_keep_box(self):
        panel = _build_panel()
        try:
            label = panel._detail_labels["team_names_2026"]
            washington = lambda text: "Washington Redskins (WAS) / Washington Commanders" in text
            self.assertTrue(washington(label.text()))
            panel.keep_washington_redskins_check.setChecked(True)
            self.assertFalse(washington(label.text()))
            self.assertIn("Keep Washington Redskins is ticked", label.text())
            self.assertIn("Las Vegas Raiders", label.text())     # every other club still converts
            panel.keep_washington_redskins_check.setChecked(False)
            self.assertTrue(washington(label.text()))
        finally:
            panel.deleteLater()

    def test_text_tab_team_name_preview_leaves_washington_alone_while_kept(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from mod_editor.gui.studio_qt import _EmbeddedOperationGuardedHost
        from mod_editor.core import nfl2k5_team_names_2026 as names
        from mod_editor.core.nfl2k5_text_catalog import Nfl2k5TextCatalog, RosterTeam
        assets = [SimpleNamespace(asset_id=f"nfl2k5.text.rost.5.{c['domain']}.{c['team_index']}.{c['field']}",
                                  value=c["retail"], label=c["field"]) for c in names.cells()]
        fields = tuple((key, f"nfl2k5.text.rost.5.team.25.{key}") for key in ("city", "nickname", "abbreviation"))
        team = RosterTeam("wsh", 5, "Roster", False, 25, "Washington Redskins", "25", fields, True, "")
        catalog = Nfl2k5TextCatalog((), assets, (team,), (), ())
        staged = {a.asset_id: a.value for a in assets}
        raw = SimpleNamespace(text_catalog_snapshot=lambda _: catalog,
                              text_value=lambda a: staged[a if isinstance(a, str) else a.asset_id], replace_text=Mock())
        keep = [False]
        host = _EmbeddedOperationGuardedHost(raw, requester="text", require_mutation_admission=lambda *_: None,
                                             team_names_enabled=lambda: True, keep_washington_enabled=lambda: keep[0])
        nickname = dict(fields)["nickname"]
        self.assertEqual(host.text_value(nickname), "Commanders")
        self.assertEqual(host.text_catalog_snapshot(None).teams[0].display_name, "Washington Commanders")
        keep[0] = True
        self.assertEqual(host.text_value(nickname), "Redskins")
        self.assertEqual(host.text_catalog_snapshot(None).teams[0].display_name, "Washington Redskins")
        keep[0] = False
        self.assertEqual(host.text_value(nickname), "Commanders")   # the override cache follows the box


class ReviewTwoTests(unittest.TestCase):
    """The review of 9249fa5e9 (12/05 21:02): each claim checked against the code and the real data."""

    FROZEN = Path(os.environ.get("NFL2K5_B81_FROZEN_PROJECT",
                                 "/media/user/Storage/2K5-project/beta81/v10-sources-128/assets/documents/frozen-project.json"))

    # -- item 2: which project edits are Washington's ------------------------------------------------------------
    def test_outer_29_is_chicago_and_washington_is_outer_53(self):
        from mod_editor.core import nfl2k5_scorebug_resources as art
        self.assertEqual((art.TEAM_LOGOS["CHI"]["outer"], art.TEAM_LOGOS["CHI"]["name"]), (29, "05_teamlogo_00_h0"))
        self.assertEqual((art.TEAM_LOGOS["WAS"]["outer"], art.TEAM_LOGOS["WAS"]["name"]), (53, "29_teamlogo_00_h0"))

    def test_chicago_art_stays_and_every_washington_outer_edit_goes(self):
        from mod_editor.core import nfl2k5_keep_redskins as keep
        edit = lambda kind, asset: {"kind": kind, "asset_id": asset}
        for asset in ("p8:29:05_teamlogo_00_h0", "p8:29:pdalogo"):                 # Chicago Bears
            self.assertFalse(keep.is_washington_edit(edit("p8_texture", asset)), asset)
        for asset in ("p8:53:29_teamlogo_00_h0", "p8:53:pdalogo",                 # Washington's logo outer
                      "p8:3868:splayer", "p8:4185:splayer",                       # 29H9 / 29A9 far-player atlases
                      "p8:3859:logo", "p8:4176:flipchip", "p8:3861:splayer"):
            self.assertTrue(keep.is_washington_edit(edit("p8_texture", asset)), asset)
        for outer in (3859, 3868, 4176, 4185):                                     # the sock edits of 29H0/29H9/29A0/29A9
            for tail in ("4:0:socks00", "4:1:socks00_mud"):
                self.assertTrue(keep.is_washington_edit(edit("uniform_equipment_texture", f"tset:{outer}:{tail}")), (outer, tail))
        for outer in (3858, 3869, 4175, 4186):                                     # the neighbours (28H9, 30H0, 28A9, 30A0)
            self.assertFalse(keep.is_washington_edit(edit("uniform_equipment_texture", f"tset:{outer}:4:0:socks00")), outer)
            self.assertFalse(keep.is_washington_edit(edit("p8_texture", f"p8:{outer}:splayer")), outer)

    def test_the_uniform_outers_are_the_catalogs_29_sets(self):
        import json
        from mod_editor.core import nfl2k5_keep_redskins as keep
        rows = json.loads((ROOT / "mod_editor/data/nfl2k5_uniform_equipment_export_catalog.v1.json").read_text())["rows"]
        outers = {row[0] for row in rows if row[1][:2] == "29" and row[1][2] in "HA"}
        self.assertEqual(outers, set(keep.WASHINGTON_UNIFORM_OUTERS))

    @unittest.skipUnless(FROZEN.is_file(), "needs the v10 frozen league project (NFL2K5_B81_FROZEN_PROJECT)")
    def test_the_real_league_project_loses_exactly_washingtons_edits(self):
        import json
        from mod_editor.core import nfl2k5_keep_redskins as keep
        edits = json.loads(self.FROZEN.read_text())["edits"]
        dropped = [e for e in edits if keep.is_washington_edit(e)]
        ids = {e.get("asset_id") for e in dropped}
        self.assertNotIn("p8:29:05_teamlogo_00_h0", ids)
        self.assertNotIn("p8:29:pdalogo", ids)
        for asset in ("p8:53:29_teamlogo_00_h0", "p8:53:pdalogo", "p8:3868:splayer", "p8:4185:splayer"):
            self.assertIn(asset, ids)
        self.assertEqual(sum(1 for e in dropped if e["kind"] == "uniform_equipment_texture"), 8)
        self.assertEqual(sum(1 for e in dropped if e["kind"] == "p8_texture"), 17)
        # nothing else of the project names a Washington outer
        self.assertFalse([e for e in edits if not keep.is_washington_edit(e)
                          and any(f":{o}:" in str(e.get("asset_id")) for o in keep.WASHINGTON_OUTERS)])

    # -- item 5: a project of nothing but Washington's edits ---------------------------------------------------------
    @unittest.skipUnless(Path(WITNESS_PROJECT).is_file(), "needs the lane's witness project (NFL2K5_B81_WITNESS_PROJECT)")
    def test_the_lanes_own_witness_project_drops_to_the_two_chicago_logos(self):
        """The witness project (174 edits) was cut with the old filter: 172 are Washington's and the other two are the
        Chicago logos that filter wrongly counted as Washington's. On 9249fa5e9 all 174 were dropped (an empty project)."""
        import json
        from mod_editor.core import nfl2k5_keep_redskins as keep
        edits = json.loads(Path(WITNESS_PROJECT).read_text())["edits"]
        self.assertEqual(len(edits), 174)
        left = keep.filter_project_edits(edits, keep_washington=True)
        self.assertEqual(sorted(e["asset_id"] for e in left), ["p8:29:05_teamlogo_00_h0", "p8:29:pdalogo"])

    def test_a_washington_only_project_builds_without_the_project_builder(self):
        from types import SimpleNamespace
        from mod_editor.core import modpack_sources, nfl2k5_build_service as service_module, nfl2k5_source_cache as caches
        document = {"edits": [{"kind": "torso", "asset_code": "29"}, {"kind": "p8_texture", "asset_id": "p8:53:pdalogo"}]}

        class Service:
            built = []

            def __init__(self, *_a, **_k):
                pass

            def preflight_project(self, _project):
                return document

            def build(self, *_a, **kwargs):
                self.built.append(kwargs)
                return "built"
        builds = []

        def fake_build(plan, progress=None, *, _project_builder=None, **_kwargs):
            builds.append(_project_builder)
            return {"steps": []}
        for route in ("league", "session"):
            Service.built, builds[:] = [], []
            plan = build.BuildPlan("source.iso", "target.iso", keep_washington_redskins=True)
            with patch.object(service_module, "Nfl2k5BuildService", Service), \
                    patch.object(caches.Nfl2k5SourceCache, "index", return_value="cache"), \
                    patch.object(build, "build", side_effect=fake_build), \
                    patch.object(build, "preflight_project_options"), patch.object(build, "preflight_board_source"):
                if route == "league":
                    modpack_sources.build_project(plan, "project.json", None)
                else:
                    session = SimpleNamespace(model_records=(), iter_project_png_edits=lambda: ())
                    receipt = build._build_with_project(plan, Service(), "cache", session, None)
                    note = next(row for row in receipt["steps"] if row["step"] == "keep_washington_project_edits")
                    self.assertEqual(note["dropped"], 2)
                    self.assertIn("only the gameplay options were built", note["user_notes"][0])
            self.assertEqual(Service.built, [], route)          # the backend (which refuses an empty edit list) is never called
            self.assertEqual(builds, [None], route)             # the gameplay build still runs, with no project builder
            # with the box off the same project goes to the backend as before
            Service.built, builds[:] = [], []
            plan = build.BuildPlan("source.iso", "target.iso", keep_washington_redskins=False)
            with patch.object(service_module, "Nfl2k5BuildService", Service), \
                    patch.object(caches.Nfl2k5SourceCache, "index", return_value="cache"), \
                    patch.object(build, "build", side_effect=lambda plan, progress=None, *, _project_builder=None, **_k:
                                 {"steps": [], "result": _project_builder("out.iso")}), \
                    patch.object(build, "preflight_project_options"), patch.object(build, "preflight_board_source"), \
                    patch.object(build, "_edit_survival_snapshot", return_value=None):
                if route == "league":
                    modpack_sources.build_project(plan, "project.json", None)
                else:
                    session = SimpleNamespace(model_records=(), iter_project_png_edits=lambda: ())
                    with patch("mod_editor.core.nfl2k5_own_uniforms.split", return_value=([], [])):     # these edits name no files
                        build._build_with_project(plan, Service(), "cache", session, None)
            self.assertEqual(len(Service.built), 1, route)

    # -- item 1: the 2026 venue art with Washington kept ---------------------------------------------------------------
    def test_kept_washington_has_no_field_loan_to_fit(self):
        import json
        from PIL import Image
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            Image.new("RGBA", (256, 128)).save(root / "panel.png")
            items = [dict(scene="field", material="endzone_N_" + part, size=[256, 128], file="panel.png", layer="overlay",
                          sha256=mv.sha((root / "panel.png").read_bytes())) for part in "LMR"]
            doc = dict(schema=mv.ART_SCHEMA, team="WAS", venue_prefix="s29", items=items, endzone_turf_from_field=True)
            (root / "manifest.json").write_text(json.dumps(doc))
            self.assertEqual(mv.field_normal_loan_prefixes(root), ("s29",))
            self.assertEqual(mv.field_normal_loan_prefixes(root, keep_washington=True), ())
            self.assertEqual(mv.field_prefix_loan_prefixes(root, keep_washington=True), ())

    def test_modern_surfaces_reads_the_venue_art_the_way_the_venue_step_wrote_it(self):
        from mod_editor.core import nfl2k5_modern_surfaces as surfaces, nfl2k5_modern_venues_2026 as mv
        with patch.object(mv, "image_report", return_value={"state": "applied", "venues": {}, "names_state": "applied"}) as read:
            surfaces._venue_readback("disc.iso", {"keep_washington": True, "bundles": {}})
            self.assertIs(read.call_args.kwargs["keep_washington"], True)
            surfaces._venue_readback("disc.iso", {"bundles": {}})
            self.assertIs(read.call_args.kwargs["keep_washington"], False)
        with patch.object(mv, "image_report", return_value={"state": "foreign", "venues": {}, "names_state": "foreign"}):
            with self.assertRaisesRegex(ValueError, "read-back failed after Modern surfaces"):
                surfaces._venue_readback("disc.iso", {"keep_washington": True})

    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XISO") and Path(os.environ.get("NFL2K5_RETAIL_XISO", "")).is_file(),
                         "needs NFL2K5_RETAIL_XISO")
    def test_the_real_retail_roster_reads_applied_only_with_the_kept_reading(self):
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        with mv._outer_image()(os.environ["NFL2K5_RETAIL_XISO"]) as archive:
            _, rost = mv._read_rost(archive)
        kept, _ = mv.rost_rename(rost, keep_washington=True)
        self.assertEqual(mv.rost_state(kept, keep_washington=True), "applied")
        self.assertEqual(mv.rost_state(kept, keep_washington=False), "foreign")   # why every later reader needs the flag

    # -- item 3: the uniform finish passes on the real retail Redskins kits ---------------------------------------------
    def test_the_finish_passes_skip_washingtons_four_kits_when_kept(self):
        from mod_editor.core import nfl2k5_glyph_fixes_2026 as glyph, nfl2k5_pants_hem_2026 as hem, nfl2k5_relief_2026 as relief
        washington = {"29H0", "29A0", "29H9", "29A9"}
        for module, document in ((hem, hem.spec()), (glyph, glyph.digits_b81()), (relief, relief.relief_b81u())):
            self.assertTrue(set(module.selectors(document)) & {"29H0", "29A0"}, module.__name__)
            self.assertFalse(set(module.selectors(document, keep_washington=True)) & washington, module.__name__)
            self.assertEqual(set(module.selectors(document)) - washington,
                             set(module.selectors(document, keep_washington=True)))
        self.assertEqual(set(hem.selectors()) & washington, washington)
        self.assertEqual(set(relief.selectors()) & washington, washington)

    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XISO") and Path(os.environ.get("NFL2K5_RETAIL_XISO", "")).is_file(),
                         "needs NFL2K5_RETAIL_XISO")
    def test_the_retail_redskins_kits_match_those_passes_input_pins(self):
        """The claim behind the fix, on the real retail disc: without the gate each pass would rewrite a retail chunk."""
        from mod_editor.core import nfl2k5_glyph_fixes_2026 as glyph, nfl2k5_pants_hem_2026 as hem, nfl2k5_relief_2026 as relief
        kits = glyph._read_kits(os.environ["NFL2K5_RETAIL_XISO"], ["29H0", "29A0", "29H9", "29A9"])
        self.assertEqual(set(kits), {"29H0", "29A0", "29H9", "29A9"})
        for selector, raw in kits.items():
            replacements, receipt = hem.compile_resource(selector, raw, strict=False)
            self.assertTrue(replacements, selector + " pants hem")                    # the retail bump map is the input pin
            rows = [r for r in relief.relief_b81u()["slots"] if r["selector"] == selector]
            self.assertTrue([r for r in rows if relief.state_of(r, raw)[0] == "before"], selector + " relief")
        replacements, _ = glyph.compile_resource("29H0", kits["29H0"], strict=False, document=glyph.digits_b81())
        self.assertTrue(replacements, "29H0 nameplate widths")

    # -- item 4: the executable ---------------------------------------------------------------------------------------------
    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE") and Path(os.environ.get("NFL2K5_RETAIL_XBE", "")).is_file(),
                         "needs NFL2K5_RETAIL_XBE")
    def test_a_commanders_executable_is_not_the_kept_form(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        retail = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        commanders, _ = names.apply_xbe(retail, keep_washington=False)
        kept, _ = names.apply_xbe(retail, keep_washington=True)
        self.assertEqual(names.xbe_status(commanders), "applied")
        self.assertEqual(names.xbe_status(commanders, keep_washington=True), "foreign")
        with self.assertRaisesRegex(ValueError, "foreign or mixed"):
            names.apply_xbe(commanders, keep_washington=True)
        self.assertEqual(names.xbe_status(kept, keep_washington=True), "applied")          # its own form still replays
        self.assertEqual(names.apply_xbe(kept, keep_washington=True)[1]["status"], "already_applied")
        self.assertEqual(names.xbe_status(retail, keep_washington=True), "retail")
        self.assertEqual(names.xbe_status(kept), "foreign")                                   # and is no Commanders build
        # a kept ROST beside a Commanders executable is a mixed disc: the box must not say "Already installed"
        class Mixed:
            image_status = staticmethod(lambda source, keep_washington=False: "applied" if keep_washington else "foreign")
            xbe_status = staticmethod(lambda xbe, keep_washington=False: names.xbe_status(xbe, keep_washington=keep_washington))
        rost, xbe, kept_flag, state = build._names_and_keep_state(Mixed, "disc", commanders)
        self.assertEqual((kept_flag, state), (False, "foreign"))

    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE") and Path(os.environ.get("NFL2K5_RETAIL_XBE", "")).is_file(),
                         "needs NFL2K5_RETAIL_XBE")
    def test_the_modern_form_takes_the_2026_menu_colours_and_nothing_else(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        retail = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        kept, _ = names.apply_xbe(retail, keep_washington=True)
        modern, receipt = names.apply_xbe(retail, keep_washington=True, washington_colours=True)
        self.assertEqual((names.washington_colours_state(kept), names.washington_colours_state(modern)),
                         ("retail", "applied"))
        image = names._xbe_image(retail)
        va, before, after = next(row[1:] for row in names.xbe_sites() if row[0] == "menu_colours.29")
        row = set(range(image.offset(va, len(before)), image.offset(va, len(before)) + len(before)))
        digests = {i for section in __import__("mod_editor.core.nfl2k5_bump_strength", fromlist=["_"])._sections(retail)
                   for i in range(section.header_offset + 36, section.header_offset + 56)}
        self.assertLessEqual({i for i in range(len(kept)) if kept[i] != modern[i]}, row | digests)
        self.assertEqual(names.xbe_status(modern, keep_washington=True), "applied")
        self.assertEqual(names.xbe_status(modern), "foreign")                                 # still no Commanders build
        self.assertIn("menu_colours.29", {site["label"] for site in receipt["sites"]})
        # a kept disc of the older form takes just the row; the finished form replays, also without the request
        self.assertEqual(names.apply_xbe(kept, keep_washington=True, washington_colours=True)[0], modern)
        self.assertEqual(names.apply_xbe(modern, keep_washington=True, washington_colours=True)[1]["status"], "already_applied")
        self.assertEqual(names.apply_xbe(modern, keep_washington=True)[0], modern)
        # the colour row without the key paths belongs to no build
        stray = bytearray(retail)
        at = image.offset(va, len(before))
        stray[at:at + len(before)] = after
        self.assertEqual(names.xbe_status(bytes(stray), keep_washington=True), "foreign")
        self.assertEqual(len(names.xbe_reservations(modern, keep_washington=True)),
                         len(names.xbe_reservations(kept, keep_washington=True)) + 1)

    # -- item 6 (low): Washington's ROST bytes stay retail --------------------------------------------------------------
    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XISO") and Path(os.environ.get("NFL2K5_RETAIL_XISO", "")).is_file(),
                         "needs NFL2K5_RETAIL_XISO")
    def test_keeping_washington_leaves_its_roster_pointers_at_retail(self):
        import struct
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv, nfl2k5_team_names_2026 as names
        with mv._outer_image()(os.environ["NFL2K5_RETAIL_XISO"]) as archive:
            entry = archive.entries[5]
            before = archive.read(entry.virtual_offset, entry.size)
        kept, _ = names.apply(before, keep_washington=True)
        full, _ = names.apply(before)
        changed = {i for i in range(len(before)) if before[i] != kept[i]}
        everything = {i for i in range(len(before)) if before[i] != full[i]}
        self.assertTrue(changed < everything)
        self.assertEqual(kept[10904:10908], before[10904:10908])      # team_label.25.nickname's pointer stays where retail has it
        self.assertEqual(kept[490746:490764], before[490746:490764])   # and so does the string it points at
        self.assertEqual(kept[497900:497962], before[497900:497962])   # Washington's own team block
        self.assertEqual(names.read_team_identities(kept)[25]["display"], "Washington Redskins")


class GrownRosterTests(unittest.TestCase):
    """on a real 128 MB Studio build the main ROST is the grown 827,488-byte arena layout, which the
    byte-exact name reader refuses ("foreign" for every name state), so a kept-Redskins disc read as not kept."""

    BUILD = Path(os.environ.get("NFL2K5_B81_GROWN_DISC", "/media/user/b81comb/full-20261130-010210/full.xiso.iso"))

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def grown_rost(cls):
        from mod_editor.core import nfl2k5_roster_records as rr
        with rr._outer_image()(cls.BUILD) as archive:
            entry = archive.entries[5]
            return archive.read(entry.virtual_offset, entry.size)

    @classmethod
    def kept_variant(cls, commanders):
        """The same grown roster with Washington's nickname back at the retail Redskins (in place, as the kept build writes)."""
        wide = lambda text: text.encode("utf-16le") + b"\0\0"
        return commanders.replace(wide("Commanders"), wide("Redskins").ljust(len(wide("Commanders")), b"\0"))

    @unittest.skipUnless(BUILD.is_file() and os.environ.get("NFL2K5_RETAIL_XBE"), "needs a real 128 MB build (NFL2K5_B81_GROWN_DISC) and NFL2K5_RETAIL_XBE")
    def test_the_byte_exact_reader_refuses_the_grown_roster_and_the_identity_reader_does_not(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        commanders = self.grown_rost()
        self.assertEqual(len(commanders), 827488)
        self.assertEqual(names.status(commanders), "foreign")                   # why every state used to be foreign
        self.assertEqual(names.image_status(self.BUILD), "foreign")
        self.assertEqual(names.identity_status(commanders), "applied")           # the Commanders conversion
        self.assertEqual(names.identity_status(commanders, keep_washington=True), "foreign")
        kept = self.kept_variant(commanders)
        self.assertNotEqual(kept, commanders)
        self.assertEqual(names.identity_status(kept, keep_washington=True), "applied")
        self.assertEqual(names.identity_status(kept), "foreign")                 # the kept form is no Commanders build

    @unittest.skipUnless(BUILD.is_file() and os.environ.get("NFL2K5_RETAIL_XBE"), "needs a real 128 MB build (NFL2K5_B81_GROWN_DISC) and NFL2K5_RETAIL_XBE")
    def test_a_grown_kept_disc_reads_kept_and_the_other_shapes_do_not(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        retail_xbe = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        kept_xbe, _ = names.apply_xbe(retail_xbe, keep_washington=True)
        commanders_xbe, _ = names.apply_xbe(retail_xbe)
        commanders = self.grown_rost()
        kept = self.kept_variant(commanders)

        class Disc:
            """names module facade for a disc whose ROST is ``rost`` (the exact reader refuses it, as on the real build)."""
            def __init__(self, rost):
                self.rost = rost
            image_status = staticmethod(lambda source, keep_washington=False: "foreign")
            xbe_status = staticmethod(names.xbe_status)
            def image_identity_status(self, source, keep_washington=False):
                return names.identity_status(self.rost, keep_washington=keep_washington)
        # (1) grown kept ROST + kept XBE: kept, "Already installed"
        self.assertEqual(build._names_and_keep_state(Disc(kept), "disc", kept_xbe), ("applied", "applied", True, "applied"))
        # (2) grown Commanders ROST + kept XBE is a mixed disc
        self.assertEqual(build._names_and_keep_state(Disc(commanders), "disc", kept_xbe)[2:], (False, "foreign"))
        # (3) grown Commanders ROST + Commanders XBE: the Commanders build (the shipped 128 MB shape)
        self.assertEqual(build._names_and_keep_state(Disc(commanders), "disc", commanders_xbe), ("foreign", "applied", False, "foreign"))
        # (4) a grown disc built without the 2026 names (retail identities, retail executable) may be told to keep
        class RetailNames(Disc):
            def image_identity_status(self, source, keep_washington=False):
                return "retail"
        self.assertEqual(build._names_and_keep_state(RetailNames(None), "disc", retail_xbe), ("foreign", "retail", False, "retail"))
        # ... but retail identities beside the Commanders executable are a half-converted disc
        self.assertEqual(build._names_and_keep_state(RetailNames(None), "disc", commanders_xbe)[3], "foreign")

    @unittest.skipUnless(BUILD.is_file() and os.environ.get("NFL2K5_RETAIL_XBE"), "needs a real 128 MB build (NFL2K5_B81_GROWN_DISC) and NFL2K5_RETAIL_XBE")
    def test_the_real_disc_state_reads_through_the_real_readers(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        retail_xbe = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        kept_xbe, _ = names.apply_xbe(retail_xbe, keep_washington=True)
        commanders_xbe, _ = names.apply_xbe(retail_xbe)
        self.assertEqual(build._names_and_keep_state(names, self.BUILD, commanders_xbe), ("foreign", "applied", False, "foreign"))
        self.assertEqual(build._names_and_keep_state(names, self.BUILD, kept_xbe)[2:], (False, "foreign"))

    def test_the_panels_tick_and_lock_the_box_for_the_grown_kept_state(self):
        panel = _build_panel()
        try:
            panel.apply_state({"container": "xiso", "path": "/tmp/x.iso", "keep_washington_redskins": "applied",
                               "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}})
            self.assertTrue(panel.keep_washington_redskins_check.isChecked())
            self.assertFalse(panel.keep_washington_redskins_check.isEnabled())
            self.assertTrue(panel.plan().keep_washington_redskins)
        finally:
            panel.deleteLater()

    # -- the in-place tweak passes fail closed -------------------------------------------------------------------
    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XBE"), "needs NFL2K5_RETAIL_XBE")
    def test_a_build_without_the_box_from_a_kept_disc_is_refused(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        retail_xbe = Path(os.environ["NFL2K5_RETAIL_XBE"]).read_bytes()
        kept_xbe, _ = names.apply_xbe(retail_xbe, keep_washington=True)
        commanders_xbe, _ = names.apply_xbe(retail_xbe)
        module = build._core_module("nfl2k5_team_names_2026")
        with patch.object(build, "_xbe_bytes", return_value=kept_xbe):
            with self.assertRaisesRegex(ValueError, "keeps Washington as the Redskins"):
                build._refuse_to_convert_a_kept_disc("disc.iso")                   # the kept executable alone is evidence
        # a kept roster beside an unrecognised executable is evidence too (the grown layout the exact reader refuses)
        with patch.object(build, "_xbe_bytes", return_value=retail_xbe), \
                patch.object(module, "image_identity_status", return_value="applied"):
            with self.assertRaisesRegex(ValueError, "keeps Washington as the Redskins"):
                build._refuse_to_convert_a_kept_disc("disc.iso")
        # a Commanders build or a retail disc is built as asked
        for xbe, identity in ((commanders_xbe, "foreign"), (retail_xbe, "retail"), (retail_xbe, "foreign")):
            with patch.object(build, "_xbe_bytes", return_value=xbe), patch.object(module, "image_identity_status", return_value=identity):
                build._refuse_to_convert_a_kept_disc("disc.iso")
        # nothing readable: no evidence either way, the build goes on as asked
        with patch.object(build, "_xbe_bytes", side_effect=OSError("no disc")):
            build._refuse_to_convert_a_kept_disc("disc.iso")

    @unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe for a synthetic disc")
    def test_build_refuses_a_kept_disc_before_any_pass_runs_and_builds_it_with_the_box_ticked(self):
        from mod_editor.core import nfl2k5_team_names_2026 as names
        kept_xbe, _ = names.apply_xbe(RETAIL.read_bytes(), keep_washington=True)
        passes = [(build._core_module("nfl2k5_pants_hem_2026"), "apply_to_image"),
                  (build._core_module("nfl2k5_glyph_fixes_2026"), "apply_digits_b81"),
                  (build._core_module("nfl2k5_relief_2026"), "apply_relief_b81u")]
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            spies = [stack.enter_context(patch.object(module, function, wraps=getattr(module, function)))
                     for module, function in passes]
            stack.enter_context(patch.object(build, "_xbe_bytes", return_value=kept_xbe))
            source = Path(directory) / "source.iso"
            source.write_bytes(image_with_xbe(RETAIL.read_bytes()))
            plan = build.BuildPlan(str(source), str(Path(directory) / "out.iso"), keep_washington_redskins=False)
            with self.assertRaisesRegex(ValueError, "keeps Washington as the Redskins"):
                build._build(plan, _preflight_only=True)
            self.assertEqual([spy.call_count for spy in spies], [0, 0, 0])
            # ticked, the same disc passes the check
            build._build(build.BuildPlan(str(source), str(Path(directory) / "out.iso"), keep_washington_redskins=True),
                         _preflight_only=True)

    # -- low: the venue names ------------------------------------------------------------------------------------------
    @unittest.skipUnless(os.environ.get("NFL2K5_RETAIL_XISO") and Path(os.environ.get("NFL2K5_RETAIL_XISO", "")).is_file(),
                         "needs NFL2K5_RETAIL_XISO")
    def test_a_roster_with_the_commanders_stadium_name_is_not_the_kept_venue_form(self):
        from mod_editor.core import nfl2k5_modern_venues_2026 as mv
        with mv._outer_image()(os.environ["NFL2K5_RETAIL_XISO"]) as archive:
            _, retail = mv._read_rost(archive)
        converted, _ = mv.rost_rename(retail, keep_washington=False)
        kept, _ = mv.rost_rename(retail, keep_washington=True)
        self.assertEqual(mv.rost_state(retail, keep_washington=True), "retail")
        self.assertEqual(mv.rost_state(converted), "applied")
        self.assertEqual(mv.rost_state(converted, keep_washington=True), "foreign")      # Washington's stadium already renamed
        self.assertEqual(mv.rost_state(kept, keep_washington=True), "applied")
        self.assertEqual(mv.rost_state(kept), "foreign")

        def washington(rost):
            from mod_editor.core import nfl2k5_roster_records as rr
            return next({k: text for k, (_t, text) in fields.items()}
                        for _o, fields in mv._mm()._stadium_records(rost[rr.RESOURCE_HEADER_SIZE:])
                        if fields["asset_code"][1] == mv.WASHINGTON_VENUE)
        # the kept form changes the town and nothing else of the record; its second run changes nothing
        self.assertEqual(washington(kept), dict(washington(retail), location="Landover, MD"))
        self.assertEqual(washington(converted)["location"], "Landover, MD")
        self.assertEqual(mv.rost_rename(kept, keep_washington=True)[0], kept)


class LockedOnBoxesTests(unittest.TestCase):
    """on a kept-Redskins disc the disabled, ticked "Already installed" box was silently unticked by opening
    the disc with a league project set (A), by any preset button (B) and by restoring a saved project (C); the plan then
    said keep=False and the fail-closed rebuild guard asked the user to tick a box they could not tick."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel_on_a_kept_disc(self, **extra):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        state = {"container": "xiso", "path": "/tmp/kept.iso", "keep_washington_redskins": "applied",
                 "team_names_2026": "applied", "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                 **extra}
        panel.apply_state(state)
        return panel, state

    def assert_locked_on(self, panel, flow):
        box = panel.keep_washington_redskins_check
        self.assertEqual((box.isEnabled(), box.isChecked(), panel.plan().keep_washington_redskins), (False, True, True), flow)
        self.assertNotIn("Commanders", panel._detail_labels["team_names_2026"].text(), flow)
        self.assertIn("Keep Washington Redskins is ticked", panel._detail_labels["team_names_2026"].text(), flow)

    def test_the_box_is_locked_on_when_the_disc_is_opened(self):
        panel, _state = self.panel_on_a_kept_disc()
        self.assert_locked_on(panel, "open")

    def test_flow_a_opening_the_disc_with_a_league_project_set(self):
        panel, state = self.panel_on_a_kept_disc()
        panel.softdrink_project_field.setText("/tmp/league.json")
        with patch.object(type(panel), "_softdrink_build_settings", return_value={"keep_washington_redskins": False}):
            panel.apply_state(state)          # the second open runs restore_project_build_settings over the new disc
        self.assert_locked_on(panel, "A")

    def test_flow_b_every_preset_button(self):
        for preset in build.PRESETS:
            panel, _state = self.panel_on_a_kept_disc()
            panel.apply_preset(preset)
            self.assert_locked_on(panel, "B " + preset)

    def test_flow_c_restoring_a_saved_project_or_opening_one(self):
        from mod_editor.core import nfl2k5_build_settings as saved
        panel, _state = self.panel_on_a_kept_disc()
        for settings in ({"keep_washington_redskins": False}, {}, saved.from_plan(build.BuildPlan("s", "t"))):
            panel.restore_project_build_settings(settings)
            self.assert_locked_on(panel, f"C {sorted(settings)[:2]}")

    def test_no_flow_ever_flips_the_box_or_the_listeners_see_it_untick(self):
        panel, state = self.panel_on_a_kept_disc()
        seen = []
        panel.keep_washington_redskins_check.toggled.connect(seen.append)       # the Details label and the Text tab preview
        panel.apply_preset("softdrink_basic")
        panel.restore_project_build_settings({})
        panel.apply_state(state)
        self.assertNotIn(False, seen)

    def test_listeners_hear_when_a_restore_ticks_the_box(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        panel.apply_state({"container": "xiso", "path": "/tmp/retail.iso", "keep_washington_redskins": "retail",
                           "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}})
        seen = []
        panel.keep_washington_redskins_check.toggled.connect(seen.append)
        panel.restore_project_build_settings({"keep_washington_redskins": True})      # restore runs with signals blocked
        self.assertEqual(seen, [True])
        self.assertNotIn("Commanders", panel._detail_labels["team_names_2026"].text())

    def test_the_whole_class_of_locked_on_boxes_survives_the_same_flows(self):
        """Every box the panel locks on for an installed change (about forty: the 2026 art, the K128 pieces, the clock rules,
        the ESPN marks...) goes through the same preset and restore paths; none may be unticked by them."""
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        boxes = panel._boxes()
        state = {"container": "xiso", "path": "/tmp/installed.iso", **{key: "applied" for key in boxes},
                 "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}}
        free = {"realistic_flight", "arc_by_distance"}           # the preset sets these two itself, as it always did

        def locked():
            return {key for key, box in boxes.items() if box.isChecked() and not box.isEnabled()} - free
        panel.apply_state(state)
        before = locked()
        self.assertIn("keep_washington_redskins", before)
        self.assertGreater(len(before), 20)
        panel.softdrink_project_field.setText("/tmp/league.json")
        with patch.object(type(panel), "_softdrink_build_settings", return_value={}):
            panel.apply_state(state)
        self.assertEqual(before - locked(), set(), "A")
        panel.softdrink_project_field.setText("")
        for preset in build.PRESETS:
            panel.apply_state(state)
            panel.apply_preset(preset)
            self.assertEqual(before - locked(), set(), "B " + preset)
        panel.apply_state(state)
        panel.restore_project_build_settings({})
        self.assertEqual(before - locked(), set(), "C")

    def test_the_gameplay_page_keeps_the_box_locked_through_a_refresh_and_a_screen_level_change(self):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        panel = GameplayPatchesPanel()
        self.addCleanup(panel.deleteLater)
        panel.apply_state({"container": "xiso", "path": "/tmp/kept.iso", "keep_washington_redskins": "applied"})
        check = panel.checks["keep_washington_redskins"]
        for _ in range(2):
            panel._refresh()
            self.assertEqual((check.isEnabled(), check.isChecked(), panel.plan().keep_washington_redskins), (False, True, True))
        check.setChecked(False)                      # a stale unticked box (e.g. after a source reload) is put back
        panel._refresh()
        self.assertTrue(check.isChecked())


class DisabledBoxesFollowTheDiscTests(unittest.TestCase):
    """"locked on" must come from the open disc's state, never from the widget. A disabled box is not a choice
    a preset or a saved project makes: restore ticked disabled boxes (a Commanders disc's "Not recognized" keep box, the
    disc-only boxes on a bare executable, boxes of a fresh panel, an unavailable option), and the round-4 rule then mistook them
    for installed changes and latched them on for good."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def disc(self, panel, name, **state):
        return {"container": "xiso", "path": f"/tmp/{name}.iso", "team_names_2026": "applied",
                "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}, **state}

    def shown(self, panel):
        box = panel.keep_washington_redskins_check
        return box.isEnabled(), box.isChecked(), panel.plan().keep_washington_redskins

    def test_r1a_switching_from_a_kept_disc_to_a_commanders_disc_with_a_league_project(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        panel.softdrink_project_field.setText("/tmp/league.json")
        kept = self.disc(panel, "kept", keep_washington_redskins="applied")
        commanders = self.disc(panel, "comm", keep_washington_redskins="foreign")
        with patch.object(type(panel), "_softdrink_build_settings", return_value={"keep_washington_redskins": True}):
            panel.apply_state(kept)
            self.assertEqual(self.shown(panel), (False, True, True))
            panel.apply_state(commanders)                      # the project (saved on a kept disc) says keep
        self.assertEqual(self.shown(panel), (False, False, False))
        self.assertEqual(panel._badges["keep_washington_redskins"].text(), "Not recognized by this Studio")
        self.assertIn("Commanders", panel._detail_labels["team_names_2026"].text())
        panel.apply_preset("softdrink_basic")
        panel.restore_project_build_settings({"keep_washington_redskins": False})
        self.assertEqual(self.shown(panel), (False, False, False))

    def test_r1b_a_saved_redskins_project_on_a_commanders_disc_with_both_tabs_linked(self):
        from mod_editor.gui.gameplay_patches_panel_qt import GameplayPatchesPanel
        from mod_editor.gui.gameplay_project_ui import GameplayBuildLink
        build_panel, gameplay = _build_panel(), GameplayPatchesPanel()
        self.addCleanup(build_panel.deleteLater)
        self.addCleanup(gameplay.deleteLater)
        GameplayBuildLink(build_panel, gameplay, lambda: None)
        commanders = self.disc(build_panel, "comm", keep_washington_redskins="foreign")
        build_panel.apply_state(commanders)
        gameplay.apply_state(commanders)
        build_panel.restore_project_build_settings({"keep_washington_redskins": True})
        self.assertEqual((build_panel.plan().keep_washington_redskins, gameplay.plan().keep_washington_redskins), (False, False))
        build_panel.apply_preset("softdrink_basic")
        build_panel.restore_project_build_settings({"keep_washington_redskins": False})
        self.assertEqual((build_panel.plan().keep_washington_redskins, gameplay.plan().keep_washington_redskins), (False, False))

    def test_r2_a_bare_executable_takes_nothing_from_a_saved_project(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        panel.apply_state({"container": "xbe", "path": "/tmp/default.xbe", "catch_slider": "retail"})
        panel.restore_project_build_settings({"team_names_2026": True, "keep_washington_redskins": True,
                                              "scorebug_runtime": True, "modern_venues_2026": "/tmp/venues.zip"})
        for step in ("project", "preset", "empty project"):
            plan = panel.plan()
            self.assertEqual((plan.team_names_2026, plan.keep_washington_redskins, plan.scorebug_runtime,
                              panel.modern_venues_check.isChecked()), (False, False, False, False), step)
            if step == "project":
                panel.apply_preset("softdrink_basic")
            elif step == "preset":
                panel.restore_project_build_settings({})

    def test_r3_a_fresh_panel_with_no_disc_holds_the_projects_choices_until_a_disc_decides(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        disabled = [key for key, box in panel._boxes().items() if not box.isEnabled()
                    and (key.startswith("modern_") or key in ("team_names_2026", "keep_washington_redskins", "scorebug_runtime"))]
        self.assertGreater(len(disabled), 5)
        panel.restore_project_build_settings({key: True for key in disabled})
        self.assertEqual([key for key in disabled if not panel._boxes()[key].isChecked()], [])   # gated, yet kept (Share -> Customize)
        panel.restore_project_build_settings({})                                                    # an empty project clears them
        self.assertEqual([key for key in disabled if panel._boxes()[key].isChecked()], [])

    def test_r4_an_unavailable_option_stays_off_whatever_a_project_says(self):
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel(available={"custom_intro": False})
        self.addCleanup(panel.deleteLater)
        panel.apply_state({"container": "xiso", "path": "/tmp/retail.iso", "custom_intro": "retail",
                           "screen_timing_details": {"level": "D"}})
        panel.restore_project_build_settings({"custom_intro": "/tmp/a.bik"})
        panel.restore_project_build_settings({})
        self.assertEqual((panel.custom_intro_check.isEnabled(), panel.custom_intro_check.isChecked(),
                          panel.custom_intro_field.text()), (False, False, ""))

    def test_an_enabled_box_still_takes_its_value_from_a_saved_project(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        panel.apply_state(self.disc(panel, "retail", keep_washington_redskins="retail", team_names_2026="retail"))
        self.assertEqual(self.shown(panel), (True, False, False))
        panel.restore_project_build_settings({"keep_washington_redskins": True, "team_names_2026": True})
        self.assertEqual(self.shown(panel), (True, True, True))
        self.assertTrue(panel.plan().team_names_2026)
        panel.restore_project_build_settings({})
        self.assertEqual(self.shown(panel), (True, False, False))

    def test_a_different_disc_derives_every_locked_box_again(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        boxes = panel._boxes()
        state = lambda value: {"container": "xiso", "path": "/tmp/x.iso", **{key: value for key in boxes},
                               "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}}
        panel.apply_state(state("applied"))
        first = panel._locked_on_keys
        self.assertIn("keep_washington_redskins", first)
        self.assertGreater(len(first), 20)
        panel.apply_state(state("retail"))                         # another disc that carries none of it
        self.assertEqual(panel._locked_on_keys & first, frozenset())
        self.assertFalse([key for key in first if boxes[key].isChecked() and not boxes[key].isEnabled()])
        panel.apply_state(state("applied"))
        self.assertEqual(panel._locked_on_keys, first)


class RestoreMatrixTests(unittest.TestCase):
    """three rounds in a row a fix in the restore/preset code broke a neighbouring flow, so this one
    table covers the whole matrix and asserts from first principles, one cell per (disc context, action):

    * with NO disc open a saved project's choices survive, gated ones included (a disabled box just holds the value until a disc
      decides), and restore({}) clears them;
    * with a disc open, the boxes that are disabled and ticked are exactly the ones THAT DISC locks on (a fresh open of the
      same disc shows them); a box disabled for any other reason (not recognized, bare executable, unavailable, 64 MB lock) is
      never ticked by a preset or a project; the enabled boxes take the project's choices;
    * a project's choice for a box the disc does not allow comes back on a disc that does (the league project carried across);
    * plan() agrees with what the boxes show.

    A failing cell is named in the report; the whole table runs before it fails (NFL2K5_MATRIX_OUT writes the list to a file)."""

    FREE = frozenset({"realistic_flight", "arc_by_distance"})      # the throw presets set these two themselves, as always
    # The other starting states run in test_b81_keep_washington_restore.py.
    CONTEXTS = [("retail", 128), ("retail", 64), ("kept", 128), ("commanders", 128), ("delegated", 128)]
    SECOND = [("retail", 128), ("commanders", 128), ("kept", 128), ("xbe", 128), ("foreign", 128)]
    RECIPE = Path(os.environ.get("NFL2K5_B81_RECIPE_DEFAULT", "/media/user/b81work2/b81-stream-redskins-build/recipe-default.json"))

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        from mod_editor.core import nfl2k5_console_memory as memory, nfl2k5_build_settings as saved
        cls.app = QApplication.instance() or QApplication([])
        defaults = saved.defaults()
        # (hires_pack needs a folder and is reset by every disc read: not a plain project choice)
        cls.req128 = [key for key in memory.requires_128() if isinstance(defaults.get(key), bool) and key != "hires_pack"]
        # (momentum_contact and music_userlist need their parent switch, so a bare project cannot hold them: the real v10
        # recipe in the Share cells carries both with their parents)
        gated = {"modern_metlife": True, "modern_sofi": True, "coach_ai": True, "qb_spy": True,
                 "espn_marks_2026": True, "espn_wipes_boards_2026": True, "scorebug_runtime": True,
                 "team_names_2026": True, "front_office_delegation": True}
        cls.projects = {name: {"console_memory": 128, **gated, "keep_washington_redskins": keep,
                               **{key: True for key in cls.req128}}
                        for name, keep in (("redskins", True), ("commanders", False))}
        cls.cache = {}

    # -- contexts ---------------------------------------------------------------------------------------------------------
    def state(self, panel, name):
        keys = list(panel._boxes())
        level = {"screen_timing_details": {"level": panel.screen_timing_combo.currentText()}}
        if name == "xbe":
            return {"container": "xbe", "path": "/tmp/default.xbe", "catch_slider": "retail"}
        base = {"container": "xiso", "path": f"/tmp/{name}.iso", **level}
        if name == "retail":
            return {**base, **{key: "retail" for key in keys}}
        if name == "foreign":
            return {**base, **{key: "foreign" for key in keys}}
        if name == "delegated":       # the Front Office delegation owner is already installed on this disc
            return {**base, **{key: "retail" for key in keys}, "front_office_delegation": "applied"}
        applied = "applied" if name == "kept" else "foreign"
        return {**base, **{key: "retail" for key in keys}, "keep_washington_redskins": applied, "team_names_2026": "applied"}

    def new_panel(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        return panel

    def open(self, panel, context):
        name, memory = context
        if name != "none":
            panel.apply_state(self.state(panel, name))
        if memory == 64:
            panel.set_console_memory(64)

    def locked(self, panel):
        return frozenset(key for key, box in panel._boxes().items() if box.isChecked() and not box.isEnabled()) - self.FREE

    def enabled(self, panel):
        return frozenset(key for key, box in panel._boxes().items() if box.isEnabled())

    def mismatches(self, panel):
        plan = panel.plan()
        return frozenset(key for key, box in panel._boxes().items()
                         if isinstance(getattr(plan, key, None), bool) and getattr(plan, key) != box.isChecked())

    def baseline(self, context):
        if context not in self.cache:
            panel = self.new_panel()
            self.open(panel, context)
            self.cache[context] = (self.locked(panel), self.enabled(panel), self.mismatches(panel))
        return self.cache[context]

    # -- the checks -------------------------------------------------------------------------------------------------------
    def check_disc(self, panel, context, problems, cell):
        locked, enabled, mismatched = self.baseline(context)
        now = self.locked(panel)
        if now != locked:
            problems.append(f"{cell}: disabled+ticked boxes differ from what the disc locks on: "
                            f"latched {sorted(now - locked)}, lost {sorted(locked - now)}")
        extra = self.mismatches(panel) - mismatched
        if extra and context[0] != "none":      # (with no disc plan() leaves the source-gated boxes out by design)
            problems.append(f"{cell}: plan() disagrees with the boxes for {sorted(extra)}")

    def check_project_applied(self, panel, project, context, problems, cell):
        locked, enabled, _ = self.baseline(context)
        uncontrolled = sorted(key for key, value in project.items() if value is True and key not in panel._boxes()
                              and key != "console_memory")
        if uncontrolled:        # an option the project turns on that the Build page has no control for is dropped silently
            problems.append(f"{cell}: the Build page has no control for {uncontrolled}")
        wanted = {key for key, value in project.items() if value is True and key in panel._boxes()}
        if context[0] == "none":
            missing = {key for key in wanted if not panel._boxes()[key].isChecked()}
        else:
            lock_lifts = set(getattr(panel, "_memory_locks", {}))
            missing = {key for key in wanted if key in enabled and not panel._boxes()[key].isChecked()}
            missing -= lock_lifts
        if missing:
            problems.append(f"{cell}: the project's choices did not survive for {sorted(missing)}")

    def run_table(self, cells):
        from PyQt5.QtCore import QEvent
        problems = []
        for cell, action in cells:
            try:
                action(problems, cell)
            except Exception as exc:        # a cell that raises is a failing cell, not the end of the table
                problems.append(f"{cell}: raised {type(exc).__name__}: {str(exc)[:160]}")
            finally:
                # Release the cell's panels and drain queued widget events.
                self.doCleanups()
                self.app.sendPostedEvents(None, QEvent.DeferredDelete)
                self.app.sendPostedEvents()
        out = os.environ.get("NFL2K5_MATRIX_OUT")
        if out:
            Path(out).write_text("\n".join(problems) + "\n", encoding="utf-8")
        self.assertEqual(problems, [], f"{len(problems)} failing cells")

    # -- the table --------------------------------------------------------------------------------------------------------
    def cells(self):
        cells = []
        from mod_editor.core import mod_build
        for context in self.CONTEXTS:
            label = f"{context[0]}@{context[1]}"

            def opened(problems, cell, context=context):
                panel = self.new_panel()
                self.open(panel, context)
                self.check_disc(panel, context, problems, cell)
            cells.append((f"{label} open", opened))
            for preset in mod_build.PRESETS:
                def with_preset(problems, cell, context=context, preset=preset):
                    panel = self.new_panel()
                    self.open(panel, context)
                    panel.apply_preset(preset)
                    self.check_disc(panel, context, problems, cell)
                cells.append((f"{label} preset {preset}", with_preset))
            for name in ("redskins", "commanders"):
                def restored(problems, cell, context=context, name=name):
                    panel = self.new_panel()
                    self.open(panel, context)
                    panel.restore_project_build_settings(self.projects[name])
                    if context[0] != "none":
                        self.check_disc(panel, context, problems, cell)
                    self.check_project_applied(panel, self.projects[name], context if context[0] == "none" else
                                               (context[0], 128 if context[1] == 64 else context[1]), problems, cell)
                cells.append((f"{label} restore {name}", restored))

            def emptied(problems, cell, context=context):
                panel = self.new_panel()
                self.open(panel, context)
                panel.restore_project_build_settings(self.projects["redskins"])
                panel.restore_project_build_settings({})
                if context[0] == "none":
                    from mod_editor.core import nfl2k5_build_settings as saved
                    defaults = saved.defaults()          # an empty project means the defaults, a few of which are on
                    left = sorted(key for key, box in panel._boxes().items() if box.isChecked() and defaults.get(key) is not True
                                  and key not in self.FREE)
                    if left:
                        problems.append(f"{cell}: restore({{}}) left {left} ticked")
                else:
                    self.check_disc(panel, (context[0], 128 if context[1] == 64 else context[1]), problems, cell)
            cells.append((f"{label} restore then empty", emptied))
            for second in self.SECOND:
                for first_action in ("preset", "redskins", "commanders"):
                    def then_second(problems, cell, context=context, second=second, first_action=first_action):
                        panel = self.new_panel()
                        self.open(panel, context)
                        if first_action == "preset":
                            panel.apply_preset("softdrink_basic")
                        else:
                            panel.restore_project_build_settings(self.projects[first_action])
                        panel.softdrink_project_field.setText("/tmp/league.json")          # the league project is carried across
                        panel.apply_state(self.state(panel, second[0]))
                        if second[1] == 64:
                            panel.set_console_memory(64)
                        self.check_disc(panel, second, problems, cell)
                        if first_action != "preset":      # the choice the first disc could not take is made where it can
                            self.check_project_applied(panel, self.projects[first_action], second, problems, cell)
                    cells.append((f"{label} {first_action} then open {second[0]}@{second[1]}", then_second))
        for name, memory in self.CONTEXTS:
            if name == "none" or memory != 128:
                continue
            def to_64_and_back(problems, cell, name=name):
                # a project made at 64 MB that asks for the 128 MB-only options (the Front Office delegation among them): they are
                # off while the 64 MB target holds them; at 128 MB the ones this disc could take come back (locks[key][0]), and
                # the ones the disc cannot take never latch on
                panel = self.new_panel()
                self.open(panel, (name, 128))
                locked, enabled, _ = self.baseline((name, 128))
                asked = {key: True for key in self.req128 if key in panel._boxes()}
                panel.restore_project_build_settings({"console_memory": 64, **asked})
                held = sorted(key for key in asked if panel._boxes()[key].isChecked() and key not in locked)
                if panel.console_memory() != 64 or held:
                    problems.append(f"{cell}: at 64 MB the 128 MB-only options still read on: {held} (target {panel.console_memory()})")
                if panel.plan().front_office_delegation and "front_office_delegation" not in locked:
                    problems.append(f"{cell}: a 64 MB plan asks for the Front Office delegation")
                panel.set_console_memory(128)
                back = {key for key in asked if panel._boxes()[key].isChecked()}
                want = {key for key in asked if key in enabled or key in locked}
                if back != want:
                    problems.append(f"{cell}: back at 128 MB the choices differ: only-back {sorted(back - want)}, "
                                    f"missing {sorted(want - back)}")
            cells.append((f"{name}@128 64 MB project then 128", to_64_and_back))
        for context in self.CONTEXTS:
            def shared(problems, cell, context=context):
                from mod_editor.core import mod_build, modpack_sources, nfl2k5_build_settings
                recipe = json.loads(self.RECIPE.read_text())
                # b82: an older option whose place a chosen new one takes goes off by itself, on the page and in a build
                planned = mod_build._without_replaced_options(modpack_sources.build_plan(recipe))[0]
                panel = self.new_panel()
                wanted = {key for key in panel._boxes() if getattr(planned, key, None) is True}
                panel.load_softdrink_sources(recipe)
                missing = sorted(key for key in wanted if not panel._boxes()[key].isChecked())
                if missing:
                    problems.append(f"{cell}: before a disc the recipe's {len(missing)} choices lost: {missing}")
                self.open(panel, context)
                after = self.new_panel()
                self.open(after, (context[0], 128))
                after.restore_project_build_settings(nfl2k5_build_settings.from_plan(planned))
                if context[1] == 128:
                    got = frozenset(key for key, box in panel._boxes().items() if box.isChecked() and box.isEnabled())
                    want = frozenset(key for key, box in after._boxes().items() if box.isChecked() and box.isEnabled())
                    if got != want and context[0] != "none":
                        problems.append(f"{cell}: choosing the recipe before the disc differs from after: "
                                        f"only-before {sorted(got - want)}, only-after {sorted(want - got)}")
                if context[0] != "none":
                    self.check_disc(panel, context, problems, cell)
            if os.path.isfile(str(self.RECIPE)):
                cells.append((f"share v10 recipe then open {context[0]}@{context[1]}", shared))
        return cells

    def test_the_table(self):
        self.run_table(self.cells())


class RestoreBlockersTests(unittest.TestCase):
    """The two regressions of these flows, named on their own (the table above covers them too)."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    RECIPE = RestoreMatrixTests.RECIPE

    @unittest.skipUnless(RECIPE.is_file(), "needs the lane's v10 recipe (NFL2K5_B81_RECIPE_DEFAULT)")
    def test_share_customize_keeps_every_choice_of_the_v10_recipe_before_a_disc_is_picked(self):
        from dataclasses import fields
        from mod_editor.core import mod_build, modpack_sources
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        recipe = json.loads(self.RECIPE.read_text())
        planned, notes = mod_build._without_replaced_options(modpack_sources.build_plan(recipe))
        panel.load_softdrink_sources(recipe)
        for new, (older, note) in mod_build.REPLACED_BY.items():     # b82: only these go off by themselves, and the page says why
            if note in notes:
                self.assertFalse(panel._boxes()[older].isChecked())
                self.assertIn("Off while", panel._helpers[older].text())
        panel.apply_state({"container": "xiso", "path": "/tmp/retail.iso", **{key: "retail" for key in panel._boxes()},
                           "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}})
        shown = panel.plan()
        dropped = [f.name for f in fields(planned) if isinstance(getattr(planned, f.name), bool) and getattr(planned, f.name)
                   and not getattr(shown, f.name)]
        self.assertEqual(dropped, [])          # 14 features (the 8 modern stadiums, ESPN marks and wipes, ...) were dropped

    def test_restoring_a_128_mb_project_at_64_mb_latches_nothing_on_a_bare_executable_or_a_foreign_disc(self):
        from mod_editor.core import nfl2k5_console_memory as memory, nfl2k5_build_settings as saved
        defaults = saved.defaults()
        required = [key for key in memory.requires_128() if isinstance(defaults.get(key), bool) and key != "hires_pack"]
        for name, state in (("bare executable", {"container": "xbe", "path": "/tmp/default.xbe", "catch_slider": "retail"}),
                            ("foreign disc", {"container": "xiso", "path": "/tmp/foreign.iso"})):
            with self.subTest(name):
                panel = _build_panel()
                self.addCleanup(panel.deleteLater)
                if name == "foreign disc":
                    state = {**state, **{key: "foreign" for key in panel._boxes()},
                             "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}}
                panel.apply_state(state)
                panel.set_console_memory(64)
                panel.restore_project_build_settings({"console_memory": 128, **{key: True for key in required if key in panel._boxes()}})
                panel.restore_project_build_settings({})
                self.assertEqual([key for key in required if key in panel._boxes() and panel._boxes()[key].isChecked()], [])

    def test_a_project_choice_a_disabled_box_could_not_take_comes_back_on_the_next_disc(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        level = {"level": panel.screen_timing_combo.currentText()}
        commanders = {"container": "xiso", "path": "/tmp/comm.iso", "screen_timing_details": level,
                      **{key: "retail" for key in panel._boxes()}, "keep_washington_redskins": "foreign", "team_names_2026": "applied"}
        retail = {"container": "xiso", "path": "/tmp/retail.iso", "screen_timing_details": level,
                  **{key: "retail" for key in panel._boxes()}}
        panel.apply_state(commanders)
        panel.restore_project_build_settings({"keep_washington_redskins": True})
        self.assertFalse(panel.keep_washington_redskins_check.isChecked())            # this disc cannot keep them
        panel.softdrink_project_field.setText("/tmp/league.json")                      # the project is carried to the next disc
        panel.apply_state(retail)
        self.assertEqual((panel.keep_washington_redskins_check.isEnabled(), panel.keep_washington_redskins_check.isChecked()),
                         (True, True))
        panel.apply_preset("softdrink_basic")                                           # a preset replaces the selection
        panel.apply_state(commanders)
        panel.apply_state(retail)
        self.assertFalse(panel.keep_washington_redskins_check.isChecked())



class EveryOwnerHasAControlTests(unittest.TestCase):
    """The merge found the Build page had no control for front_office_delegation although every preset turns it on, so a
    project restored through Share -> Customize silently dropped it. Every boolean option a preset or the v10 recipe can turn on
    must have a control the user sees (a Build box, or the named alternative control below), so this kind of gap cannot return."""

    RECIPE = RestoreMatrixTests.RECIPE
    #: options with no Build box of their own, and the control that carries them
    ELSEWHERE = {
        "abilities_lock_speedster": lambda p: p.abilities_lock_checks["abilities_lock_speedster"],
        "abilities_right_stick_stars_only": lambda p: p.abilities_star_checks["abilities_right_stick_stars_only"],
        "abilities_charge_stars_only": lambda p: p.abilities_star_checks["abilities_charge_stars_only"],
        "calendar_engine": lambda p: p.season_cap_check,              # the 128-season franchise box writes calendar_engine
        "my_career_home": lambda p: p.my_career_check,                # the Career Home choice rides the MyCareer box
    }

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        return panel

    def bool_fields(self):
        from dataclasses import fields
        return {f.name for f in fields(build.BuildPlan) if f.type in (bool, "bool")}

    def turned_on(self):
        """(source, option) for every boolean option a preset or the v10 recipe turns on."""
        from mod_editor.core import modpack_sources
        names = self.bool_fields()
        found = {(name, key) for name, values in build.PRESETS.items() for key, value in values.items()
                 if value is True and key in names}
        if self.RECIPE.is_file():
            planned = modpack_sources.build_plan(json.loads(self.RECIPE.read_text()))
            found |= {("v10 recipe", key) for key in names if getattr(planned, key) is True}
        return sorted(found)

    def test_every_option_a_preset_or_the_recipe_turns_on_has_a_control(self):
        panel = self.panel()
        boxes = set(panel._boxes())
        missing = [(source, key) for source, key in self.turned_on() if key not in boxes and key not in self.ELSEWHERE]
        self.assertEqual(missing, [], "options the presets or the recipe turn on, with no control on the Build page")
        for key, control in self.ELSEWHERE.items():          # the named alternatives really exist
            self.assertIsNotNone(control(panel), key)
        self.assertTrue(self.turned_on())

    def test_the_front_office_delegation_control(self):
        from mod_editor.core import nfl2k5_front_office_delegation as delegation
        panel = self.panel()
        box = panel._boxes()["front_office_delegation"]
        self.assertIs(box, panel.front_office_delegation_check)
        self.assertEqual(box.text().replace("&&", "&"), "Front Office: keep Auto Sign flags and trades")
        self.assertLessEqual(len(box.text()), 60)                       # the page's caption rule (test_ux_build_plan_coverage_qt)
        from mod_editor.gui import option_texts
        self.assertIn(option_texts.plain_details(delegation.HELP_TEXT), panel._detail_labels["front_office_delegation"].text())
        self.assertIn("Auto Sign", box.toolTip())
        self.assertFalse(panel.plan().front_office_delegation)
        level = {"level": panel.screen_timing_combo.currentText()}
        retail = {"container": "xiso", "path": "/tmp/retail.iso", "screen_timing_details": level,
                  **{key: "retail" for key in panel._boxes()}}
        panel.apply_state(retail)
        self.assertTrue(box.isEnabled())
        for preset in build.PRESETS:                                  # preset membership: every preset turns it on
            panel.apply_state(retail)
            panel.apply_preset(preset)
            self.assertTrue(box.isChecked(), preset)
            self.assertTrue(panel.plan().front_office_delegation, preset)
        panel.restore_project_build_settings({})                       # a saved project round-trips it both ways
        self.assertFalse(panel.plan().front_office_delegation)
        panel.restore_project_build_settings({"front_office_delegation": True})
        self.assertTrue(panel.plan().front_office_delegation)
        saved_settings = panel.project_build_settings()
        self.assertTrue(saved_settings["front_office_delegation"])
        panel.restore_project_build_settings({})
        panel.restore_project_build_settings(saved_settings)
        self.assertTrue(box.isChecked())
        # the state badge: an installed disc shows it ticked, locked and "Already installed"
        panel.apply_state({**retail, "front_office_delegation": "applied"})
        self.assertEqual((box.isEnabled(), box.isChecked(), panel._badges["front_office_delegation"].text()),
                         (False, True, "Already installed"))
        panel.apply_state({**retail, "front_office_delegation": "foreign"})
        self.assertEqual((box.isEnabled(), box.isChecked(), panel._badges["front_office_delegation"].text()),
                         (False, False, "Not recognized by this Studio"))

    @unittest.skipUnless(RECIPE.is_file(), "needs the lane's v10 recipe (NFL2K5_B81_RECIPE_DEFAULT)")
    def test_share_customize_carries_the_delegation_owner(self):
        from mod_editor.core import modpack_sources
        panel = self.panel()
        recipe = json.loads(self.RECIPE.read_text())
        self.assertTrue(modpack_sources.build_plan(recipe).front_office_delegation)
        panel.load_softdrink_sources(recipe)
        self.assertTrue(panel.front_office_delegation_check.isChecked())
        panel.apply_state({"container": "xiso", "path": "/tmp/retail.iso", **{key: "retail" for key in panel._boxes()},
                           "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}})
        self.assertTrue(panel.plan().front_office_delegation)



class FrontOfficeDelegation64Tests(unittest.TestCase):
    """Merge b520387f4: the Front Office delegation owner is 128 MB only (it forces the scale-out layout, 166 KB over at 64
    MB). The Build box behaves like the other requires_128 boxes."""

    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def panel(self, **state):
        panel = _build_panel()
        self.addCleanup(panel.deleteLater)
        base = {"container": "xiso", "path": "/tmp/d.iso", "screen_timing_details": {"level": panel.screen_timing_combo.currentText()},
                **{key: "retail" for key in panel._boxes()}, **state}
        panel.apply_state(base)
        return panel

    def test_the_memory_model_lists_it_and_a_64_mb_plan_asking_for_it_is_refused(self):
        from mod_editor.core import nfl2k5_console_memory as memory
        self.assertIn("front_office_delegation", memory.requires_128())
        errors = build.validate_plan(build.BuildPlan("s", "t", console_memory=64, front_office_delegation=True))
        self.assertTrue([e for e in errors if "Front office delegation" in e])
        for preset in build.PRESETS:
            plan = build.apply_preset(build.BuildPlan("s", "t", console_memory=64), preset)
            self.assertFalse(plan.front_office_delegation, preset)

    def test_the_box_is_locked_at_64_mb_like_the_other_128_mb_boxes(self):
        panel = self.panel()
        box = panel.front_office_delegation_check
        self.assertTrue(box.isEnabled())
        panel.apply_preset("softdrink_basic")
        self.assertTrue(box.isChecked())
        panel.set_console_memory(64)
        self.assertEqual((box.isEnabled(), box.isChecked(), panel.plan().front_office_delegation), (False, False, False))
        self.assertTrue(panel._badges["front_office_delegation"].text().startswith("Off at 64 MB"))
        self.assertTrue(panel._memory_locks["front_office_delegation"][0])          # it was enabled before the lock
        for preset in build.PRESETS:                                                 # a preset leaves it off at 64 MB
            panel.apply_preset(preset)
            self.assertEqual((box.isEnabled(), box.isChecked()), (False, False), preset)
            self.assertFalse(panel.plan().front_office_delegation, preset)
        panel.set_console_memory(128)             # a preset's tick set aside at 64 MB comes back with the preset at 128 MB
        self.assertEqual((box.isEnabled(), box.isChecked(), panel.plan().front_office_delegation), (True, True, True))

    def test_the_saved_choice_comes_back_at_128_mb_through_the_lock(self):
        panel = self.panel()
        box = panel.front_office_delegation_check
        panel.restore_project_build_settings({"console_memory": 64, "front_office_delegation": True})
        self.assertEqual((panel.console_memory(), box.isEnabled(), box.isChecked(), panel.plan().front_office_delegation),
                         (64, False, False, False))
        panel.set_console_memory(128)
        self.assertEqual((box.isEnabled(), box.isChecked(), panel.plan().front_office_delegation), (True, True, True))
        panel.restore_project_build_settings({"console_memory": 128, "front_office_delegation": True})
        panel.set_console_memory(64)                                                  # choosing 64 MB by hand keeps the tick aside
        self.assertEqual((box.isEnabled(), box.isChecked()), (False, False))
        panel.set_console_memory(128)
        self.assertEqual((box.isEnabled(), box.isChecked()), (True, True))

    def test_nothing_latches_on_a_bare_executable_or_a_foreign_disc_at_64_mb(self):
        for name in ("bare executable", "foreign disc"):
            with self.subTest(name):
                if name == "bare executable":
                    panel = _build_panel()
                    self.addCleanup(panel.deleteLater)
                    panel.apply_state({"container": "xbe", "path": "/tmp/default.xbe", "catch_slider": "retail"})
                else:
                    panel = _build_panel()
                    self.addCleanup(panel.deleteLater)
                    panel.apply_state({"container": "xiso", "path": "/tmp/f.iso", **{key: "foreign" for key in panel._boxes()},
                                       "screen_timing_details": {"level": panel.screen_timing_combo.currentText()}})
                box = panel.front_office_delegation_check
                panel.set_console_memory(64)
                panel.restore_project_build_settings({"console_memory": 128, "front_office_delegation": True})
                panel.restore_project_build_settings({})
                self.assertEqual((box.isEnabled(), box.isChecked()), (False, False))

    def test_an_installed_owner_stays_ticked_and_locked_at_64_mb(self):
        panel = self.panel(front_office_delegation="applied")
        box = panel.front_office_delegation_check
        panel.set_console_memory(64)
        self.assertEqual((box.isEnabled(), box.isChecked()), (False, True))
        self.assertNotIn("front_office_delegation", panel._memory_locks)              # the disc carries it: no lock to give back
        panel.apply_preset("softdrink_basic")
        panel.restore_project_build_settings({"console_memory": 64})
        self.assertEqual((box.isEnabled(), box.isChecked()), (False, True))


if __name__ == "__main__":
    unittest.main()
