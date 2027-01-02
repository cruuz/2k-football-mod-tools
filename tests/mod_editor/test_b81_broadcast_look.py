"""The pieces of the broadcast look as build options: each alone, all together, and nothing on a 64 MB build."""
import dataclasses
import inspect
import os
import struct
import unittest
from unittest import mock
from pathlib import Path

from mod_editor.core import build_steps, mod_build
from mod_editor.core import nfl2k5_broadcast_look as look
from mod_editor.core import nfl2k5_build_settings as settings
from mod_editor.core import nfl2k5_camera as camera
from mod_editor.core import nfl2k5_console_memory as memory
from mod_editor.core import nfl2k5_full_picture as full_picture
from mod_editor.core import nfl2k5_memory_budget as budget
from mod_editor.core import nfl2k5_new_league as new_league
from mod_editor.core import nfl2k5_pause_look as pause
from mod_editor.core import nfl2k5_project_check as check
from mod_editor.core import nfl2k5_xbe_space as space

ROOT = Path(__file__).resolve().parents[2]
WAITING = ()     # b82: on when they were seen in the running game


class Options(unittest.TestCase):
    def test_every_place_that_lists_the_options_knows_all_of_them(self):
        plan = mod_build.BuildPlan("a", "b")
        for piece in look.PIECES:
            with self.subTest(piece):
                self.assertIs(getattr(plan, piece), False)
                self.assertNotIn(piece, mod_build.OPTIONAL_STEPS)      # never left out: it is on the disc or there is no disc
                self.assertNotIn(piece, build_steps.KEPT)
                self.assertIn(piece, build_steps.STEP_LABELS)
                self.assertIn(piece, settings.FEATURE_KEYS)
                self.assertIn(piece, budget.BUILD_OWNER_BYTES)
                self.assertIn(piece, look.CAPTIONS)
                self.assertIn(piece, look.HELP_TEXTS)
                self.assertTrue(any(piece in fields for _text, fields in memory.LITE_LEAVES_OUT))
                self.assertIn(piece, inspect.getsource(check))

    def test_the_last_play_card_comes_with_the_whole_field_behind_the_menu(self):
        with mock.patch.object(look, "reserve", lambda _piece, payload: payload), \
                mock.patch.object(look.last_play, "apply_parts", return_value=(b"new", {})) as parts:
            look.apply_xbe(b"XBEH", "last_play_look", {}, widescreen=True)
        self.assertEqual(parts.call_args.kwargs, dict(cards=True, field=True, widescreen=True))
        for cards, field, state in (("applied", "applied", "applied"), ("retail", "retail", "retail"), ("applied", "retail", "mixed"),
                                    ("retail", "applied", "mixed"), ("applied", "foreign", "foreign"), ("foreign", "retail", "foreign")):
            with self.subTest(cards=cards, field=field), mock.patch.object(look, "_archive"), \
                    mock.patch.object(look, "_cards", return_value=({}, {})), \
                    mock.patch.object(look.last_play, "_states", return_value=dict(cards=cards, field=field)):
                self.assertEqual(look.status("last_play_look", "disc.iso", b"XBEH"), state)
        row = dict(owner=look.last_play.OWNER, kind="code", va=0x1000000)
        with mock.patch.object(space, "layout", return_value=dict(allocations=[row])), mock.patch.object(space, "status", return_value="applied"):
            starts = {int(place["start"], 16) for place in look.reservations(b"XBEH")}
        self.assertLessEqual(set(look.last_play.PREVIEW), starts)

    def test_only_the_recommended_build_has_them_on(self):
        for name, preset in mod_build.PRESETS.items():
            for piece in look.PIECES:
                # b82: the menus and the messages on the field stay off everywhere until they are proven whole
                self.assertIs(preset[piece], name == "softdrink_experimental" and piece not in WAITING, (name, piece))

    def test_a_64_mb_plan_loses_them(self):
        plan = mod_build.apply_preset(mod_build.BuildPlan("a", "b"), "softdrink_experimental")
        self.assertEqual([piece for piece in look.PIECES if getattr(plan, piece)], [p for p in look.PIECES if p not in WAITING])
        small = mod_build.apply_preset(dataclasses.replace(plan, console_memory=64), "softdrink_experimental")
        small = dataclasses.replace(small, console_memory=64)
        forced = {key for key, _reason in memory.forced_off(dataclasses.replace(small, **{piece: True for piece in look.PIECES}))}
        self.assertLessEqual(set(look.PIECES), forced)

    def _step(self, plan, target="disc.iso", disc=True, **patches):
        """Run the step on a stand-in disc; returns (exception, receipt, pieces that were tried)."""
        receipt, tried = {"steps": [], "result": {}}, []

        def put(piece, *_args, **_keywords):
            tried.append(piece)
            if piece in patches.get("refuses", ()):
                raise look.BroadcastLookError("this disc has other changes in the same place (foreign)")
            return {"state": "applied", "changed": True}

        def read(piece, *_args, **_keywords):
            return "retail" if piece in patches.get("vanishes", ()) else "applied"

        with mock.patch.object(look, "apply", put), mock.patch.object(look, "status", read), \
                mock.patch.object(mod_build, "_xbe_bytes", return_value=b"XBEH"), \
                mock.patch.object(mod_build, "_broadcast_wide", return_value=True), \
                mock.patch.object(mod_build.tt, "is_disc_image", return_value=disc):
            try:
                with build_steps.track(lambda *_args: None) as session:
                    mod_build._apply_broadcast_look(plan, Path(target), receipt, session.progress)
                    mod_build._apply_broadcast_look(plan, Path(target), receipt, session.progress, late=True)      # behind the areas
            except ValueError as exc:
                return exc, receipt, tried
        return None, receipt, tried

    def test_a_chosen_piece_that_cannot_go_on_stops_the_build(self):
        everything = mod_build.BuildPlan("a", "b", console_memory=128, **{piece: True for piece in look.PIECES})
        for number, piece in enumerate(look.PIECES):
            for fault in ("refuses", "vanishes"):
                with self.subTest(piece=piece, fault=fault):
                    exc, receipt, tried = self._step(everything, **{fault: (piece,)})
                    self.assertIsNotNone(exc, "the build went on without it")
                    self.assertIn(look.CAPTIONS[piece], str(exc))
                    self.assertIn("No disc was made.", str(exc))
                    self.assertEqual(exc.step, piece)
                    self.assertEqual(tried, list(look.PIECES[:number + 1]))
                    self.assertNotIn("left_out", receipt)
                    self.assertNotIn(piece, receipt["result"])
        exc, receipt, tried = self._step(everything)
        self.assertEqual((exc, tried, list(receipt["result"])), (None, list(look.PIECES), list(look.PIECES)))

    def test_no_chosen_piece_is_passed_over_without_a_word(self):
        for piece in look.PIECES:
            plan = mod_build.BuildPlan("a", "b", console_memory=128, **{piece: True})
            for words, given, disc in (("128 MB memory option", dataclasses.replace(plan, console_memory=64), True),
                                       ("needs a disc image", plan, False)):
                with self.subTest(piece=piece, words=words):
                    exc, _receipt, tried = self._step(given, disc=disc)
                    self.assertIn(words, str(exc))
                    self.assertEqual(tried, [])
            # nothing in this plan opens the space they stand in: said before anything is read or written
            self.assertIn(mod_build.BROADCAST_NEEDS_SCALEOUT, mod_build._option_rule_problems(plan))
            self.assertNotIn(mod_build.BROADCAST_NEEDS_SCALEOUT, mod_build._option_rule_problems(dataclasses.replace(plan, camera=True)))
        off = mod_build.BuildPlan("a", "b", console_memory=64)
        self.assertEqual(self._step(off, disc=False)[2], [])

    def test_a_foreign_source_is_refused_before_any_write(self):
        for piece in look.PIECES:
            plan = mod_build.BuildPlan("a", "b", console_memory=128, camera=True, **{piece: True})
            with self.subTest(piece), mock.patch.object(mod_build.tt, "is_disc_image", return_value=True), \
                    mock.patch.object(mod_build, "_xbe_bytes", return_value=b"XBEH"), \
                    mock.patch.object(look, "status", side_effect=lambda p, *_a, **_k: "foreign" if p == piece else "retail"):
                with self.assertRaisesRegex(ValueError, "other changes in the same places") as caught:
                    mod_build._broadcast_look_preflight(plan, Path("in.iso"), lambda *_args: None)
                self.assertIn(look.CAPTIONS[piece], str(caught.exception))
        source = inspect.getsource(mod_build)
        self.assertLess(source.index("    _broadcast_look_preflight(plan, source"), source.index("    _apply_broadcast_look(plan, target"))

    def _pop_ups(self, call, states, disc=True, fails=None, guard=None):
        """Run one pop-up function of the build with stand-ins; states: what the two modules read."""
        plan = dataclasses.replace(mod_build.BuildPlan("a", "b"), espn_wipes_boards_2026=True)
        receipt = {"steps": [], "result": {}}
        module = mock.Mock(STEP="espn_panels", BUILD_CAPTION="ESPN")
        module.apply.side_effect = lambda payload: (payload + b"guard", {})          # the halftime show's guard comes with them
        module.status.side_effect = lambda payload: guard or ("applied" if payload.endswith(b"guard") else "retail")
        program = [b"xbe"]
        module.image_status.side_effect = list(states)
        module.apply_to_image.side_effect = fails or (lambda *_args, **_keywords: {"state": "applied"})
        with mock.patch.object(mod_build.tt, "is_disc_image", return_value=disc), \
                mock.patch.object(mod_build, "_core_module", return_value=module), \
                mock.patch.object(mod_build, "_xbe_bytes", side_effect=lambda _target: program[0]), \
                mock.patch.object(mod_build, "_write_xbe_bytes", side_effect=lambda _target, data: program.__setitem__(0, data)), \
                build_steps.track(lambda *_args: None):
            try:
                if call == "preflight":
                    mod_build._pop_ups_preflight(plan, Path("disc.iso"), lambda *_args: None)
                else:
                    mod_build._apply_pop_ups(plan, "disc.iso", receipt, lambda *_args: None)
            except ValueError as exc:
                return str(exc), receipt, module
        return None, receipt, module

    def test_the_pop_ups_stop_the_build_too(self):
        self.assertNotIn("espn_wipes_boards_2026", mod_build.OPTIONAL_STEPS)
        self.assertNotIn("espn_wipes_boards_2026", build_steps.KEPT)
        good = ("applied", "applied")
        for name, given in (("a step that fails", dict(states=good, fails=ValueError("a resource span changed."))),
                            ("a short disc", dict(states=good, fails=OSError("no space"))),
                            ("the wipes do not read back", dict(states=("mixed", "applied"))),
                            ("the pop-ups do not read back", dict(states=("applied", "retail"))),
                            ("the show's guard does not read back", dict(states=good, guard="retail")),
                            ("no disc image", dict(states=good, disc=False))):
            with self.subTest(name):
                message, receipt, _module = self._pop_ups("apply", **given)
                self.assertIn("\"ESPN 2026 wipes and boards\" cannot be installed on this disc", message)
                self.assertIn("No disc was made.", message)
                self.assertEqual(receipt, {"steps": [], "result": {}})
        message, receipt, _module = self._pop_ups("apply", good)
        self.assertIsNone(message)
        self.assertEqual(receipt["result"], {"espn_wipes_boards_2026": "applied", "espn_panels": "applied"})

    def test_a_source_the_pop_ups_cannot_take_is_refused_before_any_write(self):
        for states, disc in ((("foreign", "retail"), True), (("retail", "foreign"), True), (("retail", "retail"), False)):
            with self.subTest(states=states, disc=disc):
                message, _receipt, module = self._pop_ups("preflight", states, disc)
                self.assertIn("No disc was made.", message)
                module.apply_to_image.assert_not_called()
        for states in (("retail", "retail"), ("mixed", "applied"), ("applied", "mixed")):
            with self.subTest(states=states):
                self.assertIsNone(self._pop_ups("preflight", states)[0])

    def test_their_owners_end_the_list_in_build_order(self):
        first = space.LATE_OWNERS.index(look.REQUEST_OWNERS[0])
        early = look.REQUEST_OWNERS[:-len(look.LATE_PIECES)]
        self.assertEqual(space.LATE_OWNERS[first:first + len(early)], early)      # b82: the areas of the menus follow (test_b82_menu_areas)
        union = tuple(space.dormant_union())
        early = tuple(row for row in look.REQUESTS if row[0] in early)
        self.assertEqual(union[union.index(look.REQUESTS[0]):][:len(early)], early)
        # hotfix 81.1: the open catch, the QB break and the overturn log (code and state) come after them; hotfix 81.2: then the
        # suggested defense (1), the healthy starter (1) and the fantasy draft (2)
        self.assertEqual(union[-12:-9], (look.audible.REQUEST, *new_league.REQUESTS))
        source = inspect.getsource(mod_build)
        self.assertLess(source.index("        _apply_majestic13_rig_in_place(target"), source.index("    _apply_broadcast_look(plan, target"))
        # b82: the audible panel behind the areas of the menus, so that no area moves
        steps = [source.index(f"    {step}") for step in ("_apply_broadcast_look(plan, target, receipt, progress)  #", "_apply_menu_areas(plan, target,",
                                                          "_apply_broadcast_look(plan, target, receipt, progress, late=True", "_apply_new_league(plan, target, receipt")]
        self.assertEqual(steps, sorted(steps))
        order = space.LATE_OWNERS.index
        self.assertLess(order("nfl2k5_team_select"), order("audible_look"))
        self.assertLess(order("audible_look"), order("nfl2k5_new_league"))
        self.assertEqual(mod_build._LATE_BROADCAST_PIECES, look.LATE_PIECES)
        self.assertEqual(mod_build._BROADCAST_PIECES, look.PIECES)

    def test_the_audible_panel_and_its_old_legend_are_never_both_on(self):
        for preset in mod_build.PRESETS.values():
            self.assertFalse(preset["audible_panel_look"] and preset["audible_legend"])
        plan = dataclasses.replace(mod_build.BuildPlan("a", "b"), audible_panel_look=True, audible_legend=True)
        with self.assertRaisesRegex(ValueError, "Turn one of the two off"):
            mod_build._broadcast_look_preflight(plan, Path("a"), lambda *_: None)


class Program(unittest.TestCase):
    """On the oracle's retail program, grown to the 128 MB layout."""

    @classmethod
    def setUpClass(cls):
        program = Path(os.getenv("NFL2K5_GAME_DIR", ROOT / "extracted/ESPN NFL 2K5 (USA)")) / "default.xbe"
        if not program.is_file():
            raise unittest.SkipTest("A retail USA executable is required")
        cls.retail = program.read_bytes()
        cls.base, _ = space.apply(cls.retail, camera.REQUESTS, scaleout=True)

    def test_pause_menu_and_field_art_go_on_alone_and_together(self):
        for order in (("pause_menu_look",), ("field_art_look",), ("pause_menu_look", "field_art_look")):
            with self.subTest(order):
                out = self.base
                for piece in order:
                    out, _ = look.apply_xbe(out, piece)
                states = {piece: look.status(piece, None, out) for piece in ("pause_menu_look", "field_art_look")}
                self.assertEqual(states, {piece: "applied" if piece in order else "retail" for piece in states})
                rows = look.reservations(out)
                self.assertEqual({row["piece"] for row in rows}, set(order))
                self.assertEqual({row["owner"] for row in rows}, {look.OWNER})

    def test_the_messages_on_the_field_take_no_space_and_only_widescreen(self):
        self.assertEqual(look.requests("field_message_look"), ())
        with self.assertRaisesRegex(look.BroadcastLookError, "widescreen"):
            look.apply_xbe(self.base, "field_message_look", widescreen=False)
        out, _ = look.apply_xbe(self.base, "field_message_look")
        self.assertEqual(len(out), len(self.base))
        self.assertEqual(look.status("field_message_look", None, out), "applied")
        self.assertEqual({(row["piece"], row["start"]) for row in look.reservations(out)},
                         {("field_message_look", hex(look.messages.J)), ("field_message_look", hex(look.messages.T)),
                          *(("field_message_look", hex(va)) for va in (look.BADGE_JUMP, 0x2604C2, 0x2604DF))})

    def test_the_sound_badge_before_the_kickoff_goes_with_the_messages_on_the_field(self):
        out, _ = look.apply_xbe(self.base, "field_message_look")
        self.assertEqual((look.sound_badge_status(self.base), look.sound_badge_status(out)), ("retail", "applied"))
        self.assertEqual(look.XbeImage(out).read(look.BADGE_JUMP, 2), bytes.fromhex("eb1a"))   # always over the row's raise, to the way out
        before = look.messages.apply_parts(self.base, captions=True)      # a disc from before the badge was left out
        self.assertEqual(look.status("field_message_look", None, before), "previous")
        written = []
        look.apply("field_message_look", None, before, written.append)
        self.assertEqual(written, [out])
        self.assertEqual(sum(a != b for a, b in zip(before, out)), 8 + sum(a != b for a, b in zip(*(
            p[look.XbeImage(p).section(look.BADGE_JUMP).header + 36:][:20] for p in (before, out)))))
        self.assertIs(look.drop_sound_badge(before, enabled=False), before)
        bad = bytearray(self.base)
        bad[look.XbeImage(self.base).offset(look.BADGE_JUMP + 1, 1)] ^= 1
        self.assertEqual(look.status("field_message_look", None, bytes(bad)), "foreign")
        with self.assertRaisesRegex(look.BroadcastLookError, "sound badge"):
            look.drop_sound_badge(bytes(bad))

    def test_the_sound_badge_before_the_second_half_goes_too(self):
        """The script command "raise this title row" at 0x2604D0: the last two rows of the table, the two badges, stay down."""
        out, _ = look.apply_xbe(self.base, "field_message_look")
        image, old = look.XbeImage(out), look.XbeImage(self.base)
        self.assertEqual((image.read(0x2604C2, 6), image.read(0x2604DE, 2)), (bytes.fromhex("83f90d7c51c3"), bytes.fromhex("77e2")))
        self.assertEqual((0x2604C7 + 0x51, 0x2604E0 - 0x1E), (0x260518, 0x2604C2))      # jl to the common call; ja to the filler in front
        self.assertEqual(old.read(0xAAD180 + 0x6C * 0x20, 4), bytes.fromhex("1f000000"))  # no name any more: the table ends after row 0x1F
        names = [old.read(struct.unpack("<I", old.read(0xAAD180 + 0x6C * row, 4))[0], 18).decode("utf-16-le") for row in (0x1E, 0x1F)]
        self.assertEqual(names, ["gamesound"] * 2)
        # a disc with only the first badge gone (the discs of 12/27 before this) takes the rest, and nothing else changes
        first = bytearray(out)
        for va, size in ((0x2604C2, 6), (0x2604DF, 1)):
            first[image.offset(va, size):image.offset(va, size) + size] = old.read(va, size)
        section = image.section(look.BADGE_JUMP)
        first[section.header + 36:section.header + 56] = look.messages._digest(first, section)
        first = bytes(first)
        self.assertEqual((look.sound_badge_status(first), look.status("field_message_look", None, first)), ("previous", "previous"))
        self.assertIn(hex(look.BADGE_JUMP), {row["start"] for row in look.reservations(first)})
        self.assertNotIn("0x2604c2", {row["start"] for row in look.reservations(first)})
        written = []
        look.apply("field_message_look", None, first, written.append)
        self.assertEqual(written, [out])
        self.assertIs(look.drop_sound_badge(out), out)                                   # a second time changes nothing
        self.assertEqual(look.apply("field_message_look", None, out, self.fail)["changed"], False)
        for va in (*range(0x2604C2, 0x2604D0), 0x2604D1, 0x2604DF, 0x260519, 0x26051F):   # every filler byte and the whole command are pinned
            for payload in (self.base, first, out):
                bad = bytearray(payload)
                bad[image.offset(va, 1)] ^= 1
                self.assertEqual(look.sound_badge_status(bytes(bad)), "foreign", hex(va))
                with self.assertRaisesRegex(look.BroadcastLookError, "sound badge"):
                    look.drop_sound_badge(bytes(bad))

    def test_every_title_row_but_the_two_badges_still_goes_up(self):
        """The command run in a processor of its own, before and after: which rows reach which drawing."""
        try:
            import unicorn
            from unicorn import x86_const as reg
        except ImportError:
            self.skipTest("needs unicorn")
        out, _ = look.apply_xbe(self.base, "field_message_look")

        def raised(payload):
            image, rows = look.XbeImage(payload), {}
            for row in range(0x20):
                cpu, hits = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), []
                for page in (0x25F000, 0x260000, 0xDC000, 0xDD000, 0x700000, 0x710000):
                    cpu.mem_map(page, 0x1000)
                cpu.mem_write(0x2604C0, image.read(0x2604C0, 0x80))
                cpu.mem_write(0x700048, struct.pack("<I", row))
                cpu.mem_write(0xDCFA0, b"\xb8" + struct.pack("<I", 0x700000) + b"\xc3")    # the script's record
                for place, pop in ((0x25F980, 4), (0x25FBC0, 4), (0x25FCC0, 4), (0x25FEC0, 4), (0x260200, 0), (0xDD290, 0)):
                    cpu.mem_write(place, bytes((0xC2, pop, 0)))
                cpu.hook_add(unicorn.UC_HOOK_CODE, lambda _u, at, _s, _d, hits=hits: hits.append(at)
                             if at in (0x25F980, 0x25FBC0, 0x25FCC0, 0x25FEC0, 0x260200, 0xDD290) else None)
                cpu.mem_write(0x710800, struct.pack("<I", 0x700F00))
                cpu.reg_write(reg.UC_X86_REG_ESP, 0x710800)
                cpu.emu_start(0x2604D0, 0x700F00, count=100)
                rows[row] = tuple(hits), cpu.reg_read(reg.UC_X86_REG_EIP), cpu.reg_read(reg.UC_X86_REG_ESP)
            return rows
        before, after = raised(self.base), raised(out)
        self.assertEqual({row for row in before if before[row] != after[row]}, {0x1E, 0x1F})
        self.assertTrue(all(before[row][0][-1] == 0xDD290 for row in before))
        for row in (0x1E, 0x1F):
            self.assertEqual((after[row][0], after[row][1:]), ((), before[row][1:]))       # nothing raised, back at the caller, same stack

    def test_a_64_mb_disc_keeps_both_badges(self):
        """The messages on the field are a 128 MB option: a 64 MB build leaves the step out by name, so its program stays as it was."""
        self.assertIn("field_message_look", budget.REQUIRES_128)

    def test_the_marks_at_the_players_take_no_space_and_only_widescreen(self):
        self.assertEqual(look.requests("player_marker_look"), ())
        with self.assertRaisesRegex(look.BroadcastLookError, "widescreen"):
            look.apply_xbe(self.base, "player_marker_look", b"", widescreen=False)

    def test_all_go_on_with_the_picture_over_the_whole_screen(self):
        """The recommended build has both. The card's guard once took the full picture's camera call for foreign bytes."""
        disc = Path(os.getenv("NFL2K5_RETAIL_XISO", ROOT / "ESPN NFL 2K5 (USA).xiso.iso"))
        if not disc.is_file():
            self.skipTest("A retail USA disc image is required")
        with look._archive(disc) as archive:
            scenes = {"play_call_look": look._bundle(archive)[1], "last_play_look": look._cards(archive)[1]}
        states = lambda out: {"play_call_look": look.play_call.status(out, scenes["play_call_look"]),  # noqa: E731
                              "last_play_look": look.last_play._states(out, scenes["last_play_look"], True)["cards"],
                              "pause_menu_look": look.pause.status(out), "field_art_look": look.field_art.status(out),
                              "menu_look": look.menus.status(out), "field_message_look": look.messages.status(out),
                              "player_marker_look": look.marker.status(out, scenes["play_call_look"]),
                              "audible_panel_look": look.audible.status(out, scenes["play_call_look"])}
        out, _ = full_picture.apply(self.base)
        self.assertEqual(set(states(out).values()), {"retail"})
        for piece in look.PIECES:
            bundle = "play_call_look" if piece in ("audible_panel_look", "player_marker_look") else piece      # both in the disc's file 346
            out, receipt = look.apply_xbe(out, piece, scenes.get(bundle))
            if bundle in scenes:
                scenes[bundle] = receipt["scenes"]
        self.assertEqual(states(out), dict.fromkeys(look.PIECES, "applied"))
        self.assertEqual(full_picture.status(out), "applied")

    def test_a_build_without_the_large_layout_is_refused(self):
        with self.assertRaises(look.BroadcastLookError):
            look.reserve("pause_menu_look", self.retail)

    def test_the_camera_knows_the_pause_menus_own_pointer_and_nothing_else(self):
        with_camera, _ = camera.apply(self.base)
        built, _ = look.apply_xbe(with_camera, "pause_menu_look")
        self.assertEqual(camera.status(built), "applied")
        site = 0x5036C8
        self.assertIn(site, [va for va, _desc in pause.SETTINGS])
        broken = bytearray(built)
        broken[camera._offset(built, site)] ^= 4
        self.assertEqual(camera.status(bytes(broken)), "foreign")
        self.assertEqual(pause.retail_view(with_camera, site, b"abcd"), b"abcd")


if __name__ == "__main__":
    unittest.main()
