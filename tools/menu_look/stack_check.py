"""Do our functions leave the stack and the saved registers as the game's own do? For every place where a page of ours stands in the stead of one of the
game's functions (a call, a jump over its head or a pointer).

    python3 tools/menu_look/stack_check.py GAME.xbe WITH_OUR_PAGES.xbe

1. read: every way through both functions to their ends, constant and table jumps followed: the same bytes taken off the stack.
2. run: ours on an emulated processor with the game's functions cut off (each takes off what it takes in the game): the stack pointer, ebx, esi, edi, ebp
   afterwards as before. One question window that left 4 bytes on the stack a picture stopped the game in December 2026; this finds such a thing."""
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
import capstone  # noqa: E402
from mod_editor.core import nfl2k5_menu_areas as areas, nfl2k5_menu_look as menu, nfl2k5_xbe_space as space  # noqa: E402
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402

TEXT = range(0x11000, 0x4E3000)
INSIDE = {0xF1C77: (0xF1C70, bytes.fromhex("6a0068d0000f00"), 8)}               # ours does this start of a game function itself (two pushes, 8 bytes) and goes on here
ARG = 0x41000000                                                             # what the emulated arguments point at


class Program:
    def __init__(self, payload):
        self.image, self.payload, self.known = XbeImage(payload), payload, {}
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.parts = [(s.start, self.image.read(s.start, s.raw_size)) for s in self.image.sections]

    def bytes_at(self, va, size):
        for start, data in self.parts:
            if start <= va < start + len(data):
                return data[va - start:va - start + size]
        return b""

    def word(self, va):
        return int.from_bytes(self.bytes_at(va, 4), "little")

    def ends(self, start):
        """{bytes taken off the stack} over every end that can be reached; "?" = a jump nobody can follow by reading"""
        if start in self.known:
            return self.known[start]
        seen, todo, out = set(), [start], set()
        while todo:
            at, held, last = todo.pop(), {}, ""
            while at not in seen and len(seen) < 60000:
                seen.add(at)
                try:
                    i = next(self.md.disasm(self.bytes_at(at, 16), at, 1))
                except StopIteration:
                    out.add("?")
                    break
                name, ops = i.mnemonic, i.op_str
                if name == "ret":
                    if last.startswith("push 0x"):                          # push place; ret = a jump there
                        todo.append(int(last[5:], 16))
                    else:
                        out.add(int(ops, 0) if ops else 0)
                    break
                if name[0] == "j":
                    if ops.startswith("0x"):
                        todo.append(int(ops, 16))
                    elif ops in held:
                        todo.append(held[ops])
                    elif found := re.search(r"\*4 \+ (0x[0-9a-f]+)\]", ops):
                        table = int(found[1], 16)
                        cases = 0
                        while cases < 256 and self.word(table + 4 * cases) in TEXT:
                            todo.append(self.word(table + 4 * cases))
                            cases += 1
                    elif ops.startswith("dword ptr [0x") and self.word(int(ops[11:-1], 16)) in TEXT:
                        todo.append(self.word(int(ops[11:-1], 16)))
                    else:
                        out.add("?")
                    if name == "jmp":
                        break
                if found := re.fullmatch(r"(e[a-ds][xpi]), (0x[0-9a-f]+)", ops) if name == "mov" else None:
                    held[found[1]] = int(found[2], 16)
                last = f"{name} {ops}"
                at += i.size
        self.known[start] = out
        return out


def places(after):
    base = menu._places(after)[0]
    rows = [("menu_look", *row[1:]) for row in menu.hooks(base)] + [("main_menu_film", *row[1:]) for row in menu.main_menu_hooks(base)] \
        if menu.status(after) == "applied" else []
    return rows + [(key, *row) for key in areas.KEYS for row in areas.places(after, key)]


def pairs(before, after):
    """[(area, place, the game's function, ours)], each pair once"""
    code = [range(r["va"], r["va"] + r["size"]) for r in space.layout(after)["allocations"] if r["kind"] == "code"]
    ours = lambda va: any(va in part for part in code)

    def target(data, va):
        if len(data) >= 5 and data[0] in (0xE8, 0xE9):
            return (va + 5 + struct.unpack("<i", data[1:5])[0]) & 0xFFFFFFFF, data[0]
        return (struct.unpack("<I", data)[0], 0) if len(data) == 4 else (None, 0)

    found = {}
    for key, va, old, new in places(after):
        mine, how = target(new, va)
        if mine is None or not ours(mine):
            continue
        his = va if how == 0xE9 and target(old, va)[1] not in (0xE8, 0xE9) else target(old, va)[0]
        if his in TEXT or ours(his):
            found.setdefault((his, mine), (key, va, his, mine))
    return list(found.values())


def run(before, after, start, takes, limit=3_000_000, *, his=None, ecx=ARG):
    """One call of ours with the game's functions cut off. "" = the stack and the saved registers are as before, else what differs.

    his: the game function ours stands before. Ours may do that function's first instructions itself and go on behind them, inside it: then every
    register and the stack must be what the game's own first instructions leave there, and the game's own end does the rest."""
    import unicorn
    from unicorn import x86_const as x
    image, game = after.image, before
    code = [range(r["va"], r["va"] + r["size"]) for r in space.layout(after.payload)["allocations"] if r["kind"] == "code"]
    cpu, mapped = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32), set()
    head = range(his + 1, his + 16) if his in TEXT and game.bytes_at(his, 3) == b"\x55\x8b\xec" else ()       # push ebp; mov ebp, esp

    def room(address, size=1):
        for part in range(address >> 20, (address + size + 0xFFFFF) >> 20):       # a million bytes at a time: many small pieces are slow
            if part not in mapped:
                mapped.add(part)
                cpu.mem_map(part << 20, 0x100000)

    for section in image.sections:
        room(section.start, section.raw_size)
        cpu.mem_write(section.start, image.read(section.start, section.raw_size))
    stack, stop = 0x40080000, 0x40100000
    room(0x40000000, 0x101000)

    def missing(_cpu, _kind, address, size, _value, _data):
        if len(mapped) > 150:
            return False                                                   # runs through memory: no page of ours does that
        room(address, size)
        return True

    def step(_cpu, address, _size, _data):
        if address == stop or address in head:
            cpu.emu_stop()
        elif address in TEXT and address != start:                          # one of the game's: gone at once, its arguments with it
            sp = cpu.reg_read(x.UC_X86_REG_ESP)
            back = struct.unpack("<I", cpu.mem_read(sp, 4))[0]
            if address in INSIDE and game.bytes_at(INSIDE[address][0], len(INSIDE[address][1])) == INSIDE[address][1]:
                address, _, pushed = INSIDE[address]
                if cpu.mem_read(sp, pushed) != struct.pack("<2I", 0xF00D0, 0):
                    raise ValueError(f"goes on inside {address:#x} without its own pushes")
                sp += pushed
                back = struct.unpack("<I", cpu.mem_read(sp, 4))[0]
            off = game.ends(address) - {"?"}
            if len(off) != 1:
                raise ValueError(f"{address:#x} takes {off} off the stack")
            cpu.reg_write(x.UC_X86_REG_ESP, sp + 4 + off.pop())
            cpu.reg_write(x.UC_X86_REG_EAX, 0)
            cpu.reg_write(x.UC_X86_REG_EIP, back)

    cpu.hook_add(unicorn.UC_HOOK_MEM_UNMAPPED, missing)
    cpu.hook_add(unicorn.UC_HOOK_CODE, step, begin=TEXT[0], end=TEXT[-1])
    cpu.hook_add(unicorn.UC_HOOK_CODE, step, begin=stop, end=stop)
    room(ARG, 0x4000)
    cpu.mem_write(stack, struct.pack("<9I", stop, *[ARG + 0x800] * 8))
    saved = {x.UC_X86_REG_EBX: 0x11111111, x.UC_X86_REG_ESI: 0x22222222, x.UC_X86_REG_EDI: 0x33333333, x.UC_X86_REG_EBP: 0x40090000}
    for register, value in saved.items():
        cpu.reg_write(register, value)
    cpu.reg_write(x.UC_X86_REG_ESP, stack)
    cpu.reg_write(x.UC_X86_REG_ECX, ecx)
    cpu.reg_write(x.UC_X86_REG_EDX, 7)
    cpu.emu_start(start, stop, timeout=4_000_000, count=limit)
    if (behind := cpu.reg_read(x.UC_X86_REG_EIP)) in head:
        return _as_the_games_head(cpu, game, his, behind, stack, {**saved, x.UC_X86_REG_ESP: stack, x.UC_X86_REG_ECX: ecx, x.UC_X86_REG_EDX: 7})
    if cpu.reg_read(x.UC_X86_REG_EIP) != stop:
        return f"did not come back (stands at {cpu.reg_read(x.UC_X86_REG_EIP):#x})"
    moved = cpu.reg_read(x.UC_X86_REG_ESP) - stack - 4
    wrong = [] if moved in takes else [f"the stack moved by {moved}, not {sorted(takes)}"]
    return "; ".join(wrong + [f"{name} is not kept" for name, reg in (("ebx", x.UC_X86_REG_EBX), ("esi", x.UC_X86_REG_ESI), ("edi", x.UC_X86_REG_EDI),
                                                                      ("ebp", x.UC_X86_REG_EBP)) if cpu.reg_read(reg) != saved[reg]])


def _as_the_games_head(cpu, game, his, behind, stack, entry):
    """Ours stands at `behind`, inside the game's function: the game's own instructions from its start to there, run from the same entry, must agree."""
    import unicorn
    from unicorn import x86_const as x
    if behind not in {i.address for i in game.md.disasm(game.bytes_at(his, 32), his)}:
        return f"goes on at {behind:#x}, inside one of the game's instructions"
    own = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
    own.mem_map(his & ~0xFFF, 0x2000)
    own.mem_write(his, game.bytes_at(his, behind - his))
    own.mem_map(stack - 0x1000, 0x2000)
    own.mem_write(stack, bytes(cpu.mem_read(stack, 36)))
    for register, value in entry.items():
        own.reg_write(register, value)
    own.emu_start(his, behind, count=16)
    names = {"esp": x.UC_X86_REG_ESP, "ebx": x.UC_X86_REG_EBX, "esi": x.UC_X86_REG_ESI, "edi": x.UC_X86_REG_EDI, "ebp": x.UC_X86_REG_EBP,
             "ecx": x.UC_X86_REG_ECX, "edx": x.UC_X86_REG_EDX}
    wrong = [f"{name} is not the game's at {behind:#x}" for name, register in names.items() if cpu.reg_read(register) != own.reg_read(register)]
    if not wrong:
        top = own.reg_read(x.UC_X86_REG_ESP)
        pushed = own.reg_read(x.UC_X86_REG_EBP)                                 # the caller's ebp, which the game's own end takes back
        if cpu.mem_read(pushed, 4) != own.mem_read(pushed, 4) or top > pushed:
            wrong = [f"the kept ebp is not on the stack at {behind:#x}"]
    return "; ".join(wrong)


def check(before, after, *, running=True):
    """(how many pairs, [fault], [pair that could not be run and why])"""
    a, b, faults, left = Program(before), Program(after), [], []
    rows = pairs(before, after)
    for key, va, his, mine in rows:
        name = f"{key} {va:#x}: the game's {his:#x}, ours {mine:#x}"
        old, new = (a if his in TEXT else b).ends(his), b.ends(mine)
        if len(old - {"?"}) != 1 or new - {"?"} != old - {"?"}:
            faults.append(f"{name}: {sorted(map(str, old))} against {sorted(map(str, new))} bytes")
            continue
        if running:
            if "-v" in sys.argv:
                print(name, sorted(map(str, old)), flush=True)
            try:
                fault = run(a, b, mine, old - {"?"}, his=his)
            except Exception as exc:  # noqa: BLE001 - a page that needs a real game: reported, not hidden
                left.append(f"{name}: {type(exc).__name__} {str(exc)[:80]}")
                continue
            if fault:
                (left if fault.startswith("did not") else faults).append(f"{name}: {fault}")
    return len(rows), faults, left


if __name__ == "__main__":
    number, bad, open_ = check(*(Path(p).read_bytes() for p in sys.argv[1:3]))
    print(*bad, *(f"NOT RUN {row}" for row in open_), f"{number} pairs, {len(bad)} faults, {len(open_)} not run", sep="\n")
    sys.exit(bool(bad))
