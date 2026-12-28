"""Fail-first tests for I29 (Washington non-style-0 logo icons, gated on keep_washington_redskins)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import numpy as np

from mod_editor.core import nfl2k5_historic_styles as hs
from mod_editor.core import nfl2k5_jaguars_logo_2026 as jax
from mod_editor.core import nfl2k5_washington_alt_logos as wal
from tools.nfl2k5_playbook_position_recode import OuterImage

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import nfl_txtr as tx  # noqa: E402

PREVIEW_ISO = Path(
    os.environ.get(
        "NFL2K5_PREVIEW_XISO",
        "/media/user/12TB HDD1/2K5-staging/b81-preview/SOFTDRINK 2K28 beta 81 PREVIEW 9ae8a19c9 (2026-12-02).xiso.iso",
    )
)


class WashingtonAltLogosTests(unittest.TestCase):
    def test_keep_washington_flag_short_circuits_cleanly(self):
        rec = wal.apply_to_image(Path("/nonexistent-disc.iso"), keep_washington=True)
        self.assertEqual(rec["state"], "skipped_keep_washington")
        self.assertEqual(rec["written"], 0)

    def test_historic_style_10_never_in_alt_styles(self):
        # 2 to 8 belong to the classic Redskins and keep the old logo; the Commanders are offered 0, 1 and 9.
        self.assertEqual(wal.ALT_STYLES, (1, 9))
        self.assertEqual(wal.OLD_STYLES, (2, 3, 4, 5, 6, 7, 8))
        self.assertNotIn(wal.HISTORIC_STYLE, (*wal.ALT_STYLES, *wal.OLD_STYLES))

    @unittest.skipUnless(PREVIEW_ISO.is_file(), "needs preview XISO")
    def test_preview_washington_slots_fail_first_then_commanders_preserving_style_10(self):
        with OuterImage(PREVIEW_ISO) as arch:
            for agg, pat in wal.MENU_FAMILIES:
                _, span0 = jax._locate_agg(arch, agg, pat % 0)
                _, span10 = jax._locate_agg(arch, agg, pat % 10)
                rgba0 = wal._slot_rgba(span0)
                rgba10 = wal._slot_rgba(span10)
                # Style 0 is Commanders; style 10 is historic Redskins -> must differ
                self.assertFalse(wal._rgba_equal(rgba0, rgba10), f"{agg}/{pat}: style 0 and 10 should differ")

                for s in (1, 5, 9):
                    member = pat % s
                    _, before = jax._locate_agg(arch, agg, member)
                    # Fail-first: non-style-0 slots on preview still hold retail Redskins, not Commanders
                    self.assertFalse(wal._rgba_equal(wal._slot_rgba(before), rgba0),
                                     f"{agg}/{member} should start retail Redskins")
                    after = wal._copy_slot_pixels(span0, before)
                    self.assertEqual(len(after), len(before))
                    # Header / TXTR name stays target slot's own name!
                    self.assertEqual(hs.slot_name(after), member)
                    # Pixels now match style-0 Commanders!
                    self.assertTrue(wal._rgba_equal(wal._slot_rgba(after), rgba0))
                    # Idempotent
                    self.assertEqual(wal._copy_slot_pixels(span0, after), after)

            # 29H9 / 29A9 ch49/50/52 fail-first then refit cleanly
            entries = {e.name_id: e for e in arch.entries}
            for side in ("H", "A"):
                es = entries[hs.name_id(f"29{side}0.IFF")]
                ed = entries[hs.name_id(f"29{side}9.IFF")]
                raw_s = arch.read(es.virtual_offset, es.size)
                raw_d = arch.read(ed.virtual_offset, ed.size)
                cs = tx.parse_chunks(raw_s, allow_trailing=True)
                cd = tx.parse_chunks(raw_d, allow_trailing=True)
                for ci in wal.KIT_CHUNKS:
                    sp_s = raw_s[cs[ci].offset:cs[ci].end_offset]
                    sp_d = raw_d[cd[ci].offset:cd[ci].end_offset]
                    c_s = tx.parse_chunks(sp_s)[0]
                    c_d = tx.parse_chunks(sp_d)[0]
                    dec_s, _ = tx.decode_chunk(sp_s, c_s)
                    dec_d, _ = tx.decode_chunk(sp_d, c_d)
                    t_s = tx.parse_texture(dec_s, c_s)
                    t_d = tx.parse_texture(dec_d, c_d)
                    rgba_s = np.frombuffer(tx.texture_to_rgba(dec_s, c_s, t_s), np.uint8).reshape(t_s.height, t_s.width, 4)
                    rgba_d = np.frombuffer(tx.texture_to_rgba(dec_d, c_d, t_d), np.uint8).reshape(t_d.height, t_d.width, 4)
                    self.assertFalse(wal._rgba_equal(rgba_s, rgba_d), f"29{side}9 ch{ci} should start retail Redskins")
                    after = jax.update_compressed_txtr(sp_d, rgba_s)
                    self.assertEqual(len(after), len(sp_d))
                    c_a = tx.parse_chunks(after)[0]
                    dec_a, _ = tx.decode_chunk(after, c_a)
                    t_a = tx.parse_texture(dec_a, c_a)
                    rgba_a = np.frombuffer(tx.texture_to_rgba(dec_a, c_a, t_a), np.uint8).reshape(t_a.height, t_a.width, 4)
                    self.assertTrue(wal._rgba_equal(rgba_s, rgba_a))


if __name__ == "__main__":
    unittest.main()
