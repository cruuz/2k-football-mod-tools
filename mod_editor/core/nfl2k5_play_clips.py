"""A play is shown again only from its own recording on the hard disk.

Report (beta 81 test game qv4, 2026-12-27, 64 MB, Patriots at Jaguars): black screen right after the title CHRIS BERMAN
POSTGAME SHOW (access violation at EIP 0x56100). The code at fault is the game's of 2004, on both editions.

The game writes every play's recording to the hard disk's cache (TMP:trNNNNNN.iff, one 0x180000-byte file for each number).
The file is opened when the play begins (0x11D230) and written when it ends (0x11D110); the halftime and postgame shows and
the replays load the plays they want (0x11D550, 0x11D500). A list (0xBB4B00) says for each number whether its file was
written. Retail never reads that list, and it goes wrong:

* a play that ends while its file is still being opened is not written, and the open file then takes the NEXT play, whose own
  number is marked good. That number's file on the disk is from an earlier game. A play with an empty recording does the same
  without a slow disk;
* the recording is read to where the live one stood. An old one names addresses of another game, and walking its list crashes.

In place, each routine within its own extent and alignment padding; no cave, no allocation. One dword between the count and the
file object that no retail code names (OPENED) holds the number the open file has.

* 0x11D110: the number's list entry and name are cleared first of all (an empty recording returned before that, and an entry of
  an earlier game in the same session stayed). The mark is set only when the write really starts, and the write only starts in
  the play's own file; another number's file is closed without marking anything, and the next play opens its own again. The count
  stops at the lists' end.
* 0x11D230: remembers the number.
* 0x11D2A0: closing a file nobody wrote gave the answer number 0, the first play's; it gives the count, which no play has yet.
* 0x11D476: after a read, the recording's head must name its own place in memory (0x574E0 writes it so); if not, an empty
  recording takes its place (0x84C80) and the answer is "not loaded". A read that ends with an error does the same, because
  part of the file may lie over the head.
* 0x11D500: a number that is not marked good gets the answer of a play without a file (0x11D56C), and nothing is read. The shows
  know that answer (0xDA740).

A play lost this way is simply not offered. nfl2k5_show_block_guard's build step installs this; it has no option of its own.
Sources: tools/nfl2k5_play_clips.
"""
from __future__ import annotations

import hashlib

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_play_clips"
BUILD_CAPTION = "Play recordings: only a play's own file"

SAVE_VA, OPEN_VA, IDLE_VA, CHECK_VA, LOAD_VA = 0x0011D110, 0x0011D230, 0x0011D2A0, 0x0011D476, 0x0011D500
STATE, GOOD, COUNT, OPENED = 0x00BB4A00, 0x00BB4A04, 0x00BB4A08, 0x00BB4A0C
WRITTEN, PLAYS = 0x00BB4B00, 0x00BB5B00

# Exact retail bytes over each routine's extent, its alignment padding included; the new bytes are assembled at the same address
# (GNU as --32, linked there) and padded with the same 0x90.
SITES = (
    ("a play is over: its recording goes only into its own file", SAVE_VA,
        bytes.fromhex(
            "a1084abb00578bf840a3084abb00e87dffffff85c00f84c400000033c9e89e78f6ff8bc8e84796f3ffd81d80414e00dfe0f6c444"
            "0f8ba5000000813d084abb00000400007c07b8ff0300005fc3a1ec02e6008b889800000085c97410059000000085c07407a10438"
            "e500eb05e86ffefaff8b0d084abb0089048dfc5abb008b15084abb00c70495fc4abb0000000000833d004abb0002c705044abb00"
            "01000000753d576810d0110033c9c705004abb0003000000e8f77af6ff506a006a0033c9e84b7bf6ff8bd0b9104abb00e83fbef2"
            "ff85c0750ac705004abb00020000008bc75fc390909090909090909090909090"),
        bytes.fromhex(
            "a1084abb005789c781ffff0300007c07b8ff0300005fc340a3084abb008324bd004bbb0000830cbd005bbb00ffe85effffff85c0"
            "0f84ab00000031c9e87f78f6ff89c1e82896f3ffd81d80414e00dfe0f6c4440f8b8c000000a1ec02e6008b889800000085c9740e"
            "05900000007407a10438e500eb05e865fefaff8904bd005bbb00833d004abb0002755a5731c93b3d0c4abb00740d890d044abb00"
            "e870feffffeb426810d01100c705004abb0003000000c705044abb0001000000e8ef7af6ff5031c95151e8457bf6ff89c2b9104a"
            "bb00e839bef2ff85c0750ac705004abb000200000089f85fc390909090909090")),
    ("a play begins: remember which number's file is opened", OPEN_VA,
        bytes.fromhex(
            "83ec44e868feffff85c07452a1004abb0085c07549a1084abb008d4c240051ba1c2ae7008d4c240889442404e89fd1f2ff6a0068"
            "50d01100683c2ae7008d542410b9104abb00c705004abb0001000000e8ebbcf2ff85c07505a3004abb0083c444c3909090909090"
            "9090909090909090"),
        bytes.fromhex(
            "83ec44e868feffff85c07456a1004abb0085c0754da1084abb00a30c4abb008d0c2451ba1c2ae7008d4c240889442404e89bd1f2"
            "ff6a006850d01100683c2ae7008d542410b9104abb00c705004abb0001000000e8e7bcf2ff85c07505a3004abb0083c444c39090"
            "9090909090909090")),
    ("wait until the disk is idle: closing an unused file marks no play", IDLE_VA,
        bytes.fromhex(
            "e8fbfdffff85c0744aa1004abb0085c07441e899bcf1ff833d004abb0002751f6a00bad0cf1100b9104abb00c705004abb000400"
            "0000e8f5bcf2ff85c0740aa1004abb0085c075cac3c705004abb0000000000c3909090909090909090909090"),
        bytes.fromhex(
            "e8fbfdffff85c0744ea1004abb0085c07445e899bcf1ff833d004abb00027523ff35084abb00bad0cf1100b9104abb00c705004a"
            "bb0004000000e8f1bcf2ff85c0740aa1004abb0085c075c6c3c705004abb0000000000c39090909090909090")),
    ("after reading a play file: look at the recording's head before its list is walked", CHECK_VA,
        bytes.fromhex(
            "8b44240485c0750f8bffe8cbbaf1ff8b44240485c074f333c983f8010f94c18bf185f674106a0033c9e82c75f6ff8bc8e80594f3"
            "ff"),
        bytes.fromhex(
            "8b44240485c07507e8cdbaf1ffebf148751a8b0d3816b6008d81840000003901750a466a00e81094f3ffeb09e8d977f6ff909090"
            "90")),
    ("load a play file: only one that was written for this play", LOAD_VA,
        bytes.fromhex(
            "83ec4456578bf18d44240850ba1c2ae7008d4c24108974240ce8e2cef2ff8d4c240c51e8e8feffff8bf8e8c1fafaff3904b5005b"
            "bb008bc7740d33d285ff0f94c28915006bbb005f5e83c444c3909090"),
        bytes.fromhex(
            "833c8d004bbb00010f855e00000083ec405189e0565789ce50ba1c2ae7008d7c241089f9e8d7cef2ff57e8e1feffff89c7e8bafa"
            "faff3904b5005bbb0089f8740983f701893d006bbb005f5e83c444c3")),
)

# Pins for the unchanged routines the sites rely on.
GUARDS = (
    (0x11CFD0, 0x34, "close answer: writes the mark into the list at the number it was given"),
    (0x11D010, 0x3B, "write answer: a write error clears the mark; closes the file (0x11D021 is used by the save)"),
    (0x11D050, 0x16, "open answer"),
    (0x11D070, 0x18, "read answer: 1 or 2"),
    (0x11D0A0, 0x63, "is there a disk to write to"),
    (0x11D200, 0x0B, "a play begins: the mark goes to 0"),
    (0x11D210, 0x17, "a new game: state and count go to 0"),
    (0x11D410, 0x66, "reader of a play file (head)"),
    (0x11D4AB, 0x4E, "reader of a play file (closing)"),
    (0x11D550, 0x24, "play to number; 0x11D56C is the answer for a play without a file"),
    (0x84C80, 0x33, "start an empty recording"),
    (0x574E0, 0x2C, "recording object: its first byte is head + 0x84"),
    (0x849D0, 0x06, "the recording object"),
)
GUARD_SHA256 = {
    0x11CFD0: "ece0f5cbb1e804579a52bc72eef344684a2839f78e9b060e8e2f0dcb5ddba10a",
    0x11D010: "c38d70cf0d07f1076401447b5d9731757b00596ca8d0f1344f5c8f622cd643ba",
    0x11D050: "814dde85a75673051c0adb0cc0daab82588331881dd59c4c21cbf740018d9dec",
    0x11D070: "96c744e4d3f145c68d99fad09ed6c39239046ba92e8eed80a52f84e7ab581d26",
    0x11D0A0: "ef12e1bfb00cca0ff0ad3208b28aea778829601cb78a4c7de3ba96669975b3f3",
    0x11D200: "5b466035733c8ea3e72cb150fa75604edcd74a4cfae92833b23069345cf4a132",
    0x11D210: "de5b1585a89177fe83cf345dd4391a1c91967a6f9804edd2dd05c72265b11090",
    0x11D410: "a22636047148ab8fd48073ad6963731b2cf39b3c811e8eb09ff43356c2edd8df",
    0x11D4AB: "edd64a3e1458a19e18621cff1bc9f31b99695aed03fb3bd35e2e9b5a79b917ee",
    0x11D550: "87084989e0879c532ce1d7bb1f9f5c7cb4702e3da344018b1f72e10802a9c56c",
    0x84C80: "5f8576b319dcef178a14cb0d03e5396a9ecc6f0e5051c32ccf7e9bf9bfdd73d9",
    0x574E0: "bdef8e1447f1f8b577fe8bfc974e5910c4295d82f4c16774e66d7a161d000d66",
    0x849D0: "088672baec9b9b01bb7a021d8f875aa6fe7b147b04b079d9fafd628ce8f7ce50",
}


def _guards_hold(payload: bytes) -> bool:
    for va, size, _what in GUARDS:
        off = rdata.offset_of(payload, va)
        if hashlib.sha256(payload[off:off + size]).hexdigest() != GUARD_SHA256[va]:
            return False
    return True


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign' (the sites or the routines they rely on are not the expected bytes)."""
    try:
        if not _guards_hold(payload):
            return "foreign"
        return rdata.status(payload, SITES)
    except (ValueError, TypeError):
        return "foreign"


def verify(payload: bytes) -> dict:
    state = status(payload)
    if state != "applied":
        raise rdata.RdataSiteError(f"The play recordings' repair is {state}, not applied")
    return dict(status=state, sites=[row[0] for row in SITES], file_growth=0, runtime_witnessed=False)


def apply(payload: bytes):
    state = status(payload)
    if state not in ("retail", "applied"):
        raise rdata.RdataSiteError("The play recordings' routines are foreign or mixed")
    result, receipt = rdata.apply(payload, SITES, BUILD_CAPTION)
    reservations = [dict(owner=OWNER, start=hex(va), end=hex(va + len(before)), size=len(before),
                         basis="pinned live function extent; not a cave") for _, va, before, _ in SITES]
    reservations.append(dict(owner=OWNER, start=hex(OPENED), end=hex(OPENED + 4), size=4,
                             basis="number of the open play file (.bss)"))
    return result, {**receipt, **verify(result), "owner": OWNER, "reservations": reservations}
