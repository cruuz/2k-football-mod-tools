"""Modern officials: the game's NFL officials as the 2026 season's crews.

All seven officials are one model, the scene ``referee`` in ``gamedata.iff`` (outer 346): two shapes (``ref_high``
drawn close up, ``ref_low`` at distance), 25 joints, six materials. ``shirt`` and ``pants`` carry an embedded P8
texture; the game binds the others at run time per official: ``numbers`` takes ``ref_R``, ``ref_U``, ``ref_HL``,
``ref_LJ``, ``ref_FJ``, ``ref_SJ`` or ``ref_BJ`` (TXTR chunks), ``hat`` takes ``rhat_white`` (the referee) or
``rhat_black`` (the other six; one TSET chunk, one index image, two palettes), ``face`` and ``hand`` take
``rface_00``/``rface_02`` (TXTR) and ``rhand_00``/``rhand_02`` (one TSET, two palettes).

The 2004 officials wore white knickers, hooped socks, long sleeves and a cap whose six panels share one picture. This
option gives them the uniform of the 2026 season, measured on photos of this season's games:

* the body (``model.json``, ``nfl2k5_officials_model``): short sleeves with bare forearms, long black trousers with the
  white side stripe, a collared shirt with the black chest pocket, a round cap, shoes, and the gear on the belt (the
  referee's microphone pack, bean bag, penalty flag) and wrist. It is built from vertices of the user's own disc (the
  referee's hands, a created-team coach's head and body, which stand on the same skeleton in the same pose) and
  whole-number edits; no retail position ships. The skeleton and the 36 officials' animations are the game's own;
* the pictures: shirt, trousers and gear, the two caps, each official's position letters and number (one real 2026
  crew, ``crew.json``), and the seven faces of that crew with the hands toned to them. Every shield is the league's own
  logo file;
* the faces: the game has two and deals them out by lot. The referee keeps ``rface_00`` for himself; the chunk of
  ``rface_02`` becomes a texture set with the six others (``ef_U``, ``ef_HL``, ...), and one small change inside the
  officials' loader (``nfl2k5_officials_faces``) gives each man his own.

The body, the caps and the hands are refit into their own stored spans. The two faces and the seven numbers are nine
chunks in a row (``REGION``): their borders move inside the row, its size does not. No other byte of the archive changes.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import struct
import sys
from typing import Any

OWNER = "nfl2k5_modern_officials"
LABEL = "EXPERIMENTAL / UNWITNESSED"
REQUESTS = CAVES = RUNTIME_GLOBALS = ()
DEFAULT_ENABLED = False
BUILD_KEY = "modern_officials"
BUILD_CAPTION = "2026 NFL officials"
HELP_TEXT = (
    "Gives the game's seven officials the uniform of the 2026 season: a new body with short sleeves, the striped shirt "
    "with its collar and black chest pocket, long black trousers with the white side stripe, a round cap (white for "
    "the referee, black with white piping for the others), the microphone, bean bag and flag, the NFL shield from the "
    "league's own logo file, and the position letters, numbers and faces of Shawn Hochuli's real 2026 crew (DJ for down "
    "judge in place of HL): each official has his own face for the whole game. The animations are the game's own. Experimental: not yet seen in the game by the SOFTDRINK tester."
)

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_modern_officials"
PINS_PATH = DATA_DIR / "pins.json"
MODEL_PATH = DATA_DIR / "model.json"
PINS_SCHEMA = "nfl2k5_modern_officials_pins/v3"
ARCHIVE = "gamedata.iff"
SOURCE_ARCHIVE = "c50.iff"   # a created-team coach (chunk 0): no option of the Studio changes it
SCENE = "referee"
# embedded scene textures: art name -> material
SCENE_TEXTURES = (("shirt", "shirt"), ("pants", "pants"))
# the run-time number textures (standalone TXTR chunks): texture name -> art file
NUMBERS = ("ref_R", "ref_U", "ref_HL", "ref_LJ", "ref_FJ", "ref_SJ", "ref_BJ")
HATS = ("rhat_white", "rhat_black")
HAT_ART = {"rhat_white": "hat_white", "rhat_black": "hat_black"}
FACES = ("rface_00", "ef_BJ", "ef_FJ", "ef_HL", "ef_LJ", "ef_SJ", "ef_U")
REGION = ("rface_00", "rface_02", "ref_BJ", "ref_FJ", "ref_HL", "ref_LJ", "ref_R", "ref_SJ", "ref_U")   # chunk order
FACE_SET = "rface_02"        # this chunk becomes the set of the six others; the loader insists on the name, so it stays
FACE_ALIAS = "ef_HL"         # and shows this man's picture
CODE_PART = "code:faces"
HANDS = ("rhand_00", "rhand_02")
HANDS_NAME = "rhand_00+rhand_02"
FILL_SLACKS = (0, 1, 2, 4, 6)
PALETTE_LADDER = (256, 192, 128, 96, 64)


class ModernOfficialsError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ModernOfficialsError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(bytes(data)).hexdigest()


def _tools():
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import nfl_txtr as tx  # noqa: E402
    import nfl_vc_lz_fill as fill  # noqa: E402
    return tx, fill


def _mm():
    from . import nfl2k5_modern_metlife as mm
    return mm


def _models():
    from . import nfl2k5_models as models
    return models


def _stw():
    from . import nfl2k5_stadium_texture_writer as stw
    return stw


def _outer_image():
    from . import nfl2k5_roster_records as rr
    return rr._outer_image()


def name_id(name: str) -> int:
    return _mm().name_id(name)


# --- pins and art -----------------------------------------------------------------------------------------------

_PINS: dict | None = None
ART = tuple(name for name, _m in SCENE_TEXTURES) + tuple(HAT_ART[h] for h in HATS) + tuple(
    f"numbers/{n}" for n in NUMBERS) + tuple(f"faces/{n}" for n in FACES)
ART_SIZES = {"shirt": (512, 256), "pants": (256, 256), "hat_white": (64, 64), "hat_black": (64, 64),
             **{f"numbers/{n}": (128, 64) for n in NUMBERS}, **{f"faces/{n}": (256, 128) if n == "rface_00" else (128, 64) for n in FACES}}
PARTS = ("scene:referee", "tset:rhat", "tset:rhand", "row:faces_numbers")


def _check_pins(document: dict) -> dict:
    require(isinstance(document, dict) and document.get("schema") == PINS_SCHEMA, "unsupported modern officials pins")
    require(document.get("archive") == ARCHIVE and set(document.get("art", {})) == set(ART),
            "the modern officials pins name another archive or art set")
    parts = document.get("parts")
    require(isinstance(parts, list) and sorted(p.get("part") for p in parts) == sorted(PARTS), "the modern officials pins are incomplete")
    require(isinstance(document.get("model"), str) and set(document.get("source", {})) >= {"archive", "sha256"}
            and document["source"]["archive"] == SOURCE_ARCHIVE, "the modern officials pins name no model source")
    require(set(document.get("hands", {})) == set(HANDS) and all(
        len(v) == 3 and all(type(x) is int and 0 < x < 8192 for x in v) for v in document["hands"].values()),
        "the modern officials pins hold no hand tones")
    for row in parts:
        require(set(row) >= {"part", "kind", "name", "chunk_index", "span_size", "retail_sha256", "applied_sha256"},
                f"modern officials pin row incomplete: {row.get('part')}")
        if row["kind"] == "ROW":
            pieces = row.get("pieces")
            require(isinstance(pieces, list) and [p.get("name") for p in pieces] == list(REGION)
                    and all(type(p.get("stored")) is int and p["stored"] > 0 and p.get("palette_max") in PALETTE_LADDER
                            for p in pieces) and sum(p["stored"] + 0x20 for p in pieces) == row["span_size"],
                    "the modern officials pins do not fill the row of faces and numbers")
    return document


def pins() -> dict:
    global _PINS
    if _PINS is None:
        require(PINS_PATH.is_file(), "the modern officials pins are missing from this build")
        _PINS = _check_pins(json.loads(PINS_PATH.read_text(encoding="utf-8")))
    return _PINS


def art_path(name: str) -> Path:
    return DATA_DIR / f"{name}.png"


def available() -> bool:
    """The pins load and every shipped texture matches its pin."""
    try:
        document = pins()
        for name, digest in document["art"].items():
            path = art_path(name)
            if not path.is_file() or sha(path.read_bytes()) != digest:
                return False
        return MODEL_PATH.is_file() and sha(MODEL_PATH.read_bytes()) == document["model"]
    except (OSError, ValueError):
        return False


def _rgba(name: str):
    import numpy as np
    from PIL import Image
    path = art_path(name)
    width, height = ART_SIZES[name]
    require(path.is_file(), f"modern officials art is missing: {name}.png")
    with Image.open(io.BytesIO(path.read_bytes())) as image:
        require(image.size == (width, height), f"{name}.png is {image.size}, the texture needs {width}x{height}")
        return np.asarray(image.convert("RGBA"), dtype=np.uint8).copy()


# --- refit -------------------------------------------------------------------------------------------------------

def _refit(template_span: bytes, decoded: bytes) -> tuple[bytes, dict]:
    """Recompress ``decoded`` into the retail stored span of ``template_span``: wrapper identical, the stream filled to
    within a few bytes of the stored body so the in-place decode stays inside the retail scratch word."""
    tx, fill = _tools()
    _kind, stored, system, video, magic, scratch, _r0, _r1 = tx.HEADER.unpack_from(template_span)
    require(magic == tx.COMPRESSED_SENTINEL and len(decoded) == system + video, "the chunk is not the retail layout")
    chunk = tx.parse_chunks(template_span, allow_trailing=True)[0]
    _tdec, tinfo = tx.decode_chunk(template_span, chunk)
    stream = template_span[tx.HEADER.size:tx.HEADER.size + tinfo.consumed_bytes]
    tag, bits = struct.unpack_from("<I", stream, 4)[0], stream[8]
    candidates = []
    try:
        candidates.append(("greedy", tx.compress_vc_lz(decoded, stream_tag=tag, offset_bits=bits,
                                                       max_encoded_size=stored, verify_roundtrip=True)[0]))
    except tx.TxtrError:
        pass
    compressed = fill.compress_optimal(decoded, stream_tag=tag, offset_bits=bits)
    if len(compressed) <= stored:
        candidates.append(("optimal", compressed))
    last = "no encoder fits the stored body"
    for name, compressed in candidates:
        for slack in FILL_SLACKS:
            filled, expanded = fill.fill_stream(compressed, decoded, stored, slack=slack)
            padding = stored - len(filled)
            need = tx.minimum_vc_lz_overlap_scratch(filled, stored, len(decoded))
            if padding > scratch or need > scratch:
                last = f"padding {padding}, needs {need}, retail scratch {scratch}"
                continue
            rebuilt = template_span[:tx.HEADER.size] + filled + bytes(padding)
            back, binfo = tx.decode_chunk(rebuilt, chunk)
            require(back == decoded and len(rebuilt) == len(template_span) and binfo.consumed_bytes == len(filled),
                    "the refit chunk failed its independent decode")
            return rebuilt, dict(encoder=name, slack=slack, stream_bytes=len(filled), stored_size=stored,
                                 padding_bytes=padding, scratch_needed=need, scratch_retail=scratch,
                                 matches_expanded=expanded)
    raise ModernOfficialsError(f"the chunk does not fit its retail span ({last})")


# --- the referee scene -------------------------------------------------------------------------------------------

def _fixed(kind: str, decoded: bytes, system: int, span: bytes, stored: int | None = None) -> tuple[bytes, dict]:
    """A chunk of another decoded size in the same stored span, or in ``stored`` bytes (the wrapper describes it)."""
    from . import nfl2k5_scne_builder as sb
    try:
        after, info = sb.fixed_span_chunk(kind, decoded, system, len(decoded) - system, span, stored)
    except sb.ScneBuildError as exc:
        raise ModernOfficialsError(str(exc)) from exc
    fit = dict(encoder=info["encoder"], stream_bytes=info["filled"], stored_size=info["stored"], encoded=info["encoded"],
               padding_bytes=info["padding"], scratch_needed=info["alias_scratch"], scratch=info["scratch"],
               system_bytes=info["system"], video_bytes=info["video"])
    return after, fit


def model_document() -> dict:
    """The authored model (``nfl2k5_officials_model.unpack_model`` reads it)."""
    require(MODEL_PATH.is_file(), "the officials' model is missing from this build")
    return json.loads(MODEL_PATH.read_text(encoding="utf-8"))


def _decode(span: bytes):
    tx, _fill = _tools()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    return chunk, tx.decode_chunk(span, chunk)[0]


def source_span(archive) -> bytes:
    """Chunk 0 of the created-team coach the new body is measured from."""
    tx, _fill = _tools()
    entry = {e.name_id: e for e in archive.entries}.get(name_id(SOURCE_ARCHIVE))
    require(entry is not None, f"{SOURCE_ARCHIVE} is not on this disc")
    raw = archive.read(entry.virtual_offset, entry.size)
    chunk = tx.parse_chunks(raw, allow_trailing=True)[0]
    require(chunk.kind == "SCNE", f"{SOURCE_ARCHIVE} does not start with a scene")
    return raw[chunk.offset:chunk.offset + 0x20 + chunk.stored_size]


def compile_scene(span: bytes, source: bytes) -> tuple[bytes, dict]:
    """The referee scene with the 2026 body, shirt and trousers. ``source`` is the coach chunk of the same disc."""
    from . import nfl2k5_officials_model as om
    from . import nfl2k5_scne_builder as sb
    chunk, decoded = _decode(span)
    donor, coach = _decode(source)
    require(_mm()._scene(span, chunk)[0].get("name") == SCENE, "the chunk is not the referee scene")
    try:
        out, system, _video = om.compose(decoded, chunk.system_bytes, coach, donor.system_bytes, model_document(),
                                         _rgba("shirt"), _rgba("pants"))
    except (om.OfficialsModelError, sb.ScneBuildError) as exc:
        raise ModernOfficialsError(str(exc)) from exc
    after, fit = _fixed("SCNE", out, system, span)
    return after, dict(fit=fit, decoded_bytes=len(out), decoded_bytes_before=len(decoded))


# --- the number textures and the caps ----------------------------------------------------------------------------

def _texture_row(texture, mips: int | None = None) -> dict:
    return dict(width=texture.width, height=texture.height, mip_levels=texture.mip_levels if mips is None else mips,
                pixel_offset=texture.pixel_offset, palette_offset=texture.palette_offset,
                mapped_material_names=[texture.name])


def compile_txtr(span: bytes, art: str, palette_max: int = 256, stored: int | None = None) -> tuple[bytes, dict]:
    """A standalone P8 TXTR chunk with a new picture (its own size, full mip chain, one palette) in its stored span."""
    from . import nfl2k5_scne_builder as sb
    tx, _fill = _tools()
    chunk, decoded = _decode(span)
    texture = tx.parse_texture(decoded, chunk)
    require(chunk.kind == "TXTR" and texture.format_name == "P8", f"{art}: not a P8 texture")
    at = texture.descriptor_offset
    new = sb.p8_texture(sb.Texture(bytearray(decoded[at:at + 0x20]), b"", b""), _rgba(art), palette_cap=palette_max)
    pixels = new.pixels + bytes(-len(new.pixels) % 128)
    head = bytearray(decoded[:chunk.system_bytes])
    head[at:at + 0x20] = new.record
    struct.pack_into("<II", head, at + 4, 0, len(pixels))
    after, fit = _fixed("TXTR", bytes(head) + pixels + new.palette, chunk.system_bytes, span, stored)
    return after, dict(texture=texture.name, fit=fit)


def compile_face_set(span: bytes, palette_max: int = 256, stored: int | None = None) -> tuple[bytes, dict]:
    """The chunk of the second face as a TSET: one picture of its own size for each official but the referee."""
    from . import nfl2k5_scne_builder as sb
    tx, _fill = _tools()
    chunk, decoded = _decode(span)
    texture = tx.parse_texture(decoded, chunk)
    require(chunk.kind == "TXTR" and texture.format_name == "P8", "the second face is not a P8 texture")
    at = texture.descriptor_offset
    template = sb.Texture(bytearray(decoded[at:at + 0x20]), b"", b"")
    video, records = bytearray(), {}
    for name in FACES[1:]:
        new = sb.p8_texture(template, _rgba(f"faces/{name}"), palette_cap=palette_max)
        pixel = len(video)
        video += new.pixels + bytes(-len(new.pixels) % 128)
        struct.pack_into("<II", new.record, 4, pixel, len(video))
        video += new.palette
        records[name] = bytes(new.record)
    records[FACE_SET] = records[FACE_ALIAS]
    head = face_set_head(records)
    after, fit = _fixed("TSET", head + bytes(video), len(head), b"TSET" + span[4:], stored)
    return after, dict(texture="+".join(records), fit=fit)


def face_set_head(records: dict[str, bytes]) -> bytes:
    """The system part of a TSET: count, references, names, descriptors, each reached by a self-relative pointer."""
    size = 0x18 + 0x24 * len(records)
    head = bytearray(size)
    struct.pack_into("<II", head, 0, 0x0D, len(records))
    names, spots = bytearray(), []
    for name in records:
        spots.append(size + len(names))
        names += name.encode("utf-16le") + b"\0\0"
    head += names
    head += bytes(-len(head) % 16)
    for index, (name, record) in enumerate(records.items()):
        base = 0x18 + index * 0x24
        head[base:base + 4] = b"TXTR"
        for field, target in ((base + 4, spots[index]), (base + 8, len(head)), (base + 0x14, 0)):
            struct.pack_into("<i", head, field, target - field + 1)
        head += record
    return bytes(head + bytes(-len(head) % 128))


def _pieces(span: bytes) -> list[bytes]:
    tx, _fill = _tools()
    chunks = tx.parse_chunks(span, allow_trailing=True)
    require([_chunk_name(span, c) for c in chunks] == list(REGION) and all(c.kind == "TXTR" for c in chunks),
            "the row of faces and numbers is not the game's own")
    return [span[c.offset:c.offset + 0x20 + c.stored_size] for c in chunks]


def compile_piece(name: str, span: bytes, palette_max: int, stored: int | None = None) -> tuple[bytes, dict]:
    if name == FACE_SET:
        return compile_face_set(span, palette_max, stored)
    return compile_txtr(span, f"{'faces' if name in FACES else 'numbers'}/{name}", palette_max, stored)


def compile_row(span: bytes, pieces: list[dict]) -> tuple[bytes, dict]:
    """The nine chunks of faces and numbers, each in the stored size its pin gives it; the row keeps its length."""
    out, fits = b"", {}
    for before, piece in zip(_pieces(span), pieces):
        after, detail = compile_piece(piece["name"], before, piece["palette_max"], piece["stored"])
        out += after
        fits[piece["name"]] = detail["fit"]
    require(len(out) == len(span), "the row of faces and numbers changed its length")
    return out, dict(fit=fits)


def _rel(data: bytes, field: int) -> int | None:
    value = struct.unpack_from("<i", data, field)[0]
    return None if value == 0 else field + value - 1


def tset_refs(decoded: bytes) -> list[dict]:
    """The texture references of a decoded TSET: name, descriptor, pixel and palette offsets, size, mips."""
    version, count = struct.unpack_from("<II", decoded, 0)
    require(version == 0x0D and 0 < count < 64, "not a TSET")
    out = []
    for index in range(count):
        base = 0x18 + index * 0x24
        require(decoded[base:base + 4] == b"TXTR", "the TSET reference is not a texture")
        name_at, desc_at = _rel(decoded, base + 4), _rel(decoded, base + 8)
        require(name_at is not None and desc_at is not None, "the TSET reference is incomplete")
        end = name_at
        while decoded[end:end + 2] != b"\0\0":
            end += 2
        _u0, pixel, palette, packed, packed_size, _flags = struct.unpack_from("<6I", decoded, desc_at)
        width = packed_size & 0xFFFF if packed_size else 1 << ((packed >> 20) & 0xF)
        height = packed_size >> 16 if packed_size else 1 << ((packed >> 24) & 0xF)
        out.append(dict(name=decoded[name_at:end].decode("utf-16le"), pixel_offset=pixel, palette_offset=palette,
                        format_code=(packed >> 8) & 0xFF, mip_levels=(packed >> 16) & 0xF, width=width, height=height))
    return out


def joint_quantize(levels_a, levels_b, maximum: int = 256):
    """One shared index image for two pictures of identical structure (the white and the black cap): a deterministic
    median cut over the colour PAIRS of every mip level. Returns (indices per level, palette a, palette b)."""
    import numpy as np
    pairs = np.concatenate([np.concatenate([np.frombuffer(a, np.uint8).reshape(-1, 4),
                                            np.frombuffer(b, np.uint8).reshape(-1, 4)], 1)
                            for a, b in zip(levels_a, levels_b)]).astype(np.int64)
    unique, inverse, counts = np.unique(pairs, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.reshape(-1)
    boxes = [np.arange(len(unique))]
    while len(boxes) < maximum:
        best, best_span = None, 0
        for k, box in enumerate(boxes):
            if len(box) < 2:
                continue
            span = int((unique[box].max(0) - unique[box].min(0)).max())
            if span > best_span:
                best, best_span = k, span
        if best is None:
            break
        box = boxes.pop(best)
        values = unique[box]
        axis = int(np.argmax(values.max(0) - values.min(0)))
        order = box[np.argsort(values[:, axis], kind="stable")]
        weights = np.cumsum(counts[order])
        cut = int(np.searchsorted(weights, weights[-1] / 2.0))
        cut = min(max(cut, 1), len(order) - 1)
        boxes[best:best] = [order[:cut], order[cut:]]
    label = np.zeros(len(unique), np.int64)
    palette = np.zeros((len(boxes), 8), np.int64)
    for k, box in enumerate(boxes):
        label[box] = k
        w = counts[box][:, None]
        palette[k] = (unique[box] * w).sum(0) // w.sum() if len(box) > 1 else unique[box][0]
    indices = label[inverse].astype(np.uint8)
    out, at = [], 0
    for a in levels_a:
        n = len(a) // 4
        out.append(indices[at:at + n].tobytes())
        at += n
    return out, palette[:, :4], palette[:, 4:]


def _palette_payload(palette_rgba) -> bytes:
    import numpy as np
    full = np.zeros((256, 4), np.uint8)
    full[:len(palette_rgba)] = np.asarray(palette_rgba, np.uint8)
    return full[:, [2, 1, 0, 3]].tobytes()


def compile_tset(span: bytes) -> tuple[bytes, dict]:
    """The caps TSET span: both caps written as one shared index chain (four mips) and two palettes."""
    import numpy as np
    tx, _fill = _tools()
    stw = _stw()
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    decoded, _info = tx.decode_chunk(span, chunk)
    refs = {r["name"]: r for r in tset_refs(decoded)}
    require(set(refs) == set(HATS), "the TSET is not the caps")
    white, black = refs["rhat_white"], refs["rhat_black"]
    require(white["pixel_offset"] == black["pixel_offset"] and white["format_code"] == black["format_code"] == 0x0B
            and (white["width"], white["height"], white["mip_levels"]) == (64, 64, 4)
            == (black["width"], black["height"], black["mip_levels"]), "the caps are not the retail layout")
    dims = stw._mip_dimensions(64, 64, 4)
    mips = {}
    for hat in HATS:
        mips[hat] = [level.rgba for level in stw._generate_dynamic_mips(
            np.ascontiguousarray(_rgba(HAT_ART[hat])).tobytes(), dims)]
    indices, pal_white, pal_black = joint_quantize(mips["rhat_white"], mips["rhat_black"])
    swizzled = b"".join(tx.swizzle_2d(chain, w, h, 1) for chain, (w, h) in zip(indices, dims))
    system = chunk.system_bytes
    pixel = system + white["pixel_offset"]
    require(len(swizzled) == sum(w * h for w, h in dims) and pixel + len(swizzled) <= system + white["palette_offset"],
            "the cap index chain does not fit its allocation")
    edited = bytearray(decoded)
    edited[pixel:pixel + len(swizzled)] = swizzled
    for hat, palette in (("rhat_white", pal_white), ("rhat_black", pal_black)):
        at = system + refs[hat]["palette_offset"]
        edited[at:at + 1024] = _palette_payload(palette)
    rebuilt, fit = _refit(span, bytes(edited))
    return rebuilt, dict(palette_entries=int(len(pal_white)), fit=fit)


def compile_hands(span: bytes, tones: dict) -> tuple[bytes, dict]:
    """The hands TSET: only the two palettes change, each colour channel times ``tones[name]`` / 1024 (R, G, B)."""
    chunk, decoded = _decode(span)
    refs = {r["name"]: r for r in tset_refs(decoded)}
    require(set(refs) == set(HANDS), "the TSET is not the hands")
    edited = bytearray(decoded)
    for name, ref in refs.items():
        at = chunk.system_bytes + ref["palette_offset"]
        for entry in range(256):
            for lane, tone in zip((2, 1, 0), tones[name]):      # the palette is B, G, R, A
                k = at + entry * 4 + lane
                edited[k] = min(255, (edited[k] * tone + 512) >> 10)
    rebuilt, fit = _refit(span, bytes(edited))
    return rebuilt, dict(fit=fit)


# --- the disc ----------------------------------------------------------------------------------------------------

def _archive_bytes(archive) -> tuple[Any, bytes]:
    entry = {e.name_id: e for e in archive.entries}.get(name_id(ARCHIVE))
    require(entry is not None, f"{ARCHIVE} is not on this disc")
    return entry, archive.read(entry.virtual_offset, entry.size)


def _chunk_name(raw: bytes, chunk) -> str | None:
    tx, _fill = _tools()
    try:
        if chunk.kind == "SCNE":
            return str(_mm()._scene(raw, chunk)[0].get("name"))
        decoded, _info = tx.decode_chunk(raw, chunk)
        if chunk.kind == "TXTR":
            return tx.parse_texture(decoded, chunk).name
        if chunk.kind == "TSET":
            names = sorted(r["name"] for r in tset_refs(decoded))
            return "rhat" if names == sorted(HATS) else "+".join(names)
    except Exception:  # noqa: BLE001 - an unreadable chunk is simply not one of ours
        return None
    return None


def _find_chunk(raw: bytes, row: dict):
    """The archive chunk of one pin row: at its retail index when it still holds that name, else by kind and name."""
    tx, _fill = _tools()
    chunks = tx.parse_chunks(raw, allow_trailing=True)
    kind = row["kind"]
    if kind == "ROW":                                     # nine chunks: found by the first, read as one span
        hits = [c for c in chunks if c.kind == "TXTR" and _chunk_name(raw, c) == row["name"]]
        require(len(hits) == 1 and hits[0].offset + row["span_size"] <= len(raw), f"{ARCHIVE} has no single {row['name']}")
        return hits[0]
    if row["chunk_index"] < len(chunks):
        chunk = chunks[row["chunk_index"]]
        if chunk.kind == kind and 0x20 + chunk.stored_size == row["span_size"] and _chunk_name(raw, chunk) == row["name"]:
            return chunk
    hits = [c for c in chunks if c.kind == kind and 0x20 + c.stored_size == row["span_size"]
            and _chunk_name(raw, c) == row["name"]]
    require(len(hits) == 1, f"{ARCHIVE} has no single {kind} {row['name']}")
    return hits[0]


def _parts(archive, document: dict) -> list[dict]:
    entry, raw = _archive_bytes(archive)
    out = []
    for row in document["parts"]:
        chunk = _find_chunk(raw, row)
        span = raw[chunk.offset:chunk.offset + row["span_size"]]
        digest = sha(span)
        state = ("retail" if digest == row["retail_sha256"] else "applied" if digest == row["applied_sha256"] else
                 "earlier" if digest in row.get("superseded_sha256", ()) else "foreign")
        out.append(dict(part=row["part"], at=entry.virtual_offset + chunk.offset, size=row["span_size"],
                        chunk_index=chunk.index, state=state, row=row))
    return out


def _read_xbe(source) -> tuple[int, bytes]:
    from . import nfl2k5_throw_tuning as tt
    with open(source, "rb") as image:
        at, size = tt.image_xbe_extent(image.fileno(), Path(source).stat().st_size)
        image.seek(at)
        return at, image.read(size)


def resource_states(source, *, document: dict | None = None) -> dict[str, str]:
    from . import nfl2k5_officials_faces as code
    document = pins() if document is None else _check_pins(document)
    with _outer_image()(source) as archive:
        out = {p["part"]: p["state"] for p in _parts(archive, document)}
    out[CODE_PART] = code.status(_read_xbe(source)[1])
    return out


def image_status(source, *, document: dict | None = None) -> str:
    """'retail', 'applied', 'mixed' (some parts each, or an earlier version's bytes) or 'foreign' (a part is neither)."""
    values = set(resource_states(source, document=document).values())
    if "foreign" in values:
        return "foreign"
    if values == {"retail"}:
        return "retail"
    if values == {"applied"}:
        return "applied"
    return "mixed"


def compile_part(row: dict, span: bytes, source: bytes | None = None, tones: dict | None = None) -> tuple[bytes, dict]:
    """One part from its retail bytes, or (the scene, the caps, the numbers) from an earlier version's."""
    if row["kind"] == "SCNE":
        require(source is not None, "the officials' body needs the coach chunk of the same disc")
        return compile_scene(span, source)
    if row["name"] == HANDS_NAME:
        return compile_hands(span, pins()["hands"] if tones is None else tones)
    if row["kind"] == "TSET":
        return compile_tset(span)
    return compile_row(span, row["pieces"])


def _write_all(archive, plan: list[tuple[int, bytes, bytes]]) -> None:
    written: list[tuple[int, bytes]] = []
    try:
        for at, before, after in plan:
            require(archive.read(at, len(before)) == before, "an officials span changed after preflight")
            require(archive.write(at, after) == len(after), "short officials write")
            written.append((at, before))
            require(archive.read(at, len(after)) == after, "officials read-back differs")
    except BaseException:
        for at, before in reversed(written):
            archive.write(at, before)
        raise


def plan_image(source, *, document: dict | None = None, progress=None) -> tuple[list, list[dict]]:
    """Compile every retail part of ``source`` (read only): ([(virtual offset, before, after)], receipt rows)."""
    document = pins() if document is None else _check_pins(document)
    say = progress or (lambda message, done, total: None)
    plan, rows = [], []
    with _outer_image()(source) as archive:
        parts = _parts(archive, document)
        require(all(p["state"] != "foreign" for p in parts),
                "an officials texture or the referee scene is neither the retail nor the 2026 bytes; rebuild from "
                "a supported USA source")
        source = source_span(archive)
        require(sha(source) == document["source"]["sha256"] or all(p["state"] == "applied" for p in parts),
                f"{SOURCE_ARCHIVE}, the coach model the officials are measured from, is not the retail one; rebuild from "
                "a supported USA source")
        for index, part in enumerate(parts):
            row = part["row"]
            out = dict(part=part["part"], chunk_index=part["chunk_index"], virtual_offset=part["at"], size=part["size"],
                       state_before=part["state"])
            if part["state"] != "applied":
                say(f"2026 officials: {part['part']}", index, len(parts))
                before = archive.read(part["at"], part["size"])
                after, detail = compile_part(row, before, source, document["hands"])
                require(sha(after) == row["applied_sha256"], f"{part['part']}: the compiled bytes differ from the pin")
                plan.append((part["at"], before, after))
                out.update(written=True, before_sha256=sha(before), after_sha256=sha(after),
                           changed_bytes=sum(a != b for a, b in zip(before, after)), **detail)
            else:
                out.update(written=False, changed_bytes=0)
            rows.append(out)
    return plan, rows


def apply_to_image(target, *, document: dict | None = None, progress=None) -> dict[str, Any]:
    """Build-only: ``target`` is the caller's disposable output image. Retail or already-applied parts only."""
    document = pins() if document is None else _check_pins(document)
    from . import nfl2k5_officials_faces as code
    xbe_at, xbe = _read_xbe(target)
    patched, code_receipt = code.apply(xbe)               # refuses a foreign loader before anything is written
    require(len(patched) == len(xbe), "the officials' loader change may not grow the game's program")
    plan, rows = plan_image(target, document=document, progress=progress)
    with _outer_image()(target, writable=True) as archive:
        _write_all(archive, plan)
    if code_receipt["changed_bytes"]:
        with open(target, "r+b") as image:                # the pictures first: an unpatched loader still finds its faces
            image.seek(xbe_at)
            image.write(patched)
    state = image_status(target, document=document)
    require(state == "applied", f"the 2026 officials failed their read-back on the copy ({state})")
    return dict(label=LABEL, option=BUILD_KEY, state=state, runtime_witnessed=False, parts=rows, code=code_receipt, written=len(plan),
                already_applied=len(rows) - len(plan), changed_bytes=sum(r["changed_bytes"] for r in rows) + code_receipt["changed_bytes"])


def verify(source, *, enabled: bool = True, document: dict | None = None) -> dict[str, Any]:
    state = image_status(source, document=document)
    require(state == ("applied" if enabled else "retail"), "the 2026 officials do not match the request")
    return dict(state=state, enabled=enabled, label=LABEL, runtime_witnessed=False)


# --- pins (development) ------------------------------------------------------------------------------------------

def fit_row(span: bytes, share: float = 0.40) -> list[dict]:
    """How the row is divided: every number at its best palette, the rest shared by the referee's face and the set."""
    spans = dict(zip(REGION, _pieces(span)))
    room = len(span) - 0x20 * len(REGION)
    need = lambda name, size: (compile_piece(name, spans[name], size, room // 16 * 16)[1]["fit"]["encoded"] + 31) // 16 * 16  # noqa: E731
    stored = {n: need(n, 256) for n in REGION if n in NUMBERS}
    rest = room - sum(stored.values())
    palettes = {}
    for name, limit in (("rface_00", int(rest * share)), (FACE_SET, None)):
        limit = rest - stored["rface_00"] if limit is None else limit
        for size in PALETTE_LADDER:
            stored[name], palettes[name] = need(name, size), size
            if stored[name] <= limit:
                break
        else:
            raise ModernOfficialsError(f"{name} does not fit: {stored[name]} of {limit}")
    stored[FACE_SET] = rest - stored["rface_00"]
    return [dict(name=n, stored=stored[n], palette_max=palettes.get(n, 256)) for n in REGION]


def record_pins(retail_image, tones: dict, earlier: dict | None = None, earlier_image=None) -> dict:
    """The pin document from a retail USA image and the shipped art. ``earlier``: the pins of the version before, whose
    applied digests stay accepted as a source; ``earlier_image``: a disc built by it (for the row of nine chunks)."""
    art = {name: sha(art_path(name).read_bytes()) for name in ART}
    before = {row["part"]: row for row in (earlier or {}).get("parts", ())}
    rows = []
    tx, _fill = _tools()

    def row_span(raw):
        first = [c for c in tx.parse_chunks(raw, allow_trailing=True) if c.kind == "TXTR" and _chunk_name(raw, c) == REGION[0]]
        require(len(first) == 1, "the row of faces and numbers is missing")
        chunks = [c for c in tx.parse_chunks(raw, allow_trailing=True) if first[0].index <= c.index < first[0].index + len(REGION)]
        return first[0], raw[first[0].offset:chunks[-1].offset + 0x20 + chunks[-1].stored_size]

    with _outer_image()(retail_image) as archive:
        entry, raw = _archive_bytes(archive)
        source = source_span(archive)
    superseded = []
    if earlier_image is not None:
        with _outer_image()(earlier_image) as archive:
            old_span = row_span(_archive_bytes(archive)[1])[1]
        for name, piece in zip(REGION, _pieces(old_span)):
            require(sha(piece) in (before[f"txtr:{name}"]["applied_sha256"] if f"txtr:{name}" in before else sha(piece),),
                    f"{name} on the earlier image is not the released version's")
        superseded = [sha(old_span)]
    chunks = tx.parse_chunks(raw, allow_trailing=True)
    for kind, name, part in (("SCNE", SCENE, "scene:referee"), ("TSET", "rhat", "tset:rhat"),
                             ("TSET", HANDS_NAME, "tset:rhand"), ("ROW", REGION[0], "row:faces_numbers")):
        if kind == "ROW":
            chunk, span = row_span(raw)
        else:
            hits = [c for c in chunks if c.kind == kind and _chunk_name(raw, c) == name]
            require(len(hits) == 1, f"the retail {ARCHIVE} has no single {kind} {name}")
            chunk = hits[0]
            span = raw[chunk.offset:chunk.offset + 0x20 + chunk.stored_size]
        row = dict(part=part, kind=kind, name=name, outer_index=entry.index, outer_id=f"0x{entry.name_id:08x}",
                   chunk_index=chunk.index, chunk_offset=chunk.offset, span_size=len(span), retail_sha256=sha(span))
        if kind == "ROW":
            row["pieces"] = fit_row(span)
        after, detail = compile_part(row, span, source, tones)
        row.update(applied_sha256=sha(after), fit=detail["fit"])
        row["decoded_bytes"] = [sum(c.system_bytes + c.video_bytes for c in tx.parse_chunks(x, allow_trailing=True))
                                for x in (span, after)]
        old = before.get(part, {})
        row["superseded_sha256"] = [d for d in dict.fromkeys([*old.get("superseded_sha256", ()), old.get("applied_sha256"),
                                                              *(superseded if kind == "ROW" else ())])
                                    if d and d != row["applied_sha256"]]
        rows.append(row)
    return _check_pins(dict(schema=PINS_SCHEMA, label=LABEL, archive=ARCHIVE, art=art, hands=tones,
                            model=sha(MODEL_PATH.read_bytes()), source=dict(archive=SOURCE_ARCHIVE, sha256=sha(source)),
                            parts=rows))


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="2026 NFL officials: status or apply on a disc image copy")
    ap.add_argument("command", choices=("status", "apply"))
    ap.add_argument("image")
    args = ap.parse_args(argv)
    if args.command == "status":
        print(image_status(args.image))
        for key, value in sorted(resource_states(args.image).items()):
            print(f"  {key}: {value}")
        return 0
    receipt = apply_to_image(args.image, progress=lambda m, d, t: print(m, flush=True))
    print(json.dumps({k: v for k, v in receipt.items() if k != "parts"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
