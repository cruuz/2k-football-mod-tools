"""beta-81 stream-ui-text lane: on-screen text and score order fixes.

Fail-first: every test here failed on the lane's base commit (61f7f7008).
"""
from __future__ import annotations

import importlib.util
import unittest

HOME_SCORE, AWAY_SCORE = 0xE5FC28, 0xE5FC68


def _have_capstone() -> bool:
    return importlib.util.find_spec("capstone") is not None


def _have_uc() -> bool:
    return importlib.util.find_spec("unicorn") is not None


@unittest.skipUnless(_have_capstone(), "capstone is required to read the native runtime")
class SupersimTickerTests(unittest.TestCase):
    """I15: the Super Sim overlay printed home-away while the scorebug prints away-home."""

    @staticmethod
    def _arg_sources() -> dict[int, int]:
        from capstone import CS_ARCH_X86, CS_MODE_32, Cs
        from capstone.x86 import X86_OP_MEM, X86_OP_REG, X86_REG_ESP, X86_REG_INVALID
        from mod_editor.core import nfl2k5_my_career_mode_code as assembly

        start = assembly.LABELS["mode_ticker"]
        imports: dict[int, int] = {}
        sources: dict[int, int] = {}
        disassembler = Cs(CS_ARCH_X86, CS_MODE_32)
        disassembler.detail = True
        for insn in disassembler.disasm(assembly.CODE[start:start + 200], start):
            operands = insn.operands
            if insn.mnemonic == "mov" and len(operands) == 2:
                dst, src = operands
                if (dst.type == X86_OP_REG and src.type == X86_OP_MEM
                        and src.mem.base == X86_REG_INVALID and src.mem.index == X86_REG_INVALID):
                    imports[dst.reg] = src.mem.disp & 0xFFFFFFFF
                elif dst.type == X86_OP_MEM and src.type == X86_OP_REG and dst.mem.base == X86_REG_ESP:
                    sources[dst.mem.disp] = imports.get(src.reg)
            if insn.mnemonic == "call":
                break
        return sources

    def test_i15_the_supersim_ticker_reads_away_home_like_the_scorebug(self):
        sources = self._arg_sources()
        # args[] lives at esp+0xc: the formatter is called with m3_ff_format, "%u - %u".
        self.assertEqual(sources.get(0xC), AWAY_SCORE,
                         "the left score is not the away score record 0xE5FC68")
        self.assertEqual(sources.get(0x10), HOME_SCORE,
                         "the right score is not the home score record 0xE5FC28")



class WashingtonSpeechTests(unittest.TestCase):
    """I29 (audio side): keeping the old Washington name keeps its booth lines; the stadium rules still apply."""

    FACTS = {"rows": {}, "teams": {29: {"nickname": "Commanders", "city": "Landover", "coach": "Quinn"}},
             "season_2026": True}

    def test_i29_keeping_the_name_skips_only_washingtons_nickname_rules(self):
        from mod_editor.core import nfl2k5_stale_speech as speech

        renamed = speech.decide(self.FACTS)
        kept = speech.decide(self.FACTS, keep_washington_redskins=True)
        self.assertIn(29, renamed[38803])                       # Berman's team-history blurb names the old name
        self.assertIn(38996, renamed)                           # a recap line: its own, home and visiting fallbacks
        self.assertEqual(set(renamed[38996]), {29, speech.HOME_LINE, speech.VISITOR_LINE})
        self.assertNotIn(29, kept.get(38803, {}))
        self.assertNotIn(38996, kept)                           # no neutral fallback rewrite while the name stays
        self.assertEqual(kept[9455].get(29), renamed[9455].get(29))   # a season rule, not a name rule

    def test_i29_the_build_threads_the_keep_choice_into_apply_and_the_survival_check(self):
        import inspect
        from mod_editor.core import mod_build, nfl2k5_stale_speech as speech

        for function in (speech.apply_to_image, speech.pending_bytes, speech.decide):
            self.assertFalse(inspect.signature(function).parameters["keep_washington_redskins"].default)
        self.assertIn("keep_washington_redskins", inspect.getsource(mod_build))



class BubbleStatusTests(unittest.TestCase):
    """I24: the status cell clipped retail "Better Luck Next Year" to "Better Luck Next Y"."""

    def test_i24_the_bubble_status_fits_its_retail_allocation(self):
        from mod_editor.core import nfl2k5_playoff_picture as picture

        site = {s.label: s for s in picture.sites()}["bubble_status_label"]
        self.assertEqual(site.va, 0xE87E18)
        self.assertEqual(site.retail, "Better Luck Next Year\0".encode("utf-16le"))
        self.assertTrue(site.patched.startswith("Missed Playoffs\0".encode("utf-16le")))
        self.assertEqual(len(site.patched), len(site.retail), "the fixed text allocation must not move")


class SaveTextTests(unittest.TestCase):
    """I26: the Auto Save notices and the save-menu link say MyNFL, not Franchise."""

    def test_i26_auto_save_notices_say_mynfl(self):
        from mod_editor.core import nfl2k5_franchise_autosave as autosave

        text = autosave.read_only_bytes().decode("utf-16le")
        self.assertIn("Save MyNFL manually once.", text)
        self.assertIn("Save MyNFL manually.", text)
        self.assertNotIn("Save Franchise", text)

    def test_i26_the_save_menu_link_is_renamed_by_modern_naming(self):
        from mod_editor.core import nfl2k5_modern_naming as naming

        cells = {cell["retail"]: cell["desired"] for cell in naming.manifest()["cells"]}
        self.assertEqual(cells.get("Save Franchise"), "Save MyNFL")


@unittest.skipUnless(_have_uc(), "unicorn is required to run the retail getters")
class ResignSpeechTests(unittest.TestCase):
    """I13: the re-signing graphic said $146.8M while Wingo's speech said 36.7 million.

    The economy keeps $1,000 units and the visual formatter multiplies by four; the four speech getters did not.
    """

    @staticmethod
    def _getters(payload: bytes, word: int, first: int, second: int) -> tuple[int, int, int, int]:
        import struct
        from tests.nfl2k5_supersim_draft_fixture import Machine

        machine = Machine(payload)
        contract = Machine.ARENA + 0x100
        machine.put(0xB3C1B4, contract)
        machine.uc.mem_write(contract, b"\x00" * 0x40)
        machine.uc.mem_write(contract + 0xA, struct.pack("<H", word))
        # 0x24 = the two 4-bit multipliers: bits 20-23 scale the bonus, bits 24-27 pick the annual step.
        machine.put(contract + 0x24, (second << 24) | (first << 20))
        return tuple(machine.call(va) for va in (0x73B60, 0x73B90, 0x73BD0, 0x73C20))

    def test_i13_the_patch_installs_once_and_the_script_reads_scaled_dollars(self):
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from mod_editor.core import nfl2k5_resign_speech as speech

        retail = retail_bytes()
        self.assertEqual(speech.status(retail), "retail")
        patched, receipt = speech.apply(retail)
        self.assertEqual(receipt["changed_bytes"], 274)
        self.assertEqual(receipt["file_growth"], 0)
        self.assertEqual(speech.status(patched), "applied")
        again, replay = speech.apply(patched)
        self.assertEqual((again, replay["state"], replay["changed_bytes"]), (patched, "applied", 0))

        # $36.7M and a $29.3M bonus in the game's units speak ten times too little against the $146.8M graphic.
        self.assertEqual(self._getters(retail, 3670, 8, 2), (36, 7, 29, 3))
        self.assertEqual(self._getters(patched, 3670, 8, 2), (146, 8, 117, 4))
        # Four times the already-rounded whole 10 would say 40.0; scaling before the divide keeps 10.6 -> 42.4.
        self.assertEqual(self._getters(retail, 1060, 1, 1)[:2], (10, 6))
        self.assertEqual(self._getters(patched, 1060, 1, 1)[:2], (42, 4))



class StaleLoadingAudioTests(unittest.TestCase):
    """I36: Berman's 2004 loading-screen spots are keyed by player or coach, so no team rule could reach them."""

    def test_i36_both_keys_skip_every_context_on_a_2026_disc(self):
        from mod_editor.core import nfl2k5_stale_speech as speech

        facts = {"rows": {}, "teams": {}, "season_2026": True}
        decided = speech.decide(facts)
        for key, index, kind in ((38816, 5268, speech.PLAYER), (38802, 5192, speech.TEAM)):
            self.assertEqual(speech.HANDLERS[key], kind)          # the rows of the table at 0x4FC850
            self.assertEqual(set(decided[key]), set(speech.retail_values(index)))
        off_season = speech.decide({**facts, "season_2026": False})
        self.assertNotIn(38816, off_season)
        self.assertNotIn(38802, off_season)



class CareerHudTests(unittest.TestCase):
    """I27a: the "F. Last POS: ..." line was drawn over the top-right ESPN watermark."""

    def test_i27a_the_label_sits_below_the_watermark(self):
        source = (__import__("pathlib").Path(__file__).resolve().parents[2]
                  / "tools/mycareer_mode/runtime.c").read_text()
        at = source.index("mode_hud")
        body = source[at:source.index("\n}", at)]
        self.assertIn("620-(float)i/2,48", body)
        self.assertNotIn("620-(float)i/2,38", body)


class DraftHintTests(unittest.TestCase):
    """I28: the draft controls hint was drawn under the ticker, behind the HUD and without its pill."""

    def test_i28_the_hint_uses_the_hud_camera_pill_and_a_visible_z(self):
        import struct
        from mod_editor.core import nfl2k5_draft_clock as clock

        code = clock.code_for(0x14EC5D0)
        targets = {0x14EC5D0 + i + 5 + struct.unpack_from("<i", code, i + 1)[0]
                   for i in range(len(code) - 5) if code[i] == 0xE8}
        self.assertIn(clock.HUD_CAMERA, targets)
        self.assertIn(clock.CAMERA_SET, targets)
        # rewitness 12/11 (B1, the project's option b): no menu selector (edx 1 drew L / R arrows over the CPU line);
        # the I28 cave the update recognises keeps it
        self.assertNotIn(b"\xba\x01\x00\x00\x00", code)
        self.assertIn(b"\x33\xd2", code)                             # xor edx, edx: plain text
        self.assertIn(b"\xba\x01\x00\x00\x00", clock.code_for(0x14EC5D0, previous="i28"))
        self.assertLessEqual(clock.TEXT_Y, 440.0)                    # no longer on the 480p bottom edge
        self.assertIn(struct.pack("<f", 1.0), code)                  # z=1.0, in front of the ticker


def _retail_xbe_bytes():
    import os
    from pathlib import Path

    named = os.environ.get("NFL2K5_RETAIL_XBE")
    if not named or not Path(named).is_file():
        return None
    payload = Path(named).read_bytes()
    return payload if payload[:4] == b"XBEH" else None


def _retail_pack0():
    import os
    from pathlib import Path

    named = os.environ.get("NFL2K5_RETAIL_PACK0")
    if named:
        return Path(named) if Path(named).is_file() else None
    from mod_editor.core.nfl2k5_source_cache import PACK0_SIZE, PACK_FOLDER

    root = Path.home() / ".cache" / "2k5-mod-studio"
    for candidate in sorted(root.glob("*/" + PACK_FOLDER.as_posix() + "/0")) if root.is_dir() else ():
        if candidate.is_file() and candidate.stat().st_size == PACK0_SIZE:
            return candidate
    return None


RETAIL_XBE = _retail_xbe_bytes()
RETAIL_PACK0 = _retail_pack0()


@unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class InjuryReasonFitTests(unittest.TestCase):
    """I24: SportsCenter's injury box cut reasons at 18 characters ("pulled stomach musc")."""

    def test_i24_every_injury_reason_fits_and_the_section_digest_is_rebuilt(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest

        self.assertEqual(fit.status(RETAIL_XBE), "retail")
        section = [s for s in _sections(RETAIL_XBE) if s.index == 14][0]
        for label, old, new, pinned in fit.XBE_SITES:
            self.assertLessEqual(len(new), 18, label)
            self.assertLess(len(new), len(old), label)
            self.assertEqual(RETAIL_XBE.count(old.encode("utf-16le")), 1, label)
            self.assertEqual(RETAIL_XBE.find(old.encode("utf-16le")), pinned, label)
            self.assertLess(section.raw_offset, pinned)
            self.assertLess(pinned, section.raw_offset + section.raw_size)

        patched, receipt = fit.apply(RETAIL_XBE)
        self.assertEqual(receipt["status"], "applied")
        self.assertFalse(receipt["already_applied"])
        self.assertEqual(len(receipt["sites"]),
                         len(fit.XBE_SITES) + len(fit.XBE_LATER_SITES) + len(fit.XBE_POINTER_SITES) + len(fit.XBE_CODE_SITES)
                         + sum(len(sites) for _part, sites in fit.XBE_WORDS_SITES))
        self.assertEqual(len(patched), len(RETAIL_XBE), "text fitting must not move the executable")
        self.assertEqual(fit.status(patched), "applied")
        for label, old, new, _pinned in fit.XBE_SITES:
            self.assertNotIn(old.encode("utf-16le"), patched, label)
            self.assertIn(new.encode("utf-16le"), patched, label)
        self.assertEqual(section_digest(patched, section),
                         patched[section.header_offset + 36:section.header_offset + 56])
        again, second = fit.apply(patched)
        self.assertTrue(second["already_applied"])
        self.assertEqual(again, patched)

    def test_i24_foreign_injury_bytes_are_refused(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        damaged = bytearray(RETAIL_XBE)
        at = RETAIL_XBE.find("pulled stomach muscles".encode("utf-16le"))
        damaged[at:at + 4] = b"\xff\xff\xff\xff"
        self.assertEqual(fit.status(bytes(damaged)), "foreign")
        with self.assertRaises(fit.TextFitError):
            fit.apply(bytes(damaged))


@unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class HelmetWordTests(unittest.TestCase):
    """b82: First Person Football writes FUMBLE, Timeout, First Down ... over the field, a third too wide on 16:9."""

    #: the instruction that names each word, all eight (0x79750 takes the text, 0x7CF98 draws it)
    USERS = {0x7D77C: "FIRST DOWN", 0x7D849: "INTERCEPTION", 0x7A3A9: "FUMBLE", 0x7A3C9: "FAIR CATCH", 0x7A3F4: "INCOMPLETE",
             0x7A42C: "TOUCHDOWN", 0x7A49B: "TURNOVER ON DOWNS", 0x7A519: "TIMEOUT"}

    def size(self, payload):
        import struct
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        return tuple(round(v, 4) for v in struct.unpack("<2f", XbeImage(payload).read(0x4EDB90, 8)))

    def test_all_eight_are_capitals_where_the_program_looks_for_them(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        image = XbeImage(fit.apply(RETAIL_XBE)[0])
        for user, text in self.USERS.items():
            push, at = image.read(user, 1), int.from_bytes(image.read(user + 1, 4), "little")
            self.assertEqual((push, image.read(at, 60).decode("utf-16le", "replace").split("\0")[0]), (b"\x68", text))
            self.assertEqual(RETAIL_XBE.count(at.to_bytes(4, "little")), 1, text)      # nothing else names this text

    def test_the_shape_follows_the_picture(self):
        """4:3 keeps the original's size. In a 16:9 program they get narrower by its 3/4, also when it was fitted before."""
        from mod_editor.core import nfl2k5_b81_text_fit as fit, nfl2k5_widescreen as widescreen

        narrow = fit.apply(RETAIL_XBE)[0]
        self.assertEqual((fit.status(narrow), self.size(narrow)), ("applied", (1.0, 1.0)))
        wide = widescreen.apply(narrow)[0]
        self.assertEqual((fit.status(wide), self.size(wide)), ("partial", (1.0, 1.0)))
        done, receipt = fit.apply(wide)
        self.assertEqual([site["label"] for site in receipt["sites"]], ["helmet_word_size"])
        self.assertEqual((fit.status(done), self.size(done)), ("applied", fit.HELMET_WORD_SIZE))
        self.assertLess(abs(fit.HELMET_WORD_SIZE[0] / fit.HELMET_WORD_SIZE[1] - .75), .01)
        self.assertEqual(fit.apply(widescreen.apply(RETAIL_XBE)[0])[0], done)
        self.assertEqual(fit.apply(done)[0], done)

    def test_both_sizes_are_read_by_this_drawing_only(self):
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        image = XbeImage(RETAIL_XBE)
        for value, users in ((0x4EDB90, (0x7C0A2, 0x7CFA6)), (0x4EDB94, (0x7C097, 0x7CFB1))):
            self.assertEqual(RETAIL_XBE.count(value.to_bytes(4, "little")), 2)
            for user in users:
                self.assertEqual(image.read(user, 4), value.to_bytes(4, "little"))

    def test_other_words_there_are_left_alone(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        changed = bytearray(RETAIL_XBE)
        changed[XbeImage(RETAIL_XBE).offset(0xE6353C, 1)] ^= 1
        fitted, receipt = fit.apply(bytes(changed))
        self.assertNotIn("helmet words", fit._part_states(fitted))
        self.assertFalse([site["label"] for site in receipt["sites"] if site["label"].startswith("helmet_word")])
        self.assertEqual(XbeImage(fitted).read(0xE63480, 0xD0), XbeImage(bytes(changed)).read(0xE63480, 0xD0))


@unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
class StatColumnFitTests(unittest.TestCase):
    """I24: SportsCenter's box-score cell and the halftime ticker cut their left edge.

    Both widgets right-align, so the leading glyph is what disappears: the
    receiver line printed "(3 rec" for "3 rec, 117 yds" and the ticker printed
    "03 yds" for "103 yds".  The fit is a shorter format of the same meaning in
    the same allocation, never a moved pointer.
    """

    def _site(self, label):
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        return [site for site in fit.XBE_SITES if site[0] == label][0]

    def test_the_receiver_line_fits_the_box_score_cell(self):
        _label, old, new, pinned = self._site("pickens_stat_line")
        self.assertEqual((old, new, pinned), ("%d rec, %d yds%s", "%d/%d%s", 0xB0F864))
        self.assertEqual(RETAIL_XBE.find(old.encode("utf-16le")), pinned)
        was = old % (3, 117, "")
        now = new % (3, 117, "")
        self.assertEqual((was, now), ("3 rec, 117 yds", "3/117"))
        self.assertLessEqual(len(now), 17)
        self.assertLess(len(now), len(was))

    def test_every_ticker_stat_column_loses_one_glyph_and_keeps_its_separator(self):
        for label, old, new, pinned in (
            ("ticker_rush_line", "%d rush yds ", "%d rush yd ", 0xB08424),
            ("ticker_pass_line", "%d pass yds ", "%d pass yd ", 0xB08440),
            ("ticker_rec_line", "%d rec yds ", "%d rec yd ", 0xB0845C),
        ):
            site = self._site(label)
            self.assertEqual(site[1:], (old, new, pinned), label)
            self.assertEqual(RETAIL_XBE.count(old.encode("utf-16le")), 1, label)
            self.assertEqual(RETAIL_XBE.find(old.encode("utf-16le")), pinned, label)
            self.assertTrue(new.endswith(" "), label)
            self.assertEqual(len(new), len(old) - 1, label)
            self.assertLess(len(new % 103), len(old % 103), label)

    def test_the_fitted_columns_are_written_and_the_retail_forms_are_gone(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        patched, receipt = fit.apply(RETAIL_XBE)
        self.assertEqual(receipt["status"], "applied")
        labels = {site["label"] for site in receipt["sites"]}
        self.assertTrue({"pickens_stat_line", "ticker_rush_line",
                         "ticker_pass_line", "ticker_rec_line"} <= labels)
        for label in ("pickens_stat_line", "ticker_rush_line", "ticker_pass_line", "ticker_rec_line"):
            old, new = self._site(label)[1:3]
            self.assertNotIn(old.encode("utf-16le"), patched, label)
            self.assertIn(new.encode("utf-16le"), patched, label)
        self.assertEqual(len(patched), len(RETAIL_XBE))


@unittest.skipUnless(RETAIL_PACK0, "no retail pack 0 in the 2K5 source cache")
class PackTextFitTests(unittest.TestCase):
    """I26 welcome season and I24 Minkah bio lines are fixed STRG allocations in pack 0."""

    def setUp(self):
        import os
        import tempfile
        from types import SimpleNamespace

        from mod_editor.core import platform_compat

        self.platform = platform_compat
        self.size = RETAIL_PACK0.stat().st_size
        handle, self.path = tempfile.mkstemp(prefix="b81-text-fit-", suffix=".pack0")
        os.close(handle)
        self.fd = os.open(self.path, os.O_RDWR)
        os.ftruncate(self.fd, self.size)
        source = os.open(RETAIL_PACK0, os.O_RDONLY)
        try:
            for _label, offset, allocation, _sha, _old, _new in self._sites():
                self.platform.pwrite(self.fd, self.platform.pread(source, allocation, offset), offset)
            from mod_editor.core import nfl2k5_b81_text_fit as fit
            for _label, record_at, _width_at in fit.SCENE_WIDTH_SITES:      # the SportsCenter header widgets
                self.platform.pwrite(self.fd, self.platform.pread(source, 0x70, record_at), record_at)
        finally:
            os.close(source)
        self.entries = {"vc_53450030/0": SimpleNamespace(byte_offset=0, size=self.size)}

    def tearDown(self):
        import os

        os.close(self.fd)
        os.unlink(self.path)

    @staticmethod
    def _sites():
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        return fit.PACK0_SITES

    def test_i24_the_disc_copy_gets_the_wider_box_score_headers(self):
        import struct

        from mod_editor.core import nfl2k5_b81_text_fit as fit
        from mod_editor.core import platform_compat as io   # the POSIX-only positional calls fail on Windows

        self.assertEqual(fit.disc_status(self.fd, self.entries), "retail")
        receipt = fit.apply_disc(self.fd, self.entries, io.pwrite)
        widths = [row for row in receipt["written"] if row["label"].startswith("header_width_")]
        self.assertEqual(len(widths), 2)
        for _label, _record, width_at in fit.SCENE_WIDTH_SITES:
            self.assertEqual(struct.unpack("<f", io.pread(self.fd, 4, width_at))[0], fit.SCENE_WIDTH_NEW)
        self.assertEqual(fit.disc_status(self.fd, self.entries), "applied")
        self.assertEqual(fit.apply_disc(self.fd, self.entries, io.pwrite)["written"], [])

    def test_i26_the_owner_welcome_email_is_season_agnostic(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        welcome = [row for row in fit.PACK0_SITES if row[0] == "owner_welcome_season"][0]
        label, offset, allocation, _sha, old, new = welcome
        self.assertIn("2004-2005 season", old)
        self.assertNotIn("2004", new)
        self.assertIn("upcoming season", new)
        self.assertLessEqual(len(new.encode("utf-16le")) + 2, allocation)
        self.assertEqual(fit.disc_status(self.fd, self.entries), "retail")
        receipt = fit.apply_disc(self.fd, self.entries, self.platform.pwrite)
        self.assertEqual(receipt["after"], "applied")
        self.assertEqual(fit.disc_status(self.fd, self.entries), "applied")
        raw = self.platform.pread(self.fd, allocation, offset)
        text = raw.decode("utf-16le").rstrip("\0")
        self.assertEqual(text, new)
        self.assertNotIn("2004-2005", text)
        second = fit.apply_disc(self.fd, self.entries, self.platform.pwrite)
        self.assertEqual(second["written"], [])

    def test_i24_the_minkah_bio_lines_fit_the_bio_box(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        lines = {row[0]: row for row in fit.PACK0_SITES if row[0].startswith("scouting_")}
        self.assertEqual(set(lines), {"scouting_rarely_intercepts", "scouting_knack_intercepts"})
        for label, row in lines.items():
            _label, _offset, _allocation, _sha, old, new = row
            self.assertIn("interception", old, label)
            self.assertLessEqual(len(new), 30, label)
        receipt = fit.apply_disc(self.fd, self.entries, self.platform.pwrite)
        self.assertEqual(receipt["after"], "applied")
        for label, row in lines.items():
            _label, offset, allocation, _sha, _old, new = row
            text = self.platform.pread(self.fd, allocation, offset).decode("utf-16le").rstrip("\0")
            self.assertEqual(text, new, label)
            self.assertNotIn("intercepti", text[:30], label)

    def test_i24_foreign_pack_text_is_refused(self):
        from mod_editor.core import nfl2k5_b81_text_fit as fit

        label, offset, allocation, _sha, _old, _new = fit.PACK0_SITES[1]
        self.platform.pwrite(self.fd, b"\xff" * allocation, offset)
        self.assertEqual(fit.disc_status(self.fd, self.entries), "foreign")
        with self.assertRaises(fit.TextFitError):
            fit.apply_disc(self.fd, self.entries, self.platform.pwrite)


def _released_v09_xbe():
    import os
    from pathlib import Path

    named = os.environ.get("NFL2K5_V09_RELEASED_XBE")
    return Path(named) if named and Path(named).is_file() else None


@unittest.skipUnless(_released_v09_xbe(), "the released v0.9 default.xbe fixture (NFL2K5_V09_RELEASED_XBE) is required")
class ReleasedV09InPlaceTests(unittest.TestCase):
    """I26/I27c on a released v0.9 disc: the text changes are this release's only.

    12/5 battery: the I27c Upgrades strings and the I26 save-label hook were built into the beta-80 "previous" blob and
    hook list too, and the I26 Auto Save notices changed under the installed v0.9 span, so the v0.9 MyCareer and Auto
    Save read "foreign" and the history screen and v0.9 update refused for the wrong reason. Released revisions keep
    their own strings and hooks; Auto Save reads the v0.9 notices as "previous" and rewrites only that span."""

    @classmethod
    def setUpClass(cls):
        cls.xbe = _released_v09_xbe().read_bytes()

    def test_the_v09_mycareer_is_the_beta_80_revision(self):
        from mod_editor.core import nfl2k5_my_career_mode as mode

        self.assertEqual(mode.previous_revision(self.xbe), "beta-80")
        self.assertEqual(mode.status(self.xbe), "previous")
        self.assertNotIn("mode_save_label", {name for name, *_ in mode.sites(0x10000, 0x20000, previous="beta-80")})
        self.assertIn("mode_save_label", {name for name, *_ in mode.sites(0x10000, 0x20000)})

    def test_the_v09_auto_save_notices_are_rewritten_beside_its_untouched_earlier_code(self):
        """Integration round 3 (project rule: franchise's design stands). An in-place v0.9 update keeps the earlier Auto
        Save CODE (it reads "previous"; the new Auto Save with the quiet week-save dialogs comes only with a build from
        retail), so ``apply`` still refuses it. The three notices are DATA in the owner's own read-only span, which the
        code reaches only through fixed offsets, so ``upgrade_notices`` rewrites that span and nothing else. Proven on
        the released v0.9 executable's bytes: every changed byte lies in the notice span, the allocator's seals or a
        section digest; the Auto Save code and data, all its hooks and the MyCareer runtime are byte for byte as released."""
        from mod_editor.core import nfl2k5_franchise_autosave as autosave
        from mod_editor.core import nfl2k5_my_career_mode as career
        from mod_editor.core import nfl2k5_xbe_space as space
        from mod_editor.core.nfl2k5_bump_strength import _sections
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        before = self.xbe
        self.assertEqual(autosave.status(before), "previous")
        earlier = autosave.installed_revision(before)
        self.assertIs(earlier, autosave.previous_assembly)
        self.assertTrue(autosave.notices_are_previous(before))
        with self.assertRaises(autosave.FranchiseAutosaveError) as refused:
            autosave.apply(before)                       # the code is not replaced in place (it is linked to MyCareer)
        self.assertEqual(str(refused.exception), autosave.PREVIOUS_REFUSAL)

        after, receipt = autosave.upgrade_notices(before)
        self.assertEqual((receipt["status"], receipt["upgraded_from"], receipt["file_growth"]),
                         ("notices_current", "previous", 0))
        self.assertEqual(len(after), len(before))
        self.assertEqual(autosave.status(after), "previous")                 # still the earlier Auto Save, never foreign
        self.assertIs(autosave.installed_revision(after), earlier)
        self.assertFalse(autosave.notices_are_previous(after))
        owned_before, owned_after = autosave.allocations(before), autosave.allocations(after)
        self.assertEqual(owned_before, owned_after)
        old, new = XbeImage(before), XbeImage(after)
        for kind in ("code", "data"):
            va, size = owned_before[kind]["va"], owned_before[kind]["size"]
            self.assertEqual(new.read(va, size), old.read(va, size), kind)
        ro = owned_before["read_only"]
        self.assertEqual(new.read(ro["va"], ro["size"]), autosave.read_only_bytes())
        self.assertEqual(old.read(ro["va"], ro["size"]), autosave.read_only_bytes(previous=True))
        self.assertIn("Save MyNFL manually once.".encode("utf-16le"), after)
        self.assertNotIn("Save Franchise manually once.".encode("utf-16le"), after)
        # every hook site of the earlier Auto Save, and the whole MyCareer runtime that links it
        for _name, va, _before_bytes, edit in autosave.installed_sites(before):
            self.assertEqual(new.read(va, len(edit)), old.read(va, len(edit)), _name)
        self.assertEqual(career.status(before), "previous")
        self.assertEqual(career.status(after), "previous")
        code, data = career.legacy.allocations(before)
        for owned in (code, data):
            self.assertEqual(new.read(owned["va"], owned["size"]), old.read(owned["va"], owned["size"]))
        # no byte moves outside the notice span, the allocator's own seals and the section digests
        allowed = [(ro["raw"], ro["raw"] + ro["size"]),
                   (space.SCALE_DIRECTORY, space.SCALE_DIRECTORY + space.PAGE),
                   (space.DIRECTORY, space.LIB_COPY),
                   (space.META_START, space.META_START + 56 * space.SCALE_COUNT)]
        allowed += [(s.header_offset + 36, s.header_offset + 56) for s in _sections(before)]
        strays = [i for i, (a, b) in enumerate(zip(before, after)) if a != b
                  and not any(lo <= i < hi for lo, hi in allowed)]
        self.assertEqual(strays, [])
        self.assertTrue(any(a != b for a, b in zip(before, after)))
        # and a second pass finds nothing to do
        self.assertEqual(autosave.upgrade_notices(after), (after, None))


class MyCareerSaveNameTests(unittest.TestCase):
    """I26: a MyCareer save defaulted to "MyNFL5"; the native save flow must label it MyCareer."""

    def test_i26_the_save_label_hook_is_declared_on_the_native_label_load(self):
        from mod_editor.core import nfl2k5_my_career_mode as mode

        hooks = {name: (va, pin, op) for name, va, pin, op in mode.MODE_HOOKS}
        self.assertEqual(hooks["mode_save_label"], (0x16E479, "8b0cbdd033aa00", 0xE8))
        source = (__import__("pathlib").Path(__file__).resolve().parents[2]
                  / "tools/mycareer_mode/runtime.S").read_text()
        body = source[source.index("mode_save_label:"):]
        body = [line.split("/*")[0].strip() for line in body.splitlines()]
        body = [line for line in body if line and not line.startswith("*")]
        self.assertEqual(body[:7], [
            "mode_save_label:", "mov ecx,DWORD PTR [edi*4+0xaa33d0]",
            "cmp DWORD PTR [state+2580],2", "jne 1f",
            "mov ecx,OFFSET FLAT:mode_text", "1: ret"])

    @unittest.skipUnless(RETAIL_XBE, "set NFL2K5_RETAIL_XBE to the retail default.xbe")
    def test_i26_the_installed_handler_labels_a_running_career_mycareer(self):
        import struct

        from mod_editor.core import nfl2k5_my_career_mode as mode
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage

        self.assertEqual(mode.status(RETAIL_XBE), "retail")
        patched, receipt = mode.apply(RETAIL_XBE)
        self.assertEqual(mode.status(patched), "applied")
        labels = mode.installed_labels(patched)
        image = XbeImage(patched)
        handler = image.read(labels["mode_save_label"], 32)
        self.assertEqual(handler[:7], bytes.fromhex("8b0cbdd033aa00"))
        # cmp dword [state+2580], 2 / jne +5 / mov ecx, mode_text / ret
        state_va = mode.legacy.allocations(patched)[1]["va"] + 2580
        self.assertEqual(handler[7:14], b"\x83\x3d" + struct.pack("<I", state_va) + b"\x02")
        self.assertEqual(handler[14:16], b"\x75\x05")
        self.assertEqual(handler[16:17], b"\xb9")
        self.assertEqual(struct.unpack_from("<I", handler, 17)[0], labels["mode_text"])
        self.assertEqual(handler[21:22], b"\xc3")
        hook = [row for row in mode.installed_sites(patched) if row[0] == "mode_save_label"][0]
        _name, va, before, after = hook
        self.assertEqual(before, bytes.fromhex("8b0cbdd033aa00"))
        self.assertEqual(after[0], 0xE8)
        self.assertEqual(va + 5 + struct.unpack("<i", after[1:5])[0], labels["mode_save_label"])


@unittest.skipUnless(_have_uc(), "unicorn is required to run the MyCareer template")
class I27cUpgradesTableTests(unittest.TestCase):
    """I27c: Upgrades showed 1 of 25 attributes at a time; all 25 now stay on screen."""

    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_my_career_fixture import XBE, HAVE_UC
        if not (HAVE_UC and XBE.is_file()):
            raise unittest.SkipTest("pinned USA XBE and Unicorn required")
        from mod_editor.core import nfl2k5_my_career_mode as mode
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from tests.mod_editor.test_nfl2k5_my_career_m3_menus import retail_roster

        cls.payload, cls.roster = mode.apply(retail_bytes())[0], retail_roster()

    def test_i27c_the_upgrades_screen_draws_all_25_attributes_with_the_point_highlighted(self):
        import struct

        from mod_editor.core import nfl2k5_my_career_mode as mode
        from mod_editor.core import nfl2k5_my_career_progression as progression
        from tests.mod_editor.test_nfl2k5_my_career_m3_menus import Machine

        with Machine(self.payload) as m:
            player = m.create(self.roster, preseason=False)
            m.select(4)
            self.assertEqual(m.top(), m.labels["m3_upgrade_menu"])
            calls = []

            def capture():
                # The compiler's text clone takes the line in EAX, the highlight
                # in EDX and the font in ECX; x and y are its two cdecl stack
                # arguments (the caller pops them after the return).
                line, selected, sp = m.reg("EAX"), m.reg("EDX"), m.reg("ESP")
                self.assertGreater(line, 0x10000)
                x = struct.unpack("<f", m.uc.mem_read(sp + 4, 4))[0]
                y = struct.unpack("<f", m.uc.mem_read(sp + 8, 4))[0]
                raw = bytes(m.uc.mem_read(line, 64)).decode("utf-16-le", "ignore")
                calls.append((raw.split("\x00")[0], selected, x, y))
                m.ret()

            line = "text" if "text" in m.labels else "text.constprop.0"
            m.replace_stub(m.labels[line], capture)
            m.call("m3_draw_upgrade", ecx=m.manager)
            self.assertEqual(len(calls), 26, calls)
            rows, bottom = calls[:25], calls[25]
            selected = m.get(mode.EXTRA_VA + 72)
            self.assertLess(selected, 25)
            position = m.get(m.state + 149)
            for i, (_, field, _label) in enumerate(progression.FIELDS):
                line, highlight, x, y = rows[i]
                name = bytes(m.uc.mem_read(m.labels["m3_rating_" + field], 64)).decode(
                    "utf-16-le", "ignore").split("\x00")[0]
                value = m.uc.mem_read(player + progression.FIELDS[i][0], 1)[0]
                self.assertEqual(line, f"{name} {value}")
                self.assertEqual((highlight, x, y), (int(i == selected), 520.0, 92.0 + 11.0 * i))
                self.assertLessEqual(len(name), 16)     # the right-hand column stays clear of the menu
            value = m.uc.mem_read(player + progression.FIELDS[selected][0], 1)[0]
            cap = progression.CAPS[position][selected]
            cost = progression.cost(value)
            name = rows[selected][0].rsplit(" ", 1)[0]
            self.assertEqual(bottom, (f"{name} {value}/{cap}. {cost} XP. {m.get(m.state + 64)} XP left.",
                                      0, 320.0, 380.0))

    def test_i27c_the_cap_masks_match_the_cap_table_and_the_table_fits_the_budget(self):
        import struct

        from mod_editor.core import nfl2k5_my_career_mode as mode
        from mod_editor.core import nfl2k5_my_career_progression as progression

        blob, labels = mode.code_for(0x400000, 0x500000)
        self.assertNotIn("m3_caps", labels)              # 425 bytes replaced by 25 masks
        self.assertGreaterEqual(mode.TAG_OFFSET - (labels["content_end"] - 0x400000), 0)      # 26 bytes left on 12/23
        masks = struct.unpack_from("<25I", blob, labels["m3_capmask"] - 0x400000)
        for position in range(17):
            for i, (_offset, key, _label) in enumerate(progression.FIELDS):
                mask = masks[i]
                cap = 90 if not mask & 0x80000000 else 99 if (mask >> position) & 1 else 75
                self.assertEqual(cap, progression.CAPS[position][i], f"{position}:{key}")



class TextFitWiringTests(unittest.TestCase):
    """The fit runs in every build, XBE and disc side, not behind a preset option."""

    def test_the_patch_runs_in_the_executable_and_in_the_image_copy(self):
        from pathlib import Path

        source = (Path(__file__).resolve().parents[2] / "mod_editor/core/nfl2k5_throw_tuning.py").read_text()
        self.assertIn("b81_text_fit.apply(patched)", source)
        self.assertIn("b81_text_fit.apply_disc(dst, entries, platform_compat.pwrite)", source)
        self.assertIn('receipt["b81_text_fit_patch"]', source)
        self.assertIn('receipt["b81_text_fit_disc_patch"]', source)


if __name__ == "__main__":
    unittest.main()


class I27dMenuBackgroundTests(unittest.TestCase):
    """I27d: MyCareer menus took the profile's favourite team (Giants) for the background instead of the career team.

    The front end asks 0x69E70 for the menu team; it answers the override word 0xA84494 first, and 0x69E60 sets it
    (every retail team screen does).  MyCareer's navigation hooks now set it to the career team, and leaving clears it.
    """

    @classmethod
    def setUpClass(cls):
        from tests.nfl2k5_my_career_fixture import XBE, HAVE_UC
        if not (HAVE_UC and XBE.is_file()):
            raise unittest.SkipTest("pinned USA XBE and Unicorn required")
        from mod_editor.core import nfl2k5_my_career_mode as mode
        from tests.nfl2k5_supersim_draft_fixture import retail_bytes
        from tests.mod_editor.test_nfl2k5_my_career_m3_menus import retail_roster

        cls.payload, cls.roster = mode.apply(retail_bytes())[0], retail_roster()

    def _override_calls(self, label):
        from tests.mod_editor.test_nfl2k5_my_career_m3_menus import Machine

        with Machine(self.payload) as m:
            m.create(self.roster, preseason=False)
            team = m.get(m.state + 2588)
            self.assertGreater(team, 0x10000)
            seen = []
            m.replace_stub(0x69E60, lambda: (seen.append(m.reg("ECX")), m.ret()))
            m.call(label, ecx=m.manager, edx=0x12345678)
            return team, seen

    def test_i27d_loading_a_career_sets_the_menu_team_to_the_career_team(self):
        team, seen = self._override_calls("mode_loaded")
        self.assertEqual(seen, [team])

    def test_i27d_every_career_navigation_push_keeps_the_menu_team(self):
        team, seen = self._override_calls("mode_route")
        self.assertEqual(seen, [team])

    def test_i27d_quitting_the_career_clears_the_override(self):
        from tests.mod_editor.test_nfl2k5_my_career_m3_menus import Machine

        with Machine(self.payload) as m:
            m.create(self.roster, preseason=False)
            seen = []
            m.replace_stub(0x69E60, lambda: (seen.append(m.reg("ECX")), m.ret()))
            m.replace_stub(0xC8190, lambda: (m.put(0xE576A0, 0), m.ret()))
            m.call("mode_quit", ecx=m.manager)
            self.assertEqual(seen, [0])
