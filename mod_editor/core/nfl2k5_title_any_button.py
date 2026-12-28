"""Any button starts the game at the start screen (USA Xbox). EXPERIMENTAL / UNWITNESSED.

The start screen's update (0xF5AB0) asks each of the eight controller places for its fresh presses (0x70A10) and leaves
for the main menu on START only (bit 0x10). The low sixteen bits of that word are the buttons (axis table 0x4E95C0 for
A 0x100, B 0x200, X 0x400, Y 0x800, Black 0x1000, White 0x2000 and the triggers 0x4000 and 0x8000; the digital buttons
sit in the low byte); the two sticks report above bit 16. The patch tests all sixteen, so every button starts and a
drifting stick does not (a moved stick still keeps the 30 second demo away, as before).

The same press must not act again in the main menu: the game's own 0x70A50 drops the controller's pressed and repeating
buttons and mutes the held ones until they are pressed anew. The loop is rewritten inside its own 110 bytes (the jump
over the padding before it and shorter pushes make the room): no code space, no memory, 64 MB and 128 MB alike.
"""
from __future__ import annotations

import struct

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_title_any_button"
BUILD_CAPTION = "Any button starts the game"
HELP_TEXT = ("At the start screen every button of every controller opens the main menu, not only START. The press does not "
             "carry over into the menu. Experimental: not yet seen in the game by the SOFTDRINK tester.")
LOOP_VA = 0xF5B38                       # 0xF5B36 zeroes edi and falls into it
NEXT_VA = 0xF5BA0                       # inc edi; cmp edi,8; jl
END_VA = 0xF5BA6
RETAIL_LOOP = bytes.fromhex(
    "eb068d9b0000000033d28bcfe8c7aef7ff85c0740ac7051ce2b9000000f041a81074458bcee87e9407008bd78bcee825daffffba605651008bce"
    "e81988f7ffb901000000e88f0900006a006a006a006a006a006a00b974bfe600e8b92af4ff33d28bc8e80042f9ff4783ff087c9a"
)


def _build() -> bytes:
    out = bytearray()

    def call(target):
        out.extend(b"\xe8" + struct.pack("<i", target - (LOOP_VA + len(out) + 5)))

    def next_controller():
        out.extend(b"\x74" + struct.pack("<b", NEXT_VA - (LOOP_VA + len(out) + 2)))

    out += bytes.fromhex("33d28bcf")                    # xor edx,edx; mov ecx,edi
    call(0x70A10)                                       # eax = fresh presses of controller edi
    out += bytes.fromhex("85c0")
    next_controller()                                   # nothing pressed
    out += bytes.fromhex("c7051ce2b9000000f041")        # demo clock back to 30 seconds
    out += bytes.fromhex("6685c0")                      # test ax,ax: any button, not the sticks
    next_controller()
    out += bytes.fromhex("6aff33d28bcf")                # push -1; xor edx,edx; mov ecx,edi
    call(0x70A50)                                       # mute everything held on this controller
    out += bytes.fromhex("8bce")
    call(0x16EFE0)
    out += bytes.fromhex("8bd78bce")
    call(0xF3590)                                       # the controller that leads
    out += bytes.fromhex("ba605651008bce")
    call(0x6E390)                                       # open the main menu
    out += bytes.fromhex("6a0159")                      # ecx = 1
    call(0xF6510)
    out += bytes.fromhex("33c0" + "50" * 6 + "b974bfe600")
    call(0x38650)
    out += bytes.fromhex("33d28bc8")
    call(0x89DA0)
    out += b"\xeb" + struct.pack("<b", END_VA - (LOOP_VA + len(out) + 2))   # one press is enough: leave the loop
    out += b"\x90" * (NEXT_VA - LOOP_VA - len(out))
    out += bytes.fromhex("4783ff08") + b"\x7c" + struct.pack("<b", LOOP_VA - END_VA)
    if len(out) != END_VA - LOOP_VA:
        raise AssertionError("the start screen loop does not fit")
    return bytes(out)


SITES = (("start screen: every button starts", LOOP_VA, RETAIL_LOOP, _build()),)


def status(payload: bytes) -> str:
    return rdata.status(payload, SITES)


def read_settings(payload: bytes) -> dict:
    state = status(payload)
    return {"status": state, "title_any_button": state == "applied"}


def apply(payload: bytes):
    """(patched payload, receipt). A second run changes nothing; anything else than the retail loop is refused."""
    return rdata.apply(payload, SITES, "any button starts")


def verify(payload: bytes) -> dict:
    return {"owner": OWNER, "status": status(payload), "sites": [{"label": s[0], "va": f"0x{s[1]:x}"} for s in SITES],
            "experimental": True, "runtime_witnessed": False}
