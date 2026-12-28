"""Optional Xbox play selection panels. Inputs are default.xbe and outer 346.

Reserve requests(heads=..., memory_mb=...) with the other XBE owners and
pass the same options to apply after the optional scorebar. Standalone uses
the same camera shift. All scene spans stay fixed. For full busts,
tools/playcall_look/portraits.py builds the matching portrait record too.
"""
from __future__ import annotations

import struct
from functools import lru_cache

from . import nfl2k5_playcall_layout as layout
from . import nfl2k5_presentation_scenes as scenes
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_bump_strength import _sections, section_digest
from nfl_txtr import parse_chunks

OWNER = "playcall_look"
REQUEST = (OWNER, "code", 24 * 1024, 16)
REQUESTS = (REQUEST,)
HEAD_REQUEST = (OWNER, "data", 96, 16)


def requests(*, heads=False, memory_mb=64):
    """Target memory is a build choice. Never reserve fade state for 64 MB."""
    return REQUESTS + ((HEAD_REQUEST,) if heads and memory_mb == 128 else ())


def _head_va(payload):
    for row in space.layout(payload)["allocations"]:
        if row["owner"] == OWNER and row["kind"] == "data":
            _require(row["size"] == HEAD_REQUEST[2], "wrong portrait state size")
            return row["va"]
    return 0


SOURCE = {
    83: "c5328ee5baa02b8a3170ae20170cf74088c51cd325903c1f3e60f217d9f1db59",
    84: "862ffa7f58030004da761bd2d04cbacb07f889b3d1c098fa6e2f0365ac4262f3",
    86: "1e3b984af5838d11ee67a1a5b28e4294a97d901f84afcea87e00ed66ec298c79",
}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _panel(resource):
    """Recut the existing strips. Local +Y is up, settled root Y is 390 or 194."""
    data = bytearray(resource.decoded)
    scene = resource.scene
    if resource.record.chunk_index == 86:
        # Retain the coach selection, texture slot, root and entry animation.
        # Bind the annulus to the root so the shifted centre stays fixed.
        for i, shape in enumerate(scene["shapes"]):
            x = (26.5-27, 232.17-231, 437.83-428)[i % 3]
            at = shape["record_offset"]
            y = -16.5 if i < 3 else 1
            struct.pack_into("<8f", data, at, x, y, 0, 1, 10.6, 10.6, 10.6, 0)
            # The picture is drawn round the second centre; the first one is what
            # coach_column takes off the root. Both, or the ring misses its button.
            struct.pack_into("<4f", data, at + 32, x, y, 0, 1)
            struct.pack_into("<f", data, at + 72, 36)       # its reach, seen from the root
            attr = shape["vertex_streams"][1]["offset"]
            for j in range(shape["vertex_count"]):
                at = shape["vertex_streams"][0]["offset"] + j*6
                u, v = struct.unpack_from("<hh", data, at)
                struct.pack_into("<hhH", data, attr+10*j+4, u, v, 0)
        # Reuse the existing P8 map. The CP graphic would obscure the button.
        start = resource.system_bytes
        pixels = bytes(int(26**2 <= (x-31.5)**2 + (y-31.5)**2 < 31**2)
                       for y in range(64) for x in range(64))
        data[start:start+4096] = scenes.swizzle_2d(pixels, 64, 64, 1)
        struct.pack_into("<II", data, start+4096, 0x00ffffff, 0xffffffff)
        struct.pack_into("<I", data, scene["materials"][0]["record_offset"]+24, 0xffffed00)
        return bytes(data)
    for mat in scene["materials"]:
        if mat["name"].startswith("team_color"):
            data[mat["record_offset"]+112] |= 2
        if not mat["name"].startswith("toggle"):
            struct.pack_into("<II", data, mat["record_offset"] + 20, 0xffffffff, 0xffffffff)
    for i, shape in enumerate(scene["shapes"]):
        defense = resource.record.chunk_index == 84
        shift = -13.5 if defense else 2
        root = (9, 213, 410, 9)[i]
        form = i == 3
        tall = not defense and not form
        foot = 31 if tall else 26
        bottom = 4.5 if defense else 2.5
        left, right = ((11.5, 628.5) if form else
                       (11.5 + i * 617 / 3, 11.5 + (i + 1) * 617 / 3))
        # Only submitted panes draw. Pane one owns the continuous backdrop,
        # grey strip and team bar. Each later pane contributes its left seam.
        end = 628.5 if i in (0, 3) else left
        h = shape["record_offset"]
        pos, attr = (s["offset"] for s in shape["vertex_streams"][:2])
        # Keep the native flip UV transform.
        us, vs, ub, vb = struct.unpack_from("<4f", data, h + 48)
        struct.pack_into("<8f", data, h, 300, 90, 0, 1, 330, 330, 330, 0)
        struct.pack_into("<4f", data, h + 32, 300, 90, 0, 1)
        struct.pack_into("<f", data, h + 72, 340)

        def corner(index, x, y, z, color, uv=None):
            struct.pack_into("<3h", data, pos + 6 * index,
                             *(round(v * 32767 / 330) for v in (x-root-300, y+shift-90, z)))
            p = attr + 10 * index
            struct.pack_into("<I", data, p, color)
            # Every corner hangs on the root. The defense's panes had half of theirs on
            # node 9: on a page with two plays the divider lost one corner.
            struct.pack_into("<H", data, p+8, 0)
            if uv is not None:
                u, v = uv
                struct.pack_into("<hh", data, p + 4, round((u-ub)*32767/us), round((v-vb)*32767/vs))

        def box(k, x0, bottom, x1, top, z, high, low=None, *, logo=False, fade=False):
            for n in range(4):
                u, v = (1-n%2, 1-n//2)
                color = low if v and low is not None else high
                if fade and u:
                    color &= 0xffffff
                corner(k+n, (x0, x1)[u], (top, bottom)[v], z, color,
                       (u, v) if logo else None if keep_uv else (ub, vb))

        # The first pane carries the whole header and rim, as in retail.
        for part in scene["submeshes"]:
            if part["shape_name"] != shape["name"]:
                continue
            mat = part["material_name"]
            keep_uv = mat.startswith("toggle")
            k = struct.unpack_from("<H", data, part["command_offset"] + 12)[0]
            if mat == "black":
                if i in (0, 3):
                    # The animated page root carries the rounded outer trim.
                    # Split the backing at the footer. A little reflected light
                    # shows through the club tint, even on zero-valued channels.
                    strips = [(11.5, foot, 628.5, 171.5, -3, 0xff060608),
                              (11.5, bottom, 628.5, foot, -3, 0xffffc0cc, 0xff00102c),
                              (11.5, foot, 628.5, foot+.5, 1, 0xff708487),
                              (11.5, 147, 628.5, 171.5, -2, 0xff222226, 0xff08080a),
                              (11.5, 146.5, 628.5, 147.4, 1, 0xff696c70)]
                else:
                    strips = [(left-.4, bottom, left+.4, 147, 1, 0xff999ca1, 0xff424448)]
                for j in range(part["index_element_count"] // 6):
                    box(k+4*j, *(strips[j] if j < len(strips) else (left, 0, left, 0, 0, 0)))
            elif mat == "field_background":
                box(k, left, foot+.5, end, 146.6,
                    -1, 0xff1e2c28, 0xff0c1312)
            elif mat == "grey":
                box(k, left, 129, end, 146.5, 0, 0xff080c0b, 0xff1b2724)
            elif mat.startswith("team_color"):
                box(k, 11.5, 147.4, 225, 171.5, 0, 0xffffffff, 0xff909090, fade=True)
            elif mat == "button_icon":
                box(k, 22, 150.5, 45, 168.5, 2, 0xffffffff, logo=True)
            elif mat == "espn":
                box(k, 11.5, 147.4, 175, 158, 1, 0x80000000, 0x70000000, fade=True)
            elif "NameBar" in mat:
                for j, x in enumerate((end, (left+end)/2, left)):
                    corner(k+2*j, x, bottom, 0, 0xec404040, (ub, vb))
                    corner(k+2*j+1, x, foot, 0, 0xecffffff, (ub, vb))
            elif mat.startswith("toggle_arrow"):
                # Retain retail material slots, including during transitions.
                box(k, left, 0, left, 0, 0, 0)
            elif mat.startswith("toggle_flip"):
                box(k, 580, 149, 615, 170, 2, 0xffffffff)
            else:
                raise ValueError(mat)

        # LR is parented to UL. All other text and icon anchors follow the root.
        ul = (left+1, 146 if form else 128)
        anchors = [(left+15, 17 if tall else 15), (left+29, 17 if tall else 15), ul, (right-1, foot)]
        if form:
            anchors.extend([(620, 159.5), (60, 159.5), (435, 159.5), (619, 15)])
        elif i == 2:
            anchors.extend([(60, 159.5), (60, 159.5), (620, 159.5)])
        if not form and resource.record.chunk_index == 83:
            anchors.append((left+6, 137))
        _require(len(anchors)+1 == shape["transform_count"], "unexpected joint count")
        for j, (x, y) in enumerate(anchors, 1):
            at = shape["transform_offset"] + j*112
            y += shift
            px, py = (ul[0], ul[1]+shift) if j == 4 else (root, 0)
            struct.pack_into("<ff", data, at+64, x-root, y)
            struct.pack_into("<ff", data, at+80, x-px, y-py)
    return bytes(data)


def _open(span, index):
    return scenes.open_resource(span, outer_index=346, chunk_index=index)


@lru_cache(maxsize=4)
def _rebuild(span, index):
    r = _open(span, index)
    _require(scenes.digest(r.decoded) == SOURCE[index], "foreign playcall scene")
    edited = _panel(r)
    cap = len(span)-32-len(r.opaque_tail)
    for bits in (span[40], 10, 11, 12):
        stream = scenes.compress_optimal(edited, stream_tag=1, offset_bits=bits)
        if len(stream) > cap:
            continue
        stream, _ = scenes.fill_stream(stream, edited, cap, slack=0)
        body = stream.ljust(cap, b"\0") + r.opaque_tail
        scenes.check_vc_lz_native(body, len(span)-32, r.scratch, edited)
        out = span[:32] + body
        _require(len(out) == len(span) and _open(out, index).decoded == edited, "SCNE round trip")
        return out
    raise ValueError(f"SCNE {index} does not fit")


PATCHED = {
    83: "69e31e22790ebe252094a8a24d3be6cb29cd17d55a41c2e1181b614a3cc31f56",
    84: "b02b5cbeea7aa0bcda1ade4acdad6b2c28e5748a359d8a27b2f7a183b4a68a5c",
    86: "6682dafed26824d02419ab65de789e9184a03913450752a899f61a77e0c9eef2",
}


def _spans(gamedata):
    chunks = parse_chunks(gamedata)
    for index in SOURCE:
        chunk = chunks[index]
        at = chunk.offset
        yield index, at, gamedata[at:at+32+chunk.stored_size]


def _allocation(payload):
    if space.status(payload) == "applied":
        for row in space.layout(payload)["allocations"]:
            if row["owner"] == OWNER and row["kind"] == "code":
                _require(row["size"] == REQUEST[2], "wrong playcall allocation size")
                return row
    return None


def left_rim():
    """Left end of the bright rim around the call screen, from the numbers the program draws it with (``rim`` in look.s).
    Units of its camera, 640 across the middle of the picture. The panes and the wide pane share it."""
    ends = []
    for pane, column in ((410, 0), (9, 1)):                  # the settled roots of pane 3 and of the wide pane, as in _panel
        middle, = struct.unpack_from("<h", BODY, LABELS["rim_left"] + 2*column)
        radius, = struct.unpack_from("<f", BODY, LABELS["rim_r"] + 8)
        reach, = struct.unpack_from("<b", BODY, LABELS["arc"])
        ends.append(pane + middle + radius*reach)
    _require(ends[0] == ends[1], "the call screen's panes have different left edges")
    return ends[0]


def code_for(base, head_va=0, skipped_heads=None):
    data = bytearray(BODY)
    struct.pack_into("<I", data, LABELS["head_state"], head_va)
    if skipped_heads is not None:
        ids = sorted(set(skipped_heads))
        _require(head_va and len(ids) <= 24 and all(0 <= i < 65535 for i in ids),
                 "invalid or oversized list of unframed portraits")
        struct.pack_into(f"<{len(ids)}H", data, LABELS["excluded_ids"], *ids)
        struct.pack_into("<f", data, LABELS["head_size"], 50.4)
        struct.pack_into("<f", data, LABELS["def_size"], 39.6)
    for offset, direction in RELOC:
        value, = struct.unpack_from("<I", data, offset)
        struct.pack_into("<I", data, offset, (value + base*direction) & 0xffffffff)
    # Standalone uses the scorebar owner's own placement helper. In a full
    # build its hook already exists, and this copy is unreachable.
    data += layout.code_for(base+len(data))
    _require(len(data) <= REQUEST[2], "playcall code overflow")
    return bytes(data).ljust(REQUEST[2], b"\xcc")


def _call(site, target):
    return b"\xe8" + struct.pack("<i", target-site-5)


def program(base):
    """Original and replacement bytes, with targets resolved by the allocator."""
    hooks = {
        0xad9a6: ("defensive_list", 0xabdb0),
        0xad7b8: ("formation_list", 0xabdb0),
        0x14547a: ("columns", 0x21860),
        0x1454e7: ("coach_column", 0x21860),
        0x145307: ("pane", bytes.fromhex("8b0e8b560c")),
        0x144cd8: ("player_format", bytes.fromhex("ba8ccbe700")),
        0x1450a3: ("lens", 0x2bb00),
        0x1450fa: ("field", 0x9cfc0),
        0x1451e8: ("icon_pass", 0x181010),
        0x1451a3: ("diagram", 0x182700),
        0x144cf7: ("receiver", 0xf1c70),
        0x144e92: ("footer", 0xf1d50),
        0x144efb: ("button", 0xf1c70),
        0xab173: ("flip", 0xa9f20),
        0xab1f1: ("title", 0xa9f20),
        0xab610: ("title", 0xa9f20),
        0xab227: ("coach", 0xa9f20),
        0xab843: ("audible", 0xf1c70),
        0xab28a: ("sub_init", 0x46920),
        0xab566: ("package1", 0xf1c70),
        0xab5d3: ("package2", 0xf1c70),
        **{va: ("sub1", 0xf1c70) for va in (0xab343, 0xab440)},
        **{va: ("sub2", 0xf1c70) for va in (0xab3a3, 0xab4a0)},
        **{va: ("panel", 0xaafd0) for va in (0xad746, 0xad7d0, 0xad8dc, 0xad9dc, 0xadafa)},
        0xab883: ("plate", 0x6b5b0),
        0x646dd: ("bar_draw", 0xfc360),     # the scorebar waits while the offense panel passes over it
    }
    # When the second substitute is absent, flush the pending first
    # label before returning through AB230's common epilogue.
    for site in (0xab362, 0xab45f):
        def equal(target):
            return b"\x0f\x84" + struct.pack("<i", target-site-6)
        yield site, equal(0xab5d8), equal(base+LABELS["sub_only"])
    # ABB70 appends copies of entry zero to reach the requested minimum.
    # Preserve the one-entry fallback, expose the real count to both the
    # original AAA20 picker (A alone, X/A, X/A/B) and the draw loops.
    for site in (0xacc72, 0xacde7, 0xacfee, 0xad0fd):
        yield site, b"\xb8\x03\0\0\0", b"\xb8\x01\0\0\0"
    # CHOOSE PACKAGE: the letters' text object ends at 640, and a letter that
    # starts past it is left out. The third box reaches further on the wide
    # picture: its outer WR lost the R (TE the E). Same centring (3), limit 640 -> 1152.
    # lea ecx,[esp+50h]; mov byte [ecx+64h],3; mov byte [ecx+6Fh],4; nop
    yield (0x144667, bytes.fromhex("ba030000008d4c2450e88b23f0ff"),
           bytes.fromhex("8d4c2450c6416403c6416f046690"))
    yield 0x1650a0, bytes.fromhex("558bec83e4f0"), b"\xe9"+struct.pack("<i", base+LABELS["symbols"]-0x1650a5)+b"\x90"
    for site, (label, old) in hooks.items():
        yield site, _call(site, old) if isinstance(old, int) else old, _call(site, base+LABELS[label])


def placement(base):
    site, old = layout.HOOK
    yield site, old, _call(site, base+len(BODY))
    for va, was, now, _ in layout.edits():
        yield va, was, now


def status(payload, gamedata):
    row = _allocation(payload)
    image = XbeImage(payload)
    states = []
    for index, _, span in _spans(gamedata):
        digest = scenes.digest(_open(span, index).decoded)
        states.append((digest == SOURCE[index], digest == PATCHED[index]))
    for site, old, new in program(row["va"] if row else 0):
        actual = image.read(site, len(old))
        states.append((actual == old, actual == new))
    if layout.valid(payload, applied=True):
        site, old = layout.HOOK
        hook = image.read(site, len(old))
        own = row and hook == _call(site, row["va"]+len(BODY))
        if not own:
            # Scorebar releases differ outside the placement helper.
            if hook[:1] != b"\xe8":
                return "foreign"
            dst = site + 5 + struct.unpack("<i", hook[1:])[0]
            try:
                expected = layout.code_for(dst)
                if image.read(dst, len(expected)) != expected:
                    return "foreign"
            except (ValueError, struct.error):
                return "foreign"
        else:
            states.append((False, True))
    elif layout.valid(payload, applied=False) and image.read(layout.HOOK[0], 5) == layout.HOOK[1]:
        states.append((True, False))
    else:
        return "foreign"
    if row:
        body = image.read(row["va"], row["size"])
        state_va, = struct.unpack_from("<I", body, LABELS["head_state"])
        valid_state = not state_va or state_va == _head_va(payload)
        skipped = None
        if state_va and body[LABELS["head_size"]:LABELS["head_size"]+4] == struct.pack("<f", 50.4):
            ids = struct.unpack_from("<24H", body, LABELS["excluded_ids"])
            skipped = [i for i in ids if i != 65535]
        states.append((body == b"\xcc"*row["size"],
                       valid_state and body == code_for(row["va"], state_va, skipped)))
    if all(a for a, _ in states):
        return "retail"
    if row and all(b for _, b in states):
        return "applied"
    return "foreign"


def verify(payload, gamedata):
    _require(status(payload, gamedata) == "applied", "incomplete playcall patch")
    return True


def heads_enabled(payload):
    row = _allocation(payload)
    if not row:
        return False
    at = row["raw"] + LABELS["head_state"]
    return struct.unpack_from("<I", payload, at)[0] != 0


def apply(payload, gamedata, *, enabled=False, heads=False, memory_mb=64, skipped_heads=None):
    """Return (xbe, outer346). No I/O. Append only through the late allocator."""

    if not enabled:
        return payload, gamedata
    wanted = requests(heads=heads, memory_mb=memory_mb)
    portraits = HEAD_REQUEST in wanted
    if not portraits:
        skipped_heads = None
    state = status(payload, gamedata)
    if state == "applied":
        _require(heads_enabled(payload) == portraits, "portrait switch changed, rebuild from base")
        if portraits:
            row = _allocation(payload)
            _require(XbeImage(payload).read(row["va"], row["size"]) ==
                     code_for(row["va"], _head_va(payload), skipped_heads),
                     "portrait bank changed, rebuild from base")
        return payload, gamedata
    _require(state == "retail", "foreign or mixed playcall resources, hooks or scorebar placement at 0xAC40C")
    if space.status(payload) == "retail":
        payload, _ = space.apply(payload, wanted)
    elif space.is_scaleout(payload):
        missing = tuple(req for req in wanted if not (
            _allocation(payload) if req == REQUEST else _head_va(payload)))
        if missing:
            payload, _ = space.extend_scaleout(payload, missing)
    row = _allocation(payload)
    _require(row, f"include {REQUEST!r} in the XBE space plan")
    base = row["va"]
    head_va = _head_va(payload) if portraits else 0
    if portraits:
        _require(head_va, "missing playcall portrait allocation")
        image = XbeImage(payload)
        _require(image.read(0xe85868, 18) == "PORTRAIT\0".encode("utf-16le") and
                 image.read(0x449fd, 8) == bytes.fromhex("538bcde8cbf9ffff") and
                 image.read(0x44666, 5) == _call(0x44666, 0x442f0),
                 "foreign portrait streaming lookup")
    payload, _ = space.install_code(payload, OWNER, code_for(base, head_va, skipped_heads))
    image, buf, outer = XbeImage(payload), bytearray(payload), bytearray(gamedata)
    edits = list(program(base))
    if layout.valid(payload, applied=False):
        edits.extend(placement(base))
    for site, old, new in edits:
        offset = image.offset(site, len(old))
        buf[offset:offset+len(old)] = new
    for section in _sections(payload):
        if any(section.virtual_address <= site < section.virtual_address + section.raw_size
               for site, _, _ in edits):
            at = section.header_offset + 36
            buf[at:at+20] = section_digest(buf, section)
    for index, at, span in _spans(gamedata):
        outer[at:at+len(span)] = _rebuild(span, index)
    result = bytes(buf), bytes(outer)
    verify(*result)
    return result


# Generated by tools/playcall_look/build.py
LABELS = {'after_marks': 3366, 'air': 7474, 'arc': 2887, 'at_offset': 6944, 'audible': 1498, 'audible_style': 2584, 'badge': 2226, 'badge_dy': 3563, 'badges': 3497, 'ball': 7190, 'bands': 4470, 'bar_draw': 8410, 'bezel': 1104, 'bezel_shape': 7608, 'bind': 24, 'bind_head': 7992, 'blitz': 3543, 'blue_line': 4049, 'body': 7530, 'btn_style': 2486, 'button': 2373, 'button_size': 7518, 'cap': 7256, 'carrier': 7124, 'category': 3135, 'circle': 7649, 'coach': 1072, 'coach_column': 473, 'coach_style': 2528, 'coach_words': 2608, 'coach_x': 3670, 'columns': 194, 'controller': 7460, 'core': 3678, 'count_style': 3656, 'dash': 3306, 'deep_inset': 7171, 'def_bottom': 3485, 'defensive_list': 106, 'def_size': 7820, 'def_style': 2430, 'def_y': 8087, 'diagram': 4848, 'digits': 6247, 'digits_small': 6287, 'disc': 5991, 'disc_sizes': 7482, 'disk': 7324, 'done': 6358, 'draw_tag': 2123, 'edge': 4190, 'excluded_ids': 7824, 'fake_man': 5879, 'feather': 4408, 'fg_target': 7028, 'field': 3739, 'field_end': 4068, 'fifteen': 7518, 'fill': 3493, 'finish': 6253, 'fitted': 695, 'five': 7478, 'flip': 1082, 'flip_style': 2514, 'font_size': 2408, 'footer': 1548, 'formation_list': 144, 'form_line_star': 7510, 'form_stop': 3464, 'form_style': 2458, 'form_window': 5200, 'gap': 3456, 'glass_cell': 1659, 'glass_corner': 1661, 'glass_mid': 1826, 'glass_order': 1809, 'glass_scale': 1822, 'glass_x': 1813, 'glass_y': 1818, 'glyph_size': 2400, 'group': 6967, 'half_dash': 3489, 'half_scale': 4727, 'half_third': 509, 'hash': 4082, 'hashes': 3919, 'hash_factor': 4388, 'hash_left': 4416, 'hash_right': 4420, 'hash_width': 4412, 'have_category': 3124, 'head': 7872, 'head_bottom': 7816, 'head_done': 8187, 'heading': 2416, 'head_right': 7812, 'head_size': 7808, 'head_state': 7804, 'head_y': 8093, 'helper': 1289, 'helper_button': 2500, 'holder': 7095, 'hud_xy': 1788, 'icon_ok': 5525, 'icon_pass': 5234, 'icon_return': 5421, 'is_return': 6935, 'jersey': 7432, 'kick_back': 6499, 'label': 539, 'label_loop': 5440, 'labels_done': 5459, 'lace': 7247, 'leather': 7143, 'lens': 4974, 'letter_pad': 1476, 'light_arc': 8376, 'light_h': 8368, 'light_mid': 8362, 'light_tag': 3567, 'light_w': 8364, 'line': 4122, 'lineman': 7558, 'line_star': 7522, 'list_count': 300, 'list_draw': 189, 'man': 3527, 'marks': 3165, 'material': 4758, 'menu': 1511, 'mini': 7446, 'mini_size': 7526, 'minus_fifteen': 7175, 'more': 3979, 'name_dx': 3686, 'name_dy': 3690, 'narrow_field': 5164, 'native_draw': 2393, 'native_name': 2047, 'no_category': 3130, 'no_count': 1011, 'no_glass': 1850, 'normal_man': 5911, 'number': 6191, 'offense_name': 1983, 'offset_point': 4588, 'old_art': 4969, 'old_format': 3733, 'opacity': 1830, 'other': 1543, 'ours': 1545, 'outer': 7482, 'package1': 1484, 'package2': 1491, 'package_marks': 1058, 'page_done': 3159, 'page_row': 3169, 'pages': 2965, 'pair': 342, 'pair_style': 3642, 'pane': 0, 'panel': 2919, 'partner': 5821, 'partner_l': 7085, 'partner_r': 7075, 'pass': 3706, 'personnel': 3623, 'pkg_left': 2556, 'pkg_right': 2570, 'placement_limits': 5224, 'plain_player': 2360, 'plain_square': 5973, 'plate': 517, 'player_format': 3720, 'player_style': 2472, 'play_style': 2444, 'play_window': 5176, 'points': 7722, 'polygon': 7329, 'positions': 5229, 'posts': 7299, 'pressure': 6630, 'print': 6304, 'project': 4622, 'punt_target': 7056, 'quarter': 2340, 'quarter_third': 505, 'queue': 6355, 'receiver': 2052, 'regular_icons': 5469, 'resume': 98, 'retail_icon': 5514, 'return_height': 6511, 'rim': 2634, 'rim_edge': 2700, 'rim_inner': 3682, 'rim_left': 2859, 'rim_outer': 3678, 'rim_pass': 2698, 'rim_point': 2702, 'rim_r': 2871, 'rim_up': 2863, 'rim_width': 2857, 'rim_x': 3674, 'ring': 3485, 'row_man': 6570, 'row_radius': 7179, 'run': 3694, 'rush': 7282, 'seam': 362, 'section': 4574, 'shapes': 7190, 'shift_column': 418, 'shoulder': 8189, 'skip_count': 1014, 'small': 5632, 'small_radius': 7506, 'solid_begin': 4740, 'span': 4396, 'special': 6364, 'special_done': 6929, 'specialists': 6793, 'special_play': 4808, 'special_type': 4798, 'sprint': 7273, 'square': 7599, 'star_mark': 7114, 'star_size': 7514, 'stop': 3460, 'straight': 6672, 'stripe': 4274, 'sub1': 1317, 'sub2': 1322, 'sub_delta': 1480, 'sub_edge': 1415, 'sub_gap': 1472, 'sub_init': 1304, 'submit': 413, 'submit_men': 5392, 'sub_only': 1377, 'sub_right': 2542, 'subtext': 1503, 'superstar': 6076, 'symbols': 5474, 'tag': 3581, 'tag_arc': 2344, 'tagged': 3595, 'tall_style': 3609, 'target': 5156, 'ten': 3485, 'thick': 4404, 'thin': 4400, 'third': 501, 'three_quarters': 513, 'title': 803, 'title_band': 5172, 'title_rise': 499, 'token_black': 2598, 'tokens': 7538, 'translate': 408, 'turf': 4077, 'unit': 7534, 'untagged': 1982, 'use_size': 8046, 'usual': 5346, 'vertex': 7364, 'vertical_pair': 3468, 'wide_form': 5168, 'yard': 4392, 'yard_loop': 3793, 'zone': 3509}
RELOC = [(91, -1), (173, -1), (190, -1), (271, 1), (330, 1), (336, 1), (350, 1), (356, 1), (373, 1), (382, -1), (392, 1), (398, 1), (414, -1), (420, 1), (529, -1), (599, -1), (606, -1), (615, -1), (624, -1), (650, -1), (655, 1), (666, 1), (756, 1), (784, -1), (814, 1), (871, 1), (942, 1), (982, 1), (1076, 1), (1134, 1), (1148, 1), (1156, 1), (1166, 1), (1190, 1), (1210, 1), (1227, -1), (1232, 1), (1243, 1), (1250, 1), (1255, 1), (1270, 1), (1285, 1), (1313, -1), (1352, 1), (1393, 1), (1411, -1), (1454, 1), (1463, 1), (1485, 1), (1492, 1), (1499, 1), (1667, 1), (1676, 1), (1691, -1), (1709, 1), (1723, 1), (1736, 1), (1743, 1), (1779, -1), (1804, -1), (1901, 1), (1912, 1), (1924, 1), (1952, 1), (1958, 1), (1965, 1), (1986, 1), (1997, 1), (2009, 1), (2017, 1), (2024, 1), (2035, 1), (2048, -1), (2097, 1), (2114, 1), (2136, 1), (2149, 1), (2160, 1), (2177, 1), (2244, -1), (2267, 1), (2277, 1), (2292, 1), (2330, -1), (2364, 1), (2384, 1), (2394, -1), (2648, 1), (2671, 1), (2736, -1), (2749, 1), (2757, 1), (2788, 1), (2815, 1), (2958, -1), (3013, -1), (3022, -1), (3088, -1), (3098, -1), (3114, -1), (3138, 1), (3195, 1), (3217, 1), (3241, 1), (3261, 1), (3280, 1), (3294, 1), (3341, -1), (3405, 1), (3420, 1), (3433, 1), (3443, -1), (3497, 1), (3501, 1), (3505, 1), (3801, 1), (3846, 1), (3867, 1), (3897, 1), (3908, 1), (3957, 1), (3970, 1), (4069, -1), (4078, -1), (4091, 1), (4099, 1), (4113, 1), (4126, 1), (4137, 1), (4153, 1), (4165, 1), (4204, -1), (4216, -1), (4229, -1), (4243, -1), (4256, -1), (4268, -1), (4331, -1), (4343, -1), (4355, -1), (4368, -1), (4381, -1), (4440, 1), (4546, -1), (4559, -1), (4626, 1), (4722, -1), (4736, -1), (4746, -1), (4793, -1), (4915, -1), (4959, -1), (4970, -1), (5006, 1), (5017, 1), (5063, 1), (5085, 1), (5100, 1), (5113, 1), (5157, -1), (5336, -1), (5417, -1), (5470, -1), (5486, 1), (5521, -1), (5625, 1), (5656, 1), (5670, 1), (5684, 1), (5700, 1), (5748, 1), (5829, 1), (5842, 1), (5852, 1), (5865, 1), (5900, 1), (5938, 1), (5954, 1), (5967, 1), (5977, 1), (5992, 1), (6080, 1), (6094, 1), (6108, 1), (6122, 1), (6136, 1), (6154, 1), (6171, 1), (6254, -1), (6277, 1), (6288, 1), (6300, 1), (6416, 1), (6555, 1), (6562, 1), (6599, 1), (6631, 1), (6661, 1), (6666, 1), (6673, 1), (6683, 1), (6691, 1), (6737, 1), (6745, 1), (6768, 1), (6799, 1), (6823, 1), (6894, 1), (6904, 1), (6920, 1), (6991, 1), (7000, 1), (7325, 1), (7341, 1), (7360, -1), (7418, -1), (7895, 1), (7988, -1), (7995, -1), (8026, -1), (8031, 1), (8042, 1), (8050, 1), (8081, 1), (8089, 1), (8146, -1), (8171, -1), (8181, -1), (8239, 1), (8252, -1), (8264, 1), (8282, -1), (8291, 1), (8302, 1), (8313, 1), (8326, 1), (8332, 1), (8460, -1), (8700, 1), (8708, 1), (8716, 1), (8722, 1), (8799, 1), (8812, 1), (8832, 1), (8845, 1), (8872, 1), (8883, 1), (8894, 1), (8903, 1), (8911, 1), (8920, 1), (8931, 1), (8951, 1), (8965, 1), (9056, 1), (9176, 1), (9205, 1), (9255, 1), (9269, 1), (9281, 1), (9320, 1), (9367, 1), (9379, 1), (9406, 1), (9423, 1), (9437, 1), (9450, 1), (9515, 1), (9521, 1), (9533, 1), (9557, 1), (9584, 1), (9602, 1), (9623, 1), (9668, 1), (9682, 1), (9688, 1), (9698, 1), (9850, 1), (9892, 1), (10258, 1), (10327, 1), (10333, 1), (10341, 1), (10393, 1), (10407, 1), (10510, 1), (10587, 1), (10618, 1), (10726, 1), (10759, 1), (10767, 1), (10834, 1), (10942, 1), (10996, 1), (11048, 1), (11082, 1), (11348, 1), (11378, 1), (11429, 1), (11457, 1), (11625, 1), (11766, 1), (11777, 1), (12095, 1), (12224, 1), (12239, 1), (12257, 1), (12272, 1), (12284, 1), (12293, 1), (12304, 1), (12313, 1), (12324, 1), (12360, 1), (12380, 1), (12420, 1), (12489, 1), (12506, 1), (12524, 1), (12551, 1), (12561, 1), (12582, 1), (12600, 1), (12699, 1), (12735, 1), (12753, 1), (12791, 1), (12808, 1), (12882, 1), (12961, 1), (12976, 1), (13038, 1), (13119, 1), (13327, 1), (13348, 1), (13369, 1), (13383, 1), (13463, 1), (13639, 1), (13698, 1), (13922, 1), (13939, 1), (13969, 1), (13979, 1), (14023, 1), (14086, 1), (14102, 1), (14380, 1), (14386, 1), (14400, 1), (14435, 1), (14925, 1), (14937, 1), (14961, 1), (14980, 1), (15125, 1), (15189, 1), (15303, 1), (15313, 1), (15320, 1), (15458, 1), (15472, 1), (16030, 1), (16061, 1), (16109, 1), (16127, 1), (16185, 1), (16201, 1), (16261, 1), (16304, 1), (16331, 1), (16337, 1), (16450, 1), (16458, 1), (16472, 1), (16495, 1), (16525, 1), (16539, 1), (16561, 1), (16567, 1), (16584, 1), (16597, 1), (16634, 1), (16651, 1), (16694, 1), (16708, 1), (16726, 1), (16802, 1), (16820, 1), (16834, 1), (16897, 1), (16953, 1), (16974, 1), (16997, 1), (17014, 1), (17020, 1), (17055, 1), (17091, 1), (17149, 1), (17155, 1), (17169, 1), (17212, 1), (17229, 1), (17245, 1), (17271, 1), (17288, 1), (17329, 1), (17367, 1), (17381, 1), (17387, 1), (17401, 1), (17427, 1), (17487, 1), (17536, 1), (17589, 1), (17597, 1), (17626, 1), (17677, 1), (17689, 1), (17705, 1), (17734, 1), (17752, 1), (17772, 1), (17790, 1), (17853, 1), (17924, 1), (17956, 1), (17970, 1), (17991, 1), (18238, 1), (18254, 1), (18311, 1), (18349, 1), (18365, 1), (18426, 1), (18450, 1), (18622, 1), (18639, 1), (18669, 1), (18675, 1), (18689, 1), (18707, 1), (18713, 1), (18742, 1), (18759, 1), (18765, 1), (18773, 1), (18846, 1), (18864, 1), (18873, 1), (18941, 1), (18946, 1), (18958, 1), (18970, 1), (18975, 1), (19032, 1), (19145, 1), (19159, 1), (19280, 1), (19292, 1), (19311, 1), (19327, 1), (19360, 1), (19373, 1), (19387, 1), (19419, 1), (19432, 1), (19459, 1), (19757, 1), (19765, 1), (19771, 1), (19779, 1), (19799, 1), (19807, 1), (19813, 1), (19823, 1), (19837, 1), (19869, 1), (19875, 1), (19884, 1), (19890, 1), (19965, 1), (19983, 1), (20002, 1), (20039, 1), (20059, 1), (20067, 1), (20112, 1), (20151, 1), (20249, 1), (20350, 1), (20420, 1), (20445, 1), (20495, 1), (20593, 1), (21235, 1), (21279, 1), (21291, 1), (21361, 1), (21367, 1), (21387, 1), (21461, 1), (21490, 1), (21623, 1), (21649, 1), (21741, 1), (21757, 1), (21794, 1), (21923, 1), (21976, 1), (21993, 1), (22064, 1), (22074, 1), (22130, 1), (22142, 1), (22496, 1)]
BODY = bytes.fromhex(
    "9c608b7d1083ef1481ff2c0bb700740881ff4018b700754a8b4f1ce8e50100008b5e2089431831d28953308b5f64894318899330"
    "01000081c38001000083ec4489e1c74110020000008b471c89411485c00f95c289514031d253e8c10e1c0083c444619d8b0e8b56"
    "0cc38b4c24248b890c0100008379080275436bcf3081c1c818b700894c24048d4f01894c2410eb2d8b4c24208b890c0100008379"
    "0802751d516a016a006a0068b40bb700e8ffbc0a00598b413cc7442404e40bb700e9eebc0a00817d0467be0a000f85ce00000080"
    "7d1802750e81fe440cb7000f84bc000000eb738b453c8b554081faabd90a00742681faa7d80a0075238b451485c07417f74004c0"
    "110000750ed9442458de25f3010000d95c24588b4564eb1081fa0bd70a00740881fabbda0a0075718b800c0100008b400883f802"
    "7763741a81fe5819b7007459c6452802d905f5010000d905f5010000eb42807d2801750ed905f9010000d905f9010000eb2e8b41"
    "14ff7030d94030d805fd010000d9583050e8de160200588f4030d90501020000d905f9010000e80b000000c3e805000000e9be16"
    "0200d80577120000d9442438d8e1d95c2438d8442468d95c24686a685a83fa48750485ff7408d90414d8c1d91c1483ea1083fa28"
    "73e7ddd8c3817d0467be0a0075bb8b4108d9442424d8208b4114d95830ebaa0400abaa4d43abaa4d42abaacd4200401a4351e82c"
    "4e00005985c0750ae89bb306000d000000ffc35589e553565783e4f081ece002000089ce89c38dbc24e0000000b9ff000000668b"
    "026685c0740766ab83c202e2f131c066ab8dbc24e000000089f9e8c50c030089e1e8be6604000fb64b0de8e5f50e0089c289e1e8"
    "3c6704008b4304894424200fb6430c8944246489fa89e16a00e8021a0f00ba68090000807b0d007505ba60090000d903d80ad9c1"
    "d8c9df430adbf1730addd9ddd1d8f2d9c9eb02ddd8d99c24c00000008d842480000000894424600f57c00f29000f2940100f2940"
    "200f294030d918ddd8d903d95014d84a04d86e04d95834df4308d80d77120000d806d95830d9e8d95028d9583c8b560889503889"
    "fa89e1e85c190f008b8424c00000008d65f45f5e5b5dc35683c63089f18b542410b870090000e8e4feffff817c2404f6b10a000f"
    "85b100000081fb2c0bb7000f85a50000008b534c85d20f849a00000083ec4050578d7c241856be270e00006a135931c0ac66abe2"
    "fb5eb10b8a440a04241f2c083c037716fec4520fb6d04283fa03720231d26bd20efe4417da5ae2dc80fc055f58755050f30f1004"
    "2458f30f5805800d0000f30f1144240cf30f5806f30f1104248b4604894424048b46088944240889e18d542410b8480e0000e83c"
    "feffff50f30f10042458f30f5844240c50f30f1104245883c440817c240415b60a007422508b435085c07414e8b10e0000730d3c"
    "0374093c047405585ec20c00588d5330eb05ba5c0bb700e8310800005ec20c00c744240c300a0000eb16a1b402e6004883f80177"
    "03c20c00c744240c0676e6006089e583e4f081eca0000000e8230e00008dbc2480000000f30f104630bbb81d0000817d2c0676e6"
    "00740fbbaf1d0000f30f5c05560e0000eb08f30f5c055a0e0000f30f11078b46348947048b4638894708f30f10055e0e0000b9fa"
    "f4eeff89d8e8eb170000f30f1005620e0000b90c0b0aff89d8e8d7170000e831c50200b8c4090000ba4276e60081fbb81d000075"
    "0aba260a0000b8b609000089f9e829fdffff89ec61b8d2090000817c240c0676e6007405b8e00900008d4e308b54240ce806fdff"
    "ffc20c00c744241800000000e9fb63040089542418c3568d711089f1e8520000008b54241c85d2742250f30f10042458f30f5805"
    "c0050000f30f100ef30f5cc8f30f110e89f1e8280000005ec38b54241485d274198d4c2430f30f1005c8050000f30f5801f30f11"
    "01e805000000e951b00a0089d066833800740583c002ebf539d0741e668378fe457417668378fe547410f30f1001f30f5c05c405"
    "0000f30f1101b8ee090000e95bfcffff7b1466419a99993e0000c842b8fc090000eb0cb80a0a0000eb05b8180a000083c110e934"
    "fcffff817d04dd54140075178b45008b401083e8143d2c0bb70074093d4018b700740231c085c0c3e8d6ffffff0f84e80100008b"
    "4d0081790467be0a007520807d28027409817940abd90a0075118b494429c181f9180100007404c6452805837864000f84ed0000"
    "008b451c85c0740be8650c00000f82db0000006089e583e4f083c480e8170c00008b450831db837828020f94c331f66a048b0424"
    "0fb6801007000001f00fb68826070000c1e11881c99696780050e841c5020058b205f6f20fb6d40fb6c00fbe801a07000050db04"
    "24d847040fbe9215070000891424db0424de0c5d1e070000de045d22070000d80758e821000000ff0c24759d584683fe04740583"
    "fe0975014683fe0e7289e809c3020089ec61eb3e68cdcccc3d83ec08d91c24d95c2404e840c40200c3050601009ad2002e6684a8"
    "c8f5010003004a001801000000000000191d190000282c2800000d140d00e881170000e8a3feffff0f84b50000003d4018b70075"
    "6e83784000756860ff7518ff7520e81649000083c40885c074548b1c85a50d000083ec10d907d825660e0000d91c24d94704d825"
    "eb0d0000d95c24048b4f08894c240889e68b0bff7304e813010000b8ef0d000081fbc70d00007505b8fd0d00008d530889f1e860"
    "faffff83c4106189f9b83a0e0000807d2805742bb88c090000837d2c007510833d7c1e000000740cb87e090000eb05b8190e0000"
    "837d28027505b89a090000e81ffaffffc20c00e94c150f00e8defdffff0f844a010000837840000f851f0100008b45208b4004a9"
    "c01100000f850e010000608d711089d7bb6e0e0000b9fcfcfcffa900200000740abb7a0e0000b900edffffff33e8600000008d53"
    "0489f1b8fd0d0000e8baf9ffffd906d805660e0000d91ed94604d8056a0e0000d95e0489fa89f183ec100f10050b0e00000f1104"
    "24a1900bb70085c074148b4018c1e802253f3f3f0005c0c0c0ff8944240489e0e86ef9ffff83c41061c36089e583e4f083c480e8"
    "c40900008b4d18e818c3020031db89df47d1ef89d883c002c1e8020fbe0c452909000051db0424d90524090000dcc9d9c9d84604"
    "0fbe0c4528090000890c24d9c9da0c24f7c7010000007403d86d24d80658e8e9fdffff4383fb1c72b1e8e2c0020089ec61c20400"
    "0000803e0ae605e701eb00f00010011505190a1a83c110b8a8090000e9d6f8ffffe89dfcffff740d8b4d10b8b6090000e9c2f8ff"
    "ffe912130f0066900000803f0000404114ae473f000088413333333ffcfcfcff0000d40001076666063ffcfcfcff000086000107"
    "6666063ffcfcfcff0000a80001070000203ffcfcfcff0000b3010107cdcccc3efcfcfcff0000ba0001075c8f423fffffffff0000"
    "190003005c8f823fffffffff00001d000300cdcccc3edad3ceff0000360002079a99d93efcfcfcff00007d000207cdcccc3edad3"
    "ceffca0041000207cdcccc3edad3ceff96004c000107cdcccc3edad3ceff4800460001070000003ffcfcfcff0000d20001077c00"
    "520032007c00000043004f004100430048002700530020005000490043004b000000608b4424248b54242cd900de04552b0b0000"
    "31d2817c24282c0bb7000f94c2d94004d824952f0b000083ec10d95c2404d91c248d9412a20000008954240831ed31ff31db89de"
    "d1ee01fe83e60fb9080606ff85ed740fb9c8c4c2ff83fe087205b95c5958ffe82cc1020089d84083e002d98445370b00000fbe04"
    "75480b00008944240cd9c0da4c240cd844240483fe087204da4424080fbe0475470b00008944240cd9c9da4c240cd804248d46fc"
    "83f8087306de05290b0000e8f4fbffff4383fb0472804783ff100f8274ffffff83c50883fd100f8266ffffff83c41061c3640274"
    "fe050000801b4300002b430ad7233d3108ac3c96430b3dcdcccc3c9c00a9cecea9009c009c32a957ce6400640057323257006400"
    "64ce57a9329c006089e583e4f083c480e80f0700008b451c8b401483c030ff7528ff752450e8c0feffff83c40ce86ebe020089ec"
    "615357568b7c2410837f40000f85b100000089c68b5f6c834b08018b5f68834b0801837c2414000f84960000008b4e08e8472b02"
    "0089c389f1e89e0d0200c1e3068d7418308b575085d2740989d0e8d7060000724b8b574c85d27544817c240ce1d90a00740a817c"
    "240cd5d70a0075368b54240885d2742e8b4f20e87cfd0d0089c28b4f20e812fc0d0085c074188b5424088b4f20e8520e0e0089c2"
    "85d274068b1285d27505ba1076e60089f1b870090000e8d0f5ffff8d57320fb64f31e80a0000005e5f5bc208000fb64a016083ec"
    "100fb65a010fb63a50f30f10042458f30f5806f30f5805800d0000f30f11042485db0f849a00000043f30f100d840d000081fa5e"
    "0bb700740881fa7218b7007508f30f100d880d0000f30f5cc8f30f2ad3f30f5ecaf30f5d0d9d0d0000f30f114c2404f30f104604"
    "f30f5c05a10d0000f30f11442408f30f590da50d0000f30f114c240c31edb9665f5cff39fd7505b900edffff6800006040ff7424"
    "10ff7608ff742414ff742410e8cfae0600f30f100424f30f58442404f30f1104244539dd72c4837c242800744c89e583e4f081ec"
    "a0000000e8470500008dbc2480000000f30f104500f30f5805361d0000f30f11078b4604894704b88c0d0000b9aba5a0fff30f10"
    "05361d0000e82f0f0000e889bc020089ec83c41061c36690000050410080d3430080c64308ace0008c54e000e0ac200020542000"
    "74000020410000e03fcdcc4c3fb50d0000c70d0000d70d0000ff9640ff00000c425a004f004e0045000000fcfcfcff0000f0414d"
    "0041004e0000003840ffff0000104242004c00490054005a0000000000f4426666a63efcfcfcff09001c0001076666a63e100e0e"
    "ff09001a0001076666a63ed4ceffff0000790001076666e63efcfcfcff0000770001073020524220202030205445202020302057"
    "52006666e63efcfcfcff0000640001073333b33eb8aea8ff0000580001070000c642000008429a9909419a99f1400000b8410000"
    "ff420000e041520055004e0000000000084250004100530053000000e85af7ffff7406ba9e1fe700c3ba8ccbe700c3e847f7ffff"
    "0f84470100006089eb89e583e4f081eca000000083784000750753e85945000058e8be03000089e781c7800000006aee5ef30f2a"
    "c6f30f590528110000f30f5805f8fbbd00f30f114708f30f59054471bd00f30f58055471bd00f30f100d8472bd00f30f5c0da10d"
    "00000f2fc1727cf30f100d9472bd00f30f580da10d00000f2fc1776789f0996a0559f7f9b9a2a6965085d2751af30f100d2c1100"
    "000f57d2f30f101d30110000e865010000eb3c837b2000741c8b431c85c07415e85d030000730e3c02720a3c0474204283fa0277"
    "1af30f101540110000e874000000f30f101544110000e8670000004683fe120f8e3cffffff8b431c85c07407e81d030000724183"
    "7b2c007428a1ec02e60085c0741f837b340177198b48044983f90377108b5028895708b900edffebe8490000008b15f8fbbd0089"
    "5708b9ff8c3aebe836000000e817ba020089ec61c3e9cebf0900b9a2a69650f30f100d3c110000f30f101d30110000837b200075"
    "08f30f590d24110000e998000000f30f100d2c1100000f57d2f30f101d3411000051e87f00000059d9470cd82538110000d95f14"
    "d94710d80538110000d95f185389fbe80a00000083c304e8020000005bc35181e1ffffff0081c9000000eae870bb0200ff730c6a"
    "00ff37e8d4ba0200ff730c6a00ff7704e8c7ba02008b0c2481e1ffffff00e849bb0200ff73146a00ff7704e8acba0200ff73146a"
    "00ff37e8a0ba020059c3f30f5815f0fbbd00f30f104708f30f5cc3f30f11470cf30f58c3f30f58c3f30f114710f30f5cd1f30f11"
    "17f30f58d1f30f58d1f30f115704e8f1ba0200ff770c6a00ff37e855ba0200ff77106a00ff37e849ba0200ff77106a00ff7704e8"
    "3cba0200ff770c6a00ff7704e82fba0200c36690cdcccc3e48e1b642004083450000b040000010410000f0400000d841000096c3"
    "000096436083ec3089e78d7424546a0859f3a5be761100008d5e408d7c24206a0459f3a5e84900000039de72ee83c43061c30000"
    "40400000704100c6ff4a00d6ff00000040c0000070c100c6ff4a00d6ff000000000066666640e2ffffff00b9ffff000000006666"
    "66c0e2ffffff00b9ffff53568d5c240c31f68b4b28e81aba0200e8130000008b4b2ce80dba020083c304e8030000005e5bc3e809"
    "00000083f608e801000000c3f30f1043200f14c00f124c34240f59c10f124c34140f58c1eb080f57c00f12442404f30f100d7712"
    "00000f14c90f59c1f30f100df8fbbd00f30f590d4471bd00f30f1015f0fbbd00f30f59152071bd000f14d10f120d5071bd000f58"
    "ca0f58c10f120d8072bd000f12159072bd000f2fd176060f5fc10f5dc268cdcccc3d83ec080f130424e8dab80200c30000003f8b"
    "4c2404e95cb902008d4c240451e812f4020058816060ffffeff083487002c74074020303038160780680ffff814878068000006a"
    "00506a0831c931d2e8e3bf0200c38a4005243f2c083c06c3e8f1ffffff720df7410480110000741531c0f9c33c0274043c047506"
    "f641051075030c01c331c0c3e8f2f2ffff747283784000756c837c24040074658b44240885c0745d5189c18b442408e8b0ffffff"
    "59724e7403c2200085d274456089e583e4f083c480b9e072bd00e849990200e848ffffff8b4508ff70248b008b4010ff7008ff75"
    "30ff7528ff7524ff7514e81342000083c418e89db6020089ec61c22000e992131800e874f2ffff0f84ab000000c7812002000000"
    "000000d944242cd84964d9e050b838140000837d20007505b850140000813c242c0bb7008d642404742583c00c837d2000741c50"
    "8b451c85c07413e8fefeffff730cd94204d82534140000d95a0458d900f30f104210f30f5c020f2f05f5010000761c837d200075"
    "090f2f0530140000770dd94210d822d8352c140000dec9d99140020000d9e0d99930020000d94004d99134020000d9e0d9994402"
    "0000d86008d95974e9d7a602008d7600abaa4b430000c843000090410080844400c0324400004cc200c08f440000824400402b44"
    "00c09e4400805944000082c200c09e4400006b440000d243e9f43a0000e9843a0000e870f1ffff0f84e0000000837840000f85d6"
    "00000085c90f84ce00000085d20f84c6000000518b4c240885c9740789d0e821feffff5974386089e383e4f083c480e8ccfdffff"
    "e82af1ffff8b4064ff7514ff7018ff7328ff7324ff7314e80804000083c414e824b5020089dc61c218005281ecbc01000031c089"
    "84248400000089e0ffb424c8010000ffb424c8010000525150e8573a000058595a83c4088d8424d8010000ff30ff70fcff70f8ff"
    "70f4ff70f0ff70ece8e3fa1700608db424a80000008bbc24a400000085ff741389f18b460c8b5610e8ceecffff83c61c4f75ed61"
    "81c4c0010000c21800e9aefa1700813c24bf111800751f817d042d150000751685f67412833d44fcbd00007509833de4fbbd0000"
    "750b5589e583e4f0e9113b1600608b45008b008b401083e8148b586489e583e4f081ecc00000008dbc2480000000c74708cdcccc"
    "3d8b451483e80883f8040f92c0837d140e7202b0010fb6c08947108b431889471431c08947188b4524837d2c007515837d280074"
    "0f83f804770a8b0485721d00008947188b45088b0d5cfcbd008d1c880f1244c8208b5530f30f10155a1d0000837d2c007518f30f"
    "10155e1d0000837f18007518f30f1015661d0000eb0ef64653017508f30f10153a1d0000f30f105b78f30f115f24f30f5dd30f14"
    "d20f129a500200000f58da0f5fc30f129a600200000f57e4f30f100d321d00000f14e10f5cdc0f5cda0f5dc30f1307e8f8fbffff"
    "bb12110cff8b45088b80dc010000e81ffcffff7376837d2c0074503c01756ca15cfcbd0085c00f94471075058b5f14eb5a480f84"
    "a3000000b8861d0000b9a89f96fff30f10059d0d0000e8c6050000b8861d0000b9292524fff30f10055e0e0000e8af050000e938"
    "010000f64653010f85bb000000837f18000f8562010000b8af1d0000b9a89f96ffeb3ef64653010f859b000000837d2c00754083"
    "7f18000f853c010000b8861d0000b99b938cff837f10007414b8e11d0000b9f4f1eefff30f1005361d0000eb08f30f1005521d00"
    "00e83f050000e906010000bb3a1d00008b45088b0080782805750383c30cb9080606fff30f1003e814050000b9867e79ff837f10"
    "007405b9fcfcfcfff30f104304e8fa040000b9292524ff837f100074038b4f14f30f104308e8e2040000eb73f30f10055a1d0000"
    "837f10007508f30f1005561d0000837d2c007524f30f1005661d0000837f10007508f30f1005621d0000837f18007408f30f1005"
    "5e1d0000f30f5d4724f30f114720f30f59056a1d000089d9e887040000f30f104720b82a1e0000b9fdfbfaffe878040000837f18"
    "00753e8b4620c1e80383e07f83672c0083f8647209c7472830003000eb1db30af6f3660530300fb6d40fb6c08957283c30740866"
    "8947286689572a8d4728894718e88eb102008b571885d2745d8b45088b0080782805740bb8081d0000837d2c007511b8161d0000"
    "8d4f2839ca7405b8241d00008b4d088b99a4000000ff81a40000006bdb1c8d8c19a80000000f10070f110189410c8d472839c275"
    "0a0f12000f1341148d511489511089ec61c218005589e56083ec2089e78b4508e8d1f9ffff0fb6d88b4d0cd905f0fbbd00d80d20"
    "71bd00d8055071bd00d95f10d9059472bd00d825031c0000d95f14ff7518ff75085153e8fb37000083c4108947088b750c8b16b9"
    "9400000084db7517f64605107404b146eb3a85d27436803a537531b16eeb2d80fb01740f80fb037523f64606087410b306eb1983"
    "f802750731c9894f08eb0db1b385d27407803a4f7502b180894f1889d880fb06750148e88b0100007508837f08007502b0066bc0"
    "168db0185a00000fb6830f1c00008d0446500fbe06837f08007e02f7d80fbe5601e862010000b9cec2b2fff30f10055e1d000080"
    "fb05722280fb0674118b550cf6420608750883c02783f84e772ab8721c0000b93840ffffeb23e82001000075176b57082e39d07d"
    "08f30f1005071c0000b8581c0000eb05b8691c0000e887020000b8af1d0000f30f10050b1c0000b9a89f96ffe87002000083c602"
    "3b34240f826dffffff5880fb0572466adc5e89f06aca5ae8d0000000b8af1d0000f30f10050b1c0000b9a2a69670e83a02000083"
    "c60c83fe247ed7be741b000080fb05740681c61c000000e8b3000000e98800000080fb017513bea31b0000837f08007e1281c60a"
    "000000eb0a80fb04750abeb71b0000e8870000008b471885c0741c8b4f08e858000000740231c95150ff7708ff7714e88c370000"
    "83c410e83f000000751d8b451085c074168b0085c07410f6405301740abeca1b0000e840000000bed41b0000e836000000837f18"
    "00740abee71b0000e82600000083c420615dc380fb01740380fb03c350db0424d84710d91f891424db0424d84714d95f045ac30f"
    "be060fbe5601e8ddffffff0fb64602f30f2ac0f30f5e059d0d00000fb7460305161c00008b4e0585c975038b4d14e83601000083"
    "c609803e7f75c4c3f8b81ecb01a2a6969000b82300004c89caff00a68c6d00a2a696707f00a21ecb01a2a69690000028cb01a89f"
    "96ff7f17001ecb01a89f96ff7fe9001ecb01a89f96ff7ff0f732cb01a89f96ff00c5c86d00cec2b2ff7f00008c1402fdfbfaff7f"
    "000041cb01ffffffff000036cb01000000007f0000240000bde0faff00001e00000c49a5ff0000123900ffffffff7f00008c4100"
    "0070c1333333400a090a0a090b0a1c88f29ad89a28880e9ad8bcc4bc3c9a28bcc4e8b9e847bc3ce8b918b91847e84718b944c444"
    "3c184744c466d86628443c66d878f2780e66280488f078f07810881008fcfd409b48a1040326912c8962af5cb704fc00fc8d048d"
    "040008fa00faa706a70600eaae008816ae00a90c96b29db29d2d962d63b26ab26a2d632d9d266326632d9d2db8e11d0000565389"
    "c60fb61e46f30f5e056e1d0000f30f11471c80671f7ff30f11470ce81caf02000fbe06f30f2ac00fbe4601f30f2ac8f30f59470c"
    "f30f594f1cf30f5807f30f584f0468cdcccc3d83ec08f30f110424f30f114c2404e852ae020083c6024b75c05b5ec390c3f5a83e"
    "fcfcfcff00000d000307ae47613efcfcfcff0000090003073d0a173fffffffff000012000300000040400000a040000030410000"
    "20419a9909413333c3409a99b14033339b409a998940000087410000b4410000704100002c41000034413333333f0000f04230cb"
    "e70040cbe7001ccbe70004cbe7004276e6001488c09898689878c09898c0884088689888c078c078408840884078406868986898"
    "6868684078c078048888788878788878147800683c3c68007878000078c468983c7800983c880098c4780098c4c4980088780000"
    "883c9868c4247800722561474761780047612572007878000078db72b9617800b9619f478e2578008e2588008edb78008edb9fb9"
    "b99f7800b99fdb8e008878000088258e479f7800479f61b972db2800881fad15c100a100a1ebc1e1ad008872db590343005be35b"
    "e336d946c972db476118551440384d384d36274a314761b961b631ca27c84dc84dec40e855b9618edbbac9cad9a5e3a5e3bd00a7"
    "038edb90000000000000284200802e430000944100000442ffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    "ffffffffffffffffffffffffffffffffffffffff60e821e7ffff0f842f010000837840000f8525010000a17c1e000085c00f8418"
    "0100005550e8f337000083c40885c00f840601000089c689e383e4f081ec90000000e8e0e6ffff8b406485c0742a8b4018898424"
    "80000000e867f3ffffffb42480000000ff760cff752c57e8cd00000083c410e8c8aa020089e1e861e702008b46088944243089e0"
    "e849f3ffff8b4e0cc1e11881c9ffffff00e882ac0200b8801e0000837d2c007505b88c1e0000d907d805841e0000d99424840000"
    "00d820d99c2480000000d94704837d2c007408d805881e0000eb06d8059d0d0000d994248c000000d820d99c24880000008db424"
    "80000000bd0001030289e883e00269c00000c01f5089e883e00169c00000803f50e8baab020089e883e002ff7708ff74460889e8"
    "83e001ff3486e861ab0200c1ed0875c5e807aa020089dc61c3608b7c24248b6c2430d1ed81e57f7f7f0081c5808080008b44242c"
    "d1e8c1e01809c58b74242883e601d9470485f67406de05f3010000d95c242431db89e9e8a0ab0200d9442424d907de05aa200000"
    "e8abe6ffff89e981e1ffffff00e882ab02006a030fbe83b920000050db0424d80cb5b0200000d844242c0fbe83b8200000890424"
    "db042458d80dac200000de05aa200000d807e865e6ffff83c302ff0c2475c15883eb0283fb20729161c39400295c8f3ecdcccc3d"
    "295c0f3e64005c264747265c0064da5cb947a4269c00a4dab9b9daa4009c26a447b95cda6400833d300bb700007528a1740cb700"
    "85c0741f8b402885c074188b401485c074118b40343d0000c5437e073d004019447c05e950a20f00c36690905589e550d905f8fb"
    "bd00d80d4471bd00d905f0fbbd00d80d2071bd00d8055071bd00d95dfc8b45fcd8055471bd00d95dfc8b55fcc9c35589e5575653"
    "53938955f089cea110fcbd0083e00174098b4304c1e81483e00131c96bd10e85c074138a54131bc0ea040fb6d283fa0b0f4dd16b"
    "d20e01da0fbf7a22893c8e0fbf521c89c7f7df19ff83cf010fafd78b7df089148f4183f90b75c15a5b5e5f5dc35589e557565383"
    "ec08938955ec31c08365f0008b7dec0fa3c773188b348b31d23934830f9cc289d60f9fc20fb6d229d60175f04083f80b75da8b45"
    "f05a595b5e5f5dc35589e5d94508d905fc5c0000d8c9d805005d0000d9c9d80d045d0000d905085d0000d9c9dbf1dbd1ddd9d9c9"
    "dbf1dbd1ddd95dc35589e557565381eca00000009689d3e8d8feffff89855cffffff899558ffffff8a430588c183e13f884d8797"
    "83e73fd9058472bd00d9050c5d000083ff077e08ddd8d905105d0000dec1d99d78ffffffd9059472bd00d905145d000083ff077e"
    "08ddd8d905105d0000dee9d99d70ffffff83ff077e1e83ff0c742a83ff0ad905205d0000d95d8c7430d9051c5d0000d95d90eb2e"
    "d905285d0000d95d8cd9052c5d0000eb1ad905185d0000d95d8cd9051c5d0000d95d90eb09d905245d0000d95d90d9e8d84590d9"
    "5594d95d98d905305d0000d95d8083ff077e09d905345d0000d95d808d4dc88d559c93e832feffff898560ffffffc74588fc0700"
    "00807d8709741183ff046a3e5ab8000000000f4cc289458831c90fb6458783e8048b548d9cc1ea1fdb448d9cd9e1d9449594d9c9"
    "dbf1dac1ddd9d905605d0000d9c9dbf1dbd1ddd9d95c959483f803770f31d2837c8dc8630f9ec2d3e20955884183f90b75bb31db"
    "d94580d8c8d99d54ffffff8b449d9c894580db4580d9e1d99574ffffff8b4c9dc8898d6cffffffd94590d9c1d9c9dbf2dddad9c1"
    "d9c1d9c9dbd2dddad9458cd8cad9cadee9d9458cd8cbd82d645d000089c2c1ea1fd9449594dee4def3d9458c83ff077f0cddd8d9"
    "05385d0000d9cbeb02d9cbdbf3dbd3dddbdecadec1d98558ffffffd95d80833d14fcbd00007518c78564ffffff00000000d90544"
    "5d0000d99d68ffffffeb18d9053c5d0000d99d64ffffffd905405d0000d99d68ffffff85c07902d9e08b45880fa3d8731fddd889"
    "d9928d459ce84bfdffffd9050c5d000089857cffffffda8d7cffffffd9855cffffffd99d7cffffff807d87090f8590000000ddd8"
    "83fb017f14d905545d000085db7536ddd8d905505d0000eb2c89d98b55888d459ce8fbfcffff894580db4580d905485d000083bd"
    "60ffffff007508ddd8d9054c5d0000dec9d8857cffffffd905585d000083fb017e0cddd8d9055c5d0000d9c9eb02d9c9d914ded9"
    "c9d88578ffffffd95cde0483fb010f8e1b020000d9857cffffffd8c0dee1d91cdee911020000db856cffffff83ff037f7fd80d68"
    "5d0000d82d3c5d0000d98574ffffffd9056c5d0000dff1ddd8764a31c039c37e44db44859cd9e1d9056c5d0000dff1ddd8762f8b"
    "8d6cffffff3b4c85c87d23d94580d82d705d0000d844c604d9c9dbf1dac1ddd9d905745d0000d9c9dbf1dbd1ddd940ebb885db75"
    "0ed905785d0000d9c9dbf1dac1ddd9d84580eb4183ff077e15d94580d88564ffffffd9c9d88d68ffffffdee9eb27d9056c5d0000"
    "d9c9dbf1ddd9720ed80d7c5d0000d805345d0000eb08ddd8d9053c5d0000d86d80d98578ffffffd9c9dbf1dac1ddd9d98570ffff"
    "ffd9c9dbf1dbd1ddd9d9857cffffffd8c2d914ded9c9d954de0431c089c283e20183f80d7e2885d274058d50f3eb056a0c5a29c2"
    "8b8d60fffffff7d919c983c9010fafd1895580db4580d9eeeb1785d274058d5001eb0489c2f7da895580db4580d9eed9c9d9c3d8"
    "c2d95d80d8c2d9957cffffffd9c9d8c4d9c0d9e1d905645d0000d9c9dff1ddd8777fd98578ffffffdff2777bd98570ffffffd9ca"
    "dff2ddd97773d9c3d9e1d905805d0000d9c9dff1ddd8720cd8cbd9eedff1ddd87759eb02ddd831d239d37e27d9857cffffffd86c"
    "d604d94580d82cd6d8c8d9c9d8c8dec1d98554ffffffdff1ddd8772b42ebd57526ddd8ddd8ddd88b45808904de8b857cffffff89"
    "44de04eb2addd8ddd8eb08ddd8ddd8eb02ddd8403d540200000f85f9feffffddd8ddd8ddd8eb08ddd843e968fcffff4383fb0b0f"
    "855efcffff807d8709741a31c0d9855cffffffd8c0d904c6d8e9d91cc64083f80b75f2ddd881c4a00000005b5e5f5dc35589e551"
    "ff3510fcbd0091b8003c1600ffd0c9c35589e557565389d783e00f4885c078168d14c78a1a8d73f589f180f903760980fb1075e7"
    "eb0231d2925b5e5f5dc38b480cf640080cb800000000742885c974285589e5530fb6591839d375190fbe411f89c2f7d0c1e81f80"
    "fa800f97c20fb6d229d0eb01c35b5dc3c35589e5518945fcd945fc8955fcd945fcd9c9d8c8d9c9d8c8dec1d9fac9c35589e55756"
    "5383ec0c9689d7894dec31dbd905845d0000d95df039fb7458d904fed824ded95de88b45e8d944fe04d864de04d95de88b55e8e8"
    "a5ffffffd84d08837dec0074108b45ec8b049885c07414f6405301740ed80d885d0000d8258c5d0000eb06d825905d0000d945f0"
    "dbf1dbd1ddd9d95df04383fb0b759ed945f083c40c5b5e5f5dc35589e583ec088945fc8955f8e84affffffd905945d0000d9c9db"
    "f1dac1ddd9d905985d0000d9c9dbf1dbd1ddd9d9e8def1d945fcd8c9d95dfc8b45fcd84df8d95dfc8b55fcc9c35589e557565383"
    "ec449389d78b45088945d08b450c8945ccd94308d955c88b028945d88b42048945d46b4518058945b8d95dec8365dc00db45dcd9"
    "4510d8e1d80d9c5d0000d94514d9c9dbf1dbd1ddd9d955f0d945ecdff1ddd80f8378010000d945ccd8c9d9c9d84dd0d82fd95dc4"
    "d86f04d95dc0c745bc06000000eb02ddd8ff4dbc0f843d010000d945f0d80da05d0000d945ccd8c9d9c9d84dd0d86dc4d95db4d8"
    "6dc0d95db0d945f0d80da45d0000d95de4d945f0d95de831f68b0383c00a39f00f8ca100000083fe0a7f0c8b43108b14f08b44f0"
    "04eb088b54f3bc8b44f3c08945e0d945e0d86db08955e0d945e0d86db4d955e0d9c98b45e0d955e08b55e083fe0a7f09d984b31c"
    "010000eb07d984b3c4000000d805105d0000d955e0d9cad9e1dff27738d9e1dff1ddd87734e8dffdffffd945e0d82da85d0000de"
    "c1d80dac5d0000d945e8dbf1dbd1ddd9d95de8d945e8d945e4dff1ddd8770ceb04ddd8ddd846e952ffffffd945f0d945e8dff172"
    "228b45c48945d88b45c08945d4d94514d80db05d0000d9c9dbf1ddd9722dd95deceb44ddd8d945e4d945e8dbf1ddd9d945e4dbc1"
    "ddd9d955f0d945ecdbf1ddd90f82c5feffffd95df0eb02ddd8d945f0d95dec8345dc058b4db8394ddc0f8561feffffeb02ddd8d9"
    "45ecd945c8dff173528b45d889078b45d4894704d905a05d0000d8c9d945ccd8c9d9c9d84dd08b03d86dd8d95df0d86dd4d95de8"
    "8d50028b4df0894cd3048b4de8894cd3088d50018913d905b45d0000dec9d99c83f0000000eb09ddd8c745ec00000000d945ec83"
    "c4445b5e5f5dc35589e557565383ec248945d48955d0d905b85d0000d84d10d9450cd8c9d9c9d84d08d95de8d955dcd9e0d95dd8"
    "6b75141881c67859000031ff31db31c06a0a5a83f80374078d148500000000df0416d945dcd8c9d9c9d84de8d845d4d95de4d845"
    "d0d95de08b4de4894dec8b4de0894df08d50ff83fa01774231c983fb040f9dc18d4c09ff0fbf5486fe0fafd18955e4db45e4d945"
    "e8d8c9d9c9d84dd8d845ecd95de4d845f0d95de08b4de4894dec8b55e08955f085ff7518eb0485ff7507b8100b09ffeb1e85c075"
    "148b45188b00eb1383f80275088b45188b4008eb068b45188b400450e87ae6ffffff75f0ff75ece8fae5ffff4383c40c83fb0874"
    "1589d883fb030f8e34ffffff6a075829d8e92affffff4783c60c83ff020f8519ffffff8d65f45b5e5f5dc35589e5565383ec1493"
    "31f639330f8e92000000d905bc5d0000d88cb3f0000000d955ec8b44f36c8b54f3708945f08955f4d80da05d0000d945f4d8c9d9"
    "c9d84df0d844f314d95de8d844f318d95de48b84b3c4000000837b0400740e81780400eaffff7405b8b45a0000506a01ff75ecff"
    "75f4ff75f08b45e88b55e4e857feffff68b45a00006a00ff75ecff75f4ff75f08b45e88b55e4e83cfeffff4683c428e966ffffff"
    "8d65f85b5e5dc35589e557565383ec388945c08955bc894dd431db8b45d425ffffff000d0000006050e869e5ffff8365e00031c9"
    "31f631ff588365e800c745ec00000000c745f00000803f83fb0119c083e0f083c0203945e80f8fe3000000d945f0d84d08d945ec"
    "d84d0cd945c0d8c2d945bcd8c2d9cad9e085db7420ddd8dddad9c9d905c05d0000d94508d8c1d84df0d9c9d8450cd84decd9caeb"
    "06d9cad9cbd9c9d95dc8d9cad95dc4d9c9d845c0d95dd0d845bcd95dcc837de80074428b45e08975d8897ddc8b7dd0897de08b7d"
    "cc897de48b75c88b7dc45150e841e4ffffff75dcff75d8e836e4ffffff75e4ff75e0e82be4ffff5756e824e4ffff83c4208b45c8"
    "8945e08b4dc48b75d08b7dccd905c45d0000d945f0d8c9d905c85d0000d945ecd8c9d9cbd84decd9c9d84df0dec1d95decff45e8"
    "dee1d95df0e909ffffff4383fb02741085db0f84cbfeffff8b45d4e9d0feffff8d65f45b5e5f5dc35589e5575683ec088945f089"
    "55f48b75108b7d1468100b09b068a89f96ff689a9919406a0057565756ff750cff75085250e83ce3ffff83c43068100b09b068a8"
    "9f96ff689a9919c06a0057565756ff75f4ff75f0ff750cff7508e813e3ffff83c4308d65f85e5f5dc35589e557565383c480894d"
    "cc83f9010f8eb90d00009789d6918d5cc2f0c74708000020418b43088b530c8945dc8945e48955e8d945dcd823d95dd8d945e8d8"
    "6304d95dd08b45d88b55d0e88af9ffff8945dc8955e0837d08010f94458b837d08040f84b5000000807d8b000f85ab000000837d"
    "08020f8583000000837f04000f85490d0000d945e0d9e0d955d88b45d8d905145e0000d945dcd8c9d95dd8dec9d95dd4918b5ddc"
    "8b068b56045351ff75e8ff75e4e8defeffffd945d4d845e4d95dd0d945d8d845e8d95dcc8b4dd08b5dccd945d4d86de4d95dd48b"
    "45d4d945d8d86de8d95dd88b55d8ff75e0ff75dc5351e8a1feffff83c420e9d00c0000837d08007445837d0805c745c400000000"
    "7450d905d05d0000d95dc8eb16837d0801d905cc5d0000c745c401000000d95dc87443d905e05d0000d95dd4837d0803743dd905"
    "d85d0000eb328365c400d905e45d0000d95dc8d905e85d0000d95dd4eb1dd905d45d0000d95dc8d905d85d0000d95dd4eb09d905"
    "dc5d0000d95dd48b45d88b55d0e8abf7ffffd95dd8837d08010f876d010000d945d8d905185e0000dff1ddd80f8613020000837d"
    "cc02d905d85d0000753531c08d1400035710d906d902dff1ddd8751bd94604d94204dff1ddd8750fddd8d9051c5e0000d884071c"
    "01000083c00483f82c75cdd945d8d9c9dbf1ddd90f86c10100008b038945d08b43048945c0d945e0d8c9d945dcd8cad945c0d8c2"
    "d945d0d8c2d9e1d905ec5d0000d9c9dff1ddd87629d945dcd905ec5d0000d9eed9cadbf2ddda7708ddd8d905f05d0000d865d0de"
    "f1dbf4dbd4d95dd8eb07d9cbd955d8d9cbd905f85d0000dff17710d905f45d0000d9c9dff1ddd87630eb02ddd8d945e0d905f45d"
    "0000d9eed9cadbf2ddda7708ddd8d905f85d0000d865c0def1d945d8dbf1dbd1ddd9d95dd8d945d8d84ddcd845d0d95dd0d945d8"
    "d84de0d845c0d95dc08b45d08945e48b45c08945e8837dcc027e1cd86de4d95dd8d86de8d95dd08b45d889038b45d0894304d95d"
    "d8eb06ddd8ddd8ddd8d905205e0000d945d4dbf1dbd1ddd9d95dd4e9b9000000837dcc020f85af000000d945d8d905245e0000df"
    "f1ddd80f869c00000031c0d905fc5d0000d9c08d1400035710d906d902dff1ddd8752fd94604d94204dff1ddd87523ddd9d90508"
    "5e0000d884071c010000dbf1dac1d905285e0000d9c9dbf1dbd1ddd9d9c983c00483f82c75b9ddd8d945d8d9c9dbf1ddd90f8693"
    "000000d945e0d8c9d945dcd8cad806d95dd8d84604d95dd08b45d88945e48b45d08945e8d905085e0000d945d4dbf1dbd1ddd9d9"
    "5dd4d95dd8eb5dddd8837dcc027e55d903d863f8d95dd08b45d0d94304d863fcd95dd08b55d0e8fbf5ffff8945d08955c0d945d0"
    "d84ddcd945c0d84de0dec1d9052c5e0000dff1ddd87619d945d8d80d305e0000d945d4dbf1dbd1ddd9d95dd4eb02ddd86a09ff75"
    "d4ff75d8ff75e0ff75dc8d55e489f8e8f1f5ffffd955d083c414837d08010f8fa9020000d9055c5d0000d9c1d9c9dff2ddd90f86"
    "0f040000d9eed9c931c0dff10f97c08b0f29c1894dc0918b54c7188b44c714894580895584d95d90c7458c0000803f8b45e48985"
    "78ffffff8b45e8898574ffffffd905005e0000d95d9c837dcc027e2ad903d863f8d95db88b45b8d94304d863fcd95db88b55b8e8"
    "79f4ffffd95d9ce816f5ffff89459089558cc745a80000b041d945a8d95f088365b8008b45b86a065999f7f98955a08945b0406a"
    "025999f7f98b4db083e10183f90119d283e2ea83c20b0fafc28945b0db45b0d9458cd8c9d95598d94590d8cad955946b45a00989"
    "45b0db45b0d955b0d945e0d8c9d945dcdecad88574ffffffd9c9d88578ffffffdec2d9c9d95da0dec1d99d7cffffff8b45a08945"
    "ec8b857cffffff8945f0d8459cd905905d0000dff1ddd80f871b010000d945ecd9e1d905345e0000d9c9dff1ddd80f8704010000"
    "d945f0d905f85d0000dff10f87ed000000d905385e0000d9c9dbf1ddd90f87df0000008b45c089078b45dc8b55e08945a08955a4"
    "837dcc027f23d945ecd826d95da08b45a0d94604dee9d95da08b55a0e8fdf3ffff8945a08955a4eb02ddd86a01d905205e0000d9"
    "45d4dbf1dbd1ddd95050d95c2404d945b0d845d8d91c24ff75a4ff75a08d55ec89f8e80af4ffff83c414d945d0d9c9dbf1ddd976"
    "408b45ec8b55f08945e48955e88b45a08b55a48945dc8955e0837dcc020f8e9d000000d94594d803d95dd4d94598d84304d95dd0"
    "8b45d489038b45d0894304eb7fddd8837dcc020f9ec2d9eed945d0dff1ddd80f95c084c2740e837db8057415eb06ddd8eb02ddd8"
    "ff45b8837db8420f8542feffffd905105e0000d945a8dff17408d95da8e923feffffddd88b45c08907d9eed945d0dbf1ddd9743c"
    "918b45808b55848944cf148954cf1889c8408907d905b45d0000d8c991d99c87f0000000d95dd0eb02ddd8d9eed945d0dff1ddd8"
    "0f856b010000eb02ddd88d43f88b4d088d51fd83fa01760f837dcc027e09ff4dcc93e903f9ffffc745d401000000c745d0000000"
    "00d945d0d9eedff1ddd80f94c0837dd4080f8fd000000084c00f84c80000008b45d483f8037e086a03588b4dd429c88d04c08945"
    "c0db45c0d945d8d8c1d95dc08b450883e80383f8017710c745b800000000c745b00000803feb0c8b45dc8945b88b45e08945b0d9"
    "45b0d8c9d9c9d84db8d845e4d95db8d845e8d95db08b45b88945ec8b45b08945f0d945c0d9053c5e0000dff1ddd87747d945ecd9"
    "e1d905345e0000d9c9dff1ddd87734d945f0833d14fcbd00000f84d1050000d905f85d0000dff17714d905f45d0000d9c9dff1dd"
    "d80f865a050000eb06ddd8eb02ddd8ff45d4e91affffff837d08047f5084c0744cd905145e0000d945e0d8c9d9c9d84ddc8b07d8"
    "6de4d95dd8d86de8d95dd48d50028b4dd8894cd7048b4dd4894cd7088d50018917c78487f00000000000c040d905085e0000d95d"
    "d0eb02ddd8d945d0d80d445e0000d945e0d8c9d9c9d84ddcd86de4d95dd8d86de8d95dd48b45d88943088b45d489430c6b45cc50"
    "83c00c29c48d44240f83e0f08945c06b45cc288b5dc001d88945d48b068b56048903895304d94608d826d95dd88b45d8d9460cd8"
    "6604d95dd88b55d8e805f1ffff919235000000808b5dd48903938948046a015bc745d8010000008b04de8945908b44de0489458c"
    "d9458cd864defcd95db0d94590d864def8d95d9c8b459c8b55b0e8bff0ffff8945988955948365a8008365a00043c745b8000000"
    "008b45cc39c37d6fd94590d82cded95db8d9458cd86cde04d95d808b45b88b5580e884f0ffff8945a88955a08b45b88b5580e8ce"
    "efffffd95db88b459c8b55b0e8c0efffffd945b8dbf1dbd1ddd9d80d485e0000d905805d0000837dc400750cddd8d905085e0000"
    "d9c9eb02d9c9dbf1dbd1ddd9d95db8d94594d84da0d94598d84da8dec1d9054c5e0000d9c931c0dff1ddd80f96c08d4400028945"
    "b083659c00db45b0d99d78ffffffd945b8d9ee31c0dff1ddd80f4545b039459c0f8fab000000d98578ffffffda7d9cd9e8d8e1d9"
    "c0d8c9d84db8d94594d8c9d94598decad9c3d8ccd84db8d945a0d8c9d9c9d84da8d9c9dee2dee2d9c9d84590d95d80d8458cd99d"
    "7cffffff8b45c08b4dd88b55808914c88b957cffffff8954c804d945a0d8cad9cad84da8d94594d8cad9cad84d98dec1d95d808b"
    "4580dec1d95d808b5580e863efffff89458092ff45d835000000808b55d48b4dd88944caf8928b55808954c8fcff459ce93dffff"
    "ff8b45cc39c30f8547feffff8b770cc7459c00d6ff9a837d0801741cc7459c2127ff99837d0804740f8b0625ffffff000d000000"
    "5089459c8365cc00837f04000f858700000031c0837d08000f94c08b5dc409d8408945cceb738b45c08b54d8fc8b44d8f88945b8"
    "8955bc8b45c08b54d8048b04d88945b08955b48b45d48b54d8fc8b44d8f88945a88955ac8b45d48b54d8048b04d88945a08955a4"
    "837f0400744e807d8b0074485250ff75acff75a8ff75b4ff75b0ff75bcff75b8e83fd7ffff83c42043395dd87f90ff4dcc31c083"
    "7d0801750931c0837f04000f94c0f7d88b5dcc39d80f8f5c0100006a015bebd5837dcc000f8ec8000000837dcc027427d945c8d8"
    "25505e0000d95d8cd945c8d805545e0000d95d90837d0801752ac74594069ed6ffeb35d905085e0000d95d90837dc4000f856601"
    "0000d9050c5e0000d95d90e958010000837d0804ba2029dbffb8ad9e92ff0f44c2894594c74598100b09b0ff7598ff7594ff7590"
    "ff758cff75a4ff75a0ff75acff75a8ff75b4ff75b0ff75bcff75b8e8e2d6ffff83c430ff7598ff7594d94590d9e05151d95c2404"
    "d9458cd9e0d91c24ff75acff75a8ff75a4ff75a0ff75bcff75b8ff75b4ff75b0eb7879176ae26ae2d945c8d80d2c5e00005252d9"
    "542404d9e0eb44837d0801741e837d0804ba5367ffff6aff580f45d0b81012edffb9cec2b2ff0f45c1eb0aba78f6ffffb800c4ff"
    "ff5250d905505e0000d945c8d8e95050d95c2404d86dc8d91c24ff75a4ff75a0ff75acff75a8ff75b4ff75b0ff75bcff75b8e82f"
    "d6ffff83c430e97dfeffffd945d0d9eedff1ddd80f84dd0000008b078d50ff8b4ddc8b5de0894cc764895cc768837d0801741983"
    "7d0804741a8b450883e80383e0fdb8b45a00000f44f0eb0cbecc5a0000eb05bec05a000089b497c4000000e9930000008b459c25"
    "ffffff008945988b459c894594c7458c00000000e9a6feffffd945ecd823d95ddc8b45dcd945f0d86304d95ddc8b55dce865ecff"
    "ff8945dc8955e06a096800006041ff75c052508d55ec89f8e890ecffffd955d083c414d9eedff1ddd80f8464faffff8b45ec8b55"
    "f08945e48955e8e953faffffd905585e0000dff10f8743faffffd905045e0000d9c9e926faffff8d65f45b5e5f5dc35589e55756"
    "5381ecfc000000898528ffffff899510ffffff898dfcfeffff91b8e08d1a00ffd0838d00ffffffff83f80a7718918b9510ffffff"
    "8b8528ffffffe89deaffff898500ffffff8d8d38ffffff89ca8b8510ffffffe86ae4ffff83a524ffffff0031f683fe0a0f87d009"
    "00008b8500ffffff39c60f94850bffffff83bd24ffffff0b740d80bd0bffffff000f858c09000089f18b9510ffffff8b8528ffff"
    "ffe83aeaffff83f80a0f878f0900008bbd28ffffff8b4cc7088b44c70c8985f8feffff8b45088b54f0048b04f0898564ffffff89"
    "9568ffffff978b4004898534ffffff250020000089850cffffffd9e8f60510fcbd0002d9e8d9e0dbc9d9951cffffffd9c98b84b5"
    "38ffffffd99d20ffffff83f80f7f1883f8f00f9fc084c0d9e8d9e0dbc9ddd9d99d20ffffffeb02ddd8c7852cffffff0100000083"
    "8d18ffffffff6a015b89cf83e70f8b852cffffff4839f80f83ab0800008b85f8feffff8b952cffffff8d54d0f80fb60288c18985"
    "14ffffff8a4204888504ffffff8d43ff8b84c564ffffff898534ffffff8d43ff8b84c568ffffff898530ffffff83bd0cffffff00"
    "0f854103000080bd0bffffff000f843403000083bd14ffffff1675148a4207c0e8040fb6c0898518ffffffe99407000080f9180f"
    "878b070000b8000220010fa3c80f837d07000031f683bd14ffffff1575098a4a05c0e9060fb6f18a8504ffffffc0e8040fb6c80f"
    "b6420783c080d9851cffffffd80d7c5e000089852cffffffda8d2cffffffd99d2cffffff0fb6420683e840d905805e0000898520"
    "ffffffda8d20ffffffd99d14ffffff8b8518ffffff48d9852cffffffd99d20ffffff83f8077720d905845e0000daa518ffffffd9"
    "851cffffffd80d205e0000dec9d99d20ffffff83fe02752783f90a7f228b9510ffffff8b8528ffffffe83ee8ffff83f80a770c8b"
    "7d08d904c7d99d2cffffffd905885e0000d98520ffffffdbf1dac1d9058c5e0000d9c9dbf1dbd1d98530ffffffd98514ffffffd8"
    "e985f67538d9852cffffffd9e1d9c3d9e1d9c9dff1ddd8763fdddad9c9d9852cffffffd80d305e0000dbf4dac4dddcd9cbdbf2db"
    "d2dddad9c9d9caeb21dddcdddad9cad9852cffffff83fe027516d80d905e0000d8c3eb0cdddcdddad9cad9852cffffff83fe02d9"
    "eed905945e0000d905985e0000742ad9cadbf47628dddbd9c9d9cad9852cffffffd88534ffffffdbf2dac2dddad9c9dbf2dbd2dd"
    "dad9c9eb2fd9cbeb04d9cad9cbdbf1dac1ddd9dbf2dbd2ddda83bd18ffffff007810d9c1d8cdd9c9dbf1ddd9d9c9dbd4eb02d9c9"
    "8d43018b7d0c837f04007445ddd8d9cbd80d9c5e0000d9c0d905a05e0000d9cadff2dac1ddd9d905a45e0000d9c9dbf1dbd1ddd9"
    "d994dd64ffffffd9cad8053c5d0000d99cdd68ffffffd9cae9ac000000d98534ffffffd9c5d9e1d905585d0000d9c9dff1ddd876"
    "5bd905d85d0000d9cddbf5dddd764ddddcd9c9d9cad9cbd80db45d0000d905a85e0000d8cddec1d99cdd64ffffffd905ac5e0000"
    "d994dd68ffffffd905b05e0000d8cdd99cc564ffffffd99cc568ffffffd9cad9c9d9cb8d4302eb24d9c5d8e1d80db45e0000dec1"
    "d99cdd64ffffffd9cbd80db85e0000d99cdd68ffffffd9cbd99cc564ffffffd9cac784c568ffffff00000040408d5801dff2761e"
    "d905bc5e0000d9cadbf2dac2dddad905705e0000d9cadbf2dbd2dddaeb0addd9d9055c5e0000d9c9d99cc564ffffffd99cc568ff"
    "ffffe91905000083bd14ffffff11755b83bd0cffffff00741239bd2cffffff730a807a08120f84590400000fb6420783c080d985"
    "1cffffffd80dc05e0000898534ffffffda8d34ffffffd905c45e0000d9c9dbf1dac1ddd9d9050c5d0000d9c9dbf1dbd1ddd9e924"
    "04000083bd14ffffff120f850c0400008a8d04ffffff83e10f888d14ffffff8b8504ffffff83e00f0fb64a0783e940d905805e00"
    "00898d04ffffffda8d04ffffff83f8060f8f0e01000085c0752739bd2cffffff731f807a081275198a4a0c83e10f80f906770ed9"
    "05645e0000d9c9dbf1dbd1ddd9d98520ffffffd80c855c590000d8c90fb68d14ffffff83e90483f901772dd905605e00008b4d0c"
    "837904007508ddd8d905645e0000d905bc5e0000d9cadbf2dac2dddad9c9dbf1dbd1ddd9d88534ffffffd99d34ffffffd80c8540"
    "590000d8ad30ffffffd99d30ffffff83fb010f851102000083f8060f858c010000d905d85d0000d98568ffffffdbf1ddd90f868a"
    "01000039bd2cffffff0f8360010000807a08120f855a0100008a420c83e00f3c050f8550010000d825c85e0000d905845d0000d9"
    "c9dbf1dac1ddd9d905545d0000d9c9dbf1dbd1ddd9d99d30ffffffe92501000083f807742683f80b7567ddd8d98534ffffffd905"
    "e85d00008b450c837804007518ddd8d905e05d0000eb0eddd8d98534ffffffd905685e0000d88d20ffffffdec1d99d34ffffffd9"
    "8530ffffffd9056c5e00008b450c837804007508ddd8d905805d0000dec1d99d30ffffffe99f00000083f8087528ddd883fb010f"
    "8e3f020000d98520ffffffd80dcc5e0000d88534ffffffd99d34ffffffe90301000083f8090f8517020000d9851cffffffd80dd0"
    "5e0000dec9d98530ffffffd805705d0000d905285e0000d9c9dbf1dac1ddd9d905d45e0000d9c9dbf1dbd1ddd9d99530ffffffd9"
    "8534ffffffd905885d0000d8cbd8c1d99cdd64ffffffd9c9d99cdd68ffffffd9c9d8c0dec1d99d34ffffff4383fb010f85880000"
    "00eb0addd8eb06ddd8eb02ddd8d905cc5e0000d98568ffffffdff1ddd87709eb02ddd86a015beb61d98564ffffffd9eedff1ddd8"
    "75edd98534ffffffd9e1d905905d0000dff1ddd876d98b85fcfefffff64430051874ccd98520ffffff39bd2cffffff73168a420c"
    "83e00f83e80583f8017708d80dd85e0000eb06d80d3c5e0000d99d34ffffffeb9a0fb68514ffffff83e80483f801776cd905cc5e"
    "0000d98568ffffffdff1ddd8765a39bd2cffffff735231c0d98534ffffff83f80b74438b5508d904c2d9c1d8e1d9e1d9053c5e00"
    "00dff1ddd87624d905705e0000d9eedff3ddda770addd9d905705d0000eb02d9c9dec1d99d34ffffffeb04ddd8ddd840ebb2ddd8"
    "d905f85d0000d98530ffffffdbf1dac1ddd9d905385e0000d9c9dbf1dbd1ddd9d99530ffffffd905dc5e0000d98534ffffffdbf1"
    "dac1ddd9d905e05e0000d9c9dbf1dbd1ddd9d99534ffffffd8a4dd5cffffffd99d14ffffff8b8514ffffffd8a4dd60ffffffd99d"
    "14ffffff8b9514ffffffe826e2ffffd905cc5d0000d9c9dff1ddd872238b8534ffffff8984dd64ffffff8b8530ffffff8984dd68"
    "ffffff43eb06ddd8d9eeeb0bff852cffffffe9d7f7ffff83bd0cffffff00742addd8d905e45e0000d98568ffffffdff1ddd80f87"
    "aa000000c78534ffffff00000000d905145d0000eb21d99d34ffffffd905745e00008b85fcfefffff6443005187508ddd8d90578"
    "5e0000d98534ffffffd88564ffffffd99d34ffffffd88568ffffffd99d30ffffff8b8534ffffff89856cffffff8b8530ffffff89"
    "8570ffffff6a026a0259eb0a0fb6850bffffff5089d98d9564ffffff8b450ce80de8ffff58eb1fff8524ffffff83bd24ffffff0b"
    "8bb524ffffff0f44b500ffffffe927f6ffffff8524ffffff83bd24ffffff0c75d88d65f45b5e5f5dc35589e557565383ec748945"
    "98895588894d90f60510fcbd0002d9e8d9e0d9e8dac9ddd9d95d9431db31ff89d98b55888b4598e854e0ffff8b75900fb6741e05"
    "83f80a77148b4d988b54c10c8b44c108e84be0ffff85c0751b83e61f83ee0c83fe01776dd905f45e00008b4508d80cd831c0eb65"
    "d905e85e000080380c775addd88a5007c0ea030fb6d28d72f88975a483fa077f086a085929d1894da431c9837da4070f9fc189ce"
    "8b4da401ced905f85e00008975a4da4da456d91c24e85adaffff59d9459483fa077f02d9e0dec9eb0831c0d905e85e0000d9549d"
    "c831d285c07511d905e85e000031d2dff1ddd80f97c2eb02ddd888d9d3e209d74383fb0b0f8525ffffff31c00fa3c7734731d20f"
    "a3d7723ad94495c8d94485c8d8e1d9e1d905105d0000dbf1ddd9761e8b5d08d904c3d9cadbf2dddad905ec5e0000dad1ddd9dec1"
    "d95c85c8eb04ddd8ddd84283fa0b75bb4083f80b75ae31ff8365a4008b4da48b55888b4598e81edfffff83f80a0f87f50300008b"
    "5d988b54c30c8b44c308e819dfffff918b45908b75a48a54300531c085c974030fb6018b5d088b75a48d34f38b1e8b7604895da8"
    "8975acd945a883f80d0f85a7010000ddd80fb6410783c080d945948945a0da4da00fb6410683e8408945a0db45a0d9559cd9c1d9"
    "e1d9558cd9056c5e0000b9ff78b2ffdff2ddd9761cd905805d0000d9c9dff1ddd819c981e173c0f7ff81e97429b700eb02ddd8d8"
    "0dfc5e0000d905005f0000d9c9dbf1dac1ddd9d905045f0000d9c9dbf1dbd1d95db0d9459cd80d085f0000d905f05e0000d9c9db"
    "f1dac1dbf2dbd2dddad9c9d9e0d95db485ff7540d9056c5e0000d9459cdff1ddd87310ddd8d905cc5e0000d905085e0000eb06d9"
    "055c5d00005252d95c2404d91c248b45b08b55b4e87ee3ffff595be9d0020000ddd883ff020f85c5020000d945b0d865a8d95da0"
    "8b45a0d945b4d865acd95da08b55a0e845deffffd905145e0000d9c9dbf1ddd90f8688020000d80d905e0000d95da0d905405e00"
    "00d945a0dbf1dbd1ddd9d95da0e8b8deffff894584895580d94580d84da0d945a0d84d84d86db0d95da0d86db4d95d848b45a089"
    "45b08b45848945b4d9459cd9056c5e0000b81c590000dff1ddd8761ad905805d0000d9458cdff1ddd8b834590000ba285900000f"
    "42c28b5d0c89430c6a066a02598d55a893e9f401000083f80e0f85b200000083ff020f85ee010000d9c031c06a015a83f80ad905"
    "0c5f00007f5f83fa277f608b5d908a4c030583e11f83e90c83f90177128b5d08d904c3d8ead9e1d9c9dbf1ddd97714d94485c8d8"
    "ead9e1d9c9dff1ddd87623ddd8eb04ddd8ddd88d0452f6c201740789d0f7d08d04408945a0db45a0d8c1426aff5840eb96dddad9"
    "c9eb04dddad9c9d905105f0000d9cadbf2dac2dddad905145f0000d9cadbf2dbd2dddad9c9d95db0d95db46a056a0259e9330100"
    "0083e21f83ea0c83fa01770c83ff02741addd8e93801000083ff010f852901000085c00f8425010000eb076a025e85c074218a59"
    "0489de83e60f83f80c7f128a410583e00388d9c0e90409c80fb6c0eb0231c08b5da4d9449dc8d905e85e0000dff1770addd8d905"
    "185f0000d8c9d955a08b5da083fa01770cd905a85d000085c07512ddd883e6070fb68e14590000894da0db45a0d955a085c07445"
    "83fa017732ddd8d945acd9c1d8e3d80da85e0000dec3d9cad95db0d905085e0000d8ead95db4d95db8d8253c5d0000d95dbc6a03"
    "58eb4adddad95db0c745b40000e0c1eb2cdddad9c9d905785d000083fa01770cddd8d905a85d0000d9caeb02d9cad95db0dce1d9"
    "c9d95db483fa01760bd8051c5f0000d95da0eb02ddd86a02588d4801895cc5a88b5da0895cc5ac83fa0219c083c004508d55a88b"
    "450ce87ae2ffff58eb0eddd8eb0addd8eb06ddd8eb02ddd8ff45a4837da40b0f85e7fbffff4783ff030f85d9fbffff8d65f45b5e"
    "5f5dc35589e557565383ec6c8b7d088d4dc88d559c8b4510e8cdd4ffffc745880c00000031f6ff4d880f845f02000031c06aff59"
    "8b54859c0fafd281fae10000007f058364859c000fa3c6723285c9782c8b5c859c8b548d9c895d98db4598d9e1895598db4598d9"
    "e1dff1ddd8770e09da750c8b5c8dc8395c85c87e0289c14083f80b75af8b448d9c99895598834d98018b550c8a540a0583e21f83"
    "ea0883fa030f96c28b5d980fafc3894594db4594d955948b448dc889458cf7d8894590db4590d95590837d14007460d905205f00"
    "00d8cad805245f0000d905285f0000decbd9052c5f0000d9cbdbf3dbd3dddbdbf2dbd2dddad905305f0000d8c9d805345f0000d9"
    "05045d0000decad9c9d805385f0000d9c9dbf1dbd1ddd9d905385e0000d9c9dbf1dbd1ddd9eb35ddd8ddd8ff7594e85dd4ffff58"
    "d94590d80d3c5f0000d82d405f0000d94590d80dfc5c0000d82d405e0000d9c9dbf1dbd1ddd9d9e031c0db45980fa3c60f83f900"
    "0000d9eed94594dff17549ddd8837d14000f84e4000000837c859c000f85d90000008b5d8c3b5c85c80f8dcc000000d905fc5d00"
    "00d844c704d9cadbf2dac2dddad905745d0000d9cadbf2dbd2dddae9a7000000d905e05d0000837d1400743bddd88b5d0c8a5c03"
    "0583e31f83eb0883fb030f96c384d27410d905045e000084db7518ddd884d2eb0284db7508d905105d0000eb06d9056c5e0000d9"
    "44c704d8ecd8c8d9c9d8c8dee18b5d980faf5c859c895d90db4590d94594dff1ddd87612ddd9d9053c5d0000d9c9dbf1dac1ddd9"
    "eb06dbf1ddd97621d9fad904c7d8cadee9d9cbdbf3dac3dddbd905145f0000d9cbdbf3dbd3dddbeb02ddd84083f80b0f85f4feff"
    "ffddd8d9c98d04cfda4d98d9e0d918d958046a0158d3e009c6e998fdffff8d65f45b5e5f5dc35589e55383ec108b5d08ff3514fc"
    "bd00ff7510ff750c53e851fdffff83c41031c9d905885d0000d944cb04d8c9d95df8d80ccbd95df4e8e3d1ffff8945f08955ecd9"
    "45f4d845f0d95df4d945f8d845ecd95df88b45f48904cb8b45f88944cb044183f90b75bb8b5dfcc9c35589e55756538b7508837d"
    "14007526d9059072bd00d8258072bd00d905445f0000d9c9dff1ddd8760c8b551089f0e894d2ffffeb0fff7510ff750c56e854ff"
    "ffff83c40c31db31ff837d140089f90f454d18680000004089da89f0e83ed8ffff58d80d885d0000d9549e58837d1400751d8b45"
    "10f64005387518d905485f0000d9c9dbf1dbd1ddd9d95c9e58eb06ddd8eb02ddd8d944de04d9058472bd00d8e9d9449e58d9c9db"
    "f1dbd1ddd9d905cc5d0000d82d9472bd00dee2dbf1dbd1ddd9d95c9e584383fb0b0f857affffff8d65f45b5e5f5dc331c085c974"
    "3b8b890c01000085c974310fb71183ea3083fa0977265589e5530fb749028d59d083fb0977136bd20a8d5411d083fa2577078b04"
    "95645c00005b5dc3c35589e557565383ec08837d08000f8484000000837d0c00747e8b45088b40048945f025c011000031db83f8"
    "40757031ff31f68365f0008b45088b54f80c8b44f808e8b9d6ffff85c074248a003c0d750346eb1b3c0e7505ff45f0eb128b450c"
    "8a4438058845ef83e01f3c0e83dbff4783ff0b75c285db7523837df0037e0a3975f07e0a6a025beb1683fe037e1131db3975f00f"
    "9cc3eb0731dbeb036a035b935a595b5e5f5dc35589e5575653508b45088b5d0c8b7d108b75148975f083f8010f85860000008b07"
    "85c0740d8a0083c8203c6f0f84e6000000833d80ffe500087462837df000745c31f65789f28b4df0b8f0130e00ffd085c074498b"
    "1085d2742b668b0a83c9206683f972751f668b520e83ca206683fa6c74066683fa72750c6a115ae806d6ffff85c075084683fe28"
    "75b8eb106a115a93e8f1d5fffff7d8e9980000006a0258e99000000083f803756af6430608756831c96a01588b54c30c8b74c308"
    "83e60f83fe03755385d2744f807a1010754983f8010fb652177f0589d140ebd839d1753789d14083f80675cc31c081fa80000000"
    "0f9fc083fa7f0f9ec20fb6d229d08b1510fcbd0083e202f7da19d283ca010fafc2eb2185c0740431c0eb19f643051075106a185a"
    "938d65f45b5e5f5de955d5ffff6aff588d65f45b5e5f5dc35589e557565383ec3cc745e400000000e8a3ceffff8955ecd945ecd8"
    "6d08d8c0d955e86b450c5c8945ecdb45ecd955d4d95dccda6510d955d0d95dc88b45e48945bc8b45e88945b8837d14007410c745"
    "ec00000000c745f0000080bfeb23d945d4d865e4d95dec8b45ecd945d0d865e8d95dec8b55ece8afd5ffff8945ec8955f0d945f0"
    "d9e0d95ddc8b45dc8945dc8b45ec8945e0d905405e0000d945f0d8c9d9c9d84decd86dd4d95dc4d86dd0d95dc0837d140119db83"
    "e30f83fb0f74390fbe049dd85900000faf45140fbe149dd95900006ac05929d1d945bc8945d4da45d4d95dd4d945b8894dd0da45"
    "d0d95dd08b75d48b7dd0eb068b75c48b7dc08b45dc8b55e08945d48955d8837d14007430660fbe049dda590000d9054c5f0000d9"
    "c0668945d0de4dd0d95dd40fbe049ddb5900000faf45148945d0da4dd0d95dd8ff75d8ff75d4ff75e0ff75dc5756ff75e8ff75e4"
    "e893bdffff8975e4897de88b45d48b55d88945dc8955e04383c42083fb100f8542ffffff68cc5a00006a036800003842ff75f0ff"
    "75ec8b45cc8b55c8e826d7ffff68b45a00006a026800003842ff75f0ff75ec8b45cc8b55c8e809d7ffff83c4288d65f45b5e5f5d"
    "c35589e557565383ec088b45088b701c85f60f8436010000d9052071bd00d955f08a560589d383e33f83eb08d9eedff1ddd80f84"
    "160100008b482085c9756485db0f890701000083782c000f84fd000000d9059072bd00d8258072bd00d905445f0000d9c9dff1dd"
    "d80f86df000000e888ccffff8955f0d905505f0000d8058472bd00d865f0d80d9470bd00d8354471bd00d805a470bd00d91da470"
    "bd00e98c00000083e23d80fa090f859f000000f64106080f8595000000ff7014565153e843fcffff9183c410f6c1016a06580f45"
    "c36bc01605185a00008945ec31f631d231c00fb6bb0f1c000039f77e148b5dec0fbe1c7339d80f4fc339da0f4cd346ebe8d905a0"
    "70bd0049d905885d00007506f7d829d0eb0201d08945ecda4decd80d7070bd00d875f0dee9d91da070bd00b93070bd00b810b502"
    "00ffd0b93070bd00b880ac02008d65f45b5e5f5dffe08d65f45b5e5f5dc35589e557565381eca40100008b5d18ff7514ff750cff"
    "75088db554feffff56e8d1f6ffff83a5acfeffff0089b5bcfeffff83c410ba585c000085db7442f78328010000fbffffff75368b"
    "8b0c01000085c9742c0fb70183e8306bc00a0fb751028d4410d083f81e760dba585c000083f825750c6a1f586bc00c8d90d85a00"
    "008995b8feffff8b450cf64005380f95c00fb6c08985b0feffff31db8db5acfeffff8b45088a441805888553feffff83e01f83e8"
    "083c037711837d1400740b6a015fd905405e0000eb0831ffd905545f0000837d1c0074148b451c8b049885c07440f6405301743a"
    "ddd8eb02ddd8680000803f8b4d1c89da8d8554feffffe890d1ffff59d905505f000085ff740cddd8d905d85d0000d9c9eb02d9c9"
    "dbf1dbd1ddd9d99c9e1c0100004383fb0b0f856fffffff837d14008d8554feffff741256508b4d088b550c8b4510e8c8e5ffffeb"
    "1056508b4d088b550c8b4510e80cf0ffff585a96e86ad5ffff8d65f45b5e5f5dc35589e557565383ec248b5d0c8b73208b431889"
    "45dc8b431c8945d88b43248945d485f60f94c0837ddc000f94c209d0837d08000f94c209d0837dd8000f94c208d0751e837dd400"
    "7418837b280274128b460425c0110000837b2c00741985c0740731dbe9c501000089f1b8e08d1a00ffd08945e0eb4883f84075e6"
    "31ff834de0ff8b44fe088b54fe0ce80dd0ffff8b4ddc8a4c3905884dd388ca83e21f80fa0d761685c074128a0083e80d3c017609"
    "837de00079ac897de04783ff0b75c3837de00a779dff75e0ff73308b55d889f1b8003c1600ffd083f80a77868b75d48b048685c0"
    "0f8478ffffff0fb7400689c28945e03dffff00000f8464ffffff31c0663b9400901e0000720c0f8452ffffff4083f81875ea8b3d"
    "7495b0008b450889c683c6608975d88365dc008b4de08d510189c38b0885c974083978047503ff45dc39d17514397804750f8378"
    "08000f85da000000e909ffffff8b75083b16741b39d1741a85c9741689f92b480489fb2b5e0439cb89c30f43deeb038b5d0883c0"
    "108b75d839f07405895d08eba4837ddc020f8fcbfeffff817de01027000019c983c1056683644de6008b45e0496a0a5e31d2f7f6"
    "83c2306689544de685c975ec8d45e650ba54585452b96858e800b8f02f0400ffd085c074158d45e650ba54585452b96858e800b8"
    "e0490400ffd08b55e0423913751189f92b4b0449750985c07405394308740483630c008913897b0489430885c00f8447feffff8b"
    "430cbadf00000039d00f47c283c02089430c938d65f45b5e5f5dc390080d1914110a1919ffbbdbffff78b2ffe35599ffffcc91ff"
    "ff9640ffd97824ffbbff98ff8cd648ff66a728ff0000803f2db25d3f8104353f0000003f00000000000000008104353f00000000"
    "0000003f8104353f2db25d3f0000803f000080bf810435bfd5ff30012c01b9001a020801000000013201ae00d701cf002e01e600"
    "c2018800d90226025b01b60021027c009502ec01e4ff2001de00200186019c0000000501d700050149017400a30020019d012001"
    "45025b01bf000501960105010802330102c85b2906ce503c0bd4434a12d93a5219de345521e2335629e7345531ec395239f23f4d"
    "41fa48464802503c4f0c583054185e23582562155b3864085c5c6400b200c200d200e200f2000e001e002e003e004e000000afd1"
    "c0d1e4d1f5d106d117d128d139d14ad100000000b0ced8cee5cef2ce0ece1bce28ce50ceeae516e50000afd1bfd1e3d1f2d101d1"
    "10d11fd12ed13dd14cd10000bee5cde0dce0ebe0f8e009e017e026e035e500000000b8ddcadddcdde8ddf4dd00dd0cdd18dd24dd"
    "36dd48ddb0d1bfd1ced1ddd1ecd114d123d132d141d150d100000000ffffffffefe9e2ffcec2b2ff8696ffff3840ffff1418d5ff"
    "78f6ffff00eaffff00c4ffff7f62dbff4526a6ff2f1a71ff6e56e6ff331bb1ff231279ffdf5e7affaa2240ff74172cffff833dff"
    "cc4a00ff8b3200ffffbb40ffcf8500ff8d5a00ff5787ffff0041e6ff002c9cff82a2fdff144ffbff0331b5ffff833dffcc4900ff"
    "8b3200ff709afeff024cfcff0134abffffbb3dffcc8400ff8b5a00ff82d9ffff12b6ffff0080bafffd9a3fffca6202ff894301ff"
    "ffe43dffccaf00ff8b7700ff8c7af1ff3718e3ff25109afffff33dffccc000ff8b8200ffd36998ff9e2e5fff6c1f41ff6e4ef4ff"
    "300cc6ff210887ffd3e5eeff8dbcd3ff438aadffec7850ffb83e14ff7d2a0eff9ad129ff557317ff3a4e0fffbcbcbdff838386ff"
    "59595bffc8b520ff675d11ff46400bff82d9ffff12b6ffff0080baffff833dffcc4900ff8b3200ffffba3dffcc8400ff8b5a00ff"
    "3d3dffff0000ccff00008bff74e2a4ff28be69ff1b8147ff6e56e6ff331bb1ff231279ffe8c89effd29544ff986725ff6060dcff"
    "2525a7ff191971ff7092ffff003cffff0029adff785cffff2800ebff1b00a0ffe8eeb6ffaeb942ff7e8715ff3f2397ff3019a7ff"
    "8c283effa84000ff9e6600ff522812ff0c3cbcff843a0aff083ebcffa06600ff3c521eff843e00ff786700ff2e16c4ff787200ff"
    "882a52ff60300eff2c404aff843008ff425c12ff464240ff544c00ff322e2cff963a00ffa46600ff0c08a8ff562e10ff2e18c4ff"
    "945e24ff241c6cff0834beff0000000000000000000000000000000000000000000000002a14b0ffec51b83d00000c42713d0a3e"
    "00002b43000050410000a84100008041cdcccc3e000097430ad7a33e0080b6434dc62e3e0080e4433333bf410000e041b81e853e"
    "00001041ae47613d0ad7233d0000ec410000ecc100005cc200005c4200008c420000b04100000047000083439a99993d0000c842"
    "0000c04100004843000004425839b43c00009041000034420000003fcdcc8c3f000040416f12833a00401c463d0a973f3333b33e"
    "713d4a3f00009841ec5118400000403f3d0ad73e6f1283ba866118403333d33fbe147b3fc2c5473e000040409a99f93f9a99b93f"
    "0000f04100002c420000b841000020400000244200004243000042c30000bc42000094c20000d0410000c6420000004200007041"
    "00003041000020410000a040000068420000d8410000e84100003842000030429a9999bec3f5683f00003d430000b4420000a041"
    "000060419a99193f1f85eb3ecdcc4c3fcdcc0c3f0000a03f00001bc3000080c20000a842000090420000b8c1000010420000c0c1"
    "000004c20000c8c1666696409a99794000009040000013c300001343ec51383e000023c3000023439a99993f000030c300003043"
    "9a99993e0000404252b81e3f713d0a3f5c8f423f000090c29a995940000050c10000804000002042cdcc4c3e000070420000a0c1"
    "000038c3000038430000984200c079440000a8c1000048423d0a573f666698426666464000000cc300000c433d0a374000008841"
    "000034c300003443c3f5283f0000e0407368913d000058425c8f423e00002043f4fdd43dcdcc5c41000000416f12833b0000ec42"
    "0000c843cdcc4c410ad7233c0000b44100004841"
)
