"""PROVED OFFLINE: the seven retail functions nfl2k5_sim_scoring revision 2 uses as code windows are unreferenced in the
pinned USA retail executable, with the economy's and team building's own proof (tools/franchise_economy/dead_code.py,
tools/team_building/dead_code.py) applied to these windows:

- each window's bytes match the pinned digest, it starts after a return and padding, and at least 90 percent of the
  decodes from 24..96 bytes back land exactly on its start (``boundary_votes``), and it decodes to its end;
- no 4-byte value anywhere in the image, no rel32 call/jmp/jcc and no rel8 jump outside a window lands inside it
  (``references``); no loop/jecxz either (``loop_references`` below, the same rule as team building's);
- the entry point and the TLS callbacks are outside every window;
- no window overlaps a team-building or economy window, or a span of the cave reservation inventory owned by anyone else.

The windows came from the K/P cover lane's free list (b81/kp-cover/free_windows.json: team building's decode-synchronised
candidates, unchanged from retail in every b81 build checked); coord/PAGES_AND_SEEDS.md holds the claim.

Usage: dead_code.py RETAIL_XBE
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core.nfl2k5_cave_oracle import XbeImage  # noqa: E402
from mod_editor.core.nfl2k5_sim_scoring import WINDOWS  # noqa: E402
from tools.franchise_economy import dead_code as economy  # noqa: E402
from tools.team_building import dead_code as team_building  # noqa: E402


def loop_references(image, windows=WINDOWS) -> list[str]:
    """loopne/loope/loop/jecxz (E0..E3) within 130 bytes outside a window whose target lies inside it, counted when at
    least half of the decodes from 24..96 bytes back land on it (team building's rule)."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    hits = []
    for start, (size, _) in windows.items():
        lo = start - 130
        data = image.read(lo, size + 260)
        for i, byte in enumerate(data[:-1]):
            at = lo + i
            if not 0xE0 <= byte <= 0xE3 or start <= at < start + size:
                continue
            if not start <= at + 2 + struct.unpack_from("<b", data, i + 1)[0] < start + size:
                continue
            votes = 0
            for back in range(24, 97):
                for ins in md.disasm(image.read(at - back, back + 2), at - back):
                    if ins.address >= at:
                        votes += ins.address == at and ins.mnemonic in ("loop", "loope", "loopne", "jecxz")
                        break
            if votes * 2 >= 73:
                hits.append(f"{at:#x} ({votes}/73 decodes)")
    return hits


def overlaps(windows=WINDOWS) -> list[str]:
    """Windows that overlap a team-building or economy window or another owner's reservation span (empty when clear)."""
    taken = [(s, s + n, "team building") for s, (n, _) in team_building.WINDOWS.items()]
    taken += [(s, s + n, "economy") for s, (n, _) in economy.WINDOWS.items()]
    spans = json.loads((ROOT / "data/nfl2k5_cave_reservations.json").read_text())["spans"]
    taken += [(int(s["start"], 16), int(s["end"], 16), s["owner"]) for s in spans
              if s["owner"] != "nfl2k5_sim_qb_injuries"]     # the option that installs these windows
    return [f"{start:#x} {who} {lo:#x}" for start, (size, _) in windows.items()
            for lo, hi, who in taken if lo < start + size and start < hi]


def verify(payload: bytes, windows=WINDOWS) -> dict:
    image = XbeImage(payload)
    report = {}
    for start, (size, digest) in windows.items():
        import hashlib
        if hashlib.sha256(image.read(start, size)).hexdigest() != digest:
            raise ValueError(f"{start:#x}: retail bytes differ from the pin")
        good, tried, decoded = team_building.boundary_votes(payload, start, size)
        if good * 10 < tried * 9 or decoded != size:
            raise ValueError(f"{start:#x}: not a clean function start ({good}/{tried} decodes, {decoded}/{size} bytes)")
        report[hex(start)] = {"size": size, "sha256": digest, "boundary_votes": f"{good}/{tried}"}
    spans = [(s, s + n) for s, (n, _) in windows.items()]
    outside = lambda va: not any(lo <= va < hi for lo, hi in spans)  # noqa: E731
    entry = struct.unpack_from("<I", payload, 0x128)[0]
    if not all(outside(entry ^ key) for key in (0xA8FC57AB, 0x94859D4B)):
        raise ValueError("the XBE entry point is inside a window")
    tls = struct.unpack_from("<I", payload, 0x12C)[0]
    callbacks = struct.unpack("<I", image.read(tls + 12, 4))[0] if tls else 0
    k = 0
    while callbacks:
        cb = struct.unpack("<I", image.read(callbacks + 4 * k, 4))[0]
        if not cb:
            break
        if not outside(cb):
            raise ValueError("a TLS callback is inside a window")
        k += 1
    refs = {key: value for key, value in economy.references(payload, windows).items() if value}
    if refs:
        raise ValueError(f"referenced windows: {refs}")
    loops = loop_references(image, windows)
    if loops:
        raise ValueError(f"loop/jecxz into a window: {loops}")
    clash = overlaps(windows)
    if clash:
        raise ValueError(f"windows overlap other owners: {clash}")
    return {"evidence": "PROVED OFFLINE", "windows": report, "references": 0, "loop_references": 0,
            "tls_callbacks": k, "overlaps": 0}


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]).read_bytes()), indent=2))
