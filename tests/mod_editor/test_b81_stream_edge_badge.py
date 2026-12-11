"""beta-81 stream-edge-badge: EDGE inside the position badge (Noah 12/5: "redraw" the badges for EDGE).

Fail-first: 13 of the 15 tests fail on 49bf36986 (fix/b81-stream-ui-text, the base of this lane): there the badge tables
keep the retail "DE" through a Studio XBE write and the badge chip draws every label with the chip's full matrix (no
nfl2k5_edge_badge module, no mod_build upgrade).  The other two (every section digest verifies; the wide tables and long
names keep EDGE) are guards that hold on both.

The chip test runs the real flip-chip renderer 0x6C0B0 (mode 2, the position) of the retail executable under Unicorn,
with only the model/scene services and the final 3D text draw hooked, and compares what reaches the draw.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RETAIL_XBE = Path(os.environ.get("NFL2K5_RETAIL_XBE")
                  or "/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/default.xbe")
ROOT = Path(__file__).resolve().parents[2]

ENUM_TABLE, GROUP16_TABLE = 0x4F2710, 0x4F26C8       # entry 16 (DE / EDGE) of the two badge tables
GROUP16_BASE = 0x4F2688


def _text(payload: bytes, va: int) -> str:
    from mod_editor.core import nfl2k5_edge_rename as edge
    off = edge._offset(payload, va)
    end = off
    while payload[end:end + 2] != b"\0\0":
        end += 2
    return payload[off:end].decode("utf-16le")


def _pointer_text(payload: bytes, table_va: int) -> str:
    from mod_editor.core import nfl2k5_edge_rename as edge
    return _text(payload, struct.unpack_from("<I", payload, edge._offset(payload, table_va))[0])


def _renamed() -> bytes:
    from mod_editor.core import nfl2k5_edge_rename as edge
    return edge.apply(RETAIL_XBE.read_bytes())[0]


@unittest.skipUnless(RETAIL_XBE.is_file(), "retail default.xbe not available")
class StudioWriteTests(unittest.TestCase):
    """The Studio's executable writer (nfl2k5_throw_tuning, edge_rename on) puts EDGE in both badge tables and
    condenses the chip; the wide tables keep EDGE as before."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_throw_tuning as tt
        cls.temp = Path(tempfile.mkdtemp(prefix="edge-badge-"))
        target = cls.temp / "default.xbe"
        cls.receipt = tt.write_xbe_copy(RETAIL_XBE, target, edge_rename=True)
        cls.patched = target.read_bytes()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp, ignore_errors=True)

    def test_both_badge_tables_read_edge(self):
        for table in (ENUM_TABLE, GROUP16_TABLE):
            self.assertEqual(_pointer_text(self.patched, table), "EDGE", f"badge table 0x{table:X}")

    def test_the_badge_is_applied_and_recorded(self):
        from mod_editor.core import nfl2k5_edge_badge as badge
        self.assertEqual(badge.status(self.patched), "applied")
        step = self.receipt.get("edge_badge_patch") or {}
        self.assertEqual(step.get("owner"), "s47edge_badge")
        self.assertEqual({row["label"] for row in step.get("edits", [])},
                         {name for name, _va, _size in badge.NAMED_SPANS})

    def test_wide_tables_and_long_names_keep_edge(self):
        for table in (0x4F6928, 0xAAB800, 0xAC2698):
            self.assertEqual(_pointer_text(self.patched, table), "EDGE")
        self.assertIn("Edge Rusher".encode("utf-16le"), self.patched)

    def test_every_section_digest_verifies(self):
        from mod_editor.core import nfl2k5_bump_strength as strength
        for section in strength._sections(self.patched):
            self.assertEqual(section.stored_digest, strength.section_digest(self.patched, section), section.index)


@unittest.skipUnless(RETAIL_XBE.is_file(), "retail default.xbe not available")
class StatusAndUpgradeTests(unittest.TestCase):
    """Discs built before this lane (v0.9, the beta 81 previews: tables already EDGE, chip retail) and the
    stream-ui-text state (tables DE) both read 'retail' and upgrade; anything else is refused."""

    def setUp(self):
        from mod_editor.core import nfl2k5_edge_badge as badge, nfl2k5_edge_rename as edge
        self.badge, self.edge = badge, edge
        self.renamed = _renamed()

    def _with_tables(self, payload: bytes, target: int) -> bytes:
        buf = bytearray(payload)
        for _label, va in self.badge.TABLE_SITES:
            struct.pack_into("<I", buf, self.edge._offset(payload, va), target)
        return bytes(buf)

    def test_ui_text_and_preview_states_upgrade(self):
        for target in (self.badge.RETAIL_DE_VA, self.edge.EDGE_VA):
            payload = self._with_tables(self.renamed, target)
            self.assertEqual(self.badge.status(payload), "retail")
            patched, receipt = self.badge.apply(payload)
            self.assertEqual(self.badge.status(patched), "applied")
            self.assertFalse(receipt["already_applied"])
            again, receipt = self.badge.apply(patched)
            self.assertEqual(again, patched)
            self.assertTrue(receipt["already_applied"])

    def test_no_rename_no_badge(self):
        retail = RETAIL_XBE.read_bytes()
        self.assertFalse(self.badge.wanted(retail))
        with self.assertRaises(self.badge.EdgeBadgeError):
            self.badge.apply(retail)

    def test_foreign_chip_bytes_are_refused(self):
        buf = bytearray(self.renamed)
        buf[self.edge._offset(self.renamed, self.badge.CHIP_VA) + 7] ^= 0xFF
        self.assertEqual(self.badge.status(bytes(buf)), "foreign")
        with self.assertRaises(self.badge.EdgeBadgeError):
            self.badge.apply(bytes(buf))

    def test_mod_build_upgrade_in_place_and_its_guard(self):
        from mod_editor.core import mod_build as mb
        patched, receipt = mb._edge_badge_upgrade(self.renamed)
        self.assertIsNotNone(receipt)
        self.assertEqual(self.badge.status(patched), "applied")
        self.assertEqual(mb._edge_badge_upgrade(patched), (patched, None))           # already applied
        retail = RETAIL_XBE.read_bytes()
        self.assertEqual(mb._edge_badge_upgrade(retail), (retail, None))              # no EDGE rename
        self.assertEqual(mb._edge_badge_upgrade(b"XBEH" + bytes(64)), (b"XBEH" + bytes(64), None))   # reduced image

    def test_the_v09_update_chain_names_the_step(self):
        source = (ROOT / "mod_editor/core/mod_build.py").read_text()
        self.assertIn('@_core_step("edge_badge")\ndef _apply_edge_badge_in_place', source)
        self.assertIn("_apply_edge_badge_in_place(target, receipt, progress)", source)
        self.assertIn("expected, badge_upgrade = _edge_badge_upgrade(expected)", source)
        from mod_editor.core import build_steps
        self.assertIn("edge_badge", build_steps.STEP_LABELS)


class ChipBlockSourceTests(unittest.TestCase):
    """The shipped bytes are the assembled tools/edge_badge/chip_condense.S, the same size as the retail span."""

    def test_block_size_and_condense_factor(self):
        from mod_editor.core import nfl2k5_edge_badge as badge
        self.assertEqual(len(badge.CHIP_BLOCK), 0x6C322 - 0x6C245)
        self.assertEqual(struct.unpack("<f", badge.CHIP_BLOCK[-4:])[0], struct.unpack("<f", struct.pack("<f", 0.55))[0])

    @unittest.skipUnless(shutil.which("as") and shutil.which("ld"), "GNU as/ld not available")
    def test_block_matches_its_source(self):
        from tests.i386_toolchain import gnu_as_elf32
        reason = gnu_as_elf32()   # ELF32 GNU as (Windows MinGW writes PE/COFF and its ld has no elf_i386; macOS has no GNU as)
        if reason:
            self.skipTest(reason)
        result = subprocess.run([sys.executable, str(ROOT / "tools/edge_badge/build.py"), "--check"],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(RETAIL_XBE.is_file(), "retail default.xbe not available")
    def test_retail_span_pin(self):
        import hashlib
        from mod_editor.core import nfl2k5_edge_badge as badge
        retail = RETAIL_XBE.read_bytes()
        span = retail[badge.CHIP_VA - 0x10000:badge.CHIP_END_VA - 0x10000]
        self.assertEqual(hashlib.sha256(span).hexdigest(), badge.CHIP_RETAIL_SHA256)
        # the draw that follows the span is untouched: lea ecx,[esp+0x70]; call 0xF1C70; jmp 0x6C52B
        self.assertEqual(retail[0x6C322 - 0x10000:0x6C330 - 0x10000].hex(), "8d4c2470e845590800e9fb010000")


# ---------------------------------------------------------------------------------------------------------------------
# Unicorn: the real chip renderer, mode 2
# ---------------------------------------------------------------------------------------------------------------------
STACK_TOP = 0xD0080000        # console-like stack (0xD0xxxxxx: negative as a signed value)
SENTINEL = 0x00ABCD00
FAKE = 0x01600000             # fake model, nodes and player
MODEL, LAMBERT, LOGO, NODE, PLAYER, MATRIX = (FAKE + 0x000, FAKE + 0x400, FAKE + 0x800, FAKE + 0xC00,
                                             FAKE + 0x1000, FAKE + 0x1400)
CHIP_MATRIX = (2.0, 0.25, 0.0, 0.0,  -0.5, 3.0, 0.0, 0.0,  0.0, 0.0, 1.5, 0.0,  100.0, 200.0, 5.0, 1.0)


def _run_chip(xbe: bytes, position: int) -> dict:
    """Run 0x6C0B0(mode 2) for a player of ``position``; return what reached the text draw 0xF1C70."""
    from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc
    from unicorn import x86_const as x
    from mod_editor.core.nfl2k5_bump_strength import _sections
    uc = Uc(UC_ARCH_X86, UC_MODE_32)
    uc.mem_map(0, 0x01800000)
    uc.mem_map(STACK_TOP - 0x100000, 0x100000)
    header_size = struct.unpack_from("<I", xbe, 0x108)[0]
    uc.mem_write(0x10000, xbe[:header_size])     # the hosted EDGE string lives in the header (boot-logo bitmap)
    for section in _sections(xbe):
        if section.raw_size:
            uc.mem_write(section.virtual_address, xbe[section.raw_offset:section.raw_offset + section.raw_size])
    # SSE on (CR4.OSFXSR), as on the console
    uc.reg_write(x.UC_X86_REG_CR4, uc.reg_read(x.UC_X86_REG_CR4) | 0x600)
    uc.mem_write(SENTINEL, b"\xc3")
    put = lambda va, value: uc.mem_write(va, struct.pack("<I", value))
    put(0xA84484, MODEL)
    put(MODEL + 0x1C, 0)                       # no material fade loop
    put(MODEL + 0x24, 1)
    put(MODEL + 0x28, NODE)
    uc.mem_write(PLAYER, bytes(0x40))
    uc.mem_write(PLAYER + 0x35, bytes([position]))
    uc.mem_write(MATRIX, struct.pack("<16f", *CHIP_MATRIX))
    seen: dict = {}

    def regs(name):
        return uc.reg_read(getattr(x, "UC_X86_REG_" + name))

    def ret(value=None, pops=0):
        esp = regs("ESP")
        back = struct.unpack("<I", uc.mem_read(esp, 4))[0]
        if value is not None:
            uc.reg_write(x.UC_X86_REG_EAX, value)
        uc.reg_write(x.UC_X86_REG_ESP, esp + 4 + pops)
        uc.reg_write(x.UC_X86_REG_EIP, back)

    def find_node():
        name = bytes(uc.mem_read(regs("EDX"), 8)).decode("utf-16le", "replace")
        ret(LOGO if name.startswith("logo") else LAMBERT)

    def draw():
        style = regs("ECX")
        raw = bytes(uc.mem_read(style, 0x80))
        text_at = regs("EDX")
        text = bytes(uc.mem_read(text_at, 64)).decode("utf-16le").split("\0")[0]
        matrix_at = struct.unpack_from("<I", raw, 0x60)[0]
        seen.update(text=text, style=raw, matrix=struct.unpack("<16f", bytes(uc.mem_read(matrix_at, 64))),
                    matrix_at=matrix_at)
        ret()

    hooks = {0x68FD0: find_node, 0x21930: lambda: ret(0), 0x21970: lambda: ret(0), 0x21900: lambda: ret(0),
             0x21860: lambda: ret(0), 0x37E00: lambda: ret(0), 0x69D10: lambda: ret(0x00C0C0C0),
             0xF1C70: draw}
    uc.hook_add(UC_HOOK_CODE, lambda _uc, address, _size, _user: hooks[address]() if address in hooks else None)
    esp = STACK_TOP - 0x1000
    for value in (struct.unpack("<I", struct.pack("<f", 1.0))[0], MATRIX, 0, SENTINEL):   # alpha, matrix, team, ret
        esp -= 4
        put(esp, value)
    uc.reg_write(x.UC_X86_REG_ESP, esp)
    uc.reg_write(x.UC_X86_REG_ECX, 2)
    uc.reg_write(x.UC_X86_REG_EDX, PLAYER)
    uc.emu_start(0x6C0B0, SENTINEL, count=200000)
    seen["esp_after"] = regs("ESP")
    seen["esp_expected"] = esp + 4 + 0xC
    return seen


def _have_unicorn() -> bool:
    try:
        import unicorn  # noqa: F401
        return True
    except ImportError:
        return False


@unittest.skipUnless(RETAIL_XBE.is_file() and _have_unicorn(), "retail default.xbe or unicorn not available")
class ChipRendererTests(unittest.TestCase):
    """0x6C0B0 mode 2 before (EDGE rename only) and after (rename + badge): every label of one to three characters
    reaches the draw exactly as retail drew it; EDGE reaches it whole, with the chip matrix's x axis at 0.55."""

    @classmethod
    def setUpClass(cls):
        from mod_editor.core import nfl2k5_edge_badge as badge
        cls.badge = badge
        cls.before = _renamed()
        cls.after = badge.apply(cls.before)[0]

    def _labels(self):
        for position in range(17):
            yield position, _pointer_text(self.after, GROUP16_BASE + 4 * position)

    def test_short_labels_draw_exactly_as_retail(self):
        for position, label in self._labels():
            if len(label) >= 4:
                continue
            old, new = _run_chip(self.before, position), _run_chip(self.after, position)
            self.assertEqual(new["text"], label)
            self.assertEqual(old["text"], label)
            self.assertEqual(new["matrix"], old["matrix"], label)
            self.assertEqual(new["matrix"], tuple(struct.unpack("<16f", struct.pack("<16f", *CHIP_MATRIX))))
            # the style the draw reads is byte-identical apart from the matrix pointer (+0x60)
            self.assertEqual(new["style"][:0x60] + new["style"][0x64:], old["style"][:0x60] + old["style"][0x64:], label)
            self.assertEqual(new["esp_after"], new["esp_expected"])

    def test_edge_is_whole_and_condensed(self):
        old, new = _run_chip(self.before, 16), _run_chip(self.after, 16)
        self.assertEqual(old["text"], "DE")                                  # the base: the ui-text fallback
        self.assertEqual(new["text"], "EDGE")
        k = struct.unpack("<f", struct.pack("<f", self.badge.CONDENSE))[0]
        want = list(struct.unpack("<16f", struct.pack("<16f", *CHIP_MATRIX)))
        want[:4] = [struct.unpack("<f", struct.pack("<f", v * k))[0] for v in want[:4]]
        self.assertEqual(list(new["matrix"]), want)
        self.assertEqual(new["matrix"][4:], old["matrix"][4:])               # height, depth and position unchanged
        self.assertEqual(new["style"][:0x60] + new["style"][0x64:], old["style"][:0x60] + old["style"][0x64:])
        self.assertEqual(new["esp_after"], new["esp_expected"])

    def test_the_caller_matrix_is_not_modified(self):
        run = _run_chip(self.after, 16)
        self.assertNotEqual(run["matrix_at"], MATRIX)                         # a stack copy, not the caller's matrix


if __name__ == "__main__":
    unittest.main()
