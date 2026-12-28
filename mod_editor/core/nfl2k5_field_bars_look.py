"""Energy bars over the men, and the kick meter with the wind, in the broadcast look (USA Xbox).

In the game's own code, scenes (gamedata.iff /76 and /77) and font: no new memory. What the bars and the meter show, their
timing and their values stay the game's. Goes on over the retail meter or the older 2026 one (nfl2k5_kick_meter_2026).
Drawn for widescreen (nfl2k5_player_marker_look).
"""
from __future__ import annotations

import zlib

from . import nfl2k5_caption_look as captions
from . import nfl2k5_hud_layout as layout
from . import nfl2k5_kick_meter_2026 as km
from .nfl2k5_cave_oracle import XbeImage

# Begin compiled
_PROGRAM = {
    0xf97f0: ("edb4d6f2dd7a603b49176824b4d79c9be9db785728ce8c50a24450c5ddb01526", bytes.fromhex(
        "510fbf0829f901d901db39d973100fbf480229d10fb65d4801d901db39d959c3000080be000101030304fd04ff030001"
        "89f1e8b933f3ff680000003f50db44240cd80d10980f00d91c2450db442414d91c24e80933f3ffc3833da04ea900000f"
        "84b40000006089ce89e783e4f083ec408b57248b0495f0684f000f2845000f294424300f57c00f2904240f294424100f"
        "2944242089042489442414c74424280000803f5468c050a9006a0631c931d2e8fc39f3ff31dbd904f5c0684f00f6c302"
        "7406d80584414e00d904f5c4684f00f6c3017406d8056c694e0083ec08d91c24d95c2404e8b732f3ff6a0089d8c1e01e"
        "250000008035000080bf5089d8c1e01f35000080bf50e85532f3ff4383fb0472a5e8fa30f3ff89fc61c20400600fbf7e"
        "080fbf560a83ea068b460cc1e81524073c057415833da04ea90000740c83ea08f6460c80740383ea0583fa207c0c81fa"
        "7c0100000f8e6e08000061c390909090"
    )),
    0xf9dd0: ("8e763192cfc4f9f453fc083788ed570962c0a62f06b132f7dca866bb301e3c62", bytes.fromhex(
        "8d843524b256ff6689386689500257db0424d95d4052db0424d95d4458588b7e0cc1ef0e83e77f6a645839c70f47f8b9"
        "6408b3008b06807834017405b9580ab300e85aeff6ff25fefefe00d1e8058080800083ff32730fb81de5ff0083ff1973"
        "05b83339ff00baff00000083ff3c760f8d14bd00000000f7da81c2ea010000c1e21809d0505783ff5f7202d1ea6a1a5b"
        "6a075989d0d1e80de8dcd200e8350000004b6a065989d00d110b0700e8250000005f5885ff741d4b6bff3083c7325089"
        "f831d26a6459f7f18d78e8586a0459e80400000061c389df6089c651578d4510508d4550506a0631c931d2e8e033f3ff"
        "f7db31ff0fbe8714980f0001d88b142483ea18d1fa83ff06730739d00f4fc2eb0539d00f4cc20fb68f15980f000faf4c"
        "24045051e827f9fffff71c24e81ff9ffff595883c70283ff0675038b1c2483ff0c72b1e8e82af3ff5f5961c33b4d440f"
        "8338030000f6410c4074108b410cc1e80e83e07f39d073039289ce83c110ebdc"
    )),
    0xfa0b0: ("08c57b6807328a6fb8b920708c14fdb88097ffb3463f3efe2baaa066671f8131", bytes.fromhex(
        "6089e083e4f081ec6002000089e55031c089efb998000000f3ab8f454cb80000803f89450c89453889453cc745100000"
        "003fc745240000803e8d4d50e8af65f3ff31dbbeac4ea900a1a44ea900c1e00405ac4ea90039c60f838d0000008d7c1e"
        "04df07d95d00df4702d95d048b460c85db7556a900000003742e8b168b5220c1ea0383e27f5289c2c1ea1b5289c2c1ea"
        "186a035931c0490fa3ca0f92c050e302ebf255e8f8f7fffff6460c2074348b068b560cc1e212c1fa1a52db0424d91c24"
        "89efe889fbffffeb1989c1c1e91583e10783f905740cc0e8070fb6c050e8b6f6ffff83c610e95effffff85db750de8a0"
        "0000006a045be948ffffff31db891da44ea9008b654c61c3b9ac4ea9008b410cc1e81524073c05741e833da04ea90000"
        "7415c645480c6a1e5bf6410c80740fb324c6454812eb076a165bc64548058d4108e8faf5ffff72498d41046a285bc645"
        "4809f7410c200000037406b350c6454828e8daf5ffff72298d840d24b256ff6683780200740e6a1f5bc645480fe8bef5"
        "ffff720d83c1103b4d447281e98ffbffff61c3b9ac4ea900a1a44ea900c1e00401c889454483caffe9bffcffff85d278"
        "0b80660cbfe8a2f6ffffebd7c3909090"
    )),
    0xbabaf: ("e44a26d376e6d7b7739b4ac222777dc8db97f9dda9ef563239d068407a0ef1ac", bytes.fromhex(
        "c74424480000ae42c744242400203bc0a15027b7008b48288d54241052e88f6df6ff6a405ae877f5ffff909090909090"
        "909090"
    )),
    0xbaad5: ("c3e1e0834b4fa76ff58a7075844077df9d00a4de4bc3183abc466744a393eecf", bytes.fromhex(
        "6a08598db424b00200008d7c2460f3a58d7c241031c0b112f3abb80000803f8944244c89442410894424248944243868"
        "000080bf68000080bf680000803f8d44241ce91f0000002500640020004d005000480000004e004f002000570049004e"
        "004400000090"
    )),
    0xbabe2: ("c992837e35a33a9fe1975df924cd367d337a21ff171e090e05c8e59b8d6ebc80", bytes.fromhex(
        "8d742410bf6027b7006a1059f3a5c747c00000943ec747d40000003fc747e80000803fd947f4d80570694e00d95ff489"
        "5ff85f5e5b6a0158a39026b700c9c3b96408b300813d8002e60020fce5007405b9580ab300e834e1faff8b0d4c27b700"
        "8981e8030000e91332f7ff6089e683e4f083c48089e789f9e8c1bcf8ffa1e80ea90085c00f841c0700008907c7476060"
        "27b700c6476403e9f20600009090"
    )),
    0xbb2e1: ("35908327c3d99fec964277c184ecf9eeceb65d1c2477d149b58ec97ac07657ff", bytes.fromhex(
        "0f857d000000"
    )),
    0xbb32b: ("f1f2d9756f3626381375d95ef8103e78c7ddf7098f2eab34c81ec45601a1f2a2", bytes.fromhex(
        "8d4c240451681cab0b006a105a8d4c24108944240ce8cbf0f8ff8b0d5027b700ff3424e8bd3cf7ff8b0d5027b700e802"
        "2bf7ff8d542408eb05ba2aab0b00e8dff8ffffeb1ec747180000a041c747140000a0c18b561489f9e898c0f8ff89f461"
        "c39090"
    )),
    0xbb3d6: ("4ad20f31ead31a14ae92e30fe843eb70eaf710bf1b60bd67404b763eb719d706", bytes.fromhex(
        "e846f8ffff"
    )),
}
_SCENES = {
    76: "8d19e4ead2bea06cc5a9ba5ffda2e0f7acdce7d281a87464778dd8c105ba136a",
    77: "660e971e472a0d0a88cfb9ac5af692f8a7062b278c1e34cc53731c121ab062c0",
}
# End compiled

MARGIN = layout.KICK_MARGIN_SITE_VA


def rows():
    return {r["chunk_index"]: r for r in km._pins()["resources"][1:]}


def _known(k):
    """The span as the game has it, and as the older 2026 meter leaves it."""
    return rows()[k]["retail_sha256"], rows()[k]["applied_sha256"]


def _wind(body):
    """A single two-tone pointer in the rotating XZ plane of bone 3."""
    import struct
    scale, = struct.unpack_from("<f", body, 800)
    origin = struct.unpack_from("<3f", body, 816)
    # The other corners are never drawn: one colour, so that both starting pictures give the same scene.
    for i in range(45):
        struct.pack_into("<I",body,2720+10*i,0xffffffff)
    # Degenerate the ground shadow. Keep packet lengths, selector and UV.
    points = [(0, 6.25), (-4.5, -5), (0, -3), (4.5, -5)]
    for i, (x, z) in enumerate(points):
        xyz = [round((v-o)*32767/scale) for v,o in zip((x,-1.12,z),origin)]
        struct.pack_into("<3h",body,2432+6*i,*xyz)
        struct.pack_into("<I",body,2720+10*i,0xffa5bedb if i==3 else 0xffffffff)
    body[2240:2380] = km._commands([1, 0, 2, 3], 35)
    body[2380:2432] = km._commands([38]*4, 13)


def compile_scene(k, span):
    """Replace only the authored strip/vertex and P8 lanes. Keep every curve."""
    if km.sha(span) not in _known(k):
        raise ValueError(f"expected retail /{k}")
    km._tools()
    import nfl_vc_lz_fill as fill
    body = bytearray(km._decode(span)[1])
    if k == 77:
        _wind(body)
        return fill.rebuild_fixed_span_filled(span, bytes(body), encoder="auto")[0]
    # Submit the rotating bone after the frame. The two descriptors share
    # the same bone palette. Rebase their relative command pointers.
    import struct
    for slot, material, packet, words in ((4416,2,6244,108),(4544,1,6212,8)):
        struct.pack_into("<H",body,slot,material)
        struct.pack_into("<II",body,slot+120,packet-(slot+120)+1,words)
    art = zlib.decompress((km.ROOT/"data/nfl2k5_field_bars.bin").read_bytes())
    for start, end in km.CHANGED["KickMeter"]:
        n = end-start
        body[start:end], art = art[:n], art[n:]
    if art:
        raise ValueError("oversize kick artwork")
    return fill.rebuild_fixed_span_filled(span, bytes(body), encoder="auto")[0]


def program():
    return {va: code for va, (_, code) in _PROGRAM.items()}


def _extract(hud):
    return {k: hud[r["chunk_offset"]:r["chunk_offset"]+r["span_size"]] for k, r in rows().items()}


def _before(va, code):
    """The game's own bytes, or those with the older 2026 meter's font in them: the one operand it changes."""
    if va <= km.FONT_PUSH_VA < va+len(code):
        code = code.replace(km.FONT_PUSH_APPLIED, km.FONT_PUSH_RETAIL)
    return km.sha(code) == _PROGRAM[va][0]


def status(payload, hud=None):
    """retail / applied / mixed / foreign. ``hud`` is the whole gamedata.iff (outer 346); without it the executable alone
    is read. The older 2026 kick meter counts as retail: this one goes on over it and leaves its white aim arrow alone."""
    image = XbeImage(payload)
    section = image.section(MARGIN)
    if (not section or section.name != ".text" or not section.executable or
            captions._digest(payload, section) != payload[section.header+36:section.header+56]):
        return "foreign"
    states = set()
    for va, code in program().items():
        got = image.read(va, len(code))
        states.add("applied" if got == code else "retail" if _before(va, got) else "foreign")
    # The scorebar has already moved the meter up to this margin.
    margin = image.read(MARGIN, 6)
    if margin != layout.kick_margin_operand(150):
        states.add("retail" if margin == layout.kick_margin_operand(80) else "foreign")
    for k, span in (_extract(hud) if hud is not None else {}).items():
        digest = km.sha(span)
        states.add("applied" if digest == _SCENES[k] else "retail" if digest in _known(k) else "foreign")
    return "foreign" if "foreign" in states else states.pop() if len(states) == 1 else "mixed"


def apply(payload, hud):
    state = status(payload, hud)
    if state == "applied":
        return payload, hud
    if state != "retail":
        raise ValueError(f"energy bars and kick meter: {state} input")
    image, out, new = XbeImage(payload), bytearray(payload), bytearray(hud)
    for va, code in {**program(), MARGIN: layout.kick_margin_operand(150)}.items():
        off = image.offset(va, len(code))
        out[off:off+len(code)] = code
    section = image.section(MARGIN)
    out[section.header+36:section.header+56] = captions._digest(out, section)
    for k, span in _extract(hud).items():
        at = rows()[k]["chunk_offset"]
        new[at:at+len(span)] = compile_scene(k, span)
    if status(bytes(out), bytes(new)) != "applied":
        raise ValueError("energy bars and kick meter failed verification")
    return bytes(out), bytes(new)
