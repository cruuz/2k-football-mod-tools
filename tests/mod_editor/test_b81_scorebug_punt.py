"""beta-81 stream-ui-text I17a: no "4th & INCHES" over a punt return.

Fail-first: the base runtime let a caught punt fall out of ESPN mode, where retail FC7D0 printed the fourth-down
line during the return.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from mod_editor.core import nfl2k5_scorebug_runtime as owner
from mod_editor.core import nfl2k5_scorebug_sprite as sprite
from mod_editor.core import nfl2k5_scorebug_ingame as scene

NATIVE = (ROOT / "extracted/ESPN NFL 2K5 (USA)/default.xbe").is_file() and importlib.util.find_spec("unicorn") is not None


class PuntDownTests(unittest.TestCase):
    def test_i17a_a_punt_in_phase_four_keeps_the_espn_plate(self):
        source = (ROOT / "tools/scorebug_sprite/runtime.c").read_text()
        at = source.index("NOINLINE static u32 espn_mode(void) {")
        body = source[at:source.index("}", at)]
        self.assertIn("V(0xe602b4)!=4", body)
        self.assertIn("*(volatile u8 *)0xE602BC==6", body,
                      "a punt return still prints retail's fourth-down text")

    @unittest.skipUnless(importlib.util.find_spec("unicorn") is not None, "unicorn is not installed")
    def test_i17a_the_generated_runtime_is_current(self):
        import subprocess
        import sys

        from tests.i386_toolchain import gnu_ld_elf_i386
        reason = gnu_ld_elf_i386("-Oz")   # gcc -m32 freestanding + ld elf_i386 (absent on macOS clang, Windows MinGW)
        if reason:
            self.skipTest(reason)
        result = subprocess.run([sys.executable, "tools/scorebug_sprite/build_runtime.py", "--check"], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PlaycallTailTests(unittest.TestCase):
    def test_i17b_the_second_playcall_hide_points_at_the_owner(self):
        content, labels = owner.code_for(0xE80000, 0xE90000)
        after = owner.tail_bytes(labels)
        self.assertEqual(after[0], 0xE9)
        target = 0xACAC3 + 5 + struct.unpack("<i", after[1:])[0]
        self.assertEqual(target, labels["sprite_playcall_hide"])
        self.assertLess(target, 0xE80000 + len(content))

    @unittest.skipUnless(NATIVE, "pinned USA retail XBE and Unicorn required")
    def test_i17b_a_built_image_retargets_the_tail_jump(self):
        preview = sprite.NativePreview()
        patched = owner.apply(preview.payload)[0]
        self.assertEqual(owner.status(patched), "applied")
        code, data = owner.sites(patched)
        labels = owner.code_for(code["va"], data["va"])[1]
        off = scene.layout.sbpos.va_to_off(patched, 0xACAC3)
        target = 0xACAC3 + 5 + struct.unpack("<i", patched[off + 1:off + 5])[0]
        self.assertEqual(target, labels["sprite_playcall_hide"])


if __name__ == "__main__":
    unittest.main()
