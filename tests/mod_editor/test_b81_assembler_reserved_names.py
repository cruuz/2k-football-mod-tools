"""No constant or label of our assembly sources may carry a word the assembler keeps for itself.

In Intel syntax the GNU assembler gives FAR, NEAR, BYTE, WORD and their like a value of its own. ``.set FAR, 0x70`` is
accepted without a word, but ``[ebp+FAR]`` then means ``[ebp+0xff06]``: the player star of 12/22 wrote 64 KB behind its
frame that way and stopped the game in xbased. The other words (OFFSET, SHORT, MOD, register names) end in an error or in
another operand, so no name may use them either."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.i386_toolchain import gnu_as_elf32, gnu_ld_elf_i386

REPO = Path(__file__).resolve().parents[2]
#: accepted as a constant's name, then silently read as the assembler's own value
SILENT = {"far", "near", "byte", "word", "dword", "fword", "qword", "tbyte", "oword", "mmword", "xmmword", "ymmword", "zmmword"}
OPERATORS = {"short", "offset", "ptr", "flat", "mod", "not", "and", "or", "xor", "shl", "shr", "eq", "ne", "lt", "le", "gt", "ge"}
REGISTERS = {*"al ah ax eax bl bh bx ebx cl ch cx ecx dl dh dx edx si esi di edi bp ebp sp esp cs ds es fs gs ss st eiz riz eip rip".split(),
             *(f"{kind}{n}" for kind in ("cr", "dr", "tr", "mm", "xmm", "ymm", "zmm", "k", "bnd", "tmm") for n in range(8))}
RESERVED = SILENT | OPERATORS | REGISTERS
DEFINITION = re.compile(r"^\s*(?:\.(?:set|equ|equiv|eqv|comm|lcomm|globl|global|extern|macro)\s+([\w.$]+)"
                        r"|([A-Za-z_.$][\w.$]*)\s*(?::(?!:)|==?\s*[^=\s]))", re.I)
SWITCH = re.compile(r"--defsym[=\s\"',]+([A-Za-z_]\w*)")


def names(text: str) -> set[str]:
    """Every name the source defines, comments left out."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), text, flags=re.S)
    out = set()
    for line in text.splitlines():
        for part in re.sub(r"(^|\s)#.*$|//.*$", "", line).split(";"):
            found = DEFINITION.match(part)
            if found:
                out.add(found.group(1) or found.group(2))
    return out


def sources() -> list[Path]:
    return sorted(p for folder in ("tools", "docs", "src") for p in (REPO / folder).rglob("*") if p.suffix in (".S", ".s", ".asm"))


class ReservedNameTests(unittest.TestCase):
    def test_no_assembly_source_defines_a_reserved_word(self):
        found = sources()
        self.assertGreater(len(found), 100)
        wrong = [f"{path.relative_to(REPO)}: {name}" for path in found
                 for name in sorted(names(path.read_text(encoding="utf-8", errors="replace"))) if name.lower() in RESERVED]
        self.assertEqual(wrong, [])

    def test_no_build_script_hands_the_assembler_a_reserved_word(self):
        wrong = [f"{path.relative_to(REPO)}: {name}" for path in sorted((REPO / "tools").rglob("*.py"))
                 for name in SWITCH.findall(path.read_text(encoding="utf-8", errors="replace")) if name.lower() in RESERVED]
        self.assertEqual(wrong, [])

    def test_the_scan_sees_every_form_of_a_definition(self):
        text = ".set FAR, 0x70 /* .set NEAR, 1 */\n.equ Byte, 2\nword = 4\nshort:\n  low: nop; .set mod, 1\n# size:\nfine: mov eax, 1\n"
        self.assertEqual(names(text), {"FAR", "Byte", "word", "short", "low", "mod", "fine"})

    @unittest.skipUnless(sys.platform.startswith("linux"), "the compiler for 32 bit x86 ELF is only demanded on Linux")
    def test_linux_has_the_compiler(self):
        """About 40 files skip where gcc, as or ld cannot build 32 bit ELF. On Linux that must not pass in silence."""
        self.assertEqual([gnu_as_elf32(), gnu_ld_elf_i386()], [None, None])

    @unittest.skipUnless(gnu_as_elf32() is None and shutil.which("objcopy"), "GNU assembler required")
    def test_the_silent_words_are_the_assembler_s_own(self):
        """FARNESS is our number, FAR is not: why this file exists."""
        with tempfile.TemporaryDirectory() as folder:
            def code(name):
                source, obj, out = (Path(folder) / f for f in ("a.s", "a.o", "a.bin"))
                source.write_text(f".intel_syntax noprefix\n.code32\n.set {name}, 0x70\nmov eax, dword ptr [ebp+{name}]\n")
                subprocess.run(["as", "--32", source, "-o", obj], check=True, capture_output=True)
                subprocess.run(["objcopy", "-O", "binary", "-j", ".text", obj, out], check=True)
                return out.read_bytes().hex()
            self.assertEqual(code("FARNESS"), "8b4570")
            for name in sorted(SILENT):
                with self.subTest(name=name):
                    self.assertNotEqual(code(name.upper()), "8b4570")


if __name__ == "__main__":
    unittest.main()
