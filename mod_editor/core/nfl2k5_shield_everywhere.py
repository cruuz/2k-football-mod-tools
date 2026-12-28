"""Today's NFL shield in the places that still showed the one of 2004 (b81). EXPERIMENTAL / UNWITNESSED.

Draft and contract screens, the Crib's office, halftime, the crowd's league clothing and car plates, the end zones and
the playoff marks of the stadiums no other step repaints, and the signs of the neutral Super Bowl stadium. Places of
years before the 2008 season keep the shield of their year: they are not in the table.

``data/nfl2k5_title_shield/everywhere.png`` holds one block for each picture: its stored picture numbers with all small
sizes under it (first channel) and which of them are written (second channel, 255). ``everywhere.json`` names the
places, the colours that take slots nothing else in the picture uses, and the checksum of the picture before and after.
A picture is only written where it is still the retail one, so a stadium or crowd another step has painted stays as it
is. The sideline gear is also written where an earlier step only moved single pixels (``colours``). No file changes its
size. This step runs after the steps that paint stadiums, fields, crowds and Anniversary games.
"""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

SCHEMA = "nfl2k5_shield_everywhere/v1"
DATA = Path(__file__).resolve().parents[2] / "data/nfl2k5_title_shield"
PNG, TABLE = "everywhere.png", "everywhere.json"
COMPRESSED = 0xFEEDBEEF
P8, DXT1 = 0x0B, 0x0C
SHORT = (3, 5, 8, 11, 14, 17, 23, 31, 41, 57)
WRAPPER = struct.Struct("<4s7I")


def require(ok, message):
    if not ok:
        raise ValueError("Today's NFL shield: " + message)


def table(folder=None) -> dict:
    d = json.loads((Path(folder or DATA) / TABLE).read_text())
    require(d.get("schema") == SCHEMA and d["pictures"] and d["files"], "the table is not readable")
    return d


def available() -> bool:
    try:
        return hashlib.sha256((DATA / PNG).read_bytes()).hexdigest() == table()["png_sha256"]
    except (ImportError, OSError, ValueError, KeyError):
        return False


def art(document, folder=None) -> dict:
    """{picture: (picture numbers, written or not)}, every level one after another, row by row."""
    import numpy as np
    from PIL import Image
    path = Path(folder or DATA) / PNG
    require(hashlib.sha256(path.read_bytes()).hexdigest() == document["png_sha256"], f"{PNG} is not the reviewed picture")
    with Image.open(path) as im:
        require(im.mode == "LA", f"{PNG} has the wrong kind")
        sheet = np.asarray(im, np.uint8)
    out = {}
    for key, p in document["pictures"].items():
        x, y, planes = p["x"], p["y"], []
        for w, h in levels(p):
            planes.append(sheet[y:y + h, x:x + w].reshape(-1, 2))
            y += h
        whole = np.concatenate(planes)
        out[key] = (whole[:, 0].copy(), whole[:, 1] == 255)
    return out


def levels(p) -> list:
    """(width, height) in bytes of every stored size; a DXT1 picture counts as rows of 8 byte blocks."""
    if p["format"] == DXT1:
        return [(2 * p["w"], p["h"] // 4)]
    return [(max(1, p["w"] >> k), max(1, p["h"] >> k)) for k in range(p["levels"])]


def order(w: int, h: int):
    """The place, counted row by row, of each stored picture number of one level."""
    import numpy as np
    i = np.arange(w * h)
    x, y = np.zeros_like(i), np.zeros_like(i)
    bit = bx = by = 0
    while 1 << bx < w or 1 << by < h:
        if 1 << bx < w:
            x |= ((i >> bit) & 1) << bx
            bx, bit = bx + 1, bit + 1
        if 1 << by < h:
            y |= ((i >> bit) & 1) << by
            by, bit = by + 1, bit + 1
    return y * w + x


def _digest(body, p, at: int, colours: int) -> str:
    size = sum(w * h for w, h in levels(p))
    return hashlib.sha256(bytes(body[at:at + size]) + (bytes(body[colours:colours + 1024]) if p["format"] == P8 else b"")).hexdigest()


def _table_digest(body, colours: int) -> str:
    """The sideline gear is also known by its colours alone: a step before this one may have moved single pixels of it, and
    no other picture of its size in the same resource has the same 256 colours (tested over every stadium file)."""
    return hashlib.sha256(bytes(body[colours:colours + 1024])).hexdigest()[:16]


def headers(body, system: int) -> list:
    """(format, width, height, place of the pixels, place of the colours) of the picture headers of one resource."""
    import numpy as np
    words = np.frombuffer(body, "<u4", system // 4)
    out = []
    for i in np.nonzero(((words & 0xFF) == 0x29) & ((words >> 28) == 0))[0]:
        if i < 2:
            continue
        pixels, colours, word = int(words[i - 2]), int(words[i - 1]), int(words[i])
        out.append((word >> 8 & 255, 1 << (word >> 20 & 15), 1 << (word >> 24 & 15), system + pixels, system + colours))
    return out


def find(body, system: int, keys, pictures) -> tuple:
    """{picture: (state, places)}: retail, applied or other (gone, or another step's picture: it stays)."""
    heads, out = headers(body, system), {}
    for key in keys:
        p, places, state = pictures[key], set(), "other"
        size = sum(w * h for w, h in levels(p))
        for fmt, w, h, at, colours in heads:
            if (fmt, w, h) != (p["format"], p["w"], p["h"]) or at + size > len(body) or (fmt == P8 and colours + 1024 > len(body)):
                continue
            s = _digest(body, p, at, colours)
            was, now = p.get("colours") or (None, None)
            table = _table_digest(body, colours) if was else ""
            if s == p["old"] or was and table == was:
                state = "retail"
                places.add((at, colours))
            elif state == "other" and (s == p["new"] or now and table == now):
                state = "applied"
        out[key] = (state, sorted(places))
    return out


def paint(body: bytearray, p: dict, numbers, written, at: int, colours: int) -> None:
    import numpy as np
    start, done = at, 0
    for w, h in levels(p):
        stored = np.frombuffer(body, np.uint8, w * h, at).copy()
        new, put = numbers[done:done + w * h], written[done:done + w * h]
        if p["format"] == P8:
            o = order(w, h)
            new, put = new[o], put[o]
        stored[put] = new[put]
        body[at:at + w * h] = stored.tobytes()
        at, done = at + w * h, done + w * h
    for slot, colour in p["slots"].items():
        body[colours + 4 * int(slot):colours + 4 * int(slot) + 4] = bytes(colour)
    require(_digest(body, p, start, colours) == p["new"] or p.get("colours") and _table_digest(body, colours) == p["colours"][1],
            "a picture did not come out as reviewed")


def _body(span: bytes) -> bytes:
    from . import nfl2k5_modern_fans as fans
    tx, _fill = fans._tools()
    if WRAPPER.unpack_from(span)[4] != COMPRESSED:
        return bytes(span[WRAPPER.size:])
    return tx.decode_chunk(span, tx.parse_chunks(span, allow_trailing=True)[0])[0]


def _second_try(span: bytes, body: bytes) -> tuple[bytes | None, int]:
    """The same content packed once more, for a resource with no spare byte whose stream ended a byte or two short: filled
    first to a few bytes below the stored size, then to its end. No pixel changes. (None, 0) when that does not fit either."""
    from . import nfl2k5_modern_fans as fans
    tx, fill = fans._tools()
    _kind, stored, _system, _video, _magic, scratch = WRAPPER.unpack_from(span)[:6]
    chunk = tx.parse_chunks(span, allow_trailing=True)[0]
    tag, bits = struct.unpack_from("<I", span, WRAPPER.size + 4)[0], span[WRAPPER.size + 8]
    try:
        packed = tx.compress_vc_lz(body, stream_tag=tag, offset_bits=bits, max_encoded_size=stored, verify_roundtrip=True)[0]
        for short in SHORT:
            if len(packed) > stored - short:
                break
            filled = fill.fill_stream(packed, body, stored - short, slack=0)[0]
            filled = fill.fill_stream(filled, body, stored, slack=0)[0]
            padding = stored - len(filled)
            if padding > scratch or tx.minimum_vc_lz_overlap_scratch(filled, stored, len(body)) > scratch:
                continue
            new = span[:WRAPPER.size] + filled + bytes(padding)
            back, info = tx.decode_chunk(new, chunk)
            require(back == body and len(new) == len(span) and info.consumed_bytes == len(filled),
                    "the second packing failed its independent decode")
            return new, short
    except tx.TxtrError:
        pass
    return None, 0


def compile_span(task) -> tuple:
    """(name, new bytes or None, note) of one resource; ``task`` is (name, bytes, [(key, picture, numbers, written)]). The
    note says why it did not fit, or that it took the second try; it is empty after a first try that fits."""
    from . import nfl2k5_modern_fans as fans
    name, span, todo = task
    body = bytearray(_body(span))
    pictures = {key: p for key, p, _n, _w in todo}
    places = find(bytes(body), WRAPPER.unpack_from(span)[2], pictures, pictures)
    for key, p, numbers, written in todo:
        for at, colours in places[key][1]:
            paint(body, p, numbers, written, at, colours)
    if WRAPPER.unpack_from(span)[4] != COMPRESSED:
        return name, span[:WRAPPER.size] + bytes(body), ""
    try:
        return name, fans._refit(span, bytes(body))[0], ""
    except fans.ModernFansError as error:
        new, short = _second_try(span, bytes(body))
        return name, new, f"second try: packed in two steps, first {short} bytes short" if new else str(error)


def chunks(data: bytes) -> list:
    """(start, end) of the resources of one file, in order."""
    out, at = [], 0
    while at + WRAPPER.size <= len(data):
        kind, stored = struct.unpack_from("<4sI", data, at)
        if any(c < 32 or c > 126 for c in kind) or not stored or at + WRAPPER.size + stored > len(data):
            break
        out.append((at, at + WRAPPER.size + stored))
        at += WRAPPER.size + stored
    return out


def _rows(disc, document) -> list:
    """(entry, [(chunk, [picture names])]) of every file of the table that is on this disc."""
    entries = {e.name_id: e for e in disc.archive_entries}
    left_out = _elsewhere(disc, document)
    rows = []
    for name, places in document["files"].items():
        if int(name) in entries:
            wanted = [(int(c), [k for k in keys if k.rsplit("_", 1)[0] not in left_out]) for c, keys in places.items()]
            rows.append((entries[int(name)], sorted((c, keys) for c, keys in wanted if keys)))
    return rows


def _elsewhere(disc, document) -> set:
    """The picture groups (the name without its weather) that belong to another building than the one on this disc: the goal
    post pads of the Rams and the Chargers in SoFi Stadium stay out of a disc whose stadium table still names the old one."""
    asked = document.get("only_where")
    if not asked:
        return set()
    from . import nfl2k5_modern_metlife as mm, nfl2k5_roster_records as rr
    entry = next(e for e in disc.archive_entries if e.table_index == mm.ROST_OUTER_INDEX)
    records = mm._stadium_records(disc.read_entry_range(entry, 0, entry.size)[rr.RESOURCE_HEADER_SIZE:])
    names = {fields["asset_code"][1]: fields["name"][1] for _offset, fields in records}
    return {group for group, (code, name) in asked.items() if names.get(code) != name}


def must_have(name_id: int, keys) -> bool:
    """A strict build stops when this resource has no room: every place of the league shield, and the sideline gear of the
    32 homes. Gear alone in another file (a Super Bowl host's copy, a close-up scene) may stay old, named in the receipt."""
    from .nfl2k5_historic_styles import name_id as number
    homes = {number(f"s{n:02d}{t}{w}.iff") for n in (*range(31), 37) for t in "dan" for w in "drs"}
    return name_id in homes or any(not key.startswith("gear_") for key in keys)


def _look(data: bytes, places, document) -> list:
    """(start, end, {picture: state}) of the resources of one file that the table names."""
    found, out = chunks(data), []
    for index, keys in places:
        if index >= len(found):
            continue
        start, end = found[index]
        body = _body(data[start:end])
        seen = find(body, min(WRAPPER.unpack_from(data, start)[2], len(body)), keys, document["pictures"])
        out.append((start, end, {k: v[0] for k, v in seen.items()}))
    return out


def image_status(image) -> str:
    """retail (a picture of 2004 is left in a place of today) or applied."""
    from . import nfl2k5_music_archive as A
    document = table()
    with A.Disc(image, descriptors=()) as disc:
        for entry, places in _rows(disc, document):
            for _s, _e, states in _look(disc.read_entry_range(entry, 0, entry.size), places, document):
                if "retail" in states.values():
                    return "retail"
    return "applied"


def _note_anniversary(receipt, name_id: int, old: bytes, new: bytes) -> None:
    """The Anniversary games' receipt follows this step in the newer games it repaints, as it follows Broadcast greens: the
    build's last check compares every one of those files with it.  Only a file that was still as the receipt has it."""
    from .nfl2k5_historic_styles import name_id as number
    for row in receipt["fields"]["assets"] if receipt is not None else ():
        if number(row["alias"]) == name_id:
            require(hashlib.sha256(old).hexdigest() == row["after"], f"{row['alias']}: changed after the Anniversary fields")
            row["before_shield"], row["after"] = row["after"], hashlib.sha256(new).hexdigest()


def _side_file_bundles(image) -> dict:
    """{name id: name} of the stadium files the side files of the disc describe (none beside a plain disc)."""
    from . import nfl2k5_modern_color as colour, nfl2k5_modern_surfaces as surfaces, nfl2k5_modern_venues_2026 as venues26
    from .nfl2k5_historic_styles import name_id
    names = set((colour.read_image_receipt(image) or {}).get("bundle_pins") or {})
    for receipt in (venues26.read_receipt(image), surfaces.read_receipt(image)):
        names |= set((receipt or {}).get("bundles") or {})
    return {name_id(name): name for name in names}


def apply_to_image(image, *, folder=None, progress=lambda *a: None, anniversary_receipt=None) -> dict:
    """Everything is worked out first; then file by file in place."""
    from . import build_steps, nfl2k5_late_steps as late, nfl2k5_music_archive as A
    from .nfl2k5_title_shield import _write
    from .nfl2k5_uniform_art_2026 import _spans
    document = table(folder)
    planes = art(document, folder)
    tasks, work, counts = {}, [], dict(retail=0, applied=0, other=0)
    with A.Disc(image, descriptors=()) as disc:
        rows = _rows(disc, document)
        for n, (entry, places) in enumerate(rows, 1):
            if n % 24 == 1:
                progress("Today's NFL shield: looking at the places", n, len(rows))
            data, parts = disc.read_entry_range(entry, 0, entry.size), []
            for start, end, states in _look(data, places, document):
                for s in states.values():
                    counts[s] += 1
                todo = [k for k, s in states.items() if s == "retail"]
                if todo:
                    span = data[start:end]
                    key = hashlib.sha256(span + "|".join(todo).encode()).hexdigest()       # the same resource once
                    tasks.setdefault(key, (key, span, [(k, document["pictures"][k], *planes[k]) for k in todo]))
                    parts.append((start, end, key, todo))
            if parts:
                work.append((entry, _spans(disc, entry), parts))
        made, full = {}, {}
        jobs = list(tasks.values())
        for n, (key, new, reason) in enumerate(late.ordered_map(compile_span, jobs, late.worker_count(len(jobs))), 1):
            progress("Today's NFL shield: painting", n, len(jobs))
            made[key], full[key] = new, reason
    left, again, written, renewed = [], [], 0, {}
    stadiums = _side_file_bundles(image)
    for n, (entry, spans, parts) in enumerate(work, 1):
        with build_steps.resource(f"0x{entry.name_id:08x}"):
            with A.Disc(image, descriptors=()) as disc:
                old = disc.read_entry_range(entry, 0, entry.size)
            new = bytearray(old)
            for start, end, key, todo in parts:
                if made[key] is None:
                    left.append(dict(file=f"0x{entry.name_id:08x}", at=start, pictures=todo, reason=full[key],
                                     must_have=must_have(entry.name_id, todo)))
                    require(not (left[-1]["must_have"] and build_steps.strict()),
                            "no room for the new picture: " + json.dumps(left[-1]))
                    progress(f"Today's NFL shield: 0x{entry.name_id:08x} keeps its old sideline gear, no room", n, len(work))
                    continue
                if full[key]:
                    again.append(dict(file=f"0x{entry.name_id:08x}", at=start, pictures=todo, note=full[key]))
                new[start:end] = made[key]
                written += len(todo)
            if new != old:
                progress("Today's NFL shield: writing", n, len(work))
                _write(image, spans, entry.table_index, old, bytes(new))
                _note_anniversary(anniversary_receipt, entry.name_id, old, bytes(new))
                if entry.name_id in stadiums:
                    renewed[stadiums[entry.name_id]] = (old, bytes(new))
    from . import nfl2k5_modern_surfaces as surfaces
    followed = surfaces.follow_receipts(image, renewed) if renewed else []
    return dict(state="applied" if not left else "mixed", pictures_written=written, before=counts, no_room=left, second_try=again,
                side_files=len(followed))
