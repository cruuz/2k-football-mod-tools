#!/usr/bin/env python3
"""Put the masks read from photos of this season into the face mask rows of both editions and into the list of men who may
wear a reused shape. Two lists, one row per man, no record numbers: b81_face_masks_by_photo_20261224.json, then the second
reader's b81_face_masks_by_photo_second_20261224.json, whose row wins. Can run again after every new roster: a man is found
by name and birthday, never by his number, whatever club or record he has by then.

    python3 tools/b81/b81_face_masks_by_photo.py ROSTER_128.body ROSTER_64.body [--check] [--without "First Last"]...

A man who is not in the 128 MB roster exactly once stops the run with his name (exit 2, nothing written). So does a man
the 64 MB roster has under another birthday; one it does not have at all is only reported, that edition has fewer men.
--without lets the run go on when a man really left the roster. --check changes nothing and ends with 1 when something
would change."""
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_modern_helmets as helmets  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402

PHOTOS = ROOT / "tools/b81/b81_face_masks_by_photo_20261224.json"
SECOND = ROOT / "tools/b81/b81_face_masks_by_photo_second_20261224.json"
MASKS = ROOT / "tools/b81/b81_face_masks_20261222.json"
PINS = ("tests/mod_editor/test_provider_integrity.py", "packaging/nfl2k5_modern_art_pngs.json", "mod_editor/core/providers.py")
PIN = re.compile(r'("data/nfl2k5_modern_helmets/reused_masks.json": ")[0-9a-f]{64}')


def born(p):
    return (p.record.birth_year, p.record.values["birth_month"], p.record.values["birth_day"])


def man_key(man):
    return (man["first"], man["last"], *man["born"])


def join(first, second):
    """Both lists as one, by name and birthday; the second reader's row wins."""
    for men in (first, second):
        twice = [k for k, n in Counter(map(man_key, men)).items() if n > 1]
        assert not twice, twice
    return list({**{man_key(m): m for m in first}, **{man_key(m): m for m in second}}.values())


def lost(men, players, large=None):
    """Who stops the run: every listed man this edition does not have exactly once. With ``large`` (the 128 MB players) a
    man simply absent from the smaller edition is fine; his name under a birthday the large edition does not know is not."""
    here, known = Counter((p.first, p.last, *born(p)) for p in players), {(p.first, p.last, *born(p)) for p in large or ()}
    out = []
    for man in men:
        count = here[man_key(man)]
        others = [k[2:] for k in here if k[:2] == man_key(man)[:2] and k != man_key(man)]
        if count == 1 or (large is not None and count == 0 and all((*man_key(man)[:2], *b) in known for b in others)):
            continue
        out.append(f'{man["club"]} {man["first"]} {man["last"]}, born {man["born"]}: {count} records' +
                   (f", same name born {others}" if others else ""))
    return out


def set_rows(rows, players, men):
    """The edition's rows with the photo values: (rows, men found, men without a record, changed)."""
    here = {}
    for p in players:
        here.setdefault((p.first, p.last, *born(p)), []).append(p)
    rows = {(r[0], r[1]): list(r) for r in rows}
    missing, changed = [], 0
    for man in men:
        found = here.get((man["first"], man["last"], *man["born"]), [])
        if len(found) != 1:
            missing.append(f'{man["club"]} {man["first"]} {man["last"]}' + (f" ({len(found)} records)" if found else ""))
            continue
        p = found[0]
        row = [p.pool, p.index, p.first, p.last, man["mask"]]
        changed += rows.get((p.pool, p.index)) != row
        rows[p.pool, p.index] = row
    return sorted(rows.values()), missing, changed


def set_wearers(reused, editions, men):
    """The list of reused shapes: the photo men where both editions have them, their old entries gone."""
    names = {man_key(m) for m in men}
    key = lambda pool, index, last: (pool, index, helmets._name_key(last))
    was = {key(*r[:3]): (r[3], kind) for kind in ("typical", "confirmed") for r in reused[kind]}
    want = {}
    for rows, players in editions:
        values = {(r[0], r[1]): r[4] for r in rows if r[4] in reused["slots"]}
        for p in players:
            me, value = key(p.pool, p.index, p.last), values.get((p.pool, p.index))
            photo = (p.first, p.last, *born(p)) in names
            if photo and value is None:
                want.setdefault(me, None)
            elif photo:
                want[me] = [p.pool, p.index, p.last, value, "confirmed"]
            elif value is not None and me in was and was[me][0] == value:
                want[me] = want.get(me) or [p.pool, p.index, p.last, value, was[me][1]]
    out = {}
    for kind in ("confirmed", "typical"):
        keep = [r for r in reused[kind] if key(*r[:3]) not in want]
        out[kind] = sorted(keep + [v[:4] for v in want.values() if v and v[4] == kind])
    return out


def main(argv):
    check = "--check" in argv
    argv = [a for a in argv if a != "--check"]
    bodies, without = [], set()
    while argv:
        a = argv.pop(0)
        if a != "--without":
            bodies.append(a)
        elif argv:
            without.add(argv.pop(0))
    if len(bodies) != 2:
        raise SystemExit(__doc__)
    first, second = (json.loads(path.read_text(encoding="utf-8"))["men"] for path in (PHOTOS, SECOND))
    men = [m for m in join(first, second) if f'{m["first"]} {m["last"]}' not in without]
    print("first list", len(first), "second list", len(second), "joined", len(men), "left out by name", sorted(without))
    data = json.loads(MASKS.read_text(encoding="utf-8"))
    files, editions = {}, []
    rosters = [rr.RosterDocument(Path(path).read_bytes(), scheme="one_pool", reference_year=2026, modern_ir=True).players
               for path in bodies]
    gone = [f"128 MB: {x}" for x in lost(men, rosters[0])] + [f"64 MB: {x}" for x in lost(men, rosters[1], rosters[0])]
    if gone:
        print("STOP, nothing written. Not found by name and birthday:", *gone, sep="\n  ")
        return 2
    for edition, players in zip(("128", "64"), rosters):
        data[edition], missing, changed = set_rows(data[edition], players, men)
        editions.append((data[edition], players))
        print(edition, "photo men", len(men), "changed rows", changed, "not in this edition", len(missing), missing)
    files[MASKS] = '{"new_shapes": %s,\n"128": [\n%s],\n"64": [\n%s]}\n' % (
        json.dumps(data["new_shapes"]), *[",\n".join(json.dumps(r) for r in data[e]) for e in ("128", "64")])
    text = helmets.REUSED_PATH.read_text(encoding="utf-8")
    for kind, rows in set_wearers(json.loads(text), editions, men).items():
        block = f' "{kind}": [' + ",".join("\n  " + json.dumps(r) for r in rows) + "\n ],"
        text, count = re.subn(r' "' + kind + r'": \[.*?\n \],', lambda _m: block, text, count=1, flags=re.S)
        assert count == 1, kind
        print(kind, len(rows), dict(sorted(Counter(r[3] for r in rows).items())))
    files[helmets.REUSED_PATH] = text
    digest = hashlib.sha256(text.encode()).hexdigest()
    for name in PINS:
        source = (ROOT / name).read_text(encoding="utf-8")
        files[ROOT / name], count = PIN.subn(lambda m: m[1] + digest, source)
        assert count == 1, (name, count)
    stale = [path for path, content in files.items() if path.read_text(encoding="utf-8") != content]
    if not check:
        for path in stale:
            path.write_text(files[path], encoding="utf-8", newline="\n")
        helmets.load_reused()
    print("files to change" if check else "files changed", [str(path.relative_to(ROOT)) for path in stale])
    return 1 if check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
