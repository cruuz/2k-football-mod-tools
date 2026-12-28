#!/usr/bin/env python3
"""Does every stadium of a finished disc carry the stored light, and which one?

    python3 tools/b81/b81_stadium_light_disc_check.py DISC --retail RETAIL_DISC [--workers 4] [--lite] [--receipt FILE]

Run it from the tree the disc was built from: that tree's data/nfl2k5_stadium_light is what the disc is held against.
The light step leaves a stadium as it is when its shape is not the one the light was made for; outside a release build
that is only a note. This reads the disc instead of the receipt. For every home, the neutral SoFi and the nine later
Super Bowls, nine files each (day, late, night; dry, rain, snow), it works out the vertex colours the stored light gives
this very scene and compares them with the ones in the file.

yes   the building and the ground outside the lines have the light of this tree
OLD   the shape fits and most colours do, but not all: the light of another version, or a later step changed it
NO    no light: the shape is another one, the colours are the building's own, the file is missing, the dry field has no shade

Exit 1 with a single file that is not "yes". Stadiums that keep the game's own light by decision (``light: false`` in
venues.json) are listed, not judged. The Anniversary games in a rebuilt stadium are judged too: the ones of KNOWN are
named as known exceptions, any other without the light fails the disc. ``--receipt``: the build's receipt; a build made
the way a user makes it goes on past a stadium the light does not fit and only writes a note, so one such note, or the
light among the steps left out, fails the disc too.

``--lite``: the 64 MB disc. It has no Super Bowls LXVI to LXX. The files ``no_added_shadow_at_64_mb`` of venues.json
names get no field shadow they did not have before, and the stadiums of ``original_light_at_64_mb`` keep the retail shape and
light. Both are expected and named; a shadow added there all the same, or another shape, is a fault. On any other disc a
missing shadow or a missing light stays a fault. Read only.
"""
import argparse
import collections
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
CODES = tuple(t + w for t in "dan" for w in "drs")
#: share of the lit points that must have the stored light's colour, within NEAR steps of 255. A lit file has all of them;
#: an unlit one 2 in 100, the light of an older version up to 99 in 100 (measured on 12/24)
ENOUGH, NEAR = .998, 2
#: Anniversary games (row of nfl2k5_espn25_fields) in our rebuilt stadiums that go without the light in beta 81: their
#: files are copied from the stadium's before the light step runs. Empty this when they get it.
KNOWN = (27, 29, 36, 42, 44, 45, 46, 48, 49, 50, 51)
_OPEN = {}


def homes(light):
    """{stadium: stadium whose light it carries} of every venue with a stored light."""
    return {v: v for v, row in sorted(light.venues()["venues"].items()) if row.get("light", True) is not False}


def moments():
    """{first three letters of the file: (row, title, stadium it copies)} of the Anniversary games in a rebuilt stadium."""
    from mod_editor.core import nfl2k5_espn25_fields as fields
    return {f"a{r['row'] - 1:02d}": (r["row"], r["title"], r["source_prefix"]) for r in fields.catalog()
            if r["source_kind"] == "built"}


def super_bowls(lite=False):
    from mod_editor.core import nfl2k5_super_bowl_hosts as hosts
    return {h["code"]: h["source"] for h in hosts.HOSTS + (() if lite else hosts.LATER_HOSTS)}


def receipt_faults(receipt):
    """What a build's receipt says went wrong with the stadium light: its notes, and the step among those left out."""
    faults = [note for note in receipt.get("user_notes") or () if "stadium light" in str(note).lower()]
    faults += ["the step was left out" for row in receipt.get("left_out") or ()
               if (row.get("step") if isinstance(row, dict) else row) == "stadium_light"]
    if (receipt.get("result") or {}).get("stadium_light", "missing") != "applied":
        faults.append(f"the build says: {(receipt.get('result') or {}).get('stadium_light', 'step not in the receipt')}")
    return faults


def share(expected, now, use):
    """How many of the lit points have the expected colour."""
    import numpy as np
    if not use.any():
        return 1.0
    return float((np.abs(expected[use].astype(int) - now[use].astype(int)).max(1) <= NEAR).mean())


def original(data, retail):
    """[why not] for a stadium that should be the retail disc's in shape and light."""
    from mod_editor.core import nfl2k5_stadium_light as sl
    ml, seen = sl._ml(), []
    for file in (data, retail):
        rec, decoded = ml._scene(file, ml.bundle_scenes(file)["stadium"])
        seen.append((sl.geometry_key(rec, decoded), sl.read_colours(rec, decoded)[:, 2::-1]))
    (shape, now), (old_shape, old) = seen
    if shape != old_shape:
        return ["stadium: not the original shape"]
    same = share(old, now, old.any(1) | now.any(1))
    return [] if same >= ENOUGH else [f"stadium: {same:.1%} of its points have the original light"]


def look(data, name, source, lights, retail, lite=False):
    """One file: dict(state, light, stadium, field, why). ``source``: the home file whose light it should carry."""
    import numpy as np
    from mod_editor.core import nfl2k5_stadium_light as sl, nfl2k5_stadium_shadow as shadow
    if lite and source[:3] in sl.original_light():
        why = original(data, retail)
        return dict(light=source[:5], why=why, original=True, state="NO" if why else "yes")
    ml = sl._ml()
    scenes = ml.bundle_scenes(data)
    ending = lights.ending(source, data)
    label = f"{source[:5]}{ending}"
    out = dict(light=label, why=[])
    for scene in sl.SCENES:
        stored, chunk = lights.get(source, scene, ending), scenes.get(scene)
        if stored is None or chunk is None:
            out["why"].append(f"{scene}: " + ("no stored light" if stored is None else "not in the file"))
            out[scene] = None
            continue
        rec, decoded = ml._scene(data, chunk)
        stored = sl.on_scene(stored, rec, decoded, scene)
        if stored is None:
            out["why"].append(f"{scene}: other shape")
            out[scene] = None
            continue
        now, best = sl.read_colours(rec, decoded)[:, 2::-1], 0.0
        parts = sl.stands(chunk, rec, decoded) if scene == "stadium" else None
        open_day = source[3] != "n" and sl.venues()["venues"][source[:3]].get("roof", "open") == "open"
        grounds = [None]
        if stored[0].get("times") == "colour":
            grounds = list(sl.ground_colours(*ml._scene(retail, ml.bundle_scenes(retail)[scene])))
        for ground in grounds:
            for keep in sl.LADDER:
                rgb, use = sl.scene_colours(rec, decoded, scene, stored, retail, keep, ground)
                if parts is not None:
                    rgb = np.where(use[:, None], sl.settle(rgb, tuple(p & use if p.dtype == bool else p for p in parts),
                                                           source[3], open_day), rgb)
                best = max(best, share(rgb, now, use))
                if best == 1:
                    break
        out[scene] = round(best, 4)
        if best < ENOUGH:
            out["why"].append(f"{scene}: {best:.1%} of its points have this light")
    if source[4] == "d" and lights.turf(source, **({"ending": ending} if ending else {})):
        there = shadow.shadow_chunk(data) is not None
        if lite and source[:5] in sl.left_unshaded() and (retail is None or shadow.shadow_chunk(retail) is None):
            if there:
                out["why"].append("field: a shadow was added, which this file should not have at 64 MB")
                out["field"] = None
            else:
                out["unshaded"] = True
        elif not there:
            out["why"].append("field: no shade")
            out["field"] = None
    out["state"] = "yes" if not out["why"] else "NO" if min(out["stadium"] or 0, out["field"] or 0) < .5 else "OLD"
    return out


def one(job):
    disc, retail, name, source, lite = job
    from mod_editor.core import nfl2k5_stadium_light as sl
    ml = sl._ml()
    if not _OPEN:
        _OPEN["lights"] = sl.Lights()
        for key, path in (("disc", disc), ("retail", retail)):
            archive = ml._outer_image()(path)
            _OPEN[key] = archive.__enter__()
            _OPEN[key + " ids"] = {e.name_id: e for e in _OPEN[key].entries}

    def read(key, file):
        e = _OPEN[key + " ids"].get(ml.name_id(file))
        return None if e is None else _OPEN[key].read(e.virtual_offset, e.size)
    data = read("disc", name)
    if data is None:
        return name, dict(state="NO", light=None, why=["not on this disc"])
    try:
        return name, look(data, name, source, _OPEN["lights"], read("retail", source), lite)
    except Exception as exc:  # noqa: BLE001 - a file that cannot be read is a find, not the end of the list
        return name, dict(state="NO", light=None, why=[f"{type(exc).__name__}: {str(exc)[:120]}"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("disc")
    ap.add_argument("--retail", default=os.environ.get("NFL2K5_RETAIL_XISO"), help="the retail disc")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--lite", action="store_true", help="a 64 MB disc: without Super Bowls LXVI to LXX")
    ap.add_argument("--only", help="stadium codes, comma separated, or 'moments' (a part is not a pass)")
    ap.add_argument("--receipt", help="the build's receipt (JSON): no note about the stadium light may be in it")
    ap.add_argument("--json", help="write every row to this file")
    a = ap.parse_args(argv)
    if not a.retail:
        ap.error("--retail or NFL2K5_RETAIL_XISO is needed")
    from mod_editor.core import nfl2k5_stadium_light as sl
    ml = sl._ml()
    faults = receipt_faults(json.loads(Path(a.receipt).read_text(encoding="utf-8"))) if a.receipt else []
    wanted = {**homes(sl), **super_bowls(a.lite)}
    if a.only:
        wanted = {v: s for v, s in wanted.items() if v in a.only.split(",")}
        if not wanted and a.only != "moments":
            ap.error("--only names no stadium with a stored light")
    jobs = [(a.disc, a.retail, f"{v}{c}.iff", f"{s}{c}.iff", a.lite) for v, s in wanted.items() for c in CODES]
    games = moments()
    if not a.only or a.only == "moments":                                     # each game has one file, in the weather and time of its day
        with ml._outer_image()(a.disc) as archive:
            there = {e.name_id for e in archive.entries}
        jobs += [(a.disc, a.retail, f"{v}{c}.iff", f"{source}{c}.iff", a.lite) for v, (_row, _title, source) in games.items()
                 for c in CODES if ml.name_id(f"{v}{c}.iff") in there]
    with ProcessPoolExecutor(max(1, a.workers)) as pool:
        rows = dict(pool.map(one, jobs, chunksize=3))
    folder = hashlib.sha256(b"".join(f.read_bytes() for f in sorted(sl.DATA_DIR.glob("s*.*")))).hexdigest()[:12]
    print(f"disc {a.disc}\nstored light of {ROOT}: {folder}\n")
    judged = {n: r for n, r in rows.items() if n[:3] not in games}
    for venue, source in wanted.items():
        mine = {c: judged[f"{venue}{c}.iff"] for c in CODES}
        states = collections.Counter(r["state"] for r in mine.values())
        which = sorted({(r["light"] or "none")[:3] + (r["light"] or "")[5:] for r in mine.values()})
        if states == {"yes": 9} and all(r.get("original") for r in mine.values()):
            print(f"{venue}  the original light, 9 of 9 (expected at 64 MB: the original boards)")
            continue
        bare = [c for c, r in mine.items() if r.get("unshaded")]
        print(f"{venue}  light of {', '.join(which)}  " + ("yes, 9 of 9" + (
              f" (expected at 64 MB: no added field shadow in {', '.join(bare)})" if bare else "") if states == {"yes": 9} else
              "NOT PASSED: " + "; ".join(f"{c} {r['state']} ({', '.join(r['why'])})" for c, r in mine.items() if r["state"] != "yes")))
    known = 0
    for v, (_row, title, source) in games.items() if a.only in (None, "moments") else ():
        if not any(n.startswith(v) for n in rows):
            print(f"{v}  Anniversary {title}, copy of {source}: not on this disc")
    for name, r in sorted(rows.items()):
        if name in judged:
            continue
        row, title, source = games[name[:3]]
        text = f"{name[:5]}  Anniversary {title}, copy of {source}: "
        if r["state"] != "yes" and row in KNOWN:
            known += 1
            print(f"{text}KNOWN EXCEPTION, no light ({', '.join(r['why'])})")
        else:
            print(text + ("yes" if r["state"] == "yes" else f"NOT PASSED: {r['state']} ({', '.join(r['why'])})"))
            judged[name] = r
    for venue, why in sl.kept().items():
        print(f"{venue}  not judged: {why}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    bad = [n for n, r in judged.items() if r["state"] != "yes"]
    for fault in faults:
        print(f"RECEIPT: {fault}")
    print(f"\n{'PART ONLY, ' if a.only else ''}{len(judged) - len(bad)} of {len(judged)} files yes, {len(bad)} not, {known} known exceptions"
          + ("" if bad or faults or a.only else ": STADIUM LIGHT PASSED"))
    return 1 if bad or faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
