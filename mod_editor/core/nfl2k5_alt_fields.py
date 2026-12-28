"""Alternate field art per selected home uniform (W3): table-driven XBE hook + uniform-package field TXTRs.

How it works:
* Retail's field setup at 0x9C5DE..0x9C669 swaps ``center_logo`` and ``endzone_{N,S}_{L,M,R}`` on the loaded
  ``field`` SCNE (``[0xA87334]``) from standalone ``TXTR`` chunks across loaded packages via ``0x449E0``.
* Immediately after ``playoff_logo`` visibility (0x9C6E1, outside ``nfl2k5_team_logo_swap``'s guard
  0x9C5DE..0x9C6B9), this owner hooks ``mov ebx, [0xA87334]`` (6 B) to its fixed RWX page ``0x1544000``
  (``s47art_alt_field`` in ``nfl2k5_xbe_space.POST_SPAN_PAGES``).
* The cave checks:
  1. ``[0xE5FF80]`` (game mode) is in 4..7 (Quick Game / Exhibition / Franchise / Playoffs — never Practice 0..3
     and never ESPN 25th Anniversary mode 8);
  2. Each 12-byte rule ``(venue[4], team[4], slot)`` in its embedded table (at ``page + 0x200``, up to 32 rules)
     against the loaded stadium bundle name ``[0xB306D0]`` (UTF-16, e.g. ``L"s19dd.iff"``), the loaded home
     uniform bundle name ``[0xB30710]`` (UTF-16, e.g. ``L"19h7.iff"``), and the selected home uniform slot
     ``[0xE60210]`` (0..14).
  3. On a match, for each of the seven field material pairs ``(center_logo -> alt_center_logo,
     endzone_N_L -> alt_endzone_N_L, ..., endzone_S_R -> alt_endzone_S_R)``, if both the field SCNE material
     and a loaded ``TXTR`` of the ``alt_*`` name exist (carried inside the alternate uniform's IFF package),
     it binds ``[mat + 0x30] = txtr``.
* Because the ``alt_*`` TXTRs live inside the alternate uniform package (e.g. ``19H7.IFF`` / ``19A7.IFF`` for
  the Jets White Out) and the cave requires BOTH the club's own venue AND its home uniform slot, away teams,
  neutral-site games (Super Bowl / Pro Bowl), and standard uniforms are never affected, and heap cost is zero
  except when an alternate-field uniform is actually selected.
"""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_xbe_space as space
from .nfl2k5_bump_strength import _sections, section_digest
from .nfl2k5_cave_oracle import XbeImage
from .nfl2k5_draft_ai import _Asm

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_alt_fields"
RULES_PATH = DATA_DIR / "rules.json"
SCHEMA = "nfl2k5_alt_fields/v1"

OWNER = "s47art_alt_field"
BUILD_CAPTION = "Alternate field art per selected uniform"
HELP_TEXT = (
    "Table-driven alternate field textures tied to the home club's selected uniform at its own stadium "
    "(for example, the Jets White Out midfield logo when New York wears its White Out uniform at MetLife "
    "Stadium, keeping the standard green oval with every other uniform)."
)

PAGE_VA = 0x1544000
CODE_SIZE = 0x1000
REQUESTS = ((OWNER, "code", CODE_SIZE, CODE_SIZE),)

# Hook at 0x9C6E1: `mov ebx, dword ptr [0xa87334]` (6 bytes), right after playoff_logo hide/unhide
# and completely outside nfl2k5_team_logo_swap's guard (0x9C5DE..0x9C6B9).
HOOK_VA = 0x9C6E1
HOOK_RETAIL = bytes.fromhex("8b1d3473a800")
RESUME_VA = HOOK_VA + len(HOOK_RETAIL)  # 0x9C6E7

# Retail addresses (USA default.xbe, pinned by GUARDS)
FIELD_SCNE_VA = 0xA87334
GAME_MODE_VA = 0xE5FF80
HOME_SLOT_VA = 0xE60210
STADIUM_NAME_VA = 0xB306D0    # UTF-16 stadium bundle filename, e.g. L"s19dd.iff"
HOME_UNIF_NAME_VA = 0xB30710  # UTF-16 home uniform bundle filename, e.g. L"19h7.iff"
FN_WCSEQ_VA = 0x30C40         # fastcall(ecx, edx) -> eax 1 if equal else 0
FN_FIND_RES_VA = 0x449E0      # fastcall(ecx=0, edx='TXTR', [esp+4]=utf16_name) -> eax TXTR* or 0

# Retail UTF-16 field material name strings (identical to 0x4F0090 table)
FIELD_MAT_VAS = (
    ("alt_center_logo", 0xE66350),   # L"center_logo"
    ("alt_endzone_N_L", 0xE66368),   # L"endzone_N_L"
    ("alt_endzone_N_M", 0xE663A8),   # L"endzone_N_M"
    ("alt_endzone_N_R", 0xE663EC),   # L"endzone_N_R"
    ("alt_endzone_S_L", 0xE6642C),   # L"endzone_S_L"
    ("alt_endzone_S_M", 0xE6646C),   # L"endzone_S_M"
    ("alt_endzone_S_R", 0xE664B0),   # L"endzone_S_R"
)
VALID_ALT_TXTRS = frozenset(name for name, _va in FIELD_MAT_VAS)

RULES_OFFSET = 0x200      # up to 32 rules x 12 bytes = 384 bytes (0x200..0x380), null-terminated
PAIRS_OFFSET = 0x400      # 7 pairs x 8 bytes = 56 bytes (mat_va, alt_txtr_va), null-terminated
STRINGS_OFFSET = 0x480    # UTF-16LE NUL-terminated alt_* texture names
MAX_RULES = 32

GUARDS = (
    (0x9C6C0, 0x38, "d69ea86d388f0e002b0589b4aa80cd3bcae389b5f56dad83e2c66ed0eb3c9aa7"),
    (0x30C40, 0x25, "dd3d52cc45c43dc86d8db7220d777346237b324dd9a00dce35c9de3362bbfdee"),
)


class AltFieldsError(ValueError):
    pass


def require(ok: object, message: str) -> None:
    if not ok:
        raise AltFieldsError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rules(path: Path | None = None) -> list[dict]:
    doc = json.loads((path or RULES_PATH).read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA, "unknown alt fields schema")
    items = doc.get("rules", [])
    require(isinstance(items, list) and len(items) <= MAX_RULES, "invalid alt fields rules list")
    for r in items:
        require(isinstance(r.get("venue"), str) and len(r["venue"]) == 3 and r["venue"].isascii(),
                f"invalid venue code in rule {r!r}")
        require(isinstance(r.get("team"), str) and len(r["team"]) == 2 and r["team"].isascii(),
                f"invalid team code in rule {r!r}")
        require(isinstance(r.get("slot"), int) and 0 <= r["slot"] <= 14, f"invalid slot in rule {r!r}")
        require(isinstance(r.get("textures"), dict) and r["textures"], f"rule {r!r} has no textures")
        for tname in r["textures"]:
            require(tname in VALID_ALT_TXTRS, f"unsupported alt field texture name {tname!r}")
    return items


def _imm(v: int) -> str:
    return struct.pack("<I", v & 0xFFFFFFFF).hex()


def _pack_rules(rule_list: list[dict]) -> bytes:
    """Encode rules as 12-byte records: venue[4] (lowercase ASCII), team[4] (lowercase ASCII), uint32 slot."""
    out = bytearray()
    for r in rule_list:
        v = r["venue"].lower().encode("ascii").ljust(4, b"\x00")
        t = r["team"].lower().encode("ascii").ljust(4, b"\x00")
        out += struct.pack("<4s4sI", v, t, int(r["slot"]))
    out += bytes(12)  # zero terminator
    return bytes(out)


def code_for(code_va: int = PAGE_VA, rule_list: list[dict] | None = None) -> bytes:
    """Assemble the 4 KB RWX page: hook cave + rule table + 7-pair alt-texture table + UTF-16 names."""
    require(code_va % CODE_SIZE == 0, "alt field page must be page-aligned")
    rule_list = rules() if rule_list is None else rule_list
    require(len(rule_list) <= MAX_RULES, "too many alt field rules")

    # Layout strings and pairs
    str_blob = bytearray()
    pair_blob = bytearray()
    for alt_name, mat_va in FIELD_MAT_VAS:
        str_va = code_va + STRINGS_OFFSET + len(str_blob)
        str_blob += (alt_name + "\0").encode("utf-16le")
        if len(str_blob) % 4:
            str_blob += bytes(4 - (len(str_blob) % 4))
        pair_blob += struct.pack("<II", mat_va, str_va)
    pair_blob += struct.pack("<II", 0, 0)  # terminator

    rule_blob = _pack_rules(rule_list)
    rules_va = code_va + RULES_OFFSET
    pairs_va = code_va + PAIRS_OFFSET

    a = _Asm(code_va)
    a.b("9c60")                                    # pushfd; pushad
    # 1. Check game_mode in 4..7 (Quick Game / Franchise / Playoffs; skip Practice 0..3 and Anniversary 8)
    a.b("a1" + _imm(GAME_MODE_VA))                 # mov eax, [0xE5FF80]
    a.b("83e804")                                  # sub eax, 4
    a.b("83f803")                                  # cmp eax, 3
    a.j32("0f87", "done")                          # ja done (unsigned: covers <4 and >7)
    # 2. Check field SCNE pointer is non-null
    a.b("a1" + _imm(FIELD_SCNE_VA))                # mov eax, [0xA87334]
    a.b("85c0")                                    # test eax, eax
    a.j32("0f84", "done")                          # jz done
    # 3. Walk rule table at rules_va (12 bytes per entry, venue[0]==0 terminates)
    a.b("be" + _imm(rules_va))                     # mov esi, rules_va
    a.label("next_rule")
    a.b("0fb606")                                  # movzx eax, byte [esi]
    a.b("85c0")                                    # test eax, eax
    a.j32("0f84", "done")                          # jz done (no rule matched)
    # Check home uniform slot [0xE60210] == rule.slot ([esi+8])
    a.b("a1" + _imm(HOME_SLOT_VA))                 # mov eax, [0xE60210]
    a.b("3b4608")                                  # cmp eax, [esi+8]
    a.j32("0f85", "rule_skip")                     # jne rule_skip
    # Check 3 UTF-16 chars of STADIUM_NAME_VA against rule.venue[0..2] (lowercase)
    for k in range(3):
        a.b("0fb705" + _imm(STADIUM_NAME_VA + 2 * k))  # movzx eax, word [STADIUM_NAME_VA + 2*k]
        a.b("83c820")                              # or eax, 0x20 (ASCII lowercase; digits 0x30..0x39 -> 0x30..0x39!)
        a.b("0fb64e" + f"{k:02x}")                 # movzx ecx, byte [esi + k]
        a.b("83c920")                              # or ecx, 0x20
        a.b("39c8")                                # cmp eax, ecx
        a.j32("0f85", "rule_skip")
    # Check 2 UTF-16 chars of HOME_UNIF_NAME_VA against rule.team[0..1] (lowercase)
    for k in range(2):
        a.b("0fb705" + _imm(HOME_UNIF_NAME_VA + 2 * k))
        a.b("83c820")
        a.b("0fb64e" + f"{4 + k:02x}")
        a.b("83c920")
        a.b("39c8")
        a.j32("0f85", "rule_skip")
    a.j8("eb", "matched")
    a.label("rule_skip")
    a.b("83c60c")                                  # add esi, 12
    a.j32("e9", "next_rule")

    # 4. Matched! Walk pairs at pairs_va (mat_va, alt_txtr_va) until mat_va == 0
    a.label("matched")
    a.b("bd" + _imm(pairs_va))                     # mov ebp, pairs_va
    a.label("next_pair")
    a.b("8b4500")                                  # mov eax, [ebp+0] (mat_name_va)
    a.b("85c0")
    a.j32("0f84", "done")                          # jz done
    # Look up TXTR first via 0x449E0(ecx=0, edx='TXTR', push alt_txtr_va)
    a.b("ff7504")                                  # push dword [ebp+4]
    a.b("ba54585452")                              # mov edx, 0x52545854 ('TXTR')
    a.b("31c9")                                    # xor ecx, ecx
    a.call(FN_FIND_RES_VA)                         # returns eax = TXTR* or 0 (callee cleans 4 B)
    a.b("85c0")
    a.j8("74", "pair_step")                        # if no alt_* TXTR loaded, skip material search
    a.b("89c3")                                    # mov ebx, eax (save TXTR*)
    # Search field SCNE [0xA87334] materials (count at +0x1C, array ptr at +0x20, stride 0x80, name ptr at +0)
    a.b("a1" + _imm(FIELD_SCNE_VA))                # mov eax, [0xA87334]
    a.b("8b781c")                                  # mov edi, [eax+0x1c] (count)
    a.b("85ff")
    a.j8("7e", "pair_step")                        # jle pair_step
    a.b("8b7020")                                  # mov esi, [eax+0x20] (mat array)
    a.b("85f6")
    a.j8("74", "pair_step")
    a.label("mat_loop")
    a.b("8b0e")                                    # mov ecx, [esi] (mat name)
    a.b("8b5500")                                  # mov edx, [ebp+0] (target mat name)
    a.call(FN_WCSEQ_VA)                            # fastcall(ecx, edx) -> eax 1 if equal
    a.b("85c0")
    a.j8("75", "mat_found")
    a.b("81c680000000")                            # add esi, 0x80
    a.b("4f")                                      # dec edi
    a.j8("75", "mat_loop")
    a.j8("eb", "pair_step")
    a.label("mat_found")
    a.b("895e30")                                  # mov [esi+0x30], ebx (bind alt TXTR!)
    a.label("pair_step")
    a.b("83c508")                                  # add ebp, 8
    a.j8("eb", "next_pair")

    a.label("done")
    a.b("619d")                                    # popad; popfd
    a.b("8b1d" + _imm(FIELD_SCNE_VA))              # displaced: mov ebx, [0xA87334]
    a.jmp_abs(RESUME_VA)

    body = a.assemble()
    require(len(body) <= RULES_OFFSET, f"alt field cave is {len(body)} bytes > {RULES_OFFSET}")
    require(RULES_OFFSET + len(rule_blob) <= PAIRS_OFFSET, "alt field rule table overflows pairs offset")
    require(PAIRS_OFFSET + len(pair_blob) <= STRINGS_OFFSET, "alt field pairs table overflows strings offset")
    require(STRINGS_OFFSET + len(str_blob) <= CODE_SIZE, "alt field strings overflow page")

    page = bytearray(b"\xcc" * CODE_SIZE)
    page[0:len(body)] = body
    page[RULES_OFFSET:RULES_OFFSET + len(rule_blob)] = rule_blob
    page[PAIRS_OFFSET:PAIRS_OFFSET + len(pair_blob)] = pair_blob
    page[STRINGS_OFFSET:STRINGS_OFFSET + len(str_blob)] = str_blob
    return bytes(page)


def sites(code_va: int = PAGE_VA) -> list[tuple[str, int, bytes, bytes]]:
    jmp = (b"\xe9" + struct.pack("<i", code_va - HOOK_VA - 5)).ljust(len(HOOK_RETAIL), b"\x90")
    return [("s47art_alt_field_hook", HOOK_VA, HOOK_RETAIL, jmp)]


def allocation(payload: bytes) -> dict | None:
    if space.status(payload) != "applied":
        return None
    rows = [r for r in space.layout(payload)["allocations"] if r["owner"] == OWNER]
    if not rows:
        return None
    require(len(rows) == 1 and rows[0]["va"] == PAGE_VA and rows[0]["size"] == CODE_SIZE,
            "foreign alt field allocation geometry")
    return rows[0]


def _recognize(payload: bytes, rule_list: list[dict] | None = None) -> str:
    image = XbeImage(payload)
    owned = allocation(payload)
    edits = sites(owned["va"] if owned else PAGE_VA)
    site_states = set()
    for _name, va, before, after in edits:
        raw = image.read(va, len(before))
        site_states.add("retail" if raw == before else "applied" if owned and raw == after else "foreign")
    if owned is not None:
        raw = image.read(owned["va"], CODE_SIZE)
        code_state = ("retail" if raw == b"\xcc" * CODE_SIZE
                      else "applied" if raw == code_for(owned["va"], rule_list)
                      else "foreign")
    else:
        code_state = "retail"
    if site_states == {"retail"} and code_state == "retail":
        state = "retail"
    elif site_states == {"applied"} and code_state == "applied":
        state = "applied"
    else:
        raise AltFieldsError("foreign or mixed alt field site/code")
    for va, size, digest in GUARDS:
        blob = bytearray(image.read(va, size))
        for _name, at, before, _after in edits:
            if va <= at and at + len(before) <= va + size:
                blob[at - va:at - va + len(before)] = before
        require(sha(bytes(blob)) == digest, f"foreign alt field prerequisite at {va:#x}")
    return state


def status(payload: bytes, rule_list: list[dict] | None = None) -> str:
    try:
        return _recognize(payload, rule_list)
    except Exception:
        return "foreign"


def apply_xbe(payload: bytes, rule_list: list[dict] | None = None) -> tuple[bytes, dict]:
    state = _recognize(payload, rule_list)
    if state == "applied":
        return payload, dict(owner=OWNER, status="already_applied", changed_bytes=0, va=hex(PAGE_VA))
    before = payload
    if allocation(payload) is None:
        if space.status(payload) == "retail":
            payload, _ = space.apply(payload, REQUESTS, scaleout=True)
        else:
            require(space.is_scaleout(payload), "alt field hook needs the scale-out allocator")
            payload, _ = space.extend_scaleout(payload, REQUESTS)
    code_va = allocation(payload)["va"]
    payload, _ = space.install_code(payload, OWNER, code_for(code_va, rule_list))
    edits = sites(code_va)
    image = XbeImage(payload)
    buf = bytearray(payload)
    for _, va, old, new in edits:
        off = image.offset(va, len(old))
        require(bytes(buf[off:off + len(old)]) == old, f"alt field hook {va:#x} is not retail")
        buf[off:off + len(old)] = new
    for section in _sections(buf):
        buf[section.header_offset + 36:section.header_offset + 56] = section_digest(buf, section)
    result = bytes(buf)
    require(status(result, rule_list) == "applied", "alt field XBE read-back failed")
    return result, dict(
        owner=OWNER,
        status="applied",
        va=hex(code_va),
        changed_bytes=sum(a != b for a, b in zip(before, result)) + abs(len(result) - len(before)),
        rules=len(rules() if rule_list is None else rule_list),
    )


def compile_field_txtr(name: str, rgba: np.ndarray, template_span: bytes) -> bytes:
    """Compile an uncompressed swizzled P8 TXTR chunk (full mip chain, one palette) named ``name``,
    cloned from a uniform package's existing P8 TXTR template (e.g. its ``logo`` chunk)."""
    from tools import nfl_txtr as tx
    from . import nfl2k5_stadium_texture_writer as stw

    arr = np.ascontiguousarray(rgba, dtype=np.uint8)
    h, w = arr.shape[:2]
    require(w & (w - 1) == 0 and h & (h - 1) == 0 and 16 <= w <= 512 and 16 <= h <= 512,
            f"{name}: dimensions {w}x{h} must be powers of two")
    chunk = tx.parse_chunks(bytes(template_span), allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(bytes(template_span), chunk)
    tinfo = tx.parse_texture(decoded, chunk)
    require(tinfo.format_name == "P8", "template TXTR must be P8")

    # Build system header (128 bytes) with updated UTF-16 name and P8 mip/size descriptor
    system = bytearray(128)
    system[:32] = decoded[:32]
    raw_name = (name + "\0").encode("utf-16le")
    desc_at = (32 + len(raw_name) + 3) & ~3
    require(desc_at + 20 <= 128, f"{name}: name too long for 128-byte TXTR header")
    desc = bytearray(decoded[tinfo.descriptor_offset:tinfo.descriptor_offset + 20])
    levels = 1
    while (w >> levels) >= 8 and (h >> levels) >= 8 and levels < 8:
        levels += 1
    dims = stw._mip_dimensions(w, h, levels)
    mips = stw._generate_dynamic_mips(arr.tobytes(), dims)
    palette, linear, _quality = stw.quantize_levels(mips, 256)
    swizzled = b"".join(stw.swizzle_2d(indices, lvl.width, lvl.height, 1) for lvl, indices in zip(mips, linear))
    pal_bytes = stw.palette_bytes(palette)

    low_fmt = struct.unpack_from("<I", desc, 0x0C)[0] & 0xFF
    fmt = low_fmt | (0x0B << 8) | (levels << 16) | ((w.bit_length() - 1) << 20) | ((h.bit_length() - 1) << 24)
    struct.pack_into("<I", desc, 0x04, 0)              # pixel_offset = 0
    struct.pack_into("<I", desc, 0x08, len(swizzled))  # palette_offset = end of swizzled mips
    struct.pack_into("<I", desc, 0x0C, fmt)
    system[32:32 + len(raw_name)] = raw_name
    system[desc_at:desc_at + 20] = desc
    struct.pack_into("<i", system, 0x10, 32 - 0x10 + 1)
    struct.pack_into("<i", system, 0x14, desc_at - 0x14 + 1)

    body = bytes(system) + swizzled + pal_bytes
    raw = struct.pack("<4s7I", b"TXTR", len(body), 128, len(body) - 128, 0, 0, 0, 0) + body
    # Read-back check
    chk = tx.parse_chunks(raw)[0]
    out_dec, _ = tx.decode_chunk(raw, chk)
    info = tx.parse_texture(out_dec, chk)
    require(info.name == name and info.format_name == "P8" and (info.width, info.height) == (w, h),
            f"{name}: compiled TXTR failed read-back")
    return raw


def _find_p8_template(kit_raw: bytes) -> bytes:
    from tools import nfl_txtr as tx
    for ch in tx.parse_chunks(kit_raw):
        if ch.kind == "TXTR":
            dec, _ = tx.decode_chunk(kit_raw, ch)
            t = tx.parse_texture(dec, ch)
            if t.format_name == "P8":
                return kit_raw[ch.offset:ch.end_offset]
    raise AltFieldsError("kit package has no P8 TXTR template")


def apply_kit(kit_raw: bytes, textures: dict[str, np.ndarray]) -> bytes:
    """Append (or replace) ``alt_*`` P8 TXTR chunks on a uniform IFF package."""
    from tools import nfl_txtr as tx
    chunks = tx.parse_chunks(kit_raw)
    keep = bytearray()
    for ch in chunks:
        if ch.kind == "TXTR":
            dec, _ = tx.decode_chunk(kit_raw, ch)
            t = tx.parse_texture(dec, ch)
            if t.name in textures:
                continue
        keep += kit_raw[ch.offset:ch.end_offset]
    template = _find_p8_template(kit_raw)
    for tname, rgba in sorted(textures.items()):
        keep += compile_field_txtr(tname, rgba, template)
    return bytes(keep)


def apply_image(
    target: Path,
    *,
    read_xbe: Callable[[Path], bytes] | None = None,
    write_xbe: Callable[[Path, bytes], None] | None = None,
    rule_list: list[dict] | None = None,
    progress: Callable[[str, int, int], None] | None = None,
) -> dict:
    """Install the W3 XBE hook and append alternate-field TXTR chunks to every configured uniform package."""
    target = Path(target)
    rule_list = rules() if rule_list is None else rule_list
    from . import nfl2k5_music_archive as archive

    # 1. Patch default.xbe
    if read_xbe is not None and write_xbe is not None:
        xbe_raw = read_xbe(target)
        xbe_after, xbe_rec = apply_xbe(xbe_raw, rule_list)
        if xbe_rec["changed_bytes"]:
            write_xbe(target, xbe_after)
        require(status(read_xbe(target), rule_list) == "applied", "alt field XBE did not read back as applied")
    elif target.is_dir():
        xbe_path = target / "default.xbe"
        xbe_after, xbe_rec = apply_xbe(xbe_path.read_bytes(), rule_list)
        if xbe_rec["changed_bytes"]:
            xbe_path.write_bytes(xbe_after)
    else:
        with archive.Disc(target, descriptors=()) as disc:
            entry = disc.entries["default.xbe"]
            xbe_raw = disc.read(entry.size, entry.byte_offset)
        xbe_after, xbe_rec = apply_xbe(xbe_raw, rule_list)
        if xbe_rec["changed_bytes"]:
            require(len(xbe_after) == len(xbe_raw),
                    "XBE grew; pass read_xbe/write_xbe callbacks or reserve s47art_alt_field first")
            with target.open("r+b") as fh:
                fh.seek(entry.byte_offset)
                fh.write(xbe_after)

    # 2. Rewrite configured uniform packages with alt_* TXTRs (disc image only; extracted folders cannot rewrite packs)
    edits: dict[int, bytes] = {}
    kit_count = 0
    if not target.is_dir():
        with archive.Disc(target, descriptors=()) as disc:
            tgt = hs.Target(disc)
            for rule in rule_list:
                tex_map = {}
                for tname, rel in rule["textures"].items():
                    p = (DATA_DIR / rel).resolve()
                    require(p.is_relative_to(DATA_DIR.resolve()) and p.is_file(), f"missing alt field art {rel}")
                    with Image.open(p) as im:
                        tex_map[tname] = np.asarray(im.convert("RGBA"), dtype=np.uint8)
                for sel in rule["kits"]:
                    fname = f"{sel}.IFF"
                    if not tgt.has(fname):
                        continue
                    if progress is not None:
                        progress(f"Alternate field art: {fname}", kit_count, len(rule_list))
                    raw = tgt.get(fname)
                    updated = apply_kit(raw, tex_map)
                    if updated != raw:
                        edits[tgt.outer(fname)] = updated
                        kit_count += 1
        if edits:
            hs.rewrite_archive(target, edits, ())
    return dict(schema=SCHEMA, status="applied", xbe=xbe_rec, kits_updated=kit_count, rules=len(rule_list))
