"""Bounded retail CPU fixtures for TSET allocation, descriptors and GPU commands.

These execute isolated instructions, not the game or a GPU. In particular,
accepting and submitting a one-level format is not a distance-rendering witness.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE", "/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe"))
RETAIL_SHA256 = "73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9"

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import (
        UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESP,
        UC_X86_REG_EIP,
        UC_X86_REG_EBX, UC_X86_REG_ESI,
    )
except ImportError:
    Uc = None


@unittest.skipUnless(Uc is not None and XBE.is_file(), "Private retail default.xbe or Unicorn is absent")
class NativeEquipmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not 0 < XBE.stat().st_size <= 16 * 1024 * 1024:
            raise AssertionError("Equipment native proof requires a bounded retail executable")
        cls.retail = XBE.read_bytes()  # 11.4 MiB executable, never a disc/pack
        if hashlib.sha256(cls.retail).hexdigest() != RETAIL_SHA256:
            raise AssertionError("Equipment native proof requires the pinned retail executable")

    def setUp(self):
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x10000, 0x1600000)
        base = struct.unpack_from("<I", self.retail, 0x104)[0]
        count, table = struct.unpack_from("<II", self.retail, 0x11C)
        for i in range(count):
            _flags, va, _size, raw, rawsize = struct.unpack_from("<5I", self.retail, table - base + i * 0x38)
            if rawsize:
                self.uc.mem_write(va, self.retail[raw:raw + rawsize])
        self.uc.mem_map(0x2000000, 0x400000)
        self.uc.mem_map(0x3000000, 0x20000)
        self.stop = 0x301F000

    def put(self, address, *words):
        self.uc.mem_write(address, struct.pack("<" + "I" * len(words), *words))

    def words(self, address, count=1):
        return struct.unpack("<" + "I" * count, self.uc.mem_read(address, 4 * count))

    def run_native(self, address, *, eax=0, ecx=0, edx=0, args=(), count=20_000):
        stack = 0x3010000
        self.put(stack, self.stop, *args)
        for register, value in ((UC_X86_REG_ESP, stack), (UC_X86_REG_EAX, eax),
                                (UC_X86_REG_ECX, ecx), (UC_X86_REG_EDX, edx)):
            self.uc.reg_write(register, value)
        self.uc.emu_start(address, self.stop, timeout=60_000_000, count=count)
        self.assertEqual(self.uc.reg_read(UC_X86_REG_EIP), self.stop, "Native fixture exhausted its instruction bound")
        return self.uc.reg_read(UC_X86_REG_EAX)

    def test_tset_allocator_uses_grown_wrapper_video_and_scratch(self):
        sizes = []

        def external(uc, address, _size, _data):
            if address not in (0x437D0, 0x48700):
                return
            if address == 0x48700:
                sizes.append(uc.reg_read(UC_X86_REG_EDX))
            uc.reg_write(UC_X86_REG_EAX, 0x2100000)
            esp = uc.reg_read(UC_X86_REG_ESP)
            uc.reg_write(UC_X86_REG_EIP, self.words(esp)[0])
            uc.reg_write(UC_X86_REG_ESP, esp + 4)

        self.uc.hook_add(UC_HOOK_CODE, external)
        for video in (93568, 180992):
            self.put(0x2001000, 0x54455354, 54688, 640, video, 0xFEEDBEEF, 2880, 0, 0)
            self.assertEqual(self.run_native(0x451D0, eax=0x2001000), 1)
            self.assertEqual(sizes[-1], 640 + video + 2880)
            self.assertEqual(self.words(0xB12124)[0], 0x2100000 + 640)

    def test_individual_tset_callbacks_relocate_own_and_sibling_descriptors(self):
        video_base = 0x2100000
        self.put(0xB12124, video_base)
        self.put(0x2000008, 0)
        for number, (pixel, levels) in enumerate(((0, 6), (93568, 6), (180992, 1))):
            record = 0x2000200 + number * 0x24
            descriptor = 0x2001000 + number * 32
            palette = 87360 + number * 1088
            self.put(descriptor, 0, pixel, palette, 0x08800B29 | levels << 16, 0, 0x80000000)
            self.put(record + 0x14, descriptor)
            self.put(record + 0x20, 0x2000000)
            self.assertEqual(self.run_native(0x450B0, ecx=record), 1)
            self.assertEqual(self.words(descriptor, 6),
                             (0, video_base + pixel, video_base + palette,
                              0x08800B29 | levels << 16, 0, 0x80000000))
        self.assertEqual(self.words(0x2000008)[0], 3)
        self.assertEqual(self.words(0x2001004)[0], video_base)  # sibling did not move

    def test_mip_count_one_and_full_count_reach_gpu_format_unchanged(self):
        descriptor, context, material, commands = 0x2001000, 0x2002000, 0x2003000, 0x2200000
        self.put(context + 0xC, commands)
        for count in (1, 3, 4, 5, 6):
            with self.subTest(mip_levels=count):
                packed = 0x08800B29 | count << 16
                self.put(descriptor, 0, 0x2116D80, 0x2115540, packed, 0, 0x80000000)
                self.put(context + 0xC, commands)
                self.run_native(0x31FA0, eax=descriptor, ecx=0, args=(context, material, 0))
                self.assertEqual(self.words(commands, 5),
                                 (0x81B00, 0x2116D80, packed, 0x41B20, 0x2115540))

    def test_misaligned_private_chain_loses_native_direct_use_flag(self):
        descriptor = 0x2001000
        self.put(descriptor, 0, 93569, 87360, 0x08860B29, 0, 0x80000000)
        self.run_native(0x34DF0, ecx=descriptor, edx=0x2100000)
        self.assertEqual(self.words(descriptor + 0x14)[0], 0)

    def test_native_in_place_decoder_accepts_optimal_streams_and_guards(self):
        from mod_editor.core.nfl2k5_equipment_lz import compress_equipment_optimal
        from nfl_txtr import minimum_vc_lz_overlap_scratch

        expected = bytes(range(256)) * 8 + b"aabaaaaabaaaaaababbaaba" * 90
        for bits in (10, 11, 12, 13):
            with self.subTest(offset_bits=bits):
                encoded = compress_equipment_optimal(expected, offset_bits=bits, stream_tag=1,
                                                       max_encoded_size=10000)
                stored = len(encoded) + 256
                scratch = (max(256, minimum_vc_lz_overlap_scratch(encoded, stored, len(expected))) + 15) & ~15
                destination = 0x2100100
                end = destination + len(expected) + scratch
                source = end - stored
                self.uc.mem_write(destination - 32, b"P" * 32)
                self.uc.mem_write(end, b"S" * 32)
                self.uc.mem_write(destination, b"\xA5" * (len(expected) + scratch))
                self.uc.mem_write(source, encoded + bytes(256))
                self.run_native(0x4DC00, ecx=source, edx=destination, count=500_000)
                self.assertEqual(bytes(self.uc.mem_read(destination, len(expected))), expected)
                self.assertEqual(bytes(self.uc.mem_read(destination - 32, 32)), b"P" * 32)
                self.assertEqual(bytes(self.uc.mem_read(end, 32)), b"S" * 32)

    def test_player_shoe_bits_select_local_styles_and_keep_other_equipment_bits(self):
        from mod_editor.core.nfl2k5_roster_records import PlayerRecord

        # Execute the actual selector, not a reimplementation of its masks.
        record = 0x2008000
        original = bytearray(0x54)
        original[0xC] = 0xC0
        player = PlayerRecord.decode(bytes(original))
        player.set("left_shoe", 2)
        player.set("right_shoe", 5)
        edited = player.encode()
        self.assertEqual([i for i, (a, b) in enumerate(zip(original, edited)) if a != b], [0xC])
        self.uc.mem_write(record, edited)
        self.uc.reg_write(UC_X86_REG_EBX, record)
        self.uc.reg_write(UC_X86_REG_EAX, 0)
        self.uc.emu_start(0x8F752, 0x8F768, timeout=1_000_000, count=16)
        self.assertEqual(self.uc.reg_read(UC_X86_REG_EIP), 0x8F768)
        self.assertEqual(self.uc.reg_read(UC_X86_REG_EBX), 2)
        self.assertEqual(self.uc.reg_read(UC_X86_REG_ECX), 5)
        self.assertEqual(bytes(self.uc.mem_read(record + 0xC, 1)), bytes((0xEA,)))

    def test_local_shoe_contexts_reach_material_colour_and_global_relief_slots(self):
        from mod_editor.core.nfl2k5_bump_texture_writer import SHOE_STYLE_BUMPS

        obj, materials = 0x2004000, 0x2005000
        self.put(obj + 0x1C, 2, materials)
        self.uc.mem_write(0xB6531C, bytes((0, 1)))
        self.put(0xBA2F18, 1)
        self.put(0xBA2F24, 0x2220000)  # separate global specular-map sentinel
        lookups = []
        bump_pointers = {self.words(0x4EEDF8 + i * 4)[0]: i for i in range(16, 23)}

        def external(uc, address, _size, _data):
            if address != 0x449E0:
                return
            esp = uc.reg_read(UC_X86_REG_ESP)
            context = uc.reg_read(UC_X86_REG_ECX)
            name = self.words(esp + 4)[0]
            lookups.append(context)
            if name in bump_pointers:
                value = 0 if context else 0x2230000 + bump_pointers[name] * 128
            else:
                value = 0x2210000 + (0 if context == 0 else context & 0xFFFF)
            uc.reg_write(UC_X86_REG_EAX, value)
            uc.reg_write(UC_X86_REG_EIP, self.words(esp)[0])
            uc.reg_write(UC_X86_REG_ESP, esp + 8)

        self.uc.hook_add(UC_HOOK_CODE, external)
        for team in (0, 1):
            for style in range(6):
                row, bump_index = self.words(0x4EF7C0 + style * 8, 2)
                name, local = self.words(0x4EEAF8 + row * 8, 2)
                self.uc.reg_write(UC_X86_REG_ESI, name)
                colour = self.run_native(0x8E580, eax=local, args=(team,))
                self.assertEqual(lookups[-1], self.words(0x4EEACC + team * 4)[0] if local else 0)
                bump_name_ptr = self.words(0x4EEDF8 + bump_index * 4)[0]
                raw = bytes(self.uc.mem_read(bump_name_ptr, 32))
                self.assertEqual(raw.decode("utf-16le").split("\0")[0], SHOE_STYLE_BUMPS[style])
                self.put(0xB65428 + (team * 96 + row) * 4, colour)
                self.uc.reg_write(UC_X86_REG_ESI, bump_name_ptr)
                relief = self.run_native(0x8E580, eax=1, args=(team,))
                self.assertEqual(lookups[-2:], [self.words(0x4EEACC + team * 4)[0], 0])
                self.put(0xB65A28 + (team * 28 + bump_index) * 4, relief)
                self.uc.reg_write(UC_X86_REG_ESI, obj)
                # Cache axes are mud * 192 + team * 96; EAX is mud.
                self.run_native(0x8EF20, eax=0, args=(0, 0, 1, style, team))
                self.assertEqual(self.words(materials + 0x30)[0], colour)
                self.assertEqual(self.words(materials + 128 + 0x30)[0], colour)
                self.assertEqual(self.words(materials + 0x38)[0], relief)
                self.assertEqual(self.words(materials + 0x34)[0], 0x2220000)


if __name__ == "__main__":
    unittest.main()
