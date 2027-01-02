"""Validate Xbox save-directory names and types while building the title-screen save list.

The first guard handled null pointers. A renamed, imported save can also return
a nonzero invalid pointer. The native reader checks the title's existing memory
protection API as it crosses each page and bounds the UTF-16 name. The listing
uses an empty name or type for an unreadable entry. Failed folder lookups use
the normal damaged-entry path and enumeration continues with the next save.
The reader never writes the user's save.

hotfix 81.2: a save that was cut off (the emulator closed while it saved, or the old folder could not be removed)
leaves its folder behind without a readable SaveMeta.xbx. The game does not list that save, and its library refused
the folder for good: "CANNOT CREATE SAVE ON XBOX HARD DISK" at every new try with the same name. When the
same save is made again, such a folder is now renamed first and the save gets a new one. Nothing of it is deleted: its
game data can be whole although its name is lost. A folder whose SaveMeta.xbx names another save, or cannot be read, is
still refused, and a folder that cannot be renamed too.
"""
from __future__ import annotations

import struct

from . import build_choices, nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_save_list_type_guard"
REVISION = 7
MATCH_FN = 0x0016A600            # the save-type matcher whose prologue is redirected
MATCH_BODY = 0x0016A610          # where the matcher's loop continues after the prologue
CAVE_VA = 0x00160771            # 15 bytes of retail .text alignment padding (type guard)
RETAIL_PROLOGUE = bytes.fromhex("5633f6eb0b")   # push esi; xor esi,esi; jmp 0x16A610
RETAIL_CAVE = b"\x90" * 15
NAME_CALL = 0x0016AD0D           # the builder's `call 0x30A60` (name length) that is redirected
NAME_FN = 0x00030A60             # the wide-string length helper (reads [ecx])
CAVE2_VA = 0x00160354           # 12 bytes of retail .text alignment padding (name guard)
RETAIL_NAME_CALL = bytes.fromhex("e84e5decff")  # call 0x30A60
RETAIL_CAVE2 = b"\x90" * 12
BUILD_CAPTION = "Boot save list: no freeze on a save with a bad name"
HELP_TEXT = ("Fixes a freeze at the title screen while the game lists saved games, when a save's stored name or type "
             "does not match its save folder (a save copied in or renamed outside the game, or made by save tools). "
             "The browser marks an unreadable save as damaged and continues to list the other saves. "
             + ("It also ends CANNOT CREATE SAVE after a save that was cut off: the game can use that name again."
                if build_choices.SAVE_NAME_AGAIN else ""))


def _rel(at: int, target: int, size: int = 5) -> bytes:
    return struct.pack("<i", target - (at + size))


def _build_sites():
    cave = bytearray()
    cave += bytes.fromhex("85ff")                      # test edi,edi
    cave += bytes.fromhex("7408")                      # jz null (+8)
    cave += bytes.fromhex("56")                        # push esi
    cave += bytes.fromhex("33f6")                      # xor esi,esi
    cave += b"\xe9" + _rel(CAVE_VA + len(cave), MATCH_BODY)   # jmp 0x16A610
    cave += bytes.fromhex("31c0")                      # null: xor eax,eax
    cave += b"\xc3"                                     # ret
    assert len(cave) == 15, len(cave)
    hook = b"\xe9" + _rel(MATCH_FN, CAVE_VA)           # jmp cave (5 bytes, over the retail prologue)
    assert len(hook) == len(RETAIL_PROLOGUE)
    cave2 = bytearray()
    cave2 += bytes.fromhex("85c9")                     # test ecx,ecx
    cave2 += bytes.fromhex("7405")                     # jz null (+5)
    cave2 += b"\xe9" + _rel(CAVE2_VA + len(cave2), NAME_FN)   # jmp 0x30A60
    cave2 += bytes.fromhex("31c0")                     # null: xor eax,eax
    cave2 += b"\xc3"                                    # ret
    assert len(cave2) == 12, len(cave2)
    name_hook = b"\xe8" + _rel(NAME_CALL, CAVE2_VA)    # call cave2 (5 bytes, over the retail call)
    assert len(name_hook) == len(RETAIL_NAME_CALL)
    return (("save matcher prologue goes through the type NULL guard", MATCH_FN, RETAIL_PROLOGUE, bytes(hook)),
            ("NULL save-type guard in the matcher's alignment padding", CAVE_VA, RETAIL_CAVE, bytes(cave)),
            ("save name-length call goes through the name NULL guard", NAME_CALL, RETAIL_NAME_CALL, bytes(name_hook)),
            ("NULL save-name guard in .text alignment padding", CAVE2_VA, RETAIL_CAVE2, bytes(cave2)))


# The eight aligned RET instructions remain live game entry points. Only their
# following padding is owned here. See tools/nfl2k5_save_list_guard.S.
PAD_BASE = 0x294960
PROTECT_IMPORT = 0x4E3BA0
PAD_BODIES = (
    "515231d2f6c101754785c97443eb01",
    "515251ff15a03b4e005a59eb039090",
    "f6c401752ba8ee7427eb0590909090",
    "66833900741c80fa807315eb039090",
    "4283c10266f7c1ff0f74c5ebe39090",
    "31d289d05a59c39090909090909090",
    "89f9e899ffffff85c07505c3909090",
    "5631f6e9375cedff90909090909090",
)
BETA80_SITES = _build_sites()
_type_hook, _type_pad, _name_hook, _name_pad = BETA80_SITES


def _reader_jump(site, target):
    label, va, before, _ = site
    after = (b"\xe9" + _rel(va, target)).ljust(len(before), b"\x90")
    return label, va, before, after


READER_SITES = (_type_hook, _reader_jump(_type_pad, PAD_BASE + 0x61),
         _name_hook, _reader_jump(_name_pad, PAD_BASE + 1)) + tuple(
    (f"checked UTF-16 reader, span {index + 1}", PAD_BASE + index * 16 + 1,
     b"\x90" * 15, bytes.fromhex(body)) for index, body in enumerate(PAD_BODIES))
# The game counts all save directories before filling its browser records.
# Either failed lookup used to close the search and publish the first count,
# leaving every later row uninitialized. Keep the real row constructor and
# damaged flag, and let XFindNextSaveGame enumerate the healthy siblings.
ENUMERATION_SITES = (
    ("unresolved save path uses the native zero-size record", 0x4CA6C,
     bytes.fromhex("0f840c010000"), bytes.fromhex("0f841b000000")),
    ("missing companion marks this save damaged and continues", 0x4CB23,
     bytes.fromhex("7455"), bytes.fromhex("7432")),
)
# hotfix 81.2. 0x37901D reads the name in SaveMeta.xbx, with the two routines the game's save list uses, so a save that the
# list shows always has a name here. It answered 0 = this save, 0x491 = no readable name or another name. It now tells them
# apart: -1 = the file opened and was read without an error and holds no name (a leftover), 1 = another save's name, any
# other number = the error of an open or a read that failed. (The last error is 0 or 183, "already exists", after an open
# that worked; a read that fails replaces it.) For -1 XCreateSaveGame (0x3790F9) gives the folder's name another last letter
# with the game's own MoveFile (0x20225, one rename, never onto a name that exists; G to Z, which no save's own folder has)
# and starts again: it makes the folder and goes on as for a new save. Every other answer is refused as before, and so is a
# leftover that cannot be renamed. Nothing is deleted or written in the old folder. XDeleteSaveGame (0x37935C) is unchanged
# and refuses leftovers. The step sits in seven gaps of 15 bytes (the RET before each stays).
# Source: tools/nfl2k5_save_leftover.S.
ASIDE_PADS = (0x2949E1, 0x2949F1, 0x294A01, 0x2900D1, 0x2900E1, 0x2900F1, 0x290101)
LEFTOVER_SITES = (
    ("save name file: -1 for a leftover, positive for another save or an error", 0x37903E, bytes.fromhex(
        "8bf883ffff74496a0157e804fdffff85c0743068800000008d8500ffffff5068c8e0580057e831fdffff85c07415ff75"
        "0c8d8500ffffff50e8ffa7ffff85c059597405be9104000057e81316caffeb07e87f16caff8bf05f8bc65ec9c20800"), bytes.fromhex(
        "89c74e40743e6a0157e805fdffff8d44240868800000005068c8e0580057e838fdffff85c07413ff750c8d44240c50e8"
        "08a8ffff595983e0019657e82116caff85f67911e88b16caff3db7000000740585c07401965f89f05ec9c208009090")),
    ("creating a save in a leftover folder sets that folder aside first", 0x379210,
     bytes.fromhex("6a5258ebf4"), bytes.fromhex("e9ccb7f1ff")),
) + tuple((f"leftover folder: {what}", va, b"\x90" * 15, bytes.fromhex(body)) for va, what, body in zip(ASIDE_PADS, (
    "another save or an error is refused", "its path is copied", "the copy gets another last letter",
    "the next letter, G to Z", "rename it, never onto a name that exists", "start again, as a new save without flags",
    "no letter worked: refused as before"), (
    "0f8922480e008d9da8fdffffeb0290", "8db5d8feffff575689df6a4beb0290", "59f3a55e5fc6443bff46e9c1b6ffff",
    "fe443bff807c3bff5a7725eb039090", "5356e83d01d9ff85c074e5eb039090", "83651400e99a900e00909090909090",
    "6a5258e900910e0090909090909090")))
REVISION4_SITES = READER_SITES + ENUMERATION_SITES              # beta 81.1
SITES = REVISION4_SITES + LEFTOVER_SITES
_prior_bytes = {va: after for _label, va, _before, after in BETA80_SITES}


def _added() -> tuple:
    """What this release adds to beta 81.1's form: nothing when build_choices leaves the change out."""
    return LEFTOVER_SITES if build_choices.SAVE_NAME_AGAIN else ()


# The first page-checking reader used a signed jump. Live Xbox save metadata
# can reside in a readable high-address kernel pool. Accept only the complete
# previous install when upgrading that single instruction.
_reader_label, _reader_va, _reader_retail, _reader_current = READER_SITES[4]
_signed_reader = bytes.fromhex("515231d2f6c101754785c97e43eb01")
REVISION2_SITES = (READER_SITES[:4] + ((_reader_label, _reader_va, _reader_retail, _signed_reader),)
                   + READER_SITES[5:])
# These fixed dependencies are read-only. The user may supply an already modified executable.
READER_DEPENDENCIES = (("MmQueryAddressProtect import", PROTECT_IMPORT, struct.pack("<I", 0x800000B3)),) + tuple(
    (f"preserved game return {index}", PAD_BASE + index * 16, b"\xc3") for index in range(len(PAD_BODIES))
) + tuple(
    (f"preserved game return after gap {index + 1}", va - 1, b"\xc3") for index, va in enumerate(ASIDE_PADS)
)


def status(payload: bytes) -> str:
    if rdata.status(payload, [(name, va, expected, expected) for name, va, expected in READER_DEPENDENCIES]) != "retail":
        return "foreign"
    added = rdata.status(payload, LEFTOVER_SITES)
    state = rdata.status(payload, REVISION4_SITES)
    if state == "applied":
        return "applied" if added == ("applied" if _added() else "retail") else "previous" if added == "retail" else "foreign"
    if added != "retail":
        return "foreign"
    if state == "retail":
        return state
    if rdata.status(payload, ENUMERATION_SITES) == "retail":
        if any(rdata.status(payload, sites) == "applied" for sites in (READER_SITES, REVISION2_SITES)):
            return "previous"
        if rdata.status(payload, BETA80_SITES) == "applied" and rdata.status(payload, READER_SITES[4:]) == "retail":
            return "previous"
    return "foreign"


def read_settings(payload: bytes) -> dict:
    state = status(payload)
    return {"status": state, "save_list_type_guard": state == "applied"}


def apply(payload: bytes):
    """(patched payload, receipt). Idempotent; anything neither retail nor applied is refused."""
    state = status(payload)
    if state == "foreign":
        raise ValueError("the boot save-list type guard: the matcher or its padding is not retail")
    if state == "previous":
        if rdata.status(payload, REVISION4_SITES) == "applied":
            sites = ()
        elif rdata.status(payload, READER_SITES) == "applied":
            sites = ENUMERATION_SITES
        elif rdata.status(payload, REVISION2_SITES) == "applied":
            sites = ((_reader_label, _reader_va, _signed_reader, _reader_current),) + ENUMERATION_SITES
        else:
            sites = tuple((label, va, _prior_bytes.get(va, before), after)
                          for label, va, before, after in REVISION4_SITES if _prior_bytes.get(va, before) != after)
    else:
        sites = REVISION4_SITES
    sites += _added()
    patched, receipt = rdata.apply(payload, sites, "boot save-list type guard")
    return patched, {**receipt, "revision": REVISION, "code_bytes": sum(len(row[3]) for row in REVISION4_SITES + _added())}


def verify(payload: bytes) -> dict:
    return {"owner": OWNER, "status": status(payload),
            "sites": [{"label": s[0], "va": f"0x{s[1]:x}"} for s in REVISION4_SITES + _added()],
            "experimental": False, "runtime_witnessed": True}


__all__ = ["OWNER", "REVISION", "SITES", "MATCH_FN", "MATCH_BODY", "CAVE_VA", "NAME_CALL", "NAME_FN", "CAVE2_VA",
           "BUILD_CAPTION", "HELP_TEXT", "status", "read_settings", "apply", "verify"]
