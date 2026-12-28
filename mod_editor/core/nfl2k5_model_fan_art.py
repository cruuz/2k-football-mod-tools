"""Carry the selected u4 fan art onto retained model textures.

No artwork lives here. The build's existing venue-art folder supplies the same
manifest, retail PNGs, masters, rectangles and weather composition as u4. Models
without those materials keep their geometry and bytes. Base model pins remain
valid; a composed span is recognized through its checked build receipt. SoFi's
neutral s40, which has no club art, takes its reviewed residual cloth item from
the shared-art catalog instead (neutral_plan).
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

FAN_KEYS = frozenset(("banner_home_player", "banner_home_team", "banner_away_team"))


def receipt_rows(source, model_receipt):
    """Use the venue receipt retained by Studio's export/compaction paths too."""
    from . import nfl2k5_modern_venues_2026 as mv
    venue = mv.read_receipt(source) or {}
    rows = {name: dict(fan_art=pin) for name, pin in venue.get("model_fan_art", {}).items()}
    rows.update((model_receipt or {}).get("bundles", {}))
    # b81: later steps of the same build (surfaces, stadium light, greens) go on working inside the model's stretch. The
    # build follows each one from the pinned model to the finished disc (Descent); such a row takes the place of
    # the fan art's, whose hash the finished disc no longer has.
    for name, pin in venue.get(FINISHED, {}).items():
        rows[name] = dict(rows.get(name) or {}, fan_art=pin)
    return rows


# --- from the pinned model to the finished disc -------------------------------------------------------------------------

FINISHED = "model_finished"
MODELS = ("allegiant", "att", "everbank", "hard_rock", "highmark", "lambeau", "levis", "lucas_oil", "mercedes_benz", "sofi",
          "state_farm", "usbank")


def _pin_for(module, name, size):
    """The pin a bundle of this size is measured against: the model's own, or its full-size scene's."""
    pin = module._pin(name)
    if size != pin["size"]:
        from . import nfl2k5_stadium_room as room
        pin = room.full_pin(name, size)
    return pin


def has_models(target, options):
    """Whether ``target`` can hold a rebuilt stadium: one of ``options`` wrote it, or an earlier build left its receipt."""
    from . import nfl2k5_modern_venues_2026 as mv
    return any(f"modern_{short}" in options for short in MODELS) or mv.read_receipt(target) is not None


def track(target, found=None, only=None):
    """{bundle: where its descent starts} for every rebuilt stadium's bundle that reads "applied" on ``target`` now.
    Called after the options' own steps, and again (``only``) after the one step that replaces a scene as a whole. A
    bundle that is not its option's own is not in the result, and ``Descent`` never vouches for it."""
    import importlib
    from . import nfl2k5_modern_venues_2026 as mv
    found = dict(found or {})
    with mv._outer_image()(str(target)) as archive:
        for short in MODELS:
            try:
                module = importlib.import_module(f"{__package__}.nfl2k5_{short}_model")
                names = [n for n in module.VARIANTS if only is None or n.startswith(only)]
                rows = receipt_rows(target, module.read_receipt(target)) if names else {}
                sites = module._venue_pins() if names else {}
            except (ImportError, OSError, ValueError, KeyError):
                continue                                            # the option is not in this Studio
            for name in names:
                found.pop(name, None)
                receipt = (rows.get(name) or {}).get("fan_art")
                try:
                    if module.bundle_state(archive, name, fan_receipt=receipt) != "applied":
                        continue
                    entry = module._entry(archive, sites[name])
                    pin = _pin_for(module, name, entry.size)
                except (OSError, ValueError, KeyError, StopIteration):
                    continue
                have = mv.sha(archive.read(entry.virtual_offset + pin["offset"], pin["length"]))
                root = receipt["before_sha256"] if receipt and applied(have, pin, receipt) else have
                found[name] = dict(model=short, size=entry.size, offset=pin["offset"], length=pin["length"], root=root)
    return found


#: the steps of a build that may work inside a rebuilt stadium after its option wrote it. A change by any other step is a
#: fault: it stops a release build, and elsewhere the stadium loses its good name.
FOLLOWED_STEPS = ("stadium_shadows", "modern_surfaces", "missing_midfield", "playoff_field_art", "espn25_fields",
                  "full_size_stadiums", "stadium_light", "helmet_mirror", "broadcast_greens", "real_surfaces",
                  "super_bowl_hosts", "shield_everywhere")


class Descent:
    """Follows every rebuilt stadium from its pinned model to the finished disc: ``before`` and ``after`` stand round each
    step that may touch one, ``finish`` closes the chain. Whatever changes in between has no name and is not accepted."""

    def __init__(self, target, strict=False, say=None):
        self.target, self.strict, self.say = target, strict, say or (lambda text: None)
        self.found = track(target)
        self.steps = {name: [] for name in self.found}
        self.now = self.read()
        self.last = "the stadium options"

    def unknown(self, options):
        """The rebuilt stadiums of ``options`` (Build option names) with a bundle that is not recognised as their own."""
        import importlib
        out = []
        for short in MODELS:
            if f"modern_{short}" in options:
                module = importlib.import_module(f"{__package__}.nfl2k5_{short}_model")
                gone = [name for name in module.VARIANTS if name not in self.found]
                if gone:
                    out.append(f"{short.replace('_', ' ')} ({', '.join(gone[:3])}{' ...' if len(gone) > 3 else ''})")
        return out

    def read(self):
        import importlib
        from . import nfl2k5_modern_venues_2026 as mv
        out = {}
        if not self.found:
            return out
        with mv._outer_image()(str(self.target)) as archive:
            for name, row in self.found.items():
                module = importlib.import_module(f"{__package__}.nfl2k5_{row['model']}_model")
                entry = module._entry(archive, module._venue_pins()[name])
                out[name] = (mv.sha(archive.read(entry.virtual_offset + row["offset"], row["length"]))
                             if entry.size == row["size"] else None)
        return out

    def before(self, step):
        """Nothing may have changed since the last named step."""
        now = self.read()
        stray = sorted(name for name in now if now[name] != self.now[name])
        if stray:
            text = (f"a step between {self.last} and {step} changed rebuilt stadiums and is not on the list of steps that may: "
                    + ", ".join(stray[:4]) + (f" and {len(stray) - 4} more" if len(stray) > 4 else ""))
            if self.strict:
                raise ValueError(f"release build: {text}")
            self.say(text)
            for name in stray:
                del self.found[name], self.steps[name], self.now[name]

    def after(self, step):
        """``step`` has run: what it changed carries its name."""
        from . import nfl2k5_modern_venues_2026 as mv
        mv.require(step in FOLLOWED_STEPS, f"{step} is not a step that may change a rebuilt stadium")
        if step == "full_size_stadiums":                     # it replaces the whole scene: measured against the other pin
            changed = {n for n, h in self.read().items() if h != self.now[n]}
            if changed:
                self.found = track(self.target, self.found, only=tuple(sorted({n[:3] for n in changed})))
        now = self.read()
        for name in list(self.steps):
            if name not in now:
                del self.steps[name]                                             # no longer its option's own scene
            elif now[name] != self.now.get(name):
                self.steps[name].append(step)
        self.now, self.last = now, step

    def finish(self):
        """Write each stadium's finished hash beside the pinned model it came from, into the sidecar that export and
        compaction carry along; any later change to it reads "foreign" again. Returns {bundle: the steps that changed it}."""
        from . import nfl2k5_modern_venues_2026 as mv
        self.before("the end of the build")
        venue = mv.read_receipt(self.target)
        if venue is None or not self.found:
            return {}
        venue[FINISHED] = {name: dict(schema="nfl2k5_model_fan_art/v1", before_sha256=row["root"], offset=row["offset"],
                                      length=row["length"], after_sha256=self.now[name], steps=self.steps[name])
                           for name, row in sorted(self.found.items())}
        mv._save_receipt(self.target, venue)
        return {name: list(steps) for name, steps in sorted(self.steps.items())}


FINISHED_SITES = "finished_sites"
#: MetLife Stadium and the practice facility know their scenes by one fixed hash each. Later steps of the same build (light,
#: turf, today's shield) work in them too, so the finished build writes down what it holds there.
SITE_OPTIONS = ("modern_metlife_model", "modern_practice_field")


def _site_hashes(archive, option):
    """{bundle: the hashes of the places the option owns} on an open disc."""
    from . import nfl2k5_modern_venues_2026 as mv
    out = {}
    if option == "modern_metlife_model":
        from . import nfl2k5_metlife_model as metlife
        for pin in metlife.model_pins()["bundles"]:
            entry = archive.entries[pin["outer"]]
            mv.require(entry.name_id == pin["name_id"] and entry.size == pin["size"], f"{pin['name']}: not the file the option wrote")
            out[pin["name"]] = [mv.sha(archive.read(entry.virtual_offset + at, length))
                                for at, length, _skin, _model in metlife._sites(pin)]
    else:
        from . import nfl2k5_practice_field_model as practice
        for name in practice.VARIANTS:
            pin, entry = practice._pin(name), practice._entry(archive, practice._venue_pins()[name])
            mv.require(entry.size == pin["size"], f"{name}: not the file the option wrote")
            out[name] = [mv.sha(archive.read(entry.virtual_offset + pin["offset"], pin["length"]))]
    return out


def finish_sites(target, options):
    """At the end of a build: the finished hashes of the SITE_OPTIONS among ``options`` (those this build wrote) go into the
    venue art's side file, which export and compaction carry along. Any later change reads "foreign" again."""
    from . import nfl2k5_modern_venues_2026 as mv
    venue, wanted = mv.read_receipt(target), [o for o in SITE_OPTIONS if o in options]
    if venue is None or not wanted:
        return []
    with mv._outer_image()(str(target)) as archive:
        for option in wanted:
            venue.setdefault(FINISHED_SITES, {})[option] = _site_hashes(archive, option)
    mv._save_receipt(target, venue)
    return wanted


def finished_sites(source, option):
    """{bundle: hashes} the build of this disc wrote down for ``option``, or {}."""
    from . import nfl2k5_modern_venues_2026 as mv
    return ((mv.read_receipt(source) or {}).get(FINISHED_SITES) or {}).get(option) or {}


FINISHED_BUILD = "finished_build"


def note_build(target, executable, options):
    """The last word of a build: which options it installed, beside the finished executable they belong to. Many of them share
    files, so their own readers cannot know a finished disc; without this note the Studio lists parts of the user's own
    build as not recognized."""
    from . import nfl2k5_modern_venues_2026 as mv
    venue = mv.read_receipt(target)
    if venue is None:
        return False
    venue[FINISHED_BUILD] = dict(executable_sha256=mv.sha(executable), options=sorted(options))
    mv._save_receipt(target, venue)
    return True


def built_options(source, executable):
    """The options the build of this disc noted, or None: no note, or another executable than the one it finished."""
    from . import nfl2k5_modern_venues_2026 as mv
    row = (mv.read_receipt(source) or {}).get(FINISHED_BUILD)
    if not isinstance(row, dict) or row.get("executable_sha256") != mv.sha(executable):
        return None
    return [o for o in row.get("options") or () if isinstance(o, str)]


def preserve_receipts(target, model_receipt):
    """Carry model fan pins inside the already-supported venue-art sidecar.

    Standalone model callers still have their model receipt. A composed Studio
    build also has u4's receipt, which the exporter and compactor already copy.
    Its original bundle pins and ownership are left untouched.
    """
    from . import nfl2k5_modern_venues_2026 as mv
    venue = mv.read_receipt(target)
    if venue is None:
        return
    authored = {name: row["fan_art"] for name, row in model_receipt["bundles"].items() if row.get("fan_art")}
    if authored:
        venue.setdefault("model_fan_art", {}).update(authored)
        mv._save_receipt(target, venue)


def applied(have, pin, receipt):
    """Accept a composed span only if its receipt descends from a pinned model."""
    if not receipt:
        return False
    parents = {pin[k] for k in ("model_sha256", "model_portrait_sha256", "classic_sha256") if k in pin}
    return (receipt.get("schema") == "nfl2k5_model_fan_art/v1"
            and receipt.get("before_sha256") in parents
            and receipt.get("offset") == pin["offset"]
            and receipt.get("length") == pin["length"]
            and have == receipt.get("after_sha256"))


def paint_bundle(bundle, filename, plan):
    """Only P8 fan pixels/palettes change in the decoded stadium scene.

    The existing u4 painter supplies all sizing, mip, palette and weather rules.
    Texture indices are resolved on the finished model because it compacts them.
    Compression is refit inside the model's existing span without a palette step
    down. Every byte outside that compressed scene stays identical.
    """
    from . import nfl2k5_modern_venues_2026 as mv
    mm = mv._mm()
    chunk = mv.bundle_scenes(bundle)["stadium"]
    rec, decoded = mm._scene(bundle, chunk)
    remapped = []
    for item in plan["items"]:
        if item["scene"] != "stadium" or item["key"] not in FAN_KEYS:
            continue
        index = mv.find_stadium_texture(rec, item["key"])
        if index is None:
            continue  # removed by the model owner's geometry filter
        row = mv.p8_rows(rec)[index]
        mapped = deepcopy(item)
        mapped["variants"] = {filename[3:5]: [index, row["width"], row["height"]]}
        remapped.append(mapped)
    if not remapped:
        return bundle, None
    painted, detail = mv.paint_scene(decoded, rec, filename[:3], filename[3:5],
                                     dict(items=remapped), plan["base"], cap=256)
    span = mm.scene_span(bundle, chunk)
    after, fit = mm.fit_span(span, painted)
    mv.require(len(after) == len(span), f"{filename}: fan art escaped model span")
    mv.require(after[:32] == span[:32], f"{filename}: fan art changed model wrapper")
    tx = mv._tools()[0]
    back, _ = tx.decode_chunk(after, tx.parse_chunks(after, allow_trailing=True)[0])
    mv.require(back == painted, f"{filename}: fan art read-back differs")
    out = bytearray(bundle)
    out[chunk.offset:chunk.offset + len(span)] = after
    return bytes(out), dict(textures=detail["textures"], palette_cap=256,
                            decoded_before_sha256=mv.sha(decoded), decoded_after_sha256=mv.sha(painted),
                            fit=fit)


def neutral_plan(prefix, retail):
    """The plan for a neutral slot that a model writer builds (shared.MODEL_NEUTRAL: SoFi's s40), or None.

    Such a slot has no u4 team art and no venue-table row. Its retained fan
    cloth takes the reviewed residual items of the shared-art catalog instead,
    planned the way plan_venue plans a venue's items. Each item's texture is
    found in the retail dry-day stadium scene, which also supplies the weather
    base. paint_bundle then maps each item onto the finished model's own texture
    index, as it does for club art.
    """
    from . import nfl2k5_modern_venues_2026 as mv
    from . import nfl2k5_stadium_shared_art as shared
    if prefix not in shared.MODEL_NEUTRAL:
        return None
    items = list(shared.items(prefix))
    if not items:
        return None
    mv.require(all(i["scene"] == "stadium" and i["key"] in FAN_KEYS for i in items),
               f"{prefix}: a neutral model slot takes fan cloth items only")
    rec, decoded = mv.decode_scenes(retail[f"{prefix}dd.iff"])["stadium"]
    rows = mv.p8_rows(rec)
    planned, base = [], {}
    for item in items:
        index = mv.find_stadium_texture(rec, item["key"])
        mv.require(index is not None, f"{prefix}: {item['key']} names no retail dry-day texture")
        row = rows[index]
        mv.require([int(row["width"]), int(row["height"])] == item["size"],
                   f"{prefix}: {item['key']} is not {item['size'][0]}x{item['size'][1]} in the retail dry-day scene")
        planned.append(dict(item, dd=dict(scene="stadium", index=index), variants={}))
        base[("stadium", index)] = mv.read_texture(decoded, rec, row)
    manifest = shared.ART_ROOT / prefix / "manifest.json"
    return dict(prefix=prefix, items=planned, base=base,
                manifest=manifest.relative_to(shared.ROOT).as_posix(), digest=mv.sha(manifest.read_bytes()))


def _paint_task(task):
    """Worker: one bundle's fan art. A pure function of the compiled bundle, its file name and the venue plan."""
    name, bundle, plan = task
    return paint_bundle(bundle, name, plan)


def _plan_digest(plan):
    """What the painter reads from a plan: its items and arrays, plus the content of any master art file."""
    from . import nfl2k5_late_steps as late
    masters = {i["master"]: late.file_sha(Path(i["master"])) for i in plan["items"] if i.get("master")}
    return late.digest(plan, sorted(masters.items()))


def _step_cache():
    from . import nfl2k5_late_steps as late
    return late.StepCache.open("fan-art", **late.step_code("fan-art"))


def _painted(cache, key, bundle):
    """A remembered (bundle, detail), or None; the record is checked against its own digests and the bundle size."""
    from . import nfl2k5_late_steps as late
    if cache is None:
        return None
    record = cache.get(key)
    if not (isinstance(record, dict) and isinstance(record.get("after"), bytes) and isinstance(record.get("detail"), dict)
            and record.get("before_sha256") == late.sha(bundle) and record.get("after_sha256") == late.sha(record["after"])
            and len(record["after"]) == len(bundle)):
        return None
    return record["after"], record["detail"]


def paint_results(results, retail, art_root, pins):
    """Shared final texture step in each model writer, before archive writes.

    No art root means the original pinned model. Home venues take the art
    root's club fan art. SoFi's neutral s40 never takes club art. Under the
    same art-root switch it takes only its residual cloth item from the
    shared-art catalog (neutral_plan).

    Each bundle's painting is a pure function of the bundle and its venue's
    plan, so the painting runs in worker processes (nfl2k5_late_steps;
    NFL2K5_SERIAL_FAN_ART=1 or NFL2K5_BUILD_WORKERS=1 paints one bundle at a
    time here) and unchanged bundles come from a verified cache
    (NFL2K5_DISABLE_COMPILE_CACHE=1 turns it off). The receipts are built here
    in the original order either way.
    """
    from . import nfl2k5_modern_venues_2026 as mv
    from . import nfl2k5_stadium_shared_art as shared
    from . import nfl2k5_late_steps as late
    if not art_root:
        return results
    art = mv.load_art(art_root)
    plans = {}
    by_name = {p["name"]: p for p in pins["bundles"]}
    rows = []   # (name, bundle, info, venue, plan or None) in the caller's order
    for name, bundle, info in results:
        prefix = name[:3]
        venue = art["venues"].get(prefix)
        if venue is None and prefix not in shared.MODEL_NEUTRAL:
            rows.append((name, bundle, info, None, None))
            continue
        if prefix not in plans:
            if venue is None:
                plans[prefix] = neutral_plan(prefix, retail)
            else:
                # Keep only u4 fan items. Sponsor supplements never enter a model.
                fans = dict(venue, items=[i for i in venue["items"]
                                         if i["scene"] == "stadium" and i["key"] in FAN_KEYS])
                # Only the fan items are planned here, so a venue that asks the field pass to add a missing
                # midfield mark (Hard Rock's manifest does) has no center_logo item left to name.
                fans.pop("add_missing_midfield", None)
                if not fans["items"]:
                    plans[prefix] = None
                else:
                    planned = mv.plan_venue(prefix, fans, {n: b for n, b in retail.items() if n[:3] == prefix})
                    planned["items"] = [i for i in planned["items"] if i["key"] in FAN_KEYS]
                    plans[prefix] = planned
        rows.append((name, bundle, info, venue, plans[prefix]))
    todo = [index for index, row in enumerate(rows) if row[4] is not None]
    painted = {}
    if todo:
        cache = _step_cache()
        keys, misses, digests = {}, [], {}
        for index in todo:
            name, bundle, _info, _venue, plan = rows[index]
            if id(plan) not in digests:
                digests[id(plan)] = _plan_digest(plan) if cache is not None else None
            if cache is not None:
                keys[index] = cache.key(name, late.sha(bundle), digests[id(plan)])
                hit = _painted(cache, keys[index], bundle)
                if hit is not None:
                    painted[index] = hit
                    continue
            misses.append(index)
        tasks = [(rows[i][0], rows[i][1], rows[i][4]) for i in misses]
        for index, answer in zip(misses, late.ordered_map(
                _paint_task, tasks, late.worker_count(len(tasks), "NFL2K5_SERIAL_FAN_ART", per_worker_mb=900))):
            painted[index] = answer
            after, detail = answer
            if cache is not None and detail is not None:
                cache.put(keys[index], dict(after=after, detail=detail, before_sha256=late.sha(rows[index][1]),
                                            after_sha256=late.sha(after)))
    out = []
    for index, (name, bundle, info, venue, plan) in enumerate(rows):
        if plan is None:
            out.append((name, bundle, info))
            continue
        after, detail = painted[index]
        if detail is not None:
            pin = by_name[name]
            start, end = pin["offset"], pin["offset"] + pin["length"]
            source = venue or plan
            receipt = dict(schema="nfl2k5_model_fan_art/v1", offset=start, length=pin["length"],
                           before_sha256=mv.sha(bundle[start:end]), after_sha256=mv.sha(after[start:end]),
                           manifest=source["manifest"], art_digest=source["digest"], **detail)
            mv.require(applied(receipt["after_sha256"], pin, receipt),
                       f"{name}: fan art requires a pinned base model")
            info = dict(info, fan_art=receipt)
        out.append((name, after, info))
    return out
