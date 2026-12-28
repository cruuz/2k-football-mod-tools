"""The day picture that helmets mirror: a dark neutral sky with a small sun, so shells keep their club's colour.

Every stadium file holds a small cube picture of its surroundings (TXTR ``reflection``, 128-pixel P8, six faces of five
mips, one palette). The game adds it to the helmet shells: at 0.35 by day outdoors, in full in halls and at night (0x8E880).
The original's day pictures show a flat blue sky, its dusk pictures a brown one, its rain and snow pictures a light grey one,
and the whole crown takes that colour: red leans to pink, pewter to blue, burgundy to mauve.

This step works on the picture alone. A picture whose upward face is a lit sky becomes neutral grey, with nothing brighter
than SKY except real lights, and gets one small sun where the game's own day light stands (0x4E73B0).
A picture without a sky (every night, every hall) stays byte for byte, rows of lamps under a dark roof too: on the shell they
are single bright dots. The stadium's outline round the field stays its own.
Same place, same size, nothing else in the file changes. A second pass changes nothing.

UNWITNESSED in game until a report says otherwise.
"""
from __future__ import annotations

import numpy as np

OWNER = "nfl2k5_helmet_mirror"
LABEL = "UNWITNESSED"
NAME, UP = "reflection", 2                      # the cube's faces: +x -x +y -y +z -z
EDGE, FACES, STRIDE, LEVELS = 128, 6, 21888, 5
PALETTE_AT = STRIDE * FACES - 64
LIT = 40.0                                      # one flat grey above this (a sky has 65 to 94) ...
OPEN = 0.33                                     # ... on this much of the upward face is a sky; roof edges may cover the rest
SKY = 22                                        # the brightest surroundings: 8 of 255 on the shell at the day strength
LIGHTS = 1.25                                   # what is this much brighter than the sky is a light and keeps its brightness
SUN = (0.433, 0.866, 0.25)                      # the direction of the game's outdoor day light
CORE, GLOW = 0.055, 0.16                        # radius of the sun and of its glow, in units of the direction
RAMP = (40, 64, 96, 136, 184, 255)              # its steps; the same six palette places in every file


class HelmetMirrorError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise HelmetMirrorError(message)


def _tools():
    from . import nfl2k5_modern_metlife as ml
    return ml._tools()[0]


def _chunk(data):
    tx = _tools()
    found = []
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind == "TXTR":
            decoded, _ = tx.decode_chunk(data, chunk)
            info = tx.parse_texture(decoded, chunk)
            if info.name == NAME:
                found.append((chunk, bytes(decoded), info))
    if not found:
        return None
    require(len(found) == 1, f"the file carries {len(found)} pictures named {NAME}")
    chunk, _decoded, info = found[0]
    require((info.format_name, info.width, info.height, info.mip_levels, info.pixel_offset, info.palette_offset)
            == ("P8", EDGE, EDGE, LEVELS, 0, PALETTE_AT), "the mirrored picture is not the 128-pixel cube")
    return found[0]


def _levels():
    at = 0
    for level in range(LEVELS):
        edge = EDGE >> level
        yield at, edge
        at += edge * edge


def _sun(face, edge):
    """0 to len(RAMP) for each pixel of one face: 0 outside the glow, the last step inside the sun."""
    if face != UP:
        return np.zeros((edge, edge), int)
    axis = (np.arange(edge) + .5) * 2 / edge - 1
    ray = np.stack([np.tile(axis, (edge, 1)), np.ones((edge, edge)), np.tile(axis[:, None], (1, edge))], -1)
    ray /= np.linalg.norm(ray, axis=-1, keepdims=True)
    away = np.linalg.norm(ray - np.array(SUN) / np.linalg.norm(SUN), axis=-1)
    core = max(CORE, 1.0 / edge)                                            # the small levels keep one lit pixel
    level = np.clip((GLOW - away) / (GLOW - core), 0, 1)
    return np.ceil(level ** 2 * len(RAMP) - 1e-9).astype(int)


def sky_grey(top):
    """The grey of the sky among an upward face's greys, or None without a sky: one flat tone on a good part of the face."""
    values, counts = np.unique(np.asarray(top).round(), return_counts=True)
    counts = np.where(values > LIT, counts, 0)
    return float(values[np.argmax(counts)]) if counts.max() >= OPEN * len(top) else None


def neutral(decoded, system):
    """The decoded chunk with a neutral day picture, or None when it shows no sky."""
    tx = _tools()
    out = np.frombuffer(decoded, np.uint8).copy()
    at = system + PALETTE_AT
    palette = out[at:at + 1024].reshape(256, 4).copy()                      # blue, green, red, alpha
    grey = palette[:, :3].astype(float).mean(1)
    top = out[system + UP * STRIDE + EDGE * EDGE:][:(EDGE // 2) ** 2]
    sky = sky_grey(grey[top])
    if sky is None:
        return None
    level = np.where(grey > sky * LIGHTS, grey, np.minimum(grey, SKY)).round().astype(int)
    kept = 256 - len(RAMP)
    table = np.zeros(256, np.uint8)                                         # every old place -> the first with its grey
    colours, seen = np.zeros((256, 4), np.uint8), {}
    for i in range(256):
        g = int(level[i])
        if g not in seen:
            seen[g] = len(seen)
            colours[seen[g]] = (g, g, g, 255)
        table[i] = seen[g]
    require(len(seen) <= kept, "the picture needs too many greys")
    for k, g in enumerate(RAMP):
        colours[kept + k] = (g, g, g, 255)
    for face in range(FACES):
        for start, edge in _levels():
            a = system + face * STRIDE + start
            flat = table[out[a:a + edge * edge]]
            steps = _sun(face, edge)
            if steps.any():
                picture = np.frombuffer(tx.unswizzle_2d(flat.tobytes(), edge, edge, 1), np.uint8).reshape(edge, edge).copy()
                picture[steps > 0] = kept + steps[steps > 0] - 1
                flat = np.frombuffer(tx.swizzle_2d(picture.tobytes(), edge, edge, 1), np.uint8)
            out[a:a + edge * edge] = flat
    out[at:at + 1024] = colours.reshape(-1)
    return out.tobytes()


def _fitted(span, chunk, decoded):
    """None for a dark sky, else (the packed chunk or None, the picture). The quick packer comes first, filled to the last
    byte or a few short of it: the unpacker refuses a stream whose last group of eight ends exactly there. The shared fitter
    would then try its thorough packer, half a minute a picture."""
    from . import nfl2k5_stadium_light as light
    tx = _tools()
    import nfl_vc_lz_fill as fill                    # tools/, on the path since _tools()
    new = neutral(decoded, chunk.system_bytes)
    if new is None:
        return None
    head, room, scratch = tx.HEADER.size, chunk.stored_size, tx.HEADER.unpack_from(span)[5]
    try:
        packed = tx.compress_vc_lz(new, stream_tag=int.from_bytes(span[head + 4:head + 8], "little"), offset_bits=span[head + 8],
                                   max_encoded_size=room, verify_roundtrip=False)[0]
        for short in range(min(scratch, 3) + 1):
            if len(packed) >= room - short:
                break
            body = fill.fill_stream(packed, new, room - short, slack=0)[0]
            body += bytes(room - len(body))
            try:
                tx.check_vc_lz_native(body, room, scratch, new)
            except tx.TxtrError:
                continue
            if tx.decompress_vc_lz(body, len(new))[0] == new:
                return span[:head] + body, new
    except tx.TxtrError:
        pass
    try:
        return light.refit(span, chunk, new), new
    except Exception:  # noqa: BLE001 - a picture that finds no room stays; the caller names the file
        return None, new


def mirror_bundle(data, done=None):
    """(the file, state): applied, dark (night or hall, unchanged), absent or no_room. ``done``: a dictionary that remembers
    finished pictures, because many files carry the same one."""
    found = _chunk(data)
    if found is None:
        return bytes(data), "absent"
    chunk, decoded, _info = found
    span = bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
    done = {} if done is None else done
    if span not in done:
        done[span] = _fitted(span, chunk, decoded)
    if done[span] is None:
        return bytes(data), "dark"
    body, new = done[span]
    if body is None:
        return bytes(data), "no_room"
    require(len(body) == len(span), "the mirrored picture changed its room")
    out = bytes(data[:chunk.offset]) + body + bytes(data[chunk.offset + len(body):])
    require(_chunk(out)[1] == new, "the mirrored picture reads back differently")
    return out, "applied"


def bundle_names():
    return tuple(f"{kind}{k:02d}{t}{w}.iff" for kind in "sha" for k in range(60) for t in "da" for w in "drs")


def apply_to_image(target, *, progress=None):
    """Build step after the last writer of a stadium file: every lit sky the helmets mirror becomes neutral, in place."""
    from . import nfl2k5_modern_metlife as ml
    from . import nfl2k5_stadium_light as light
    say = progress or (lambda message, done, total: None)
    receipt = dict(label=LABEL, runtime_witnessed=False, bundles={})
    pins, names, done = light.Receipts(target), bundle_names(), {}
    with ml._outer_image()(str(target), writable=True) as archive:
        ids = {e.name_id: e for e in archive.entries}
        for k, name in enumerate(names):
            e = ids.get(ml.name_id(name))
            if e is None:
                continue
            say(f"Helmet mirror: {name}", k, len(names))
            before = archive.read(e.virtual_offset, e.size)
            after, state = mirror_bundle(before, done)
            receipt["bundles"][name] = state
            if after != before:
                archive.write(e.virtual_offset, after)
                require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
                pins.wrote(name, after)
    pins.save("helmet_mirror", [n for n, s in receipt["bundles"].items() if s == "applied"])
    states = set(receipt["bundles"].values())
    receipt["left"] = sorted(n for n, s in receipt["bundles"].items() if s == "no_room")
    receipt["state"] = "applied" if "applied" in states or states == {"dark"} else "none"
    say("Helmet mirror: done", 1, 1)
    return receipt
