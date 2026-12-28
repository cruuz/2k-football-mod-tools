"""Widescreen menus stay 4:3 (USA Xbox). EXPERIMENTAL / UNWITNESSED.

In widescreen the menus spilled over on the left and right (2026-09-23). Widescreen v3 (nfl2k5_widescreen) widens every full-width perspective camera (hor+) and
pillarboxes the 2D menu frames, so in the front end the 3D studio behind the menus fills 16:9 while the menu art,
drawn to bleed off the 4:3 edge, now ends in the middle of the picture.

This allocator owner makes the front end pillarbox those cameras too, so the menus look like the 4:3 original with
black bars; gameplay keeps hor+. The widescreen cave classifies every activated camera (FUN_0002AC80 copies the
source into the active camera A6AFC0, then calls the cave at 0x2ACA1); a camera stamped 'DIAG' at +0x24C is
pillarboxed. The call at 0x2ACA1 enters this owner first:
* front end: PLAY_STATE [0xE602B8] == 0 (measured in the lab: 0 at the main menu, Team Select and after quitting a
  moment; 5, 0xB, 0xD, 0xE or 0x12 in a game);
* no game is loaded: GAME_LOADED [0xA83A10] == 0. The retail game setup 0x64710 writes 1 as its last act (0x649A5) and
  the teardown 0x649C0 writes 0 as its last act (0x64B03); nothing else writes it. PLAY_STATE alone is not enough: in
  Special Move practice (game mode [0xE5FF80] == 0) the retail update 0xE9210 returns before the play state machine, so
  the state stays 0 on the field and the practice was cut to 4:3 under a full-width sky (seen in the game on 2026-12-22);
* the active camera is perspective ([+0x220] != 0) and full width (target x0 <= 40, 680 <= x1 <= 720, the
  cave's own "full" test);
unless the copy already carries the widescreen's 'NONE' exemption, it stamps the active copy 'DIAG' and continues
into the widescreen cave unchanged. Anything else goes straight
to the cave. The source camera is never written; the stamp pad is "written by the two constructors, read by
nothing" but the cave.

The scene dissolve (0xFAE40) keeps the full width too. It draws the previous frame, faded, over the new one through its own
camera 0xA95250: orthographic, in pixels, on the 40..680 target. The cave takes that for a HUD camera and pillarboxes it,
so at every dissolve the old picture jumped to 84 % of its width with a second scorebug inside the new one (seen in the
game on 2026-12-22). Its copy is stamped 'NONE', in every play state. The colour fade beside it (0xFA700, camera 0xBA2930)
covers the whole 0..720 frame and was never narrowed. The lightning in the rain (0x533B0) is a white rectangle through a camera
of the dissolve's kind: narrowed, the bright sky ended at a hard edge left and right (seen in the game on 2026-12-24), so its copy
is stamped 'NONE' too.

With the new loading show (nfl2k5_loading_show, its switch) the studio before a game keeps it too (0xF4C54: the desk, then the wall with the two helmets while the game loads). Nothing flat
lies over it but the word LOADING, and the set is built wide enough for 16:9 (seen in the game on 2026-12-24), so its camera
0xA92290 goes straight to the widescreen cave, which widens it like the cameras on the field. ``apply`` installs the code
without that; ``widen_studio`` exchanges it in the same place.

The transitions (replay in and out, name film, touchdown, coin, electricity) are 3D scenes with a camera of their own, all drawn
by 0x57CE0. The game makes one ready 2 to 6 seconds early and draws it standing still, its parts parked just outside the 4:3 frame.
Widened like a field camera, that frame showed them: a black strip on the left and a white line on the right around every replay
(seen in the game on 2026-12-24). Its camera switch at 0x57DC5 enters a second piece of this owner, which lengthens the lens by
the world's own factor before the copy. The widening then gives back exactly the original left and right edge across the full
width; the shape stays true, top and bottom of the scene are cut instead.

The word before the entry keeps the cave address the call replaced, so the widescreen recognizer reads the site
through ``views`` as its own hook.
"""
from __future__ import annotations

import struct

from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_widescreen_menus"
CODE_SIZE = 128
REQUESTS = ((OWNER, "code", CODE_SIZE, 16),)
UI_LABEL = "Widescreen menus stay 4:3"
BUILD_CAPTION = "4:3 menus in widescreen"

PLAY_STATE_VA = 0xE602B8
GAME_LOADED_VA = 0xA83A10             # 1 from the end of the game setup to the end of its teardown
ACTIVE_CAMERA_VA = 0xA6AFC0
PERSPECTIVE_VA = ACTIVE_CAMERA_VA + 0x220
DISSOLVE_CAMERA_VA = 0xA95250         # 0xFAE40 draws the previous frame through it
STUDIO_CAMERA_VA = 0xA92290           # 0xF4C72 draws the studio before a game through it
COPY_END_VA = 0xA6B270                # where the camera switch's copy loop leaves eax, at the hook too
LIGHTNING_CAMERA_VA = 0xB17C30        # 0x533B0 draws the lightning in the rain, one white rectangle behind the stadium, through it
TRANSITION_HOOK_VA = 0x57DC5          # 0x57CE0 switches to the transition's own camera (ecx = the copy on its stack)
CAMERA_SWITCH_VA = 0x2AC80
LENS_OFFSET = 0x270
RETAIL_TRANSITION = b"\xe8" + struct.pack("<i", CAMERA_SWITCH_VA - (TRANSITION_HOOK_VA + 5))
TARGET_X0_VA = ACTIVE_CAMERA_VA + 0x250
TARGET_X1_VA = ACTIVE_CAMERA_VA + 0x260
STAMP_VA = ACTIVE_CAMERA_VA + 0x24C
X0_MAX = 0x42200000                  # 40.0f
X1_MIN = 0x442A0000                  # 680.0f
X1_MAX = 0x44340000                  # 720.0f
STAMP_DIAGRAM = 0x47414944           # 'DIAG' (nfl2k5_widescreen.STAMP_DIAGRAM)
STAMP_NONE = 0x454E4F4E              # 'NONE' (nfl2k5_widescreen.STAMP_NONE): exempt copies stay exempt


class WidescreenMenusError(ValueError):
    """Missing widescreen, a foreign hook, or a foreign allocation."""


def require(condition, message):
    if not condition:
        raise WidescreenMenusError(message)


def _widescreen():
    from . import nfl2k5_widescreen as widescreen
    return widescreen


def _u32(value):
    return struct.pack("<I", value & 0xFFFFFFFF)


def code_for(code_va, cave_va, studio=False):
    """(bytes filling CODE_SIZE, entry VA). Layout: the replaced cave address, then the entry. studio: wide before a game."""
    entry = code_va + 4
    body = bytearray(_u32(cave_va))
    tail = bytearray()
    # the conditional jumps land on the final `jmp cave`; sizes are fixed, so compute the offset at the end
    # The game's copy loop leaves eax = 0xA6B270 (its end, tested at 0x2AC9A); al = 0 puts it among the active camera's last
    # fields, within reach of one-byte offsets. The cave overwrites eax itself.
    near = lambda va: struct.pack("<b", va - (COPY_END_VA & ~0xFF))
    parts = [
        # at the hooked call ecx is still source - active (0x2AC85)
        b"\xb0\x00",
        b"\x81\xf9" + _u32(DISSOLVE_CAMERA_VA - ACTIVE_CAMERA_VA) + b"\x74\x08",
        b"\x81\xf9" + _u32(LIGHTNING_CAMERA_VA - ACTIVE_CAMERA_VA) + b"\x75\x07",
        b"\xc7\x40" + near(STAMP_VA) + _u32(STAMP_NONE),
        *((b"\x81\xf9" + _u32(STUDIO_CAMERA_VA - ACTIVE_CAMERA_VA), ("je",)) if studio else ()),      # wide like the field
        b"\x83\x3d" + _u32(PLAY_STATE_VA) + b"\x00", ("jne",),
        b"\x83\x3d" + _u32(GAME_LOADED_VA) + b"\x00", ("jne",),       # practice without a play state
        b"\x83\x78" + near(PERSPECTIVE_VA) + b"\x00", ("je",),
        b"\x81\x78" + near(TARGET_X0_VA) + _u32(X0_MAX), ("jg",),
        b"\x66\x81\x78" + near(TARGET_X1_VA + 2) + _u32(X1_MIN)[2:], ("jl",),      # 680.0 has no low half: the high one decides
        b"\x81\x78" + near(TARGET_X1_VA) + _u32(X1_MAX), ("jg",),
        b"\x80\x78" + near(STAMP_VA) + b"N", ("je",),                  # 'NONE', the only mark with an N first: the fade tint's
        b"\xc7\x40" + near(STAMP_VA) + _u32(STAMP_DIAGRAM),
    ]
    opcodes = {"jne": 0x75, "je": 0x74, "jg": 0x7F, "jl": 0x7C}
    size = sum(len(p) if isinstance(p, bytes) else 2 for p in parts)
    at = 0
    for p in parts:
        if isinstance(p, bytes):
            tail += p
            at += len(p)
        else:
            rel = size - (at + 2)
            tail += bytes((opcodes[p[0]], rel))
            at += 2
    jmp_at = entry + len(tail)
    tail += b"\xe9" + struct.pack("<i", cave_va - (jmp_at + 5))
    body += tail
    # the transition's camera (TRANSITION_HOOK_VA): lens * world factor, then the game's own switch; flags and registers stay
    body += b"\xd9\x81" + _u32(LENS_OFFSET) + b"\xd8\x0d" + _u32(_widescreen().STRETCH_WORLD_VA) + b"\xd9\x99" + _u32(LENS_OFFSET)
    body += b"\xe9" + struct.pack("<i", CAMERA_SWITCH_VA - (code_va + len(body) + 5))
    require(len(body) <= CODE_SIZE, "widescreen menus code exceeds its allocation")
    return bytes(body).ljust(CODE_SIZE, b"\xcc"), entry


def transition_entry(code_va, cave_va, studio=False):
    """VA of the transition's piece: the last 23 bytes of the code."""
    return code_va + len(code_for(code_va, cave_va, studio)[0].rstrip(b"\xcc")) - 23


def _allocation(payload):
    state = space.status(payload)
    if state == "retail":
        return None
    require(state == "applied", "the executable's extra-space layout is foreign")
    rows = [a for a in space.layout(payload)["allocations"] if a["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and rows[0]["kind"] == "code" and rows[0]["size"] == CODE_SIZE,
            "foreign widescreen menus allocation")
    return rows[0]


def _transition_call(code_va, cave_va, studio=False):
    return b"\xe8" + struct.pack("<i", transition_entry(code_va, cave_va, studio) - (TRANSITION_HOOK_VA + 5))


def _hook(payload):
    w = _widescreen()
    image = XbeImage(payload)
    return image.read(w.HOOK_VA, 5)


def views(payload):
    """{0x2ACA1: the widescreen's own call bytes} when the call enters this owner, else {}."""
    try:
        alloc = _allocation(payload)
    except (ValueError, KeyError, IndexError, struct.error):
        return {}
    if alloc is None:
        return {}
    w = _widescreen()
    raw = _hook(payload)
    if raw[0] != 0xE8:
        return {}
    target = w.HOOK_VA + 5 + struct.unpack_from("<i", raw, 1)[0]
    if target != alloc["va"] + 4:
        return {}
    body = payload[alloc["raw"]:alloc["raw"] + CODE_SIZE]
    cave = struct.unpack_from("<I", body, 0)[0]
    if body not in (code_for(alloc["va"], cave)[0], code_for(alloc["va"], cave, True)[0]):
        return {}
    if XbeImage(payload).read(TRANSITION_HOOK_VA, 5) != _transition_call(alloc["va"], cave, body != code_for(alloc["va"], cave)[0]):
        return {}
    return {w.HOOK_VA: b"\xe8" + struct.pack("<i", cave - (w.HOOK_VA + 5))}


def status(payload):
    """'retail' (no allocation contents, the call untouched), 'applied', or 'foreign'."""
    try:
        alloc = _allocation(payload)
        if alloc is None:
            return "retail"
        body = payload[alloc["raw"]:alloc["raw"] + CODE_SIZE]
        if body == b"\xcc" * CODE_SIZE:
            w = _widescreen()
            raw = _hook(payload)
            clean = XbeImage(payload).read(TRANSITION_HOOK_VA, 5) == RETAIL_TRANSITION
            return "retail" if clean and raw in (w.RETAIL_HOOK, w.PATCHED_HOOK) else "foreign"
        view = views(payload)
        if not view:
            return "foreign"
        w = _widescreen()
        return "applied" if view[w.HOOK_VA] == w.PATCHED_HOOK and w.status(payload) == "applied" else "foreign"
    except (WidescreenMenusError, ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def studio(payload):
    """'wide' or 'narrow': the studio before a game, where this owner is installed; None where it is not."""
    if status(payload) != "applied":
        return None
    alloc = _allocation(payload)
    wide = code_for(alloc["va"], _widescreen().CODE_VA, True)[0]
    return "wide" if payload[alloc["raw"]:alloc["raw"] + CODE_SIZE] == wide else "narrow"


def widen_studio(payload):
    """The installed code with the studio's camera left wide: same place, same size, same entry; the transition's call follows its piece."""
    now = studio(payload)
    require(now is not None, "install the 4:3 menus first")
    if now == "wide":
        return payload
    va = _allocation(payload)["va"]
    cave = _widescreen().CODE_VA
    payload, _ = space.install_code(payload, OWNER, code_for(va, cave, True)[0], previous=code_for(va, cave)[0])
    buffer = bytearray(payload)                    # the transition's piece moved with it
    at = XbeImage(payload).offset(TRANSITION_HOOK_VA, 5)
    buffer[at:at + 5] = _transition_call(va, cave, True)
    for section in _sections(buffer):
        buffer[section.header_offset + 36:section.header_offset + 56] = section_digest(buffer, section)
    payload = bytes(buffer)
    require(studio(payload) == "wide", "the wide studio did not read back")
    return payload


def apply(payload):
    """Install on an executable carrying widescreen v3, or replay an installed copy."""
    state = status(payload)
    require(state in ("retail", "applied"), f"widescreen menus are {state}")
    common = dict(owner=OWNER, experimental=True, runtime_witnessed=False, label=UI_LABEL, rx_bytes=CODE_SIZE)
    if state == "applied":
        return payload, dict(common, status="already_applied", changed_bytes=0, edits=[])
    w = _widescreen()
    require(w.status(payload) == "applied", "install widescreen v3 first; the menus keep 4:3 only under widescreen")
    require(_hook(payload) == w.PATCHED_HOOK, "the camera activation call is not the widescreen's")
    require(XbeImage(payload).read(TRANSITION_HOOK_VA, 5) == RETAIL_TRANSITION, "the transition's camera switch is not the game's own")
    if space.status(payload) == "retail":
        allocated, receipt = space.apply(payload, REQUESTS)
    else:
        require(_allocation(payload) is not None, "reserve the widescreen menus owner with the complete owner union")
        allocated, receipt = payload, {}
    alloc = _allocation(allocated)
    content, entry = code_for(alloc["va"], w.CODE_VA)
    result, _ = space.install_code(allocated, OWNER, content)
    image = XbeImage(result)
    buffer = bytearray(result)
    at = image.offset(w.HOOK_VA, 5)
    after = b"\xe8" + struct.pack("<i", entry - (w.HOOK_VA + 5))
    before = bytes(buffer[at:at + 5])
    buffer[at:at + 5] = after
    wipe_at, wipe = image.offset(TRANSITION_HOOK_VA, 5), _transition_call(alloc["va"], w.CODE_VA)
    buffer[wipe_at:wipe_at + 5] = wipe
    for section in _sections(buffer):
        buffer[section.header_offset + 36:section.header_offset + 56] = section_digest(buffer, section)
    result = bytes(buffer)
    require(status(result) == "applied", "widescreen menus postcondition failed")
    require(w.status(result) == "applied", "widescreen no longer reads as applied")
    return result, dict(common, status="applied", allocation=receipt,
                        changed_bytes=sum(a != b for a, b in zip(payload, result)) + len(result) - len(payload),
                        code_va=hex(alloc["va"]), entry=hex(entry),
                        edits=[dict(label="camera_activation_call", va=hex(w.HOOK_VA), size=5,
                                    before=before.hex(), after=after.hex()),
                               dict(label="transition_camera", va=hex(TRANSITION_HOOK_VA), size=5,
                                    before=RETAIL_TRANSITION.hex(), after=wipe.hex()),
                               dict(label="owned_code", va=hex(alloc["va"]), size=CODE_SIZE)],
                        reservations=space.reservations(result))
