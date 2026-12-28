"""The helmets of the menus with sharp marks: the shared pictures helm_h (home, faces left) and helm_a (visitors, face right).

``logos.cdf`` (256) and ``logos128.cdf`` (128) hold one pair for every uniform. SportsCenter's highlight card, the studio wall
and the old Team Select read them by name. The pictures come from tools/loading_show/helmets.py: the game's own helmet with the
clubs' marks from their official files, seen from the place of the old picture and cut off at the same row (CUT). The files hold
nothing below that row: the end of the helmet and the bar are read from the user's own disc while building and joined to the
drawn part (joined). Same slot, same name, same size.

A slot is written only while it shows the picture the new one stands for (a small copy of that is in pins.json), so a user's own
helmet, a club or set without a new picture, and Washington's other name keep what they have. It goes in with the options that
show these pictures large (nfl2k5_menu_areas), behind every other step that paints them."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

from . import nfl2k5_historic_styles as hs
from . import nfl2k5_menu_helmet_w2026 as cards


class _LazyNumpy:
    # the Build panel imports this module for its caption and help text; both studios must open without numpy
    def __getattr__(self, name):
        import numpy
        globals()["np"] = numpy
        return getattr(numpy, name)


np = _LazyNumpy()

ART = Path(__file__).resolve().parents[2] / "data/nfl2k5_sharp_helmets"
SCHEMA = "nfl2k5_sharp_helmets/v1"
CUT = 156                                        # of 256: from this row on the slot keeps its own picture
ROWS, CELLS = 160, (10, 16)                      # of 256: the helmet ends there; the small copy is 16 x 10 cells
NEAR = 4.0                                       # mean step of 255 between the slot and the small copy: the same club 0.2, the next other club 6.8


class SharpHelmetsError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise SharpHelmetsError(message)


@lru_cache(maxsize=1)
def pins():
    doc = json.loads((ART / "pins.json").read_text(encoding="utf-8"))
    require(doc["schema"] == SCHEMA, "unknown list of helmet pictures")
    return doc["cards"]


def small(rgba):
    """16 x 10 means of the helmet's part, colour weighted by alpha: enough to tell the helmets apart, blind to colour steps."""
    a = np.asarray(rgba, dtype=np.float64)
    size, (h, w) = a.shape[1], CELLS
    a = a[:ROWS * size // 256]
    alpha = a[..., 3:] / 255
    return (a[..., :3] * alpha).reshape(h, a.shape[0] // h, w, size // w, 3).mean((1, 3))


def distance(a, b):
    return float(np.abs(np.asarray(a, dtype=float).reshape(-1) - np.asarray(b, dtype=float).reshape(-1)).mean())


def _picture(row):
    from PIL import Image
    data = (ART / row["file"]).read_bytes()
    require(hashlib.sha256(data).hexdigest() == row["sha256"], f"{row['file']}: the picture is damaged")
    with Image.open(ART / row["file"]) as image:
        require(image.mode == "P" and image.size == (row["size"],) * 2, f"{row['file']}: not a picture of 256 colours")
        rgb, alpha = image.getpalette("RGB"), image.info.get("transparency", b"")
        index = np.asarray(image, dtype=np.uint8)
    palette = np.zeros((256, 4), np.uint8)
    palette[:len(rgb) // 3, :3] = np.array(rgb, np.uint8).reshape(-1, 3)
    palette[:, 3] = 255
    palette[:len(alpha), 3] = np.frombuffer(alpha, np.uint8)
    return index, palette


def fewer(colours, count, most):
    """(colours, number of each old one): the closest pair becomes its more frequent one until `most` are left. Whole numbers only."""
    colours, count = np.asarray(colours, np.int64), np.asarray(count, np.int64).copy()
    stands = np.arange(len(colours))
    cost = ((colours[:, None] - colours[None]) ** 2).sum(-1) * np.minimum(count[:, None], count[None])
    none = np.iinfo(np.int64).max
    np.fill_diagonal(cost, none)
    for _ in range(len(colours) - most):
        a, b = divmod(int(cost.argmin()), len(colours))
        keep, gone = (a, b) if count[a] >= count[b] else (b, a)
        count[keep] += count[gone]
        stands[stands == gone] = keep
        cost[gone], cost[:, gone] = none, none
        left = cost[keep] != none
        cost[keep, left] = ((colours[left] - colours[keep]) ** 2).sum(-1) * np.minimum(count[left], count[keep])
        cost[:, keep] = cost[keep]
    kept, number = np.unique(stands, return_inverse=True)
    return colours[kept].astype(np.uint8), number.reshape(-1)


def joined(index, palette, theirs, disc):
    """The drawn picture with the points `theirs` from the user's disc (h x w x 4): (numbers, 256 colours). The drawn colours keep
    their numbers, the disc's take the rest of the palette. The same bytes on every system, and once more on its own result."""
    drawn = int(index[~theirs].max()) + 1
    colours, number, count = np.unique(disc[theirs].reshape(-1, 4), axis=0, return_inverse=True, return_counts=True)
    colours, stands = fewer(colours, count, 256 - drawn)
    out, both = index.copy(), np.zeros((256, 4), np.uint8)
    out[theirs] = drawn + stands[number.reshape(-1)]
    both[:drawn], both[drawn:drawn + len(colours)] = palette[:drawn], colours
    return out, both


def compile_card(span, row):
    """The slot with the new helmet above its own bar: its head (name, format, size) stays."""
    from tools import nfl_txtr as tx
    indices, own, base = cards.read_slot(span)
    index, palette = _picture(row)
    require(indices.shape == index.shape, "the slot has another size")
    theirs = np.zeros(index.shape, bool)
    theirs[CUT * row["size"] // 256:] = True
    index, palette = joined(index, palette, theirs, own[indices])
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    texture = tx.parse_texture(tx.decode_chunk(span, chunk)[0], chunk)
    out, at, count = bytearray(span), 32 + chunk.system_bytes + texture.palette_offset, index.size
    out[base:base + count] = tx.swizzle_2d(index.tobytes(), index.shape[1], index.shape[0], 1)
    out[at:at + 1024] = palette[:, [2, 1, 0, 3]].tobytes()
    return bytes(out)


def _slots(archive):
    """[(offset, bytes now, bytes with the new picture, name, "applied" / "open" / "other")]"""
    entries, out = {e.name_id: e for e in archive.entries}, []
    for name, ids in cards.AGGREGATES.items():
        rows = [r for r in pins() if r["aggregate"] == name]
        if not rows:
            continue
        require(ids["record"] in entries and ids["cdf"] in entries, "this disc has no list of helmet pictures")
        record, cdf = entries[ids["record"]], entries[ids["cdf"]]
        count, size, hashes = hs.parse_record(archive.read(record.virtual_offset, record.size))
        require(count * size == cdf.size, "the helmet pictures and their list differ in size")
        number, found = {h: i for i, h in enumerate(hashes)}, {}
        for row in rows:
            i = number.get(hs.member_hash(row["member"]))
            if i is None:
                continue
            at = cdf.virtual_offset + i * size
            span = archive.read(at, size)
            require(hs.slot_name(span) == row["member"], "a helmet picture has another name than its place")
            after = compile_card(span, row)
            state = "applied" if span == after else "other"
            if state == "other":
                indices, palette, _base = cards.read_slot(span)
                now = small(palette[indices])
                state = "open" if min(distance(now, np.frombuffer(bytes.fromhex(w), np.uint8)) for w in row["was"]) <= NEAR else "other"
            order = ("applied", "open", "other")
            if row["member"] not in found or order.index(state) < order.index(found[row["member"]][4]):
                found[row["member"]] = (at, span, after, f"{name}/{row['member']}", state)
        out += found.values()
    return out


def _archive(target, writable=False):
    from .nfl2k5_espn_wipes_boards import _outer_image
    return _outer_image()(target, writable=writable)


def image_status(target):
    """applied; retail: at least one slot still waits for its new picture; other: no slot of ours at all."""
    with _archive(target) as archive:
        states = {row[4] for row in _slots(archive)}
    return "retail" if "open" in states else "applied" if "applied" in states else "other"


def apply_to_image(target):
    with _archive(target, writable=True) as archive:
        rows, done = _slots(archive), []
        try:
            for at, before, after, name, state in rows:
                if state == "open":
                    done.append((at, before))
                    require(archive.write(at, after) == len(after) and archive.read(at, len(after)) == after, f"{name} did not read back")
        except BaseException:
            for at, before in done:
                archive.write(at, before)
            raise
    names = lambda state: sorted(row[3] for row in rows if row[4] == state)
    return {"state": "applied" if done or names("applied") else "other", "written": len(done), "already": len(names("applied")), "kept": names("other")}
