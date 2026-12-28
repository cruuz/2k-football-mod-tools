"""Tests for I34 (modern playoff field logos across all 32 venues) and W3 (table-driven alternate field art
per selected home uniform).
"""
from __future__ import annotations

import os
import struct
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import nfl2k5_alt_fields as af
from mod_editor.core import nfl2k5_historic_styles as hs
from mod_editor.core import nfl2k5_modern_metlife as mm
from mod_editor.core import nfl2k5_playoff_field_art as pfa
from mod_editor.core import nfl2k5_team_logo_swap as tls
from mod_editor.core import nfl2k5_xbe_space as space
from tests.mod_editor.test_nfl2k5_owner_pairwise_composition import retail_xbe

try:
    import unicorn as uc
    from unicorn import x86_const as x86
except ImportError:  # pragma: no cover
    uc = x86 = None


def _retail_xiso() -> Path | None:
    p = os.environ.get("NFL2K5_RETAIL_XISO")
    if p and Path(p).is_file():
        return Path(p)
    return None


class PlayoffFieldArtTests(unittest.TestCase):
    def test_authored_art_assets_exist_and_modern(self):
        self.assertEqual(len(pfa.VENUES), 32)
        for mat in pfa.MATERIALS:
            arr = pfa.art_rgba(mat)
            self.assertEqual(arr.shape, (128, 128, 4))
            self.assertGreater(int((arr[..., 3] > 200).sum()), 2000)
        # the league's silver playoff logo with its navy shield, not the 2004 maroon strip
        maroon, navy = self._maroon_and_navy(pfa.art_rgba("playoff_logo"))
        self.assertLess(maroon, 0.02)
        self.assertGreater(navy, 0.06)

    @staticmethod
    def _maroon_and_navy(art):
        paint = art[art[..., 3] > 200][:, :3].astype(np.float64)
        red, blue = paint[:, 0], paint[:, 2]
        return float(((red > blue + 30) & (red < 175)).mean()), float((blue > red + 30).mean())

    def test_apply_bundle_updates_retail_field_in_place(self):
        iso = _retail_xiso()
        if iso is None:
            self.skipTest("NFL2K5_RETAIL_XISO not set")
        with hs.Source(iso) as src:
            for vname in ("s06dd.iff", "s19dd.iff"):
                raw = src.get(vname)
                # Fail-first check: retail bundle starts as 'retail' (2004 maroon playoff logo)
                self.assertEqual(pfa.bundle_status(raw), "retail")
                field, pixels = mm._scene(raw, mm.bundle_scenes(raw)["field"])
                old, _ = mm.read_p8(pixels, int(field["system_bytes"]), mm.texture_rows(field)["playoff_logo"])
                self.assertGreater(self._maroon_and_navy(old)[0], 0.3)
                after, rec = pfa.apply_bundle(raw)
                self.assertEqual(len(after), len(raw))
                self.assertEqual(set(rec["materials"]), set(pfa.MATERIALS))
                self.assertEqual(pfa.bundle_status(after), "applied")
                # Replay is idempotent on status
                after2, _ = pfa.apply_bundle(after)
                self.assertEqual(pfa.bundle_status(after2), "applied")


class AltFieldXbeAndKitTests(unittest.TestCase):
    def test_rules_schema_and_jets_whiteout_entry(self):
        items = af.rules()
        self.assertGreaterEqual(len(items), 1)
        nyj = next(r for r in items if r["id"] == "nyj_whiteout")
        self.assertEqual((nyj["venue"], nyj["team"], nyj["slot"]), ("s19", "19", 7))
        self.assertIn("19H7", nyj["kits"])
        self.assertIn("alt_center_logo", nyj["textures"])
        img_path = af.DATA_DIR / nyj["textures"]["alt_center_logo"]
        self.assertTrue(img_path.is_file())
        rgba = np.asarray(Image.open(img_path).convert("RGBA"), dtype=np.float64)
        self.assertEqual(rgba.shape, (256, 256, 4))
        # Whiteout midfield is white-dominant (R > 160)
        opaque = rgba[..., 3] > 200
        self.assertGreater(rgba[opaque, 0].mean(), 160.0)

    def test_apply_xbe_and_commutes_with_team_logo_swap(self):
        retail = retail_xbe()
        self.assertEqual(af.status(retail), "retail")
        after, rec = af.apply_xbe(retail)
        self.assertEqual(af.status(after), "applied")
        self.assertEqual(rec["va"], hex(af.PAGE_VA))
        # Replay is a no-op
        after2, rec2 = af.apply_xbe(after)
        self.assertEqual(after2, after)
        self.assertEqual(rec2["changed_bytes"], 0)
        # Commutes with nfl2k5_team_logo_swap (both orders!)
        both_a, _ = tls.apply(
            space.apply(retail, tls.REQUESTS + af.REQUESTS, scaleout=True)[0]
        )
        both_a, _ = af.apply_xbe(both_a)
        self.assertEqual(tls.status(both_a), "applied")
        self.assertEqual(af.status(both_a), "applied")
        both_b, _ = af.apply_xbe(
            space.apply(retail, tls.REQUESTS + af.REQUESTS, scaleout=True)[0]
        )
        both_b, _ = tls.apply(both_b)
        self.assertEqual(both_a, both_b)

    def test_seattle_throwback_paints_midfield_and_both_ends(self):
        rule = next(r for r in af.rules() if r["id"] == "sea_throwback")
        self.assertEqual((rule["venue"], rule["team"], rule["slot"], rule["kits"]), ("s26", "26", 1, ["26H1"]))
        self.assertEqual(set(rule["textures"]), set(af.VALID_ALT_TXTRS))
        for name, rel in rule["textures"].items():
            with Image.open(af.DATA_DIR / rel) as im:
                self.assertEqual(im.size, (256, 256) if name == "alt_center_logo" else (256, 128), name)
                if name != "alt_center_logo":            # painted from edge to edge, no grass showing through
                    self.assertEqual(im.convert("RGBA").getextrema()[3], (255, 255), name)

    def test_every_rule_names_its_own_uniform_and_whole_pictures(self):
        seen = set()
        for rule in af.rules():
            with self.subTest(rule["id"]):
                key = (rule["venue"], rule["team"], rule["slot"])
                self.assertNotIn(key, seen)                    # the first match wins, a second one would never show
                seen.add(key)
                for kit in rule["kits"]:
                    self.assertRegex(kit, rf"^{rule['team']}[HA]{rule['slot']}$")
                ends = {name for name in rule["textures"] if "endzone" in name}
                self.assertIn(len(ends), (0, 6))               # never half an end zone from the usual field
                for name, rel in rule["textures"].items():
                    with Image.open(af.DATA_DIR / rel) as im:
                        self.assertEqual(im.size, (256, 256) if name == "alt_center_logo" else (256, 128), name)
                        rgba = np.asarray(im.convert("RGBA"))
                    if "endzone" in name:                      # drawn without blending: letters on grass bring their grass
                        self.assertEqual(int(rgba[..., 3].min()), 255, name)
                    else:
                        self.assertGreater(int(rgba[..., 3].max()), 200, name)

    def test_every_rule_reads_back_from_its_uniform_package(self):
        iso = _retail_xiso()
        if iso is None:
            self.skipTest("NFL2K5_RETAIL_XISO not set")
        from tools import nfl_txtr as tx
        with hs.Source(iso) as src:
            for rule in af.rules():
                maps = {}
                for name, rel in rule["textures"].items():
                    with Image.open(af.DATA_DIR / rel) as im:
                        maps[name] = np.asarray(im.convert("RGBA"), dtype=np.uint8)
                raw = src.get(rule["kits"][0] + ".IFF")
                updated = af.apply_kit(raw, maps)
                with self.subTest(rule["id"]):
                    names = []
                    for chunk in tx.parse_chunks(updated):
                        if chunk.kind == "TXTR":
                            decoded, _ = tx.decode_chunk(updated, chunk)
                            names.append(tx.parse_texture(decoded, chunk).name)
                    self.assertEqual(sorted(n for n in names if n.startswith("alt_")), sorted(maps))
                    self.assertEqual(af.apply_kit(updated, maps), updated)
                    self.assertLess(len(updated) - len(raw), 400_000)   # seven pictures: about 350 KB

    def test_apply_kit_appends_alt_center_logo_txtr(self):
        iso = _retail_xiso()
        if iso is None:
            self.skipTest("NFL2K5_RETAIL_XISO not set")
        from tools import nfl_txtr as tx
        with hs.Source(iso) as src:
            raw = src.get("19H7.IFF")
        rgba = np.asarray(Image.open(af.DATA_DIR / "art/s19_19h7_center_logo.png").convert("RGBA"), dtype=np.uint8)
        updated = af.apply_kit(raw, {"alt_center_logo": rgba})
        self.assertGreater(len(updated), len(raw))
        found = []
        for ch in tx.parse_chunks(updated):
            if ch.kind == "TXTR":
                dec, _ = tx.decode_chunk(updated, ch)
                t = tx.parse_texture(dec, ch)
                if t.name == "alt_center_logo":
                    found.append((t.width, t.height, t.format_name, t.mip_levels))
        self.assertEqual(found, [(256, 256, "P8", 6)])
        # Re-applying replaces without duplicating
        updated2 = af.apply_kit(updated, {"alt_center_logo": rgba})
        self.assertEqual(len(updated2), len(updated))


@unittest.skipIf(uc is None, "unicorn is not installed")
class AltFieldUnicornTests(unittest.TestCase):
    def _run_cave(
        self,
        *,
        mode: int,
        stadium_name: str,
        home_unif: str,
        home_slot: int,
        loaded_txtrs: dict[str, int],
        rule_list: list[dict] | None = None,
        stack_va: int = 0x108000,
    ) -> dict[str, int]:
        """Run the assembled W3 cave in Unicorn with mock retail 0x30C40 and 0x449E0 stubs."""
        code = af.code_for(af.PAGE_VA, rule_list)
        m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
        m.mem_map(stack_va & ~0xFFFF, 0x20000)
        m.mem_map(af.PAGE_VA, 0x2000)
        m.mem_map(0x9C000, 0x1000)
        m.mem_map(0x30000, 0x2000)
        m.mem_map(0x44000, 0x2000)
        m.mem_map(0xA87000, 0x2000)
        m.mem_map(0xB30000, 0x2000)
        m.mem_map(0xE5F000, 0x2000)
        m.mem_map(0xE66000, 0x2000)
        m.mem_map(0x2000000, 0x10000)  # mock SCNE + materials

        m.mem_write(af.PAGE_VA, code)
        m.mem_write(af.RESUME_VA, b"\xf4")  # hlt at resume

        # Write retail field material name strings at their exact VAs
        mat_names = [
            ("center_logo", 0xE66350),
            ("endzone_N_L", 0xE66368),
            ("endzone_N_M", 0xE663A8),
            ("endzone_N_R", 0xE663EC),
            ("endzone_S_L", 0xE6642C),
            ("endzone_S_M", 0xE6646C),
            ("endzone_S_R", 0xE664B0),
        ]
        for s, va in mat_names:
            m.mem_write(va, (s + "\0").encode("utf-16le"))

        # Build mock field SCNE at 0x2000000 with 7 materials at 0x2001000 (stride 0x80)
        scne_va = 0x2000000
        mats_va = 0x2001000
        m.mem_write(af.FIELD_SCNE_VA, struct.pack("<I", scne_va))
        m.mem_write(scne_va + 0x1C, struct.pack("<II", len(mat_names), mats_va))
        for i, (_s, name_va) in enumerate(mat_names):
            mat_va = mats_va + i * 0x80
            m.mem_write(mat_va, struct.pack("<I", name_va))
            m.mem_write(mat_va + 0x30, struct.pack("<I", 0x11110000 + i))  # initial texture ptr

        # Write globals
        m.mem_write(af.GAME_MODE_VA, struct.pack("<I", mode))
        m.mem_write(af.HOME_SLOT_VA, struct.pack("<I", home_slot))
        m.mem_write(af.STADIUM_NAME_VA, (stadium_name + "\0").encode("utf-16le"))
        m.mem_write(af.HOME_UNIF_NAME_VA, (home_unif + "\0").encode("utf-16le"))

        # Hook 0x30C40 (wcseq) and 0x449E0 (find_res) via Unicorn code hook!
        m.mem_write(af.FN_WCSEQ_VA, b"\xc3")       # ret
        m.mem_write(af.FN_FIND_RES_VA, b"\xc2\x04\x00")  # ret 4

        def read_wstr(addr: int) -> str:
            raw = bytes(m.mem_read(addr, 128))
            chars = []
            for j in range(0, len(raw), 2):
                ch = struct.unpack_from("<H", raw, j)[0]
                if ch == 0:
                    break
                chars.append(chr(ch))
            return "".join(chars)

        def on_code(_uc, address, _size, _user):
            if address == af.FN_WCSEQ_VA:
                s1 = read_wstr(m.reg_read(x86.UC_X86_REG_ECX))
                s2 = read_wstr(m.reg_read(x86.UC_X86_REG_EDX))
                m.reg_write(x86.UC_X86_REG_EAX, 1 if s1 == s2 else 0)
            elif address == af.FN_FIND_RES_VA:
                esp = m.reg_read(x86.UC_X86_REG_ESP)
                name_ptr = struct.unpack("<I", bytes(m.mem_read(esp + 4, 4)))[0]
                fourcc = m.reg_read(x86.UC_X86_REG_EDX)
                name = read_wstr(name_ptr)
                val = loaded_txtrs.get(name, 0) if fourcc == 0x52545854 else 0
                m.reg_write(x86.UC_X86_REG_EAX, val)

        m.hook_add(uc.UC_HOOK_CODE, on_code, begin=af.FN_WCSEQ_VA, end=af.FN_WCSEQ_VA)
        m.hook_add(uc.UC_HOOK_CODE, on_code, begin=af.FN_FIND_RES_VA, end=af.FN_FIND_RES_VA)

        m.reg_write(x86.UC_X86_REG_ESP, stack_va)
        m.emu_start(af.PAGE_VA, af.RESUME_VA, count=500_000)
        self.assertEqual(m.reg_read(x86.UC_X86_REG_EIP), af.RESUME_VA)
        self.assertEqual(m.reg_read(x86.UC_X86_REG_EBX), scne_va)
        self.assertEqual(m.reg_read(x86.UC_X86_REG_ESP), stack_va)

        out = {}
        for i, (s, _va) in enumerate(mat_names):
            out[s] = struct.unpack("<I", bytes(m.mem_read(mats_va + i * 0x80 + 0x30, 4)))[0]
        return out

    def test_jets_whiteout_swaps_at_metlife_only(self):
        # Match: Jets at MetLife in slot 7 (White Out) with high console stack 0xD0018000!
        got = self._run_cave(
            mode=4, stadium_name="s19dd.iff", home_unif="19h7.iff", home_slot=7,
            loaded_txtrs={"alt_center_logo": 0xCAFE0001},
            stack_va=0xD0018000,
        )
        self.assertEqual(got["center_logo"], 0xCAFE0001)
        self.assertEqual(got["endzone_N_L"], 0x11110001)  # untouched when not provided

        # Standard green uniform (slot 0): MUST NOT swap
        got0 = self._run_cave(
            mode=4, stadium_name="s19dd.iff", home_unif="19h0.iff", home_slot=0,
            loaded_txtrs={"alt_center_logo": 0xCAFE0001},
        )
        self.assertEqual(got0["center_logo"], 0x11110000)

        # Wrong stadium (e.g. Cowboys s07): MUST NOT swap
        got_away = self._run_cave(
            mode=4, stadium_name="s07dd.iff", home_unif="19h7.iff", home_slot=7,
            loaded_txtrs={"alt_center_logo": 0xCAFE0001},
        )
        self.assertEqual(got_away["center_logo"], 0x11110000)

        # Wrong team at MetLife (Giants s18): MUST NOT swap
        got_nyg = self._run_cave(
            mode=4, stadium_name="s18dd.iff", home_unif="18h7.iff", home_slot=7,
            loaded_txtrs={"alt_center_logo": 0xCAFE0001},
        )
        self.assertEqual(got_nyg["center_logo"], 0x11110000)

        # Anniversary mode (8) and Practice mode (1): MUST NOT swap
        for m_val in (1, 8):
            got_m = self._run_cave(
                mode=m_val, stadium_name="s19dd.iff", home_unif="19h7.iff", home_slot=7,
                loaded_txtrs={"alt_center_logo": 0xCAFE0001},
            )
            self.assertEqual(got_m["center_logo"], 0x11110000)

    def test_table_driven_second_club_rule(self):
        """Adding any club/uniform to the rule table drives alternate midfield + endzones with zero code edits."""
        custom_rules = af.rules() + [{
            "id": "cin_white_bengal",
            "venue": "s06",
            "team": "06",
            "slot": 6,
            "kits": ["06H6"],
            "textures": {"alt_center_logo": "art/s19_19h7_center_logo.png"},
        }]
        got = self._run_cave(
            mode=5, stadium_name="S06ND.IFF", home_unif="06H6.IFF", home_slot=6,
            loaded_txtrs={"alt_center_logo": 0xBEEF0001, "alt_endzone_N_L": 0xBEEF0002},
            rule_list=custom_rules,
        )
        self.assertEqual(got["center_logo"], 0xBEEF0001)
        self.assertEqual(got["endzone_N_L"], 0xBEEF0002)
        self.assertEqual(got["endzone_S_R"], 0x11110006)


if __name__ == "__main__":
    unittest.main()
