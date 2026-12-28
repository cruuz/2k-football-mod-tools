"""No area of the finished program may write into a code place: page state, .data and .bss belong into the data places.

A build that takes a zero block for code gives it an address inside the code; the page then writes over its own program and
the game stops at the first opening (player card on the common program, 12/24). Reading the program finds that for every
owner at once, without running it.

What it covers: every instruction in an owner's code place that writes to an address given in the instruction itself, with
or without an index. What it does NOT cover: a write through a pointer that came from a register or from memory; for that
an area's offline run uses ``guard`` below.
"""
import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage

ROOT = Path(__file__).resolve().parents[2]


# Owners that name a data page inside their own place in their build script: (first, end) from the start of the place.
DATA_PAGES = {"nfl2k5_sim_qb_injuries": (0x2000, 0x3000)}       # tools/qb_sim_injuries/build.py, DATA_PAGE_START


def places(payload):
    """[(owner, first, end)] of all code places."""
    return [(r["owner"], r["va"], r["va"] + r["size"]) for r in space.layout(payload)["allocations"] if r["kind"] == "code"]


def writes_into_code(payload):
    """[(owner, address of the instruction, its text, owner of the place it writes to)]. Cells that are empty in the file
    are room an older owner keeps for its own counters inside its place; a cell with bytes in it is program or fixed data."""
    import capstone
    from capstone import x86
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail, md.skipdata = True, True
    image, rows, found = XbeImage(payload), places(payload), []
    low, high = min(r[1] for r in rows), max(r[2] for r in rows)
    for owner, first, end in rows:
        code = image.read(first, end - first)
        for i in md.disasm(code, first):
            if not i.id:
                continue
            for o in i.operands:
                at = o.mem.disp & 0xFFFFFFFF if o.type == x86.X86_OP_MEM else 0
                if not (low <= at < high and o.access & capstone.CS_AC_WRITE):
                    continue
                for name, a, b in rows:
                    page = DATA_PAGES.get(name, (0, 0))
                    if a <= at < b and not page[0] <= at - a < page[1] and any(image.read(at, min(o.size, b - at))):
                        found.append((owner, i.address, f"{i.mnemonic} {i.op_str}", name))
    return found


def guard(uc, payload, found):
    """For an area's offline run in Unicorn: every write into any code place is added to `found`. Call it after the program is loaded."""
    import unicorn
    from unicorn import x86_const as r
    for owner, first, end in places(payload):                      # the older owners' own cells are reported too
        uc.hook_add(unicorn.UC_HOOK_MEM_WRITE,
                    lambda u, access, at, size, value, name: found.append((name, u.reg_read(r.UC_X86_REG_EIP), at)), owner, first, end - 1)


@unittest.skipUnless(importlib.util.find_spec("capstone"), "needs capstone")
class CodePlaces(unittest.TestCase):
    def test_the_check_finds_the_fault(self):
        """A write planted over an owner's first code bytes must be found, or the check below proves nothing."""
        path = os.getenv("NFL2K5_COMMON_XBE")
        if not path:
            self.skipTest("NFL2K5_COMMON_XBE: the executable of a finished disc with every area")
        data = bytearray(Path(path).read_bytes())
        image, rows = XbeImage(bytes(data)), places(bytes(data))
        owner, first, _ = next(r for r in rows if r[0] == "nfl2k5_player_card")
        at = image.offset(first)
        data[at:at + 10] = b"\xc7\x05" + (first + 0x20).to_bytes(4, "little") + bytes(4)      # mov dword ptr [first + 0x20], 0
        with mock.patch.object(sys.modules[__name__], "places", lambda _: rows):
            self.assertIn((owner, first), [(a, b) for a, b, _, _ in writes_into_code(bytes(data))])

    def test_nobody_writes_into_code(self):
        path = os.getenv("NFL2K5_COMMON_XBE")
        if not path:
            self.skipTest("NFL2K5_COMMON_XBE: the executable of a finished disc with every area")
        payload = Path(path).read_bytes()
        rows = [(a, hex(b), c, d) for a, b, c, d in writes_into_code(payload)]
        # The hair pieces of beta 81 count in a word of their own page, nobody's code (read on 12/24).
        # Create and the rest pages put their own page into MyCareer's page records when the program starts, only over the value they expect.
        hooks = {("nfl2k5_create_pages", 0x14C88C8), ("nfl2k5_create_pages", 0x14C890C), ("nfl2k5_rest_pages", 0x14C896C), ("nfl2k5_rest_pages", 0x14C3EEC)}
        image, own = XbeImage(payload), {name: (a, b) for name, a, b in places(payload)}

        def known(row):
            owner, at, text, target = row
            if owner == target == "nfl2k5_hair_pieces":
                return True
            if target == "nfl2k5_my_career_home":
                return any(owner == name and text.startswith(f"mov dword ptr [{hex(record)}], ") for name, record in hooks)
            if text.startswith("add byte ptr [eax + ") and owner == target:       # the first line of a table of addresses, never run
                table = int(at, 16) + 2                                            # 00 90 <address>: two filler bytes, then the table
                first, end = own[owner]
                return table % 4 == 0 and all(first <= int.from_bytes(image.read(table + 4 * k, 4), "little") < end for k in range(4))
            # one place in MyCareer's packed menu files, which stand behind its last text ("Aggress."), read as an instruction
            return row == ("nfl2k5_my_career", "0x14eaf39", "mov byte ptr [eax + ebp*2 + 0x1588400], cl", "nfl2k5_menu_look")
        self.assertEqual([], [row for row in rows if not known(row)])


if __name__ == "__main__":
    unittest.main()
