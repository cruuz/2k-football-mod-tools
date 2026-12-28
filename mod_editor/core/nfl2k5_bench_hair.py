"""Players at the bench without a helmet have dark hair, not green hair.

The bench is one model with six shared skins, ``sideline_skin_00`` to ``sideline_skin_05`` of ``gamedata.iff``: one index picture
and six palettes. In four of the palettes the 2004 artist's hair is a dark green (00, 01) or a dark blue-green (03, 04); under the
brighter 2026 light it reads as dyed hair. No head of the player likeness bank is drawn there.

Only palette entries change, computed from the user's own disc: a dark entry in which red does not lead takes the same brightness
in a warm near-black. Skin, where red leads, and everything bright stay to the byte. The picture itself, the size and
the place of the resource stay. A skin set that is not the original one is somebody's own art and is left alone.
"""
from __future__ import annotations

import hashlib
from typing import Any

from . import nfl2k5_modern_officials as officials

OWNER = "nfl2k5_bench_hair"
NAMES = tuple(f"sideline_skin_{k:02d}" for k in range(6))
RETAIL_SHA256 = "8e488b08589fd9e98a73773b3724c51a925a73a14d586954952e7e71a01a15b8"
APPLIED_SHA256 = "41ea8b69420d9865172f0105064afc57f76dfbacefc1c554f9fc906f6baf0688"
DARK, FADE = 80, 40                 # full effect up to this brightness (0 to 255), none from DARK + FADE
WARM = (1150, 975, 870)             # R, G, B of the hair at brightness 1024


class BenchHairError(ValueError):
    pass


def require(condition: object, message: str) -> None:
    if not condition:
        raise BenchHairError(message)


def hair_colour(r: int, g: int, b: int) -> tuple[int, int, int]:
    """The colour of one palette entry after the repair. Whole numbers only, so every platform writes the same bytes."""
    tint = max(g, b) * 9 // 8 - r                   # real dark hair and skin both have red clearly in front
    top = max(r, g, b)
    if tint <= 0 or top >= DARK + FADE:
        return r, g, b
    light = (299 * r + 587 * g + 114 * b + 500) // 1000
    share = min(tint * 64, 256) * min(DARK + FADE - top, FADE) // FADE
    return tuple((old * (256 - share) + ((light * warm + 512) >> 10) * share + 128) >> 8 for old, warm in zip((r, g, b), WARM))


def repaint(decoded: bytes, system: int) -> tuple[bytes, dict[str, int]]:
    """The decoded skin set with its hair colours repaired, and how many entries changed in each palette."""
    refs = {row["name"]: row for row in officials.tset_refs(decoded)}
    require(set(refs) == set(NAMES), "the skins of the bench players are not the game's six")
    out, changed = bytearray(decoded), {}
    for name in NAMES:
        at, changed[name] = system + refs[name]["palette_offset"], 0
        for k in range(at, at + 1024, 4):               # B, G, R, A
            b, g, r = out[k:k + 3]
            new = hair_colour(r, g, b)
            if new != (r, g, b):
                out[k:k + 3] = bytes(new[::-1])
                changed[name] += 1
    return bytes(out), changed


def compile_span(span: bytes) -> tuple[bytes, dict[str, Any]]:
    """The whole resource, repaired, in its own stored size."""
    chunk, decoded = officials._decode(span)
    edited, changed = repaint(decoded, chunk.system_bytes)
    rebuilt, fit = officials._refit(span, edited)
    return rebuilt, dict(palette_entries=changed, fit=fit)


def _find(archive) -> tuple[int, bytes]:
    entry, raw = officials._archive_bytes(archive)
    tx, _fill = officials._tools()
    hits = [c for c in tx.parse_chunks(raw, allow_trailing=True) if c.kind == "TSET" and officials._chunk_name(raw, c) == "+".join(NAMES)]
    require(len(hits) == 1, "gamedata.iff has no single set of bench skins")
    return entry.virtual_offset + hits[0].offset, raw[hits[0].offset:hits[0].end_offset]


def _state(span: bytes) -> str:
    return {RETAIL_SHA256: "retail", APPLIED_SHA256: "applied"}.get(hashlib.sha256(span).hexdigest(), "foreign")


def image_status(source) -> str:
    """``retail``, ``applied`` or ``foreign`` (somebody's own skins)."""
    with officials._outer_image()(source, writable=False) as archive:
        return _state(_find(archive)[1])


def apply_to_image(target, *, progress=None) -> dict[str, Any]:
    """Build only: ``target`` is the caller's disposable output image. A second run writes nothing."""
    with officials._outer_image()(target, writable=True) as archive:
        at, before = _find(archive)
        state = _state(before)
        if state != "retail":
            return {"state": "applied" if state == "applied" else "kept", "written": 0,
                    **({"reason": "the bench skins on this disc are not the original ones"} if state == "foreign" else {})}
        after, detail = compile_span(before)
        require(hashlib.sha256(after).hexdigest() == APPLIED_SHA256, "the bench skins did not come out as pinned")
        officials._write_all(archive, [(at, before, after)])
        require(_find(archive)[1] == after, "the bench skins do not read back from the disc")
    return {"state": "applied", "written": 1, "bytes": len(after), "palette_entries": detail["palette_entries"]}
