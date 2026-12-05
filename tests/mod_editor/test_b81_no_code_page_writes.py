"""Static gate: native templates never write data into a page holding code.

Noah's 12/3 rule (stream-yards finding): a data write into a 4 KiB page that
also holds running code corrupts TCG execution.  New native code must use the
stack or a data-only page.  This gate scans the lane's assembly sources for
absolute memory destinations and fails if one lands in the loaded executable
image (the XBE's code pages).
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = (
    ROOT / "tools/nfl2k5_franchise_autosave.S",
    ROOT / "tools/injured_reserve/stubs.S",
    ROOT / "docs/mod_editor/nfl2k5_front_office_ledger.S",   # b81 FIX-FIRST I12
    ROOT / "docs/mod_editor/nfl2k5_front_office_depth.S",    # b81 FIX-FIRST I07
    ROOT / "docs/mod_editor/nfl2k5_front_office_injuries.S", # b81 review D3 (writes nothing)
)
# The XBE loads at 0x10000 and its executable image ends below the data pages.
CODE_LO = 0x00010000
CODE_HI = 0x004E0000
# Intel syntax (every source above says .intel_syntax): the destination is the FIRST operand. A write instruction
# whose first operand is a memory reference with an absolute displacement ([0xADDR], [reg*4+0xADDR], ...) names that
# address. (The first version of this gate read the LAST operand, the source, so it flagged "mov eax, 0xC4BE0" and
# never saw a real destination.)
WRITE = re.compile(r"^\s*(?:mov|movs?[bwd]|stos[bwd]|add|sub|and|or|xor|inc|dec|not|neg|shl|shr|sar|fst|fstp|fistp)\s+"
                   r"(?:(?:byte|word|dword|qword)\s+ptr\s+)?\[([^\]]*)\]", re.MULTILINE | re.IGNORECASE)
ABSOLUTE = re.compile(r"0x([0-9a-fA-F]{5,8})")


def memory_destinations(text: str) -> list[int]:
    out = []
    for m in WRITE.finditer(text):
        out += [int(h, 16) for h in ABSOLUTE.findall(m.group(1))]
    return out


class NoCodePageWritesTests(unittest.TestCase):
    def test_the_gate_sees_the_writes_it_checks(self):
        # A synthetic write into .text is rejected by the same range rule.
        self.assertEqual(memory_destinations(" mov dword ptr [0x00016BD1], eax\n"), [0x00016BD1])
        self.assertEqual(memory_destinations(" mov eax, 0xC4BE0\n mov eax, dword ptr [0x00016BD1]\n"), [])
        self.assertTrue(CODE_LO <= 0x00016BD1 < CODE_HI)

    def test_lane_templates_have_no_absolute_write_into_code(self):
        seen = 0
        for path in SOURCES:
            text = path.read_text()
            for address in memory_destinations(text):
                seen += 1
                self.assertFalse(CODE_LO <= address < CODE_HI,
                                 f"{path.name} writes data at code address {address:#x}")
        self.assertGreater(seen, 0, "the gate found no absolute writes to check")


if __name__ == "__main__":
    unittest.main()
