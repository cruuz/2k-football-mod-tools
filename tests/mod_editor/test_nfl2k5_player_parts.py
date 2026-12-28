"""The shared way to add pieces to the player scenes (b81): pointers, exact undo, order, and the caves beside it."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mod_editor.core import nfl2k5_captain_patch as captain  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hair  # noqa: E402
from mod_editor.core import nfl2k5_modern_helmets as helmets  # noqa: E402
from mod_editor.core import nfl2k5_player_parts as parts  # noqa: E402
from tests.mod_editor import test_nfl2k5_hair_styles as base  # noqa: E402

HAVE_DISC = base.PACK0.is_file()
TEMPLATE = {parts.LO_BODY: "SKIN_arm", parts.HI_BODY: "SKIN_arm", parts.HI_HEAD: "HAIR_dreads"}
_stages: dict = {}


def scene(key, stage):
    """retail / grown (hair) / captain, as the build makes them."""
    if (key, stage) not in _stages:
        d = hair.decode_span(hair._chunk_span(base.retail_outer3(), hair._chunks(base.retail_outer3())[int(key[3:])]))
        if stage != "retail" and key in hair.KEYS:
            d = hair.grow_scene(key, d)[0]
        if stage == "captain" and key in captain.KEYS:
            d = captain.grow_scene(key, d)[0]
        _stages[key, stage] = d
    return _stages[key, stage]


def pieces(key, d):
    lay = hair.layout(key, d)
    records = b"".join(b"".join(d[o + v * s:o + (v + 1) * s] for o, s in lay.streams) for v in range(5))
    like = TEMPLATE[key]
    return [parts.Piece("helmets", "TEST_shell", like, records, ((0, 1, 2, 3, 4),)),
            parts.Piece("equipment", "TEST_arm_pass", like),
            parts.Piece("equipment", "TEST_arm", like, records[:4 * sum(s for _o, s in lay.streams)],
                        ((0, 1, 2, 3), (3, 2, 1)), link="TEST_arm_pass")]


@unittest.skipUnless(HAVE_DISC, "private USA pack 0 required")
class SceneTests(unittest.TestCase):
    def test_pointer_list_equals_the_pinned_loader_lists(self):
        pinned = {**hair.load_pointer_fields(), **captain.load_pointer_fields()}
        for key in parts.KEYS:
            self.assertEqual(parts.pointer_fields(key, scene(key, "retail")), sorted(pinned[key]))
        for key in captain.KEYS:
            d = scene(key, "grown")
            self.assertEqual(parts.pointer_fields(key, d), sorted(captain._pointer_fields_for(key, d)))

    def test_pieces_come_off_exactly_at_every_stage(self):
        for key in parts.KEYS:
            for stage in ("retail", "grown", "captain"):
                d = scene(key, stage)
                grown, receipt = parts.add_pieces(key, d, pieces(key, d), textures=2)
                self.assertEqual(parts.strip_pieces(key, grown), d)
                self.assertEqual(parts.added_materials(key, grown), ["TEST_arm_pass", "TEST_arm", "TEST_shell"])
                self.assertEqual(receipt["growth"] % 128, 0)
                lay, was = hair.layout(key, grown), hair.layout(key, d)
                self.assertEqual([lay.names[i] for i in range(was.material_count)],
                                 [was.names[i] for i in range(was.material_count)])
                n = was.material_count
                link = lay.materials + 0x80 * (n + 1) + parts.LINK_FIELD
                self.assertEqual(hair._rel(grown, link), lay.materials + 0x80 * n)
                self.assertTrue(all(struct.unpack_from("<I", grown, lay.materials + 0x80 * (n + i) + 8)[0] & 1
                                    for i in range(3)))

    def test_same_bone_list_number_only_for_the_same_list(self):
        """The game skips a list whose number it sent last (0x24731), so a list with an added slot needs a new number."""
        from mod_editor.core import nfl2k5_guardian_cap_nxt as cap

        def numbers(d):
            lists = {}
            for row in hair.layout(key, d).submesh_rows:
                rec = d[row["record"]:row["record"] + parts.SUBMESH_SIZE]
                lists.setdefault(struct.unpack_from("<H", rec, 2)[0], {})[row["name"]] = parts._bone_list(rec)
            return lists

        key = parts.HI_BODY
        d = scene(key, "captain")
        rows = list(cap.pieces()[key])
        slot, entry, weights = rows[0].palette[0]
        other = [parts.Piece("hair", name, "NECKROLL1", rows[0].records, rows[0].strips,
                             palette=((slot - 1, entry, weights),)) for name in ("TEST_hair", "TEST_band")]
        plain = [parts.Piece("equipment", "TEST_plain", "NECKROLL1", rows[0].records, rows[0].strips)]
        grown = parts.add_pieces(key, d, [*rows, *other, *plain])[0]
        lists = numbers(grown)
        self.assertTrue(all(len(set(by.values())) == 1 for by in lists.values()))
        of = {name: number for number, by in lists.items() for name in by}
        self.assertEqual(len({of[n] for n in cap.MATERIALS}), 1)
        self.assertEqual(of["TEST_hair"], of["TEST_band"])
        self.assertEqual(of["TEST_plain"], of["NECKROLL1"])
        self.assertEqual(len({of["TEST_hair"], of[cap.SHELL], of["NECKROLL1"]}), 3)
        self.assertFalse({of["TEST_hair"], of[cap.SHELL]} & set(numbers(d)))
        for key in parts.KEYS:                                               # the retail scenes keep the same rule
            self.assertTrue(all(len(set(by.values())) == 1 for by in numbers(scene(key, "retail")).values()), key)

    def test_bad_pieces_are_refused(self):
        key, d = parts.HI_HEAD, scene(parts.HI_HEAD, "retail")
        good = pieces(key, d)
        grown = parts.add_pieces(key, d, good)[0]
        for rows, source in ((good, grown), ([good[0], good[0]], d),
                             ([parts.Piece("nobody", "X", "HAIR_dreads")], d),
                             ([parts.Piece("helmets", "HAIR_dreads", "HAIR_dreads")], d),
                             ([parts.Piece("helmets", "X", "HAIR_dreads", good[0].records, ((0, 1, 9),))], d),
                             ([parts.Piece("helmets", f"X{i}", "HAIR_dreads") for i in range(200)], d)):
            with self.assertRaises(parts.PlayerPartsError):
                parts.add_pieces(key, source, rows)

    @unittest.skipUnless(base.HAVE_UC and base.XBE.is_file(), "unicorn and the USA default.xbe required")
    def test_game_loader_relocates_grown_scenes_like_the_original(self):
        loader = base.Loader(base.retail_xbe())
        for key in parts.KEYS:
            d = scene(key, "captain")
            grown, _receipt = parts.add_pieces(key, d, pieces(key, d))
            inserts = parts._read_list(grown)["inserts"]
            shift = lambda o: o + sum(n for at, n in inserts if at <= o)  # noqa: E731
            a, base_a = loader.relocate(d)
            b, base_b = loader.relocate(grown)
            lay = hair.layout(key, d)
            skip = {lay.descriptor + 0x1C, lay.shape + 0x4C, lay.shape + 0x54, lay.shape + 0x58}
            skip |= {at - at % 4 for at, _n in inserts if at % 4}
            for o in range(0, len(d) - 3, 4):
                if o in skip:
                    continue
                va, vb = struct.unpack_from("<I", a, o)[0], struct.unpack_from("<I", b, shift(o))[0]
                moved = base_a <= va <= base_a + len(d) and va != struct.unpack_from("<I", d, o)[0]
                self.assertEqual(vb, base_b + shift(va - base_a) if moved else va, f"{key} {o:#x}")
            for f in parts.pointer_fields(key, grown):      # the added records' own pointers are relocated too
                self.assertEqual(struct.unpack_from("<I", b, f)[0], base_b + hair._rel(grown, f), f"{key} {f:#x}")


@unittest.skipUnless(HAVE_DISC, "private USA pack 0 required")
class CollectionTests(unittest.TestCase):
    def test_every_earlier_owner_reads_the_same_with_pieces_on(self):
        payload = helmets.compile_collection(base.retail_outer3())[0]
        payload = captain.compile_collection(hair.compile_collection(payload)[0])[0]
        rows = {key: pieces(key, parts.scene(payload, key)) for key in parts.KEYS}
        chunks = hair._chunks(payload)
        texture = hair._chunk_span(payload, chunks[-1])
        grown, receipt = parts.compile_collection(payload, rows, [texture])
        self.assertEqual(receipt["resources"], 1)
        self.assertEqual((helmets.collection_status(grown), hair.collection_status(grown),
                          captain.collection_status(grown)), ("applied", "applied", "applied"))
        self.assertTrue(captain.has_captain_collection(grown))
        self.assertEqual(parts.compile_collection(grown, rows, [texture])[0], grown)     # repeating changes nothing
        back = parts.strip_collection(grown)
        self.assertEqual(len(hair._chunks(back)), len(chunks))
        for key in parts.KEYS:
            self.assertEqual(parts.scene(back, key), parts.scene(payload, key))
        for a, b in zip(chunks, hair._chunks(back)):
            if a.index not in (113, 114, 115):
                self.assertEqual(hair._chunk_span(payload, a), hair._chunk_span(back, b))


@unittest.skipUnless(base.HAVE_UC and base.XBE.is_file(), "unicorn and the USA default.xbe required")
class CaveTests(unittest.TestCase):
    def test_hair_still_shows_when_materials_follow_it(self):
        payload = hair.apply(base.retail_xbe())[0]
        emu = base.Builder(payload)
        textures = {hair.texture_name(k): 0x5000 + i for i, k in enumerate(hair.TEXTURES)}
        for style in hair.STYLES:
            slot, texture = hair.MESHES.index(style.mesh), textures[hair.texture_name(style.texture)]
            for more in (0, 1, 9):
                for row, key in ((0, hair.LO), (2, hair.HI)):
                    first = hair.RETAIL[key]["materials"]
                    shown = emu.run(style.index, 0, row, first + hair.K + hair.N + more, textures)
                    self.assertEqual(shown, [(first + slot, texture)])

    def test_the_earlier_hair_cave_is_replaced_in_place(self):
        new = hair.apply(base.retail_xbe())[0]
        va = hair.allocation(new)["va"]
        old = hair._space().install_code(new, hair.OWNER, hair.code_for(va, exact_total=True),
                                         previous=hair.code_for(va))[0]
        self.assertEqual(hair.status(old), "previous")
        self.assertEqual(hair.apply(old)[0], new)

    def test_find_material_by_name(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)
        from mod_editor.core.nfl2k5_draft_ai import _Asm
        code, data, stack = 0x400000, 0x500000, 0x600000
        asm = _Asm(code)
        parts.emit_find_material(asm, data, "missing", "t")
        asm.b("90")
        asm.label("missing")
        asm.b("f4")
        blob = asm.assemble()
        names = ["HELMET_x", None, "HELMET", "HELMET_cap", "HELMET_capped"]
        for wanted, expect in (("HELMET_cap", 3), ("HELMET", 2), ("HELMET_x", 0), ("HELMET_none", None)):
            mu = Uc(UC_ARCH_X86, UC_MODE_32)
            for at in (code, data, stack):
                mu.mem_map(at, 0x10000)
            mu.mem_write(code, blob)
            mu.mem_write(data, (wanted + "\0").encode("utf-16le"))
            mu.mem_write(data + 0x101C, struct.pack("<II", len(names), data + 0x2000))
            for i, name in enumerate(names):
                if name:
                    mu.mem_write(data + 0x4000 + 0x100 * i, (name + "\0").encode("utf-16le"))
                    mu.mem_write(data + 0x2000 + 0x80 * i, struct.pack("<I", data + 0x4000 + 0x100 * i))
            for reg, value in ((UC_X86_REG_EDI, data + 0x1000), (UC_X86_REG_ESI, 77), (UC_X86_REG_ESP, stack + 0x8000)):
                mu.reg_write(reg, value)
            mu.emu_start(code, code + len(blob) - 1, count=10_000)
            self.assertEqual((mu.reg_read(UC_X86_REG_ESI), mu.reg_read(UC_X86_REG_ESP)), (77, stack + 0x8000))
            if expect is not None:
                self.assertEqual(mu.reg_read(UC_X86_REG_EAX), expect)
            else:
                self.assertEqual(mu.reg_read(UC_X86_REG_EIP), code + len(blob) - 1)


if __name__ == "__main__":
    unittest.main()
