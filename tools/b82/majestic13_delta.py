#!/usr/bin/env python3
"""b82 Majestic 13: make the decoded deltas, the blob store and the pins of the venue from (the retail disc, the nine
bundles verified in the game). Author time only; the product composes with mod_editor/core/nfl2k5_majestic13_model.py.

    python3 -B tools/b82/majestic13_delta.py [--retail DISC] [--verified DIR] [--candidate DISC] [--receipt JSON]

For every chunk of each verified bundle, in order:
  * its stored bytes equal a retail chunk's stored bytes: COPY that retail chunk;
  * otherwise REBUILD: its decoded bytes become copy ops over the retail bundle's decoded chunks plus literal bytes
    (block hashes of the retail decoded chunks, greedy extension both ways, the longest of a few candidates), and the
    encoder that gives back exactly the verified stored bytes is found and recorded (raw; the VC-LZ greedy encoder of
    nfl2k5_scne_builder.compressed_chunk, as the generator's ``repack``; fixed_span_chunk with the stadium's stored room;
    nfl2k5_broadcast_greens.fit_span over a retail template; the optimal encoder). A chunk no encoder reproduces stops
    the tool.
The literal and op streams are content-addressed and kept in xz packs grouped by scene. Everything is written to a
staging folder first; the nine bundles are composed from that folder with the product module and must equal the
verified bundles byte for byte, or nothing is written into the repo. Re-running replaces the data (the previous pack
files the old index names are removed by name).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import lzma
import os
import shutil
import struct
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mod_editor.core import nfl2k5_majestic13_model as m13  # noqa: E402
from mod_editor.core import nfl2k5_modern_metlife as ml  # noqa: E402
from mod_editor.core import nfl2k5_scne_builder as sb  # noqa: E402

STUDY = Path(os.environ.get("NFL2K5_MAJESTIC13_STUDY", "."))      # the author's folder: work/r18, combo, sc, fieldart
DEFAULTS = dict(
    retail=os.environ.get("NFL2K5_RETAIL_XISO", ""),
    verified=str(STUDY / "work" / "r18"),
    candidate=str(STUDY / "combo" / "cand_a94518f3e_base.xiso.iso"),
    generator=str(STUDY / "sc"),
    fieldart=str(STUDY / "fieldart"),
    scratch="/dev/shm/stad/model",
)
GENERATOR_FILES = ("bundle.py", "apogee.py", "art.py", "bake.py", "anim.py", "build_all.py")
REVISION = "look 2 (2026-12-23): station hull, boards, stands, painted lines; clock colon as two dots, neutral day picture on helmets; the benches' drinks and towels with today's marks (2026-12-24); the goal post pads with the stadium's own emblem (2026-12-25)"
BLOCK = 16                 # block size of the retail index; every common run of 2 * BLOCK - 1 bytes or more is found
MIN_COPY = 16              # shortest copy op
CANDIDATES = 4             # retail places kept per block
PACK_ROLES = ("field", "stadium", "cityscape")
XZ_FILTERS = [{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "dict_size": 1 << 26}]
#: which cityscape textures each sky picture went into (the generator's bundle.build_cityscape and art.py)
SKY_USE = {
    "Land_ocean_ice_2048.jpg": "the Earth (cityscape texture LIGHT_space_earth: day side)",
    "The_earth_at_night.jpg": "the Earth (cityscape texture LIGHT_space_earth: city lights on the night side)",
    "Solarsystemscope_texture_2k_moon.jpg": "the Moon (cityscape)",
    "Orion_Nebula_-_Hubble_2006_mosaic_18000.jpg": "the nebula overhead (cityscape texture space_neb2)",
    "Messier51_sRGB.jpg": "a galaxy (cityscape texture space_gal2)",
    "M104_ngc4594_sombrero_galaxy_hi-res.jpg": "a galaxy (cityscape texture space_gal1)",
}
#: the field pictures the generator put on the glass field (bundle.FIELD_ART): texture name -> fieldart file
#: (the "logo" marks beside it are the generator's own emblem since look 2)
FIELD_ART = {"center_logo": "textures/center_logo.png"}


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------------------------------------ reading

def read_disc(source, names):
    out = {}
    with ml._outer_image()(str(source)) as archive:
        entries = {e.name_id: e for e in archive.entries}
        for name in names:
            e = entries[ml.name_id(name)]
            out[name] = (e.index, archive.read(e.virtual_offset, e.size))
    return out


def chunk_name(tx, data, chunk, decoded):
    if chunk.kind == "SCNE":
        try:
            return ml._scene(data, chunk)[0].get("name")
        except Exception:
            return None
    if chunk.kind == "TXTR":
        try:
            return "txtr:" + (tx.parse_texture(decoded, chunk).name or "")
        except Exception:
            return None
    return chunk.kind


# ------------------------------------------------------------------------------------------------ the matcher

class Matcher:
    """Copy ranges of an output buffer from a list of source buffers: every BLOCK-aligned source block is indexed
    (CANDIDATES places per distinct block), the output is scanned byte by byte, and a hit is extended forward and
    backward (never into the previous copy); the longest candidate wins."""

    def __init__(self, sources):
        self.sources = sources
        self.index = {}
        for k, s in enumerate(sources):
            for p in range(0, len(s) - BLOCK + 1, BLOCK):
                places = self.index.setdefault(s[p:p + BLOCK], [])
                if len(places) < CANDIDATES:
                    places.append((k, p))

    @staticmethod
    def _forward(a, i, b, p):
        """Length of the common run of a[i:] and b[p:]."""
        n, step = 0, 4096
        while True:
            x, y = a[i + n:i + n + step], b[p + n:p + n + step]
            m = min(len(x), len(y))
            if m and x[:m] == y[:m]:
                n += m
                if m < step:
                    return n
                continue
            lo, hi = 0, m                    # first difference by halving
            while lo < hi:
                mid = (lo + hi) // 2
                if x[:mid + 1] == y[:mid + 1]:
                    lo = mid + 1
                else:
                    hi = mid
            return n + lo

    def ops(self, out):
        """[(source, offset, length)], source -1 for literal bytes (offset = place in the output)."""
        ops, start, i, n = [], 0, 0, len(out)
        while i <= n - BLOCK:
            places = self.index.get(out[i:i + BLOCK])
            if not places:
                i += 1
                continue
            best = None
            for k, p in places:
                s = self.sources[k]
                fwd = self._forward(out, i, s, p)
                back = 0
                while i - back > start and p - back > 0 and out[i - back - 1] == s[p - back - 1]:
                    back += 1
                if best is None or fwd + back > best[0]:
                    best = (fwd + back, k, p - back, i - back)
            length, k, p, at = best
            if length < MIN_COPY:
                i += 1
                continue
            if at > start:
                ops.append((-1, start, at - start))
            ops.append((k, p, length))
            i = start = at + length
        if start < n:
            ops.append((-1, start, n - start))
        return ops


# ------------------------------------------------------------------------------------------------ encoders

def find_encoder(tx, kind, span, decoded, chunk, retail):
    """(entry fields) of the first encoder that gives back ``span`` exactly from ``decoded``."""
    h = tx.HEADER.unpack_from(span, 0)
    if h[4] != tx.COMPRESSED_SENTINEL:
        entry = dict(encoder="raw", header=list(h[1:]))
        sb.require(m13.encode_chunk(dict(entry, kind=kind), decoded, retail.span) == span, "raw chunk does not round-trip")
        return entry
    tag, bits = struct.unpack_from("<I", span, 36)[0], span[40]
    base = dict(system=chunk.system_bytes, video=chunk.video_bytes, tag=tag, bits=bits)
    trials = [dict(base, encoder="vclz_greedy"), dict(base, encoder="vclz_fixed", stored=chunk.stored_size)]
    trials += [dict(encoder="greens_fit", template_chunk=k) for k, c in enumerate(retail.chunks)
               if c.kind == kind and c.stored_size == chunk.stored_size and c.compressed]
    trials.append(dict(base, encoder="vclz_optimal"))
    tried = []
    for entry in trials:
        try:
            if m13.encode_chunk(dict(entry, kind=kind), decoded, retail.span) == span:
                return entry
            tried.append(entry["encoder"] + ": other bytes")
        except Exception as exc:                 # an encoder that refuses this chunk: try the next
            tried.append(f"{entry['encoder']}: {type(exc).__name__}: {str(exc)[:80]}")
    raise sb.ScneBuildError(f"no encoder reproduces this {kind} chunk: " + "; ".join(tried))


# ------------------------------------------------------------------------------------------------ the deltas

def make_delta(variant, retail_bytes, out_bytes, streams):
    """(delta document, summary) of one variant; new streams go into ``streams`` {digest: (bytes, role)}."""
    tx = ml._tools()[0]
    retail = m13._Retail(retail_bytes)
    chunks = tx.parse_chunks(out_bytes, allow_trailing=True)
    spans = {retail.span(k): k for k in range(len(retail.chunks))}
    sources = [retail.decoded(k) for k in range(len(retail.chunks))]
    matcher = Matcher(sources)
    entries, summary = [], dict(copied_chunks=0, rebuilt_chunks=0, literal_bytes=0, copied_bytes=0, rebuilt=[])
    for c in chunks:
        span = out_bytes[c.offset:c.end_offset]
        decoded = tx.decode_chunk(out_bytes, c)[0]
        name = chunk_name(tx, out_bytes, c, decoded)
        entry = dict(index=c.index, kind=c.kind, name=name, chunk_sha256=sha(span), stored=c.stored_size)
        if span in spans:
            entry["copy"] = spans[span]
            summary["copied_chunks"] += 1
            entries.append(entry)
            continue
        ops = matcher.ops(decoded)
        literal = b"".join(decoded[at:at + n] for k, at, n in ops if k < 0)
        lit_ops, place = [], 0
        for k, at, n in ops:
            if k < 0:
                lit_ops.append((-1, place, n))
                place += n
            else:
                lit_ops.append((k, at, n))
        sb.require(m13.apply_ops(m13.decode_ops(m13.encode_ops(lit_ops)), literal, retail.decoded) == decoded,
                   f"{variant}: chunk {c.index} ops do not round-trip")
        op_bytes = m13.encode_ops(lit_ops)
        role = name if name in PACK_ROLES else "misc"
        streams.setdefault(sha(op_bytes), (op_bytes, "ops"))
        entry.update(find_encoder(tx, c.kind, span, decoded, c, retail))
        entry.update(decoded_size=len(decoded), decoded_sha256=sha(decoded), ops=sha(op_bytes),
                     literals=sha(literal) if literal else None, literal_bytes=len(literal),
                     copied_bytes=len(decoded) - len(literal), copy_ops=sum(1 for k, _a, _n in ops if k >= 0))
        if literal:
            streams.setdefault(sha(literal), (literal, role))
        summary["rebuilt_chunks"] += 1
        summary["literal_bytes"] += len(literal)
        summary["copied_bytes"] += len(decoded) - len(literal)
        summary["rebuilt"].append(f"{c.index}:{name}:{entry['encoder']}")
        entries.append(entry)
    end = chunks[-1].end_offset
    trailing = len(retail_bytes) - retail.end_of_chunks
    zeros = len(out_bytes) - end - trailing
    sb.require(zeros >= 0 and out_bytes[end:end + zeros] == bytes(zeros), f"{variant}: the bytes after the last chunk "
               "are not zeros and the retail trailing bytes")
    sb.require(out_bytes[end + zeros:] == retail_bytes[retail.end_of_chunks:], f"{variant}: trailing bytes differ")
    doc = dict(schema=m13.DELTA_SCHEMA, variant=variant, retail_chunks=len(retail.chunks), chunks=entries,
               tail=dict(zeros=zeros, retail_trailing=trailing > 0), summary={k: v for k, v in summary.items()})
    return doc, summary


def write_json(path, doc):
    raw = (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8")
    Path(path).write_bytes(raw)
    return raw


def build_store(streams, folder):
    """Packs by role; returns the index document."""
    (folder / "blobs").mkdir(parents=True, exist_ok=True)
    by_role = {}
    for digest, (data, role) in streams.items():          # insertion order: variant order, then chunk order
        by_role.setdefault(role, []).append((digest, data))
    index = dict(schema=m13.INDEX_SCHEMA, packs={}, streams={})
    for role in sorted(by_role):
        content = b"".join(d for _g, d in by_role[role])
        name = sha(content)
        packed = lzma.compress(content, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, filters=XZ_FILTERS)
        (folder / "blobs" / f"{name}.xz").write_bytes(packed)
        index["packs"][name] = dict(file=f"{name}.xz", role=role, size=len(content), xz_size=len(packed),
                                    streams=len(by_role[role]))
        at = 0
        for digest, data in by_role[role]:
            index["streams"][digest] = [name, at, len(data)]
            at += len(data)
    return index


# ------------------------------------------------------------------------------------------------ sources

def sky_sources(art_py):
    """SKY_SOURCES from the generator's art.py, read without importing it."""
    tree = ast.parse(Path(art_py).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "SKY_SOURCES" for t in node.targets):
            out = {}
            for k, v in zip(node.value.keys, node.value.values):
                sb.require(isinstance(v, ast.Call) and v.func.id == "dict", "SKY_SOURCES entry is not dict(...)")
                out[ast.literal_eval(k)] = {kw.arg: ast.literal_eval(kw.value) for kw in v.keywords}
            return out
    raise sb.ScneBuildError("SKY_SOURCES not found in art.py")


def menu_picture_source():
    """The menu picture (data/nfl2k5_majestic13/preview.png, written by the venue step over the stadium_s51 slot): the
    author's own capture of the venue running in the game; it is not made by this tool, only listed here."""
    from mod_editor.core import nfl2k5_majestic13_venue as venue
    return dict(
        origin="the mod's own capture of the venue in the game",
        file=venue.PICTURE_FILE.name,
        what="Majestic 13 from outside by day, with the Earth below (an indexed 256 x 128 PNG that holds exactly the "
             "palette and indices of the picture that was checked in the game)",
        credit="2K5 Mod Studio (SOFTDRINK 2K28): a 4x capture of the venue in xemu, 2026-12-10 "
               "(work/day_zenith/majestic13_day_zenith_4x_exterior.png), fitted to 2.25:1 and reduced to 256 colours by "
               "the author-time tool sc/preview_disc.py",
        licence="the mod's own work, under the repository's licence; the Earth in view is the NASA Blue Marble texture "
                "credited above",
        png_sha256=sha(venue.PICTURE_FILE.read_bytes()),
        video_sha256=venue.PICTURE_SHA256,
        majestic13_use="the menu picture: the video bytes of the stadium_s51 slot of stadium_shots.cdf "
                       "(Team Options and Team Select)")


def sources_doc(generator, fieldart):
    entries = []
    for file, rec in sky_sources(Path(generator) / "art.py").items():
        entries.append(dict(origin="generator art.py SKY_SOURCES", file=file, **rec,
                            majestic13_use="in the bundles: " + SKY_USE.get(file, "a cityscape texture")))
    field = json.loads((Path(fieldart) / "SOURCES.json").read_text(encoding="utf-8"))
    used = {f: k for k, f in FIELD_ART.items()}
    used_urls = {r["source_url"]: r["file"] for r in field["files"] if r["file"] in used}
    for rec in field["files"]:
        if rec["file"] in used:
            use = f"in the bundles: the field scene's {used[rec['file']]} texture (on the glass field)"
        elif rec["file"].startswith("assets/") and rec.get("source_url") in used_urls:
            use = f"in the bundles through {used_urls[rec['source_url']]}"
        else:
            use = "not in the bundles (a reference, a master or a preview)"
        entries.append(dict({"origin": "fieldart/SOURCES.json (generated " + field.get("generated", "?") + ")"}, **rec,
                            majestic13_use=use))
    entries.append(menu_picture_source())
    gen = Path(generator)
    entries.append(dict(
        origin="the mod's own work",
        what="the Majestic 13 building (bowl, rings, lattice, boards, lamps), its baked light, the cityscape layout, the "
             "glass field, the intro flyover and every remaining texture (painted nebulae, dome, truss, panels, the "
             "saucer silhouette, deck and bench mats, the dark sky): generated by the author-time generator",
        credit="2K5 Mod Studio (SOFTDRINK 2K28), author-time generator",
        licence="the mod's own work, under the repository's licence",
        generator_files={f"sc/{f}": sha((gen / f).read_bytes()) for f in GENERATOR_FILES if (gen / f).is_file()},
        generator_note=f"generator revision {REVISION}; file hashes as of the delta tool's run, outside the repo "
                       "(the study folder's sc, helpers in ../tools)",
        majestic13_use="in the bundles: everything not credited above and not copied from the user's retail disc"))
    return dict(schema="nfl2k5_majestic13_sources/v1", venue=m13.NAME, sources=entries)


# ------------------------------------------------------------------------------------------------ main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for key, value in DEFAULTS.items():
        ap.add_argument("--" + key, default=value)
    ap.add_argument("--receipt", default=None, help="optional apply receipt: check after_sha256 of the verified bundles")
    ap.add_argument("--out", default=str(m13.DATA_DIR))
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)
    t0 = time.time()
    names = dict(zip(m13.VARIANTS, m13.bundle_names(m13.TEMPLATE_CODE)))
    retail = read_disc(args.retail, names.values())
    cand = read_disc(args.candidate, names.values()) if args.candidate and Path(args.candidate).is_file() else {}
    verified = {v: (Path(args.verified) / f"apogee_{n}").read_bytes() for v, n in names.items()}
    if args.receipt:
        doc = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
        after = {r["name"]: r["after_sha256"] for r in doc}
        bad = [v for v, n in names.items() if after.get(n) != sha(verified[v])]
        sb.require(not bad, f"verified bundles differ from the receipt: {bad}")
    streams, deltas, summaries = {}, {}, {}
    for v in m13.VARIANTS:
        t = time.time()
        deltas[v], summaries[v] = make_delta(v, retail[names[v]][1], verified[v], streams)
        s = summaries[v]
        log(f"{v}: copied {s['copied_chunks']} rebuilt {s['rebuilt_chunks']} literal {s['literal_bytes']} "
            f"copied-decoded {s['copied_bytes']} [{', '.join(s['rebuilt'])}] {time.time() - t:.1f}s")
    stage = Path(args.scratch) / f"stage-{os.getpid()}"
    sb.require(not stage.exists(), f"{stage} exists")
    (stage / "delta").mkdir(parents=True)
    index = build_store(streams, stage)
    index_raw = write_json(stage / "blobs" / "index.json", index)
    variants = {}
    for v in m13.VARIANTS:
        raw = write_json(stage / "delta" / f"{v}.json", deltas[v])
        idx, data = retail[names[v]]
        variants[v] = dict(template_name=names[v], retail_outer_index=idx, retail_name_id=ml.name_id(names[v]),
                           retail_size=len(data), retail_sha256=sha(data), output_size=len(verified[v]),
                           output_sha256=sha(verified[v]), same_size_as_retail=len(verified[v]) == len(data),
                           delta=f"delta/{v}.json", delta_sha256=sha(raw),
                           copied_chunks=summaries[v]["copied_chunks"], rebuilt_chunks=summaries[v]["rebuilt_chunks"],
                           literal_bytes=summaries[v]["literal_bytes"])
        if cand:
            variants[v]["generator_template_sha256"] = sha(cand[names[v]][1])
            variants[v]["generator_template_is_retail"] = cand[names[v]][1] == data
    write_json(stage / "SOURCES.json", sources_doc(args.generator, args.fieldart))
    files = sorted(p for p in stage.rglob("*") if p.is_file())
    pins_doc = dict(
        schema=m13.PINS_SCHEMA, owner=m13.OWNER, name=m13.NAME, template_code=m13.TEMPLATE_CODE, label=m13.LABEL,
        generator=dict(revision=REVISION, files=[f"sc/{f}" for f in GENERATOR_FILES],
                       note="nine bundles built from the s44 bundles of the SOFTDRINK 2K28 beta 81 candidate "
                            "a94518f3e by the author's generator; the version verified in the game on 12/10 was r18"),
        matcher=dict(block=BLOCK, min_copy=MIN_COPY, candidates=CANDIDATES),
        store=dict(index_sha256=sha(index_raw), streams=len(index["streams"]), packs=len(index["packs"]),
                   literal_bytes=sum(len(d) for d, r in streams.values() if r != "ops"),
                   op_bytes=sum(len(d) for d, r in streams.values() if r == "ops"),
                   xz_bytes=sum(p["xz_size"] for p in index["packs"].values())),
        variants=variants)
    write_json(stage / "pins.json", pins_doc)
    total = sum(p.stat().st_size for p in stage.rglob("*") if p.is_file())
    log(f"staged {len(files) + 1} files, {total} bytes, {len(index['streams'])} streams in {len(index['packs'])} packs")
    # the gate: compose every bundle from the staged data with the product module
    t = time.time()
    composed = m13.compose_all({v: retail[names[v]][1] for v in m13.VARIANTS}, workers=args.workers, data_dir=stage)
    bad = [v for v in m13.VARIANTS if composed[v] != verified[v]]
    sb.require(not bad, f"composing from the staged data does not reproduce {bad}; nothing written")
    log(f"compose check: all nine byte-exact ({time.time() - t:.1f}s with {args.workers} workers)")
    # install: replace the data folder's files with the staged ones; old packs the old index names are removed by name
    out = Path(args.out)
    old_files = []
    if (out / "blobs" / "index.json").is_file():
        old = json.loads((out / "blobs" / "index.json").read_text(encoding="utf-8"))
        old_files = [p["file"] for p in old.get("packs", {}).values()]
    (out / "delta").mkdir(parents=True, exist_ok=True)
    (out / "blobs").mkdir(parents=True, exist_ok=True)
    staged = sorted(p.relative_to(stage) for p in stage.rglob("*") if p.is_file())
    for rel in staged:
        shutil.copyfile(stage / rel, out / rel)
        sb.require((out / rel).read_bytes() == (stage / rel).read_bytes(), f"copy of {rel} differs")
    new_packs = {p["file"] for p in index["packs"].values()}
    for name in old_files:
        if name not in new_packs and (out / "blobs" / name).is_file():
            (out / "blobs" / name).unlink()
    for rel in staged:
        (stage / rel).unlink()
    for d in (stage / "blobs", stage / "delta", stage):
        d.rmdir()
    log(f"MAJESTIC13_DELTA_OK {len(staged)} files, {total} bytes into {out} ({time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
