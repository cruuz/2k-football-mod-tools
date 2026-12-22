"""Majestic 13: a new stadium venue, its nine bundles composed from the user's own retail disc.

What the venue is. Majestic 13 (the author-time name was "Apogee") is a stadium station in space: a bowl under an
open sky of stars, ringed by three slowly turning rings, with the Earth, the Moon, nebulae and galaxies outside and a
field of see-through glass whose lines, numbers and marks (the NFL shield at midfield, a Super Bowl mark on the 25-yard
lines) stay solid, the end zones see-through wherever the clubs' own end zone art is. It is built over venue record s44
(asset code ``s44``): the nine bundles s44dd.iff to s44ns.iff (time of day d/a/n x weather d/r/s).

Where the bytes come from. The nine finished bundles were made once, by the author, with an author-time generator
(sc/bundle.py, apogee.py, art.py, bake.py, anim.py and build_all.py, kept outside the repo) and were checked in the
game. That generator needs numba, minutes of light baking and photographs, and it is not promised to give the same
bytes on another machine, so the product does not run it. Instead this module rebuilds each finished bundle byte for
byte from two inputs:

* the RETAIL s44 bundle of the same variant, read from the user's own retail disc (its SHA-256 is pinned, so any other
  input is refused);
* a "decoded delta" kept in the repo (data/nfl2k5_majestic13/delta/<variant>.json) with its byte store
  (data/nfl2k5_majestic13/blobs/).

The delta lists the output bundle's chunks in order. A chunk is either COPIED as the retail chunk's stored bytes, or
REBUILT: its decoded bytes are a list of operations (copy a range of a retail chunk's decoded bytes, or take the next
bytes of a literal stream), and it is then encoded again with the repo's own encoders exactly as the generator encoded
it (nfl2k5_scne_builder.compressed_chunk, nfl2k5_scne_builder.fixed_span_chunk for the stadium, which takes whatever
room the other chunks leave so the file keeps the retail size, nfl2k5_broadcast_greens.fit_span for the divot texture
an earlier mod step had refitted, or a raw chunk). The result is checked against the pinned SHA-256 of the bundle that
was verified in the game before it is returned. The generator started from the s44 bundles of the SOFTDRINK 2K28 beta 81
candidate, whose field, divot texture and afternoon/night Fldd record earlier mod steps had already changed; those
changes are part of the verified bundles and so are carried here as literals or rebuilt chunks.

What is in the repo and what is not. The literal streams hold only bytes that are not in the retail bundle: the new
building, its baked light, the new cityscape, textures, cameras and the glass field. Everything the venue keeps from
retail (the sideline and yard shapes, the banners and wall textures kept inside the stadium scene, the unchanged parts
of the field scene, the camera records, every chunk left alone) is described as copy operations and comes from the
user's disc at build time. :func:`audit` measures this: for every stored stream, the longest run of bytes that also
occurs in the decoded retail chunks. The streams are content-addressed (SHA-256 of their bytes) and kept in a few
xz-compressed packs, themselves named by the SHA-256 of their contents. The third-party pictures that went into the art
(NASA and Hubble photographs, the NFL marks on the field) are listed with their URLs, licences and credits in
data/nfl2k5_majestic13/SOURCES.json; the pictures themselves are not in the repo, only the game textures made from them.

Limits. The bundles are byte-exact only from the pinned retail bundles; a disc whose s44 bundles were changed by
anything else is refused. Composing uses the repo's encoders, so a later change to those encoders that changes their
output is caught by the output pins (the fix is to re-run tools/b82/majestic13_delta.py). The output bundles have the
retail files' exact sizes. This module does not write to a disc, does not touch the roster row and is not registered
in the build; that is a later step. The bundle bytes do not depend on the asset code the venue is filed under; only the
archive names do (:func:`bundle_names`).
"""
from __future__ import annotations

import hashlib
import json
import lzma
import os
import re
import struct
from collections.abc import Mapping
from pathlib import Path

from . import nfl2k5_scne_builder as sb

OWNER = "nfl2k5_majestic13_model"
NAME = "Majestic 13"
LABEL = "EXPERIMENTAL"
TEMPLATE_CODE = "s44"
#: the nine variants: time of day (d day, a afternoon, n night) and weather (d dry, r rain, s snow)
VARIANTS = tuple(t + w for t in "dan" for w in "drs")
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "nfl2k5_majestic13"
PINS_SCHEMA = "nfl2k5_majestic13_pins/v1"
DELTA_SCHEMA = "nfl2k5_majestic13_delta/v1"
INDEX_SCHEMA = "nfl2k5_majestic13_blobs/v1"
#: the encoders a rebuilt chunk may name
ENCODERS = ("raw", "vclz_greedy", "vclz_optimal", "vclz_fixed", "greens_fit")
#: the one file of the data folder that is not the composer's: the menu picture nfl2k5_majestic13_venue writes
MENU_PICTURE = "preview.png"
#: audit(): the longest run any stored stream may share with the decoded retail chunks
AUDIT_BOUND = 64
DEFAULT_RETAIL = "/media/noah/Storage/for codex 1.0/ESPN NFL 2K5 (USA).xiso.iso"


class Majestic13Error(sb.ScneBuildError):
    pass


def require(ok, message):
    if not ok:
        raise Majestic13Error(message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _tx():
    from . import nfl2k5_modern_metlife as ml
    return ml._tools()[0]


# ------------------------------------------------------------------------------------------------ names

def bundle_names(code=TEMPLATE_CODE):
    """The nine archive names of the venue under asset code ``code`` ("s44", "s49", ...), in VARIANTS order. The bundle
    bytes are the same whatever the code; only these names differ."""
    require(isinstance(code, str) and re.fullmatch(r"s\d\d", code) is not None, f"{code!r} is not an asset code like s44")
    return tuple(f"{code}{v}.iff" for v in VARIANTS)


def variant_of(name):
    """'dd' for 's44dd.iff' (any code), or the variant itself."""
    v = name[3:5] if len(name) == 9 and name.endswith(".iff") else name
    require(v in VARIANTS, f"{name!r} is not a Majestic 13 variant")
    return v


# ------------------------------------------------------------------------------------------------ the data

class Store:
    """The delta files, pins and blob packs of one data folder (the repo's, or a staging folder at author time)."""

    def __init__(self, data_dir=DATA_DIR):
        self.dir = Path(data_dir)
        self._pins = self._index = None
        self._deltas, self._packs = {}, {}

    def pins(self):
        if self._pins is None:
            path = self.dir / "pins.json"
            require(path.is_file(), "Majestic 13 pins are missing from this build")
            doc = json.loads(path.read_text(encoding="utf-8"))
            require(doc.get("schema") == PINS_SCHEMA, "unsupported Majestic 13 pins schema")
            self._pins = doc
        return self._pins

    def pin(self, variant):
        return self.pins()["variants"][variant_of(variant)]

    def delta(self, variant):
        variant = variant_of(variant)
        if variant not in self._deltas:
            pin = self.pin(variant)
            raw = (self.dir / pin["delta"]).read_bytes()
            require(sha(raw) == pin["delta_sha256"], f"{variant}: the delta file differs from its pin")
            doc = json.loads(raw.decode("utf-8"))
            require(doc.get("schema") == DELTA_SCHEMA and doc.get("variant") == variant, f"{variant}: bad delta file")
            self._deltas[variant] = doc
        return self._deltas[variant]

    def index(self):
        if self._index is None:
            raw = (self.dir / "blobs" / "index.json").read_bytes()
            require(sha(raw) == self.pins()["store"]["index_sha256"], "the blob index differs from its pin")
            doc = json.loads(raw.decode("utf-8"))
            require(doc.get("schema") == INDEX_SCHEMA, "unsupported Majestic 13 blob index")
            self._index = doc
        return self._index

    def pack(self, name):
        if name not in self._packs:
            info = self.index()["packs"][name]
            data = lzma.decompress((self.dir / "blobs" / info["file"]).read_bytes(), format=lzma.FORMAT_XZ)
            require(len(data) == info["size"] and sha(data) == name, f"blob pack {name[:12]} is damaged")
            self._packs[name] = data
        return self._packs[name]

    def stream(self, digest):
        """The bytes of one content-addressed stream."""
        require(digest in self.index()["streams"], f"stream {digest[:12]} is not in the blob store")
        pack, at, size = self.index()["streams"][digest]
        data = self.pack(pack)[at:at + size]
        require(sha(data) == digest, f"stream {digest[:12]} is damaged")
        return data


_STORES = {}


def store(data_dir=None):
    key = str(Path(data_dir or DATA_DIR).resolve())
    if key not in _STORES:
        _STORES[key] = Store(key)
    return _STORES[key]


def pins(data_dir=None):
    return store(data_dir).pins()


# ------------------------------------------------------------------------------------------------ operations

def _varint(value, out):
    require(value >= 0, "negative varint")
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return


def encode_ops(ops):
    """The op stream: per op a varint source (0 = the next bytes of the literal stream, k + 1 = retail chunk k), then
    for a copy the offset into that chunk's decoded bytes, then the length."""
    out = bytearray()
    for src, offset, length in ops:
        if src < 0:
            _varint(0, out)
        else:
            _varint(src + 1, out)
            _varint(offset, out)
        _varint(length, out)
    return bytes(out)


def decode_ops(data):
    """[(source chunk or -1 for literal, offset, length)] of an op stream (literal offsets are their place in the
    literal stream)."""
    ops, at, lit = [], 0, 0

    def take():
        nonlocal at
        value = shift = 0
        while True:
            require(at < len(data), "the op stream ends inside a number")
            byte = data[at]
            at += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                return value

    while at < len(data):
        src = take()
        if src == 0:
            length = take()
            ops.append((-1, lit, length))
            lit += length
        else:
            offset = take()
            ops.append((src - 1, offset, take()))
    return ops


def apply_ops(ops, literal, sources):
    """The decoded bytes the ops describe. ``sources(k)`` returns retail chunk k's decoded bytes."""
    out = bytearray()
    for src, offset, length in ops:
        if src < 0:
            require(offset + length <= len(literal), "a literal op runs past its stream")
            out += literal[offset:offset + length]
        else:
            data = sources(src)
            require(offset + length <= len(data), f"a copy op runs past retail chunk {src}")
            out += data[offset:offset + length]
    return bytes(out)


# ------------------------------------------------------------------------------------------------ encoders

def _fixed_template(kind, tag, bits):
    """A minimal compressed span carrying only what fixed_span_chunk reads from its template: the kind, the stream tag
    and the offset width (the stored size is passed explicitly)."""
    tx = _tx()
    return tx.HEADER.pack(kind.encode("ascii"), 16, 0, 0, tx.COMPRESSED_SENTINEL, 0, 0, 0) + struct.pack(
        "<IIB", 0, tag, bits) + bytes(7)


def encode_chunk(entry, decoded, retail_span):
    """The stored bytes (32-byte header included) of one rebuilt chunk. ``retail_span(k)`` returns retail chunk k's
    stored bytes (used by encoders that take a retail chunk as their template)."""
    enc, kind = entry["encoder"], entry["kind"]
    require(enc in ENCODERS, f"unknown encoder {enc!r}")
    if enc == "raw":
        tx = _tx()
        h = entry["header"]
        require(h[0] == len(decoded), "raw chunk size differs from its decoded bytes")
        return tx.HEADER.pack(kind.encode("ascii"), *h) + decoded
    if enc in ("vclz_greedy", "vclz_optimal"):
        return sb.compressed_chunk(kind, decoded, entry["system"], entry["video"], stream_tag=entry["tag"],
                                   offset_bits=entry["bits"], optimal=enc == "vclz_optimal")[0]
    if enc == "vclz_fixed":
        return sb.fixed_span_chunk(kind, decoded, entry["system"], entry["video"],
                                   _fixed_template(kind, entry["tag"], entry["bits"]), stored=entry["stored"])[0]
    from . import nfl2k5_broadcast_greens as greens
    return greens.fit_span(retail_span(entry["template_chunk"]), decoded)[0]


# ------------------------------------------------------------------------------------------------ compose

class _Retail:
    """One retail bundle: its chunks, stored spans and (lazily) decoded bytes."""

    def __init__(self, data):
        self.data = bytes(data)
        self.tx = _tx()
        self.chunks = self.tx.parse_chunks(self.data, allow_trailing=True)
        self._decoded = {}

    def span(self, k):
        c = self.chunks[k]
        return self.data[c.offset:c.end_offset]

    def decoded(self, k):
        if k not in self._decoded:
            self._decoded[k] = self.tx.decode_chunk(self.data, self.chunks[k])[0]
        return self._decoded[k]

    @property
    def end_of_chunks(self):
        return self.chunks[-1].end_offset


def compose(variant, retail_bundle, *, data_dir=None):
    """The Majestic 13 bundle of ``variant`` ("dd" ... "ns", or an archive name such as "s44dd.iff"), byte-exact, from
    the retail s44 bundle of that variant. Refuses any input that is not the pinned retail bundle and checks the result
    against the pinned output before returning it."""
    variant = variant_of(variant)
    st = store(data_dir)
    pin = st.pin(variant)
    require(sha(retail_bundle) == pin["retail_sha256"],
            f"{variant}: the input is not the retail {TEMPLATE_CODE}{variant}.iff (SHA-256 differs from the pin)")
    retail = _Retail(retail_bundle)
    delta = st.delta(variant)
    require(len(retail.chunks) == delta["retail_chunks"], f"{variant}: the retail bundle has an unexpected chunk count")
    parts = []
    for entry in delta["chunks"]:
        if "copy" in entry:
            part = retail.span(entry["copy"])
        else:
            literal = st.stream(entry["literals"]) if entry.get("literals") else b""
            decoded = apply_ops(decode_ops(st.stream(entry["ops"])), literal, retail.decoded)
            require(len(decoded) == entry["decoded_size"] and sha(decoded) == entry["decoded_sha256"],
                    f"{variant}: chunk {entry['index']} ({entry.get('name')}) decoded bytes differ from the delta")
            part = encode_chunk(entry, decoded, retail.span)
        require(sha(part) == entry["chunk_sha256"],
                f"{variant}: chunk {entry['index']} ({entry.get('name')}) does not encode to the verified bytes "
                f"(encoder {entry.get('encoder', 'copy')})")
        parts.append(part)
    tail = delta["tail"]
    out = b"".join(parts) + bytes(tail["zeros"])
    if tail["retail_trailing"]:
        out += retail.data[retail.end_of_chunks:]
    require(len(out) == pin["output_size"], f"{variant}: composed {len(out)} bytes, the pin says {pin['output_size']}")
    require(sha(out) == pin["output_sha256"], f"{variant}: the composed bundle differs from the verified one")
    return out


def _compose_job(job):
    variant, data, data_dir = job
    return variant, compose(variant, data, data_dir=data_dir)


def _retail_reader(read_retail):
    """A function variant -> retail bundle bytes from a reader (``read_retail(archive name)``), a mapping keyed by
    variant or archive name, or a disc image / extracted folder path."""
    names = dict(zip(VARIANTS, bundle_names(TEMPLATE_CODE)))
    if isinstance(read_retail, (str, os.PathLike)):
        bundles = read_retail_bundles(read_retail)
        return bundles.__getitem__
    if isinstance(read_retail, Mapping):
        return lambda v: read_retail[v] if v in read_retail else read_retail[names[v]]
    return lambda v: read_retail(names[v])


def compose_all(read_retail, workers=2, *, progress=None, data_dir=None, variants=VARIANTS):
    """{variant: composed bundle} for the nine variants (or ``variants``), composed in a process pool. ``read_retail``
    is a function of the archive name (``"s44dd.iff"``) returning the retail bytes, a mapping, or a disc image path."""
    from . import nfl2k5_modern_metlife as ml
    read = _retail_reader(read_retail)
    jobs = [(v, read(v), None if data_dir is None else str(data_dir)) for v in (variant_of(v) for v in variants)]
    done = dict(ml.run_jobs(_compose_job, jobs, workers=workers, progress=progress, label=NAME))
    return {v: done[v] for v, _d, _s in jobs}


def read_retail_bundles(source, *, data_dir=None):
    """{variant: bytes} of the nine retail s44 bundles of a disc image (or extracted folder), each checked against its
    pinned SHA-256."""
    from . import nfl2k5_modern_metlife as ml
    st = store(data_dir)
    out = {}
    with ml._outer_image()(str(source)) as archive:
        entries = {e.name_id: e for e in archive.entries}
        for variant, name in zip(VARIANTS, bundle_names(TEMPLATE_CODE)):
            pin = st.pin(variant)
            e = entries.get(ml.name_id(name))
            require(e is not None, f"{name} is not in {source}")
            require(e.size == pin["retail_size"], f"{name}: the archive entry has another size than retail")
            data = archive.read(e.virtual_offset, e.size)
            require(sha(data) == pin["retail_sha256"], f"{name}: the source bundle is not retail")
            out[variant] = data
    return out


def status_of(bundle_bytes, *, data_dir=None):
    """"retail" (a pinned retail s44 bundle), "majestic13" (a pinned Majestic 13 bundle) or "foreign", by SHA-256."""
    digest = sha(bundle_bytes)
    variants = pins(data_dir)["variants"].values()
    if any(digest == p["output_sha256"] for p in variants):
        return "majestic13"
    if any(digest == p["retail_sha256"] for p in variants):
        return "retail"
    return "foreign"


# ------------------------------------------------------------------------------------------------ audit

#: runs shorter than this are reported as FLOOR - 1 ("under FLOOR bytes")
FLOOR = 8


def _words(np, data):
    """Every FLOOR-byte window of ``data`` as one exact uint64 (little-endian)."""
    a = np.frombuffer(bytes(data), np.uint8)
    n = len(a) - FLOOR + 1
    if n <= 0:
        return np.zeros(0, np.uint64)
    v = np.zeros(n, np.uint64)
    for j in range(FLOOR):
        v |= a[j:j + n].astype(np.uint64) << np.uint64(8 * j)
    return v


def longest_common_runs(needles, hay):
    """[(length, offset in the needle)] for each needle: its longest run of bytes that also occurs inside one of the
    ``hay`` byte strings. Exact for runs of FLOOR bytes or more (a shorter answer is reported as FLOOR - 1, offset
    None). Every FLOOR-byte window is compared as an exact 64-bit value; a longer common run lies inside one stretch of
    consecutive matching windows, and each stretch is searched with plain substring tests (longest stretch first,
    skipping stretches that cannot beat the run already found)."""
    import numpy as np
    hay = [bytes(h) for h in hay if len(h)]
    keys = np.sort(np.concatenate([_words(np, h) for h in hay])) if hay else np.zeros(0, np.uint64)
    joined = b"\x00".join(hay)

    def found(piece):                          # absent from the joined hay means absent from every piece
        return piece in joined and any(piece in h for h in hay)

    out = []
    for needle in needles:
        needle = bytes(needle)
        w = _words(np, needle)
        if not len(w) or not len(keys):
            out.append((FLOOR - 1, None))
            continue
        at = np.searchsorted(keys, w)
        at[at == len(keys)] = 0
        hits = keys[at] == w
        if not hits.any():
            out.append((FLOOR - 1, None))
            continue
        edges = np.flatnonzero(np.diff(np.concatenate(([0], hits.astype(np.int8), [0]))))
        starts, ends = edges[0::2], edges[1::2] + FLOOR - 1
        best, where = 0, None
        for a, b in sorted(zip(starts.tolist(), ends.tolist()), key=lambda se: se[0] - se[1]):
            seg, m = needle[a:b], b - a
            if m <= best:
                break
            s = 0
            while s < m - best:
                while s + best < m and found(seg[s:s + best + 1]):
                    best, where = best + 1, a + s
                s += 1
        out.append((best, where) if best >= FLOOR else (FLOOR - 1, None))
    return out


def _audit_job(job):
    """Worker: (variant, retail bundle, data folder or None) -> (variant, [(stream, longest run, offset)])."""
    variant, data, data_dir = job
    st = store(data_dir)
    retail = _Retail(data)
    require(sha(retail.data) == st.pin(variant)["retail_sha256"], f"{variant}: the audit's retail input is not retail")
    mine = sorted({e[key] for e in st.delta(variant)["chunks"] for key in ("literals", "ops") if e.get(key)})
    found = longest_common_runs([st.stream(d) for d in mine], [retail.decoded(k) for k in range(len(retail.chunks))])
    return variant, [(d, length, at) for d, (length, at) in zip(mine, found)]


def audit(read_retail=None, *, data_dir=None, bound=AUDIT_BOUND, workers=2):
    """Proof that the repo data holds no retail bytes beyond short coincidences. For every stream in the blob store
    (literal streams and op streams) and every variant that uses it: the longest run of its bytes that also occurs in
    that variant's decoded retail chunks (exact from FLOOR bytes up). Also checks that the store holds exactly the
    streams the deltas use and that the data folder holds no other files. ``read_retail`` as for :func:`compose_all`
    (default: the disc image named by NFL2K5_RETAIL_XISO, else the default retail path)."""
    from . import nfl2k5_modern_metlife as ml
    st = store(data_dir)
    read = _retail_reader(read_retail or os.environ.get("NFL2K5_RETAIL_XISO") or DEFAULT_RETAIL)
    index = st.index()
    used = {}
    for v in VARIANTS:
        for entry in st.delta(v)["chunks"]:
            for key in ("literals", "ops"):
                if entry.get(key):
                    u = used.setdefault(entry[key], dict(kind="literal" if key == "literals" else "ops", variants=set(),
                                                         chunks=set()))
                    u["variants"].add(v)
                    u["chunks"].add(entry.get("name") or entry["kind"])
    require(set(used) == set(index["streams"]), "the blob store and the deltas name different streams")
    expected = {"pins.json", "SOURCES.json", "delta", "blobs"}
    present = {p.name for p in st.dir.iterdir()}
    # the menu picture is the venue step's (nfl2k5_majestic13_venue pins it): the mod's own capture, not a bundle stream
    require(expected <= present <= expected | {MENU_PICTURE},
            f"unexpected files in the data folder: {sorted(present ^ expected)}")
    files = {"index.json"} | {p["file"] for p in index["packs"].values()}
    require({p.name for p in (st.dir / "blobs").iterdir()} == files, "the blob folder holds files the index does not name")
    require({p.name for p in (st.dir / "delta").iterdir()} == {f"{v}.json" for v in VARIANTS},
            "the delta folder holds other files than the nine deltas")
    rows = {d: dict(kind=u["kind"], size=len(st.stream(d)), variants=sorted(u["variants"], key=VARIANTS.index),
                    chunks=sorted(u["chunks"]), longest=0, longest_variant=None, at=None) for d, u in used.items()}
    jobs = [(v, read(v), None if data_dir is None else str(data_dir)) for v in VARIANTS]
    for v, found in ml.run_jobs(_audit_job, jobs, workers=workers, label=NAME + " audit"):
        for d, length, at in found:
            if rows[d]["longest_variant"] is None or length > rows[d]["longest"]:
                rows[d].update(longest=length, longest_variant=v, at=at)
    worst = max(rows.items(), key=lambda kv: kv[1]["longest"])
    disk = sum(p.stat().st_size for p in st.dir.rglob("*") if p.is_file())
    return dict(ok=worst[1]["longest"] <= bound, bound=bound, floor=FLOOR, max_run=worst[1]["longest"],
                max_stream=worst[0], max_detail=worst[1],
                max_literal_run=max(r["longest"] for r in rows.values() if r["kind"] == "literal"),
                max_ops_run=max((r["longest"] for r in rows.values() if r["kind"] == "ops"), default=0),
                streams=len(rows), literal_bytes=sum(r["size"] for r in rows.values() if r["kind"] == "literal"),
                data_bytes_on_disk=disk, rows=rows)


# ------------------------------------------------------------------------------------------------ CLI

def main(argv=None):
    import argparse
    import time
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_majestic13_model")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("compose", help="compose the nine bundles from a retail disc into a folder")
    c.add_argument("retail"); c.add_argument("out"); c.add_argument("--code", default=TEMPLATE_CODE)
    c.add_argument("--workers", type=int, default=2)
    a = sub.add_parser("audit", help="the longest run any stored stream shares with the retail bundles")
    a.add_argument("retail", nargs="?")
    args = parser.parse_args(argv)
    if args.command == "audit":
        report = audit(args.retail)
        print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=1, default=str))
        return 0 if report["ok"] else 1
    t = time.time()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    bundles = compose_all(args.retail, workers=args.workers, progress=lambda m, d, n: print(" ", m, flush=True))
    for v, name in zip(VARIANTS, bundle_names(args.code)):
        (out / name).write_bytes(bundles[v])
    print("MAJESTIC13_COMPOSED", len(bundles), round(time.time() - t, 1), "s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
