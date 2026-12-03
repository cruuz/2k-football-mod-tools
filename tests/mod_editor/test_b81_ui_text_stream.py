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
        for key, index in ((38816, 5268), (38802, 5192)):
            self.assertEqual(speech.HANDLERS[key], speech.RAW)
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
        self.assertIn(b"\xba\x01\x00\x00\x00", code)                 # mov edx, 1: the menu pill
        self.assertLessEqual(clock.TEXT_Y, 440.0)                    # no longer on the 480p bottom edge
        self.assertIn(struct.pack("<f", 1.0), code)                  # z=1.0, in front of the ticker


if __name__ == "__main__":
    unittest.main()
