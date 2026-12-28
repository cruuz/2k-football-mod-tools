"""Optional USA Xbox at-line preview. Inputs are default.xbe and outer 346.

Reserve REQUEST before building a shared image. Apply after any scorebar lift,
with the separate legacy help legend off. No play selection or book edits.
The two SCNE 85 strips, palettes, materials and scene allocation stay in place.
"""
from __future__ import annotations

import struct
from functools import lru_cache

from . import nfl2k5_full_picture as full_picture
from . import nfl2k5_presentation_scenes as scenes
from . import nfl2k5_rdata_sites as sites
from . import nfl2k5_xbe_space as space
from .nfl2k5_cave_oracle import XbeImage
from nfl_txtr import parse_chunks     # behind the scenes module, which puts tools/ on the path

OWNER = "audible_look"
REQUEST = (OWNER, "code", 20480, 16)
REQUESTS = (REQUEST,)
SETUP = "bce3dea3caaaac418023aa54e8989e0111ed0f21331ea4bb23637ac85e3678f1"
SOURCE = "cecbeef980c54cbd561e65236b6fecef569254428b445129d0154faab7345348"
PATCHED = "8e9f26eb7cd15da6f97519b88114d30a35dd2702811f973058eb92019a78b1b2"


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _panel(resource):
    """Local +Y points up. The panes' roots stand at (9,386) and (411,163)."""
    data = bytearray(resource.decoded)
    for material in resource.scene["materials"]:
        if material["name"].startswith("team_color"):
            data[material["record_offset"]+112] |= 2                    # its picture is taken away, its alpha stays
        if not material["name"].startswith("toggle_flip"):
            struct.pack_into("<II", data, material["record_offset"] + 20, 0xffffffff, 0xffffffff)
    for side, shape in enumerate(resource.scene["shapes"]):
        pos, attr = [s["offset"] for s in shape["vertex_streams"]]
        # Right of the scorebar's left end below, left of the ESPN NFL mark above.
        left, bottom, height = (8, 0, 140) if not side else (-19, 38, 124)
        cx, cy = 102+left, bottom+height/2
        bar = height-23
        h = shape["record_offset"]
        struct.pack_into("<12f", data, h, cx, cy, 0, 1, 112, 112, 112, 0, cx, cy, 0, 1)
        struct.pack_into("<f", data, h+72, 136)
        us, vs, ub, vb = struct.unpack_from("<4f", data, h+48)

        def corner(i, x, y, z, color, uv=None):
            struct.pack_into("<3h", data, pos+6*i, *(round(v*32767/112) for v in (x-102, height/2-y, z)))
            # A single opaque white texel in the 346/28 trim atlas. A zero
            # encoded UV would sample the black edge of the old metal disc.
            u, v = uv or (.5, .64)
            struct.pack_into("<Ihh", data, attr+10*i, color, round((u-ub)*32767/us), round((v-vb)*32767/vs))

        def box(i, x, y, right, base, z, top, low, fade=False, logo=False):
            for j in range(4):
                color = top if j >= 2 else low
                if fade and not j % 2:
                    color &= 0xffffff
                corner(i+j, x if j % 2 else right, y if j >= 2 else base, z, color,
                       (0 if j % 2 else 1, 0 if j >= 2 else 1) if logo else None)

        # Keep strip winding. Collapse the disc, tiled logo, arrows and bump.
        for i in range(shape["vertex_count"]):
            corner(i, 0, 0, 0, 0)
        # The rounded rim is the program's. Split the backing at the footer: a
        # little reflected light shows through the club's tint, as on the call screen.
        box(0, 1.5, 1.5, 202.5, bar, -3, 0xff060608, 0xff060608)
        box(4, 1.5, bar, 202.5, height-1.5, -3, 0xffffc0cc, 0xff00102c)
        box(8, 1.5, 1.5, 202.5, 24, -2, 0xff222226, 0xff08080a)
        box(12, 1.5, 23.6, 202.5, 24.5, 1, 0xff696c70, 0xff696c70)
        box(16, 1.5, bar-.5, 202.5, bar, 1, 0xff708487, 0xff708487)
        box(24 if side else 28, 1.5, 24.5, 202.5, bar-.5, -1, 0xff1e2c28, 0xff0c1312)
        if not side:
            box(32, 1.5, 24.5, 202.5, 42, 0, 0xff1b2724, 0xff080c0b)
        # The club's colour runs out to black under the title, its mark stands on it.
        box(28 if side else 36, 1.5, 1.5, 150, 23.6, 0, 0xffffffff, 0xff909090, fade=True)
        box(46 if side else 40, 8, 3.5, 31, 21.5, 2, 0xffffffff, 0xffffffff, logo=True)
        foot = 40 if side else 48
        for j, x in enumerate((202.5, 102, 1.5)):
            corner(foot+2*j, x, height-1.5, 0, 0xec404040)
            corner(foot+2*j+1, x, bar, 0, 0xecffffff)
        # Text origin at the title. Viewport LR is the only child of UL.
        anchors = [(15, height-12), (36, 12.5)] + ([] if side else [(52, 35)])
        ul = (2, 42 if not side else 24.5)
        anchors.extend([ul, (202, bar-.5), (8, 13), (190, 13)])
        for j, (x, y) in enumerate(anchors, 1):
            joint = shape["transform_offset"] + 112*j
            dx, dy = x+left, bottom+height-y
            struct.pack_into("<ff", data, joint+64, dx, dy)
            if j == len(anchors)-2:
                dx, dy = x-ul[0], ul[1]-y
            struct.pack_into("<ff", data, joint+80, dx, dy)
    return bytes(data)


def _span(outer):
    chunk = parse_chunks(outer)[85]
    at = chunk.offset
    _require(chunk.stored_size == 3104, "unexpected audible span")
    return at, bytes(outer[at:at+3136])


@lru_cache(maxsize=4)
def _open(span):
    return scenes.open_resource(span, outer_index=346, chunk_index=85)


@lru_cache(maxsize=2)
def _rebuild(span):
    original = _open(span)
    _require(scenes.digest(original.decoded) == SOURCE, "foreign audible scene")
    data = _panel(original)
    cap = len(span)-32-len(original.opaque_tail)
    for bits in (span[40], 10, 11, 12):
        stream = scenes.compress_optimal(data, stream_tag=1, offset_bits=bits)
        if len(stream) <= cap:
            stream, _ = scenes.fill_stream(stream, data, cap, slack=0)
            body = stream.ljust(cap, b"\0") + original.opaque_tail
            scenes.check_vc_lz_native(body, len(span)-32, original.scratch, data)
            out = span[:32]+body
            _require(len(out) == len(span) and _open(out).decoded == data, "audible scene round trip")
            return out
    raise ValueError("audible scene exceeds its slot")


# Only copy verified instruction ranges from the user's executable. The draw
# loop still resolves ONE preview, with the original ownership and delay gates.
# Skip FF52D..FF610 (old heading). The private copy of the diagram gives the
# route hook a unique caller and leaves all play-call hooks available.
_NATIVE = (
    ("loop_start", 0xff360, 0xff52d, "5043ab0d7d753a75408349fcd843c73a12dc35628003544ec746d3aa376958b3",
     (0xff390, 0xff3b5, 0xff3ba, 0xff3c1, 0xff3f0, 0xff41d, 0xff44a, 0xff49d, 0xff528)),
    ("loop_end", 0xff610, 0xff651, "21bd9ed38bb9e784f07b03b0690741c4f01dc5c481c01302f20596096f4d51b0", (0xff645,)),
    ("pane", 0x145230, 0x1452b2, "3c937566da35b8f4edb7423ee793f37176c29c60acbb24cab076936ecc427cf7",
     (0x145259, 0x1452a8, 0x1452ad)),
    ("diagram", 0x144f00, 0x145202, "d84c78e1990525b7a72537c9c20650d8138e227d3a57cbe8b881bd28a5cfd91e",
     (0x144f07, 0x144f2a, 0x144f42, 0x1450a3, 0x1450c5, 0x1450cf, 0x1450e2, 0x1450f5,
      0x1450fa, 0x145102, 0x145112, 0x145131, 0x145146, 0x145152, 0x145179, 0x1451a3,
      0x1451b4, 0x1451c1, 0x1451e8, 0x1451f4)),
)


def _call(at, target):
    return b"\xe8" + struct.pack("<i", target-at-5)


# Round 4 (9499194e6) redirects exactly these calls in the diagram.
# Only restore a complete set of play-call redirects in our private buffer.
# The play-call owner verifies its actual entry points and code separately.
_DIAGRAM_CALLS = {
    0x1450a3: (0x2bb00, "lens"),
    0x1450fa: (0x9cfc0, "field"),
    0x1451a3: (0x182700, "art"),
    0x1451e8: (0x181010, "icons"),
}


def _restore_diagram(image, source, start):
    changed = []
    for site, (native, _) in _DIAGRAM_CALLS.items():
        i = site-start
        original = _call(site, native)
        if source[i:i+5] != original:
            _require(source[i] == 0xe8, "unexpected audible diagram opcode")
            changed.append(site+5+struct.unpack_from("<i", source, i+1)[0])
            source[i:i+5] = original
    if changed:
        owner = next((r for r in space.layout(image.data)["allocations"]
                      if r["owner"] == "playcall_look" and r["kind"] == "code"), None)
        _require(owner and len(changed) == len(_DIAGRAM_CALLS) and
                 all(owner["va"] <= dst < owner["va"]+owner["size"] for dst in changed),
                 "unexpected audible diagram redirects")


def code_for(image, base):
    data = bytearray(b"\xcc"*REQUEST[2])
    for offset, fragment in FRAGMENTS:
        data[offset:offset+len(fragment)] = fragment
    for offsets, delta in ((ABSOLUTE, base), (EXTERNAL, -base)):
        for at in offsets:
            word, = struct.unpack_from("<I", data, at)
            struct.pack_into("<I", data, at, (word+delta) & 0xffffffff)

    targets = {0xff49d: "plate", 0xff528: "pane"}
    targets.update({site: name for site, (_, name) in _DIAGRAM_CALLS.items()})
    for label, start, end, pin, calls in _NATIVE:
        source = bytearray(image.read(start, end-start))
        if label == "diagram":
            _restore_diagram(image, source, start)
        # The picture over the whole screen has its own way into the diagram's window. The copy keeps it.
        window = full_picture.DIAGRAM_VA-start, full_picture.RETAIL_DIAGRAM, full_picture.DIAGRAM
        wide = label == "diagram" and source[window[0]:window[0]+len(window[2])] == window[2]
        if wide:
            source[window[0]:window[0]+len(window[1])] = window[1]
        _require(scenes.digest(source) == pin, f"unexpected audible {label} instructions")
        off = LABELS[label]
        for site in calls:
            i = site-start
            target = site+5+struct.unpack_from("<i", source, i+1)[0]
            if site in targets:
                target = base+LABELS[targets[site]]
            source[i:i+5] = _call(base+off+i, target)
        if wide:
            source[window[0]:window[0]+len(window[2])] = window[2]
        data[off:off+len(source)] = source

    # Four forward branches cross the removed heading, as does the loop back.
    for site in (0xff3a8, 0xff3dd, 0xff3f7, 0xff428, 0xff638):
        i = site-(0xff360 if site < 0xff610 else 0xff610-LABELS["loop_end"])
        at = i + (1 if site == 0xff428 else 2)
        displacement, = struct.unpack_from("<i", data, at)
        skip = 0xff610-0xff52d
        struct.pack_into("<i", data, at, displacement + (skip if site == 0xff638 else -skip))
    _require(len(data) == REQUEST[2], "audible owner overflow")
    return bytes(data)


def _allocation(payload):
    if space.status(payload) == "applied":
        for row in space.layout(payload)["allocations"]:
            if row["owner"] == OWNER and row["kind"] == "code":
                _require(row["size"] == REQUEST[2], "wrong audible allocation")
                return row
    return None


def _sites(payload, base):
    hooks = [(0x646c4, 0xff360, "loop_start")]
    if XbeImage(payload).read(0x648c5, 5) not in (_call(0x648c5, 0xff130), _call(0x648c5, base+LABELS["init"])):
        from . import nfl2k5_audible_legend as legend
        options = legend.read_settings(payload)
        _require(options["audible_panel_lift"] and not options["audible_legend"], "unknown audible lift")
    else:
        hooks.append((0x648c5, 0xff130, "init"))
    return [(name, va, _call(va, old), _call(va, base+LABELS[name])) for va, old, name in hooks]


def places(payload):
    """Where the installed panel is called from, 5 bytes each."""
    return [va for _name, va, _old, _new in _sites(payload, _allocation(payload)["va"])]


def status(payload, gamedata):
    """Return retail, applied or foreign, including mismatched XBE/scene pairs."""
    try:
        row = _allocation(payload)
        image = XbeImage(payload)
        if scenes.digest(image.read(0xff130, 0x208)) != SETUP:
            return "foreign"
        if image.read(0xff60b, 5) != _call(0xff60b, 0xf1c70):
            return "foreign"
        base = row["va"] if row else 0
        want = code_for(image, base)
        state = sites.status(payload, _sites(payload, base))
        digest = scenes.digest(_open(_span(gamedata)[1]).decoded)
        actual = image.read(base, row["size"]) if row else b""
        if state == "retail" and digest == SOURCE and actual == b"\xcc"*len(actual):
            return "retail"
        if state == "applied" and row and actual == want and digest == PATCHED:
            return "applied"
    except (ValueError, IndexError, KeyError, struct.error):
        pass
    return "foreign"


def verify(payload, gamedata):
    _require(status(payload, gamedata) == "applied", "incomplete or foreign audible patch")
    return True


def apply(payload, gamedata, *, enabled=False):
    """Return (XBE, outer346) without I/O. Off passes both objects through."""
    if not enabled:
        return payload, gamedata
    state = status(payload, gamedata)
    if state == "applied":
        return payload, gamedata
    _require(state == "retail", "foreign audible resources or old button legend enabled")
    if space.status(payload) == "retail":
        payload, _ = space.apply(payload, [REQUEST])
    elif space.is_scaleout(payload) and not _allocation(payload):
        payload, _ = space.extend_scaleout(payload, [REQUEST])
    row = _allocation(payload)
    _require(row, f"include {REQUEST!r} in the XBE space plan")
    base = row["va"]
    hooks = _sites(payload, base)
    payload, _ = space.install_code(payload, OWNER, code_for(XbeImage(payload), base))
    payload, _ = sites.apply(payload, hooks, OWNER)
    at, span = _span(gamedata)
    result = payload, gamedata[:at]+_rebuild(span)+gamedata[at+len(span):]
    verify(*result)
    return result


# Generated by tools/audible_look/build.py
LABELS = {'loop_start': 0, 'loop_end': 461, 'pane': 526, 'card': 976, 'diagram': 1595, 'init': 2365, 'plate': 2397, 'field': 2682, 'label': 2419, 'art': 3659, 'icons': 3837, 'lens': 4071, 'lift': 905, 'picture_begin': 3638}
ABSOLUTE = (1039, 1047, 1056, 1064, 1124, 1136, 1168, 1207, 1215, 1225, 1290, 1336, 1470, 1494, 1503,
    1509, 1516, 1546, 1563, 1583, 2774, 2814, 2829, 2847, 2916, 2943, 2965, 2973, 2983, 3468, 3488, 3512,
    3536, 3560, 3572, 3576, 3580, 3608, 3892, 4116, 4211, 4664, 4672, 4680, 4686, 4851, 4920, 4926, 4934,
    4995, 5009, 5121, 5198, 5229, 5337, 5370, 5378, 5445, 5553, 5607, 5665, 5699, 5973, 6003, 6054, 6082,
    6252, 6393, 6404, 6504, 6772, 6780, 6786, 6794, 6814, 6822, 6828, 6838, 6852, 6884, 6890, 6899, 6905,
    6983, 7001, 7020, 7059, 7077, 7085, 7129, 7168, 7306, 7916, 7930, 7977, 8204, 8326, 8345, 8363, 8384,
    8393, 8408, 8417, 8438, 8474, 8493, 8533, 8605, 8630, 8663, 8673, 8694, 8712, 8821, 8847, 8872, 8912,
    8929, 9003, 9086, 9101, 9163, 9244, 9442, 9463, 9484, 9498, 9574, 9775, 9849, 10025, 10091, 10450,
    10456, 10470, 10505, 10997, 11016, 11033, 11045, 11204, 11268, 11391, 11401, 11408, 11499, 11542,
    11605, 11619, 11633, 11745, 11759, 12274, 12305, 12353, 12371, 12432, 12448, 12508, 12551, 12578,
    12584, 12697, 12705, 12719, 12742, 12772, 12786, 12808, 12814, 12831, 12844, 12881, 12898, 12941,
    12955, 12973, 13051, 13069, 13083, 13123, 13185, 13209, 13225, 13242, 13248, 13283, 13325, 13386,
    13392, 13406, 13449, 13466, 13482, 13508, 13525, 13566, 13604, 13618, 13624, 13638, 13664, 13728,
    13777, 13836, 13844, 13869, 13926, 13938, 13954, 13983, 14001, 14021, 14039, 14102, 14173, 14205,
    14219, 14240, 14518, 14534, 14584, 14623, 14639, 14700, 14724, 14896, 14913, 14943, 14949, 14963,
    14981, 14987, 15016, 15031, 15041, 15047, 15132, 15150, 15159, 15239, 15244, 15256, 15268, 15273,
    15330, 15443, 15457, 15577, 15589, 15605, 15621, 15657, 15670, 15684, 15716, 15729, 15756, 15778,
    15791, 15941, 16006, 16071, 16082, 16138, 16150, 16305, 16362, 16405, 16520, 16526, 16565, 16648,
    16714, 16952, 16974, 16983, 17007, 17065, 17075, 17086, 17096)
EXTERNAL = (742, 804, 1011, 1269, 1369, 1420, 1434, 1482, 2366, 2409, 2476, 2483, 2491, 2500, 2525, 2674,
    2697, 2750, 2953, 3047, 3059, 3071, 3084, 3097, 3633, 3721, 3788, 3833, 3864, 3988, 4009, 4019, 4066,
    4195)
FRAGMENTS = (
    (656, bytes.fromhex(
        "8b46348b4e208b501889511831d289513089503031c981fe8c31ba000f95c18d9800020000e3068d98000100008b048d8002e600"
        "85c074038b401c83ec4489e1c741100200000089411485c00f95c289514031d253e8360c1c0083c4448b0e6affe8930000008b79"
        "148d87f000000031d281fe8c31ba00750589c283c0400f10000f294424300f1040400f2944246089542440e8381502008b3e8b7f"
        "148d4424308d5c24608d4c24748b542440ff76248d76285683ee28ff760852ff7528ff7524ff7520ff751cff751851ff7514ff75"
        "0cff7508ff7424508d4f705153508d87b0000000e8570000008b0e6a01e8070000005f5e5bc9c22c0081fe8c31ba00753c813dd0"
        "f51400e80d0000753050528b41140fb615f17fbd000faf54240cf30f2ac2ba08000000f30f104834f30f58c8f30f11483483c040"
        "4a75ec5a58c204005589e583e4f081ec240400005356578b5d0889c7a1ec02e6000f2840100f29442420e8193f1400d95c241ce8"
        "360a000031c0837d3c000f94c0d94704d80485500c0000d907d8054c0c0000d94704d825480c0000d907d825440c000083ec10d9"
        "1c24d95c2404d95c2408d95c240ce83d3b000083c4108b452031db85c074458b4004a900100000753b89c281e2c00100007513bb"
        "840d0000a9002000007425bb980d0000eb1e83fa407519ff7518ff7520e81a18000083c40885c074078b1c85f00d0000895c2418"
        "85db7458ff33ff730483ec08f30f1007f30f104f04837d3c007412f30f580d5c0c0000f30f5c05580c0000eb0df30f5805600c00"
        "00f30f5c4304f30f110424f30f114c24048b0424894424708b44240489442474e86f3b000083c410e807c50200bac0cbe600837e"
        "f4007405bad0cbe600b8640c0000e86004000031dbb9665f5cff3a5ef17505b900edffff6800006040680000b840680000a041d9"
        "4704d825400c000050d91c246bc30783c058837ef400740383c01b50db0424d807d91c24e883b60600433a5ef272b28b5c241885"
        "db7411578d7c24648b43088d530ce8f80300005f837d3c0074738b752085f6746c89f1e850881a008b551c50ff753089f1e86236"
        "16008b4d248b14818b4220c1e80383e07f8944245c8b4a14894c24588d54245852ba000e00008d8c2404010000e8329e04008d94"
        "2400010000b8a40c000085db7412b8c40c000081fb840d00007405b8e40c0000e87e0300000f10078d7c24500f2907837d3c0075"
        "0cd94704d825200c0000d95f048b452085c0740c8b10b8840c0000e84f0300008b45388b14858424aa00b8040d0000e83b030000"
        "8b5d08"
    )),
    (2365, bytes.fromhex(
        "e8eee70f008b0d8c31ba008b15d831ba00c7415400003a43c7425400003a43c351e8ed1200005985c0750ae843ac06000d000000"
        "ffc36089e583e4f081ec0003000089c389fe8dbc2400010000b9ff000000668b026685c0740766ab83c202e2f131c066ab8dbc24"
        "0001000089f9e87005030089e1e8695f04008b4b10e891ee0e0089c289e1e8e85f04008b4308894424208b430c8944246489e189"
        "fa6a00e8af120f00d99c24c0000000f30f108424c0000000f30f100bf30f105314f30f59d1f30f10d8f30f59da0f2f5b047609f3"
        "0f105304f30f5ed08d842480000000894424600f57c00f29000f2940100f2940200f294030f30f1110f30f114814c74028000080"
        "3fc7403c0000803ff30f1006f30f584318f30f114030f30f104604f30f58431cf30f114034c740380000804189e189fae8fa110f"
        "0089ec61c36089e583e4f081eca000000089e1e813fc0200834c247002c744247402030303816424780680ffff814c2478068000"
        "0081642460ffffeff089e06a00506a0831c931d2e8dec702008dbc2480000000bee8fffffff30f2ac6f30f5905240c0000f30f58"
        "05f8fbbd00f30f11470889f099b905000000f7f9b9a2a6965085d2750ff30f101d280c0000e89c000000eb1ff30f1015380c0000"
        "e87b000000b9a2a69650f30f10153c0c0000e8690000004683fe187ea08b4d088b4920e3118b490481e18001000081f980010000"
        "7426a1ec02e6008b48044983f90377188b5028895708b900edffebf30f101d2c0c0000e8360000008b15f8fbbd00895708b9ff8c"
        "3aebf30f101d2c0c0000e81b000000e873be020089ec61c3f30f100d300c0000f30f101d280c0000eb0bf30f100d340c00000f57"
        "d2f30f5815f0fbbd00f30f104708f30f5cc3f30f11470cf30f58c3f30f58c3f30f114710f30f5cd1f30f1117f30f58d1f30f58d1"
        "f30f115704e8f5bf0200ff770c6a00ff37e859bf0200ff77106a00ff37e84dbf0200ff77106a00ff7704e840bf0200ff770c6a00"
        "ff7704e833bf0200c366900000804148e1b6420000b040000010410000d84100401c45000096c3000096430000e03f0000004200"
        "000841000024430000f7420000d7420000e0416666a64100002143cdcc2c3f0000e242fcfcfcff010000000700000014ae473f00"
        "0000009a9937c1713d0a3f00002743fcfcfcff010000000700000014ae473f0000e0c00000d442713dca3e00003b43dad3ceff01"
        "0000000700000014ae473f0000e0c19a996141713dca3e00001643dad3ceff010000000700000014ae473f0000a0409a99614171"
        "3dca3e00001043dad3ceff010000000700000014ae473f000030419a9961415c8f423f0000c841ffffffff030000000000000000"
        "00803f0000a8c1b81ed4426666a63e0000f041100e0eff010000000700000014ae473f00009040cdccb0c06666a63e00000842fc"
        "fcfcff010000000700000014ae473f00009040cdccb0c0cdcc4c3e00000041fcfcfcff030000000700000014ae473f000000009a"
        "9959c0fcfcfcff0000e041240d0000520055004e00000000edffff00000842240d00005000410053005300000090903840ffff00"
        "000842440d000042004c00490054005a000000ff9640ff00000842440d00005a004f004e00450000009090fcfcfcff0000f84124"
        "0d00004d0041004e000000c80d0000e00d0000b00d00002500730020002300250064000000578b7c24088b54240cb8640d0000e8"
        "52fbffff5fc368cdcccc3dff74240cff74240ce81bbd0200c36089e583e4f081ec80000000e86601000089ec61c3837c2404000f"
        "84a20000008b44240885c00f8496000000f74004801100000f858900000085d20f84810000006089e583e4f081ec80000000b9e0"
        "72bd00e8f39d0200e81b0100008b5d0831c0837d30000f94c08b04858002e60085c074038b401cff732450ff7530ff7528ff7524"
        "ff7514e84f2f000083c4186a00e812000000e830bb02006a01e80600000089ec61c22000ff742404ff7324ff7530ff7524ff7514"
        "e8fe31000083c414c20400e9031818008b44240485c07412f74004801100007509837d18007403c21800e9f40018000f57c00f12"
        "44240431c9390d14fcbd000f95c1f30f100c8d9c0f00000f14c90f59c1f30f100df8fbbd00f30f590d4471bd00f30f1015f0fbbd"
        "00f30f59152071bd000f14d10f120d5071bd000f58ca0f58c10f120d8072bd000f12159072bd000f2fd176060f5fc10f5dc268cd"
        "cccc3d83ec080f130424e8b8bb0200c38d7600cdcccc3ef628dc3e8b4c2404e933bc02008d4c240451e8e9f602005883487002c7"
        "4074020303038160780680ffff81487806800000816060ffffeff06a00506a0831c931d2e8bac20200c38b452085c07474f74004"
        "801100007570c7812002000000000000f30f1044242cf30f5941640f57c9f30f5cc8b888100000837d2c00750383c00cf30f1000"
        "f30f1181400200000f57d2f30f5cd0f30f119130020000f30f104004f30f1181340200000f57d2f30f5cd0f30f119144020000f3"
        "0f5c4808f30f114974e999aa0200f30f108170020000f30f590584100000f30f118170020000ebe18d76005555553f0080844400"
        "40264400001dc30080844400802c440000f2432800881fad15c100a100a1ebc1e1ad008872db590343005be35be336d946c972db"
        "476118551440384d384d36274a314761b961b631ca27c84dc84dec40e855b9618edbbac9cad9a5e3a5e3bd00a7038edb1488c098"
        "98689878c09898c0884088689888c078c0784088408840784068689868986868684078c078247800722561474761780047612572"
        "007878000078db72b9617800b9619f478e2578008e2588008edb78008edb9fb9b99f7800b99fdb8e008878000088258e479f7800"
        "479f61b972db669066906690669066906690905589e550d905f8fbbd00d80d4471bd00d905f0fbbd00d80d2071bd00d8055071bd"
        "00d95dfc8b45fcd8055471bd00d95dfc8b55fcc9c3669066906690669066905589e557565383ec088945f08955ec89cea110fcbd"
        "0083e001740c8b45f08b4004c1e81483e00131d26bca0e85c074198b7df08a4c0f1b88cbc0eb0489d780f9af77030fb6fb6bcf0e"
        "8b7df001f90fbf7922893c960fbf491c89c3f7db19ff83cf010fafcf8b5dec890c934283fa0b75b85a595b5e5f5dc36690669066"
        "9066905589e5d94508d90570460000d8c9d80574460000d9c9d80d78460000d9057c460000d9c9dbf1dbd1ddd9d9c9dbf1dbd1dd"
        "d95dc36690669066906690669066905589e551ff3510fcbd0091b8003c1600ffd0c9c36690669066906690669066905589e55756"
        "5389d783e00f83e80172168d14c78a1a8d73f589f180f903760980fb1075e7eb0231d2925b5e5f5dc366905589e5518945fcd945"
        "fc8955fcd945fcd9c9d8c8d9c9d8c8dec1d9fac9c366905589e557565383ec0c9689d7894dec31dbd905f8460000d95df039fb74"
        "58d904fed824ded95de88b45e8d944fe04d864de04d95de88b55e8e8a3ffffffd84d08837dec0074108b45ec8b049885c07414f6"
        "405301740ed80dfc460000d82500470000eb06d82504470000d945f0dbf1dbd1ddd9d95df04383fb0b759ed945f083c40c5b5e5f"
        "5dc36690669066906690905589e583ec088945fc8955f8e83fffffffd90508470000d9c9dbf1dac1ddd9d9050c470000d9c9dbf1"
        "dbd1ddd9d9e8def1d945fcd8c9d95dfc8b45fcd84df8d95dfc8b55fcc9c36690669066906690905589e557565383ec449389d78b"
        "45088945d08b450c8945ccd94308d955c88b028945d88b42048945d46b4518058945b8d95dec8365dc00db45dcd94510d8e1d80d"
        "10470000d94514d9c9dbf1dbd1ddd9d955f0d945ecdff1ddd80f8378010000d945ccd8c9d9c9d84dd0d82fd95dc4d86f04d95dc0"
        "c745bc06000000eb02ddd8ff4dbc0f843d010000d945f0d80d14470000d945ccd8c9d9c9d84dd0d86dc4d95db4d86dc0d95db0d9"
        "45f0d80d18470000d95de4d945f0d95de831f68b0383c00a39f00f8ca100000083fe0a7f0c8b43108b14f08b44f004eb088b54f3"
        "bc8b44f3c08945e0d945e0d86db08955e0d945e0d86db4d955e0d9c98b45e0d955e08b55e083fe0a7f09d984b31c010000eb07d9"
        "84b3c4000000d80584460000d955e0d9cad9e1dff27738d9e1dff1ddd87734e8cbfdffffd945e0d82d1c470000dec1d80d204700"
        "00d945e8dbf1dbd1ddd9d95de8d945e8d945e4dff1ddd8770ceb04ddd8ddd846e952ffffffd945f0d945e8dff172228b45c48945"
        "d88b45c08945d4d94514d80d24470000d9c9dbf1ddd9722dd95deceb44ddd8d945e4d945e8dbf1ddd9d945e4dbc1ddd9d955f0d9"
        "45ecdbf1ddd90f82c5feffffd95df0eb02ddd8d945f0d95dec8345dc058b4db8394ddc0f8561feffffeb02ddd8d945ecd945c8df"
        "f173528b45d889078b45d4894704d90514470000d8c9d945ccd8c9d9c9d84dd08b03d86dd8d95df0d86dd4d95de88d50028b4df0"
        "894cd3048b4de8894cd3088d50018913d90528470000dec9d99c83f0000000eb09ddd8c745ec00000000d945ec83c4445b5e5f5d"
        "c36690669066905589e557565383ec248945d48955d0d9052c470000d84d10d9450cd8c9d9c9d84d08d95de8d955dcd9e0d95dd8"
        "6b75141881c69043000031ff31db31c06a0a5a83f80374078d148500000000df0416d945dcd8c9d9c9d84de8d845d4d95de4d845"
        "d0d95de08b4de4894dec8b4de0894df08d50ff83fa01774231c983fb040f9dc18d4c09ff0fbf5486fe0fafd18955e4db45e4d945"
        "e8d8c9d9c9d84dd8d845ecd95de4d845f0d95de08b4de4894dec8b55e08955f085ff7518eb0485ff7507b8100b09ffeb1e85c075"
        "148b45188b00eb1383f80275088b45188b4008eb068b45188b400450e8aaf8ffffff75f0ff75ece817f8ffff4383c40c83fb0874"
        "1589d883fb030f8e34ffffff6a075829d8e92affffff83c60c85ff75086a015fe917ffffff8d65f45b5e5f5dc366906690669055"
        "89e5565383ec149331f639330f8e92000000d90530470000d88cb3f0000000d955ec8b44f36c8b54f3708945f08955f4d80d1447"
        "0000d945f4d8c9d9c9d84df0d844f314d95de8d844f318d95de48b84b3c4000000837b0400740e81780400eaffff7405b8104400"
        "00506a01ff75ecff75f4ff75f08b45e88b55e4e84ffeffff68104400006a00ff75ecff75f4ff75f08b45e88b55e4e834feffff46"
        "83c428e966ffffff8d65f85b5e5dc3669066905589e557565383ec388945c08955bc894dd49125ffffff000d0000006031db50e8"
        "8ff7ffff8365e00031c931f631ff588365e800c745ec00000000c745f00000803f83fb0119c083e0f083c0203945e80f8fe30000"
        "00d945f0d84d08d945ecd84d0cd945c0d8c2d945bcd8c2d9cad9e085db7420ddd8dddad9c9d90534470000d94508d8c1d84df0d9"
        "c9d8450cd84decd9caeb06d9cad9cbd9c9d95dc8d9cad95dc4d9c9d845c0d95dd0d845bcd95dcc837de80074428b45e08975d889"
        "7ddc8b7dd0897de08b7dcc897de48b75c88b7dc45150e854f6ffffff75dcff75d8e849f6ffffff75e4ff75e0e83ef6ffff5756e8"
        "37f6ffff83c4208b45c88945e08b4dc48b75d08b7dccd90538470000d945f0d8c9d9053c470000d945ecd8c9d9cbd84decd9c9d8"
        "4df0dec1d95decff45e8dee1d95df0e909ffffff85db750b6a015b8b45d4e9d7feffff8d65f45b5e5f5dc35589e5565383ec1489"
        "45ec8955e889ceff750ce84cf6ffff8d5e010fbe365985f67441d94508d80d40470000660fbe03d9c0668945e6de4de6d845ecd9"
        "5df0660fbe4301668945e6de4de6d845e8d95df4ff75f4ff75f0e887f4ffff4e83c302585aebbb8d65f85b5e5dc3669066909055"
        "89e557565383ec6c8b7d088d4dc88d559c8b4510e8e6f7ffffc745880c00000031f6ff4d880f845e02000031c06aff598b54859c"
        "0fafd281fae10000007f058364859c000fa3c6723285c9782c8b5c859c8b548d9c895d98db4598d9e1895598db4598d9e1dff1dd"
        "d8770e09da750c8b548dc8395485c87e0289c14083f80b75af8b448d9c9983ca018b5d0c8a5c0b0583e31f83eb0883fb030f9645"
        "8f0fafc2894598db4598d955988b448dc8894590f7d8894594db4594d95594837d14007460d90550470000d8cad80554470000d9"
        "0558470000decbd9055c470000d9cbdbf3dbd3dddbdbf2dbd2dddad90560470000d8c9d80564470000d90578460000decad9c9d8"
        "0568470000d9c9dbf1dbd1ddd9d9056c470000d9c9dbf1dbd1ddd9eb35ddd8ddd8ff7598e852f7ffff58d94594d80d70470000d8"
        "2d74470000d94594d80d70460000d82d78470000d9c9dbf1dbd1ddd9d9e031c0895594db45940fa3c60f83f8000000d9eed94598"
        "dff17549ddd8837d14000f84e3000000837c859c000f85d80000008b5d903b5c85c80f8dcb000000d9057c470000d844c704d9ca"
        "dbf2dac2dddad905e8460000d9cadbf2dbd2dddae9a6000000d90548470000837d1400743bddd88b5d0c8a5c030583e31f83eb08"
        "83fb030f96c3807d8f00740ed9054447000084db7516ddd8eb0c84db7508d90584460000eb06d9054c470000d944c704d8ecd8c8"
        "d9c9d8c8dee18b5c859c0fafda895d94db4594d94598dff1ddd87612ddd9d905b0460000d9c9dbf1dac1ddd9eb06dbf1ddd97621"
        "d9fad904c7d8cadee9d9cbdbf3dac3dddbd90580470000d9cbdbf3dbd3dddbeb02ddd84083f80b0f85f5feffffddd8d9c98d04cf"
        "895598da4d98d9e0d918d958046a0158d3e009c6e999fdffff8d65f45b5e5f5dc3669066906690669066906690669031c085c974"
        "3b8b890c01000085c974310fb71183ea3083fa0977265589e5530fb749028d59d083fb0977136bd20a8d5411d083fa257f078b04"
        "95d04500005b5dc3c366906690669066906690669066905589e557565383ec08837d08000f8484000000837d0c00747e8b45088b"
        "40048945f025c011000031db83f840757031ff31f68365f0008b45088b54f80c8b44f808e8aaf5ffff85c074248a003c0d750346"
        "eb1b3c0e7505ff45f0eb128b450c8a4438058845ef83e01f3c0e83dbff4783ff0b75c285db7523837df0037e0a3975f07e0a6a02"
        "5beb1683fe037e1131db3975f00f9cc3eb0731dbeb036a035b935a595b5e5f5dc3669066906690669066905589e55383ec308b45"
        "088945f08b450c8945ec8b45108945e88b45148945e48b45188945e08b451c8945dc8b45208945d88b45248945d4d94528d95df8"
        "d9452cd95df48b5d34ff7530e806f2ffffd945f8d84ddcd945f8d84de0d845f0d95dd0d845ecd95dcc8b45d08b55cc5250e859f1"
        "ffffd945f8d84dd4d945f8d84dd8d845e8d95df8d845e4d95dd08b45f88b55d05250e834f1ffff53e8b6f1ffffd945d4d84df4d9"
        "45d8d84df4d845e8d95df8d845e4d95de88b45f88b55e85250e809f1ffffd945dcd84df4d945f4d84de0d845f0d95df8d845ecd9"
        "5df483c4208b45f88945088b45f489450c8b5dfcc9e9d9f0ffff669066906690669066906690905589e5575683ec088945f08955"
        "f48b75108b7d1468100b09b068a89f96ff689a9919406a0057565756ff750cff75085250e8cafeffff83c43068100b09b068a89f"
        "96ff689a9919c06a0057565756ff75f4ff75f0ff750cff7508e8a1feffff83c4308d65f85e5f5dc3669066906690905589e55756"
        "538b75208b7d2431dbf6c301d9e8d9e8d9e0dac9ddd983fb017f406800d6ff006800c6ff4ad90594470000d8c95252d95c2404d8"
        "0d8c470000d91c245756ff751cff7518ff7514ff7510ff750cff7508e836feffff4383c430ebae6800b9ffff6ae2d80d98470000"
        "50d91c246a005756ff751cff7518ff7514ff7510ff750cff7508e804feffff83c43083fb0374086a035be972ffffff8d65f45b5e"
        "5f5dc366906690669066906690669083f9010f8e860e00005589e557565383ec7c9789d689cb6a12588a4d08d3e883e001894580"
        "c74708000020418b44def88b54defc8945d48955d88b45d48945dc8b45d48b55d88945e48955e8d945dcd864def0d95dccd945e8"
        "d864def4d95dc08b45cc8b55c0e895f3ffff8945dc8955e0837d80000f85a8000000837d08020f8583000000837f04000f85f80d"
        "0000d945e0d9e0d955d08b45d0d905d8470000d945dcd8c9d95dd0dec9d95dcc918b5ddc8b068b56045351ff75d8ff75d4e81dfe"
        "ffffd945ccd845e4d95dd4d945d0d845e8d95dc88b4dd48b5dc8d945ccd86de4d95dd48b45d4d945d0d86de8d95dd48b55d4ff75"
        "e0ff75dc5351e8e0fdffff83c420e97f0d0000837d0800743c837d0805744ed905a4470000d95dc88365c400eb16837d0801d905"
        "8c470000744bd95dc8c745c401000000d90548470000d95dd0837d08037527eb438365c400d905a8470000d95dc8d905ac470000"
        "d95dd0eb2b8365c400d905b8470000d95dc8d905b4470000d95dd0eb13c745c401000000d95dc8d905b0470000d95dd08b45cc8b"
        "55c0e8b8f1ffffd95dd4837d08010f8f75010000d945d4d905dc470000dff1ddd80f861a02000083fb02d905b4470000753531c0"
        "8d1400035710d906d902dff1ddd8751bd94604d94204dff1ddd8750fddd8d905e0470000d884071c01000083c00483f82c75cdd9"
        "45d4d9c9dbf1ddd90f86c90100008b44def08945cc8b44def48945c0d945e0d8c9d945dcd8cad945c0d8c2d945ccd8c2d9e1d905"
        "bc470000d9c9dff17625d9eed945dcdbf1ddd9770addd9d905c0470000eb02d9c9d865ccdef1dbf4dbd4d95dd4eb09ddd8d9cbd9"
        "55d4d9cbd905c8470000dff17710d905c4470000d9c9dff1ddd87630eb02ddd8d945e0d905c4470000d9eed9cadbf2ddda7708dd"
        "d8d905c8470000d865c0def1d945d4dbf1dbd1ddd9d95dd4d945d4d84de0d845c0d945d4d84ddcd845ccd955ccd9c98b55ccd955"
        "cc8b45cc8955e48945e883fb027421d9c9dee2d9c9d95dd4dee1d95dcc8b45d48944def08b45cc8944def4d95dd4eb0addd8ddd8"
        "ddd8ddd8ddd8d905e4470000d945d0dbf1dbd1ddd9d95dd0e9b8000000d945d4d905a0470000dff1ddd80f86a500000083fb020f"
        "85a1000000d9057c47000031c0d9c08d1400035710d906d902dff1ddd8752fd94604d94204dff1ddd87523ddd9d90594470000d8"
        "84071c010000dbf1dac1d905e8470000d9c9dbf1dbd1ddd9d9c983c00483f82c75b9ddd8d945d4d9c9dbf1ddd90f8697000000d9"
        "45e0d8c9d945dcd8cad806d95dd4d84604d95dcc8b45d48945e48b45cc8945e8d90594470000d945d0dbf1dbd1ddd9d95dd0d95d"
        "d4eb61ddd883fb02745ad944def0d864dee8d95dcc8b45ccd944def4d864deecd95dcc8b55cce808f0ffff8945cc8955c0d945cc"
        "d84ddcd945c0d84de0dec1d905ec470000dff1ddd87619d945d4d80df0470000d945d0dbf1dbd1ddd9d95dd0eb02ddd86a09ff75"
        "d0ff75d4ff75e0ff75dc8d55e489f8e807f0ffffd955cc83c414837d08010f8fc4020000d905d0460000d9c1d9c9dff2ddd90f86"
        "87030000d9eed9c931c0dff10f97c08b0f29c1894dc0918b54c7188b44c714894584895588d95d90c7458c0000803f8b45e48985"
        "7cffffff8b45e8898578ffffffd905cc470000d95d9c83fb02742fd944def0d864dee8d95dbc8b45bcd944def4d864deecd95dbc"
        "8b55bce877eeffffd95d9ce81fefffff89459089558cc745ac0000b041d945acd95f088365bc008b45bc6a065999f7f98d4801d1"
        "f983e00183f80119c083e0ea83c00b0fafc8894db4db45b4d9458cd8c9d95598d94590d8cad955948d14d28955b4db45b4d955b4"
        "d945e0d8c9d945dcdecad88578ffffffd9c9d8857cffffffd9c9dec3dec1d955a4d9c98b55a4d955a4d9ca8b45a48955ec8945f0"
        "d8459cd90504470000dff1ddd80f8718010000d945ecd9e1d905f4470000d9c9dff1ddd80f8707010000d945f0d905c8470000df"
        "f10f87fc000000d9056c470000d9c9dff1ddd80f87f20000008b45c089078b45dc8b55e08945a48955a883fb02751ed826d95da4"
        "8b45a4d86604d95da48b55a4e81aeeffff8945a48955a8eb04ddd8ddd86a01d905e4470000d945d0dbf1dbd1ddd95050d95c2404"
        "d945b4d845d4d91c24ff75a8ff75a48d55ec89f8e82eeeffff83c414d945ccd9c9dbf1ddd976488b45ec8b55f08945e48955e88b"
        "45a48b55a88945dc8955e083fb020f84c7000000d94594d844def0d95dd0d94598d844def4d95dcc8b45d08944def08b45cc8944"
        "def4e9a0000000ddd8d9eed945ccdff1ddd80f95c283fb020f94c084c27420837dbc057427eb18ddd8ddd8eb12ddd8ddd8eb0cdd"
        "d8ddd8ddd8eb04ddd8ddd8ff45bc837dbc420f853bfeffffd905d4470000d945acdff17408d95dace91cfeffffddd88b45c08907"
        "d9eed945ccdff1ddd8750a83fb02755de95f0600008b4dc08b45848b55888944cf148954cf1889c8408907d945ccd80d28470000"
        "91d99c87f0000000d945ccd95dcceb02ddd8d9eed945ccdff1ddd80f85c800000083fb020f84160600008b450883e80383f8010f"
        "860a0600004be9d9f8ffff84c00f84940000008b45d083f8037e086a03588b4dd029c88d04c08945c0db45c0d945d4d8c1d95dc0"
        "8b450883e80383f8010f87df050000c745bc00000000c745b40000803fd945b4d8c9d9c9d84dbcd845e4d95dbcd845e8d95db48b"
        "45bc8945ec8b45b48945f0d945c0d905f8470000dff1ddd80f86ad050000eb06ddd8eb02ddd8ff45d0d945ccd9eedff1ddd80f94"
        "c0837dd0090f8564ffffff837d08040f8eaa050000eb02ddd8d945ccd80dfc470000d945e0d8c9d9c9d84ddcd86de4d95dd4d86d"
        "e8d95dd08d83ffffff1f8b4dd4890cc68b4dd0894cc6046bc35083c00c89c181e100f0ffff89e229ca39d4741081ec0010000083"
        "8c24fc0f000000ebec25ff0f000029c485c07405834c04fc008d44240f83e0f08945bc6bc3288b4dbc01c88945c08b068b560489"
        "01895104d94608d826d95dd48b45d4d9460cd86604d95dd48b55d4e867ebffff919235000000808b55c0890292894804c745d401"
        "000000c745d0010000008b45d48b44c6f88945b48b45d48b44c6fc8945ac8b45d48b04c689458c8b45d48b44c604894584d945b4"
        "d86d8cd95d98d945acd86d84d95d808b45988b5580e805ebffff8945948955908365a40083659c00ff45d4c745b4000000008b45"
        "d439c37e6fd9458cd82cc6d95db4d94584d86cc604d95dac8b45b48b55ace8c8eaffff8945a489559c8b45b48b55ace807eaffff"
        "d95db48b45988b5580e8f9e9ffffd945b4dbf1dbd1ddd9d80d00480000d905f4460000837dc400750cddd8d90594470000d9c9eb"
        "02d9c9dbf1dbd1ddd9d95db4d94590d84d9cd94594d84da4dec1d90504480000d9c931c0dff1ddd80f96c08d4400028945ac8365"
        "9800db45acd99d78ffffffd945b4d9ee31c0dff1ddd80f4545ac3945980f8fab000000d98578ffffffda7d98d9e8d8e1d9c0d8c9"
        "d84db4d94590d8c9d94594decad9c3d8ccd84db4d9459cd8c9d9c9d84da4d9c9dee2dee2d9c9d8458cd95d80d84584d99d7cffff"
        "ff8b45bc8b4dd08b55808914c88b957cffffff8954c804d9459cd8cad9cad84da4d94590d8cad9cad84d94dec1d95d808b4580de"
        "c1d95d808b5580e8a7e9ffff89458092ff45d035000000808b55c08b4dd08944caf8928b55808954c8fcff4598e93dffffff8b45"
        "d439c30f852dfeffff8b770cc7459800d6ff9a837d0801741cc745982127ff99837d0804740f8b0625ffffff000d000000508945"
        "988365d400837f0400751231c0837d08000f94c08b5dc409d8408945d4837d08010f94458031c0837d0801750931c0837f04000f"
        "94c0f7d88b5dd439d80f8fdf0100006a015b395dd00f8ecb0100008b45bc8b54d8fc8b44d8f88945b48955b88b45bc8b54d8048b"
        "04d88945ac8955b08b45c08b54d8fc8b44d8f88945a48955a88b45c08b54d8048b04d889459c8955a0837f04007427807d800074"
        "215250ff75a8ff75a4ff75b0ff75acff75b8ff75b4e8e5f3ffff83c420e956010000837dd4000f8ec8000000837dd4027521d905"
        "94470000d95d8c837dc4000f859a010000d905d0470000d95d8ce98c010000d945c8d82508480000d95d84d945c8d8050c480000"
        "d95d8c837d08017416837d0804ba2029dbffb8ad9e92ff0f44c2894590eb07c74590069ed6ffc74594100b09b0ff7594ff7590ff"
        "758cff7584ff75a0ff759cff75a8ff75a4ff75b0ff75acff75b8ff75b4e8d1f1ffff83c430ff7594ff7590d9458cd9e05151d95c"
        "2404d94584d9e0d91c24ff75a8ff75a4ff75a0ff759cff75b8ff75b4ff75b0ff75aceb7c837dd4ff75176ae26ae2d945c8d80dec"
        "4700005252d9542404d9e0eb44837d0801741e837d0804ba5367ffff6aff580f45d0b81012edffb9cec2b2ff0f45c1eb0aba78f6"
        "ffffb800c4ffff5250d90508480000d945c8d8e95050d95c2404d86dc8d91c24ff75a0ff759cff75a8ff75a4ff75b0ff75acff75"
        "b8ff75b4e81af1ffff83c43043e92cfeffffff4dd4e903feffffd945ccd9eedff1ddd80f84a10100008b078d50ff8b4ddc8b5de0"
        "894cc764895cc768837d08017419837d0804741a8b450883e80383e0fdb8104400000f44f0eb0cbe30440000eb05be2044000089"
        "b497c4000000e9570100008b459825ffffff008945948b4598894590c7458400000000e999feffff6a025bc745d001000000c745"
        "cc00000000e96ffaffff8b45dc8945bc8b45e08945b4e91efaffffd945ecd9e1d905f4470000d9c9dff1ddd80f8744faffffd945"
        "f0833d14fcbd0000755ae9d300000084c00f8452faffffd905d8470000d945e0d8c9d9c9d84ddc8b07d86de4d95dd4d86de8d95d"
        "d08d50028b4dd4894cd7048b4dd0894cd7088d50018917c78487f00000000000c040d90594470000d95dcce905faffffd905c847"
        "0000dff10f87caf9ffffd905c4470000d9c9dff1ddd80f87bef9ffffd945ecd864def0d95ddc8b45dcd945f0d864def4d95ddc8b"
        "55dce8d0e5ffff8945dc8955e06a096800006041ff75c052508d55ec89f8e804e6ffffd955cc83c414d9eedff1ddd80f8471f9ff"
        "ff8b45ec8b55f08945e48955e8e960f9ffffd90510480000dff10f8750f9ffffd905d0460000d9c9eb808d65f45b5e5f5dc3c355"
        "89e557565381ecfc000000898528ffffff89950cffffff898d00ffffff91b8e08d1a00ffd0838d10ffffffff83f80a7718918b95"
        "0cffffff8b8528ffffffe82ce4ffff898510ffffff8d8d38ffffff89ca8b850cffffffe853e3ffff83a520ffffff0031f639b510"
        "ffffff0f948507ffffff83bd20ffffff0b740d80bd07ffffff000f857309000089f18b950cffffff8b8528ffffffe8d4e3ffff83"
        "f80a0f87800900008bbd28ffffff8b4cc7088b44c70c8985fcfeffff8b45088b54f0048b04f0898564ffffff899568ffffff978b"
        "4004898534ffffff2500200000898508ffffffd9e8d9e8d9e0f60510fcbd0002d9c0dbcad99518ffffffd9ca8b84b538ffffffd9"
        "9d1cffffff83f80f7f1483f8f00f9fc084c0dbc9ddd9d99d1cffffffeb04ddd8ddd8c7852cffffff01000000838d14ffffffff6a"
        "015b89cf83e70f89bd24ffffff8b852cffffff488bbd24ffffff39f80f83860800008b85fcfeffff8b8d2cffffff8d44c8f80fb6"
        "100fb678048d4bff8b8ccd64ffffff898d34ffffff8d4bff8b8ccd68ffffff898d30ffffff83bd08ffffff000f852703000080bd"
        "07ffffff000f841a03000083fa1675148a4007c0e8040fb6c0898514ffffffe98007000083fa150f846808000083fa09740983fa"
        "180f856907000031f689f9c0e9040fb6500783c280d98518ffffffd80d3048000089952cffffffda8d2cffffffd99d2cffffff0f"
        "b6400683e840d90534480000898524ffffffda8d24ffffffd99d1cffffff8b8514ffffff48d9852cffffffd99d24ffffff83f807"
        "7720d90538480000daa514ffffffd98518ffffffd80de4470000dec9d99d24ffffff83fe02752a80f90a77250fb6c98b950cffff"
        "ff8b8528ffffffe8f3e1ffff83f80a770c8b7d08d904c7d99d2cffffffd9053c480000d98524ffffffdbf1dac1d90540480000d9"
        "c9dbf1dbd1d98530ffffffd9851cffffffd8e985f67538d9852cffffffd9e1d9c3d9e1d9c9dff1ddd8763fdddad9c9d9852cffff"
        "ffd80df0470000dbf4dac4dddcd9cbdbf2dbd2dddad9c9d9caeb21dddcdddad9cad9852cffffff83fe027516d80d44480000d8c3"
        "eb0cdddcdddad9cad9852cffffff83fe02d9eed90548480000d9054c480000742ad9cadbf47628dddbd9c9d9cad9852cffffffd8"
        "8534ffffffdbf2dac2dddad9c9dbf2dbd2dddad9c9eb2fd9cbeb04d9cad9cbdbf1dac1ddd9dbf2dbd2ddda83bd14ffffff007810"
        "d9c1d8cdd9c9dbf1ddd9d9c9dbd4eb02d9c98d43018b750c837e04007445ddd8d9cbd80d50480000d9c0d90554480000d9cadff2"
        "dac1ddd9d90558480000d9c9dbf1dbd1ddd9d994dd64ffffffd9cad805b0460000d99cdd68ffffffd9cae9ac000000d98534ffff"
        "ffd9c5d9e1d905cc460000d9c9dff1ddd8765bd905b4470000d9cddbf5dddd764ddddcd9c9d9cad9cbd80d28470000d9055c4800"
        "00d8cddec1d99cdd64ffffffd90560480000d994dd68ffffffd90564480000d8cdd99cc564ffffffd99cc568ffffffd9cad9c9d9"
        "cb8d4302eb24d9c5d8e1d80d68480000dec1d99cdd64ffffffd9cbd80d6c480000d99cdd68ffffffd9cbd99cc564ffffffd9cac7"
        "84c568ffffff00000040408d5801dff2761ed905c4460000d9cadbf2dac2dddad90524480000d9cadbf2dbd2dddaeb0addd9d905"
        "14480000d9c9d99cc564ffffffd99cc568ffffffe91b05000083fa11756183bd08ffffff0074188b9524ffffff39952cffffff73"
        "0a807808120f84590400000fb6400783c080d98518ffffffd80d70480000898534ffffffda8d34ffffffd90574480000d9c9dbf1"
        "dac1ddd9d90580460000d9c9dbf1dbd1ddd9e92404000083fa120f851004000089f983e10f0fb6500783ea40d905344800008995"
        "f8feffffda8df8feffff80f9060f871901000084c9752d8b9524ffffff39952cffffff731f8078081275198a500c83e20f80fa06"
        "770ed9051c480000d9c9dbf1dbd1ddd90fb6d1d9851cffffffd80c9570430000d8c98d7afc83ff01772dd905184800008b7d0c83"
        "7f04007508ddd8d9051c480000d90578480000d9cadbf2dac2dddad9c9dbf1dbd1ddd9d88534ffffffd99d34ffffffd80c955043"
        "0000d8ad30ffffffd99d30ffffff83fb010f8524020000d98568ffffff80f9060f8585010000d905b4470000d9c9dbf1ddd90f86"
        "a30100008bbd24ffffff39bd2cffffff0f8365010000807808120f855f0100008a500c83e20f80fa050f8554010000d8257c4800"
        "00d905f8460000d9c9dbf1dac1ddd9d905c8460000d9c9dbf1dbd1ddd9d99d30ffffffe92901000080f907742680f90b7567ddd8"
        "d98534ffffffd905ac4700008b7d0c837f04007518ddd8d90548470000eb0eddd8d98534ffffffd90520480000d88d1cffffffde"
        "c1d99d34ffffffd98530ffffffd9054c4700008b7d0c837f04007508ddd8d905f4460000dec1d99d30ffffffe99f00000080f908"
        "7528ddd883fb010f8e4b020000d9851cffffffd80d80480000d88534ffffffd99d34ffffffe90d01000080f9090f8523020000d9"
        "8518ffffffd80d84480000dec9d98530ffffffd805e4460000d905e8470000d9c9dbf1dac1ddd9d90588480000d9c9dbf1dbd1dd"
        "d9d99530ffffffd98534ffffffd905fc460000d8cbd8c1d99cdd64ffffffd9c9d99cdd68ffffffd9c9d8c0dec1d99d34ffffff43"
        "83fb010f8592000000eb0eddd8eb0addd8eb06ddd8eb02ddd8d90580480000d98568ffffffdff1ddd87612d98564ffffffd9eedf"
        "f1ddd87409eb02ddd86a015beb59d98534ffffffd9e1d90504470000dff1ddd876e78bbd00fffffff64437051874da8bbd24ffff"
        "ffd9851cffffff39bd2cffffff73168a400c83e00f83e80583f8017708d80d8c480000eb06d80df8470000d99d34ffffffeba20f"
        "b6c983e90483f9017772d90580480000d98568ffffffdff1ddd876608bbd24ffffff39bd2cffffff735231c0d98534ffffff83f8"
        "0b74438b7d08d904c7d9c1d8e1d9e1d905f8470000dff1ddd87624d90524480000d9eedff3ddda770addd9d905e4460000eb02d9"
        "c9dec1d99d34ffffffeb04ddd8ddd840ebb2ddd8d905c8470000d98530ffffffdbf1dac1ddd9d9056c470000d9c9dbf1dbd1ddd9"
        "d99530ffffffd90590480000d98534ffffffdbf1dac1ddd9d90594480000d9c9dbf1dbd1ddd9d99534ffffffd8a4dd5cffffffd9"
        "9df8feffff8b85f8feffffd8a4dd60ffffffd99df8feffff8b95f8feffffe8acdbffffd9058c470000d9c9dff1ddd872238b8534"
        "ffffff8984dd64ffffff8b8530ffffff8984dd68ffffff43eb06ddd8d9eeeb0bff852cffffffe9f6f7ffff83bd08ffffff00742a"
        "ddd8d90598480000d98568ffffffdff1ddd80f87b4000000c78534ffffff00000000d90588460000eb21d99d34ffffffd9052848"
        "00008b8500fffffff6443005187508ddd8d9052c480000d98534ffffffd88564ffffffd99d34ffffffd88568ffffffd99d30ffff"
        "ff8b8534ffffff89856cffffff8b8530ffffff898570ffffff6a026a0259eb0a0fb68507ffffff5089d98d9564ffffff8b450ce8"
        "77e7ffff58eb29ff8520ffffff8bb520ffffff83fe0b0f8555f6ffff83bd10ffffff0a772a8bb510ffffffe941f6ffffff8520ff"
        "ffff83bd20ffffff0c75ceeb0e8a5005c0ea060fb6f2e99af7ffff8d65f45b5e5f5dc3669066905589e557565383ec7c89459889"
        "5588894d90f60510fcbd0002d9e8d9e0d9e8dac9ddd9d95d9431db31ff89d98b55888b4598e8e9d9ffff8b75900fb6741e0583f8"
        "0a77158b55988d54c2088b028b5204e8ebd9ffff85c0751b83e61f83ee0c83fe017767d905a84800008b4508d80cd831c0eb5fd9"
        "059c48000080380c7754ddd88a5007c0ea038855a40fb6f28d4ef880fa0777056a085929f131d283f9070f9fc289d601ced905ac"
        "4800008975a0da4da056d91c24e825d9ffff5ad94594807da4077702d9e0dec9eb0831c0d9059c480000d9549dc831d285c07511"
        "d9059c48000031d2dff1ddd80f97c2eb02ddd888d9d3e209d74383fb0b0f852affffff31c00fa3c7734731d20fa3d7723ad94495"
        "c8d94485c8d8e1d9e1d90584460000dbf1ddd9761e8b5d08d904c3d9cadbf2dddad905a0480000dad1ddd9dec1d95c85c8eb04dd"
        "d8ddd84283fa0b75bb4083f80b75ae31ff8365a4008b4da48b55888b4598e8b8d8ffff83f80a0f872e0400008b5d988b54c30c8b"
        "44c308e8bfd8ffff918b45908b75a48a54300531c085c974030fb6018b5d088b75a48d34f38b1e8b7604895da88975acd945a883"
        "f80d0f85bf010000ddd80fb6410783c080d945948945a0da4da00fb6410683e8408945a0db45a0d9559cd9c1d9e1d9558cd9054c"
        "470000b9ff78b2ffdff2ddd9761cd905f4460000d9c9dff1ddd819c981e173c0f7ff81e97429b700eb02ddd8d80db0480000d905"
        "b4480000d9c9dbf1dac1ddd9d905b8480000d9c9dbf1dbd1d95db0d9459cd80dbc480000d905a4480000d9c9dbf1dac1dbf2dbd2"
        "dddad9c9d9e0d95db485ff7540d9054c470000d9459cdff1ddd87208d905d0460000eb0eddd8d90580480000d905944700005252"
        "d95c2404d91c248b45b08b55b4e811ddffff595be909030000ddd883ff020f85fe0200008b45b08945848b45b4894580d94584d8"
        "65a8d95da08b45a0d94580d865acd95da08b55a0e8a6d7ffffd905d8470000d9c9dbf1ddd90f86b1020000d80d44480000d95da0"
        "d90578470000d945a0dbf1dbd1ddd9d95da0e824d8ffff89857cffffff899578ffffffd98578ffffffd84da0d945a0d88d7cffff"
        "ffd86d84d95da0d86d80d95d848b45a08945b08b45848945b4d9459cd9054c470000b820430000dff1ddd8761ad905f4460000d9"
        "458cdff1ddd8b838430000ba2c4300000f42c28b5d0c89430c6a066a02598d55a893e91102000083f80e0f85b200000083ff020f"
        "850b020000d9c031c06a015a83fa28d905c0480000745f83f80b74608b5d908a4c030583e11f83e90c83f90177128b5d08d904c3"
        "d8ead9e1d9c9dbf1ddd97714d94485c8d8ead9e1d9c9dff1ddd87623ddd8eb04ddd8ddd88d0452f6c201740789d0f7d08d044089"
        "45a0db45a0d8c1426aff5840eb96dddad9c9eb04dddad9c9d905c4480000d9cadbf2dac2dddad90580470000d9cadbf2dbd2ddda"
        "d9c9d95db0d95db46a056a0259e95001000083e21f83ea0c83fa01770b83ff020f8552010000eb1383ff010f854b01000085c00f"
        "8447010000eb076a025e85c074218a590489de83e60f83f80c7f128a410583e00388d9c0e90409c80fb6c0eb0231c08b5da4d944"
        "9dc8d9059c480000dff1770addd8d905c8480000d8c9d955a083fa01770cd9051c47000085c07512ddd883e6070fb68e10430000"
        "894d9cdb459cd9559c8b4d9c85c0744583fa017732ddd8d945acd9c1d8e3d80d5c480000dec3d9cad95db0d90594470000d8ead9"
        "5db4d95db8d825b0460000d95dbc6a0358eb4ddddad95db0c745b40000e0c1eb2cdddad9c9d905ec46000083fa01770cddd8d905"
        "1c470000d9caeb02d9cad95db0dce1d9c9d95db483fa01760ed805cc480000d95d9c8b4d9ceb02ddd86a0258894d9cd905d04600"
        "00d9459cdff1ddd88b1dd04600000f47cb8d70018b5da0895cc5a8894cc5ac83fa0219c083c0045089f18d55a88b450ce896e1ff"
        "ff58eb12ddd8eb0eddd8eb0addd8eb06ddd8eb02ddd8ff45a4837da40b0f85aefbffff4783ff030f85a0fbffff8d65f45b5e5f5d"
        "c366905589e557565381eca00100008b5d18ff7514ff750cff75088db554feffff56e87cdbffff83a5acfeffff0089b5bcfeffff"
        "83c410bac045000085db743df78328010000fbffffff75318b8b0c01000085c974270fb70183e8306bc00a0fb749028d4408d083"
        "f81e760883f825750c6a1f586bc00c8d90404400008995b8feffff8b450cf64005380f95c00fb6c08985b0feffff31db8db5acfe"
        "ffff8b45088a441805837d1400740ba818740783e01f3c0b760a31ffd905d0480000eb096a015fd90578470000837d1c0074148b"
        "451c8b049885c07440f6405301743addd8eb02ddd8680000803f8b4d1c89da8d8554feffffe8d9d3ffff59d9059047000085ff74"
        "0cddd8d905b4470000d9c9eb02d9c9dbf1dbd1ddd9d99c9e1c0100004383fb0b0f8574ffffff837d14008d8554feffff74125650"
        "8b4d088b550c8b4510e8adeeffffeb1056508b4d088b550c8b4510e8ebf8ffff585a96e8d3d7ffff8d65f45b5e5f5dc366906690"
        "669066906690905589e557565383ec1831db8365ec0031f689f0d1f88b4dec01c88945f09783e70f4689f2d1fa83e2018d041b01"
        "d0d9048500430000d95de8b8080606ff85db74158b45f083e00883f80119c0256c6b6a002da4a6a70050e8c8cfffff8d47fc59d9"
        "45e8a808660fbe843ff0430000668945dede4dde7505d84510eb03d84508d95de0f645f008d94514d9450cdbc9ddd9660fbe843f"
        "f1430000d945e8668945f0de4df0dec1d95de4ff75e4ff75e0e8f0cdffff585a83fe040f8553ffffffff45ec837dec100f8544ff"
        "ffff85db75086a015be934ffffff8d65f45b5e5f5dc3905589e5565383ec0cff7514e834cfffff5931f631db8d43ff83f8010f96"
        "c00fb6c001f0660fbe9400f0420000d905d4480000d9c0668955eede4dee83fb017f05d84508eb08d94508d84510dee1d95df066"
        "0fbe8400f1420000668945eede4deed8450cd95df4ff75f4ff75f0e852cdffff43585a83fb04759c4683fe0775948d65f85b5e5d"
        "c3669066906690669066905589e557565383ec7c31c0833d14fcbd00000f95c0d904859c0f0000d95d88ff7510ff750cff75088d"
        "459c50e88fd8ffff83c41031db8b45088a4c18058b44dd9c8945808b44dda089458431c0833d14fcbd00000f95c0d904859c0f00"
        "00d94584d8c9d95d84d84d80d95d80e80fd0ffff89857cffffff899578ffffffd94580d8857cffffffd95d80d94584d88578ffff"
        "ffd95d848b458089458c8b4584894590837d140074298b45148b349885f6741ff64653017419680000803f9189da8d459ce829d1"
        "ffff58837d18007511eb70837d18000f84b9000000e90f010000ddd88b4e20c1e90383e17f83f963760cc74594300030006a025f"
        "eb2d31f683f90976136a0a5e89c831d2f7f683c030668945946a015e8d7e01916a0a5931d2f7f183c23066895475946683647d94"
        "008d4594508d458c50e8e3cbffffe9ac000000d84d88d94588d80d90470000d9c9dbf1dbd1ddd9d955846812110cffd80dd84800"
        "0057d91c24b91a1100008b458c8b5590e8dad6ffff68fdfbfaffff7584b9a01000008b458c8b5590e8c2d6ffff83c410eb5b837d"
        "1000740880e1180f94c0eb0c83e11f83e90c83f9010f96c00fb6c085c07415d94588d80ddc480000b89b938cffb9f1100000eb13"
        "d94588d80dd4470000b8f4f1eeffb91a1100005056d91c248b458c8b5590e864d6ffff585a4383fb0b0f853efeffff8d65f45b5e"
        "5f5dc30ae605e701eb00f00010011505190a1a0ad7233d3108ac3c96430b3dcdcccc3c080d1914110a19196690669066906690ff"
        "bbdbffff78b2ffe35599ffffcc91ffff9640ffd97824ffbbff98ff8cd648ff66a728ff6690669066906690669066900000803f2d"
        "b25d3f8104353f0000003f00000000000000008104353f66906690000000000000003f8104353f2db25d3f0000803f000080bf81"
        "0435bf66906690d5ff30012c01b9001a020801000000013201ae00d701cf002e01e600c2018800d90226025b01b60021027c0095"
        "02ec01e4ff2001de00200186019c0000000501d700050149017400a30020019d01200145025b01bf00050196010501080233019c"
        "00a9cecea9009c009c32a957ce640064005732325700640064ce57a9329c00ffffffffefe9e2ffcec2b2ff669066908696ffff38"
        "40ffff1418d5ff6690669078f6ffff00eaffff00c4ffff669066907f62dbff4526a6ff2f1a71ff6e56e6ff331bb1ff231279ffdf"
        "5e7affaa2240ff74172cffff833dffcc4a00ff8b3200ffffbb40ffcf8500ff8d5a00ff5787ffff0041e6ff002c9cff82a2fdff14"
        "4ffbff0331b5ffff833dffcc4900ff8b3200ff709afeff024cfcff0134abffffbb3dffcc8400ff8b5a00ff82d9ffff12b6ffff00"
        "80bafffd9a3fffca6202ff894301ffffe43dffccaf00ff8b7700ff8c7af1ff3718e3ff25109afffff33dffccc000ff8b8200ffd3"
        "6998ff9e2e5fff6c1f41ff6e4ef4ff300cc6ff210887ffd3e5eeff8dbcd3ff438aadffec7850ffb83e14ff7d2a0eff9ad129ff55"
        "7317ff3a4e0fffbcbcbdff838386ff59595bffc8b520ff675d11ff46400bff82d9ffff12b6ffff0080baffff833dffcc4900ff8b"
        "3200ffffba3dffcc8400ff8b5a00ff3d3dffff0000ccff00008bff74e2a4ff28be69ff1b8147ff6e56e6ff331bb1ff231279ffe8"
        "c89effd29544ff986725ff6060dcff2525a7ff191971ff7092ffff003cffff0029adff785cffff2800ebff1b00a0ffe8eeb6ffae"
        "b942ff7e8715ff669066903f2397ff3019a7ff8c283effa84000ff9e6600ff522812ff0c3cbcff843a0aff083ebcffa06600ff3c"
        "521eff843e00ff786700ff2e16c4ff787200ff882a52ff60300eff2c404aff843008ff425c12ff464240ff544c00ff322e2cff96"
        "3a00ffa46600ff0c08a8ff562e10ff2e18c4ff945e24ff241c6cff0834beff000000000000000000000000000000000000000000"
        "0000002a14b0ff6690669066906690ec51b83d00000c42713d0a3e00002b43000050410000a84100008041cdcccc3e000097430a"
        "d7a33e4dc62e3e0080e4430080b6433333bf410000e041b81e853e00001041ae47613d0ad7233d0000ec410000ecc100005cc200"
        "005c4200008c420000b04100000047000083439a99993d0000c8420000c04100004843000004425839b43c000090410000344200"
        "00003fcdcc8c3f000040416f12833a00401c463d0a973f3333b33e713d4a3f00009841ec5118400000403f3d0ad73e6f1283ba86"
        "6118403333d33fbe147b3fc2c5473e8988083c000000420000b841000010427368913d000058425c8f423e00002043f4fdd43dcd"
        "cc5c41000000410000b4426f12833b0000ec42000060410000d041000034430000c843cdcc4c41000040400000b4410000704166"
        "6666400ad7233c000038429a99f93f000020400000244200002c420000f0419a99b93f00004243000042c30000bc42000064c200"
        "00c64200003041000020410000a040000068420000d8410000e841000030429a9999bec3f5683f00003d430000a0419a99193f1f"
        "85eb3ecdcc4c3fcdcc0c3f0000a03f00001bc300003cc20000a842000090420000b8c10000c0c1000004c20000c8c1666696409a"
        "99794000009040000013c300001343ec51383e000023c3000023439a99993f000030c3000030439a99993e0000404252b81e3f71"
        "3d0a3f5c8f423f9a995940000050c1000090c20000804000002042cdcc4c3e000070420000a0c1000038c3000038430000984200"
        "c079440000a8c1000048423d0a573f666698426666464000000cc300000c433d0a374000008841000034c3c3f5283f0000e04000"
        "0048410000803e3333333f9a990941"
    )),
)
