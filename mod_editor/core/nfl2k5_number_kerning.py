"""Jersey numbers centred as one unit, as on real NFL jerseys; the older "kern the 1" and "a kit's own shift" routines.

How the game places a number (retail, PROVED OFFLINE b82 numbers, hotfix-1230/NUMBERS.md): one digit texture per value,
three fixed cells (selector 0x8E910): a single digit in material M, two digits in L (tens) and R (ones), all bound through
0x8E8D0, which sets the texture (+0x30) and the U/V scales (+0x20 4.0, +0x24 2.0) of the material. The draw path
(0x307FC..0x3083A) takes +0x20..+0x2C as (scale u, scale v, offset u, offset v); the model files store offset 0. On the
bodies (hi_body o3c114, lo_body o3c113) the L decal ends exactly on the body's centre line and the R decal starts there
(front and back, NUMBER_ and NECKROLL4_NUMBER_; the shoulder and sleeve sets the same within a few mm); M spans both.
The retail L and R textures stand about 0.635 of a texture width apart, each digit centred in its own half: a narrow 1
beside a wide digit leaves the pair off centre (19 sits right of centre by a quarter of the width difference) and a
wide gap. A pair cannot be centred with L and R alone, because the wider digit would have to cross the centre line,
where its decal ends.

This owner rewrites the binder and the selector in place (0x8E8D0..0x8E9DF, no cave, no runtime state). The routine it
writes now ("centre", CENTRE_BLOCK) reads, for a two-digit number, the measurements each digit texture carries behind its
record (FIELDS: nine floats and a whole number in padding every kit of the game leaves 0; the Studio writes them for every
finished 2026 kit from the kit's own pictures, nfl2k5_uniform_art_2026 with ``record_fields``):
  tens offset = own T (L) + partner P,  ones offset = own O (R) + partner -P;
  a digit whose half (width - gap) Q is larger than its partner's P reaches the centre line, where its own decal ends: it is
  bound twice, on its own cell and on M (own TM / OM). M lies on the same cloth and, with the straight decals, maps it alike,
  so the two show one picture in one place: M the part across the line, the cell the outer part, which M is too narrow for
  (on the chest it ends 0.53 of a texture from the line at the digits' feet, L and R at 0.72).
  A kit whose widest pair is wider than the patches (FIT) is drawn that much narrower, all its digits alike (field US, added to the
  U scale's float bits): the shoulders of clubs with wide digits by up to 11 % (v0.10.1 drew every club's 9 to 15 % too narrow), chest
  and back of a few old kits by 1 to 4 %. The Titans, and every kit of this season on chest and back, keep their true width.
  The sleeves (SLEEVE_ROWS) keep the game's own placing: their patches leave no room beside a digit.
  So the two digits stand centred as one unit with the club's own gap, whatever their widths, and no decal's edge cuts one.
A texture with no measurements reads 0 everywhere: its pair keeps exactly the retail placement (and a kit that carries
only the two older own-shift floats, +0x1C / +0x20, keeps that shift). Single digits bind M with offset 0 (every glyph is
centred in its texture, so a single digit is centred on the body). The helmet digits carry no measurements: the retail
helmet decals are three separate small boxes (no overlap at all) and the side set E's middle window is too narrow.

Older routines this owner still reads (and replaces by the centre routine): "spacing" (a kit's own two floats),
"both" (spacing plus the b76-k2 option "kern the 1": a 1 in a two-digit jersey number moved toward its partner by
KERN, 0.0875 of a texture width, in every kit) and "beta80" (the option as the releases up to beta 80 wrote it).
"""
from __future__ import annotations

import functools
import hashlib
import json
from pathlib import Path
import re
import struct

from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage

OWNER = "nfl2k5_number_kerning"
CAVES = REQUESTS = RUNTIME_GLOBALS = ()
DEFAULT_ENABLED = False
BUILD_CAPTION = "Jersey numbers: centred pairs"
HELP_TEXT = (
    "Two-digit jersey numbers stand centred as one unit with the club's own gap, as on real jerseys, so a 1 (19, 11, "
    "81, 17) no longer leaves its pair off to one side. The finished 2026 uniforms carry the measurements of their "
    "own digits and turn this on by themselves; kits without measurements keep the game's placement. Chest, back and "
    "shoulder numbers; helmet numbers stay as the game draws them.")
BLOCK_VA, BLOCK_SIZE = 0x8E8D0, 0x110
SELECTOR_VA, KERN_ENTRY_VA = 0x8E910, 0x8E8D2
RETAIL_SHA256 = "506708e3fe73f45fd7d9351c9ba0ddc83c27e0d4bab9ebe5facd2fa45b5016e0"
TEXTURES, MATS_L, MATS_M, MATS_R = 0xA86C04, 0xA86D6C, 0xA86D6D, 0xA86D6E
KERN = 0.0875
#: the block the releases up to beta 80 wrote for the option (a disc made with them is read as "on" and brought up to date)
BETA80_SHA256 = "c86c27b78fd4895f233f4c14a53ef476549451d8dd5231a0eab1e32b59baffaa"
SHIFT_TENS, SHIFT_ONES = 0x1C, 0x20                  # U offsets behind a digit texture's record
#: the measurements behind a digit texture's record that the centre routine reads (float32 each, offsets from the record)
#: (T, O, P, NP for the digit's own side; the same four again for the middle material; Q; US, an int32, what the U scale's bits grow by)
FIELDS = dict(T=0x1C, O=0x20, P=0x24, NP=0x28, TM=0x2C, OM=0x30, PM=0x34, NPM=0x38, Q=0x3C, US=0x40)
FIELDS_END = 0x44
FIELDS_FORMAT = "<9fi"
#: rows of the game's table of number decals (0xA86D68, 16 bytes a row) that are NUMBER_sleeve_A_ and NUMBER_sleeve_B_: their three patches
#: are cut along slanting lines that leave no room to move a digit without cutting it, so they keep the game's placing and coordinates
SLEEVE_ROWS = (7, 8)
FOUR = 0x40800000                                    # the retail U scale 4.0
# The three callers of the selector keep the retail calling convention (eax number, ecx row, edx family, 4 arguments).
GUARDS = ((0x8F05D, 5), (0x8F57B, 5), (0x8F5B4, 5))


def _f32(value):
    return struct.unpack("<I", struct.pack("<f", value))[0]


def build_block(closer_one=False):
    """The 272 bytes written at BLOCK_VA (the binder, 0x90 padding, the selector, 0x90 padding)."""
    out, labels, fixups = bytearray(), {}, []

    def at():
        return BLOCK_VA + len(out)

    def emit(hexstr, imm=None):
        out.extend(bytes.fromhex(hexstr))
        if imm is not None:
            out.extend(struct.pack("<I", imm & 0xFFFFFFFF))

    def jump(opcode_hex, target, near=False):
        out.extend(bytes.fromhex(opcode_hex) + (b"\0" * (4 if near else 1)))
        fixups.append((len(out) - (4 if near else 1), near, target))

    emit("33d2")                                   # 0x8E8D0 retail entry: U offset 0
    labels["bind"] = at()                          # 0x8E8D2 entry with edx = U offset
    emit("3dff000000"); jump("74", "bind_ret")     # cmp eax, 0xff; je ret
    emit("3b411c"); jump("7c", "bind_ok")          # cmp eax, [ecx+0x1c]; jl ok
    emit("33c0"); jump("eb", "bind_store")         # xor eax, eax; jmp store (retail: entry address 0)
    labels["bind_ok"] = at()
    emit("c1e007"); emit("034120")                 # shl eax, 7; add eax, [ecx+0x20]
    labels["bind_store"] = at()
    emit("836008fe"); emit("8b4c2404"); emit("894830")   # and [eax+8], ~1; mov ecx, [esp+4]; mov [eax+0x30], ecx
    emit("c7402000008040"); emit("c7402400000040")       # U scale 4.0, V scale 2.0 (retail)
    emit("895028")                                 # mov [eax+0x28], edx   U offset
    labels["bind_ret"] = at()
    emit("c20400")                                 # ret 4
    out.extend(b"\x90" * (SELECTOR_VA - at()))
    emit("83ea0c"); emit("53"); emit("8b5c2414"); emit("57"); emit("8b7c2410")
    emit("83fa02"); jump("0f87", "exit", near=True)      # families 0xc..0xe only (retail)
    emit("83f80a"); jump("7d", "two")                    # cmp eax, 10; jge two
    emit("8d1492"); emit("8d0450"); emit("8d1443"); emit("03c2")
    emit("8b0485", TEXTURES)                       # mov eax, [eax*4+textures]
    emit("c1e104"); emit("8d147f"); emit("50")
    emit("0fb6840a", MATS_M)                       # movzx eax, byte [edx+ecx+mats_m]
    emit("8b4c2410"); jump("e8", BLOCK_VA, near=True)    # retail entry: single digits keep offset 0
    jump("eb", "exit")
    labels["two"] = at()
    emit("83f863"); jump("7e", "two_ok"); emit("33c0")
    labels["two_ok"] = at()
    emit("55"); emit("56"); emit("8d3492"); emit("99"); emit("bd0a000000"); emit("f7fd")   # idiv: eax tens, edx ones
    emit("c1e104"); emit("d1e6"); emit("8bea"); emit("8d147f"); emit("8d3c0a")
    emit("03c6"); emit("33c9"); jump("e8", "cell", near=True)          # tens: family*10 + tens, side 0
    emit("8d042e"); emit("33c9"); emit("41")                           # ones: family*10 + ones, side 1
    emit("83c7%02x" % (MATS_R - MATS_L)); jump("e8", "cell", near=True)
    emit("5e"); emit("5d")
    labels["exit"] = at()
    emit("5f"); emit("5b"); emit("c21000")
    labels["cell"] = at()                          # eax texture index, ecx side, edi material row, ebx slot
    emit("33d2")
    if closer_one:
        emit("83f801"); jump("75", "own")          # only family 0 (jersey) with digit 1
        emit("8bd1"); emit("c1e21f")               # -KERN as tens, +KERN as ones
        emit("81f2", _f32(-KERN))
        labels["own"] = at()
    emit("8d0440"); emit("03c3")                   # lea eax, [eax*3]; add eax, ebx
    emit("8b0485", TEXTURES); emit("50")           # mov eax, [eax*4+textures]; push eax
    emit("85c0"); jump("74", "bound")              # no texture: nothing to read
    emit("8b4c88%02x" % SHIFT_TENS)                # mov ecx, [eax+ecx*4+0x1c]   the digit's own shift
    jump("e3", "bound"); emit("8bd1")              # jecxz bound; mov edx, ecx
    labels["bound"] = at()
    emit("0fb687", MATS_L)                         # movzx eax, byte [edi+mats]
    emit("8b4c241c"); jump("e8", "bind", near=True); emit("c3")
    end = at()
    if end > BLOCK_VA + BLOCK_SIZE:
        raise ValueError("number spacing block overflows its routine")
    out.extend(b"\x90" * (BLOCK_VA + BLOCK_SIZE - end))
    for offset, near, target in fixups:
        address = labels[target] if isinstance(target, str) else target
        rel = address - (BLOCK_VA + offset + (4 if near else 1))
        if near:
            struct.pack_into("<i", out, offset, rel)
        else:
            if not -128 <= rel <= 127:
                raise ValueError("short jump out of range")
            out[offset] = rel & 0xFF
    return bytes(out)


SPACING_BLOCK, APPLIED_BLOCK = build_block(), build_block(closer_one=True)


def build_centre_block():
    """The 272 bytes of the centre routine (binder, selector, their helpers, 0x90 padding); see the module text."""
    out, labels, fixups = bytearray(), {}, []

    def at():
        return BLOCK_VA + len(out)

    def emit(hexstr, imm=None):
        out.extend(bytes.fromhex(hexstr))
        if imm is not None:
            out.extend(struct.pack("<I", imm & 0xFFFFFFFF))

    def jump(opcode_hex, target, near=False):
        out.extend(bytes.fromhex(opcode_hex) + (b"\0" * (4 if near else 1)))
        fixups.append((len(out) - (4 if near else 1), near, target))

    f = FIELDS
    # -- the binder: eax material, ecx model, [esp+4] picture, edx U offset; ret 4
    emit("33d2")                                   # 0x8E8D0: xor edx, edx (0x33: Jersey number sizes reads "this binder owns the U offset")
    labels["bind"] = at()
    emit("3cff"); jump("74", "bind_ret")           # cmp al, 0xff; je ret (the index comes from a byte; one past the count leaves below)
    emit("3b411c"); jump("73", "bind_ret")         # cmp eax, [ecx+0x1c]; jae ret (retail wrote through address 0)
    emit("c1e007"); emit("034120")                 # shl eax, 7; add eax, [ecx+0x20]
    emit("836008fe"); emit("8b4c2404"); emit("894830")   # and [eax+8], ~1 (shown); mov ecx, [esp+4]; mov [eax+0x30], ecx
    emit("c7402000008040"); emit("c7402400000040")       # U scale 4.0, V scale 2.0 (retail)
    emit("895028")                                 # mov [eax+0x28], edx   U offset
    emit("f9")                                     # stc: bound (the two ways past this leave carry clear)
    labels["bind_ret"] = at()
    emit("c20400")                                 # ret 4
    labels["ptr"] = at()                           # eax texture index -> esi picture (the slot: the selector's 4th argument)
    emit("8d3440"); emit("03742424")               # lea esi, [eax+eax*2]; add esi, [esp+0x24]
    emit("8b34b5", TEXTURES); emit("c3")           # mov esi, [esi*4+textures]; ret
    if at() > SELECTOR_VA:
        raise ValueError("the binder runs into the selector's entry")
    out.extend(b"\x90" * (SELECTOR_VA - at()))
    # -- the selector (the first 13 bytes are the retail ones): eax number, ecx row, edx family; model, LOD, -, slot
    emit("83ea0c"); emit("53"); emit("8b5c2414"); emit("57"); emit("8b7c2410")
    emit("83fa02"); jump("77", "exit2")            # families 0xc..0xe only (retail)
    emit("56"); emit("55"); emit("8b5c2414")       # push esi; push ebp; mov ebx, [esp+0x14] (the model)
    emit("c1e104"); emit("8d3c7f"); emit("03f9")   # shl ecx, 4; lea edi, [edi+edi*2]; add edi, ecx   the cells' row
    emit("8d2c92"); emit("03ed")                   # lea ebp, [edx+edx*4]; add ebp, ebp                family * 10
    emit("83f80a"); jump("7d", "two")              # cmp eax, 10; jge two
    emit("03c5"); jump("e8", "ptr", near=True)     # single digit: its picture
    emit("33d2"); emit("6a01"); emit("58")         # xor edx, edx; push 1; pop eax (M)
    jump("e8", "cell", near=True); jump("eb", "exit")
    labels["two"] = at()
    emit("83f863"); jump("7e", "two_ok"); emit("33c0")   # cmp eax, 99; jle; xor eax, eax (100 is worn as 00)
    labels["two_ok"] = at()
    emit("99"); emit("6a0a"); emit("59"); emit("f7f9")   # cdq; push 10; pop ecx; idiv ecx: eax tens, edx ones
    emit("03c5"); emit("03d5"); emit("92")               # add eax, ebp; add edx, ebp; xchg eax, edx
    jump("e8", "ptr", near=True); emit("8bee"); emit("92")   # ones picture -> ebp; xchg eax, edx
    jump("e8", "ptr", near=True)                          # tens picture -> esi
    emit("33c9")                                          # xor ecx, ecx (tens)
    jump("e8", "role", near=True)
    emit("87ee"); emit("6a04"); emit("59")                # xchg esi, ebp; push 4; pop ecx (ones)
    jump("e8", "role", near=True)
    labels["exit"] = at()
    emit("5d"); emit("5e")
    labels["exit2"] = at()
    emit("5f"); emit("5b"); emit("c21000")
    # -- one digit of a pair: esi own picture, ebp partner's, ecx 0 tens / 4 ones, ebx model, edi the cells' row
    labels["role"] = at()
    emit("8bc1"); emit("d1e8")                     # mov eax, ecx; shr eax, 1 (cell L 0 / R 2)
    emit("8d57%02x" % (256 - 16 * SLEEVE_ROWS[0])); emit("83fa%02x" % (16 * len(SLEEVE_ROWS)))   # lea edx, [edi - 0x70]; cmp edx, 0x20
    jump("72", "plain")                            # jb plain: the sleeves keep the game's placing
    emit("85f6"); jump("74", "plain")              # no picture: bound as retail
    emit("85ed"); jump("74", "plain")
    emit("8b56%02x" % f["Q"]); emit("3b55%02x" % f["P"])  # mov edx, [esi+Q]; cmp edx, [ebp+P]   (float bits: P >= 0)
    jump("7e", "own")                              # jle own: the digit ends well before the centre line
    emit("50"); emit("51"); emit("b001")           # push eax; push ecx; mov al, 1 (M): it crosses the line, M shows that part
    emit("83c1%02x" % (f["TM"] - f["T"]))          # add ecx, TM - T   (TM for T, OM for O, PM for P, NPM for NP)
    jump("e8", "own", near=True)
    emit("59"); emit("58")                         # pop ecx; pop eax: and on its own side as well, the same picture in the same place
    labels["own"] = at()
    emit("d9440d%02x" % f["P"])                    # fld dword [ebp+ecx+P]     the partner's part: +P (it is the ones digit) / -P (the tens digit)
    emit("d8440e%02x" % f["T"])                    # fadd dword [esi+ecx+T]    the own part (T, O, TM or OM)
    emit("52"); emit("d91c24"); emit("5a")         # push edx; fstp dword [esp]; pop edx
    jump("e8", "cell", near=True); jump("73", "unbound")   # call cell; jnc: the model has no such decal (eax is the material otherwise)
    emit("8b4e%02x" % f["US"]); emit("014820")     # mov ecx, [esi+US]; add [eax+0x20], ecx   U scale 4.0 and the kit's width factor
    labels["unbound"] = at()
    emit("c3")
    labels["plain"] = at()
    emit("33d2")                                   # xor edx, edx: U offset 0
    labels["cell"] = at()                          # edx offset, eax cell, esi picture (kept)
    emit("56"); emit("0fb68407", MATS_L)           # push esi; movzx eax, byte [edi+eax+mats]
    emit("8bcb"); jump("e8", "bind", near=True)    # mov ecx, ebx; call bind
    emit("c3")
    end = at()
    if end > BLOCK_VA + BLOCK_SIZE:
        raise ValueError("number centre block overflows its routine")
    out.extend(b"\x90" * (BLOCK_VA + BLOCK_SIZE - end))
    for offset, near, target in fixups:
        address = labels[target] if isinstance(target, str) else target
        rel = address - (BLOCK_VA + offset + (4 if near else 1))
        if near:
            struct.pack_into("<i", out, offset, rel)
        else:
            if not -128 <= rel <= 127:
                raise ValueError("short jump out of range")
            out[offset] = rel & 0xFF
    return bytes(out)


CENTRE_BLOCK = build_centre_block()


# ------------------------------------------------------------------------------------------------ the measurements
#: Where the body meshes put the cells once their number decals are straight (``straight_decals``; tools/b82_numbers/number_decals.py):
#: D = half the distance of the L and R textures' centres in texture widths, aM = M's u on the centre line, vu = a texture's height over
#: its width on the body. Before (hotfix-1230/NUMBERS.md section 8) the
#: chest stretched L and R by 8 % and M by 2 %, the back did not, and the far body left twice the gap: no constant could be right for both.
GEOMETRY = {"jersey": dict(D=0.3179, aM=0.5, vu=1.0), "arm": dict(D=0.3179, aM=0.5, vu=1.0)}
#: A digit that comes this close to the centre line (texels of its picture) is shown on M too, so that its soft edge is not cut there.
EDGE = 1.25
#: The narrowest gap a picture can show, in its own texels: below it the two soft edges run together and the seam of L and R cuts them. For a chest
#: digit of 64 texels that is 3.2 % of its height; only the shoulder digits of 32 texels (most of them old kits') stand further apart than the default gap for it.
FINEST = 2.0
#: How far every L and R patch reaches from the centre line over the digits' whole height, in texture widths (the front edge of NUMBER_shoulder_B_
#: and the top of the back's): a kit's widest pair, a texel of soft edge on each side included, has to fit in there.
FIT = {"jersey": 0.683, "arm": 0.621}
ALPHA_INK = 128                                       # a texel with at least this alpha is ink (the number's outline included)
#: The gap between the two digits of a number over the digits' height, border to border, the same in every pair, beside a 1 too: a club's
#: measured one, or ``default`` for a club without a measurement yet (from 139 creased game photos, each within about +-0.05); a single kit can
#: have its own (an old jersey of a club whose present one was measured). The values stand in a data file, so a new measurement changes no code. Measured a club at a time (b82). Titans: this season's game photos, both jerseys, along
#: a line through both digits with their own strokes (0.224 of the height) as the ruler: the front 33 readings, median 0.071, 0.043 to 0.100; the
#: back 13 readings, median 0.051 (one gap for both sides for now). The same ruler gives 0.0416 on the flat shop pictures (0.0405 to 0.0418
#: there): the shop jersey is tighter than the one worn in games, and Noah chose the field's (2027-01-02).
GAPS_FILE = Path(__file__).resolve().parents[2] / "data/nfl2k5_number_gaps.json"
GAPS_SCHEMA = "nfl2k5_number_gaps/v1"
GAP_LIMIT = 0.15                                      # no jersey's two digits stand further apart than that


@functools.lru_cache(maxsize=None)
def number_gaps(path=None):
    """(default gap, {the first two characters of a kit's name: that club's gap}, {a kit's whole name: its own gap}) from ``GAPS_FILE``. A missing
    or damaged file is an error that stops the build: there is no value to fall back on, because nobody would see that the kits got another gap
    than the one asked for."""
    path = Path(path or GAPS_FILE)
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"The jersey number gaps ({path.name}) can't be read: {e}") from e
    good = lambda v: type(v) in (int, float) and 0 <= v <= GAP_LIMIT
    rows = lambda part, name: isinstance(d[part], dict) and all(
        re.fullmatch(name, k) and isinstance(v, dict) and set(v) == {"club", "gap"} and isinstance(v["club"], str) and good(v["gap"]) for k, v in d[part].items())
    if not (isinstance(d, dict) and set(d) == {"schema", "default", "clubs", "kits"} and d["schema"] == GAPS_SCHEMA and good(d["default"])
            and rows("clubs", "[0-9]{2}") and rows("kits", "[0-9]{2}[AH][0-9]{1,2}")):
        raise ValueError(f"The jersey number gaps ({path.name}) are damaged: expected schema, default, clubs and kits, every gap from 0 to {GAP_LIMIT}")
    return d["default"], {k: v["gap"] for k, v in d["clubs"].items()}, {k: v["gap"] for k, v in d["kits"].items()}


def gap_of(kit):
    """The gap for a kit package (``28H0``): its own, else its club's measured one, else the default."""
    default, clubs, kits = number_gaps()
    return kits.get(str(kit), clubs.get(str(kit)[:2], default))


def ink(rgba):
    """(left, right, top, bottom) edges of the ink in texels, right and bottom exclusive, soft edges by their alpha (a column of 0.3 beside
    the first full one puts the edge 0.3 further out); None for an empty picture."""
    import numpy as np
    alpha = np.asarray(rgba)[..., 3].astype(float) / 255
    if not (alpha * 255 >= ALPHA_INK).any():
        return None

    def ends(line):
        on = np.nonzero(line * 255 >= ALPHA_INK)[0]; i, j = int(on[0]), int(on[-1])
        return (i + 1 - float(line[i]) - (float(line[i - 1]) if i else 0.0), j + float(line[j]) + (float(line[j + 1]) if j + 1 < len(line) else 0.0))

    return (*ends(alpha.max(0)), *ends(alpha.max(1)))


def record_fields(pictures, family, gap=None, gap_one=None):
    """{digit: the bytes of FIELDS} for the ten digits of one family of one kit, or None when a digit is empty.

    ``pictures`` {0..9: RGBA}; ``gap`` = the club's gap between two digits over the digits' height (outline to outline,
    measured on this season's photos; None: the default), ``gap_one`` the gap beside a 1 (default ``gap``). The gap between X and Y is
    G_X + G_Y: G = gap / 2 for every digit, G_1 = gap_one - gap / 2 for the 1."""
    if set(pictures) != set(range(10)):
        return None
    boxes = {d: ink(pictures[d]) for d in range(10)}
    if any(b is None for b in boxes.values()):
        return None
    width = {int(pictures[d].shape[1]) for d in range(10)}
    return fields_from_boxes(boxes, width.pop(), family, gap, gap_one) if len(width) == 1 else None


def fields_from_boxes(boxes, W, family, gap=None, gap_one=None):
    """``record_fields`` from the digits' measured boxes {digit: ``ink``} in pictures ``W`` texels wide."""
    geo = GEOMETRY[family]; gap = number_gaps()[0] if gap is None else gap
    heights = sorted(b[3] - b[2] for b in boxes.values())
    height = (heights[4] + heights[5]) / 2 / W * geo["vu"]             # the digits' height in texture widths
    g = max(gap * height, FINEST / W)
    g1 = max((gap if gap_one is None else gap_one) * height, FINEST / W)
    D, aM = geo["D"], geo["aM"]
    G = {d: g1 - g / 2 if d == 1 else g / 2 for d in boxes}; wide = {d: (b[1] - b[0]) / W for d, b in boxes.items()}
    half = max(wide[t] + wide[o] + G[t] + G[o] for t in range(1, 10) for o in range(10)) / 2
    narrow = max(1.0, half / (FIT[family] - 1 / W))                     # the kit's digits are drawn this much narrower; 1.0 nearly everywhere
    edge = max(0.0, min(EDGE / W, 0.45 * min(g, 2 * g1 - g)))               # less than half a gap: never both digits of a pair
    out = {}
    for d, (left, right, _top, _bottom) in boxes.items():
        c, w = (left + right) / 2 / W, wide[d]
        P = (w + G[d]) / 2
        if P <= 0:
            return None
        L, R, M = (c - a * narrow for a in (0.5 + D, 0.5 - D, aM))      # the offsets that put the digit's middle on the centre line
        values = dict(T=L + G[d] / 2, O=R - G[d] / 2, P=P, NP=-P, TM=M + G[d] / 2, OM=M - G[d] / 2, PM=P, NPM=-P, Q=(w - G[d]) / 2 + edge,
                      US=_f32(4.0 * narrow) - FOUR)
        out[d] = struct.pack(FIELDS_FORMAT, *(values[k] for k in sorted(FIELDS, key=FIELDS.get)))
    return out


def _read(record):
    return dict(zip(sorted(FIELDS, key=FIELDS.get), struct.unpack(FIELDS_FORMAT, record)))


def u_scale(fields):
    """The U scale the centre routine draws the kit's pairs with, from the packed ``fields``: 4.0, more where the digits are drawn narrower."""
    return struct.unpack("<f", struct.pack("<I", FOUR + _read(fields[0])["US"]))[0]


def layout(fields, number):
    """Where the centre routine shows the two digits of ``number`` (10..99), from the packed ``fields`` {digit: bytes}: ({cell: U offset} of
    the tens digit, the same of the ones digit), cells L, M and R; the same arithmetic as CENTRE_BLOCK (float32), for tests and previews. Their U
    scale is ``u_scale``."""
    unpack = {d: _read(b) for d, b in fields.items()}
    X, Y = (unpack[d] for d in divmod(number, 10))
    f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]
    out = []
    for own, partner, cell, side, middle, part in ((X, Y, "L", "T", "TM", "P"), (Y, X, "R", "O", "OM", "NP")):
        crosses = own["Q"] > partner["P"]
        out.append({**({"M": f32(partner[part] + own[middle])} if crosses else {}), cell: f32(partner[part] + own[side])})
    return tuple(out)


# ------------------------------------------------------------------------------------------------ the decals on the two bodies
LO_BODY, HI_BODY = "o3c113", "o3c114"
#: lo_body, then hi_body: every number decal's block of points and its texture coordinates, the game's and the straight ones, as the scene
#: stores them (zlib, base85; made by tools/b82_numbers/number_decals.py). The sleeves' are not among them.
DECAL_TABLE = (
    'c-pmA2~?9;8VzKDTD1~Xlq4j<3J4UGvV`JNXs0^bs;#ZHYNs<IMS)s`sHkUJz$gNupoM~ykcH$g?pv@56%mw>KmrKJ7M6rXl3!6l2?<G<_rl'
    '2;&dhkK9z8k#<L4dnefPWX-piYVDRQvKgraNFP}5pdyospYYzo&N;CB(X^LLW&@vjz!lS?SE+Ml&#Bm8)3$i{t|i|jC`v+PSW4^EEoM|!*K4'
    'Tq^1wp!KmaA<6(1othrt!JNl<I`<VGqLw@4|&TS`TUQ`U4@Y@elBi>XUNC+3uor?m#IHfqr>R1l8{PRq0)E5_cZ*!@YdSn1yQc;uCTrb2jf)'
    '1mI9m?wdLA*W`#*_oQDn=iD(Hwj}%#GPhs)9_?L+PAQz*>=o#|{bCjtV{RTYNIu&eK<41Zuz)3{Yz;~a33VI`)ci8xWHXKYHmbmN*C(&nQm*'
    '=})*@?^)weAzcPu^}`e614-C%<fAU@4eCLX!d3?a8|h(MdKo9|qBaW0H=h*w|=rH$tev9S%fHs_LiS&Y`}imH1NpI^4q{mHN0URTVQ7|Fqt='
    '5^qv(eYyjelNd9YmKZmZntDTT@agroU2sF6ni@Bf2KI9jCw5}h{T7a-1U_Le0Ub_K`>Up@;Lbx_6n-;!`vz~taWqAXD-EFqe;A~}K{PQ*yA4'
    'sv5Ye)rM{sU!mNwqB(nL3TXd!=ljm{_$Fp-_8)-h8iW(`Z^02X{k-u2q$3AxNQ$C_7|i_u`fWr-2)c$g;lib{rEY;0hUcZd!cg2uUj{Lzv}X'
    'H2I}8#TdC&YBX9hm7$L<_`)qp&II=6r-(L&fC&@mKWHX&s9>taC7#GL$;|z2v3z;OELtLHaK(dZ|${t82SLR?XR8kXhL@!?ZpS*4~%HO93&e'
    'VeKgTlr594K950|zW853Oix9q=inObz)Ug~^QHDq~A`!FEW?=Yz+xx>&w*A9f`ttgA^)Irm!uAb!4L|M4>FXN~vq|mWG2ho))RNFLg=fy6!V'
    '|UZm>;fUBVMW~gpGu&2Ih7;S2>$7=r93`4p)L_MsHnjYya2SC_Fra81>J+=<pSrdHoQ>R%JcFG+y9^Y*og%w*x$UbrAwl4Utw+R#E%_KUvyL'
    '?R5R8qYT@X;|8;X?wHnK&NDk1q+>;B3F@L3qwBbCty_5OTaWN?YDXH|EyByikXy?G3~g8KM0`n`oZ%^Ck2M+Mut6Assb;ho?KZ`ZyN$s!Dn^'
    's_#prkeM6y*$69J|y{IDFR)L9Whem)}px#x!mu$l?(KL<Z~nuPp<S<|`RE-Y@qZ~ZPOsjG-D@A>lXyB41p5yA;Ss%RD^6YS>LS!;_BAL>aet'
    'k2>`&N`I;HSxtf&ocX&?*pASfyY|sP(G~D@A4h-<vpLNnQC!6-@?FVupZEy2J2ClN$<-F!o&wu1ukS=P7A~|Ve1)^z-Z#@^Za+Jb_*|O2rR;'
    '8;Q3h9=PEDD&Io=#VJ~>wPO##*lm`1(1;z(7VIi7@U_X-u5yb`kllW?$-)CND_5wVv1kW9drWoeQy)s#_OCSdJ-~dhA4$SH^3^E20BVzn&!2'
    'fZf@xMJE-)9g_?`RYCC>w=^^da{=?>FK3^DpRmNB7^}Td(v~E)fL@mx$IY9o^rY=gR;;daYi&TQ45v+g={uGQL-*`ybDz2^*EiMYbI!qFsF*'
    '^bb7L-fzP5vmF22^L1z^I>G%6p#M!;1>4=}8G9=&j$;y1>6=|CjxX<dZqL~s$ea#ei1$=?S(NO7W8kc{BZUt@WmrFs(=)q=y}<FsJYQ+rV<L'
    'e6NxHFO)LN&94Qo*8iyU9x^SP*<MSq1B2Ks^9-`4s87S1O}8ak7@F@&I-jLsz2!`+yxxc5U!8A}{rpXVcc?pZi;C5+*lfX?>xw5h}vrcBs)o'
    'DH}GgyXC@To3<_^AEYnAOu~-K{TC7k%kM&5D`9TjpM6%{)tIuDgasv1ANwu!5u&2<X#t&VV7<U>@f#3>THh*=O5&ENo{0nW!Lj5vRLi`z6vO'
    'bNood4`kq`$$>5&nu9m>h74~XL1m^<#W2bZMD>P3|o^U6)F=9wlF+&+OnaJham&I+o=07rp8SO>-B4W$qwuiixjspI2a(Cf&7k{9nbL33EA5'
    'ao4BQyihBHq_^t8+B%lQj6wQl3&;Yh#7*#t7?sa<ERf*i%XN7z*z%JY}^@^-?L7KS!$PmGIf5ZG~?GC3W+!5W~q#0aGwd{$<T#8B^c{9&4Rj'
    'Y*=F_eI~%E=h+G7O1-2s{!%HNccFA9H<nA0g(ZdpCHamdc)D4X)T>)zNb+9bW#Z!baPoOPxORj28Jy#s)sm>>1j7$Wwl-lw^xz#ySt+(QsO1'
    '(#BM~tv>AuGgTqgcLt;3*{whAvFJ$f=dCH=r9hpXS;o7Pc%^huFjTTbE*pd=<x(oMa|=e{>?!A+nfCQ#B2prnbN%#7Tlke4-GBc1F{mH28#b'
    'y~cIDSCT|a(=o>JX>kSk(mPf(}Tl;P#i?FBPqcUoeU9$2Kj-xujjXL*UFwsbERlL<j<vQDqqi=Bh60i1xlKj6)Gw8iSLM;SAr+xQeAVn#<zw'
    'kP)L~qaTVMtluqsyoeaC!+Q1%PkY-`l<=)I1L_S4sRhCuGJXK!#PF}_7+m$|5A5=LC@klA>)~R0h?9)rDmR9ZR8x<W=G>iVKs2Ap;Kcna9qw'
    'ZYqc!VSuA<N`>wfGT=A%wKi`Pwr^-bmIeVL<_8|663W#Ev^~YC?;{+!%rGWG%8ke{~`JeQ_UE#FG0UOog!^6!k{mrAE6qdS6HU6*Oc}{#Kn#'
    'chF%CWt22S7fG6fS=snU(>?J&o0`NvzdSk-k=-nA6FWDY%&EGU*-|IIEgsEm5c@Us-E9!>%xO7ZnbWFml;_GrL;=DOQKP(7TdF<x-dy*&?la'
    '{a<Z(?D!a=q@D|*)Lteso*Y^Gf1e7C8$StUNwq7nyYb!I(20Z(nk-Tl8-v@TY{_d`Jae{bq;P>HwvVm_wI4n<jVrosm?7Wg16ImF-S9qk_NJ'
    '}9Sw39chFWQI<rgZO2-LHQcW&wy`<;Ev$iiks!8=J5LCWp@PU>-tK|1zBZf^4_xhHN4x$E29Lv1(D!$Sm>$96h$eni+1<10pDu+GLHdoKN8J'
    '=AIYm-23RM_cOrjtE`A12nOeE$j=VX&E~0`dD3P__WD4SMEw3IfmnqguYNhZm;Kx`1@v`Jp(c-@U@V$m|&_SkqtImoW^8E|x&ojoKy@5S(u5'
    'ST%6>}2uMc@|c>v9m>P&F<bD*F{OMv{uALayg^#dLm_&bBzGtqa?2t&Jdys2nP+e~=pmZm5MXm@!vt#;bGWOu-M}vDP`14{K;#F1|v>WOL5t'
    '!^ulIaHWHFFQ);lS*&sWLKXwFD?k>wh;=EAfoaAzGNgfjyvB_2NdNE%<Yju7xN{T8n9tLvri(31C3FZnBS6ON@3i8$l-7c6V#oq_1vFzJnnf'
    '(L{sapmiVsk{V#e@lme&kcGX()4XWp)cJJV|>_d3CXT^JbHWAM2d^Q%NC`HB}Wh|fEK9LnuN3MGY-=VgpuAwnp%d+OCX!`NI3gPg5<6B&agK'
    'R;szn#)>Y#z>Dfiv1gV8ydy2+1Iip+0V<EAq59fC}75XqC250C0CJ7=!O)9<Tsr$B=Ykz=61Pry-US=bv}|+(lNfhV3a?~|Nj~D4#hmC*6pd'
    'M)QSM}JCP9buevvpF$>A|7;Cmzv&Nb&)~s1ADFHr<;0gs50(hEC4n{<$Z*rBhJ)K6_5i|yQDrR!7OwOChxiUF#Mvttv_-A`-dTUVT`b_v9*H'
    'NzA<O*vuIsLQMY-{~!Axi(4{9+k{ul`ErA^{9kG6mM}s@bp}o&G8L<uk@zK(pw3m1XixfQO6ucHmZbA$hx@J4uDH4=Q7*lI9;)VXj$ji5tkT'
    'FJp?2U9s@e*zr?`dxuKgdF-PjgXwU`uGOLKB;aqb)rw>OVc5TnVIOo22hpgKwizxaLqv8#QRG+4n8<2}>SAyo6aqd^R>GYm$>d%alVKMX2KM'
    '+j7N4s8')

#: The back's L and R patches ended in a slanting edge that cut the lowest outer corner off the widest pairs (74, 44; a point of NUMBER_L and R
#: and of their NECKROLL4_ copies): (point, its place and bone selector in the game, the same here, as the scene stores them). It slides half way
#: down the jersey's own flat side and 3 mm out, so the patch lies above the cloth everywhere, and bends with both spine joints alike like the
#: cloth there. The patch now reaches 0.68 of a texture from the middle down to the digits' feet, not 0.60.
DECAL_POINTS = {
    "o3c113": tuple((point, (x, 8683, -3553, 3), (new, 7492, -3108, 78)) for point, x, new in
                    ((4637, 3912, 3932), (4667, -3912, -3932), (4779, 3912, 3932), (4809, -3912, -3932))),
    "o3c114": tuple((point, (x, 10443, -3710, 72), (new, 9198, -3245, 156)) for point, x, new in
                    ((7011, 4091, 4113), (7051, -4091, -4113), (7167, 4091, 4113), (7207, -4091, -4113)))}


def _decal_rows(_cache={}):
    """{scene key: [(first point, (n, 2) the game's coordinates, (n, 2) the straight ones)]}"""
    if not _cache:
        import base64
        import zlib
        import numpy as np
        raw, at = zlib.decompress(base64.b85decode(DECAL_TABLE)), 0
        for key in (LO_BODY, HI_BODY):
            count, = struct.unpack_from("<H", raw, at); at += 2; rows = []
            for _ in range(count):
                first, n = struct.unpack_from("<2H", raw, at); at += 4
                four = np.frombuffer(raw, "<i2", 4 * n, at).reshape(4, n).T; at += 8 * n
                rows.append((first, four[:, :2], four[:, 2:]))
            _cache[key] = rows
        if at != len(raw):
            raise ValueError("the number decal table does not read")
    return _cache


def _decal_lanes(key, decoded):
    """(a writable copy of the scene, its texture coordinate lane, its points and their bone selectors as arrays on that copy)"""
    import numpy as np
    from . import nfl2k5_hair_styles as hair
    lay = hair.layout(key, decoded); buffer = bytearray(decoded)
    (points, step), (at, stride) = lay.streams[:2]
    return (buffer, np.ndarray((lay.vertex_count, 2), "<i2", buffer, at, (stride, 2)),
            np.ndarray((lay.vertex_count, 3), "<i2", buffer, points, (step, 2)),
            np.ndarray(lay.vertex_count, "<i2", buffer, at + 4, (stride,)))


def decal_state(key, decoded):
    """"game", "straight" or "foreign" (somebody else's coordinates) for a body scene; "none" for any other scene."""
    if key not in _decal_rows():
        return "none"
    _buffer, lane, points, bones = _decal_lanes(key, decoded); found = set()
    for first, old, new in _decal_rows()[key]:
        now = lane[first:first + len(old)]
        found.add("game" if (now == old).all() else "straight" if (now == new).all() else "foreign")
    for index, old, new in DECAL_POINTS[key]:
        now = (*(int(v) for v in points[index]), int(bones[index]))
        found.add("game" if now == old else "straight" if now == new else "foreign")
    return found.pop() if len(found) == 1 else "foreign"


def _with_decals(key, decoded, wanted):
    state = decal_state(key, decoded)
    if state in ("none", "foreign") or state == wanted:
        return bytes(decoded)
    buffer, lane, points, bones = _decal_lanes(key, decoded)
    for first, old, new in _decal_rows()[key]:
        lane[first:first + len(old)] = new if wanted == "straight" else old
    for index, old, new in DECAL_POINTS[key]:
        *points[index], bones[index] = new if wanted == "straight" else old
    return bytes(buffer)


def straight_decals(key, decoded):
    """The body scene with straight number decals (GEOMETRY holds for it). Somebody else's coordinates stay as they are."""
    return _with_decals(key, decoded, "straight")


def game_decals(key, decoded):
    """The body scene with the game's own number decals again, byte for byte."""
    return _with_decals(key, decoded, "game")


def _state(payload):
    """"retail", "centre" (the centre routine), or an older one: "spacing" (kits' own shifts), "both" (and every 1
    closer) or "beta80" (every 1 closer, no shifts)."""
    image = XbeImage(payload)
    section = image.section(BLOCK_VA, BLOCK_SIZE)
    if section is None or section.name != ".text":  # a synthetic or foreign image reads "foreign", never a crash
        raise ValueError("Number binder is not in the expected code section")
    for va, size in GUARDS:
        raw = image.read(va, size)
        if raw[0] != 0xE8 or va + 5 + struct.unpack_from("<i", raw, 1)[0] != SELECTOR_VA:
            raise ValueError(f"Number selector caller changed at {va:#x}; rebuild from a supported base")
    block = image.read(BLOCK_VA, BLOCK_SIZE)
    digest = hashlib.sha256(block).hexdigest()
    found = {CENTRE_BLOCK: "centre", SPACING_BLOCK: "spacing", APPLIED_BLOCK: "both"}.get(block) or {RETAIL_SHA256: "retail", BETA80_SHA256: "beta80"}.get(digest)
    if found is None:
        raise ValueError("Foreign number binder; rebuild from a supported base")
    return found


def state(payload):
    """The routine at 0x8E8D0: retail, centre, spacing, both, beta80 or foreign."""
    try:
        return _state(payload)
    except (ValueError, TypeError, IndexError, struct.error):
        return "foreign"


def status(payload):
    """The option (number_kerning; today the centre routine): retail (off), applied (the centre routine or an older
    "kern the 1") or foreign."""
    found = state(payload)
    return "foreign" if found == "foreign" else "applied" if found in ("centre", "both", "beta80") else "retail"


def spacing_status(payload):
    """Does the game read what the digit textures carry? retail (not read), applied (read) or foreign."""
    found = state(payload)
    return "foreign" if found == "foreign" else "applied" if found in ("centre", "both", "spacing") else "retail"


def verify(payload, *, enabled=True):
    if type(enabled) is not bool or (_state(payload) in ("centre", "both", "beta80")) != enabled:
        raise ValueError("Number centring does not match the requested option")
    centred = _state(payload) == "centre"
    return dict(state="applied" if enabled else "retail", enabled=enabled, routine=_state(payload),
                kern_texture_u=KERN if enabled and not centred else 0.0,
                label="EXPERIMENTAL / UNWITNESSED", runtime_witnessed=False)


def _write(payload, block):
    image = XbeImage(payload)
    result = bytearray(payload)
    at = image.offset(BLOCK_VA, BLOCK_SIZE)
    result[at:at + BLOCK_SIZE] = block
    header = image.section(BLOCK_VA).header
    for section in _sections(result):
        if section.header_offset == header:
            result[section.header_offset + 36:section.header_offset + 56] = section_digest(result, section)
    result = bytes(result)
    return result, dict(changed_bytes=sum(a != b for a, b in zip(payload, result)),
                        edits=[dict(va=hex(BLOCK_VA), size=BLOCK_SIZE)] if result != payload else [])


def apply(payload, *, enabled=True):
    """Writes the centre routine (an older routine is brought up to date in place)."""
    if type(enabled) is not bool:
        raise ValueError("Number kerning must be Off or On")
    if not enabled:
        if _state(payload) in ("centre", "both", "beta80"):
            raise ValueError("Number kerning cannot restore the retail routine; rebuild from the original source")
        return payload, dict(verify(payload, enabled=False), changed_bytes=0, edits=[])
    _state(payload)
    result, note = _write(payload, CENTRE_BLOCK)
    return result, dict(verify(result, enabled=True), **note)


def apply_spacing(payload):
    """Lets the game read what kits carry in their own digits: the centre routine."""
    _state(payload)
    result, note = _write(payload, CENTRE_BLOCK)
    if spacing_status(result) != "applied":
        raise ValueError("The number spacing was not written")
    return result, dict(state="applied", routine="centre", label="EXPERIMENTAL / UNWITNESSED", runtime_witnessed=False, **note)


def reservations(payload):
    if _state(payload) == "retail":
        raise ValueError("The number routine is the retail one")
    return [dict(owner=OWNER, start=hex(BLOCK_VA), end=hex(BLOCK_VA + BLOCK_SIZE), size=BLOCK_SIZE,
                 basis="pinned live routine rewritten in place: number binder and selector with the jersey 1 kern")]
