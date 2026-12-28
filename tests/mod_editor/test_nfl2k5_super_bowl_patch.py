"""The Super Bowl logo on the jerseys: shapes, pictures and code. Nothing here is an in-game result.

NFL2K5_RETAIL_XISO (read only) is needed for the tests with player models and code."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import struct
import unittest
from functools import lru_cache
from pathlib import Path

from mod_editor.core import nfl2k5_captain_patch as captain
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_player_parts as parts
from mod_editor.core import nfl2k5_super_bowl_patch as sb

ROOT = Path(__file__).resolve().parents[2]
DISC = Path(os.environ.get("NFL2K5_RETAIL_XISO", ""))
HAVE_UC = importlib.util.find_spec("unicorn") is not None

#: our own designs, approved 12/22, until the NFL shows the real logos
APPROVED = {
    "LXII": "d2f3f79e0a4a8472bdb65839fe01845e30b32603f06822f7de3e46c6f6e2d08e",
    "LXIII": "e7bea67aa9ae5bbcf5c68cf08bae0501b3348800753469431705b18ade096d64",
    "LXIV": "340bb00f6ce609ef2a1cf73b425441aa7cf06c11ec418e6562c805c17e0b5830",
    "LXV": "7ce389df00a27a0bfaef27a6b347526fd727c0bf12f362a69ca717dfcdd709e6",
    "LXVI": "bf9ec2ff2e394e198a50c57bf0bc4fd62ae8633911e5af5bcc56e2d9fe41cf78",
    "LXVII": "e30a42754d31ef5b10bbe5700e57bd3604196165c2e865f679e9f6e96034c4ba",
    "LXVIII": "2aa05c62cf05f8708148c91ed470614e80432c84639eb42074d9a643f07bc3c7",
    "LXIX": "796a2754a8954db5f27598c2f79462c1111aca92b749401d2b77d8c68362a5ef",
    "LXX": "e7612b108f7035614cddc276e6ee9eef396aa8d8c12e777d6b2b31b96a62bf5a",
}


@lru_cache(maxsize=1)
def disc() -> tuple[bytes, bytes]:
    from mod_editor.core import mod_build
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(DISC, writable=False) as image:
        entry = image.entries[hair.OUTER]
        return image.read(entry.virtual_offset, entry.size), mod_build._xbe_bytes(DISC)


@lru_cache(maxsize=1)
def patched() -> bytes:
    return sb.install_code(disc()[1])[0]


class DataTests(unittest.TestCase):
    def test_numerals(self):
        for value, text in ((25, "XXV"), (49, "XLIX"), (58, "LVIII"), (61, "LXI"), (64, "LXIV"), (90, "XC"), (99, "XCIX")):
            self.assertEqual((sb.numerals(value), sb.number(text)), (text, value))
        self.assertRaises(sb.SuperBowlPatchError, sb.number, "LXIIII")

    def test_every_played_super_bowl_and_lxi_has_its_real_logo(self):
        rows = json.loads(sb.LOGOS_PATH.read_text())["logos"]
        for name, row in rows.items():
            self.assertRegex(row["source_sha256"], "^[0-9a-f]{64}$")
            if sb.number(name) <= 61:
                self.assertEqual(row["kind"], "real", name)
                self.assertIn(f"Super_Bowl_{name}", row["source"])

    def test_the_first_franchise_super_bowl_and_every_moment_have_a_picture(self):
        have = set(sb.logos())
        self.assertIn(sb.FIRST_SEASON, have, "Super Bowl LXI has no picture: this Studio must not be released")
        self.assertEqual({v & 0x3F for v in sb.MOMENTS.values()}, {n for n in have if n < sb.FIRST_SEASON})

    def test_every_season_from_lxi_to_the_mark_without_numerals_has_a_picture(self):
        self.assertEqual([n for n in sb.wanted() if n >= sb.FIRST_SEASON], list(range(sb.FIRST_SEASON, sb.NO_NUMERALS + 1)))

    def test_the_release_check_takes_the_data_files(self):
        spec = importlib.util.spec_from_file_location("release_check", ROOT / "packaging/check_2k5_mod_studio_release.py")
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        for path in (sb.GEOMETRY_PATH, sb.LOGOS_PATH):
            size = path.stat().st_size
            check._hash_and_validate_text(path, path.name, size, size)
        document = json.loads((ROOT / check.MODERN_ART_PNG_CATALOG).read_text())["documents"]
        pictures = json.loads((ROOT / check.SCOREBUG_TEMPLATE_PNG_CATALOG).read_text())["files"]
        for path, pinned in ((sb.GEOMETRY_PATH, document), (sb.LOGOS_PATH, document), (captain.GEOMETRY_PATH, document),
                             (sb.LOGOS_PICTURE, pictures)):
            row = pinned[path.relative_to(ROOT).as_posix()]
            self.assertEqual(row if isinstance(row, str) else row["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_the_side_of_every_moment_is_the_side_on_the_photos(self):
        right = {(v & 0x3F, side) for v in sb.MOMENTS.values() for side, bit in (("home", 0x80), ("away", 0x40)) if v & bit}
        # Steelers XLIII, Patriots XLVI, Ravens XLVII, Rams LVI; the Chiefs' side comes from their crest
        self.assertEqual({n for n, _side in right}, {43, 46, 47, 56})

    def test_the_seasons_after_lxi_have_the_approved_own_designs(self):
        rows = json.loads(sb.LOGOS_PATH.read_text())["logos"]
        own = {name: row["source_sha256"] for name, row in rows.items() if row["kind"] != "real"}
        self.assertEqual(own, APPROVED)

    def test_the_moments_are_the_super_bowls_whose_players_wore_the_patch(self):
        rows = {r["row"] - 1: sb.number(r["event"]) for r in
                json.loads((ROOT / "data/nfl2k5_super_bowl_fields/manifest.json").read_text())["rows"]}
        # XXV was the first; none again until XXXII, every one since (ESPN's Uni Watch, linked in the module)
        worn = {row: n for row, n in rows.items() if n == 25 or n >= 32}
        self.assertEqual({row: v & 0x3F for row, v in sb.MOMENTS.items()}, worn)

    def test_pictures_read_back_with_a_clear_edge_in_every_size(self):
        tx = hair._tool("nfl_txtr")
        for number, span in zip(sb.wanted(), sb.resources(), strict=True):
            chunk = tx.parse_chunks(span)[0]
            decoded, _ = tx.decode_chunk(span, chunk)
            info = tx.parse_texture(decoded, chunk)
            self.assertEqual((info.name, info.width, info.height, info.mip_levels), (f"sb_{number}", 128, 128, 4))
            alpha = tx.texture_to_rgba(decoded, chunk, info)[3::4]
            self.assertFalse(any(alpha[:128]) or any(alpha[-128:]) or any(alpha[::128]) or any(alpha[127::128]))
            self.assertGreater(sum(a == 255 for a in alpha), 1500)
        for _colours, pixels in sb.logos().values():
            for side, level in zip(sb.SIZES[:3], pixels):
                self.assertFalse(any(level[:side]) or any(level[-side:]))


@unittest.skipUnless(DISC.is_file(), "NFL2K5_RETAIL_XISO required")
class DiscTests(unittest.TestCase):
    def scenes(self):
        for key in sb.KEYS:
            yield key, captain.grow_scene(key, parts.scene(disc()[0], key))[0]

    def test_shapes_go_on_and_come_off_and_move_with_the_body(self):
        for key, base in self.scenes():
            grown, receipt = parts.add_pieces(key, base, sb.pieces()[key])
            self.assertEqual(parts.strip_pieces(key, grown), base)
            before = {s.name: s for s in captain.shape_lists(key, base)}
            for shape in captain.shape_lists(key, grown):
                old = before[shape.name]
                own = 4 if shape.name in sb.pieces()[key][0].shape else 0
                self.assertEqual(shape.runs, old.runs + own)
                self.assertEqual(grown[shape.start:shape.start + old.end - old.start], base[old.start:old.end])
                if own:
                    self.assertEqual(shape.last[1:], (25, receipt["added_vertices"] + hair.layout(key, base).vertex_count - 25))

    def test_the_logo_stays_above_the_number_and_beside_the_other_marks(self):
        from tools.nfl2k5_hair_styles_generate import Scene
        for key, base in self.scenes():
            scene = Scene(key, parts.add_pieces(key, base, sb.pieces()[key])[0])
            box = lambda name: [(q[:, :2].min(0), q[:, :2].max(0)) for q in  # noqa: E731
                                [scene.pos[sorted({int(v) for t in scene.tris({name}) for v in t})]]][0]
            top = max(box(n)[1][1] for n in ("NUMBER_L", "NUMBER_M", "NUMBER_R"))
            for name in (sb.LOGO_LEFT, sb.LOGO_RIGHT):
                low, high = box(name)
                self.assertGreater(low[1], top + 1.0)
                self.assertGreater(min(abs(low[0]), abs(high[0])), 8.0)      # the shield, the collar and the club word
            for a, b in ((sb.LOGO_LEFT, captain.MATERIAL_NAME), (sb.LOGO_RIGHT, sb.C_LEFT), (sb.LOGO_RIGHT, sb.C_RIGHT)):
                (al, ah), (bl, bh) = box(a), box(b)
                self.assertTrue((ah < bl).any() or (bh < al).any(), f"{key}: {a} and {b} overlap")

    def test_install_is_exact_and_repeatable(self):
        self.assertEqual(sb.code_status(disc()[1]), "retail")
        self.assertEqual(sb.code_status(patched()), "applied")
        self.assertEqual(sb.install_code(patched())[0], patched())

    def test_the_captain_patch_still_reads_as_applied_before_and_after(self):
        with_c = captain.apply_xbe(disc()[1])[0]
        both = sb.install_code(with_c)[0]
        self.assertEqual((captain.status(both), sb.code_status(both)), ("applied", "applied"))
        self.assertEqual(captain.apply_xbe(both)[0], both)
        broken = bytearray(both)
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        broken[XbeImage(both).offset(sb.HOOK_VA, 1)] ^= 1
        self.assertEqual(captain.status(bytes(broken)), "foreign")

    @staticmethod
    def offset(va: int) -> int:
        from mod_editor.core.nfl2k5_cave_oracle import XbeImage
        return XbeImage(patched()).offset(va, 4)

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_only_a_super_bowl_shows_the_patch_and_the_c_makes_room(self):
        from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc
        from unicorn import x86_const as r
        from tests.mod_editor.test_b81_stream_art_w2_captains import _map_xbe
        REC, INST, MATS, STRS, STACK, C_PICTURE = 0x03000000, 0x03100000, 0x03200000, 0x03300000, 0x03400000, 0x7777
        names = ["UNIF_jersey", captain.MATERIAL_NAME, *sb.PIECES]
        asked: list[str] = []
        on_the_disc = {sb.TEXTURE % n for n in sb.wanted()}

        def run(*, mode=6, stage=9, week=0x14, season=0, moment=0, situation=0, side=0, kit="18h0", cap=True, have=True,
                scene=names, year=2026):
            uc = Uc(UC_ARCH_X86, UC_MODE_32)
            _map_xbe(uc, patched())
            for at in (REC, INST, MATS, STRS):
                uc.mem_map(at, 0x10000)
            uc.mem_map(STACK - 0x20000, 0x30000)
            for i, name in enumerate(scene):
                uc.mem_write(STRS + 0x100 * i, (name + "\0").encode("utf-16le"))
                shown = name == captain.MATERIAL_NAME and cap
                uc.mem_write(MATS + 0x80 * i, struct.pack("<3I", STRS + 0x100 * i, 0, 0xFFFF0000 | (not shown)))
                uc.mem_write(MATS + 0x80 * i + 0x30, struct.pack("<I", C_PICTURE if shown else 0))
            uc.mem_write(INST + 0x1C, struct.pack("<2I", len(scene), MATS))
            for va, value in ((sb.MODE, mode), (0xE576A4, stage), (0xE576B4, week), (sb.SEASON, season),
                              (sb.MOMENT, moment), (sb.SITUATION, situation)):
                uc.mem_write(va, struct.pack("<I", value))
            uc.mem_write(sb.YEAR_VA, struct.pack("<I", year))                    # the calendar writes it here
            for s in (0, 1):
                uc.mem_write(sb.KIT_NAME + 0x20 * s, ((kit if s == side else "18a0") + ".iff\0").encode("utf-16le"))
            ebp, esp = STACK + 0x800, STACK
            uc.mem_write(ebp - 0x14, struct.pack("<I", side))
            uc.mem_write(ebp + 8, struct.pack("<I", 1))
            uc.mem_write(ebp + 0x10, struct.pack("<I", 0))
            asked.clear()

            def step(u, at, _size, _data):
                if at == sb.FIND_RESOURCE:
                    sp = u.reg_read(r.UC_X86_REG_ESP)
                    back, text = struct.unpack("<2I", u.mem_read(sp, 8))
                    self.assertEqual((u.reg_read(r.UC_X86_REG_EDX), u.reg_read(r.UC_X86_REG_ECX)), (sb.TXTR, 0))
                    asked.append(bytes(u.mem_read(text, 32)).decode("utf-16le").split("\0")[0])
                    for reg in (r.UC_X86_REG_ECX, r.UC_X86_REG_EDX):
                        u.reg_write(reg, 0xDEAD)
                    u.reg_write(r.UC_X86_REG_EAX, 0x5000 if have and asked[-1] in on_the_disc else 0)
                    u.reg_write(r.UC_X86_REG_ESP, sp + 8)
                    u.reg_write(r.UC_X86_REG_EIP, back)
            uc.hook_add(UC_HOOK_CODE, step)
            regs = {r.UC_X86_REG_EAX: 11, r.UC_X86_REG_EBX: REC, r.UC_X86_REG_ECX: 22, r.UC_X86_REG_ESI: side,
                    r.UC_X86_REG_EDI: INST, r.UC_X86_REG_EBP: ebp, r.UC_X86_REG_ESP: esp}
            for reg, value in regs.items():
                uc.reg_write(reg, value)
            uc.emu_start(sb.HOOK_VA, sb.RESUME_VA, count=200_000)
            for reg, value in regs.items():
                self.assertEqual(uc.reg_read(reg), value - 8 if reg == r.UC_X86_REG_ESP else value)
            self.assertEqual(uc.reg_read(r.UC_X86_REG_EDX), 1)
            self.assertEqual(struct.unpack("<2I", uc.mem_read(esp - 8, 8)), (22, side))    # the pushes it stands in for
            out = {}
            for i, name in enumerate(scene):
                _n, _x, flags = struct.unpack("<3I", uc.mem_read(MATS + 0x80 * i, 12))
                if not flags & 1:
                    out[name] = struct.unpack("<I", uc.mem_read(MATS + 0x80 * i + 0x30, 4))[0]
            out.pop("UNIF_jersey", None)
            return out

        logo, c = 0x5000, C_PICTURE
        self.assertEqual(run(), {sb.LOGO_LEFT: logo, captain.MATERIAL_NAME: c})
        self.assertEqual(asked, ["sb_61"])
        self.assertEqual(run(season=3, cap=False), {sb.LOGO_LEFT: logo})
        self.assertEqual(asked, ["sb_64"])
        for (club, style), flags in sb.CRESTS.items():                    # home and road
            for side, letter in enumerate("ha"):
                place = sb.C_LEFT if flags & sb.C_ABOVE else sb.C_RIGHT
                kit = f"{club:02d}{letter}{style}"
                self.assertEqual(run(side=side, kit=kit), {sb.LOGO_RIGHT: logo, place: c}, kit)
                self.assertEqual(run(side=side, kit=kit, cap=False), {sb.LOGO_RIGHT: logo}, kit)
        self.assertEqual(run(kit="13h12"), {sb.LOGO_LEFT: logo, captain.MATERIAL_NAME: c})
        plain = {captain.MATERIAL_NAME: c}
        for other in (dict(mode=4), dict(mode=1), dict(mode=0), dict(mode=3), dict(week=0x13), dict(stage=8), dict(have=False),
                      dict(season=64), dict(season=0xFFFFFFFF), dict(mode=8, moment=0), dict(mode=8, moment=51),
                      dict(mode=8, moment=49, situation=1)):
            self.assertEqual(run(**other), plain, other)
        for season in (10, 11, 63):                                       # LXXI and later: the mark without numerals
            self.assertEqual(run(season=season, cap=False), {sb.LOGO_LEFT: logo})
            self.assertEqual(asked, ["sb_71"])
        # the original calendar: 2004 ends with XXXIX, which has no picture here; 2007 with XLII; 2026 with LXI
        self.assertEqual(struct.unpack("<I", patched()[self.offset(sb.YEAR_VA):][:4]), (2004,))
        for season, name, shown in ((0, "sb_39", False), (3, "sb_42", True), (22, "sb_61", True), (40, "sb_71", True)):
            self.assertEqual(run(year=2004, season=season, cap=False), {sb.LOGO_LEFT: logo} if shown else {})
            self.assertEqual(asked, [name])
        self.assertEqual(run(scene=["UNIF_jersey", captain.MATERIAL_NAME]), plain)                    # shapes not there
        for moment, value in sb.MOMENTS.items():
            for side, right in ((0, value & 0x80), (1, value & 0x40)):
                got = run(mode=8, moment=moment, side=side, cap=False)
                self.assertEqual(got, {sb.LOGO_RIGHT if right else sb.LOGO_LEFT: logo}, moment)
                self.assertEqual(asked, [f"sb_{value & 0x3F}"])


if __name__ == "__main__":
    unittest.main()
