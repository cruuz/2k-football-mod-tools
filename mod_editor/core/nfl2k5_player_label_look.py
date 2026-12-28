"""The name under a controlled man, the ring at his feet and the arrows at the picture's edge, in the broadcast look.

All of it fits the game's own code and scene (gamedata.iff /73). Who gets a name, ring or arrow and when stays the game's
rule, and so does the menu's setting. Drawn for widescreen (nfl2k5_player_marker_look).
"""
from __future__ import annotations

import math
import struct

from . import nfl2k5_caption_look as captions
from . import nfl2k5_kick_meter_2026 as km
from .nfl2k5_cave_oracle import XbeImage

OFFSET, SIZE = 551008, 8576
# Begin compiled
_PROGRAM = {
    0xf82ef: ("b8305f011ed93b2e64e18318c198251f4c983c2a132dd1c31c611b63aa2a0a74", bytes.fromhex(
        "c744243400002a43"
    )),
    0xf844d: ("30e4127ea4cc53ae4c8809ec820af8aab44d22e572d4eea8cb9e8059e2fe9ce9", bytes.fromhex(
        "d825ac5c4e00"
    )),
    0xf9a45: ("a432385226af491f2cbe1e24b9ba262f14d6279aa99c78e106c454c07984188f", bytes.fromhex(
        "8b7424048d7c24208d9c24940000008b450c8b55108d0450e8070000005f5e5bc9c218006089e583e4f081ec80010000"
        "89e289424083ee0c83e6f083c60c0fb64e0c894a440f28070f2942300f57c90f290a0f294a100f294a2066c7422a803f"
        "85c075250fbf4e060fbf460a29c1c1f9028b06f6405301740383c1056a065839c10f4cc883c106eb08e8110200006af0"
        "5989d6e8eb0100008dbe500100006a1759668b0383c3023c6172063c7a77022c2066ab6685c07406e2e731c066ab8d7e"
        "5089f9e813cef4ffa1e80ea90085c074708907897760c6476403c747180000a041c7060000a83e66c74616c03ec74720"
        "100b08b0bb7c9b0f000fbe0350db0424d95f100fbe4301890424db0424d82570694e00d95f14588d965001000089f9e8"
        "b7d8f4ff83c30281fb849b0f0072ca7710834f20ffebc2fe000200000200fe00008d8ed0000000e80f6bf3ffc7060000"
        "003f66c74616003f8b7e4085ff7536b96408b300f64644107505b9580ab300e8b7f1f6ff89c281e2fcfcfc00c1ea0229"
        "d0053f3f3f00bbc09c0f006a045fe856000000eb278b4e4483e107e86bdff7ff50d1ef730d80760380e8120000008076"
        "038058d1ef7305e80400000089ec61c360bb909c0f006a065f50b8130c08ffe815000000e81000000058e80a00000083"
        "c8ffe80200000061c36089c7568d86d0000000506a0631c931d2e85c36f3ff89f9e8952ff3ff8b3c2481fbba9c0f0075"
        "0ab9cdb8a7ffe8802ff3ff680000003f0fbe430150db0424d91c240fbe0350db0424d91c24e8d12ef3ff83c3024f75c9"
        "895c2410e8722df3ff61c347f23ff656004b00470e3f0a39f532f945003c00390b320739f734f942003b003909340747"
        "f441f753004a00470c4109eb0b150beb0e150ef30f2ac1f30f584234e8dc000000f30f2ac9f30f5dc1f30f114234c38b"
        "423085c0790231c0b90000204439c80f47c1894230c39090909090"
    )),
    0xf9d4f: ("01ff222614b08655a014e65dbfa56158ba3903ebdc6b3271b6f6829d6e78628e", bytes.fromhex(
        "8b75d031c0e810fdffff5e5bc9c20400891e80e2e0b80829ba00807f3820750580ca10b0048b4f0ce30d8b0985c97902"
        "8b0880e10708cae82700000066394e067f0da12c0bb7000b054018b700741080e2df837f44007e07c747440000004089"
        "560cc3b989010000803dd0f51400e875062a0df17fbd00c3"
    )),
    0xfa39a: ("b96bdb4370f621a25cd7ed596e003f2de60d0699c64637d352fd56701415af84", bytes.fromhex(
        "e8c0f9ffff"
    )),
}
RETAIL = "18fff8f150503915719e54904e58a28bc51a13089062a52e0260cf1ef2626c02"
APPLIED = "e09d007114b084156d46e8bbb087a8d339ccf3b642aef884029090a8cd3e3482"
# End compiled


def compile_scene(span):
    """Retain the model selection and scrolling power material. Both controller
    models use the same P8 coverage ramp and a narrow inner charge strip."""
    if km.sha(span) != RETAIL:
        raise ValueError("expected retail controller model")
    km._tools()
    import nfl_txtr as tx
    import nfl_vc_lz_fill as fill
    body = bytearray(km._decode(span)[1])
    for shape, pos, attr, cmd, capacity, start in (
            (864,2048,2912,1904,23,73), (1120,5248,6016,4720,95,105)):
        # Leave the tag's 95.8 cm tips visible beyond the 81 cm ring.
        scale = 100.
        struct.pack_into('<3f',body,shape+16,scale,scale,scale)
        origin = struct.unpack_from('<3f',body,shape+32)
        # Reuse a full UV square, including on the alternate controller100.
        struct.pack_into('<4f',body,shape+48,.5,.5,.5,.5)
        def vertex(i,x,y,z,u,v,color):
            xyz = [round((a-b)*32767/scale) for a,b in zip((x,y,z),origin)]
            struct.pack_into('<3h',body,pos+6*i,*xyz)
            struct.pack_into('<I3h',body,attr+10*i,color,round((2*u-1)*32767),round((2*v-1)*32767),0)
        for i,(x,z) in enumerate(((-64,64),(64,64),(-64,-64),(64,-64))):
            vertex(i,x*1.375,2,z*1.375,.5+x/128,.5-z/128,0xffffffff if z>0 else 0xffc8c8c8)
        body[cmd:cmd+capacity*4] = km._commands([0,1,2,3],capacity)
        # Keep the original continuous DRAW_ARRAYS strip on the first
        # model. The shorter alternate packet fits 28 segments.
        segments = 33 if start==73 else 28
        if start==105:
            start=4
            body[5100:5236] = km._commands(list(range(start,start+58)),34)
        for j in range(segments+1):
            angle=2*math.pi*j/segments
            for i,r in enumerate((73,76)):
                vertex(start+2*j+i,-r*math.cos(angle),2.45,r*math.sin(angle),
                       .32*(1-i),.33+.31*j/segments,0xc0ffffff)
    # Five stored levels, monochrome palette multiplied by the live pad colour.
    at=7808+3072
    for n in (128,64,32,16,8):
        data=bytearray()
        for y in range(n):
            for x in range(n):
                d=abs(math.hypot(x+.5-n/2,y+.5-n/2)-.46*n)
                alpha=max(0,min(1,.5+(.016*n-d)/max(1,n/80)))
                data.append(round(alpha*31))
        body[at:at+n*n]=tx.swizzle_2d(bytes(data),n,n,1)
        at+=n*n
    assert at==7808+24896
    for i in range(256):
        struct.pack_into('<4B',body,at+4*i,255,255,255,round(min(i/31,1)*255))
    return fill.rebuild_fixed_span_filled(span,bytes(body),encoder="auto")[0]


def program():
    return {va: code for va, (_, code) in _PROGRAM.items()}


def status(payload, hud=None):
    """``hud`` is the whole gamedata.iff (outer 346); without it the executable alone is read."""
    image = XbeImage(payload)
    section = image.section(0xf9a45)
    if (not section or section.name != ".text" or not section.executable or
            captions._digest(payload,section) != payload[section.header+36:section.header+56]):
        return "foreign"
    states = set()
    for va, code in program().items():
        old = image.read(va,len(code))
        states.add("applied" if old==code else "retail" if km.sha(old)==_PROGRAM[va][0] else "foreign")
    if hud is not None:
        states.add({RETAIL:"retail",APPLIED:"applied"}.get(km.sha(hud[OFFSET:OFFSET+SIZE]),"foreign"))
    return "foreign" if "foreign" in states else states.pop() if len(states)==1 else "mixed"


def apply(payload, hud):
    state = status(payload,hud)
    if state=="applied":
        return payload,hud
    if state!="retail":
        raise ValueError(f"player labels: {state} input")
    image = XbeImage(payload)
    result = bytearray(payload)
    for va, code in program().items():
        off = image.offset(va,len(code))
        result[off:off+len(code)] = code
    section = image.section(0xf9a45)
    result[section.header+36:section.header+56] = captions._digest(result,section)
    hud = hud[:OFFSET]+compile_scene(hud[OFFSET:OFFSET+SIZE])+hud[OFFSET+SIZE:]
    if status(result,hud)!="applied":
        raise ValueError("player labels failed verification")
    return bytes(result),hud
