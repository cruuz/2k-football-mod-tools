"""The SpeedFlex: its meshes, its texture and the code that chooses it."""
import os
import struct
import unittest
from pathlib import Path

from mod_editor.core import nfl2k5_guardian_cap_nxt as cap
from mod_editor.core import nfl2k5_helmet_types as types
from mod_editor.core import nfl2k5_player_parts as parts
from mod_editor.core import nfl2k5_player_scenes as scenes

RETAIL_XBE = os.environ.get("NFL2K5_RETAIL_XBE")
RETAIL_DISC = os.environ.get("NFL2K5_RETAIL_XISO")


class MeshTests(unittest.TestCase):
    def test_both_models_carry_the_same_shape(self):
        rows = types.pieces()
        self.assertEqual(set(rows), {parts.LO_BODY, parts.HI_BODY})
        for near, far in zip(rows[parts.HI_BODY], rows[parts.LO_BODY]):
            self.assertEqual((near.material, near.strips, len(near.records)), (far.material, far.strips, len(far.records)))
            self.assertTrue(near.hidden and far.hidden)

    def test_every_strip_index_has_its_point(self):
        for rows in types.pieces().values():
            for piece in rows:
                self.assertEqual({i for s in piece.strips for i in s}, set(range(len(piece.records) // 24)))

    def test_the_texture_reads_back(self):
        self.assertEqual(cap._name(types.texture_span()), types.TEXTURE)
        self.assertLessEqual(len(types.texture_span()), types.RESOURCE_MEMORY)


class CodeTests(unittest.TestCase):
    def test_the_code_ends_with_the_replaced_instructions(self):
        code = types.code_for(0x1540000)
        self.assertEqual(len(code), types.CODE_SIZE)
        at = code.index(b"\x61\x9d" + types.HOOK_RETAIL)
        jump = at + 2 + len(types.HOOK_RETAIL)
        self.assertEqual(code[jump], 0xE9)
        self.assertEqual(0x1540000 + jump + 5 + struct.unpack_from("<i", code, jump + 1)[0], types.RESUME_VA)

    def test_who_wears_it(self):
        code = types.code_for(0x1540000)
        for test in ("8a430c24c03c40", "f6430fe0", "f6435320"):      # modern helmet on a head; type 0; no Guardian Cap
            self.assertIn(bytes.fromhex(test), code)

    def refresh(self, close, value, shell=types.SHELL, slot=1):
        """Runs the mirror refresh with a stub for the game's part; returns the shell's value and the changed registers."""
        try:
            import unicorn
            from unicorn import x86_const as x
        except ImportError:
            self.skipTest("needs unicorn")
        base, heap, stack = 0x1540000, 0x3000000, 0x4000000
        m = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for at, size in ((0x8F000, 0x1000), (0xB65000, 0x1000), (base, 0x1000), (heap, 0x4000), (stack, 0x1000)):
            m.mem_map(at, size)
        put = lambda at, *v: m.mem_write(at, struct.pack(f"<{len(v)}I", *v))        # noqa: E731
        m.mem_write(types.REFRESH_VA, b"\xc2\x08\x00")
        m.mem_write(base, types.code_for(base))
        player, record, head, body, names = heap, heap + 0x100, heap + 0x200, heap + 0x300, heap + 0x400
        put(player + 0x14, head if not close else 0, body, head)
        put(player + 0x2C, record)
        m.mem_write(record + 0x13, bytes([1 if close else 0]))
        texts = ["HI_HELMET_X", "HI_HELMET_C", shell]
        for i, text in enumerate(texts):
            m.mem_write(names + 0x40 * i, (text + "\0").encode("utf-16le"))
        for instance, rows in ((head, heap + 0x1000), (body, heap + 0x2000)):
            put(instance + 0x1C, 3, rows)
            for i in range(3):
                put(rows + 0x80 * i, names + 0x40 * i, 0, 0)
                m.mem_write(rows + 0x80 * i + types.MIRROR, b"\xee")
        m.mem_write(heap + 0x1000 + 0x80 + types.MIRROR, bytes([value]))
        m.mem_write(types.OLDER_SHELL_SLOT + (types.CLOSE_SLOTS if close else 0), bytes([slot]))
        put(stack + 0x800, 0x8F800, player, 0x3F800000)
        saved = {r: i + 0x11110000 for i, r in enumerate((x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI, x.UC_X86_REG_EBP))}
        for register, number in saved.items():
            m.reg_write(register, number)
        m.reg_write(x.UC_X86_REG_ESP, stack + 0x800)
        m.emu_start(types.refresh_entry(base), 0x8F800, count=5000)
        self.assertEqual(m.reg_read(x.UC_X86_REG_ESP), stack + 0x80C)
        self.assertEqual({r: m.reg_read(r) for r in saved}, saved)
        rows = heap + (0x2000 if close else 0x1000)
        return m.mem_read(rows + 0x100 + types.MIRROR, 1)[0]

    def test_the_shell_mirrors_as_much_as_the_older_one(self):
        for close in (False, True):
            for value in (0, 89, 255):                               # matte; by day outdoors; at night and in halls
                self.assertEqual(self.refresh(close, value), value)
            self.assertEqual(self.refresh(close, 89, slot=0xFF), 0xEE)               # no older shell in this model
            self.assertEqual(self.refresh(close, 89, shell="HI_HELMET_Y"), 0xEE)     # no SpeedFlex in this model

    def test_the_matte_switch_and_the_refresh_share_no_byte(self):
        from mod_editor.core import nfl2k5_helmet_finish as finish
        for va, retail in types.REFRESH_CALLS:
            self.assertEqual(va + 5 + struct.unpack_from("<i", retail, 1)[0], finish.FUNCTION_VA)
            self.assertFalse(finish.FUNCTION_VA <= va < finish.FUNCTION_VA + finish.FUNCTION_SIZE)

    @unittest.skipUnless(RETAIL_XBE, "needs the retail executable")
    def test_install_and_repeat(self):
        retail = Path(RETAIL_XBE).read_bytes()
        self.assertEqual(types.status(retail), "retail")
        done, receipt = types.apply(retail)
        self.assertEqual(types.status(done), "applied")
        self.assertEqual(types.apply(done), (done, {"owner": types.OWNER, "already_applied": True, "changed_bytes": 0}))
        both, _ = cap.apply(retail, everyone_practice=False)
        both, _ = types.apply(both)
        self.assertEqual((cap.status(both), types.status(both)), ("applied", "applied"))


@unittest.skipUnless(RETAIL_DISC, "needs the retail disc")
class DiscTests(unittest.TestCase):
    def test_the_memory_model_covers_the_growth(self):
        payload = scenes.read_outer3(RETAIL_DISC)
        others = [m for m in scenes.owners()[0] if m is not types]
        without, _ = scenes.compose(payload, others)
        grown, _ = scenes.compose(payload, [*others, types])
        self.assertLessEqual(len(grown) - len(without), scenes.memory_estimate([types], in_game=False))
        self.assertEqual(scenes.compose(grown, [*others, types])[0], grown)


if __name__ == "__main__":
    unittest.main()
