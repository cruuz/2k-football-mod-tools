"""Sleeves on one arm: meshes and code. Nothing here is an in-game result.

NFL2K5_B81_CANDIDATE_DISC (a beta 81 standard build, read only) is needed for the disc tests."""
from __future__ import annotations

import importlib.util
import os
import struct
import unittest
from functools import lru_cache
from pathlib import Path

from mod_editor.core import nfl2k5_equipment_pieces as eq
from mod_editor.core import nfl2k5_hair_styles as hair
from mod_editor.core import nfl2k5_player_parts as parts
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

DISC = Path(os.environ.get("NFL2K5_B81_CANDIDATE_DISC", ""))
HAVE_UC = importlib.util.find_spec("unicorn") is not None


@lru_cache(maxsize=1)
def disc() -> tuple[bytes, bytes]:
    from mod_editor.core import mod_build
    from tools.nfl2k5_playbook_position_recode import OuterImage
    with OuterImage(DISC, writable=False) as image:
        entry = image.entries[hair.OUTER]
        return image.read(entry.virtual_offset, entry.size), mod_build._xbe_bytes(DISC)


@lru_cache(maxsize=1)
def patched() -> bytes:
    return eq.install_code(disc()[1])[0]


class StripTests(unittest.TestCase):
    def test_the_plain_cloths_read_back_in_their_colours_within_their_memory(self):
        tx = hair._tool("nfl_txtr")
        self.assertLessEqual(sum(len(span) for span in eq.resources(b"")), eq.RESOURCE_MEMORY)
        for (name, colours), span in zip(eq.CLOTHS, eq.resources(b"")[:-1], strict=True):
            chunk = tx.parse_chunks(span)[0]
            decoded, _ = tx.decode_chunk(span, chunk)
            rgba = tx.texture_to_rgba(decoded, chunk, tx.parse_texture(decoded, chunk))
            self.assertEqual({tuple(rgba[i:i + 3]) for i in range(0, len(rgba), 4)}, set(colours[:2]), name)

    def test_the_white_glove_is_white_all_over_but_for_the_shield_on_its_strap(self):
        tx = hair._tool("nfl_txtr")
        span = eq.resources(b"")[-1]
        chunk = tx.parse_chunks(span)[0]
        decoded, _ = tx.decode_chunk(span, chunk)
        info = tx.parse_texture(decoded, chunk)
        self.assertEqual((info.name, info.width, info.height), (eq.GLOVE_TEXTURE, 256, 128))
        rgba = tx.texture_to_rgba(decoded, chunk, info)
        glove = [min(rgba[i:i + 3]) for i in range(4 * 256 * 16, len(rgba), 4)]
        self.assertGreaterEqual(min(glove), 160)
        self.assertGreater(sum(glove) / len(glove), 230)

    def test_a_cut_strip_keeps_exactly_the_wanted_triangles_and_their_side(self):
        strip = [0, 1, 2, 3, 3, 4, 4, 5, 6, 7, 8, 9, 10, 11]
        every = eq.triangles(strip)
        for keep in (lambda t: max(t) < 7, lambda t: min(t) > 4, lambda t: sum(t) % 2 == 0, lambda t: True):
            want = {t for t in every if keep(t)}
            self.assertEqual(eq.triangles(eq._runs(strip, keep)), want)
        self.assertEqual(eq._runs(strip, lambda t: False), [])


@unittest.skipUnless(DISC.is_file(), "NFL2K5_B81_CANDIDATE_DISC required")
class DiscTests(unittest.TestCase):
    def test_the_four_pieces_are_the_whole_arm_once(self):
        for key, count in ((parts.LO_BODY, 172), (parts.HI_BODY, 520)):
            decoded = parts.scene(disc()[0], key)
            lay, strip, position = eq._arm(key, decoded)
            whole = eq.triangles(strip)
            meshes = eq.sleeve_meshes(key, decoded)
            self.assertEqual(tuple(meshes), eq.NAMES)
            self.assertEqual((len(whole), sum(len(eq.triangles(s)) for _r, s in meshes.values())), (count, count))
            points = lambda records, step: {records[i:i + step] for i in range(0, len(records), step)}      # noqa: E731
            arm = {b"".join(decoded[at + v * s:at + (v + 1) * s] for at, s in lay.streams) for v in set(strip)}
            self.assertLessEqual(set().union(*(points(r, 24) for r, _s in meshes.values())), arm)       # not lifted: the arm's own points
            left, right = [[len(eq.triangles(meshes[n][1])) for n in eq.NAMES[i:i + 2]] for i in (0, 2)]
            self.assertEqual(left, right)

    def test_pieces_go_on_and_come_off_within_their_memory(self):
        outer = disc()[0]
        grown, receipt = parts.compile_collection(outer, eq.pieces_for(outer), eq.resources(outer))
        copies = sum(eq.GAME_COPIES * (10 * (len(p.records) // 24) + 128)
                     for rows in eq.pieces_for(outer).values() for p in rows)
        self.assertGreater(copies, 0)
        self.assertLessEqual(receipt["memory_growth"] + copies, eq.PIECE_MEMORY + eq.RESOURCE_MEMORY)
        self.assertEqual(receipt["resources"], 4)
        back = parts.strip_collection(grown)
        for key in parts.KEYS:
            self.assertEqual(parts.scene(back, key), parts.scene(outer, key))

    def test_install_is_exact_and_repeatable(self):
        self.assertEqual(eq.code_status(disc()[1]), "retail")
        self.assertEqual(eq.code_status(patched()), "applied")
        self.assertEqual(eq.install_code(patched())[0], patched())

    def test_only_the_clear_visor_gets_clearer(self):
        old, new = (struct.unpack("<3I", XbeImage(x).read(eq.VISOR_COLOURS, 12)) for x in (disc()[1], patched()))
        self.assertEqual(old, (0, 0x80FFFFFF, 0xB0000000))
        self.assertEqual(new, (0, eq.CLEAR_VISOR, 0xB0000000))
        self.assertGreaterEqual(1 - (eq.CLEAR_VISOR >> 24) / 255, 0.9)      # what is left of the face's contrast

    @unittest.skipUnless(HAVE_UC, "unicorn required")
    def test_code_shows_the_chosen_sleeves_and_nothing_else(self):
        from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_32, Uc
        from unicorn import x86_const as r
        from tests.mod_editor.test_b81_stream_art_w2_captains import _map_xbe
        REC, INST, MATS, STRS, FRAME, TEX = 0x03000000, 0x03100000, 0x03200000, 0x03300000, 0x03380800, 0x03500000
        SKIN, STACK, LAYERS = 0x5555, 0x03400000, 0x03240000 - 0x100
        BARE = 2                        # what the light table says for the skin of the test's player
        white, unused, team, black = 0x1100, 0x2200, 0x3300, 0x4400
        gold, orange, glove, white_glove = 0x5500, 0x6600, 0x7000, 0x8800
        plain = dict(zip((cloth[0] for cloth in eq.CLOTHS), (black, gold, orange), strict=True)) | {eq.GLOVE_TEXTURE: white_glove}

        def run(xbe, choice, *, jersey=(255, 255, 255), skin=0, side=0, row=0, names=None, cloth=True, form=0x08960B29, wear=None, old=0):
            uc = Uc(UC_ARCH_X86, UC_MODE_32)
            _map_xbe(uc, xbe)
            for at in (REC, INST, MATS, STRS):
                uc.mem_map(at, 0x40000)
            uc.mem_map(0x03380000, 0x10000)
            uc.mem_map(STACK - 0x20000, 0x30000)
            uc.mem_map(TEX, 0x80000)
            names = ["UNIF_jersey", "SKIN_arm", *eq.NAMES, "HAIR_bun"] if names is None else names
            table = bytearray()
            for i, name in enumerate(names):
                uc.mem_write(STRS + 0x100 * i, (name + "\0").encode("utf-16le"))
                rec = bytearray(0x80)
                struct.pack_into("<I", rec, 0, STRS + 0x100 * i)
                struct.pack_into("<I", rec, 8, 0x80000000 if name == "SKIN_arm" else 0x80000001)     # the game shows the arms first
                struct.pack_into("<I", rec, 0x30, SKIN if not wear or name not in wear else
                                 glove + 0x10 * wear[name] + 2 * skin + side)
                table += rec
            arm = names.index("SKIN_arm") if "SKIN_arm" in names else 0xFF
            if row and arm != 0xFF:                                 # the close-up models draw an arm three times
                struct.pack_into("<I", table, 0x80 * arm + 0x1C, LAYERS)
                uc.mem_write(LAYERS + 8, struct.pack("<I", 0x80000000))
                uc.mem_write(LAYERS + 0x1C, struct.pack("<I", LAYERS + 0x80))
                uc.mem_write(LAYERS + 0x88, struct.pack("<I", 0x80000000))
            uc.mem_write(eq.ARM_NUMBERS + eq.MODEL_ROW * row, bytes((arm,)))
            uc.mem_write(MATS, bytes(table))
            uc.mem_write(INST + 0x1C, struct.pack("<II", len(names), MATS))
            record = bytearray(0x54)
            record[eq.RECORD_OFFSET], record[0x1C] = choice, old
            uc.mem_write(REC, bytes(record))
            uc.mem_write(FRAME + 8, struct.pack("<I", row))
            uc.mem_write(FRAME + 0x10, struct.pack("<I", skin))
            uc.mem_write(FRAME - 0x14, struct.pack("<I", side))
            # as in a running game (12/22): rows 0 and 1 are the home and the away uniform, 2 and 3 repeat them for the other
            # skin variant. The other side's jersey is white when this one is not, and the other way round.
            other = (12, 35, 64) if min(jersey) > 127 else (255, 255, 255)
            for u in (0, 1):
                for variant in (0, 1):
                    base, mark = eq.TEAM_TEXTURES + 4 * 96 * (2 * variant + u), 2 * variant + u
                    uc.mem_write(base + 4 * eq.JERSEY_COLUMN, struct.pack("<I", TEX if u == side else TEX + 0x20))
                    uc.mem_write(base + 4 * eq.WHITE_COLUMN,
                                 struct.pack("<3I", *((c + mark) if cloth else 0 for c in (white, unused, team))))
                    uc.mem_write(base + 4 * eq.GLOVE_COLUMN,
                                 struct.pack("<8I", *(glove + 0x10 * i + mark for i in range(8))))
            uc.mem_write(TEX, struct.pack("<5I", 0, TEX + 0x1000, TEX + 0x40000, form, 0))
            uc.mem_write(TEX + 0x20, struct.pack("<5I", 0, TEX + 0x1000, TEX + 0x41000, 0x08960B29, 0))
            uc.mem_write(TEX + 0x1000, b"\x05" * (512 * 256))
            uc.mem_write(TEX + 0x40000 + 4 * 5, bytes((*reversed(jersey), 255)))
            uc.mem_write(TEX + 0x41000 + 4 * 5, bytes((*reversed(other), 255)))
            writes, light = [], []
            uc.hook_add(UC_HOOK_MEM_WRITE, lambda _u, _a, at, size, _v, _d: writes.append(at))

            def shine(u, _at, _size, _data):
                esp = u.reg_read(r.UC_X86_REG_ESP)
                ret, model, cloth_kind = struct.unpack("<III", u.mem_read(esp, 12))
                light.append((u.reg_read(r.UC_X86_REG_EAX), model, cloth_kind, u.reg_read(r.UC_X86_REG_EDX)))
                self.assertEqual(u.reg_read(r.UC_X86_REG_ECX), INST)
                u.reg_write(r.UC_X86_REG_ESP, esp + 12)
                u.reg_write(r.UC_X86_REG_EIP, ret)
            uc.hook_add(UC_HOOK_CODE, shine, begin=eq.SHOW_LIGHT, end=eq.SHOW_LIGHT)

            def find(u, _at, _size, _data):
                esp = u.reg_read(r.UC_X86_REG_ESP)
                ret, name = struct.unpack("<II", u.mem_read(esp, 8))
                text = bytes(u.mem_read(name, 64)).decode("utf-16le").split("\0")[0]
                self.assertEqual((u.reg_read(r.UC_X86_REG_EDX), u.reg_read(r.UC_X86_REG_ECX)), (eq.TXTR, 0))
                u.reg_write(r.UC_X86_REG_EAX, plain[text] if cloth else 0)
                u.reg_write(r.UC_X86_REG_ESP, esp + 8)
                u.reg_write(r.UC_X86_REG_EIP, ret)
            uc.hook_add(UC_HOOK_CODE, find, begin=eq.FIND_RESOURCE, end=eq.FIND_RESOURCE)
            keep = {r.UC_X86_REG_EBX: REC, r.UC_X86_REG_EDI: INST, r.UC_X86_REG_EBP: FRAME, r.UC_X86_REG_ESI: side,
                    r.UC_X86_REG_ESP: STACK}
            for reg, value in keep.items():
                uc.reg_write(reg, value)
            uc.mem_write(REC + 0x18, struct.pack("<I", 0x40 | 2 << 10))
            uc.emu_start(eq.HOOK_VA, eq.RESUME_VA, count=100_000)
            self.assertEqual({k: uc.reg_read(k) for k in keep}, keep)
            self.assertEqual(uc.reg_read(r.UC_X86_REG_EAX), (0x40 | 2 << 10) >> 5)
            self.assertTrue(all(MATS <= at < MATS + len(table) or LAYERS <= at < LAYERS + 0x100 or STACK - 0x100 <= at < STACK
                                for at in writes))
            after = bytes(uc.mem_read(MATS, len(table)))
            shown = {name: struct.unpack_from("<I", after, 0x80 * i + 0x30)[0] for i, name in enumerate(names)
                     if after[0x80 * i:0x80 * i + 0x80] != table[0x80 * i:0x80 * i + 0x80] and name != "SKIN_arm"}
            # the sleeves, or this arm's own skin, each in its own light; the bare arms go when all four pieces are there
            drawn = [n for n in names if n in eq.NAMES] if shown.keys() & set(eq.NAMES) else []
            bare = {n for n in drawn if shown[n] == SKIN}
            self.assertEqual(sorted((names[i], m, k, e) for i, m, k, e in light),
                             sorted((n, row, BARE if n in bare and not old else eq.CLOTH, side) for n in drawn))
            gone = len(drawn) == 4
            if arm != 0xFF:
                now = after[0x80 * arm:0x80 * arm + 0x80]
                self.assertEqual(struct.unpack_from("<I", now, 8)[0], 0x80000001 if gone else 0x80000000)
                self.assertEqual(now[:8] + now[12:], bytes(table[0x80 * arm:0x80 * arm + 8] + table[0x80 * arm + 12:0x80 * arm + 0x80]))
                if row:
                    self.assertEqual([uc.mem_read(LAYERS + at, 1)[0] & 1 for at in (8, 0x88)], [int(gone)] * 2)
            for name in bare:
                shown.pop(name)
            return shown

        ul, ll, ur, lr = eq.NAMES
        self.assertEqual(run(disc()[1], 0x05), {})                       # today's executable shows nothing
        arms = {0: (), 1: (ul, ll), 2: (ll,), 3: (ul,), 4: (ur, lr), 8: (lr,), 12: (ur,), 5: (ul, ll, ur, lr), 9: (ul, ll, lr)}
        for choice, want in arms.items():
            self.assertEqual(run(patched(), choice), {n: white for n in want}, choice)
        for row in (0, 1):                      # the old field gives the other arm its cloth, and the cloth's light
            self.assertEqual(run(patched(), 4, old=1, row=row), {ur: white, lr: white})
        self.assertEqual(run(patched(), 0xF0), {})                       # colour and white gloves alone show nothing on bare hands
        # white gloves: each of the eight pairs turns white, nothing else changes, with and without a sleeve
        hands = ["SKIN_R_hand", "UNIF_jersey", "SKIN_arm", "SKIN_L_hand", *eq.NAMES, "SKIN_L_finger"]
        for pair in range(8):
            worn = {"SKIN_R_hand": pair, "SKIN_L_hand": pair, "SKIN_L_finger": (pair + 3) % 8}
            turned = dict.fromkeys(worn, white_glove)
            for skin, side in ((0, 0), (0, 1), (1, 0), (1, 1)):
                self.assertEqual(run(patched(), 0x80, names=hands, wear=worn, skin=skin, side=side), turned)
            self.assertEqual(run(patched(), 0x81, names=hands, wear=worn), {**turned, ul: white, ll: white})
            self.assertEqual(run(patched(), 0x01, names=hands, wear=worn), {ul: white, ll: white})
            self.assertEqual(run(patched(), 0x80, names=hands, wear=worn, cloth=False), {})   # texture missing: as before
        red, navy = (200, 16, 46), (12, 35, 64)
        for jersey, clear in (((255, 255, 255), True), (red, False), (navy, False), ((255, 182, 18), False)):
            for colour, want in enumerate((white if clear else team, white, black, team, white if clear else black, None, gold, orange)):
                if colour == 5:
                    continue                        # two colours: below
                self.assertEqual(run(patched(), 1 | colour << 4, jersey=jersey), {ul: want, ll: want}, (jersey, colour))
        # Jaxson Dart: white undershirt on both arms, a team coloured forearm on the left with the white jersey only
        dart = 1 | 3 << 2 | 5 << 4
        self.assertEqual(run(patched(), dart), {ul: white, ll: team, ur: white})
        self.assertEqual(run(patched(), dart, jersey=navy), {ul: white, ur: white})
        for skin in (0, 1):
            for side in (0, 1):
                mark = skin * 2 + side
                self.assertEqual(run(patched(), 4, jersey=red, skin=skin, side=side), {ur: team + mark, lr: team + mark})
                self.assertEqual(run(patched(), 4, skin=skin, side=side, row=1), {ur: white + mark, lr: white + mark})
        self.assertEqual(run(patched(), 1, form=0x08960629), {ul: team, ll: team})   # another form counts as coloured
        for colour in range(8):
            self.assertEqual(run(patched(), 1 | colour << 4, cloth=False), {})
        self.assertEqual(run(patched(), 5, names=["SKIN_arm", ul, lr]), {ul: white, lr: white})
        self.assertEqual(run(patched(), 5, names=["SKIN_arm"]), {})


if __name__ == "__main__":
    unittest.main()
