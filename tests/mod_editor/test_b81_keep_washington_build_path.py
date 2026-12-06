"""b81 stream-redskins W4 (review fix): Keep Washington Redskins through the real build path, with outputs asserted.

These run the code ``_build`` runs, on retail inputs, with the option on and off, and assert what comes out (the
scorebug panel pixels, the disc-state reads, the names and the call arguments of the steps ``build`` drives), not
the text of the source files. Tests that need the retail disc, extraction or executable say so in their skip reason.
"""
from __future__ import annotations

from contextlib import ExitStack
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
from tests.mod_editor.test_nfl2k5_xbe_space import RETAIL, image_with_xbe  # noqa: E402


@unittest.skipUnless(RETAIL.is_file(), "needs the retail default.xbe (NFL2K5_RETAIL_EXTRACTION / extracted/ at the repo root)")
class BuildStepArgumentsTests(unittest.TestCase):
    """``build.build`` on a synthetic disc: every Washington-aware step it drives hears the plan's flag, and the
    Washington-only menu helmet step runs only when Washington is converted."""

    SPIED = (("nfl2k5_kit_fixes_2026", "apply_to_image"), ("nfl2k5_kit_fixes_2026", "apply_nameplates"),
             ("nfl2k5_stadium_welcome", "apply_to_image"), ("nfl2k5_stale_speech", "apply_to_image"),
             ("nfl2k5_menu_helmet_w2026", "apply_to_image"))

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
                                                 keep_washington_redskins=keep, **GROWN))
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

    @unittest.skipUnless(Path("/media/noah/Storage/2K5-project/pos2-builds/full-20261120-032702/full.xiso.iso").is_file(),
                         "needs the shared base disc (a real Studio Commanders build) under 2K5-project/pos2-builds")
    def test_the_real_commanders_build_is_not_offered_the_box_and_the_retail_disc_is(self):
        names = build._core_module("nfl2k5_team_names_2026")
        converted = Path("/media/noah/Storage/2K5-project/pos2-builds/full-20261120-032702/full.xiso.iso")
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
                        patch.object(fans, "image_status", return_value="applied") as fan_read:
                    out = build._inspect(disc)
            calls[kept] = (board_read.call_args.kwargs["keep_washington"], fan_read.call_args.kwargs["keep_washington"])
            self.assertEqual(out["keep_washington_redskins"], "applied" if kept else "foreign")
        self.assertEqual(calls, {True: (True, True), False: (False, False)})


class ProjectBuildTests(unittest.TestCase):
    """The two project routes that reach ``service.build`` hand the plan's Washington filter to it."""

    DOCUMENT = {"edits": [{"kind": "torso", "asset_code": "29"}, {"kind": "torso", "asset_code": "28"},
                          {"kind": "p8_texture", "asset_id": "p8:29:pdalogo"}]}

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
                session = SimpleNamespace(model_records=(), iter_project_png_edits=lambda: ())
                receipt = build._build_with_project(plan, self.Service(), "cache", session, None)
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
        from mod_editor.gui.build_panel_qt import BuildPanel
        from mod_editor.gui.ux_text import KEEP_REDSKINS_FOREIGN_TIP, NOT_RECOGNIZED_BADGE
        panel = BuildPanel()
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
        from mod_editor.gui.build_panel_qt import BuildPanel
        panel = BuildPanel()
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
