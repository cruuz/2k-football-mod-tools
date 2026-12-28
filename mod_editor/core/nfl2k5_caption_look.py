"""Optional USA Xbox field captions. Apply to the output XISO or default.xbe.

The J and T sections of tools/nfl2k5_caption_look.s replace just the old
drawers and T's timer routines. All producer entry points stay in place.
No persistent allocation, resource edits or global text hooks. The wider
display uses the Studio widescreen HUD correction. GPU result unwitnessed.
"""
from __future__ import annotations

import hashlib
import os
import struct

from .nfl2k5_cave_oracle import XbeImage

J, T = 0x1196B0, 0x14F5D0
BUILD_CAPTION = "Field message plates"
# Begin compiled
_J = bytes.fromhex(
    "9c60833d6082ba00007433a16482ba0083f80277298b3c85287fa9006a015bba5b0100006a0759813c8dac7fbd00000080bf"
    "7505e2f183c218e8cc600300619dc360568d8680000000506a0631d231c9e89b3bf1ff31db8b4c9e40e8d034f1ff89df83e7"
    "0189ddd1edff34adf3f51400ff34bdf3f51400e86434f1ff680000a04183ec08db44ae58d95c2404db44be50d91c24e80834"
    "f1ff4383fb0472b9e8ad32f1ff61c38d76000000803f90909090"
)
_T = bytes.fromhex(
    "e80d000000ff4650ff4e54ff4658ff4e5cc389464089464489564889564ce9fea0fcff000000000000803f77be9f3ec1ca01"
    "3fcdcccc3e6666263f0000003f0080a5430000f04200004041909090909057bfb07fbd00b8000080bf6a0759f3abaf31c06a"
    "0959f3ab5fc3e8d1b3f3ff0b057831ba000b05c431ba000b052c0bb7000b054018b7000b05308cb300c38d96800100005266"
    "8b0783c7023c61720224df66890283c2026685c075e95a8b0de80ea900e9889defff90909090909090906a07598d048dac7f"
    "bd008138000080bf7408d900d8442404d918e2e7c20400e8e2030000b96408b300682859e8003d20fce50074125a3d60fce5"
    "00752db9580ab300684059e80083b90c010000007419e88b96f1ff89466059683459e800ba54585452e8e852efffc35931c0"
    "c38b1500fce50085d274168b521485d2740f56b94029a800e827b4edffddd8eb01c3b80000ab43803df07fbd00007405b800"
    "008743e99202000000142848608c7c9090909c6031c9e8b7eff0ff85c0756abeb07fbd0031ffbd000080bf6a07598b448efc"
    "3d000080bf742f3b7c8e2077098b7c8e2089c58d59ff83f901741bba0000c03f83f9047505ba0000204039d07608c7448efc"
    "000080bfe2c481fd000080bf74170fb6bb36f7140081c788fce700ba73010000e803000000619dc3e87bfeffff7509833de8"
    "0ea900007501c389e083e4f081ec8004000089e6894664896e6889566c83fb030f93c00fb6e8e8d00200008d8ec0010000e8"
    "86b5edffb9203fa800e87cb4edff8d8e80000000e8910eeeffc74660524844ff31c083fb057407e88dfeffffeb07c7466000"
    "00ccff894670e82bfeffff894674db4674d80cadfbf51400d80d58971100db5e546a24586a115a85ed7404b01ab219014654"
    "8b4654f7d889465089565cf7da89565889f731c06a1059f3abb80000803f89462889463ca10bf614008906c746140000003f"
    "db466cd95e34c746300000a04385ed7427f30f104668f30f590513f61400f30f5d0517f61400f30f5c0517f61400f30f5846"
    "30f30f114630b8080606ff89c2e800fdffffb8d2cccaffba5e5a58ffe8f1fcffffb8221e1effba020101ffe8f4fcffff8b46"
    "608b565085ed753c83c22889565489c281e2fefefe00d1ea81ca000000ffe8cffcffff8b467085c074478986b00000008346"
    "5005836e540583c8ff89c2e8b0fcffffeb2d83fb05741b83c25f89565489464089464831c089464489464ce89f9dfcffeb0d"
    "83c20a89565489c2e881fcffff8dbe0001000089f9e8b26fefffa1e80ea9008907897760c7476403000000c747180000a041"
    "c74714000088c18b04adfbf5140089068b04ad03f6140089461485ed7508a10ff614008946308d968001000089f9e8677aef"
    "ff8d8ec0010000e8bcb2edff8b6664c33946040f9d05f07fbd007c07816e6c2c010000c390909090a19001e60085c0741985"
    "c9740731c031c951eb42b9000080bf890db07fbd0083c8ffc390909090909090909090909090516a0159eb00a19001e60085"
    "c07409833db402e60004740e59c3909090909090516a0259ebe0c7048db07fbd0000000000e830000000ebe0909090909090"
    "9090a19001e60085c07412813dbc7fbd00000080bf7506516a0359ebcbc390909090516a0459eba09c50a1d07fbd0040a3d0"
    "7fbd0089048dd47fbd00589dc3909090516a0559eb80a18002e6008d53ff83fa02771b72143b058802e6007511eb0a90516a"
    "0659e95dffffffa18402e600c30fb605f17fbd0029466ce92ffcffff9090"
)

# Retail SHA256 of each owned span, then the input and ABI guards.
_PINS = (
    (0x1196B0, 176, "c794532db521bd4d704b9f7565e433a1da2de7e12118b7f4de3ee3d75dbf3ce9"),
    (0x14F5D0, 1280, "63fd0e2555888a94a9b8d60c3496eff26af3050e17ce7b244d3f9304deec56dd"),
    (0xE7FC88, 178, "e3e93d63732bf0d24beaaf00a1d0ea67cadfb14de597f6f3d9cdaee6ca02a407"),
    (0xE72390, 98, "f1e8dacdc48d199bf87f07bb85e8a86643feb4ac68400e9959f26452e6834a2f"),
    (0xA97F28, 12, "ac88e36da44bdb646d06c1d17ca9191e3b6cde90f6c0f6831a917bf42ac6a901"),
    (0x47420, 101, "9139e722cbec6eb58e5e61fb29acb28121c4840149ed5d52b4a314633c27cb71"),
    (0x46420, 329, "5513291e4eabf2d3db1201160faaaa4a8b9564fa7d48e9cecdecab67ea46ddcc"),
    (0x2AB40, 148, "4559a48b2ccaf0258e1ef2ca967d3d9549ceb65c398f26f260ca5e3d6134c321"),
    (0x2D2A0, 396, "cade738522c76270eb095f25dec3d0311abfe5e4d7b667f2b5c9320dc919e601"),
    (0x68D70, 67, "f427d83eb8f774be881e8818e9bf807f3c265c83ccedcfe2005c6e5a3c088ee5"),
    (0x449E0, 16, "b28e71410a5f8a754ee5f73b5f94b0f4fed67561fce57ab0dd1c053da029e832"),
    (0x306A0, 163, "27be525d308a1289b1e7ecb6b851fff646d534438ae9cf919a1a7abce6bb71dd"),
    (0x49410, 47, "c9967c0bfbe41418d22b8d5b085d0510b0d32e1283cdc009e6ce24004be5b700"),
    (0x46920, 144, "eb1885e56619b0b7e653fa72af949e5ada2e8452bf19b1867dcc8591b267e7d7"),
    (0x64F13, 5, "fdbecf98cd93ae99f9c3a039a40835be0816f7c9de9e485c016413ba34aeffaa"),
    (0xAE88D, 5, "c1619b79ebad639ad0dfa27b9c24049b458439235ad25ab421581b54ddf947da"),
    (0x119760, 23, "ab3f7c9a2151cf953c07d6a65345879b88be21c669c8eb33f5bca33eda0c56f2"),
    (0xAE803, 5, "fe23b034e206e1e402ca66e1a2f6d94b77b1071de4281a849e6e7e3554b69094"),
    (0xABF63, 5, "51aea53ae75a50c09b11a3797aab240b85f5c9d309deb582b1f7e128174ab27f"),
    (0xE85928, 34, "1b4f244dcf51b50f37e80281472918a597eef9e912e7537db5afeda8664e8819"),
    (0x8AA10, 29, "3d155d867552d219e3cf87a63dedcb45fe37f3d1a9e48bbbef1e452400c58c79"),
    (0x5E700, 14, "d22bbca58b2c9c8027acda00736e5415c39d05e42b1eee8253153109d02bea7a"),
    (0x69030, 334, "a1809f8c66f0100f0fb265740796e19916b951197682d8e11e7b4cf6628f217b"),
)
# End compiled


def program(widescreen=True):
    """16:9 corrected HUD gives two display pixels per unit at 960 high.
    On 4:3 the 720-wide framebuffer gives 1280/720. Compensate only X.
    """
    j, t = bytearray(_J), bytearray(_T)
    factor = 1.0 if widescreen else 9/8
    struct.pack_into("<f", j, 0x119758-J, 1/factor)  # width to half the physical width
    struct.pack_into("<2f", t, 0x14F5FB-T, .4*.78*factor, .65*.78*factor)
    struct.pack_into("<2f", t, 0x14F60B-T, .5*factor, 320+11*factor)
    return {J: bytes(j), T: bytes(t)}


def _digest(payload, section):
    return hashlib.sha1(struct.pack("<I", section.raw_size)
                        + payload[section.raw:section.raw+section.raw_size]).digest()


def _retail(va, data):
    """The guard's bytes with the jumps of the classic Seamen's colour readers taken out, each recognised whole."""
    from . import nfl2k5_classic_crowd as crowd
    body = bytearray(data)
    for address, before, after, _label in crowd.shared_guard_fields():
        at = address - va
        if 0 <= at and at + len(after) <= len(body) and body[at:at+len(after)] == after:
            body[at:at+len(before)] = before
    return bytes(body)


def _state(payload, widescreen):
    try:
        image = XbeImage(payload)
        section = image.section(T)
        if (section is None or section.name != ".text" or not section.executable or
                _digest(payload, section) != payload[section.header+36:section.header+56]):
            return "foreign"
        expected = program(widescreen)
        states = set()
        for va, size, pin in _PINS:
            data = image.read(va, size)
            if va in expected:
                if image.section(va, size) != section:
                    return "foreign"
                if data == expected[va]:
                    states.add("applied")
                    continue
                states.add("retail")
            if hashlib.sha256(_retail(va, data)).hexdigest() != pin:
                return "foreign"
        return states.pop() if len(states) == 1 else "mixed"
    except (ValueError, struct.error, IndexError):
        return "foreign"


def apply_parts(payload, *, captions=False, widescreen=True):
    """Transform one XBE in memory. Off is identity, including on unknown input."""
    if not captions:
        return payload
    state = _state(payload, widescreen)
    if state == "applied":
        return payload
    if state != "retail":
        raise ValueError(f"field captions: {state} input")
    image = XbeImage(payload)
    result = bytearray(payload)
    for va, data in program(widescreen).items():
        off = image.offset(va, len(data))
        result[off:off+len(data)] = data
    pos = image.section(T).header + 36
    result[pos:pos+20] = _digest(result, image.section(T))
    after = bytes(result)
    if _state(after, widescreen) != "applied":
        raise ValueError("field captions failed verification")
    return after


def _read(stream):
    from . import platform_compat as io
    fd = stream.fileno()
    start, size = 0, os.fstat(fd).st_size
    if io.pread(fd, 4, 0) != b"XBEH":
        from . import nfl2k5_scorebug_ingame as ingame
        entries, _ = ingame.layout.xc.parse_xdvdfs(fd, size)
        entry = entries["default.xbe"]
        start, size = entry.byte_offset, entry.size
    data = io.pread(fd, size, start)
    if len(data) != size:
        raise ValueError("short XBE read")
    return data, start


def status(path, *, widescreen=True):
    """Report retail / applied / mixed / foreign on an XISO, XBE or XBE bytes."""
    if isinstance(path, (bytes, bytearray)):
        return _state(path, widescreen)
    with open(path, "rb") as stream:
        return _state(_read(stream)[0], widescreen)


def verify(path, *, captions=False, widescreen=True):
    return status(path, widescreen=widescreen) == ("applied" if captions else "retail")


def apply(path, *, captions=False, widescreen=True):
    """Write only the two owned ranges and .text digest. Roll back on failed readback."""
    if not captions:
        return {"changed_bytes": 0, "memory_growth": 0}
    from . import platform_compat as io
    with open(path, "r+b") as stream:
        before, start = _read(stream)
        after = apply_parts(before, captions=True, widescreen=widescreen)
        image = XbeImage(before)
        spans = [(image.offset(va, len(data)), len(data)) for va, data in program(widescreen).items()]
        spans.append((image.section(T).header+36, 20))
        undo = []
        changed = 0
        try:
            for off, size in spans:
                old, data = before[off:off+size], after[off:off+size]
                if old == data:
                    continue
                undo.append((start+off, old))
                changed += sum(a != b for a, b in zip(old, data))
                if io.pwrite(stream.fileno(), data, start+off) != size:
                    raise ValueError("short caption write")
            if _read(stream) != (after, start):
                raise ValueError("caption readback failed")
        except BaseException:
            for at, data in reversed(undo):
                if io.pwrite(stream.fileno(), data, at) != len(data):
                    raise ValueError("short rollback write")
            raise
    return {"changed_bytes": changed, "memory_growth": 0, "captions": "applied"}


apply_to_image = apply
image_status = status
