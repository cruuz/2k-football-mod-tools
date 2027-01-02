"""A playbook takes at most 50 saved substitutions, the newest ones (hotfix 81.2; a fault of the 2004 game).

How the 2004 game keeps substitutions (USA ``default.xbe``): the Substitutions screen (0x26AAD0) writes each change into the playbook
in use (50 places of 4 bytes at book +0x6C) and into a list that is saved with the league or roster: count [0xB72918]+0x60, entries
of 8 bytes at [0xB72918]+0x64 (the playbook's name as a hash, the change), 200 places. The list never gets shorter: a change taken
back leaves only the playbook of that game. When a playbook is loaded (0xE0D90) every entry with its name is copied to the 50 places.

The fault: that loop (0xE0F10) has no limit. The 51st entry for one playbook is written behind the places, at book +0x134, where the
first formation's record begins; 200 entries reach 600 bytes into the formations. A long Franchise with many substitutions gets there.

The cure: the same 78 bytes, written again. Counted from the end of the list, the newest 50 entries of this playbook are copied, in
their order. With 50 or fewer the places are filled exactly as before. Nothing else changes and no memory is used, so it is the same
on every edition, 64 and 128 MB.
"""
from __future__ import annotations

import hashlib
import struct

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_substitution_limit"
SITE_VA = 0x000E0EF3              # the end of the playbook loader 0xE0D90: ESI = the book; 0xE0F41 pops EDI, ESI, EBP and EBX
SITE_END = 0x000E0F41
NAME_HASH = 0x00038600            # ECX = a name; EAX = its hash
ROOT = 0x00B72918                 # -> the league's or roster's root: +0x60 count, +0x64 entries (hash, change)
PLACES, FIRST_PLACE, FORMATIONS = 50, 0x6C, 0x134
RETAIL = bytes.fromhex("8b4e30e80577f5ff8b3d1829b7008b4f6033d285c97e3783c66c8d490083faff741085d27c0c3bd17d088b4f648d0cd1eb0233c9"
                       "3901750e8b4904890e8b3d1829b70083c6048b4f60423bd17ccf")
GUARDS = ((0x000E0D95, 0x1B6, "672cbb899af156ab28fd2c87edb4b15a7f29606d66107f9708b38c90af9c6ea2"),)   # the loader behind its first jump
STARTER_SITE = (0x000E0E8D, bytes.fromhex("8b463433ed"))    # nfl2k5_career_starter's call, seen as the 2004 bytes here
BUILD_CAPTION = "Substitutions: no more than a playbook can hold"
HELP_TEXT = ("The game saves every change you make on the Substitutions screen with your league and puts it back into the playbook for the "
             "next game. After 50 changes for one playbook it wrote over the playbook's first formation. It now stops at 50 and "
             "keeps the newest.")


def _code():
    out = bytearray(b"\x8b\x4e\x30")                                            # mov ecx, [esi+0x30]   the playbook's name
    out += b"\xe8" + struct.pack("<i", NAME_HASH - (SITE_VA + len(out) + 5))     # call 0x38600          eax = its hash
    out += b"\x8b\x3d" + struct.pack("<I", ROOT)                                # mov edi, [0xB72918]
    out += b"\x8b\x4f\x60"                                                      # mov ecx, [edi+0x60]   how many
    out += b"\x8b\x7f\x64"                                                      # mov edi, [edi+0x64]   the first entry
    out += b"\x8d\x1c\xcf"                                                      # lea ebx, [edi+ecx*8]  behind the last
    out += b"\x8b\xeb"                                                          # mov ebp, ebx
    out += b"\x6a" + bytes((PLACES,)) + b"\x5a"                                  # push 50; pop edx
    out += b"\x3b\xef"                                                          # back: cmp ebp, edi
    out += b"\x76\x0b"                                                          # jbe copy
    out += b"\x83\xed\x08"                                                      # sub ebp, 8
    out += b"\x39\x45\x00"                                                      # cmp [ebp], eax        this playbook's?
    out += b"\x75\xf4"                                                          # jne back
    out += b"\x4a"                                                              # dec edx
    out += b"\x75\xf1"                                                          # jnz back              until 50 of them are behind EBP
    out += b"\x3b\xeb"                                                          # copy: cmp ebp, ebx
    out += b"\x73\x13"                                                          # jae done
    out += b"\x39\x45\x00"                                                      # cmp [ebp], eax
    out += b"\x75\x09"                                                          # jne next
    out += b"\x8b\x4d\x04"                                                      # mov ecx, [ebp+4]
    out += b"\x89\x4e" + bytes((FIRST_PLACE,))                                   # mov [esi+0x6C], ecx
    out += b"\x83\xc6\x04"                                                      # add esi, 4
    out += b"\x83\xc5\x08"                                                      # next: add ebp, 8
    out += b"\xeb\xe9"                                                          # jmp copy
    assert len(out) <= SITE_END - SITE_VA
    return bytes(out).ljust(SITE_END - SITE_VA, b"\x90")                        # done: 0xE0F41


CODE = _code()
SITES = (("playbook loader: the newest 50 saved substitutions", SITE_VA, RETAIL, CODE),)


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign' (the loader around the site has to be the 2004 one, or hold our starter's call)."""
    state = rdata.status(payload, SITES)
    if state == "foreign":
        return state
    try:
        for va, size, digest in GUARDS:
            at = rdata.offset_of(payload, va)
            content = bytearray(payload[at:at + size])
            content[SITE_VA - va:SITE_END - va] = RETAIL
            starter, native = STARTER_SITE
            if content[starter - va] == 0xE8:
                content[starter - va:starter - va + len(native)] = native
            if hashlib.sha256(content).hexdigest() != digest:
                return "foreign"
    except (rdata.RdataSiteError, ValueError, struct.error):
        return "foreign"
    return state


def apply(payload: bytes):
    """Install, or find it installed. The same bytes on a 2004 executable and on every build of ours."""
    if status(payload) == "foreign":
        raise rdata.RdataSiteError("Unrecognized playbook loader: the saved substitutions' limit was not installed.")
    patched, receipt = rdata.apply(payload, SITES, BUILD_CAPTION)
    return patched, dict(receipt, owner=OWNER)


__all__ = ["OWNER", "SITE_VA", "SITE_END", "SITES", "CODE", "RETAIL", "GUARDS", "PLACES", "BUILD_CAPTION", "HELP_TEXT", "status", "apply"]
