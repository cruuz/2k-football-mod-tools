"""The crowd in the stands in each club's 2026 colours (EXPERIMENTAL / UNWITNESSED).

A home stand package ``NNh{d,r}n.iff`` carries the twelve people the stands are filled with (``p001``..``p006`` and
``p011``..``p016``; ``d`` warm clothes, ``r`` coats). The Super Bowl venue loads ``NNh?s.iff`` (home, the first six) and
``NNa?s.iff`` (visitors, the other six), so only there do two clubs' fans sit in one stadium; in every other game the
home club's package holds everybody and no file knows the visitor.

Each strip is a film: frames of 1,376 A1R5G5B5 texels, each four 16x16 swizzled tiles (head to feet, lying on their
side) of 344 texels: the tile, its 8x8, 4x4, 2x2 and 1x1 copies and 3 texels of filler. Edits made on the strips' linear export
(SOFTDRINK v0.6) were a speckle for that reason; this module only ever maps a texel's own colour, by the garment it
belongs to, so every frame and every small copy stays whole.

Retail paints five or six of the twelve in club colours of 2004 and gives all 32 clubs the same woman in a Packers
green top, the same woman in burgundy and two dark-skinned people in twelve. Here those garments take the club's 2026
colours, the second garment colour is the club's second colour, white, grey and dark neutrals stay for the rest, and
three people get darker skin and hair. Nothing of the strips ships with the Studio, not even an outline: the build reads
the 32 clubs' strips off the retail disc the user chose and works out what each texel is (cloth in the first or second
colour, skin) from what differs between them (``labels_from``), and where a strip repeats, which packs it into its span
(``plans_for``). Light and folds come from the Dolphins' strips, whose two bright colours keep the most shading.
``data/nfl2k5_stadium_crowd/colours.json`` holds the club colours and checksums.
The empty seats between the people are a picture of their own (``seat``); see ``SEATS_FROM``.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

OWNER = "nfl2k5_stadium_crowd"
LABEL = "EXPERIMENTAL / UNWITNESSED"
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_stadium_crowd"
COLOURS_PATH = DATA_DIR / "colours.json"
MASTER = "14"
PEOPLE = tuple(f"p{n:03d}" for n in (1, 2, 3, 4, 5, 6, 11, 12, 13, 14, 15, 16))
FRAME, TILE = 1376, 344
KEEP, FIRST, SECOND, OTHER, SKIN, PLAIN = range(6)
#: (red, green, blue) share kept by the skin and hair of a person: darker people among the twelve
TONES = {"p004": (.90, .84, .80), "p006": (.62, .54, .49), "p014": (.50, .42, .38)}
SHADES = (31, 20, 14, 10, 8, 6, 5, 4)                # cloth shading steps tried until the strip fits its span


class StadiumCrowdError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise StadiumCrowdError("stadium crowd: " + message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _tx():
    from . import nfl2k5_modern_metlife as ml
    return ml._tools()[0]


@lru_cache(maxsize=1)
def colours():
    return json.loads(COLOURS_PATH.read_text(encoding="utf-8"))["clubs"]


def enabled() -> bool:
    """False when colours.json says ``"enabled": false``: the crowd keeps its old colours on purpose; nothing else changes."""
    return json.loads(COLOURS_PATH.read_text(encoding="utf-8")).get("enabled", True) is not False


def file_names():
    """Every package this step writes."""
    return tuple(f"{c}{kind}.iff" for c in sorted(colours()) for kind in ("hdn", "hrn", "hds", "hrs", "ads", "ars"))


def strips(data):
    """{name: (chunk, decoded bytes, offset, texels)} of the people strips of a stand package."""
    import numpy as np
    tx, out = _tx(), {}
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        decoded, _ = tx.decode_chunk(data, chunk)
        info = tx.parse_texture(decoded, chunk)
        if info.name in PEOPLE:
            at = chunk.system_bytes + info.pixel_offset
            out[info.name] = (chunk, bytes(decoded), at, np.frombuffer(decoded, "<u2", offset=at))
    return out


def places(data):
    """{name: (chunk, the bytes before the picture, texels)}: as ``strips``, but only the first 1,024 bytes are unpacked. The
    picture reaches to the end of the chunk, so a repaint needs no more of it."""
    from .nfl2k5_models import decode_vc_lz_prefix
    tx, out = _tx(), {}
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind != "TXTR":
            continue
        body = data[chunk.body_offset:chunk.end_offset]
        head = bytes(decode_vc_lz_prefix(body, 1024) if chunk.compressed else body[:1024])
        info = tx.parse_texture(head, chunk)
        if info.name in PEOPLE:
            at = chunk.system_bytes + info.pixel_offset
            require(at <= len(head) and (chunk.output_size - at) % 2 == 0, f"{info.name}: another header")
            out[info.name] = (chunk, head[:at], (chunk.output_size - at) // 2)
    return out


def rgb_of(v):
    import numpy as np
    return np.stack([(v >> 10) & 31, (v >> 5) & 31, v & 31], -1).astype(float) * 255 / 31


#: What a person may wear besides the club's colours, as the stands show it: white, grey and dark cloth, and brown for the
#: hair and faces of the row in front, which in real stands hides most legs.
#: how bright a club colour is worn at most: its brightest channel, and its brightness as a whole (white, silver, gold)
CLOTH_TOP, CLOTH_LIGHT = 180, 140


def cloth(hexcode):
    """A club colour as cloth in the stands. The game's last step darkens every pixel (x 1.08 - 21), which would swallow
    navy, purple and brown, so the colour is lifted by as much; very dark ones are lifted further to read apart. All three
    channels are scaled together: cutting them off one by one turned gold into lemon green. No cloth is brighter or purer
    than the shirts of the original's crowd: a stand of neon shirts reads as confetti."""
    import numpy as np
    c = np.array([int(hexcode[i:i + 2], 16) for i in (1, 3, 5)], float)
    if c.max() < 24:
        return np.array([56., 56., 58.])
    c = c * 1.15 + 18
    c = c * min(max(1.0, 110 / c.max()), CLOTH_TOP / c.max())
    return c * min(1.0, CLOTH_LIGHT / (c @ np.array([.3, .59, .11])))


PLAIN_CLOTH = {"W": (192, 192, 195), "G": (112, 114, 120), "D": (60, 61, 68), "K": (122, 98, 82)}
DYED = (FIRST, SECOND, OTHER)


def garment(row, kind, person):
    """The colour of one garment. ``mix`` in colours.json gives each of the twelve people one letter for the top: F the
    club's first colour, S its second, else a letter of PLAIN_CLOTH. SECOND is the stripe or sash on it."""
    import numpy as np
    if kind == SECOND:
        return cloth(row["second"])
    letter = row["mix"][PEOPLE.index(person)]
    if letter in PLAIN_CLOTH:
        return np.array(PLAIN_CLOTH[letter], float)
    return cloth(row.get("in_stands", row["first"]) if letter == "F" else row["second"])


# --- the figure and its small copies ------------------------------------------------------------------------------------
# A tile is the 16x16 picture and its 8x8, 4x4, 2x2 and 1x1 copies, all swizzled, so the texels a small one stands for lie
# one after the other. The game shows the small copies from the play camera, and the original's grow calmer the smaller
# they are, since each is an average. So a small copy here is the original's own, with the average of what the dye changed
# in the big picture added: where nothing is dyed it is the original's texel, bit for bit.

#: where a copy starts in the tile, big texels per small one, share of the change it takes (the original's smallest copies
#: are flatter than a plain average, so a full change would make them busier than they were)
COPIES = ((256, 4, 1.), (320, 16, .92), (336, 64, .42), (340, 256, .64))
EIGHTHS = 8


def recipe(master, label, person, steps):
    """(rows, whole number per texel): what a texel is made of, the same for every club. A row is alpha, a fixed colour
    (31sts) and for each of DYED how many eighths of the texel it covers and its shade step."""
    import numpy as np
    rgb = rgb_of(master)
    value = rgb.max(1)
    fixed = rgb.copy()                                                          # what no club changes
    m = label == SKIN
    if m.any():
        fixed[m] = rgb[m] * np.array(TONES[person])
    m = label == PLAIN
    fixed[m] = value[m][:, None]
    parts = np.zeros((len(master), len(DYED), 2))                               # share, shade
    for k, kind in enumerate(DYED):
        m = label == kind
        if m.any():
            parts[m, k, 0] = 1
            parts[m, k, 1] = np.clip(value[m] / max(np.percentile(value[m], 92), 1), 0, 1.25)
            fixed[m] = 0
    whole = len(master) // FRAME * FRAME
    tiles = np.arange(whole).reshape(-1, TILE)
    big = tiles[:, :256]
    solid = (master[big] >= 0x8000).astype(float)
    for start, count, taken in COPIES:
        small = tiles[:, start:start + 256 // count]
        shape = (len(tiles), 256 // count, count)
        n = np.maximum(solid.reshape(shape).sum(2), 1)
        mean = lambda a: (a * solid.reshape(shape + (1,) * (a.ndim - 3))).sum(2) / n.reshape(n.shape + (1,) * (a.ndim - 3))
        share = parts[big, :, 0].reshape(*shape, -1)
        shade = mean(parts[big].prod(3).reshape(*shape, -1)) / np.maximum(mean(share), 1e-9)
        parts[small, :, 0] = np.round(mean(share) * taken * EIGHTHS) / EIGHTHS
        parts[small, :, 1] = shade
        change = mean((fixed[big] - rgb[big]).reshape(*shape, 3))
        fixed[small] = rgb[small] + np.where(mean((label[big] != KEEP).astype(float).reshape(*shape, 1)) > 0, change * taken, 0)
    out = np.column_stack([master >> 15, np.clip(np.floor(fixed * 31 / 255 + .5), 0, 31),
                           np.round(parts[:, :, 0] * EIGHTHS), np.round(parts[:, :, 1] * steps) * (parts[:, :, 0] > 0)]).astype(np.int64)
    out[master < 0x8000, 1:] = 0
    key = out[:, 0]
    for k in range(1, out.shape[1]):
        key = key * 64 + out[:, k]
    _key, first, index = np.unique(key, return_index=True, return_inverse=True)
    return out[first], index.reshape(-1)


# --- what a texel is ------------------------------------------------------------------------------------------------

def hsv(v):
    import numpy as np
    rgb = rgb_of(v) / 255
    mx, mn = rgb.max(1), rgb.min(1)
    c = np.maximum(mx - mn, 1e-9)
    r, g, b = rgb.T
    h = np.where(mx == r, ((g - b) / c) % 6, np.where(mx == g, (b - r) / c + 2, (r - g) / c + 4)) * 60
    return h, (mx - mn) / np.maximum(mx, 1e-9), mx


def rows_of_strip():
    """The height (0 top .. 63 bottom of the upright person) of each of a frame's 1,376 texels, small levels included."""
    import numpy as np
    out = []
    for tile in range(4):
        for size in (16, 8, 4, 2, 1):
            for t in range(size * size):
                x = sum(((t >> (2 * b)) & 1) << b for b in range(4))
                out.append(tile * 16 + (x + .5) * 16 / size)
        out += [-1] * 3
    return np.array(out)


def chair_of(strips):
    """The one chair every seated person is drawn on: per texel of a frame the value most people share, 0 where none."""
    import numpy as np
    frames = [v[:len(v) // 1376 * 1376].reshape(-1, 1376) for v in strips]
    where, rows = np.zeros(1376, np.uint16), rows_of_strip()
    grey = lambda v: hsv(np.array([v], np.uint16))[1][0] < .12
    for t in np.nonzero((rows > 31) & (rows < 51.5))[0]:
        shows = {}
        for i, f in enumerate(frames):
            for v in np.unique(f[:, t]):
                if v >= 0x8000:
                    shows.setdefault(int(v), set()).add(i)
        best = max(shows, key=lambda v: (len(shows[v]), v), default=0)
        if best and len(shows[best]) >= 4 and grey(best):
            where[t] = best
    return where


def label_of(person, stack, codes, chair):
    """Labels of one strip from all clubs' texels (clubs, n)."""
    import numpy as np
    base = stack[codes.index(MASTER)]
    solid = base >= 0x8000
    out = np.zeros(len(base), np.uint8)
    levels = rgb_of(stack.reshape(-1)).reshape(*stack.shape, 3) * 31 / 255
    spread = (np.percentile(levels, 85, axis=0) - np.percentile(levels, 15, axis=0)).max(1)      # club cloth differs a lot
    hue, colour, _v = hsv(base)                                                # hair, white shoulders and numbers stay
    varies = solid & (spread >= 3.5) & (colour > .22) & (((hue > 150) & (hue < 215)) | (hue < 50))
    out[solid & (colour <= .22) & (colour > .04) & (hue > 140) & (hue < 230) & (stack != base).any(0)] = PLAIN
    h, s, _v = hsv(stack[codes.index("05")])
    out[varies] = np.where((h < 50) & (s > .45), SECOND, FIRST)[varies]
    free = solid & ~varies & (out == 0)
    h, s, v = hsv(base)
    if person == "p004":
        out[free & (h > 85) & (h < 175) & (s > .25)] = FIRST
    if person == "p005":
        out[free & ((h < 14) | (h > 340)) & (s > .55)] = OTHER
    if person == "p012":
        out[free & (h > 190) & (h < 250) & (s > .16)] = OTHER
    whole = len(base) // 1376 * 1376
    seat = np.zeros(len(base), bool)
    seat[:whole] = (base[:whole] == np.tile(chair, whole // 1376)) & solid[:whole]
    seat &= ~varies
    if person == "p002":                                                       # a grey sweater no club ever dyed
        upper = np.zeros(len(base), bool)                                      # not his trousers
        rows = np.tile(rows_of_strip(), whole // 1376)
        body = (rows >= 0) & solid[:whole] & ~seat[:whole]
        head = np.where(body, rows, 99).reshape(-1, 1376).min(1)
        upper[:whole] = rows < np.repeat(head + .46 * (62 - head), 1376)
        out[free & ~seat & upper & (s < .12) & (v > .1)] = OTHER
    # trousers, skirts and the chair stay the original's: dark and muted under the bright tops, they are what keeps the
    # rows of a stand apart
    if person in TONES:
        out[free & (out == 0) & (h > 8) & (h < 62) & (s > .16)] = SKIN
    out[:whole].reshape(-1, TILE)[:, 256:] = KEEP                              # the small copies follow the big picture
    return out


def _unpack_strips(data):
    """Worker: {person: texel bytes} of one package."""
    return {p: v[3].tobytes() for p, v in strips(data).items()}


def labels_from(read, *, workers=None, progress=None):
    """{weather + person: one label per texel}, from all clubs' home strips of the retail disc."""
    import numpy as np
    from . import nfl2k5_late_steps as late
    codes, out = sorted(colours()), {}
    pins = json.loads(COLOURS_PATH.read_text(encoding="utf-8"))["labels_sha256"]
    packages = [read(f"{c}h{weather}n.iff") for weather in "dr" for c in codes]
    cache = late.StepCache.open("crowd-labels", ("mod_editor/core/nfl2k5_stadium_crowd.py", "tools/nfl_txtr.py"))
    key = cache.key([sha(data) for data in packages]) if cache else None
    known = cache.get(key) if cache else None
    if known and all(sha(known.get(k, b"")) == pin for k, pin in pins.items()):
        return {k: np.frombuffer(v, np.uint8) for k, v in known.items()}
    films = []
    for film in late.ordered_map(_unpack_strips, packages, workers or late.worker_count(len(packages), per_worker_mb=150)):
        films.append(film)
        if progress:
            progress(f"Reading the original crowds, {len(films)} of {len(packages)}", len(films), len(packages))
    for i, weather in enumerate("dr"):
        every = {c: {p: np.frombuffer(v, "<u2") for p, v in films[i * len(codes) + k].items()} for k, c in enumerate(codes)}
        chair = chair_of([every[MASTER][p] for p in PEOPLE])
        for person in PEOPLE:
            got = label_of(person, np.stack([every[c][person] for c in codes]), codes, chair)
            require(sha(got.tobytes()) == pins[weather + person], f"{person}: the clubs' strips are not the retail ones")
            out[weather + person] = got
    if cache:
        cache.put(key, {k: v.tobytes() for k, v in out.items()})
    return out


def classes(master, label, person, steps):
    """One small number per texel; texels of one number get one colour in every club. The packing plans rest on it."""
    return recipe(master, label, person, steps)[1]


def paint(master, label, club, person, steps=31):
    """The master strip in one club's colours; alpha and every texel no dye touches stay."""
    import numpy as np
    rows, index = recipe(master, label, person, steps)
    out = rows[:, 1:4] * 255 / 31
    for k, kind in enumerate(DYED):
        share, part = rows[:, 4 + k, None] / EIGHTHS, rows[:, 4 + len(DYED) + k, None] / steps
        if share.any():
            colour = garment(colours()[club], kind, person) * part
            if colour[:, 0].max() >= colour[:, 1].max() > 1.6 * colour[:, 2].max() and colour[:, 1].max() > .6 * colour[:, 0].max():
                colour[:, 1] *= .76 + .24 * part[:, 0]                          # gold in shade turns warm, not olive
            out += share * colour
    q = np.clip(np.floor(out * 31 / 255 + .5), 0, 31).astype(np.uint16)
    return ((rows[:, 0].astype(np.uint16) << 15) | (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2])[index].astype("<u2")


# --- does it read as well as the original? -------------------------------------------------------------------------------

#: a club's figures against the original's of the same package, at the picture and its 8, 4 and 2 texel copies: spread of
#: brightness, step to the texel above, step to the one beside it (at most this much more), and share of colour
CALM = {"spread": 1.08, "above": 1.12, "beside": 1.12, "colour": 1.45}


def busyness(texels):
    """[{spread, above, beside, colour}] of one package's people ({person: texels}), from the picture down to the 2x2 copy."""
    import numpy as np
    out = []
    for start, size in ((0, 16), (256, 8), (320, 4), (336, 2)):
        t = np.arange(size)
        swizzle = sum((((t >> b) & 1) << (2 * b))[None] | (((t >> b) & 1) << (2 * b + 1))[:, None] for b in range(4))
        rows = {k: [] for k in CALM}
        for v in texels.values():
            v = np.asarray(v)
            f = v[:len(v) // FRAME * FRAME].reshape(-1, 4, TILE)[:, :, start:start + size * size][:, :, swizzle]
            f = np.concatenate([f[:, i] for i in range(4)], 2).transpose(0, 2, 1)      # upright people: frame, height, width
            on = f >= 0x8000
            rgb = rgb_of(f.reshape(-1)).reshape(*f.shape, 3)
            light = rgb @ np.array([.3, .59, .11])
            rows["spread"].append(light[on])
            rows["above"].append(np.abs(np.diff(light, axis=1))[on[:, 1:] & on[:, :-1]])
            rows["beside"].append(np.abs(np.diff(light, axis=2))[on[:, :, 1:] & on[:, :, :-1]])
            c = rgb[on]
            rows["colour"].append((c.max(1) - c.min(1)) / np.maximum(c.max(1), 20))
        rows = {k: np.concatenate(v) for k, v in rows.items()}
        out.append({k: float(v.std() if k == "spread" else v.mean()) for k, v in rows.items()})
    return out


def too_busy(ours, original):
    """What is busier than CALM allows: [(texels a tile, figure, ours, original)]; empty is good."""
    return [(size, k, round(a[k], 2), round(b[k], 2)) for size, a, b in zip((16, 8, 4, 2), ours, original)
            for k, most in CALM.items() if a[k] > b[k] * most + (.02 if k == "colour" else 0)]


# --- the packing plans --------------------------------------------------------------------------------------------------
# Every club's strip is the same picture in other colours, so where it repeats is the same for all of them. The shortest
# VC-LZ parse is found once per strip (over colour classes, not colours) and filled to every stored size a package has; a
# club's colours then drop into the plan's literal places (pack), which takes milliseconds instead of a minute a strip.

BITS, WINDOW, LONGEST = 12, 4095, 18


def copies_of(head, kinds):
    """(distance, length) of the longest copy that could start at each byte of ``head`` and two bytes a texel; of equally
    long ones the nearest. A texel's two bytes only ever repeat together, so the search compares whole texels: half the
    places at half the distances. A copy never overlaps its own output (the game copies backwards)."""
    import numpy as np
    n = len(head) + 2 * len(kinds)
    far, long = np.zeros(n, np.int32), np.zeros(n, np.int32)

    def runs(v, d, least):
        """Where ``v`` repeats ``least`` or more in a row at distance ``d``, and for how long."""
        same = v[d:] == v[:-d]
        if len(same) < least:
            return np.zeros(0, np.int64), None
        start = same[:-1] & same[1:] if least == 2 else same[:-2] & same[1:-1] & same[2:]
        at = np.flatnonzero(start)
        if not len(at):
            return at, None
        ends = np.append(np.flatnonzero(~same), len(same))
        return at, ends[np.searchsorted(ends, at)] - at
    for d in range(3, min(WINDOW, len(head) - 1) + 1):
        at, run = runs(head, d, 3)
        if len(at):
            run = np.minimum(run, min(LONGEST, d))
            better = run > long[at + d]
            long[at[better] + d], far[at[better] + d] = run[better], d
    v = np.unique(kinds, return_inverse=True)[1].reshape(-1)
    v = v.astype(np.uint16 if v.max() < 65536 else np.uint32)
    lengths, distances = np.zeros((2, len(v)), np.int32), np.zeros((2, len(v)), np.int32)    # from a texel's first, second byte
    for d in range(2, min(WINDOW // 2, len(v) - 1) + 1):
        at, run = runs(v, d, 2)
        if len(at):
            for second in (0, 1):
                size = np.minimum(2 * run - second, min(LONGEST, 2 * d))
                better = size > lengths[second][at + d]
                lengths[second][at[better] + d], distances[second][at[better] + d] = size[better], 2 * d
    for second in (0, 1):
        long[len(head) + second::2], far[len(head) + second::2] = lengths[second], distances[second]
    return far, long


def parse(head, kinds):
    """Shortest parse of ``head`` (bytes) and the texels' ``kinds``: (distance, length) per position on the best path;
    length 1 is a literal. The nearest of equally long copies is taken, the shortest of equal costs."""
    import numpy as np
    far, long = copies_of(np.frombuffer(head, np.uint8), kinds)
    n = len(long)
    cost, step, reach = [0] * (n + 1), [1] * n, long.tolist()
    for i in range(n - 1, -1, -1):
        best, size = cost[i + 1] + 9, 1
        for k in range(3, reach[i] + 1):
            c = cost[i + k] + 17
            if c < best:
                best, size = c, k
        cost[i], step[i] = best, size
    return far.tolist(), step


def tokens_of(parsed):
    """(start, distance, length) arrays of the parse's tokens; a literal has distance 0 and length 1."""
    import numpy as np
    far, step = parsed
    start, at, n = [], 0, len(step)
    while at < n:
        start.append(at)
        at += step[at]
    start = np.array(start, np.int64)
    length = np.asarray(step, np.int64)[start]
    return start, np.where(length > 1, np.asarray(far, np.int64)[start], 0), length


def _size(count, payload):
    return 9 + (count + 7) // 8 + payload


def filled(distance, length, room):
    """The tokens with as many copies written out as literals as fill ``room`` bytes: the earliest that fit, then the tail
    of the last ones (tools/nfl_vc_lz_fill.fill_stream without the picture). None when the stream is longer than ``room``."""
    import numpy as np
    copies = np.flatnonzero(distance)
    count, payload = len(length), len(length) + len(copies)
    if _size(count, payload) > room:
        return None
    size, k, whole, long = _size(count, payload), 0, np.zeros(len(length), bool), length[copies]
    while size < room and k < len(copies):
        counts = count + np.cumsum(long[k:] - 1)
        payloads = payload + np.cumsum(long[k:] - 2)
        fit = _size(counts, payloads) <= room
        run = len(fit) if fit.all() else int(np.argmin(fit))
        if run:
            whole[copies[k:k + run]] = True
            count, payload = int(counts[run - 1]), int(payloads[run - 1])
            size = _size(count, payload)
            k += run
        else:                                                                 # this one is too long: on to a shorter one
            fits = np.flatnonzero(_size(count + long[k:] - 1, payload + long[k:] - 2) <= room)
            if not len(fits):
                break
            k += int(fits[0])
    tail = {}
    for c in copies[::-1]:
        if size >= room:
            break
        if whole[c] or length[c] < 4:
            continue
        splits = [n for n in range(1, int(length[c]) - 2) if _size(count + n, payload + n) <= room]
        if splits:
            tail[int(c)] = splits[-1]
            count, payload = count + splits[-1], payload + splits[-1]
            size = _size(count, payload)
    # every token becomes its copy (kept, maybe shorter) and its literals
    kept = (distance > 0) & ~whole
    literals = np.where(kept, 0, length)
    short = length.copy()
    for c, n in tail.items():
        short[c] -= n
        literals[c] = n
    times = kept + literals
    of = np.repeat(np.arange(len(length)), times)
    first = np.zeros(len(of), bool)
    first[np.cumsum(times) - times] = True
    is_copy = first & kept[of]
    return np.where(is_copy, distance[of], 0), np.where(is_copy, short[of], 1), size


def runs_in_place(distance, length, stored, scratch):
    """Whether the game's decoder can unpack the stream in its own buffer (tools/nfl_txtr.check_vc_lz_native without the
    picture): no byte is overwritten before it is read, and the flag byte fetched behind the last group is still inside."""
    import numpy as np
    size = np.where(distance > 0, 2, 1)
    k = np.arange(len(length))
    end = np.cumsum(length)
    start = int(end[-1]) + scratch - stored
    source = start + 9 + np.cumsum(size) - size + k // 8 + 1
    after = source + size                                                     # where the next flag byte lies
    group = k % 8 == 7
    return bool(start >= 0 and (source >= end - length).all() and (after[group] < start + stored).all()
                and (after[group][:-1] >= end[group][:-1]).all())


def plan(tokens, stored, scratch):
    """uint16 match codes with 0xFFFF for a literal, filled to ``stored``; None when it does not fit. The game's decoder
    fetches the next flag byte before it sees the end, so a stream of whole flag groups needs a spare byte behind it."""
    import numpy as np
    _start, distance, length = tokens
    for room in (stored, stored - 1, stored - 2, stored - 3):
        got = filled(distance, length, room)
        if got is None:
            break
        far, long, _used = got
        codes = np.where(far > 0, far | ((long - 3) << BITS), 0xFFFF).astype(np.uint16)
        if not (codes[far > 0] == 0xFFFF).any() and runs_in_place(far, long, stored, scratch):
            return codes
    return None


def _plan_strip(task):
    """Worker: {stored size: (steps, codes)} of one person's strip; a size without room is left out."""
    import numpy as np
    _name, person, master, label, head, wants = task
    out, left = {}, dict(wants)
    for steps in SHADES:
        if not left:
            break
        tokens = tokens_of(parse(head, classes(master, label, person, steps)))
        for stored in sorted(left, reverse=True):
            codes = plan(tokens, stored, left[stored])
            if codes is None:
                break                                                         # a smaller span has no room for it either
            out[stored] = steps, codes
            del left[stored]
    return out


def plans_for(packages, masters, labels, *, workers=None, progress=None):
    """{(weather + person, stored size): (steps, laid out plan)} for every strip size in ``packages`` ((name, bytes) pairs)."""
    import numpy as np
    from . import nfl2k5_late_steps as late
    tx, wants, heads = _tx(), {}, {}
    for name, data in packages:
        for person, (chunk, head, _texels) in places(data).items():
            key = name[3] + person
            require(heads.setdefault(key, head) == head, f"{name} {person}: another header")
            # of several buffers for one size the tightest decides: more scratch only moves the stream further from the picture
            wants.setdefault(key, {}).setdefault(chunk.stored_size, set()).add(tx.HEADER.unpack_from(data, chunk.offset)[5])
    tasks = [(key, key[1:], masters[key[0]][key[1:]], labels[key], heads[key], {n: min(s) for n, s in sizes.items()})
             for key, sizes in sorted(wants.items())]
    # the second build from the same disc finds them again (late steps' cache: keyed by code and input, checked on a hit)
    cache = late.StepCache.open("crowd-plans", ("mod_editor/core/nfl2k5_stadium_crowd.py",))
    keys = [cache.key(t[0], sha(t[2].tobytes()), sha(t[3].tobytes()), sha(t[4]), sorted(t[5].items())) if cache else None for t in tasks]
    known = [cache.get(k) if cache else None for k in keys]
    todo = [t for t, old in zip(tasks, known) if old is None]
    fresh = iter(late.ordered_map(_plan_strip, todo, workers or late.worker_count(len(todo), per_worker_mb=300)))
    out, made = {}, 0
    for task, key, rows in zip(tasks, keys, known):
        if rows is None:
            made += 1
            if progress:
                progress(f"Preparing the crowds, {made} of {len(todo)} (once per disc)", made - 1, len(todo))
            rows = [[stored, steps, codes.tobytes()] for stored, (steps, codes) in sorted(next(fresh).items())]
            if cache:
                cache.put(key, rows)
        out.update({(task[0], stored): (steps, layout(np.frombuffer(codes, np.uint16))) for stored, steps, codes in rows})
    return out


def layout(codes):
    """(stream length, copy starts, sources, lengths, literal places in the stream, in the picture, fixed stream bytes)."""
    import numpy as np
    literal = codes == 0xFFFF
    length = np.where(literal, 1, (codes >> 12) + 3).astype(np.int64)
    start = np.concatenate([[0], np.cumsum(length)])
    size = np.where(literal, 1, 2)
    k = np.arange(len(codes))
    at = 9 + np.concatenate([[0], np.cumsum(size)])[:-1] + k // 8 + 1          # one flag byte before every eight tokens
    total = int(at[-1] + size[-1])
    fixed = np.zeros(total, np.uint8)
    copies = ~literal
    fixed[at[copies]] = codes[copies] & 255
    fixed[at[copies] + 1] = codes[copies] >> 8
    fixed[at[::8] - 1] = np.packbits(copies, bitorder="little")
    return dict(total=total, start=start[:-1][copies], distance=(codes[copies] & 4095).astype(np.int64),
                length=length[copies], at=at[literal], of=start[:-1][literal], fixed=fixed, decoded=int(start[-1]))


def pack(span, body, plan):
    """The chunk ``span`` with ``body`` packed by a plan; None when the picture does not repeat where the plan copies."""
    import numpy as np
    picture = np.frombuffer(body, np.uint8)
    if len(picture) != plan["decoded"] or plan["total"] > len(span) - 32 or span[40] != 12:
        return None
    for k in range(int(plan["length"].max())):
        on = plan["length"] > k
        to = plan["start"][on] + k
        if (picture[to] != picture[to - plan["distance"][on]]).any():
            return None
    stream = plan["fixed"].copy()
    stream[:9] = np.frombuffer(span[32:41], np.uint8)                          # size, tag and offset bits stay
    stream[plan["at"]] = picture[plan["of"]]
    return span[:32] + stream.tobytes() + bytes(len(span) - 32 - plan["total"])


def crowd_bundle(data, name, masters, labels, plans, done=None):
    """(package of the same size, receipt). ``masters``: {"d"|"r": the master club's retail strips' texels by person}."""
    from . import nfl2k5_modern_metlife as ml
    import numpy as np
    club, weather = name[:2], name[3]
    require(club in colours(), f"{name}: no club colours")
    tx, out, rows = _tx(), bytearray(data), []
    for person, (chunk, head, texels) in sorted(places(data).items()):
        master, label = masters[weather][person], labels[weather + person]
        require(len(master) == texels == len(label), f"{name} {person}: another strip size")
        span = bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
        key = (club, weather, person, sha(span))                               # the Super Bowl packages repeat the strips
        if done is not None and key in done:
            fitted, row = done[key]
            out[chunk.offset:chunk.offset + len(span)] = fitted
            rows.append(row)
            continue
        planned = plans.get((weather + person, chunk.stored_size))
        if planned is not None:
            steps, plan = planned
            fitted = pack(span, head + paint(master, label, club, person, steps).tobytes(), plan)
            if fitted is not None:
                out[chunk.offset:chunk.offset + len(span)] = fitted
                rows.append(dict(person=person, state="applied", refit=fitted != span, steps=steps, planned=True))
                if done is not None:
                    done[key] = fitted, rows[-1]
                continue
        decoded = bytes(tx.decode_chunk(data, chunk)[0])
        for steps in SHADES:
            body = head + paint(master, label, club, person, steps).tobytes()
            if body == decoded:
                rows.append(dict(person=person, state="applied", refit=False))
                break
            try:
                fitted = ml.fit_span(span, body)[0]
            except Exception:  # noqa: BLE001 - the fitter's own error means "does not fit"
                continue
            require(len(fitted) == len(span), "a refit left its span")
            back, _ = tx.decode_chunk(fitted, tx.parse_chunks(fitted, allow_trailing=True)[0])
            require(bytes(back) == body, "refit read-back differs")
            out[chunk.offset:chunk.offset + len(span)] = fitted
            rows.append(dict(person=person, state="applied", refit=True, steps=steps))
            break
        else:
            rows.append(dict(person=person, state="no_room"))
        if done is not None:
            done[key] = bytes(out[chunk.offset:chunk.offset + len(span)]), rows[-1]
    require(len(out) == len(data), f"{name}: the package changed size")
    return bytes(out), dict(package=name, people=rows, before_sha256=sha(data), after_sha256=sha(out))


#: the empty seats between the people are a picture of their own in the same package, and eight clubs' have another colour than their
#: stands, six of them that of a stadium they left or rebuilt: {club: whose retail seats have the right colour}. Photos: Atlanta red
#: (was the Georgia Dome's teal), Miami aqua (was orange), the MetLife Stadium of both New York clubs grey (was red), SoFi Stadium's
#: charcoal for the Rams (was red) and the Chargers (was navy), Philadelphia's dark grey green (was blue), Seattle's blue upper and
#: lower decks (was grey, which only the club level is; photo of 2017).
SEATS_FROM = {"01": "00", "14": "01", "18": "20", "19": "20", "21": "20", "23": "20", "24": "20", "26": "16"}
SEAT = "seat"


def seat_of(data):
    """(chunk, decoded bytes, where the picture starts) of a stand package's empty seat; None in the visitors' packages."""
    tx = _tx()
    for chunk in tx.parse_chunks(data, allow_trailing=True):
        if chunk.kind == "TXTR":
            decoded, _ = tx.decode_chunk(data, chunk)
            info = tx.parse_texture(decoded, chunk)
            if info.name == SEAT:
                return chunk, bytes(decoded), chunk.system_bytes + info.pixel_offset
    return None


def seats_from(read):
    """{club + weather: (bytes before the picture, picture)} of the seats SEATS_FROM needs, from the retail disc."""
    out = {}
    for club, donor in SEATS_FROM.items():
        for weather in "dr":
            found = seat_of(read(f"{donor}h{weather}n.iff"))
            require(found is not None, f"{donor}h{weather}n: no seat picture")
            out[club + weather] = found[1][:found[2]], found[1][found[2]:]
    return out


def fewer_shades(picture, share):
    """``picture`` with its rarest colours (this share of them) each replaced by the nearest one that stays."""
    import numpy as np
    v = np.frombuffer(picture, "<u2")
    values, back, count = np.unique(v, return_inverse=True, return_counts=True)
    solid = np.flatnonzero(values >= 0x8000)
    order = solid[np.argsort(-count[solid], kind="stable")]
    stay = order[:len(order) - int(len(order) * share)]
    rgb, new = rgb_of(values), values.copy()
    for k in order[len(stay):]:
        new[k] = values[stay[np.argmin(((rgb[stay] - rgb[k]) ** 2).sum(1))]]
    return new[back.reshape(-1)].astype("<u2").tobytes()


def reseat(data, name, seats):
    """(package of the same size, state): its empty seats in the colour of the club's stands in 2026."""
    from . import nfl2k5_modern_metlife as ml
    wanted, found = seats.get(name[:2] + name[3]), seat_of(data)
    if wanted is None or found is None:
        return data, "not needed"
    chunk, decoded, at = found
    require(wanted[0] == decoded[:at] and len(wanted[1]) == len(decoded) - at, f"{name}: another seat picture")
    tx, span = _tx(), bytes(data[chunk.offset:chunk.offset + 32 + chunk.stored_size])
    for eighths in range(7):                                                    # the donor's own picture, else fewer shades
        body = wanted[0] + fewer_shades(wanted[1], eighths / 8)
        if body == decoded:
            return data, "applied"
        try:
            fitted = ml.fit_span(span, body)[0]
            break
        except (tx.TxtrError, ml.ModernMetLifeError):
            continue
    else:
        return data, "no_room"
    back, _ = tx.decode_chunk(fitted, tx.parse_chunks(fitted, allow_trailing=True)[0])
    require(len(fitted) == len(span) and bytes(back) == body, f"{name}: seat read-back differs")
    return data[:chunk.offset] + fitted + data[chunk.offset + len(span):], "applied"


def masters_from(read):
    """The master club's texels by weather, read from a disc that still has the retail strips."""
    out = {}
    pins = json.loads(COLOURS_PATH.read_text(encoding="utf-8"))["master_sha256"]
    for weather in "dr":
        got = {p: v[3] for p, v in strips(read(f"{MASTER}h{weather}n.iff")).items()}
        for person, texels in got.items():
            require(sha(texels.tobytes()) == pins[weather + person], f"{MASTER}h{weather}n {person}: not the retail strip")
        out[weather] = got
    return out


def apply_to_image(target, *, retail_source, progress=None):
    """Build step: every club's stand packages in its 2026 colours, in place. ``retail_source``: the disc the user chose
    (the garment labels lie on the retail strips; the copy's own may already be painted)."""
    from . import nfl2k5_modern_metlife as ml
    say = progress or (lambda message, done, total: None)

    with ml._outer_image()(str(retail_source)) as archive:
        ids = {e.name_id: e for e in archive.entries}

        def read(name):
            e = ids[ml.name_id(name)]
            return archive.read(e.virtual_offset, e.size)
        say("Crowd colours: reading the original crowd", 0, 1)
        masters, labels = masters_from(read), labels_from(read, progress=progress)
        seats = seats_from(read)
    receipt, names, done = dict(label=LABEL, runtime_witnessed=False, packages={}), file_names(), {}
    with ml._outer_image()(str(target), writable=True) as archive:
        ids = {e.name_id: e for e in archive.entries}

        def packages():
            for name in names:
                e = ids.get(ml.name_id(name))
                require(e is not None, f"{name} is not on this disc")
                yield name, archive.read(e.virtual_offset, e.size)
        plans = plans_for(packages(), masters, labels, progress=progress)
        for k, name in enumerate(names):
            say(f"Building crowds, {k + 1} of {len(names)}", k, len(names))
            e = ids.get(ml.name_id(name))
            require(e is not None, f"{name} is not on this disc")
            before = archive.read(e.virtual_offset, e.size)
            after, row = crowd_bundle(before, name, masters, labels, plans, done)
            after, seat = reseat(after, name, seats)
            if after != before:
                archive.write(e.virtual_offset, after)
                require(archive.read(e.virtual_offset, e.size) == after, f"{name}: write-back differs")
            receipt["packages"][name] = dict(after_sha256=sha(after), written=after != before, seat=seat,
                                             kept=[r["person"] for r in row["people"] if r["state"] != "applied"])
    say("Crowd colours: done", 1, 1)
    receipt["state"] = "applied"
    return receipt
