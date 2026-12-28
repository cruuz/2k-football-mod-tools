"""Full-size stadium scenes: the last step that writes a stadium's model, near the end of a disc build
(beta 81; Highmark Stadium only).

Every stadium option writes its scene into the bytes the retail scene occupied, so a detailed model has to be thinned
until its compressed stream fits. The game itself has no such limit: its scene loader (0x45A90) takes unpacked size
plus scratch from the main heap and reads the stored bytes to the end of that block, and no fixed file size is compared
there (READ IN CODE). What a bigger scene costs is main-heap memory (``nfl2k5_memory_budget``), not disc space.

This step runs after every writer that needs a stadium bundle's old size:

* the option's own step (Highmark Stadium) has written its space-saving scene, field, cameras and cityscape in place;
* here the stadium scene chunk alone is replaced with the model's full-size scene, the club's fan art is painted on
  that scene, the afternoon field shadow is cast again from it, and all nine bundles of the venue go to the disc in one
  archive rewrite (``nfl2k5_historic_styles.rewrite_archive``; compaction removes the packs it leaves behind);
* the receipts of Modern colour, the 2026 venue art and the playing surfaces take the new bundle hashes. Their own spans all lie before the stadium scene and keep their bytes, which is checked. (Behind it lie the
  cameras and small textures, the field shadow among them; they move with the scene's growth.)

The Broadcast greens run after it. They recolour the grass inside the stadium scene (the ``env_grass`` palette) and fit
the scene into whatever span it has; run the other way round, this step would put the old green back. A scene that
anything has changed after the option and its fan art is refused, never overwritten.

If the step is left out (no pins, no room on the drive, a model that does not compile), the disc keeps the
space-saving stadium, which is complete on its own.

``data/nfl2k5_stadium_room/pins.json`` holds sizes and hashes only. With an empty ``stadiums`` the step is
switched off and says so in the receipt; without the file a release build stops. A bundle's size on the disc must be exactly the retail size or the pinned full size.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import struct
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PINS_PATH = ROOT / "data" / "nfl2k5_stadium_room" / "pins.json"
PINS_SCHEMA = "nfl2k5_stadium_room_pins/v1"
RECEIPT_SCHEMA = "nfl2k5_stadium_room/v1"
LABEL = "Full-size stadiums (EXPERIMENTAL / UNWITNESSED)"
#: venue prefix: (Build option, model module). One venue only (project rule, 2026-12-22): each one costs main heap.
STADIUMS = {"s03": ("modern_highmark", "nfl2k5_highmark_model")}
#: bytes kept free in the full-size span, so that the club's fan art (which compresses a little worse than the plain
#: cloth it replaces) still fits at full colour
SPARE = 32 * 1024
#: the archive rewrite writes the changed packs again at the end of the copy (up to about 2.3 GB for s03)
DISC_ROOM = 3 * 1024 ** 3


class StadiumRoomError(ValueError):
    """The full-size stadium cannot be written, or the disc does not carry what its pins say."""


def require(ok, message):
    if not ok:
        raise StadiumRoomError(message)


def sha(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def align(value, unit):
    return -(-value // unit) * unit


# --- the pins --------------------------------------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _read_pins(path, _stamp):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    require(doc.get("schema") == PINS_SCHEMA and type(doc.get("stadiums")) is dict, "unsupported full-size stadium pins")
    require(set(doc["stadiums"]) <= set(STADIUMS), "the full-size stadium pins name an unknown venue")
    return {prefix: {row["name"]: row for row in rows} for prefix, rows in doc["stadiums"].items()}


def pins():
    """{venue prefix: {bundle name: pin}}; empty when this build carries no full-size stadium."""
    try:
        stat = PINS_PATH.stat()
    except FileNotFoundError:
        return {}
    return _read_pins(str(PINS_PATH), (stat.st_mtime_ns, stat.st_size))


def available(prefix):
    return bool(pins().get(prefix))


def switched_off():
    """True when pins.json is there and names no stadium: the decision to ship the space-saving one, which stands in the
    receipt. A missing pins.json is not a decision; mod_build stops a release build on it."""
    return PINS_PATH.is_file() and not pins()


def full_pin(name, size):
    """The full-size pin of the bundle ``name`` when ``size`` is its full size on the disc, else None."""
    row = pins().get(name[:3], {}).get(name)
    return row if row is not None and size == row["full_size"] else None


def known_size(name, size, retail_size):
    """True for the two sizes a stadium bundle may have: the retail size, or this step's pinned full size."""
    return size == retail_size or full_pin(name, size) is not None


# --- one bundle ------------------------------------------------------------------------------------------------------

def _tools():
    from . import nfl2k5_modern_venues_2026 as mv
    return mv._tools()[0], mv


def _stadium_chunk(bundle):
    _tx, mv = _tools()
    return mv.bundle_scenes(bundle)["stadium"]


def full_chunk(module, retail_bundle, name, dry_bundle):
    """(stadium scene chunk, info): the model's full-size scene in a span as large as it needs, plus ``SPARE``.

    A model module may offer ``full_model(venue)``, the geometry with its full detail; otherwise its normal model is
    used. The scene itself always comes from the module's own ``build_scene``."""
    from . import nfl2k5_scne_builder as sb
    from . import nfl2k5_sofi_model as sm
    model = (getattr(module, "full_model", None) or module.build)(venue=name[:3])
    scene = module.build_scene(retail_bundle, name, model, dry_bundle=dry_bundle)
    decoded, system, video = sb.serialize(scene)
    span = sm._chunk_span(retail_bundle, _stadium_chunk(retail_bundle))
    _chunk, tight = sb.compressed_chunk("SCNE", decoded, system, video, stream_tag=struct.unpack_from("<I", span, 36)[0],
                                        offset_bits=span[40])
    chunk, info = sb.fixed_span_chunk("SCNE", decoded, system, video, span, stored=align(tight["stored"] + SPARE, 16))
    return chunk, dict(info, system=system, video=video, tight=tight["stored"], decoded_sha256=sha(decoded),
                       vertices=sum(s.vertex_count for s in scene.shapes))


def with_chunk(bundle, chunk):
    """The bundle with its stadium scene chunk replaced by ``chunk`` (any size); every other byte is kept in order."""
    tx, _mv = _tools()
    old = _stadium_chunk(bundle)
    out = bytes(bundle[:old.offset]) + bytes(chunk) + bytes(bundle[old.offset + tx.HEADER.size + old.stored_size:])
    before, after = tx.parse_chunks(bundle, allow_trailing=True), tx.parse_chunks(out, allow_trailing=True)
    require([c.kind for c in before] == [c.kind for c in after], "the full-size bundle's chunk list differs")
    return out


def heap_charge(bundle):
    """Main-heap bytes the loaded bundle takes, the measure of ``nfl2k5_memory_budget.VENUES`` (each unpacked chunk
    costs align128(size + 128))."""
    tx, _mv = _tools()
    sizes = [c.system_bytes + c.video_bytes for c in tx.parse_chunks(bundle, allow_trailing=True)]
    return sum(align(size + 128, 128) for size in sizes if size)


def _pin_row(name, retail_bundle, small, full, start, info):
    """``small`` is the option's own in-place bundle, ``full`` the same bundle with the full-size scene."""
    small_end = _stretch_end(small)
    length = _stretch_end(full) - start
    require(length - (small_end - start) == len(full) - len(small), f"{name}: the full-size stretch does not add up")
    return dict(name=name, size=len(retail_bundle), full_size=len(full), offset=start, length=length,
                model_sha256=sha(full[start:start + length]), system=info["system"], video=info["video"],
                scratch=info["scratch"], stored=info["stored"], vertices=info["vertices"], heap_charge=heap_charge(full))


def _stretch_end(bundle):
    from . import nfl2k5_metlife_model as mm
    cam, _decoded = mm._cameras_chunk(bundle)
    return cam.offset + 32 + cam.stored_size


def _compile(job):
    """Worker: (module name, bundle name, retail bundle, dry retail bundle) -> (name, chunk, info)."""
    module_name, name, retail_bundle, dry_bundle = job
    module = importlib.import_module(f"{__package__}.{module_name}")
    chunk, info = full_chunk(module, retail_bundle, name, dry_bundle)
    return name, chunk, info


def _compile_all(prefix, retail, *, workers=None, progress=None, names=None):
    from . import nfl2k5_sofi_model as sm
    module = importlib.import_module(f"{__package__}.{STADIUMS[prefix][1]}")
    jobs = [(STADIUMS[prefix][1], n, retail[n], retail[module.dry_of(n)]) for n in (names or module.VARIANTS)]
    results = sm._ml().run_jobs(_compile, jobs, workers=workers, progress=progress, label="Full-size stadium")
    return {name: (chunk, info) for name, chunk, info in results}


def record_pins(source, prefix="s03", out_path=None, *, progress=None, workers=None):
    """Author time: compile the venue's nine full-size bundles from the retail disc and pin their sizes and hashes.
    The model's own in-place pins must be recorded first: the cityscape and the cameras come from them."""
    out_path = Path(out_path or PINS_PATH)
    module = importlib.import_module(f"{__package__}.{STADIUMS[prefix][1]}")
    built = module.build_all(source, workers=workers, progress=progress)
    chunks = _compile_all(prefix, {n: row[0] for n, row in built.items()}, workers=workers, progress=progress)
    rows = []
    for name in module.VARIANTS:
        retail_bundle, small, _info = built[name]
        start, end = module.stretch(retail_bundle)
        require(sha(small[start:end]) == module._pin(name)["model_sha256"], f"{name}: record the model's own pins first")
        rows.append(_pin_row(name, retail_bundle, small, with_chunk(small, chunks[name][0]), start, chunks[name][1]))
    doc = dict(schema=PINS_SCHEMA, label=LABEL, source_note="sizes and hashes, compiled from the retail archive",
               stadiums={**{p: list(r.values()) for p, r in pins().items()}, prefix: rows})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return doc


# --- the disc --------------------------------------------------------------------------------------------------------

def bundle_state(archive, entry, name, *, fan_receipt=None):
    """"applied" / "foreign" for a bundle that has its pinned full size; None for any other size."""
    pin = full_pin(name, entry.size)
    if pin is None:
        return None
    from . import nfl2k5_model_fan_art as fans
    have = sha(archive.read(entry.virtual_offset + pin["offset"], pin["length"]))
    return "applied" if have == pin["model_sha256"] or fans.applied(have, pin, fan_receipt) else "foreign"


def venue_state(source, prefix="s03"):
    """"retail size" / "full size" / "mixed" / "foreign": the sizes of the venue's nine bundles on a disc."""
    _tx, mv = _tools()
    states = set()
    with mv._outer_image()(str(source)) as archive:
        for pin in mv.venues()[prefix]["bundles"]:
            entry = archive.entries[pin["outer"]]
            if entry.name_id != pin["name_id"]:
                return "foreign"
            states.add("retail size" if entry.size == pin["size"] else
                       "full size" if full_pin(pin["name"], entry.size) else "foreign")
    return states.pop() if len(states) == 1 else ("foreign" if "foreign" in states else "mixed")


def _grown_row(row, before, after, start, name):
    """A receipt row that described ``before`` describes ``after``: every span it names ends before the stadium scene."""
    for key in ("sites", "edits"):
        for site in row.get(key) or ():
            if isinstance(site, dict) and "offset" in site and "size" in site:
                at, end = site["offset"], site["offset"] + site["size"]
                require(end <= start, f"{name}: another option wrote behind the stadium scene")
                require(before[at:end] == after[at:end], f"{name}: a span of another option changed")
    return row


def _update_receipts(target, changed, starts):
    """Modern colour, the 2026 venue art and the playing surfaces record each bundle's hash: take the new one. (The
    greens run after this step.) ``changed``: {name: (before, after)}. A row that did not describe ``before`` is not touched (its owner's state
    is then what it was)."""
    from . import nfl2k5_modern_color as colour
    from . import nfl2k5_modern_surfaces as surfaces
    from . import nfl2k5_modern_venues_2026 as mv
    updated = []
    colour_doc = colour.read_image_receipt(target)
    venue_doc = mv.read_receipt(target)
    surface_doc = surfaces.read_receipt(target)
    for label, rows, key, doc, save in (
            ("colour", (colour_doc or {}).get("bundle_pins"), "applied_sha256", colour_doc,
             lambda d: colour._save_image_receipt(target, d)),
            ("venue art", (venue_doc or {}).get("bundles"), "applied_sha256", venue_doc,
             lambda d: mv._save_receipt(target, d)),
            ("surfaces", (surface_doc or {}).get("bundles"), "applied_sha256", surface_doc,
             lambda d: surfaces._save_json(surfaces.receipt_path(target), d))):
        touched = False
        for name, (before, after) in changed.items():
            row = (rows or {}).get(name)
            if not isinstance(row, dict) or row.get(key) != sha(before):
                continue
            rows[name] = dict(_grown_row(row, before, after, starts[name], name), **{key: sha(after)})
            touched = True
        if touched:
            save(doc)
            updated.append(label)
    return updated


def apply_to_image(target, prefix="s03", *, retail_source, art_root=None, progress=None, workers=None):
    """Build step, after the in-place stadium writers and before the greens: the venue's full-size stadium scene in all nine bundles."""
    from . import nfl2k5_historic_styles as hs
    from . import nfl2k5_model_fan_art as fans
    from . import nfl2k5_music_archive as archive_module
    from . import nfl2k5_stadium_shadow as shadow
    from . import platform_compat
    _tx, mv = _tools()
    say = progress or (lambda message, done, total: None)
    target = Path(target)
    module = importlib.import_module(f"{__package__}.{STADIUMS[prefix][1]}")
    rows = pins().get(prefix)
    require(rows and set(rows) == set(module.VARIANTS), "this build carries no full-size scene for the stadium")
    state = venue_state(target, prefix)
    if state == "full size":
        return dict(verify(target, prefix), state="already_applied")
    require(state == "retail size", f"the stadium's packages have an unknown size ({state})")
    free = platform_compat.available_bytes(target.parent)
    require(free >= DISC_ROOM, f"the full-size stadium needs {DISC_ROOM / 1024 ** 3:.0f} GiB free beside the disc copy "
            f"while it is written, and {free / 1024 ** 3:.1f} GiB are free")
    retail = module.read_retail(retail_source)
    model_receipt = module.read_receipt(target)
    fan_rows = fans.receipt_rows(target, model_receipt)
    current, outers = {}, {}
    with mv._outer_image()(str(target)) as archive:
        for pin in mv.venues()[prefix]["bundles"]:
            name, entry = pin["name"], archive.entries[pin["outer"]]
            require(module.bundle_state(archive, name, fan_receipt=(fan_rows.get(name) or {}).get("fan_art")) == "applied",
                    f"{name}: the stadium option's own model is not on the disc")
            current[name], outers[name] = archive.read(entry.virtual_offset, entry.size), pin["outer"]
    chunks = _compile_all(prefix, retail, workers=workers, progress=say)
    results = []
    for name in module.VARIANTS:
        pin, (chunk, info) = rows[name], chunks[name]
        after = with_chunk(current[name], chunk)
        start = pin["offset"]
        # The scene on the disc wears the club's fan art; cityscape and cameras are the model's own, so the stretch
        # with the plain full-size scene is exactly the pinned one.
        require(len(after) == pin["full_size"] and sha(after[start:start + pin["length"]]) == pin["model_sha256"],
                f"{name}: the full-size stadium does not match its pin")
        results.append((name, after, info))
    results = fans.paint_results(results, retail, art_root, dict(bundles=list(rows.values())))
    edits, changed, starts, receipt_rows = {}, {}, {}, {}
    for name, after, info in results:
        cast, shadow_row = shadow.bundle_shadow(after, prefix)
        start, end = rows[name]["offset"], rows[name]["offset"] + rows[name]["length"]
        require(len(cast) == len(after) and cast[:end] == after[:end], f"{name}: the shadow left its own span")
        old = _stadium_chunk(current[name])
        require(old.offset >= start, f"{name}: the stadium scene is not where its pin says")
        edits[outers[name]] = cast
        changed[name], starts[name] = (current[name], cast), start
        receipt_rows[name] = dict(outer=outers[name], before_sha256=sha(current[name]), applied_sha256=sha(cast),
                                  size=len(cast), growth=len(cast) - len(current[name]), system=info["system"],
                                  video=info["video"], stored=info["stored"], fan_art=info.get("fan_art"),
                                  shadow=None if shadow_row is None else shadow_row["fit_rung"],
                                  heap_charge=heap_charge(cast))
    say("Full-size stadium: writing the nine packages", 0, 1)
    archive_row = hs.rewrite_archive(target, edits, ())
    with archive_module.Disc(target, descriptors=()) as disc:
        reader = hs.Target(disc)
        for name, (_before, after) in changed.items():
            require(reader.get(name) == after, f"{name}: the disc does not read back as written")
    # The shadow texture lies behind the stadium scene and the cameras, and no receipt names its span.
    updated = _update_receipts(target, changed, starts)
    if model_receipt is not None:
        for name, row in receipt_rows.items():
            model_receipt["bundles"][name] = dict(model_receipt["bundles"].get(name) or {}, full_size=row["size"],
                                                  applied_sha256=row["applied_sha256"], system=row["system"],
                                                  video=row["video"], fan_art=row["fan_art"])
        module.receipt_path(target).write_text(json.dumps(model_receipt, indent=1, default=str) + "\n", encoding="utf-8",
                                               newline="\n")
    fans.preserve_receipts(target, dict(bundles=receipt_rows))
    say("Full-size stadium: done", 1, 1)
    return dict(verify(target, prefix), schema=RECEIPT_SCHEMA, option=STADIUMS[prefix][0], bundles=receipt_rows,
                receipts_updated=updated, image_growth=archive_row["image_growth"], packs=sorted(archive_row["packs"]))


def verify(source, prefix="s03"):
    """All nine bundles have their full size and the option's own status reads them as applied."""
    module = importlib.import_module(f"{__package__}.{STADIUMS[prefix][1]}")
    state = venue_state(source, prefix)
    require(state == "full size", f"the full-size stadium packages are not on the disc ({state})")
    require(module.image_status(source) == "applied", "the stadium option does not read its full-size packages as applied")
    require(set(_shadow_report(source, prefix).values()) <= {"applied"}, "the field shadow is not the full-size stadium's")
    return dict(state="applied", label=LABEL, runtime_witnessed=False, venue=prefix)


def _shadow_report(source, prefix):
    from . import nfl2k5_stadium_shadow as shadow
    return shadow.image_report(source, (prefix,))


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python3 -m mod_editor.core.nfl2k5_stadium_room")
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("record-pins", help="author time: compile the full-size scenes and pin their sizes and hashes")
    r.add_argument("retail"); r.add_argument("--workers", type=int, default=None)
    a = sub.add_parser("apply-lab", help="lab only: the Build step on an already built disc copy")
    a.add_argument("disc"); a.add_argument("--retail", required=True); a.add_argument("--art-root", default=None)
    a.add_argument("--workers", type=int, default=None)
    s = sub.add_parser("status"); s.add_argument("disc")
    args = parser.parse_args(argv)
    say = lambda message, done, total: print(f"  {message}", flush=True)  # noqa: E731
    if args.command == "status":
        print(venue_state(args.disc))
    elif args.command == "record-pins":
        for row in record_pins(args.retail, progress=say, workers=args.workers)["stadiums"]["s03"]:
            print(row["name"], "stored", row["stored"], "unpacked", row["system"] + row["video"], "heap", row["heap_charge"])
    else:
        print(json.dumps(apply_to_image(args.disc, retail_source=args.retail, art_root=args.art_root, progress=say,
                                        workers=args.workers), indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
