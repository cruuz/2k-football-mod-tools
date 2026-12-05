"""Beta 81 player face triplets (stream-faces I23): Fernando Mendoza (1782) and Patrick Mahomes (0214).

* Fernando Mendoza (LV QB #15, photo_id 1782): retail NFL 2K5 has no pf1782.iff or f1782 texture, so the game fell back
  to a generic head. This step adds f1782 to igface2.iff/igface2.cdf (the extended face aggregate shared with
  nfl2k5_alien_prospect) and appends pf1782.iff (h1782, n1782, s1782 from pf9001.iff).
* Patrick Mahomes (KC QB #15, photo_id 0214): refreshes f0214 in igfaces.cdf (and igface2.cdf when present) and patches
  h0214/n0214 inside pf0214.iff within their exact retail fixed spans (zero pack growth; s0214 untouched).

Retail-free art: the eye/teeth/mouth atlas block (y >= 197, x < 136) of shipped f/h PNGs is transparent (alpha = 0) and
filled at build time from the user's own disc templates (2034 for Mendoza, 1932 for Mahomes). Idempotent and
install-order independent (works with or without alien_prospect, on full Studio builds and in-place upgrades).
"""
from __future__ import annotations

import hashlib
import io
import json
import struct
from pathlib import Path
from typing import Any, Callable, Mapping

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_player_faces_b81"
PINS_PATH = DATA_DIR / "pins.json"
SCHEMA = "nfl2k5_player_faces_b81/v1"
FILLER_NAME = "b81_faces_end.bin"
LABEL = UI_LABEL = "Beta 81 player faces (Mendoza 1782, Mahomes 0214)"


class PlayerFacesB81Error(ValueError):
    """A pin mismatch, missing face template, fixed-span overflow, or failed read-back."""


def require(ok: object, message: str) -> None:
    if not ok:
        raise PlayerFacesB81Error(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_pins(path: Path | None = None) -> dict[str, Any]:
    p = PINS_PATH if path is None else Path(path)
    require(p.is_file(), f"player faces pins missing: {p.name}")
    doc = json.loads(p.read_text(encoding="utf-8"))
    require(doc.get("schema") == SCHEMA, "unknown player faces pins schema")
    return doc


def available() -> bool:
    """True when pins.json and all six face PNGs exist and match their SHA-256 pins."""
    try:
        doc = load_pins()
        for key, want in doc["sha256"].items():
            raw = (DATA_DIR / f"{key}.png").read_bytes()
            if sha(raw) != want:
                return False
        return True
    except (OSError, ValueError, KeyError):
        return False


def compose_rgb(face_id: str, family: str, disc_atlas_rgb: bytes | None = None) -> bytes:
    """Return 256x256 RGB bytes for ``(face_id, family)``, filling transparent atlas texels from ``disc_atlas_rgb``."""
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    pins = load_pins()
    key = f"{family}{face_id}"
    png_path = DATA_DIR / f"{key}.png"
    raw = png_path.read_bytes()
    require(sha(raw) == pins["sha256"][key], f"{png_path.name} does not match its pin")
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    require(im.size == (256, 256), f"{png_path.name} must be 256 x 256")
    arr = np.asarray(im, np.uint8)
    alpha = arr[..., 3]
    if (alpha < 255).any():
        require(disc_atlas_rgb is not None and len(disc_atlas_rgb) == 256 * 256 * 3,
                f"{key}: transparent atlas pixels need 256x256 disc atlas RGB")
        base = np.frombuffer(disc_atlas_rgb, np.uint8).reshape(256, 256, 3)
        out = np.where(alpha[..., None] >= 128, arr[..., :3], base)
        return np.ascontiguousarray(out).tobytes()
    return np.ascontiguousarray(arr[..., :3]).tobytes()


def _slot_texture_rgb(slot_raw: bytes, expected_name: str) -> bytes:
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    tx = ap._tx()
    chunk = tx.parse_chunks(slot_raw, allow_trailing=True)[0]
    decoded, _ = tx.decode_chunk(slot_raw, chunk)
    tex = tx.parse_texture(decoded, chunk)
    require(tex.name == expected_name and (tex.width, tex.height) == (256, 256),
            f"unexpected face slot {tex.name!r} (expected {expected_name!r})")
    rgba = tx.texture_to_rgba(decoded, chunk, tex)
    out = bytearray(256 * 256 * 3)
    out[0::3], out[1::3], out[2::3] = rgba[0::4], rgba[1::4], rgba[2::4]
    return bytes(out)


def _pf_texture_rgb(pf_raw: bytes, expected_name: str) -> bytes:
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    tx = ap._tx()
    for chunk in tx.parse_chunks(pf_raw, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        decoded, _ = tx.decode_chunk(pf_raw, chunk)
        tex = tx.parse_texture(decoded, chunk)
        if tex.name == expected_name:
            require((tex.width, tex.height) == (256, 256), f"{expected_name}: expected 256x256")
            rgba = tx.texture_to_rgba(decoded, chunk, tex)
            out = bytearray(256 * 256 * 3)
            out[0::3], out[1::3], out[2::3] = rgba[0::4], rgba[1::4], rgba[2::4]
            return bytes(out)
    raise PlayerFacesB81Error(f"pf archive has no {expected_name}")


def build_face_slot(template_slot: bytes, template_name: str, target_name: str, rgb256: bytes) -> bytes:
    """Build a 43,872-byte 6-mip DXT1 f#### slot from a retail face slot template."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    tx = ap._tx()
    chunk = tx.parse_chunks(template_slot, allow_trailing=True)[0]
    require(chunk.kind == "TXTR" and not chunk.compressed, "face template is not an uncompressed TXTR")
    decoded, _ = tx.decode_chunk(template_slot, chunk)
    tex = tx.parse_texture(decoded, chunk)
    require(tex.name == template_name and tex.format_name == "DXT1" and (tex.width, tex.height, tex.mip_levels) == (256, 256, 6),
            f"face template {tex.name!r} is not 256x256 DXT1 6-mip")
    out = bytearray(template_slot)
    body = 32
    system = bytearray(out[body:body + chunk.system_bytes])
    if template_name != target_name:
        ap._rename(system, template_name, target_name)
    out[body:body + chunk.system_bytes] = system
    pixels = b"".join(ap._dxt1(m, 256 >> k) for k, m in enumerate(ap._mips(ap._rgba(rgb256), 256, 6)))
    at = body + chunk.system_bytes + tex.pixel_offset
    require(at + len(pixels) <= body + chunk.system_bytes + chunk.video_bytes, "face mips exceed slot")
    out[at:at + len(pixels)] = pixels
    check = tx.parse_chunks(bytes(out), allow_trailing=True)[0]
    dec2, _ = tx.decode_chunk(bytes(out), check)
    require(tx.parse_texture(dec2, check).name == target_name, f"{target_name}: slot read-back failed")
    return bytes(out)


def build_pf_package(template_pf: bytes, src_id: str, dst_id: str, h_rgb: bytes, n_rgb: bytes) -> bytes:
    """Build a new pf<dst_id>.iff outer package (h, n, SHAP) from a retail pf<src_id>.iff template."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    tx = ap._tx()
    chunks = tx.parse_chunks(template_pf, allow_trailing=True)
    require([c.kind for c in chunks] == ["TXTR", "TXTR", "SHAP"], "unexpected pf template chunk layout")
    out = b""
    for c, (family, rgb) in zip(chunks[:2], (("h", h_rgb), ("n", n_rgb))):
        span = template_pf[c.offset:c.offset + 32 + c.stored_size]
        decoded, _ = tx.decode_chunk(span, tx.parse_chunks(span)[0])
        tex = tx.parse_texture(decoded, c)
        require(tex.name == family + src_id and tex.format_name == "DXT1" and tex.mip_levels == 1,
                f"unexpected pf template texture {tex.name!r}")
        new = bytearray(decoded)
        system = bytearray(new[:c.system_bytes])
        ap._rename(system, family + src_id, family + dst_id)
        new[:c.system_bytes] = system
        px = ap._dxt1(ap._rgba(rgb), 256)
        new[c.system_bytes + tex.pixel_offset:c.system_bytes + tex.pixel_offset + len(px)] = px
        out += ap._compressed(span, bytes(new))
    shap = chunks[2]
    shap_span = bytearray(template_pf[shap.offset:shap.offset + 32 + shap.stored_size])
    ap._rename(shap_span, "s" + src_id, "s" + dst_id)
    out += bytes(shap_span)
    names = [ap._resource_name(out, c) for c in tx.parse_chunks(out, allow_trailing=True)]
    require(names == ["h" + dst_id, "n" + dst_id, "s" + dst_id], f"pf{dst_id}.iff read-back names={names}")
    return out


def patch_pf_in_place(existing_pf: bytes, face_id: str, h_rgb: bytes, n_rgb: bytes) -> bytes:
    """Patch h<face_id> and n<face_id> inside an existing pf<face_id>.iff within their exact fixed spans."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    tx = ap._tx()
    chunks = tx.parse_chunks(existing_pf, allow_trailing=True)
    require([c.kind for c in chunks] == ["TXTR", "TXTR", "SHAP"], f"pf{face_id}.iff layout changed")
    out = bytearray(existing_pf)
    for c, (family, rgb) in zip(chunks[:2], (("h", h_rgb), ("n", n_rgb))):
        span = existing_pf[c.offset:c.offset + 32 + c.stored_size]
        decoded, info = tx.decode_chunk(span, tx.parse_chunks(span)[0])
        require(info is not None, f"{family}{face_id}: expected VC-LZ compressed texture")
        tex = tx.parse_texture(decoded, c)
        require(tex.name == family + face_id and tex.format_name == "DXT1" and tex.mip_levels == 1,
                f"unexpected pf texture {tex.name!r}")
        new_dec = bytearray(decoded)
        px = ap._dxt1(ap._rgba(rgb), 256)
        new_dec[c.system_bytes + tex.pixel_offset:c.system_bytes + tex.pixel_offset + len(px)] = px
        encoded, _ = tx.compress_vc_lz(bytes(new_dec), stream_tag=info.stream_tag, offset_bits=info.offset_bits)
        require(len(encoded) <= c.stored_size,
                f"{family}{face_id}: compressed {len(encoded)} B exceeds fixed span {c.stored_size} B")
        minimum = tx.minimum_vc_lz_overlap_scratch(encoded, c.stored_size, len(new_dec))
        scratch = (max(minimum, c.stored_size - len(encoded), c.stored_size - len(new_dec), 0) + 15) & ~15
        raw = tx.HEADER.pack(b"TXTR", c.stored_size, c.system_bytes, c.video_bytes,
                             tx.COMPRESSED_SENTINEL, scratch, 0, 0) + encoded + bytes(c.stored_size - len(encoded))
        require(len(raw) == 32 + c.stored_size, f"{family}{face_id}: span size drift")
        check = tx.parse_chunks(raw)[0]
        require(tx.decode_chunk(raw, check)[0] == bytes(new_dec), f"{family}{face_id}: decode read-back failed")
        out[c.offset:c.offset + len(raw)] = raw
    result = bytes(out)
    require(len(result) == len(existing_pf), f"pf{face_id}.iff size changed")
    return result


def upsert_face_record(record: bytes, cdf: bytes, updates: Mapping[str, bytes], cdf_name: str) -> tuple[bytes, bytes]:
    """Insert or replace member slots in a CACR face record + aggregate, maintaining hash-sorted order."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    count, slot, hashes = ap.parse_record(record)
    require(len(cdf) == count * slot, "face aggregate size does not match CACR record")
    slots = {h: cdf[i * slot:(i + 1) * slot] for i, h in enumerate(hashes)}
    for member, data in updates.items():
        require(len(data) == slot, f"{member}: slot size {len(data)} != {slot}")
        slots[ap.member_hash(member)] = data
    order = sorted(slots)
    new = bytearray(record[:ap.RECORD_HASHES])
    struct.pack_into("<I", new, ap.RECORD_COUNT, len(order))
    new[ap.RECORD_NAME_AT:ap.RECORD_NAME_AT + 0x40] = cdf_name.encode("utf-16-le").ljust(0x40, b"\0")
    new += struct.pack(f"<{len(order)}I", *order) + bytes(20)
    struct.pack_into("<I", new, 4, len(new) - 32)
    return bytes(new), b"".join(slots[h] for h in order)


def _outer_with_index(archive, name: str):
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    wanted = ap.name_id(name)
    for idx, entry in enumerate(archive.entries):
        if entry.name_id == wanted:
            return idx, entry
    return None, None


def _build_targets(archive) -> dict[str, Any]:
    """Build exact target face slots and pf packages from the image's own retail atlas/shape templates."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    pins = load_pins()
    rec_raw = ap._read_outer(archive, ap.RETAIL_RECORD)
    cdf_name = rec_raw[ap.RECORD_NAME_AT:ap.RECORD_NAME_AT + 0x40].decode("utf-16-le").split("\0")[0]
    cdf_raw = ap._read_outer(archive, cdf_name)
    _count, slot, hashes = ap.parse_record(rec_raw)
    by_hash = {h: i for i, h in enumerate(hashes)}

    def read_slot(fid: str) -> bytes:
        idx = by_hash.get(ap.member_hash("f" + fid))
        require(idx is not None, f"igfaces has no f{fid}")
        return cdf_raw[idx * slot:(idx + 1) * slot]

    # Patrick Mahomes (0214): in-place update
    m_spec = pins["faces"]["0214"]
    f1932_slot = read_slot(m_spec["atlas_source"])
    f0214_slot_existing = read_slot("0214")
    f0214_rgb = compose_rgb("0214", "f", _slot_texture_rgb(f1932_slot, "f" + m_spec["atlas_source"]))
    f0214_slot = build_face_slot(f0214_slot_existing, "f0214", "f0214", f0214_rgb)

    pf1932 = ap._read_outer(archive, f"pf{m_spec['atlas_source']}.iff")
    pf0214_existing = ap._read_outer(archive, "pf0214.iff")
    h0214_rgb = compose_rgb("0214", "h", _pf_texture_rgb(pf1932, "h" + m_spec["atlas_source"]))
    n0214_rgb = compose_rgb("0214", "n")
    pf0214_new = patch_pf_in_place(pf0214_existing, "0214", h0214_rgb, n0214_rgb)

    # Fernando Mendoza (1782): appended face slot + new pf1782.iff
    z_spec = pins["faces"]["1782"]
    f2034_slot = read_slot(z_spec["atlas_source"])
    f1782_rgb = compose_rgb("1782", "f", _slot_texture_rgb(f2034_slot, "f" + z_spec["atlas_source"]))
    f1782_slot = build_face_slot(f2034_slot, "f" + z_spec["atlas_source"], "f1782", f1782_rgb)

    pf2034 = ap._read_outer(archive, f"pf{z_spec['atlas_source']}.iff")
    pf_shape = ap._read_outer(archive, f"pf{z_spec['shape_source']}.iff")
    h1782_rgb = compose_rgb("1782", "h", _pf_texture_rgb(pf2034, "h" + z_spec["atlas_source"]))
    n1782_rgb = compose_rgb("1782", "n")
    pf1782_new = build_pf_package(pf_shape, z_spec["shape_source"], "1782", h1782_rgb, n1782_rgb)

    return {
        "slot_size": slot,
        "igfaces_cdf_name": cdf_name,
        "f0214_slot": f0214_slot,
        "f0214_index": by_hash[ap.member_hash("f0214")],
        "pf0214": pf0214_new,
        "f1782_slot": f1782_slot,
        "pf1782": pf1782_new,
    }


def _patch_xbe_faces_string(payload: bytes) -> tuple[bytes, bool]:
    """Point FACES_STRING_VA (0xE62E78) at igface2.iff if it still points at igfaces.iff."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    want = ap.RECORD_NAME.encode("utf-16-le")
    retail = ap.RETAIL_RECORD.encode("utf-16-le")
    off = ap._offset(payload, ap.FACES_STRING_VA, len(want))
    cur = bytes(payload[off:off + len(want)])
    if cur == want:
        return payload, False
    require(cur == retail, "FaceTextures string in default.xbe is neither igfaces.iff nor igface2.iff")
    buf = bytearray(payload)
    buf[off:off + len(want)] = want
    for _sva, raw, rsize, h in ap._section_map(payload):
        if raw <= off < raw + rsize:
            buf[h + 36:h + 56] = hashlib.sha1(struct.pack("<I", rsize) + bytes(buf[raw:raw + rsize])).digest()  # nosec B324
    return bytes(buf), True


def status(path: Path | str, read_xbe: Callable[[Path], bytes] | None = None) -> str:
    """'applied' | 'pending' | 'foreign'."""
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415

    try:
        if not available():
            return "foreign"
        path = Path(path)
        with ap._archive(path) as archive:
            targets = _build_targets(archive)
            slot = targets["slot_size"]
            # Check Mahomes in igfaces.cdf and pf0214.iff
            cdf_entry = ap._outer(archive, targets["igfaces_cdf_name"])
            pf0214_entry = ap._outer(archive, "pf0214.iff")
            if cdf_entry is None or pf0214_entry is None:
                return "foreign"
            cur_f0214 = archive.read(cdf_entry.virtual_offset + targets["f0214_index"] * slot, slot)
            cur_pf0214 = archive.read(pf0214_entry.virtual_offset, pf0214_entry.size)
            if cur_f0214 != targets["f0214_slot"] or cur_pf0214 != targets["pf0214"]:
                return "pending"
            # Check Mendoza + Mahomes in igface2.iff / igface2.cdf and pf1782.iff
            rec2_entry = ap._outer(archive, ap.RECORD_NAME)
            cdf2_entry = ap._outer(archive, ap.CDF_NAME)
            pf1782_entry = ap._outer(archive, "pf1782.iff")
            if None in (rec2_entry, cdf2_entry, pf1782_entry):
                return "pending"
            rec2 = archive.read(rec2_entry.virtual_offset, rec2_entry.size)
            count2, slot2, hashes2 = ap.parse_record(rec2)
            if slot2 != slot or cdf2_entry.size != count2 * slot2:
                return "pending"
            idx2 = {h: i for i, h in enumerate(hashes2)}
            i1782 = idx2.get(ap.member_hash("f1782"))
            i0214 = idx2.get(ap.member_hash("f0214"))
            if i1782 is None or i0214 is None:
                return "pending"
            if archive.read(cdf2_entry.virtual_offset + i1782 * slot2, slot2) != targets["f1782_slot"]:
                return "pending"
            if archive.read(cdf2_entry.virtual_offset + i0214 * slot2, slot2) != targets["f0214_slot"]:
                return "pending"
            if archive.read(pf1782_entry.virtual_offset, pf1782_entry.size) != targets["pf1782"]:
                return "pending"
        if read_xbe is not None:
            payload = read_xbe(path)
            want = ap.RECORD_NAME.encode("utf-16-le")
            off = ap._offset(payload, ap.FACES_STRING_VA, len(want))
            if bytes(payload[off:off + len(want)]) != want:
                return "pending"
        return "applied"
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return "foreign"


def apply_to_image(
    path: Path | str,
    read_xbe: Callable[[Path], bytes] | None = None,
    write_xbe: Callable[[Path, bytes], None] | None = None,
    *,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Apply Mendoza (1782) and Mahomes (0214) face triplets to a disc image COPY (idempotent)."""
    from tools.nfl2k5_playbook_position_recode import OuterImage  # noqa: PLC0415
    from . import nfl2k5_alien_prospect as ap  # noqa: PLC0415
    from . import nfl2k5_historic_styles as hs  # noqa: PLC0415

    say = progress or (lambda _m: None)
    path = Path(path).resolve()
    require(available(), "player faces b81 art is missing or does not match its pins")
    cur_state = status(path, read_xbe)
    require(cur_state in ("pending", "applied"), f"player faces b81 cannot apply to {cur_state} image")
    if cur_state == "applied":
        return {"state": "applied", "status": "already_applied", "written": 0, "faces": ["0214", "1782"]}

    say("Beta 81 player faces: building Mendoza (1782) and Mahomes (0214) triplets")
    with ap._archive(path) as archive:
        targets = _build_targets(archive)
        rec2_idx, rec2_entry = _outer_with_index(archive, ap.RECORD_NAME)
        cdf2_idx, cdf2_entry = _outer_with_index(archive, ap.CDF_NAME)
        pf1782_idx, pf1782_entry = _outer_with_index(archive, "pf1782.iff")
        has_igface2 = rec2_entry is not None and cdf2_entry is not None
        if has_igface2:
            base_rec = archive.read(rec2_entry.virtual_offset, rec2_entry.size)
            base_cdf = archive.read(cdf2_entry.virtual_offset, cdf2_entry.size)
        else:
            base_rec = ap._read_outer(archive, ap.RETAIL_RECORD)
            base_cdf = ap._read_outer(archive, targets["igfaces_cdf_name"])

    # 1. In-place writes for Mahomes (0214) in igfaces.cdf and pf0214.iff (exact fixed spans, zero growth)
    written = 0
    with OuterImage(path, writable=True) as archive:
        cdf_entry = ap._outer(archive, targets["igfaces_cdf_name"])
        pf0214_entry = ap._outer(archive, "pf0214.iff")
        require(cdf_entry is not None and pf0214_entry is not None, "missing igfaces.cdf or pf0214.iff")
        f0214_at = cdf_entry.virtual_offset + targets["f0214_index"] * targets["slot_size"]
        if archive.read(f0214_at, targets["slot_size"]) != targets["f0214_slot"]:
            require(archive.write(f0214_at, targets["f0214_slot"]) == targets["slot_size"], "short f0214 write")
            written += 1
        if archive.read(pf0214_entry.virtual_offset, pf0214_entry.size) != targets["pf0214"]:
            require(archive.write(pf0214_entry.virtual_offset, targets["pf0214"]) == len(targets["pf0214"]),
                    "short pf0214 write")
            written += 1

    # 2. Upsert f0214 + f1782 into igface2.iff / igface2.cdf and add/update pf1782.iff
    new_rec2, new_cdf2 = upsert_face_record(
        base_rec, base_cdf,
        {"f0214": targets["f0214_slot"], "f1782": targets["f1782_slot"]},
        ap.CDF_NAME,
    )
    edits: dict[int, bytes] = {}
    appended: list[tuple[str, bytes]] = []
    if has_igface2:
        if new_rec2 != base_rec:
            edits[rec2_idx] = new_rec2
        if new_cdf2 != base_cdf:
            edits[cdf2_idx] = new_cdf2
    else:
        appended.append((ap.RECORD_NAME, new_rec2))
        appended.append((ap.CDF_NAME, new_cdf2))

    if pf1782_entry is not None:
        with ap._archive(path) as archive:
            cur_pf1782 = archive.read(pf1782_entry.virtual_offset, pf1782_entry.size)
        if cur_pf1782 != targets["pf1782"]:
            edits[pf1782_idx] = targets["pf1782"]
    else:
        appended.append(("pf1782.iff", targets["pf1782"]))

    if appended:
        appended.append((FILLER_NAME, bytes(2048)))
    if edits or appended:
        say("Beta 81 player faces: writing igface2 and pf1782.iff")
        hs.rewrite_archive(path, edits, appended)
        written += len(edits) + len([a for a in appended if a[0] != FILLER_NAME])

    xbe_changed = False
    if read_xbe is not None and write_xbe is not None:
        patched, xbe_changed = _patch_xbe_faces_string(read_xbe(path))
        if xbe_changed:
            write_xbe(path, patched)

    final_state = status(path, read_xbe)
    require(final_state == "applied", f"player faces b81 read-back failed: {final_state}")
    return {
        "state": "applied",
        "status": "applied",
        "written": written,
        "xbe_changed": xbe_changed,
        "faces": ["0214", "1782"],
        "f0214_sha256": sha(targets["f0214_slot"]),
        "pf0214_sha256": sha(targets["pf0214"]),
        "f1782_sha256": sha(targets["f1782_slot"]),
        "pf1782_sha256": sha(targets["pf1782"]),
    }
