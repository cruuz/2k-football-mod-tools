"""Fail-first tests for I35: Jaguars 2013+ logo, Falcons swoosh, Ravens smooth digits, Vikings Nordic digits, hair scalp tops."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import numpy as np

from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_historic_styles as hs
from mod_editor.core import nfl2k5_jaguars_logo_2026 as jax
from mod_editor.core import nfl2k5_kit_fixes_2026 as kf
from mod_editor.core import nfl2k5_menu_helmet_w2026 as hw
from mod_editor.core import nfl2k5_uniform_fixes_b81s as uf
from tools.nfl2k5_playbook_position_recode import OuterImage

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import nfl_txtr as tx  # noqa: E402

PREVIEW_ISO = Path(
    os.environ.get(
        "NFL2K5_PREVIEW_XISO",
        "/media/noah/12TB HDD1/2K5-staging/b81-preview/SOFTDRINK 2K28 beta 81 PREVIEW 9ae8a19c9 (2026-12-02).xiso.iso",
    )
)


class JaguarsLogo2026Tests(unittest.TestCase):
    def test_modern_logo_renders_and_detects_standalone(self):
        ref = jax.render_standalone_logo(256, rim=3, shadow=True)
        self.assertEqual(ref.shape, (256, 256, 4))
        self.assertTrue(jax._is_already_modern_standalone(ref, ref))
        blank = np.zeros_like(ref)
        self.assertFalse(jax._is_already_modern_standalone(blank, ref))

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_preview_jaguars_surfaces_fail_first_then_modern(self):
        with OuterImage(PREVIEW_ISO) as arch:
            # 1. Standalone menu logos
            for agg, member, sz, rim, sh in [
                ("logos", "logo_12_0", 256, 3, True),
                ("mini", "logo_s12_0", 64, 1, False),
                ("flipchip", "12_flipchip_00_h0", 64, 1, False),
            ]:
                _, sp = jax._locate_agg(arch, agg, member)
                idx0, pal0, base = hw.read_slot(sp)
                r0 = pal0[idx0].astype(np.uint8)
                ref = jax.render_standalone_logo(sz, rim=rim, shadow=sh)
                self.assertFalse(jax._is_already_modern_standalone(r0, ref), f"{agg}/{member} should start old")
                sp1 = hw.requantise(sp, ref.astype(np.int64), base)
                self.assertEqual(len(sp1), len(sp))
                idx1, pal1, _ = hw.read_slot(sp1)
                self.assertTrue(jax._is_already_modern_standalone(pal1[idx1].astype(np.uint8), ref))

            # 2. Menu helmet & uniform cards
            for (agg, member), cfg in jax.HELMET_CARDS.items():
                _, sp = jax._locate_agg(arch, agg, member)
                idx0, pal0, base = hw.read_slot(sp)
                r0 = pal0[idx0].astype(np.uint8)
                self.assertFalse(jax._helmet_card_is_modern(r0, cfg), f"{agg}/{member} should start old")
                painted = jax.paint_helmet_card_rgba(r0, cfg)
                sp1 = hw.requantise(sp, painted.astype(np.int64), base)
                self.assertEqual(len(sp1), len(sp))
                idx1, pal1, _ = hw.read_slot(sp1)
                self.assertTrue(jax._helmet_card_is_modern(pal1[idx1].astype(np.uint8), cfg),
                                f"{agg}/{member} should be modern after fix")

            # 3. In-game 12H0 helmet00 & logo + fr12.iff 12_teamlogo_00_h0
            entries = {e.name_id: e for e in arch.entries}
            e = entries[hs.name_id("12H0.IFF")]
            raw = arch.read(e.virtual_offset, e.size)
            chunks = tx.parse_chunks(raw, allow_trailing=True)
            sp = raw[chunks[11].offset:chunks[11].end_offset]
            c0 = tx.parse_chunks(sp)[0]
            d0, _ = tx.decode_chunk(sp, c0)
            t0 = tx.parse_texture(d0, c0)
            r0 = np.frombuffer(tx.texture_to_rgba(d0, c0, t0), np.uint8).reshape(256, 256, 4)
            self.assertFalse(jax.ingame_helmet_is_modern(r0))
            sp1 = jax.update_compressed_txtr(sp, jax.patch_ingame_helmet_rgba(r0))
            self.assertEqual(len(sp1), len(sp))
            c1 = tx.parse_chunks(sp1)[0]
            d1, _ = tx.decode_chunk(sp1, c1)
            t1 = tx.parse_texture(d1, c1)
            r1 = np.frombuffer(tx.texture_to_rgba(d1, c1, t1), np.uint8).reshape(256, 256, 4)
            self.assertTrue(jax.ingame_helmet_is_modern(r1))


class FalconsRavensVikingsTests(unittest.TestCase):
    def test_vikings_nordic_digits_have_upper_left_sail_serif(self):
        for d in range(10):
            rgba = uf.render_vikings_digit(d, (255, 255, 255))
            self.assertEqual(rgba.shape, (64, 64, 4))
            self.assertGreater(int((rgba[..., 3] > 200).sum()), 350)
            # Upper-left sail serif extends left of main body column (x < 16, y < 14) on 0, 2, 3, 5, 6, 7, 8, 9
            if d in (0, 2, 3, 5, 6, 7, 8, 9):
                self.assertGreater(int((rgba[2:14, 9:16, 3] > 128).sum()), 5, f"digit {d} missing sail serif")

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_falcons_swoosh_ravens_digits_vikings_digits_on_preview(self):
        with OuterImage(PREVIEW_ISO) as arch:
            entries = {e.name_id: e for e in arch.entries}
            # Falcons swoosh
            e10 = entries[hs.name_id("10H0.IFF")]
            raw10 = arch.read(e10.virtual_offset, e10.size)
            ch10 = tx.parse_chunks(raw10, allow_trailing=True)[3]
            donor = kf.texture_rgba(raw10[ch10.offset:ch10.end_offset])
            for sel, sw_hex, fd_hex, mode in uf.FALCONS_KITS:
                e = entries[hs.name_id(f"{sel}.IFF")]
                raw = arch.read(e.virtual_offset, e.size)
                chunks = tx.parse_chunks(raw, allow_trailing=True)
                js = raw[chunks[1].offset:chunks[1].end_offset]
                ss = raw[chunks[3].offset:chunks[3].end_offset]
                jr0, sr0 = kf.texture_rgba(js), kf.texture_rgba(ss)
                self.assertTrue(uf.falcons_needs_swoosh_fix(sr0, jr0, sw_hex, fd_hex), f"{sel} should need fix")
                nj, ns = uf.apply_falcons_swoosh_rgba(
                    jr0, sr0, donor, swoosh_hex=sw_hex, field_hex=fd_hex, clear_mode=mode
                )
                js1 = uf._rebuild_tset_with_rgba(js, nj)
                ss1 = uf._rebuild_tset_with_rgba(ss, ns)
                self.assertEqual(len(js1), len(js))
                self.assertEqual(len(ss1), len(ss))
                self.assertFalse(uf.falcons_needs_swoosh_fix(kf.texture_rgba(ss1), kf.texture_rgba(js1), sw_hex, fd_hex))

            # Ravens smooth digits (sample jersey 0, 2, 8 on 02H0 and 02A0)
            for sel, is_home in (("02H0", True), ("02A0", False)):
                e = entries[hs.name_id(f"{sel}.IFF")]
                raw = arch.read(e.virtual_offset, e.size)
                chunks = tx.parse_chunks(raw, allow_trailing=True)
                for ci in (13, 15, 21):
                    sp = raw[chunks[ci].offset:chunks[ci].end_offset]
                    c0 = tx.parse_chunks(sp)[0]
                    d0, _ = tx.decode_chunk(sp, c0)
                    t0 = tx.parse_texture(d0, c0)
                    r0 = np.frombuffer(tx.texture_to_rgba(d0, c0, t0), np.uint8).reshape(64, 64, 4)
                    self.assertTrue(uf.ravens_needs_smooth(r0, is_home=is_home), f"{sel} ch{ci} should need smooth")
                    sp1 = uf._rebuild_digit_txtr(sp, uf.smooth_ravens_digit(r0, is_home=is_home))
                    self.assertEqual(len(sp1), len(sp))
                    c1 = tx.parse_chunks(sp1)[0]
                    d1, _ = tx.decode_chunk(sp1, c1)
                    t1 = tx.parse_texture(d1, c1)
                    r1 = np.frombuffer(tx.texture_to_rgba(d1, c1, t1), np.uint8).reshape(64, 64, 4)
                    self.assertFalse(uf.ravens_needs_smooth(r1, is_home=is_home), f"{sel} ch{ci} not idempotent")

            # Vikings Nordic digits (sample 0, 2, 7 on 15H0 and 15A0)
            for sel, fill_rgb in (("15H0", (255, 255, 255)), ("15A0", (79, 38, 131))):
                e = entries[hs.name_id(f"{sel}.IFF")]
                raw = arch.read(e.virtual_offset, e.size)
                chunks = tx.parse_chunks(raw, allow_trailing=True)
                for ci in (13, 15, 20):
                    sp = raw[chunks[ci].offset:chunks[ci].end_offset]
                    c0 = tx.parse_chunks(sp)[0]
                    d0, _ = tx.decode_chunk(sp, c0)
                    t0 = tx.parse_texture(d0, c0)
                    r0 = np.frombuffer(tx.texture_to_rgba(d0, c0, t0), np.uint8).reshape(64, 64, 4)
                    ref = uf.render_vikings_digit(ci - 13, fill_rgb)
                    self.assertFalse(uf._digit_matches(r0, ref), f"{sel} ch{ci} should start non-Nordic")
                    sp1 = uf._rebuild_digit_txtr(sp, ref)
                    self.assertEqual(len(sp1), len(sp))
                    c1 = tx.parse_chunks(sp1)[0]
                    d1, _ = tx.decode_chunk(sp1, c1)
                    t1 = tx.parse_texture(d1, c1)
                    r1 = np.frombuffer(tx.texture_to_rgba(d1, c1, t1), np.uint8).reshape(64, 64, 4)
                    self.assertTrue(uf._digit_matches(r1, ref))


class HairScalpTopConsistencyTests(unittest.TestCase):
    def test_long_flow_and_mullet_carry_scalp_top(self):
        self.assertEqual(hair.TOP_OF_MESH.get("long_flow"), "locs")
        self.assertEqual(hair.TOP_OF_MESH.get("mullet"), "locs")
        # Legacy top map still preserves backward compatibility for older grown preview scenes
        self.assertNotIn("long_flow", hair.LEGACY_TOP_OF_MESH)
        self.assertNotIn("mullet", hair.LEGACY_TOP_OF_MESH)

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_preview_outer3_recognised_as_previous_and_upgrades_cleanly(self):
        from mod_editor.core import nfl2k5_music_archive as archive

        with archive.Disc(PREVIEW_ISO, descriptors=()) as disc:
            _entry, outer3 = hair._outer3(disc)
        self.assertEqual(hair.collection_status(outer3), "previous")
        upgraded, rec = hair.compile_collection(outer3)
        self.assertEqual(hair.collection_status(upgraded), "applied")
        self.assertGreater(len(rec["scenes"]), 0)


if __name__ == "__main__":
    unittest.main()
