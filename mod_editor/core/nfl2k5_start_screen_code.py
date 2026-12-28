"""The code of the SOFTDRINK 2K28 start screen (USA Xbox). EXPERIMENTAL / UNWITNESSED.

One routine (0xF58D0) draws all three pictures and, on the start screen, the game's own text "Press START" (edi, null
while it blinks off). The patch rewrites it inside its own 448 bytes: a DXT1 picture is drawn from its 480 rows, and
while edi is set the prompt rows go over their place. Any other picture (the SEGA logo) is drawn whole; on a widescreen
build it keeps its 4:3 shape in the middle. The space of the text code holds the corner tables.

The game insets its 2D screens 40 pixels at the sides and 16 at top and bottom. The start screen's camera 0xB9DF20 is
set up in one place (0xF5CA0); the same routine space holds a wrapper that then opens the camera's target to the whole
frame and lets the game rebuild it (0x2B510). A target that starts at 0 is also left alone by the widescreen option.

The boot page carries the thanks to the helpers, so it stands 7 seconds instead of 5: one number in the game's list of
its two boot pages. The game loads behind it and reads no controller there, so no button ever skipped this page.

The pictures and the option are nfl2k5_start_screen.
"""
from __future__ import annotations

import struct

from . import nfl2k5_rdata_sites as rdata

OWNER = "nfl2k5_start_screen"
DRAW_VA, DRAW_END = 0xF58D0, 0xF5A90
TABLE_VA = 0xF59C0                                      # 64 byte steps: picture, prompt, whole picture
CAMERA_CALL_VA = 0xF5CA0
CAMERA = 0xB9DF20
PAGE_TIME_VA = 0x4E9724                                 # first of the list: name, seconds; read at 0x7496E
RETAIL_SECONDS, PAGE_SECONDS = struct.pack("<f", 5.0), struct.pack("<f", 7.0)
PROMPT_ROWS = (434, 462)                                # inside 432..463: two rows of air for the filter
RETAIL_DRAW = bytes.fromhex(
    "558bec83e4f081ecbc030000568d8c24100100008bf0e89554f3ffb920dfb900e88b53f3ff85f60f84820100008d8c2490000000e897adf3ff6a"
    "008d842494000000506a0633d233c989b424cc000000e87b79f3ff6a006a00e86272f3ff8b0de8e1b9008b15d4e1b900a1d0e1b900515250e809"
    "72f3ff6a00680000803fe83d72f3ff8b0de8e1b9008b15d4e1b900a1e0e1b900515250e8e471f3ff680000803f6a00e81872f3ff8b0de8e1b900"
    "8b15e4e1b900a1d0e1b900515250e8bf71f3ff680000803f680000803fe8f071f3ff8b0de8e1b9008b15e4e1b900a1e0e1b900515250e89771f3"
    "ffe84270f3ff85ff0f84b9000000684cbfe600ba464f4e5433c9e809f0f4ff8bf085f60f849e0000008d4c2410e8360ff5ff8bd68d4c2410e8bb"
    "0ff5ffba010000008d4c2410e85d11f5ffba030000008d4c2410e8ef0ff5ffd905e8e1b900d825d8e1b90083ec0c8d4c241cd80d84414e00d95c"
    "2408d905d4e1b900d805a4414e00d95c2404d905e0e1b900d805d0e1b900d80d84414e00d91c24e81810f5ffba000000ff8d4c2410e8ea10f5ff"
    "bac0c0c0ff8d4c2410e8fc10f5ff8bd78d4c2410e8a119f5ff8d8c2410010000e8f551f3ff5e8be55dc3"
)
RETAIL_CALL = bytes.fromhex(
    "e88b0cf7ff"
)


def _quad(x0, x1, y0, y1, v0, v1):
    """Four corners u, v, x, y in the game's order; y runs down from 0 to 448, x from 0 to 640."""
    return b"".join(struct.pack("<4f", *c) for c in ((0, v0, x0, y0), (1, v0, x1, y0), (0, v1, x0, y1), (1, v1, x1, y1)))


def _build(wide: bool) -> tuple[bytes, int]:
    """(the 448 bytes, address of the camera wrapper)."""
    out = bytearray()

    def here():
        return DRAW_VA + len(out)

    def call(target, op=b"\xe8"):
        out.extend(op + struct.pack("<i", target - (here() + 5)))

    def u32(value):
        return struct.pack("<I", value)

    out += bytes.fromhex("558bec83e4f081ecb80300005356")   # frame; push ebx; push esi (esp 16 byte aligned)
    out += bytes.fromhex("8bf0" "8d8c2410010000")          # esi = picture; ecx = room for the active camera
    call(0x2AD80)
    out += b"\xb9" + u32(CAMERA)
    call(0x2AC80)
    out += bytes.fromhex("85f6") + b"\x74\x00"
    skip_all = len(out) - 1
    out += b"\xbb" + u32(TABLE_VA + 128)                   # whole picture
    out += bytes.fromhex("807e0d0c" "7505") + b"\xbb" + u32(TABLE_VA)     # DXT1: picture without the prompt rows
    again = here()
    out += bytes.fromhex("8d8c2490000000")
    call(0x306A0)                                       # material
    out += bytes.fromhex("89b424c0000000" "6a00" "8d842494000000" "50" "6a06" "33d2" "33c9")
    call(0x2D2A0)                                       # begin strip
    corner = here()
    out += bytes.fromhex("ff7304" "ff33")
    call(0x2CB90)                                       # u, v
    out += b"\xff\x35" + u32(0xB9E1E8) + bytes.fromhex("ff730c" "ff7308")
    call(0x2CB50)                                       # x, y, z
    out += bytes.fromhex("83c310" "f6c33f") + b"\x75"
    out += struct.pack("<b", corner - (here() + 1))
    call(0x2CA00)                                       # end
    out += bytes.fromhex("85ff") + b"\x74\x00"
    skip_prompt = len(out) - 1
    out += b"\x81\xfb" + u32(TABLE_VA + 64) + b"\x74"      # after the picture: once more with the prompt table
    out += struct.pack("<b", again - (here() + 1))
    for at in (skip_all, skip_prompt):
        out[at] = len(out) - at - 1
    out += bytes.fromhex("8d8c2410010000")
    call(0x2AC80)                                       # the camera that was active before
    out += bytes.fromhex("5e5b8be55dc3")
    wrapper = here()
    call(0x66930)                                       # the game's own set-up (ecx = camera)
    out += b"\xb9" + u32(CAMERA) + bytes.fromhex("33c0" "898150020000" "898154020000")
    out += b"\xdb\x05" + u32(0xA6A9D0) + bytes.fromhex("d99960020000")    # the game's own frame size, 720 x 480
    out += b"\xdb\x05" + u32(0xA6A9D4) + bytes.fromhex("d99964020000")
    call(0x2B510, b"\xe9")
    if here() > TABLE_VA:
        raise AssertionError("the start screen routine does not fit")
    out += b"\x90" * (TABLE_VA - here())
    p0, p1 = PROMPT_ROWS
    out += _quad(0, 640, 0, 448, 0, 480 / 512)
    out += _quad(0, 640, 448 * p0 / 480, 448 * p1 / 480, (p0 + 48) / 512, (p1 + 48) / 512)
    out += _quad(80, 560, 0, 448, 0, 1) if wide else _quad(0, 640, 0, 448, 0, 1)
    out += b"\x90" * (DRAW_END - here())
    return bytes(out), wrapper


def sites(wide: bool):
    code, wrapper = _build(wide)
    return (("start screen: draws the new pictures", DRAW_VA, RETAIL_DRAW, code),
            ("start screen: camera over the whole frame", CAMERA_CALL_VA, RETAIL_CALL,
             b"\xe8" + struct.pack("<i", wrapper - (CAMERA_CALL_VA + 5))),
            ("boot page: 7 seconds", PAGE_TIME_VA, RETAIL_SECONDS, PAGE_SECONDS))


SITES = {"16:9": sites(True), "4:3": sites(False)}


def aspect(payload: bytes):
    """The version in this executable: "16:9", "4:3" or None."""
    return next((k for k, s in SITES.items() if rdata.status(payload, s) == "applied"), None)


def status(payload: bytes) -> str:
    return "applied" if aspect(payload) else rdata.status(payload, SITES["16:9"])


def apply(payload: bytes, *, wide: bool):
    """(patched payload, receipt). The other version is replaced; a foreign routine is refused."""
    want, have = "16:9" if wide else "4:3", aspect(payload)
    steps = SITES[want]
    if have and have != want:
        steps = tuple((new[0], new[1], old[3], new[3]) for old, new in zip(SITES[have], SITES[want]))
        steps = tuple(s for s in steps if s[2] != s[3])
    payload, receipt = rdata.apply(payload, steps, "start screen")
    return payload, {**receipt, "aspect": want}


def is_wide(payload: bytes) -> bool:
    """The widescreen option is in this executable: its call at 0x2ACA1 no longer goes to the game's own 0x28110 (its own
    status reads foreign once "4:3 menus in widescreen" has taken over that call)."""
    at = rdata.offset_of(payload, 0x2ACA1)
    return payload[at:at + 5] != b"\xe8" + struct.pack("<i", 0x28110 - 0x2ACA6)


def verify(payload: bytes) -> dict:
    return {"owner": OWNER, "status": status(payload), "aspect": aspect(payload),
            "sites": [{"label": s[0], "va": f"0x{s[1]:x}"} for s in SITES["16:9"]],
            "experimental": True, "runtime_witnessed": False}
