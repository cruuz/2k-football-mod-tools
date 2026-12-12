"""Fail-first tests for I35: Jaguars 2013+ logo, Falcons swoosh, Ravens smooth digits, hair scalp tops (the Vikings keep
their own digits: Noah 12/5, "old vikings digits are fine, dont update")."""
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


class _RecordingImage:
    """Read-only stand-in for OuterImage(writable=True): reads the disc, keeps writes in memory and records them."""

    writes: list[tuple[int, int]] = []

    def __init__(self, path, writable=False):
        self._inner = OuterImage(path)
        self._overlay: dict[int, bytes] = {}

    def __enter__(self):
        self._arch = self._inner.__enter__()
        self.entries = self._arch.entries
        return self

    def __exit__(self, *exc):
        return self._inner.__exit__(*exc)

    def read(self, at, size):
        data = bytearray(self._arch.read(at, size))
        for start, chunk in self._overlay.items():
            lo, hi = max(at, start), min(at + size, start + len(chunk))
            if lo < hi:
                data[lo - at:hi - at] = chunk[lo - start:hi - start]
        return bytes(data)

    def write(self, at, data):
        self._overlay[at] = bytes(data)
        type(self).writes.append((at, len(data)))
        return len(data)


class FalconsRavensVikingsTests(unittest.TestCase):
    def test_the_vikings_nordic_digits_are_gone(self):
        # Noah 12/5: "old vikings digits are fine, dont update" (I35d reverted)
        self.assertFalse(hasattr(uf, "render_vikings_digit"))
        source = Path(uf.__file__).read_text(encoding="utf-8")
        self.assertNotIn('"15H0"', source)
        self.assertNotIn('"15A0"', source)

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_the_step_writes_no_vikings_texture_on_the_preview(self):
        import tools.nfl2k5_playbook_position_recode as recode
        from unittest import mock

        _RecordingImage.writes = []
        with mock.patch.object(recode, "OuterImage", _RecordingImage):
            result = uf.apply_to_image(PREVIEW_ISO)
        labels = result["slots"]
        self.assertTrue(any(label.startswith("01H0:") for label in labels), labels[:5])
        self.assertTrue(any(label.startswith("02H0:") for label in labels), labels[:5])
        self.assertFalse([label for label in labels if label.startswith(("15H0", "15A0"))])
        with OuterImage(PREVIEW_ISO) as arch:
            entries = {e.name_id: e for e in arch.entries}
            for sel in ("15H0", "15A0"):
                e = entries[hs.name_id(f"{sel}.IFF")]
                hit = [w for w in _RecordingImage.writes
                       if w[0] < e.virtual_offset + e.size and w[0] + w[1] > e.virtual_offset]
                self.assertEqual(hit, [], f"{sel} was written")

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_falcons_swoosh_ravens_digits_on_preview(self):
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
