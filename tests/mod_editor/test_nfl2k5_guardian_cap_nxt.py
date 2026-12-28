"""Guardian Cap NXT 2.0: meshes, texture, code. Nothing here is an in-game result.

NFL2K5_B81_CANDIDATE_DISC (a beta 81 standard build, read only) is needed for all but the data tests."""
from __future__ import annotations

import importlib.util
import os
import struct
import unittest
from functools import lru_cache
from pathlib import Path

from mod_editor.core import nfl2k5_guardian_cap_nxt as cap
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_player_parts as parts

DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", ""))
HAVE_UC = importlib.util.find_spec("unicorn") is not None


@lru_cache(maxsize=1)
def disc() -> tuple[bytes, bytes]:
    from mod_editor.core import mod_build
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(DISC, writable=False) as image:
        entry = image.entries[hair.OUTER]
        return image.read(entry.virtual_offset, entry.size), mod_build._xbe_bytes(DISC)


@lru_cache(maxsize=2)
def patched(practice: bool = True) -> bytes:
    return cap.apply(disc()[1], everyone_practice=practice)[0]


class DataTests(unittest.TestCase):
    def test_texture_reads_back_with_its_openings_solid(self):
        tx = hair._tool("nfl_txtr")
        span = cap.texture_span()
        chunk = tx.parse_chunks(span)[0]
        decoded, _ = tx.decode_chunk(span, chunk)
        rgba = tx.texture_to_rgba(decoded, chunk, tx.parse_texture(decoded, chunk))
        alpha = rgba[3::4]
        self.assertGreater(sum(a == 255 for a in alpha), 500)
        self.assertGreater(sum(a < 60 for a in alpha), len(alpha) // 2)

    def test_both_models_get_every_part_hidden(self):
        self.assertEqual(set(cap.pieces()), {hair.LO, cap.BODY})
        for rows in cap.pieces().values():
            self.assertEqual([p.material for p in rows], list(cap.MATERIALS))
            self.assertTrue(all(p.hidden for p in rows))

    def test_the_rams_texture_reads_back_blue_and_yellow(self):
        tx = hair._tool("nfl_txtr")
        chunk = tx.parse_chunks(cap.rams_span())[0]
        decoded, _ = tx.decode_chunk(cap.rams_span(), chunk)
        rgba = tx.texture_to_rgba(decoded, chunk, tx.parse_texture(decoded, chunk))
        colours = {tuple(rgba[i:i + 3]) for i in range(0, len(rgba), 4)}
        self.assertTrue(any(b > 120 and r < 40 for r, _g, b in colours) and any(r > 200 and b < 40 for r, _g, b in colours))

    def test_every_palette_starts_at_a_multiple_of_64(self):
        """The graphics chip drops the low six bits of a palette's address; the Rams' blue read 16 bytes of pixels as a colour."""
        tool = hair._tool("nfl_txtr")
        for span in (cap.texture_span(), cap.rams_span()):
            decoded, _ = tool.decode_chunk(span, tool.parse_chunks(span)[0])
            descriptor = 0x14 + struct.unpack_from("<i", decoded, 0x14)[0] - 1
            palette_at = struct.unpack_from("<I", decoded, descriptor + 8)[0]
            self.assertEqual((palette_at % 64, len(decoded) - 128 - palette_at), (0, 1024))

    def test_clubs_are_the_selector_codes_of_the_kits(self):
        from mod_editor.core.nfl2k5_uniform_slots import SELECTOR_CODES
        club = {int(code): name for name, code in SELECTOR_CODES.items()}
        self.assertEqual({club[code]: flags for code, flags in cap.CLUBS.items()},
                         {"colts": 1, "dolphins": 1, "steelers": 1 | cap.BROW_NUMBER,
                          "chargers": cap.SIDE_NUMBER, "rams": cap.OWN_ART,
                          "buccaneers": cap.LONG_LOGO, "falcons": cap.LONG_LOGO, "ravens": cap.LARGE_LOGO})


@unittest.skipUnless(DISC.is_file(), "NFL2K5_B81_CANDIDATE_DISC required")
class DiscTests(unittest.TestCase):
    def test_pieces_go_on_beside_hair_and_captains_and_come_off(self):
        outer = disc()[0]
        self.assertEqual(cap.resource_status(outer), "retail")
        grown, receipt = parts.compile_collection(outer, cap.pieces(), cap.resources(b""))
        self.assertEqual(cap.resource_status(grown), "applied")
        self.assertEqual(hair.collection_status(grown), "applied")
        # another owner's piece beside it does not change the reading; half a cap is refused
        shell = cap.pieces()[hair.LO][0]
        other = parts.Piece(owner="equipment", material="TEST_piece", like="SHOE_tapes", records=shell.records, strips=shell.strips)
        both = {hair.LO: [other, *cap.pieces()[hair.LO]], cap.BODY: cap.pieces()[cap.BODY]}
        self.assertEqual(cap.resource_status(parts.compile_collection(outer, both, cap.resources(b""))[0]), "applied")
        half = {hair.LO: [shell], cap.BODY: cap.pieces()[cap.BODY]}
        self.assertEqual(cap.resource_status(parts.compile_collection(outer, half, cap.resources(b""))[0]), "foreign")
        # the scene is the same after a round trip; the span itself may be packed differently
        back = parts.strip_collection(grown)
        for key in (hair.LO, cap.BODY):
            self.assertEqual(parts.scene(back, key), parts.scene(outer, key))
            lay = hair.layout(key, parts.scene(grown, key))
            words = {n: struct.unpack_from("<32I", parts.scene(grown, key), lay.materials + 0x80 * i)
                     for i, n in lay.names.items() if n in cap.MATERIALS}
            # matte, hidden, one texture; the close-up body's parts carry the same words as the distance model's
            self.assertEqual({n: (w[2], w[0x60 // 4], w[0x70 // 4]) for n, w in words.items()},
                             {n: (0x80000001,
                                  cap._OPAQUE[0x60] if cap._KIND[n] == "opaque" else words[cap.DETAIL][0x60 // 4], 0x02060203)
                              for n in cap.MATERIALS})

    def test_install_is_exact_and_repeatable(self):
        before = disc()[1]
        self.assertEqual(cap.status(before), "retail")
        for practice in (True, False):
            after = patched(practice)
            self.assertEqual(cap.status(after), "applied")
            self.assertEqual(cap.apply(after, everyone_practice=practice)[0], after)
        self.assertEqual(cap.install_code(before)[0], patched(True))        # what a build installs
        with self.assertRaises(cap.GuardianCapError):
            cap.apply(patched(True), everyone_practice=False)

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_code_shows_the_cap_only_where_it_belongs(self):
        from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_32, Uc
        from unicorn import x86_const as r
        from tests.mod_editor.test_b81_stream_art_w2_captains import _map_xbe
        REC, INST, MATS, STRS, FRAME = 0x03000000, 0x03100000, 0x03200000, 0x03300000, 0x03380800
        ART, LAYER = 0x7777, 0x8888

        def run(xbe, *, row=0, bit=0, mode=9, pool=22, drill=1, stack=0x03400000, texture=LAYER, art=ART, names=None,
                headless=False, home=1, alt=3, kit="19h0.iff", number=17, rams=0x9999):
            uc = Uc(UC_ARCH_X86, UC_MODE_32)
            _map_xbe(uc, xbe)
            for at in (REC, INST, MATS, STRS):
                uc.mem_map(at, 0x40000)
            uc.mem_map(0x03380000, 0x10000)
            uc.mem_map(stack - 0x20000, 0x30000)
            names = ["UNIF_jersey", "HI_HELMET_C", *cap.MATERIALS, "HAIR_bun"] if names is None else names
            table = bytearray()
            for i, name in enumerate(names):
                uc.mem_write(STRS + 0x100 * i, (name + "\0").encode("utf-16le"))
                rec = bytearray(0x80)
                struct.pack_into("<I", rec, 0, STRS + 0x100 * i)
                struct.pack_into("<I", rec, 8, 0x80000001)
                table += rec
            uc.mem_write(MATS, bytes(table))
            uc.mem_write(INST + 0x1C, struct.pack("<II", len(names), MATS))
            record = bytearray(0x54)
            record[0x0C] = 0x80 if headless else 0x40
            record[0x53] = bit
            struct.pack_into("<I", record, 0x20, number << 3 | 0xFFFFFC07)
            uc.mem_write(cap.KIT_NAMES_VA + 0x20 * home, (kit + "\0").encode("utf-16le"))
            uc.mem_write(cap.KIT_NAMES_VA + 0x20 * (1 - home), "24h0.iff\0".encode("utf-16le"))
            for digit in range(10):
                uc.mem_write(cap.DIGITS_VA + 4 * ((10 + digit) * 3 + home), struct.pack("<I", 0xD0 + digit))
            uc.mem_write(REC, bytes(record))
            uc.mem_write(FRAME + 8, struct.pack("<I", row))
            uc.mem_write(FRAME + 0x10, struct.pack("<I", alt))
            uc.mem_write(FRAME - 0x14, struct.pack("<I", home))
            uc.mem_write(cap.MODE_VA, struct.pack("<I", mode))
            uc.mem_write(cap.POOL_VA, struct.pack("<I", pool))
            uc.mem_write(cap.DRILL_VA, struct.pack("<I", drill))
            column = 5 if row == 0 else 4
            uc.mem_write(cap.TEAM_TEXTURES + 4 * ((home + 2 * alt) * 96 + column), struct.pack("<I", art))
            writes = []
            uc.hook_add(UC_HOOK_MEM_WRITE, lambda _u, _a, at, size, _v, _d: writes.append(at))

            def find(u, _at, _size, _data):
                esp = u.reg_read(r.UC_X86_REG_ESP)
                ret, name = struct.unpack("<II", u.mem_read(esp, 8))
                text = bytes(u.mem_read(name, 64)).decode("utf-16le").split("\0")[0]
                self.assertIn(text, (cap.TEXTURE, cap.RAMS_TEXTURE))
                self.assertEqual((u.reg_read(r.UC_X86_REG_EDX), u.reg_read(r.UC_X86_REG_ECX)), (cap.TXTR, 0))
                u.reg_write(r.UC_X86_REG_EAX, texture if text == cap.TEXTURE else rams)
                u.reg_write(r.UC_X86_REG_ESP, esp + 8)
                u.reg_write(r.UC_X86_REG_EIP, ret)
            uc.hook_add(UC_HOOK_CODE, find, begin=cap.FIND_RESOURCE, end=cap.FIND_RESOURCE)
            keep = {r.UC_X86_REG_EBX: REC, r.UC_X86_REG_EDI: INST, r.UC_X86_REG_EBP: FRAME, r.UC_X86_REG_ESI: 0x1234,
                    r.UC_X86_REG_ESP: stack}
            for reg, value in keep.items():
                uc.reg_write(reg, value)
            uc.emu_start(cap.HOOK_VA, cap.RESUME_VA, count=100_000)
            self.assertEqual({k: uc.reg_read(k) for k in keep}, keep)
            self.assertEqual((uc.reg_read(r.UC_X86_REG_EDX), uc.reg_read(r.UC_X86_REG_EAX)), (home, home))
            self.assertTrue(all(MATS <= at < MATS + len(table) or stack - 0x100 <= at < stack for at in writes))
            after = bytes(uc.mem_read(MATS, len(table)))
            return {name: struct.unpack_from("<I", after, 0x80 * i + 0x30)[0] for i, name in enumerate(names)
                    if after[0x80 * i:0x80 * i + 0x80] != table[0x80 * i:0x80 * i + 0x80]}

        def worn(stripe=0, art=ART, digits=None, logo=0):
            out = {cap.SHELL: art, cap.LOGOS[logo]: art, cap.STRIPES[stripe]: art, cap.PLATE: ART, cap.DETAIL: LAYER}
            out.update(zip(digits or (), (0xD0 + 1, 0xD0 + 7)))
            return out
        on = worn()
        self.assertEqual(run(disc()[1], bit=0x20), {})                      # today's executable shows nothing
        for stack in (0x03400000, 0xD0080000):
            for row, want in ((0, on), (1, on), (2, {})):
                self.assertEqual(run(patched(), row=row, bit=0x20, stack=stack), want, row)
            self.assertEqual(run(patched(), bit=0xDF, stack=stack), {})     # every other bit of that byte
        for mode, want in ((0, on), (3, on), (4, {}), (0xFFFFFFFF, {})):
            self.assertEqual(run(patched(True), mode=mode), want, mode)
            self.assertEqual(run(patched(False), mode=mode), {}, mode)
        for mode in range(4):                                               # a menu picture after practice: the list only
            self.assertEqual(run(patched(True), mode=mode, pool=1), {}, mode)
            self.assertEqual(run(patched(True), mode=mode, pool=1, bit=0x20), on, mode)
        for mode, drill, pool, want in ((8, 2, 22, on), (8, 3, 22, on), (8, 1, 22, {}), (8, 0, 22, {}), (5, 2, 22, {}), (8, 2, 1, {})):
            self.assertEqual(run(patched(True), mode=mode, drill=drill, pool=pool), want, (mode, drill, pool))      # 2-Minute Drill
            self.assertEqual(run(patched(False), mode=mode, drill=drill, pool=pool), {}, (mode, drill, pool))
        # practice, a game, practice again: nothing stays on, and the record is never written (checked in run)
        self.assertEqual([run(patched(True), mode=mode) for mode in (1, 5, 1)], [on, {}, on])
        self.assertEqual(run(patched(), bit=0x20, texture=0), {})
        self.assertEqual(run(patched(), bit=0x20, art=0), {})
        self.assertEqual(run(patched(), bit=0x20, headless=True), {})
        # each club's look, home and away; without the shell the player keeps the normal helmet
        for home in (0, 1):
            for kit, want in (("11h0.iff", worn(1)), ("14a0.iff", worn(1)), ("17a12.iff", worn(0)), ("10h0.iff", on),
                              ("22a0.iff", worn(1, digits=cap.BROW)), ("24a11.iff", worn(0, digits=cap.SIDE)),
                              ("23h0.iff", worn(0, 0x9999)), ("23h1.iff", on), ("23h10.iff", on), ("37h0.iff", on),
                              ("27h0.iff", worn(logo=1)), ("01a0.iff", worn(logo=1)), ("02a3.iff", worn(logo=2)),
                              ("", on), ("zz", on), ("9", on), ("39a0.iff", on)):
                self.assertEqual(run(patched(), row=home, bit=0x20, kit=kit, home=home), want, (home, kit))
        self.assertEqual(run(patched(), bit=0x20, kit="23h0.iff", rams=0), on)
        for number in (0, 7, 100, 127):                                     # one digit is not drawn: no 2026 photo of it
            self.assertEqual(run(patched(), bit=0x20, kit="22h0.iff", number=number), worn(1))
        self.assertEqual(run(patched(), bit=0x20, names=["HI_HELMET_C", cap.DETAIL, cap.PLATE]), {})
        self.assertEqual(run(patched(), bit=0x20, names=["HI_HELMET_C", cap.SHELL]), {cap.SHELL: ART})


if __name__ == "__main__":
    unittest.main()
