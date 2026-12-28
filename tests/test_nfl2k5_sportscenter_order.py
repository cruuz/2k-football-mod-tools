"""The show's running order (tools/sportscenter_look/step.c) beside the original's 0x28F650, in a small processor: with nothing to wait for both do
the same things in the same frames; a page with photos comes when they are there, two seconds and a half later at the latest."""
import importlib.util
import os
import random
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_sportscenter_code as code

XBE = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION") or ROOT / "extracted") / "ESPN NFL 2K5 (USA)" / "default.xbe"
LIST, PAGES, STUB, STACK, STEP, PRIMETIME = 0xBD8D58, 0x2000000, 0x2010000, 0x2100000, 0x28F650, 0x52E260
words = lambda *values: struct.pack(f"<{len(values)}I", *values)


def machine(new):
    import unicorn
    data, cpu = XBE.read_bytes(), unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
    cpu.mem_map(0x10000, 0x1600000)
    cpu.mem_map(0x2000000, 0x200000)
    base, count, table = (struct.unpack_from("<I", data, at)[0] for at in (0x104, 0x11C, 0x120))
    for index in range(count):
        _flags, va, _virtual, raw, size = struct.unpack_from("<5I", data, table - base + 0x38 * index)
        cpu.mem_write(va, data[raw:raw + size])
    for at, body in code.CODE.items() if new else ():
        cpu.mem_write(at, bytes(body))
    return cpu


def show(new, seed, arrive=None):
    """What a running order of nine places does, frame by frame; ``arrive``: the sixth is Primetime Players, its photos are there from this frame on."""
    import unicorn
    from unicorn import x86_const as x
    chance, cpu, log, frame, life = random.Random(seed), machine(new), [], 0, {}
    for page in range(6):                                                                      # begin, enter, leave, update, draw, skip
        begin, enter, leave, update, skip = (chance.random() < part for part in (.3, .7, .5, .8, .3))
        cpu.mem_write(PAGES + 0x40 * page, words(*(STUB + 0x100 * page + 0x10 * at if there else 0 for at, there in enumerate((begin, enter, leave, update, update, skip)))))
        for at in range(6):
            cpu.mem_write(STUB + 0x100 * page + 0x10 * at, b"\xc2\x04\0" if at == 3 else b"\xc3")
    order = [PAGES + 0x40 * chance.randrange(6) for _ in range(9)]
    if arrive is not None:
        order[4:6] = PAGES, PRIMETIME
        cpu.mem_write(PAGES, words(0, 0, 0, STUB + 0x30, STUB + 0x40, 0))
        for at, body in ((0x2CE2C0, b"\xc3"), (0x2CE300, b"\xc2\x04\0"), (0x42FF0, b"\xc2\x04\0"), (0x449E0, b"\xc2\x04\0"), (0x1164E0, b"\xc3"), (0x116500, b"\xc3"), (0x4A400, b"\xc3")):
            cpu.mem_write(at, body)
        cpu.mem_write(0x2050000, words(0x2051000, 0))
        cpu.mem_write(0x2051006, struct.pack("<H", 55))
    cpu.mem_write(0xC39CC8, b"\x55" * 256)                                                    # what an earlier show kept
    cpu.mem_write(LIST, b"".join(words(page, at if page != PRIMETIME else 0) for at, page in enumerate(order)) + bytes(0x300 - 72) + words(9, 0, 0, 1, 0))

    def service(_cpu, at, _size, _user):
        answer = {0x42FF0: 1, 0x449E0: int(arrive is not None and frame >= arrive), 0x1164E0: 4, 0x116500: 0x2050000}.get(at) if arrive is not None else None
        if at == 0x2CE300:
            log.append((frame, "primetime"))
            answer = 0
        if STUB <= at < STUB + 0x800 and not at & 15:
            page, part = at - STUB >> 8, at >> 4 & 15
            log.append((frame, page, part))
            if part == 3:
                place = struct.unpack("<I", cpu.mem_read(LIST + 0x304, 4))[0]
                life[place] = life.get(place, 0) + 1
                answer = int(life[place] < (page * 7 + place) % 5 + 1)
        if answer is not None:
            cpu.reg_write(x.UC_X86_REG_EAX, answer)
    cpu.hook_add(unicorn.UC_HOOK_CODE, service)
    keep = x.UC_X86_REG_EBX, x.UC_X86_REG_ESI, x.UC_X86_REG_EDI, x.UC_X86_REG_EBP
    for frame in range(400):
        if chance.random() < .15:
            cpu.mem_write(LIST + 0x310, words(1))                                              # A: on to the next
        cpu.mem_write(STACK, struct.pack("<If", STUB + 0xF00, 1 / 60))
        cpu.reg_write(x.UC_X86_REG_ESP, STACK)
        cpu.reg_write(x.UC_X86_REG_ECX, LIST)
        for value, register in enumerate(keep):
            cpu.reg_write(register, value)
        cpu.emu_start(STEP, STUB + 0xF00, count=200000)
        assert cpu.reg_read(x.UC_X86_REG_ESP) == STACK + 8 and [cpu.reg_read(register) for register in keep] == [0, 1, 2, 3]
        more = cpu.reg_read(x.UC_X86_REG_EAX) & 255
        log.append((frame, "more", more, bytes(cpu.mem_read(LIST + 0x300, 20))))
        if not more:
            break
    if new:
        assert not any(cpu.mem_read(0xC39CC8, 256)), "an earlier show's records and clubs are still there"
    return log


@unittest.skipUnless(importlib.util.find_spec("unicorn") and XBE.exists(), "needs unicorn and the original program (NFL2K5_RETAIL_EXTRACTION)")
class Order(unittest.TestCase):
    def test_without_photos_to_wait_for_it_is_the_originals(self):
        for seed in range(40):
            self.assertEqual(show(False, seed), show(True, seed), seed)

    def test_a_page_waits_for_its_photos_and_never_for_ever(self):
        first = lambda arrive: next(row[0] for row in show(True, 5, arrive) if row[1] == "primetime")
        soon = first(0)
        self.assertLess(soon, 20)
        self.assertEqual(first(100), 100)
        self.assertTrue(145 <= first(10 ** 6) - soon <= 156)

    def test_the_card_before_stands_while_a_new_page_waits(self):
        import unicorn
        from unicorn import x86_const as x
        for fresh, leaves, first, expected in ((0, 0, 0, 1), (1, 0, 0, 1), (2, 0, 0, 0), (2, 1, 0, 1), (2, 0, 1, 0)):
            cpu, seen = machine(True), []
            for page in range(2):
                cpu.mem_write(PAGES + 0x40 * page, words(0, 0, STUB if leaves and not page else 0, 0, STUB + 0x100 * page + 0x40, 0))
                cpu.mem_write(STUB + 0x100 * page + 0x40, b"\xc3")
            cpu.mem_write(LIST, words(PAGES, 0, PAGES + 0x40, 0) + bytes(0x2F0) + words(2, 0 if first else 1, 1, 0, 0))
            cpu.mem_write(0xC39EB4, words(fresh))
            cpu.hook_add(unicorn.UC_HOOK_CODE, lambda _cpu, at, _size, _user: seen.append(at - STUB >> 8) if at in (STUB + 0x40, STUB + 0x140) else None)
            cpu.mem_write(STACK, words(STUB + 0xF00))
            cpu.reg_write(x.UC_X86_REG_ESP, STACK)
            cpu.reg_write(x.UC_X86_REG_ECX, LIST)
            cpu.emu_start(0x28F750, STUB + 0xF00, count=1000)
            self.assertEqual(seen, [expected], (fresh, leaves, first))


if __name__ == "__main__":
    unittest.main()
