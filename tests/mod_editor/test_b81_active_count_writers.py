"""b81 SS3 (review I3, sim-speed LATER item 3): every writer of a club's active count keeps it at or below 65.

The count is the byte at club +0x11C. Slots 0..64 (+0x000..+0x103) are the club's player pointers, so the readers that
walk ((u8 **)team)[i] for i < count (rank_club, the pace page, league_has_olb, the economy's raw walk at runtime.c
"q[0x25] &= 31") would read, and the economy would write through, club +0x104.. (the name pointers) if a count ever
passed 65. The static audit lists every writer and why it stays within 65; these tests pin that list so a new writer
cannot appear without being audited:

* retail executable: the byte writes to [reg + 0x11C] in .text are exactly the fifteen audited sites. The three adds
  (0xC3EE0, 0xC4090, 0x34AAE0) refuse at 65; the two removes run only on a found index; four plain setters have no
  caller at all. The retail draft and every other add path (trades, signings, the offseason) reach the count only
  through those guarded adds;
* native sources (tools/: C, headers and assembly): every statement that writes the count is in ``NATIVE`` with the
  bound that holds it;
* the roster arena's own ``ps_export`` (``B(t,ACTIVE)+=reserves`` with up to 70 slots a club) is the one writer that
  could pass 65; it is dead code (the arena installs ``arena_export`` in its place), and stays unreferenced;
* machine code held in mod_editor/core (assembled in Python with ``_Asm``, or compiled code kept as hex or bytes):
  every module whose constants hold a byte write to [reg + 0x11C] is in ``CORE_WRITERS`` with its exact write set and
  the bound that holds it (b81 SS3 review F1: the tools/ scan could not see nfl2k5_practice_reserves.py's
  ``add byte [ebx+0x11C], al``, nor a planted unbounded ``inc``);
* a standard build (env ``NFL2K5_B81_COUNT_WRITERS_XBE``, else ``NFL2K5_B81_KP_IMAGE_XBE``): every count write in its
  game code is a retail site or lies inside the compiled code of an audited owner.

Fixtures come only from the environment (copyrighted game data, never in the repository): NFL2K5_RETAIL_XBE.
"""
from __future__ import annotations

import ast
from collections import Counter
import os
from pathlib import Path
import re
import struct
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "mod_editor" / "core"

#: retail .text byte writes to [reg + 0x11C]: address -> (instruction bytes, why the count stays within 65)
RETAIL_SITES = {
    0x0BECC0: ("88811c010000", "setter 0xBECC0 (mov [ecx+0x11C], al; ret): no caller"),
    0x0C0DC8: ("88821c010000", "0xC0B90 copies the count of another club record (bounded source)"),
    0x0C1120: ("88961c010000", "club record copy (bounded source)"),
    0x0C22D6: ("c6861c01000000", "0xC22A0 clears the club: 0"),
    0x0C2325: ("88861c010000", "0xC2300 clears the club: al is 0 (0xBFF90 leaves eax alone)"),
    0x0C3AB1: ("88901c010000", "remove 0xC3A90: count - 1 for an index below the count (only caller: 0xC3ED2)"),
    0x0C3EF3: ("fe811c010000", "add 0xC3EE0: refuses at 65 (cmp al, 0x41; jb)"),
    0x0C40AB: ("fe811c010000", "add 0xC4090: refuses at 65 (cmp al, 0x41; jb)"),
    0x0C40C2: ("c6811c01000000", "0xC40C0 clears the club: 0"),
    0x241870: ("88811c010000", "setter 0x241870: no caller"),
    0x241CEC: ("889e1c010000", "club construction: bl is 0"),
    0x34A390: ("88811c010000", "setter 0x34A390: no caller"),
    0x34A3A0: ("fe801c010000", "increment 0x34A3A0: no caller"),
    0x34AA75: ("88961c010000", "remove 0x34AA30: count - 1 after a match (the count is at least 1)"),
    0x34AB04: ("fe871c010000", "add 0x34AAE0: makes room at 65, then adds only below 65"),
}
#: the guards in front of the three adds (address -> bytes) and the remove's only caller (index search, then jmp)
RETAIL_GUARDS = {
    0x0C3EE0: "8a811c0100003c417203",                # mov al, [ecx+0x11C]; cmp al, 0x41; jb
    0x0C4098: "8a811c0100003c417203",
    0x34AAF1: "0fb6871c01000083f8417d0d",            # movzx eax, [edi+0x11C]; cmp eax, 0x41; jge
    0x0C3ECA: "3bce5e7c0333c0c3e9b9fbffff",          # cmp ecx, esi (found index < count); jl -> jmp 0xC3A90
    0x0C3A90: "0fb6901c0100003bca7c03",              # movzx edx, [eax+0x11C]; cmp ecx, edx; jl
}
UNREFERENCED = (0x0BECC0, 0x241870, 0x34A390, 0x34A3A0)

#: native source statements that write the count: (path, statement) -> the bound
NATIVE = {
    ("tools/cpu_trades/trades.c", "B(team + 0x11C) -= victim != 0;"):
        "accept (TR5): temporarily decrements a club's count (checked <= 65 at entry, >= 1 when victim != 0) by 1 for read-only evaluate()",
    ("tools/cpu_trades/trades.c", "B(team + 0x11C) += victim != 0;"):
        "accept (TR5): restores the exact count decremented two lines above (never exceeds prior count <= 65)",
    ("tools/franchise_ownership/load.h", "--club[0x11C];"):
        "load_remove_slot: removes an active slot below the count (decrement)",
    ("tools/nfl2k5_historic_teams_quick_game.S", "mov byte ptr [ebx+ACTIVE], 0"):
        "an emptied created-team slot: 0",
    ("tools/nfl2k5_historic_teams_quick_game.S",
     "mov byte ptr [ebx+ACTIVE], 0 /* an empty created-team slot, hidden from every list */"):
        "an emptied created-team slot: 0",
    ("tools/practice_squad/runtime.c", "U32(t,4*a)=(u32)p; ++B(t,ACTIVE); return 1;"):
        "insert: refuses at a >= 65 and when active + reserves would pass 65",
    ("tools/practice_squad/runtime.c",
     "for(j=0;j<n;j++) { active[j]=B(teams[j],ACTIVE); B(teams[j],ACTIVE)+=reserves[j]; metadata(teams[j],saved[j],0); }"):
        "ps_export view: reserve_count() refuses active + reserves > 65 on the 65-slot layout",
    ("tools/practice_squad/runtime.c", "B(teams[j],ACTIVE)=active[j]; metadata(teams[j],saved[j],1);"):
        "restores the value read before (at most 65)",
    ("tools/practice_squad/runtime.c", "B(dest,ACTIVE)=active[j]; metadata(dest,saved[j],1); }"):
        "the export's copy of that value",
    ("tools/practice_squad/runtime.c", "B(team,ACTIVE)=n; metadata(team,meta,0);"):
        "ps_import: n > 65 refused",
    ("tools/practice_squad/runtime.c", "B(team,ACTIVE)=active; metadata(team,meta,1);"):
        "restores the value read before (reserve_count() refused more than 65)",
    ("tools/practice_squad/runtime.c", "if(result) { B(dst,ACTIVE)=active; metadata(dst,meta,1); }"):
        "the same value on the imported club",
    ("tools/mycareer_home/moves.c", "W(from,4*i)=(u32)p; from[0x11c]++;"):
        "Request Trade / Release, both adds refused: back into the club he was just taken from, only below 65",
    ("tools/roster_arena/lifecycle.h", "B(t,ACTIVE)=n; B(t,RSV_VERSION)=B(t,RSV_COUNT)=B(t,RSV_MAGIC)=0;"):
        "arena_stage: n is capped at 65",
    ("tools/roster_arena/runtime.c", "put_slot(t,a,(u32)p); ++B(t,ACTIVE);"):
        "arena insert: refuses at a >= 65",
    ("tools/roster_arena/runtime.c", "B(team,ACTIVE)=n; metadata(team,meta,0);"):
        "arena ps_import: n > 65 refused (arena_import splits a larger club into batches of at most 65)",
    ("tools/roster_arena/runtime.c", "B(team,ACTIVE)=active; metadata(team,meta,1);"):
        "restores the value read before (at most 65)",
    ("tools/roster_arena/runtime.c", "if(result) { B(dst,ACTIVE)=active; metadata(dst,meta,1); }"):
        "the same value on the imported club",
    ("tools/roster_arena/transport.h", "B(dest,ACTIVE)=B(teams[j],ACTIVE); B(dest,RSV_VERSION)=2;"):
        "arena_export: copies a live club's count (at most 65; reserve_count() refuses more)",
    ("tools/roster_arena/transport.h", "U32(src,0)=first; B(team,ACTIVE)=first;"):
        "arena_import: first = min(n, 65)",
    ("tools/roster_arena/transport.h", "B(proxy,ACTIVE)=B(proxy,RSV_VERSION)=B(proxy,RSV_COUNT)=B(proxy,RSV_MAGIC)=0;"):
        "a scratch club: 0",
    ("tools/roster_arena/transport.h", "zero(team,260); B(team,ACTIVE)=n-first;"):
        "the second batch: n - first <= 70 - 65",
    ("tools/roster_arena/transport.h", "B(dst,ACTIVE)=a; set_count(dst,reserves);"):
        "arena_import: a > 65 refused before",
}

_REMOVE = "RETAIL_REMOVE / PATCHED_REMOVE"
#: mod_editor/core modules whose constants hold a byte write to [reg + 0x11C] (scan: ``core_writes``):
#: module -> ({(mnemonic, operands): how many}, why the count stays within 65)
CORE_WRITERS = {
    "nfl2k5_cpu_trades_code.py": (
        {("mov", "byte ptr [ebx + 0x11c], dl"): 1, ("mov", "byte ptr [ebx + 0x11c], al"): 1},
        "compiled tools/cpu_trades/trades.c accept() (TR5): temporarily subtracts (victim != 0) before read-only "
        "evaluate() and immediately adds it back; club count was checked <= 65 before entry"),
    "nfl2k5_cpu_trades_code_b81_ledger.py": (      # b81 stream-yards W^X: frozen ledger (9ae8a19c9) template
        {("mov", "byte ptr [ebx + 0x11c], dl"): 1, ("mov", "byte ptr [ebx + 0x11c], al"): 1},
        "frozen copy of the 9ae8a19c9 trades page (recognised and upgraded in place): the same accept() pair"),
    "nfl2k5_depth_locks.py": (
        {("mov", "byte ptr [eax + 0x11c], dl"): 1, ("dec", "byte ptr [eax + 0x11c]"): 1},
        f"{_REMOVE}: the retail remove 0xC3A90's own bytes (kept to recognise it; retail site 0xC3AB1) and the same "
        "remove rewritten with the locks: still count - 1, reached only after the index check (0xC3ECA)"),
    "nfl2k5_franchise_ownership_code.py": (
        {("dec", "byte ptr [eax + 0x11c]"): 1},
        "compiled tools/franchise_ownership/load.h load_remove_slot (--club[0x11C]): removes a slot below the count"),
    "nfl2k5_franchise_ownership_code_b81_prev.py": (
        {("dec", "byte ptr [eax + 0x11c]"): 1},
        "the previous revision of that compiled code, kept to recognise and upgrade it in place"),
    "nfl2k5_historic_teams_quick_game_code.py": (
        {("mov", "byte ptr [ebx + 0x11c], 0"): 2},
        "the two 'mov byte ptr [ebx+ACTIVE], 0' of tools/nfl2k5_historic_teams_quick_game.S: an emptied slot, 0"),
    "nfl2k5_historic_teams_quick_game_code_b778.py": (
        {("mov", "byte ptr [ebx + 0x11c], 0"): 2},
        "the beta 78 revision of that code (recognised and upgraded in place): 0"),
    "nfl2k5_history_screen_code.py": (
        {("mov", "byte ptr [esp + eax + 0x11c], dl"): 1},
        "a stack buffer of the history screen ([esp + eax + 0x11C]), not a club"),
    "nfl2k5_history_screen_code_b780.py": (
        {("mov", "byte ptr [esp + eax + 0x11c], dl"): 1},
        "the beta 780 revision: the same stack buffer"),
    "nfl2k5_my_career_home_code.py": (
        {("inc", "byte ptr [esi + 0x11c]"): 1},
        "compiled tools/mycareer_home/moves.c: the direct way back into his old club, behind its 'count < 65'"),
    "nfl2k5_practice_reserves.py": (
        {("add", "byte ptr [ebx + 0x11c], al"): 1, ("mov", "byte ptr [ebx + 0x11c], 0x41"): 1},
        "Franchise Free Practice staging (replaces retail 0x61730): adds reserve_count() to the disposable GAME COPY's "
        "count. reserve_count (tools/practice_squad/runtime.c) returns -1 when active + reserves > 65 and the "
        "staging skips on <= 0, so the copy holds at most 65. Live only in builds without the roster arena growth "
        "(there 0x61730 jumps into arena_stage, which caps n at 65). The mov is the cap itself: 65"),
    "nfl2k5_practice_squad_runtime.py": (
        {("mov", "byte ptr [edx + 0x11c], al"): 2, ("mov", "byte ptr [ecx + 0x11c], al"): 1,
         ("mov", "byte ptr [eax + 0x11c], dl"): 1, ("mov", "byte ptr [eax + 0x11c], cl"): 2,
         ("inc", "byte ptr [ebx + 0x11c]"): 1},
        "compiled tools/practice_squad/runtime.c: the seven practice-squad statements in NATIVE"),
    "nfl2k5_qb_room_code.py": (
        {("or", "byte ptr [0x11c], al"): 1},
        "decode artifact: the bytes are 'mov eax, [esp+8]; add eax, 0x11C' (an address, not a store); absolute"),
    "nfl2k5_qb_room_code_b81_383.py": ({("or", "byte ptr [0x11c], al"): 1}, "the same artifact, earlier revision"),
    "nfl2k5_qb_room_code_b81_d1d2.py": ({("add", "byte ptr [0x11c], al"): 1}, "the same artifact, earlier revision"),
    "nfl2k5_qb_room_code_b81_f1.py": ({("or", "byte ptr [0x11c], al"): 1}, "the same artifact, earlier revision (qb2)"),
    "nfl2k5_qb_room_code_b81_floor.py": ({("add", "byte ptr [0x11c], al"): 1}, "the same artifact, earlier revision"),
    "nfl2k5_qb_room_code_b81_floor_review.py": (
        {("add", "byte ptr [0x11c], al"): 1}, "the same artifact, earlier revision"),
    "nfl2k5_qb_room_code_b81_r1bonus.py": (         # b81 stream-yards W^X: frozen 9ae8a19c9 room page
        {("or", "byte ptr [0x11c], al"): 1}, "the same artifact, earlier revision (9ae8a19c9 preview)"),
    "nfl2k5_roster_arena_code.py": (
        {("inc", "byte ptr [ebx + 0x11c]"): 2, ("mov", "byte ptr [esi + 0x11c], al"): 6,
         ("mov", "byte ptr [ecx + 0x11c], al"): 4, ("mov", "byte ptr [edi + 0x11c], bl"): 2,
         ("mov", "byte ptr [ebx + 0x11c], al"): 4},
        "compiled tools/roster_arena, twice (CODE and CAPACITY_CODE, 9 stores each; dead ps_export was deleted by "
        "job/b81-squads): the arena statements in NATIVE"),
    "nfl2k5_roster_arena_code_b78.py": (
        {("inc", "byte ptr [ebx + 0x11c]"): 1, ("mov", "byte ptr [eax + 0x11c], dl"): 1,
         ("mov", "byte ptr [eax + 0x11c], cl"): 2, ("mov", "byte ptr [esi + 0x11c], al"): 3,
         ("mov", "byte ptr [ecx + 0x11c], al"): 2, ("mov", "byte ptr [edi + 0x11c], bl"): 1,
         ("mov", "byte ptr [ebx + 0x11c], al"): 2},
        "frozen beta 78 arena code (recognised and upgraded in place): the same 12 stores"),
}
#: modules another beta 81 branch adds: checked only when present, so this file needs no edit when that branch merges
LATER_MODULES = {
    "nfl2k5_roster_arena_code_b81.py": (            # job/b81-squads (73ebbe665): the frozen pre-squads capacity arena
        {("inc", "byte ptr [ebx + 0x11c]"): 2, ("mov", "byte ptr [eax + 0x11c], dl"): 1,
         ("mov", "byte ptr [eax + 0x11c], cl"): 2, ("mov", "byte ptr [esi + 0x11c], al"): 6,
         ("mov", "byte ptr [ecx + 0x11c], al"): 4, ("mov", "byte ptr [edi + 0x11c], bl"): 2,
         ("mov", "byte ptr [ebx + 0x11c], al"): 4},
        "two frozen copies of the capacity arena, both recognised and upgraded in place: the one before the squads with "
        "beta 78's 12 stores, and the preview of 12/2 with the 9 stores of today's CAPACITY_CODE"),
}

NUM = r"0x0*11[cC]u?"


def _names(text: str) -> set[str]:
    out = set()
    for pattern in (r"#define\s+(\w+)\s+\(?" + NUM + r"\)?\b", r"\.(?:set|equ)\s+(\w+)\s*,\s*" + NUM + r"\b"):
        out.update(m[1] for m in re.finditer(pattern, text))
    return out


def _patterns(names: set[str]) -> list[re.Pattern]:
    k = "(?:" + "|".join([NUM, *sorted(names)]) + ")"
    write = r"(?:=(?!=)|\+\+|--|[-+|&^]=)"
    return [
        re.compile(rf"\[\s*{k}\s*\]\s*{write}"),                                   # x[0x11C] = / ++ / +=
        re.compile(rf"(?:\+\+|--)\s*\w+\s*\[\s*{k}\s*\]"),                          # --club[0x11C]
        re.compile(rf"\bB\(\s*[^,()]+\s*,\s*{k}\s*\)\s*{write}"),                   # B(t,ACTIVE) = / +=
        re.compile(rf"(?:\+\+|--)\s*B\(\s*[^,()]+\s*,\s*{k}\s*\)"),                 # ++B(t,ACTIVE)
        re.compile(rf"\bB\(\s*[^()]*\+\s*{k}\s*\)\s*{write}"),                      # B(team + 0x11C) =
        re.compile(rf"(?i)\b(?:mov|inc|dec|add|sub|or|and|xor|adc|sbb|neg|not|xchg|set\w+)\s+"
                   rf"(?:byte\s+ptr\s+)?\[[^\]]*\+\s*{k}\s*\]"),                    # Intel syntax, destination first
        re.compile(rf"(?i)\b(?:movb|incb|decb|addb|subb|orb|andb|xorb|negb|notb)\s+(?:[^,]*,\s*)?{k}\s*\("),  # AT&T
    ]


def native_writers(root: Path = ROOT) -> set[tuple[str, str]]:
    """(path, statement with single spaces) of every source line in tools/ that writes the count byte. A name defined
    as 0x11C in any source of a folder counts for the whole folder (headers use their runtime's #define)."""
    files = [p for p in sorted((root / "tools").rglob("*"))
             if p.suffix in (".c", ".h", ".S", ".s", ".inc") and "vendor" not in p.parts and p.is_file()]
    names: dict[Path, set[str]] = {}
    for path in files:
        names.setdefault(path.parent, set()).update(_names(path.read_text(encoding="utf-8", errors="replace")))
    found = set()
    for path in files:
        patterns = _patterns(names[path.parent])
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if any(p.search(line) for p in patterns):
                found.add((path.relative_to(root).as_posix(), " ".join(line.split())))
    return found


def count_writes(blob: bytes, base: int) -> dict[int, tuple[str, str, str]]:
    """address -> (mnemonic, operands, bytes) for every byte write to [regs + 0x11C] in ``blob``: each 1C 01 00 00
    displacement is decoded from two to five bytes before it (opcode, ModRM, optional SIB and 0F prefix)."""
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from capstone.x86 import X86_OP_MEM
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True
    writes = {"mov", "inc", "dec", "add", "sub", "or", "and", "xor", "adc", "sbb", "neg", "not", "xchg", "cmpxchg",
              "shl", "shr", "sar", "sal", "rol", "ror", "rcl", "rcr"}
    out = {}
    at = blob.find(b"\x1c\x01\x00\x00")
    while at != -1:
        for back in range(2, 6):
            if at - back < 0:
                continue
            for insn in md.disasm(blob[at - back:at - back + 16], base + at - back):
                if back + 4 <= insn.size <= back + 5 and insn.operands:
                    op = insn.operands[0]
                    if (op.type == X86_OP_MEM and op.mem.disp == 0x11C and op.size == 1
                            and (insn.mnemonic in writes or insn.mnemonic.startswith("set"))):
                        out[insn.address] = (insn.mnemonic, insn.op_str, insn.bytes.hex())
                break
        at = blob.find(b"\x1c\x01\x00\x00", at + 1)
    return out


_HEX = re.compile(r"[0-9a-fA-F]+")


def code_blobs(text: str) -> list[bytes]:
    """The bytes a Python module could hold machine code in: every string constant that is hex (white space ignored,
    adjacent literals already joined by Python) joined in source order into one blob, so an instruction an ``_Asm``
    builder splits over two ``a.b(...)`` calls is still whole, plus every bytes constant on its own."""
    hexes, raw = [], []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bytes):
                raw.append(node.value)
            elif isinstance(node.value, str):
                digits = "".join(node.value.split())
                if len(digits) >= 2 and len(digits) % 2 == 0 and _HEX.fullmatch(digits):
                    hexes.append((node.lineno, node.col_offset, digits))
    hexes.sort()
    return [bytes.fromhex("".join(d for _line, _col, d in hexes)), *raw]


def core_writes(core: Path = CORE) -> dict[str, Counter]:
    """module -> Counter of (mnemonic, operands) of every byte write to [regs + 0x11C] its constants hold."""
    out: dict[str, Counter] = {}
    for path in sorted(core.glob("*.py")):
        found: Counter = Counter()
        for blob in code_blobs(path.read_text(encoding="utf-8", errors="replace")):
            for _va, (mnemonic, operands, _data) in count_writes(blob, 0).items():
                found[(mnemonic, operands)] += 1
        if found:
            out[path.name] = found
    return out


def _image(path: Path):
    from mod_editor.core.nfl2k5_cave_oracle import XbeImage
    return XbeImage(path.read_bytes())


def _retail_xbe() -> Path:
    value = os.environ.get("NFL2K5_RETAIL_XBE", "")
    if not value or not Path(value).is_file():
        raise unittest.SkipTest("NFL2K5_RETAIL_XBE (the retail default.xbe) is not set to an existing file")
    return Path(value)


class NativeSources(unittest.TestCase):
    def test_every_native_count_writer_is_audited(self):
        found = native_writers()
        self.assertEqual(sorted(found - set(NATIVE)), [], "a native writer of club +0x11C that is not audited")
        self.assertEqual(sorted(set(NATIVE) - found), [], "an audited writer is gone: update NATIVE")

    def test_the_scan_finds_each_form(self):
        """The scan sees every way the sources write a byte field (so an empty result cannot pass by accident)."""
        text = ("#define ACTIVE 0x11c\nB(t,ACTIVE)=n;\n++B(t,ACTIVE);\nB(t,ACTIVE)+=r;\nteam[0x11C] = 3;\n"
                "--club[0x11C];\nB(team + 0x11C) = 1;\nmov byte ptr [ebx+0x11c], al\ninc BYTE PTR [esi+ACTIVE]\n"
                "movb $0, 0x11c(%ebx)\nif (team[0x11c] >= 54) return 0;\nu32 n = B(team + 0x11C);\n"
                "movzx eax, byte ptr [esi+0x11c]\ncmpb $64, 0x11c(%ecx)\n")
        patterns = _patterns(_names(text))
        hits = [line for line in text.splitlines() if any(p.search(line) for p in patterns)]
        self.assertEqual(hits, ["B(t,ACTIVE)=n;", "++B(t,ACTIVE);", "B(t,ACTIVE)+=r;", "team[0x11C] = 3;",
                                "--club[0x11C];", "B(team + 0x11C) = 1;", "mov byte ptr [ebx+0x11c], al",
                                "inc BYTE PTR [esi+ACTIVE]", "movb $0, 0x11c(%ebx)"])

    def test_the_bounds_the_audit_relies_on(self):
        """The source checks behind NATIVE's reasons."""
        ps = (ROOT / "tools/practice_squad/runtime.c").read_text(encoding="utf-8")
        self.assertIn("if(n>65) return -1;", ps)                                  # reserve_count
        self.assertIn("if(n+r>65) return -1;", ps)
        self.assertIn("if(r<0 || a>=65) return 0;", ps)                           # insert
        self.assertIn("if(n>65 || U32(src,0x18)!=1 || B(dst,ACTIVE) || reserve_count(dst)!=0) return 0;", ps)
        arena = (ROOT / "tools/roster_arena/runtime.c").read_text(encoding="utf-8")
        self.assertIn("if(r<0 || a>=65) return 0;", arena)                        # arena insert
        self.assertIn("if(n>65 || U32(src,0x18)!=1 || B(dst,ACTIVE) || reserve_count(dst)!=0) return 0;", arena)
        transport = (ROOT / "tools/roster_arena/transport.h").read_text(encoding="utf-8")
        self.assertIn("if(a>65 || a+reserves!=n", transport)
        self.assertIn("first=n<65?n:65;", transport)
        lifecycle = (ROOT / "tools/roster_arena/lifecycle.h").read_text(encoding="utf-8")
        self.assertIn("if(reserves>0) { r=(u32)reserves; n=a+r; if(n>65) n=65; }", lifecycle)
        storage = (ROOT / "tools/roster_arena/storage.h").read_text(encoding="utf-8")
        self.assertIn("if(n>65) return -1;", storage)                             # the arena's reserve_count
        trades = (ROOT / "tools/cpu_trades/trades.c").read_text(encoding="utf-8")
        self.assertIn("if (!x->team || B(x->team + 0x11C) > SLOTS)", trades)
        self.assertIn("B(team + 0x11C) -= victim != 0;\n    ok = evaluate(offer);\n    B(team + 0x11C) += victim != 0;", trades)


class CoreModules(unittest.TestCase):
    """b81 SS3 review F1: machine code assembled or kept as hex in mod_editor/core is outside the tools/ scan."""

    @staticmethod
    def expected(core: Path = CORE) -> dict[str, Counter]:
        pins = {**CORE_WRITERS, **{name: pin for name, pin in LATER_MODULES.items() if (core / name).is_file()}}
        return {name: Counter(writes) for name, (writes, _why) in pins.items()}

    def test_every_core_module_count_writer_is_audited(self):
        found = core_writes()
        expected = self.expected()
        self.assertEqual(sorted(set(found) - set(expected)), [], "a mod_editor/core module writes club +0x11C unaudited")
        self.assertEqual(sorted(set(expected) - set(found)), [], "an audited core writer is gone: update CORE_WRITERS")
        for name in sorted(expected):
            self.assertEqual(dict(found[name]), dict(expected[name]), f"{name}: its count writes changed; audit them")

    def test_the_scan_finds_a_planted_writer(self):
        """The forms a core module holds code in: bytes.fromhex, an ``_Asm`` builder (one instruction split over two
        calls), a bytes literal. Each planted unbounded writer is found, and the pin test would fail on it."""
        probe = ('from .nfl2k5_draft_ai import _Asm\n'
                 'BLOB = bytes.fromhex("fe831c010000c3")            # inc byte [ebx+0x11C]; ret\n'
                 'def code():\n'
                 '    a = _Asm(0x1000)\n'
                 '    a.b("53 0083")\n'
                 '    a.b("1c010000 5b c3")                           # add byte [ebx+0x11C], al (split)\n'
                 '    return a.assemble()\n'
                 'RAW = b"\\xfe\\x86\\x1c\\x01\\x00\\x00"                # inc byte [esi+0x11C]\n')
        with tempfile.TemporaryDirectory() as folder:
            core = Path(folder)
            (core / "zz_probe.py").write_text(probe, encoding="utf-8")
            found = core_writes(core)
        self.assertEqual(dict(found["zz_probe.py"]), {("inc", "byte ptr [ebx + 0x11c]"): 1,
                                                       ("add", "byte ptr [ebx + 0x11c], al"): 1,
                                                       ("inc", "byte ptr [esi + 0x11c]"): 1})
        self.assertNotIn("zz_probe.py", CORE_WRITERS)          # so the pin test above would name it

    def test_the_new_writer_is_bounded_as_the_audit_says(self):
        """practice_reserves: the add follows reserve_count() and a 'jle copy' on its result."""
        from mod_editor.core import nfl2k5_practice_reserves as pr
        from mod_editor.core import nfl2k5_practice_squad as ps
        code = pr.code()
        add = code.index(bytes.fromhex("00831c010000"))
        call = code.rindex(b"\xe8", 0, add)
        target = (pr.STAGE_VA + call + 5 + struct.unpack_from("<i", code, call + 1)[0]) & 0xFFFFFFFF
        self.assertEqual(target, ps.SYMBOLS["reserve_count"])
        self.assertEqual(code[call + 5:call + 8].hex(), "85c07e")                  # test eax, eax; jle copy
        jump = call + 9 + code[call + 8]
        # copy: a count past 65 (a damaged save) is staged as 65, then the retail active view
        self.assertEqual(code[jump:jump + 20].hex(), "80bb1c010000417607c6831c010000418bcb8bd7")
        source = (ROOT / "tools/practice_squad/runtime.c").read_text(encoding="utf-8")
        self.assertIn("if(n+r>65) return -1;", source)


class ArenaExportIsDead(unittest.TestCase):
    """The roster arena's own ps_export adds a club's reserves to its active count for retail's exporter; with the
    arena's 70 slots a club that can reach 70. Nothing calls it: the arena growth bridges the practice squad's
    ps_export to arena_export, the arena sources never call ps_export, and no installer names the arena's label."""

    def test_nothing_reaches_the_arena_ps_export(self):
        from mod_editor.core import nfl2k5_roster_arena_growth as growth
        self.assertEqual(growth.BRIDGES["ps_export"], "arena_export")
        for path in sorted((ROOT / "tools/roster_arena").glob("*")):
            if path.suffix in (".c", ".h", ".S"):
                text = path.read_text(encoding="utf-8")
                calls = [m.start() for m in re.finditer(r"\bps_export\s*\(", text)]
                definitions = [m.start() for m in re.finditer(r"u8 \* FC ps_export\s*\(", text)]
                self.assertEqual(len(calls), len(definitions), path.name)
                self.assertNotRegex(text, r"\bcall\s+ps_export\b|\bjmp\s+ps_export\b", path.name)
        users = sorted(path.name for path in CORE.glob("*.py")
                       if re.search(r"['\"]ps_export['\"]", path.read_text(encoding="utf-8", errors="replace")))
        # the symbol tables of the frozen compiled codes, the practice squad's own branch and the growth bridge (job/b81-squads
        # deleted the dead ps_export from the live arena tools/roster_arena/runtime.c / nfl2k5_roster_arena_code.py)
        frozen = [name for name in LATER_MODULES if (CORE / name).is_file()]
        self.assertEqual(users, sorted(["nfl2k5_practice_squad.py", "nfl2k5_practice_squad_runtime.py",
                                        "nfl2k5_roster_arena_code_b78.py",
                                        "nfl2k5_roster_arena_growth.py", *frozen]))
        for name in frozen:
            tree = ast.parse((CORE / name).read_text(encoding="utf-8"))
            keys = {id(k) for node in ast.walk(tree) if isinstance(node, ast.Dict) for k in node.keys if k is not None}
            named = [node for node in ast.walk(tree) if isinstance(node, ast.Constant) and node.value == "ps_export"]
            self.assertTrue(named and all(id(node) in keys for node in named), f"{name}: ps_export outside a symbol table")
        practice = (CORE / "nfl2k5_practice_squad.py").read_text(encoding="utf-8")
        self.assertIn("_branch(0xC0B90, 'ps_export', '83ec1c8bc1')", practice)   # the practice squad runtime's own


class RetailWriters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = _image(_retail_xbe())
        cls.text = next(s for s in cls.image.sections if s.name == ".text")
        cls.code = cls.image.read(cls.text.start, min(cls.text.size, cls.text.raw_size))

    def test_the_count_writes_are_the_audited_sites(self):
        found = count_writes(self.code, self.text.start)
        self.assertEqual({va: data for va, (_m, _o, data) in found.items()},
                         {va: data for va, (data, _why) in RETAIL_SITES.items()})

    def test_the_adds_refuse_at_65_and_the_removes_need_a_found_index(self):
        for va, data in RETAIL_GUARDS.items():
            self.assertEqual(self.image.read(va, len(data) // 2).hex(), data, hex(va))

    def _rel32_targets(self) -> dict[int, list[int]]:
        """destination -> the .text addresses of the E8 (call) / E9 (jmp) rel32 instructions that reach it."""
        out: dict[int, list[int]] = {}
        for match in re.finditer(rb"[\xe8\xe9]", self.code[:-4]):
            at = match.start()
            dest = (self.text.start + at + 5 + struct.unpack_from("<i", self.code, at + 1)[0]) & 0xFFFFFFFF
            out.setdefault(dest, []).append(self.text.start + at)
        return out

    def test_the_setters_have_no_caller(self):
        """No call or jump (E8/E9 rel32) in .text reaches them, and no pointer to them is in the data sections."""
        reached = self._rel32_targets()
        self.assertEqual({hex(va): reached.get(va, []) for va in UNREFERENCED}, {hex(va): [] for va in UNREFERENCED})
        for section in self.image.sections:
            if section.name in (".rdata", ".data", ".data1"):
                blob = self.image.read(section.start, min(section.size, section.raw_size))
                for va in UNREFERENCED:
                    self.assertNotIn(struct.pack("<I", va), blob, (section.name, hex(va)))
        # the remove's only reference is the jump after the index search
        self.assertEqual([hex(va) for va in reached.get(0xC3A90, [])], ["0xc3ed2"])


class StandardBuild(unittest.TestCase):
    """Every count write in a standard build's game code (.text and the Studio's .AS sections) is a retail site or
    lies inside the compiled code of an audited owner."""

    #: the Studio modules holding the compiled code of the audited native writers (NATIVE): practice squad runtime,
    #: roster arena (its import/export share functions with the practice squad runtime, so a site may match both),
    #: historic teams quick game, franchise ownership, and depth locks (the retail remove rewritten, still count - 1
    #: after the index check). The 11/27 standard build (kp-cover image A) has 23 such sites: 7, 12, 2, 1 and 1.
    #: Free Practice staging (practice_reserves) is live only in builds without the arena growth: none in image A.
    OWNERS = ("nfl2k5_practice_squad_runtime.py", "nfl2k5_roster_arena_code.py", "nfl2k5_roster_arena_code_b81.py",
              "nfl2k5_historic_teams_quick_game_code.py", "nfl2k5_franchise_ownership_code.py", "nfl2k5_depth_locks.py",
              "nfl2k5_practice_reserves.py", "nfl2k5_cpu_trades_code.py",
              # MyCareer's change of clubs (tools/mycareer_home/moves.c): only when his new club could not take him and the
              # native append refuses his old one too; below 65 men, the practice squad behind them moves up by one first.
              "nfl2k5_my_career_home_code.py")

    def test_a_standard_build(self):
        value = os.environ.get("NFL2K5_B81_COUNT_WRITERS_XBE") or os.environ.get("NFL2K5_B81_KP_IMAGE_XBE", "")
        if not value or not Path(value).is_file():
            self.skipTest("no standard build executable (NFL2K5_B81_COUNT_WRITERS_XBE / NFL2K5_B81_KP_IMAGE_XBE)")
        image = _image(Path(value))
        blobs = {}
        for path in CORE.glob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            blobs[path.name] = ("".join(re.findall(r"['\"]([0-9a-fA-F]{8,})['\"]", text)).lower() + "|"
                                + "|".join(blob.hex() for blob in code_blobs(text)))      # _Asm code too
        attributed: dict[int, list[str]] = {}
        unexplained = []
        for section in image.sections:
            if not (section.name == ".text" or section.name.startswith(".AS")):
                continue
            blob = image.read(section.start, min(section.size, section.raw_size))
            for va, (mnemonic, operands, data) in sorted(count_writes(blob, section.start).items()):
                if va in RETAIL_SITES and RETAIL_SITES[va][0] == data:
                    continue
                if re.search(r"\[(esp|ebp)\b", operands) or not re.search(r"\[e[a-z]{2}", operands):
                    continue                              # a stack buffer, or an absolute address: not a club
                windows = [image.read(va - back, back + fwd + 6).hex()
                           for back, fwd in ((10, 10), (6, 8), (0, 10), (8, 0))]
                names = sorted(name for name in self.OWNERS if any(w in blobs.get(name, "") for w in windows))
                if names:
                    attributed[va] = names
                else:
                    unexplained.append((section.name, hex(va), mnemonic, operands,
                                        sorted(n for n, t in blobs.items() if any(w in t for w in windows))))
        self.assertEqual(unexplained, [])
        self.assertTrue(attributed, "the scan found none of the audited owners' writers in this build")


if __name__ == "__main__":
    unittest.main()
