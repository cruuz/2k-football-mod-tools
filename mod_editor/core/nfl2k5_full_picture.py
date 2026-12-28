"""b81: the picture fills the whole screen, without the black border.

The game draws into a 720x480 frame and keeps a border free for old televisions: FUN_00066670 turns a rectangle of exactly
720x480 into 40..680 x 16..464. FUN_00066720, the set-up of every 2D and 3D camera, calls it twice: at 0x66744 for the
camera's own coordinates (they stay 640x448, so every screen keeps its layout) and at 0x66769 for the window in the frame.
It then takes half the window as the layout's middle; that now comes from the coordinates (0x66779, 0x667BC).
Only the second call changes: it goes to a small routine in the unused FUN_00066C80, which leaves the window at the whole
frame. Its left edge is 1/16 instead of 0; the clip truncates that to 0, and the widescreen step can tell these cameras
from the few that always covered the frame (fades, tints).

The layout then grows by 1.125 across and 1.0714 up, so letters are 5 % wider. The 3D picture is corrected exactly: the
frame's 480i factor (0x4E7F10) becomes 480/448, which makes its rectangle 640x480, and the widescreen step takes its full
picture form (nfl2k5_widescreen: 3D by 4/3 at 16:9, 2D by 1.2444). The stadium board's live picture (FUN_00098860) reads
the whole frame instead of 40, 16 and on.

The console's own widescreen setting (0xB347E8) is made exact too. The game takes a square root there (FUN_00066B20, call at
0x66C03) and ends up 14 % too wide; without it the rectangle is exactly 16:9. Where our widescreen step is on, that setting
would narrow the world a second time, so the game no longer reads it (0x66907).

Films (the player FUN_00178150: four at the start, the reels of the Features menu) are 640x480 pictures. With the widescreen
step they stood in the 4:3 middle, and a wide film inside its 4:3 picture had black on all four sides. They now cover the
frame in their true shape: 640 across, so rows 60..419 at 16:9. The Visual Concepts film has only rows 90..389; its edge
rows are mirrored outwards. The two training films keep their whole 4:3 picture: they show buttons at its lower edge.

Replays: the black strips above and below them, the wide look of 2004 on a 4:3 screen, are gone with the widescreen step.

First Person Football (b82): the helmet seen from inside (bars, face shield, pad with the name) and the marks in it have two
flat cameras of their own. The widescreen step took them for score cameras and pushed them into the 4:3 middle: shell and
shield ended with an upright edge, the stadium stood bare beside them. They cover the whole frame now, as in the original.
"""
from __future__ import annotations

import struct

from .nfl2k5_bump_strength import _section_for_offset, _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_full_picture"
BUILD_CAPTION = "Picture fills the whole screen"
HELP_TEXT = "Takes away the black border around the game, so the picture reaches all four edges in xemu."
REQUESTS = ()                     # in place: no executable cave, data or file growth
CALL_VA, INSET_VA, ROUTINE_VA, FACTOR_VA, BOARD_VA = 0x66769, 0x66670, 0x66C80, 0x4E7F10, 0x988E4
ROOT_VA, SETTING_VA = 0x66C03, 0x66907
LEFT_EDGE = 1.0 / 16.0
RETAIL_ROUTINE = bytes.fromhex("51e8dafdffffd95c2400d9059c414e0051d8742404d91c24e8e3a7fbffd1e059c39090909090909090")
ACROSS, UP = 720.0 / 640.0, 480.0 / 448.0      # frame pixels for one unit of the 640x448 layout
SCALE_VA, HALVES_VA = ROUTINE_VA + 25, ROUTINE_VA + 33


def _call(target: int, at: int = CALL_VA) -> bytes:
    return b"\xe8" + struct.pack("<i", target - at - 5)


def _board(across: float, up: float, left: float, top: float) -> bytes:
    """mov dword [esi+20h/24h/28h/2Ch], value: size and offset of the board's picture in the frame."""
    return b"".join(b"\xc7\x46" + bytes([at]) + struct.pack("<f", value)
                    for at, value in ((0x20, across), (0x24, up), (0x28, left), (0x2C, top)))


ROUTINE = (b"\x81\x79\x10" + struct.pack("<f", 720.0) + b"\x75\x0f"      # cmp [ecx+10h],720.0 ; jne end
           + b"\x81\x79\x14" + struct.pack("<f", 480.0) + b"\x75\x06"    # cmp [ecx+14h],480.0 ; jne end
           + b"\xc7\x01" + struct.pack("<f", LEFT_EDGE) + b"\xc3"        # mov [ecx],1/16 ; end: ret
           + struct.pack("<4f", ACROSS, UP, 0.5 / ACROSS, 0.5 / UP))      # numbers for the sites below

# Four places put a picture or a window into the frame themselves and count one unit as one pixel.
# The play diagrams of the call screen (FUN_00144AA0): both corners plus the frame's origin; now scaled first.
DIAGRAM_VA = 0x144F59
RETAIL_DIAGRAM = bytes.fromhex("d9442430d803d91bd9442434d84304d95b04d94424308b750cd806d91ed9442434d84604d95e04")
DIAGRAM = (b"\x8b\x75\x0c" + b"\x0f\x12\x03" + b"\x0f\x16\x06"            # mov esi,[ebp+0Ch] ; movlps xmm0,[ebx] ; movhps xmm0,[esi]
           + b"\x0f\x12\x15" + struct.pack("<I", SCALE_VA) + b"\x0f\x16\xd2"  # movlps xmm2,[scale] ; movlhps xmm2,xmm2
           + b"\x0f\x59\xc2" + b"\x0f\x12\x4c\x24\x30" + b"\x0f\x16\xc9"  # mulps xmm0,xmm2 ; movlps xmm1,[esp+30h] ; movlhps xmm1,xmm1
           + b"\x0f\x58\xc1" + b"\x0f\x13\x03" + b"\x0f\x17\x06")          # addps xmm0,xmm1 ; movlps [ebx],xmm0 ; movhps [esi],xmm0
# A scrolling list (FUN_00364510) starts 121 rows down; the number is used nowhere else.
LIST_TOP_VA = 0x584208
# The player's model on a menu page (0x3697E8): x, y, width and height of its window; its coordinates stay as they are.
MODEL_VA, MODEL_HALVES = 0x3697E8, (0x35B790, 0x35B7B6, 0x35B7C3, 0x35B7D2)


# A scene dissolve (FUN_000FAE40) lays the previous frame over the new one, from the window's corner on and one unit for one
# pixel. The whole frame is 640x448 units now; with the frame's own 720x480 the old picture jumped to 112 % of its size.
DISSOLVE_W_VA, DISSOLVE_H_VA = 0xFAE98, 0xFAEB9
RETAIL_DISSOLVE_W = b"\x0f\xb7\x48\x12" + b"\x89\x4c\x24\x10"                       # movzx ecx,[eax+12h] ; mov [esp+10h],ecx
RETAIL_DISSOLVE_H = b"\x8b\x40\x10" + b"\x25\xff\xff\x00\x00" + b"\x89\x44\x24\x14"    # mov eax,[eax+10h] ; and eax,FFFFh ; mov [esp+14h],eax
DISSOLVE_W = b"\xc7\x44\x24\x10" + struct.pack("<I", 640)
DISSOLVE_H = b"\xc7\x44\x24\x14" + struct.pack("<I", 448) + b"\x90" * 4


def _model(across: float, up: float) -> bytes:
    """push height, width, y, x."""
    return b"".join(b"\x68" + struct.pack("<f", value) for value in (323.0 * up, 282.0 * across, 86.0 * up, 333.0 * across))


SITES = (
    ("window_call", CALL_VA, _call(INSET_VA), _call(ROUTINE_VA)),
    ("window_routine", ROUTINE_VA, RETAIL_ROUTINE, ROUTINE),
    # FUN_00066720 takes half the window as the middle of the layout: read the layout's own 640x448 rectangle instead
    ("layout_centre", 0x66779,
     bytes.fromhex("d98360020000d8a350020000"), bytes.fromhex("d98340020000d8a330020000")),
    ("layout_middle", 0x667BC,
     bytes.fromhex("d98364020000d8a354020000"), bytes.fromhex("d98344020000d8a334020000")),
    # Three 2D pictures use the bare camera set-up, one unit for one pixel of the frame: the panel beside the call screen's
    # live picture (Last play, Offense chose), a second call screen frame and the stadium music editor. The game's own 2D
    # set-up places them exactly the same in the retail picture, and it follows the full one.
    ("call_panel", 0x71BED, _call(0x2BC60, 0x71BED), _call(0x66930, 0x71BED)),
    ("call_frame", 0xAC3EE, _call(0x2BC60, 0xAC3EE), _call(0x66930, 0xAC3EE)),
    ("music_editor", 0x359A05, _call(0x2BC60, 0x359A05), _call(0x66930, 0x359A05)),
    ("world_height", FACTOR_VA, struct.pack("<f", 55.0 / 48.0), struct.pack("<f", 480.0 / 448.0)),
    ("console_16_9", ROOT_VA, _call(0x66380, ROOT_VA), _call(0x662E0, ROOT_VA)),      # square root -> the value itself
    ("board_picture", BOARD_VA, _board(1024.0, 512.0, 40.0, 16.0),
     _board(1024.0 * ACROSS, 512.0 * UP, 0.0, 0.0)),
    ("diagram_window", DIAGRAM_VA, RETAIL_DIAGRAM, DIAGRAM),
    ("dissolve_width", DISSOLVE_W_VA, RETAIL_DISSOLVE_W, DISSOLVE_W),
    ("dissolve_height", DISSOLVE_H_VA, RETAIL_DISSOLVE_H, DISSOLVE_H),
    ("list_top", LIST_TOP_VA, struct.pack("<f", 121.0), struct.pack("<f", 121.0 * UP)),
    ("model_window", MODEL_VA, _model(1.0, 1.0), _model(ACROSS, UP)),
) + tuple((f"model_half_{n}", va, b"\xd8\x0d" + struct.pack("<I", 0x4E4184), b"\xd8\x0d" + struct.pack("<I", HALVES_VA + 4 * (n % 2)))
          for n, va in enumerate(MODEL_HALVES))


# only together with the widescreen step: je -> jmp, the console's setting always reads as off
SETTING_SITE = ("console_setting", SETTING_VA, b"\x74\x09", b"\xeb\x09")

# Films, only together with the widescreen step (its numbers: 2D factor and its reciprocal).
FILM_SETUP_VA, FILM_SETUP_END = 0x178286, 0x1783B4        # the 2D camera, then four corners from its rectangle
FILM_DRAW_VA, FILM_DRAW_END = 0x1785C8, 0x17862E          # the four corners, one after the other
RETAIL_FILM_SETUP = bytes.fromhex(
    "e8a5e6eeffb9080000008db424100600008d7c2420f3a5d9442430d864242051d91c24e812fdffffd944242451d86424388944241cd91c24e8fd"
    "fcffff89442414db442414ba0000803f89542428895c242cd95c241c895c2424db4424188b44241c895c24200f28442420d95c24180f29442460"
    "db84244c0100008b4c24188954242889442424d95c2414895c242cd9442414895c2420db8424480100000f2844242089542428d95c24140f2944"
    "2470d8742414895c242c895c2424894c24200f284424200f298424800000008954242889442424895c242c894c24200f284424200f2984249000"
    "0000d95c2414d9442418d84c2414d95c2418d944241cd8642418d80d84414e00d95c2464d94424188b542464d844246489942484000000d95c24"
    "748b44247489842494000000")
RETAIL_FILM_DRAW = bytes.fromhex(
    "8b4424508b4c24585051e8b945ebff8d4c2460e89044ebff8b54244c8b4424585250e8a145ebff8d4c2470e87844ebff8b4c24508b5424545152"
    "e88945ebff8d8c2480000000e85d44ebff8b44244c8b4c24545051e86e45ebff8d8c2490000000e84244ebff")
# (row of the film counted from its middle, place in the picture 0..1), from top to bottom; the last row is +240
FILM_ROWS = ((-240.0, 0.0), (240.0, 1.0))
FILM_VC_ROWS = ((-240.0, 180 / 480), (-150.0, 92 / 480), (150.0, 388 / 480), (240.0, 300 / 480))   # rows 90..389, edges mirrored


# The second way to show the field (FUN_0005F460, table 0x4E6EF0) is for replays: 3/4 of the height between black strips, the
# wide look of 2004 on a 4:3 screen. On a wide screen it takes the numbers of the normal way (0x4E6EC8): same width of the
# scene, more of it above and below. Its number stays 1, so the game still knows that a replay runs.
REPLAY_VIEW_VA = 0x4E6F00                               # height of the scene; then top, left, width and height of its window
RETAIL_REPLAY_VIEW, REPLAY_VIEW = struct.pack("<5f", .75, .125, 0, 1, .75), struct.pack("<5f", 1, 0, 0, 1, 1)


# First Person Football: FUN_0007BB40 sets its helmet up, only while that option is on. It makes two 2D cameras, 0xB5EB50
# (bars, face shield) and 0xB5EE10 (pad, name, marks, the closing eyelids). Same calls in the same order; the addresses are
# kept in edi and esi, which makes room for the two windows' new left edge: 0, not 1/16, so no 4:3 middle for them.
HELMET_VA, HELMET_CAMERAS = 0x7BF22, (0xB5EB50, 0xB5EE10)
RETAIL_HELMET = bytes.fromhex(
    "b950ebb500e804aafeffb910eeb500e8faa9feff68e0dc4e00baf0dc4e00b910eeb500e8a6fefaffb950ebb500e84c280c00b910eeb500e84228"
    "0c00680000803f83caff8d4c2424e8411735008d542420b950ebb500e883290c008d542420b910eeb500e875290c00")


# The arrows of that view (an opponent comes from the left, from behind, from the right) stand so many units from the window's
# edges: from the side, from below for the one behind, from below for the two others. The game takes the window's own size for that; it is the
# whole 720x480 frame now, the layout still 640x448. Without the difference they stood 40 and 16 units too far out, half gone.
ARROWS_VA, ARROWS_RETAIL = 0x4EDBF0, (10.0, 30.0, 35.0)
ARROWS = (10.0 + 40.0, 30.0 + 16.0, 35.0 + 16.0)


def _helmet_code() -> bytes:
    a = _wide()._Asm(HELMET_VA)
    u32 = lambda v: struct.pack("<I", v)
    bars, marks = HELMET_CAMERAS
    a.emit(b"\xbf" + u32(bars), b"\x8b\xcf")                   # mov edi,bars ; mov ecx,edi
    a.call(0x66930)
    a.emit(b"\xbe" + u32(marks), b"\x8b\xce")                  # mov esi,marks ; mov ecx,esi
    a.call(0x66930)
    a.emit(b"\x68" + u32(0x4EDCE0), b"\xba" + u32(0x4EDCF0), b"\x8b\xce")
    a.call(0x2BDF0)
    a.emit(b"\x89\x5e" + struct.pack("<b", bars + 0x250 - marks))      # mov [bars+250h],ebx: ebx is 0 all through here
    a.emit(b"\x89\x9e" + u32(0x250))                          # mov [marks+250h],ebx
    for camera in (b"\x8b\xcf", b"\x8b\xce"):
        a.emit(camera)
        a.call(0x13E7A0)
    a.emit(b"\x68" + struct.pack("<f", 1.0), b"\x83\xca\xff", b"\x8d\x4c\x24\x24")
    a.call(0x3CD6B0)
    for camera in (b"\x8b\xcf", b"\x8b\xce"):
        a.emit(b"\x8d\x54\x24\x20", camera)
        a.call(0x13E900)
    return a.finish().ljust(len(RETAIL_HELMET), b"\x90")


def _film_code() -> tuple[bytes, bytes]:
    """(the camera and the choice of rows, then the drawing loop and its numbers; the jump to that loop)."""
    wide = _wide()
    a = wide._Asm(FILM_SETUP_VA)
    f32, u32 = (lambda v: struct.pack("<f", v)), (lambda v: struct.pack("<I", v))
    a.call(0x66930)                                             # the game's own 2D camera, at [esp+3E0h]
    a.emit(b"\x83\xa4\x24" + u32(0x3E0 + 0x250) + b"\x00")      # its window starts at 0, not 1/16: no 4:3 middle for it
    a.emit(b"\x89\x5c\x24\x18")                                # [esp+18h] (loudness) = 0: not yet set, as before
    a.emit(b"\x89\x5c\x24\x68", b"\xc7\x44\x24\x6c" + f32(640.0))              # left 0, right 640
    a.emit(b"\xa1" + u32(wide.STRETCH_VA), b"\x89\x44\x24\x64")                  # height factor
    a.emit(b"\xb8")
    a.emit(u32(0))
    rows_at = len(a.code) - 4
    a.emit(b"\x8b\x8c\x24" + u32(0x1E0))                       # ecx = first two letters of the film's name
    a.emit(b"\x81\xf9" + "vc".encode("utf-16le"))
    a.jcc_short(0x85, "not_vc")
    a.emit(b"\x83\xc0" + bytes([8 * len(FILM_ROWS)]))           # its rows come next
    a.label("not_vc")
    a.emit(b"\x81\xf9" + "ti".encode("utf-16le"))               # tips_offense, tips_defense: the whole 4:3 picture
    a.jcc_short(0x85, "chosen")
    a.emit(b"\xc7\x44\x24\x64" + f32(1.0))
    a.emit(b"\x68" + f32(320.0), b"\xd9\x04\x24", b"\xd8\x0d" + u32(wide.INV_STRETCH_VA))     # half its width
    a.emit(b"\xd9\xc0", b"\xd8\x2c\x24", b"\xd9\x5c\x24\x6c", b"\xd8\x04\x24", b"\xd9\x5c\x24\x70", b"\x59")
    a.label("chosen")
    a.emit(b"\x89\x44\x24\x60")
    a.jmp_abs(FILM_SETUP_END)
    a.label("draw")
    a.emit(b"\x8b\x74\x24\x60")                                # esi = rows
    a.label("row")
    a.emit(b"\xd9\x44\x24\x4c", b"\xd8\x64\x24\x50", b"\xd8\x4e\x04", b"\xd8\x44\x24\x50", b"\xd9\x5c\x24\x70")    # v
    a.emit(b"\xd9\x06", b"\xd8\x4c\x24\x64", b"\xd8\x05")
    a.emit(u32(0))
    middle_at = len(a.code) - 4
    a.emit(b"\xd9\x5c\x24\x74")                                # y = 224 + row * factor
    for u, x in ((0x54, 0x6C), (0x58, 0x68)):                   # right, then left: the way round the game draws it
        a.emit(b"\xff\x74\x24\x70", b"\xff\x74\x24" + bytes([u + 4]))
        a.call(0x2CB90)
        a.emit(b"\x68" + f32(1.0), b"\xff\x74\x24\x78", b"\xff\x74\x24" + bytes([x + 8]))
        a.call(0x2CB50)
    a.emit(b"\x83\xc6\x08", b"\x81\x7e\xf8" + f32(240.0))
    a.jcc_short(0x85, "row")
    a.jmp_abs(FILM_DRAW_END)
    rows = a.here
    for row in (*FILM_ROWS, *FILM_VC_ROWS):
        a.emit(struct.pack("<2f", *row))
    middle = a.here
    a.emit(f32(224.0))
    code, draw = bytearray(a.finish()), a.labels["draw"]
    code[rows_at:rows_at + 4], code[middle_at:middle_at + 4] = u32(rows), u32(middle)
    if len(code) > len(RETAIL_FILM_SETUP):
        raise AssertionError("the film routine does not fit")
    jump = b"\xe9" + struct.pack("<i", draw - FILM_DRAW_VA - 5)
    return bytes(code).ljust(len(RETAIL_FILM_SETUP), b"\x90"), jump.ljust(len(RETAIL_FILM_DRAW), b"\x90")


class FullPictureError(ValueError):
    pass


def _wide():
    from . import nfl2k5_widescreen as widescreen
    return widescreen


_FILM_SETUP, _FILM_DRAW = _film_code()
WIDE_SITES = (SETTING_SITE, ("film_camera", FILM_SETUP_VA, RETAIL_FILM_SETUP, _FILM_SETUP),
              ("film_corners", FILM_DRAW_VA, RETAIL_FILM_DRAW, _FILM_DRAW),
              ("replay_view", REPLAY_VIEW_VA, RETAIL_REPLAY_VIEW, REPLAY_VIEW),
              ("helmet_cameras", HELMET_VA, RETAIL_HELMET, _helmet_code()),
              ("helmet_arrows", ARROWS_VA, struct.pack("<3f", *ARROWS_RETAIL), struct.pack("<3f", *ARROWS)))
# Newer than the released step: a disc built before still has the original bytes there. It reads as applied; apply adds them.
LATER = frozenset({"helmet_cameras", "helmet_arrows"})


def _wide_aspect(payload: bytes, full: bool) -> str | None:
    """The aspect of the widescreen step if it is in the asked form, else None."""
    wide = _wide()
    for aspect in wide.ASPECTS:
        if wide._site_state(payload, wide._sites(payload, aspect, full=full)) == "applied":
            return aspect
    return None


def _wide_older(payload: bytes) -> str | None:
    """The aspect of a widescreen step from an earlier version (apply brings it up to date first)."""
    wide = _wide()
    return next((aspect for aspect in wide.ASPECTS if wide.older_form(payload, aspect)), None)


def _wide_present(payload: bytes) -> bool:
    """Any version of the widescreen step is in this executable (one we do not know is refused, never half converted)."""
    wide = _wide()
    return XbeImage(payload).read(wide.CODE_VA, wide.CODE_CAVE_SIZE) != wide.RETAIL_CODE_CAVE


def _own_state(payload: bytes) -> str:
    image = XbeImage(payload)
    found = {"retail" if image.read(va, len(old)) == old else "applied" if image.read(va, len(old)) == new else "foreign"
             for _label, va, old, new in SITES}
    state = found.pop() if len(found) == 1 else "foreign"
    wide = state == "applied" and _wide_present(payload)
    return state if all(image.read(va, len(old)) in ((new, old) if wide and label in LATER else (new,) if wide else (old,))
                        for label, va, old, new in WIDE_SITES) else "foreign"


def _missing(payload: bytes) -> tuple:
    """The places an applied step from an earlier version does not have yet."""
    image = XbeImage(payload)
    return tuple(site for site in WIDE_SITES if site[0] in LATER and image.read(site[1], len(site[2])) == site[2])


def status(payload: bytes) -> str:
    """'retail', 'applied' or 'foreign'. The widescreen step, where it is on, must have the matching form."""
    try:
        state = _own_state(payload)
        if state == "foreign":
            return "foreign"
        if _wide_present(payload) and _wide_aspect(payload, state == "applied") is None \
                and not (state == "retail" and _wide_older(payload)):
            return "foreign"
        return state
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def _write(payload: bytes, wanted: str) -> tuple[bytes, dict]:
    state = status(payload)
    if state == "foreign":
        raise FullPictureError("the camera or widescreen routines in this executable are not the ones this option knows; "
                               "rebuild from a supported USA retail source")
    missing = _missing(payload) if state == "applied" and _wide_present(payload) else ()
    if state == wanted and not (missing and wanted == "applied"):
        return payload, {"already_applied": True, "changed_bytes": 0, "edits": []}
    source, older = payload, _wide_older(payload)
    if older:
        payload, _receipt = _wide().apply(payload, older)
    image, out = XbeImage(payload), bytearray(payload)
    header, edits, touched = struct.unpack_from("<I", payload, 0x108)[0], [], set()

    def put(label: str, at: int, before: bytes, after: bytes) -> None:
        if bytes(out[at:at + len(before)]) != before or len(before) != len(after):
            raise FullPictureError(f"{label}: unexpected bytes")
        if before != after:
            out[at:at + len(after)] = after
            edits.append({"label": label, "file_offset": hex(at), "bytes": len(after)})
            if at >= header:
                touched.add(_section_for_offset(_sections(payload), at).index)

    for label, va, old, new in missing if state == wanted else SITES + (WIDE_SITES if _wide_present(payload) else ()):
        if state != wanted and (label, va, old, new) in missing:
            continue                                                # an earlier version going back: nothing there to undo
        put(label, image.offset(va, len(old)), *((old, new) if wanted == "applied" else (new, old)))
    aspect = _wide_aspect(payload, state == "applied") if _wide_present(payload) else None
    if aspect is not None and state != wanted:
        wide = _wide()
        normal, full = wide._sites(payload, aspect), wide._sites(payload, aspect, full=True)
        for (label, at, _r, small), (_label, _at, _retail, big) in zip(normal, full):
            if label == "hook":          # may belong to the 4:3 menus owner, which forwards to the same address
                continue
            put("widescreen_" + label, at, *((small, big) if wanted == "applied" else (big, small)))
    for section in _sections(bytes(out)):
        if section.index in touched:
            out[section.header_offset + 36:section.header_offset + 56] = section_digest(bytes(out), section)
    result = bytes(out)
    if status(result) != wanted:
        raise FullPictureError("full picture read-back failed")
    return result, {"edits": edits, "widescreen": aspect, "code_bytes": 0, "writable_bytes": 0, "readonly_bytes": 0,
                    "changed_bytes": sum(a != b for a, b in zip(source, result))}


def apply(payload: bytes) -> tuple[bytes, dict]:
    """After the widescreen step and its 4:3 menus: they take their full picture form here."""
    return _write(payload, "applied")


def restore(payload: bytes) -> tuple[bytes, dict]:
    """The black border back (a source built with the option on, rebuilt with it off)."""
    return _write(payload, "retail")


__all__ = ["BUILD_CAPTION", "HELP_TEXT", "FullPictureError", "LATER", "OWNER", "REQUESTS", "SETTING_SITE", "SITES", "WIDE_SITES", "apply", "restore", "status"]
