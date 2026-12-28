#!/usr/bin/env python3
"""Refresh the checksums and file lists of the bundled Super Bowl logos and the art laid out from them.

Swapping in a newly revealed logo is one file: put ``<NUMERALS>.png`` into data/nfl2k5_super_bowl_logos/super_bowl,
write its source into SOURCES.txt, run ``tools/nfl2k5_super_bowl_marks_art.py`` (the host walls), then this tool.

    python3 tools/nfl2k5_super_bowl_logo_set.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REL = "data/nfl2k5_super_bowl_logos"
CATALOG = "packaging/nfl2k5_super_bowl_logo_pngs.json"
#: every other folder that holds art laid out from the logos -> the reviewed picture list it stands in
FOLDERS = {
    "data/nfl2k5_super_bowl_fields": "packaging/nfl2k5_modern_art_pngs.json",
    "data/nfl2k5_champion_props": "packaging/nfl2k5_modern_art_pngs.json",
    "data/nfl2k5_espn25_fields": "packaging/nfl2k5_espn25_field_pngs.json",
    "data/nfl2k5_stadium_shared_art/venues": "packaging/nfl2k5_scorebug_template_pngs.json",
}
CHECKER = "packaging/check_2k5_mod_studio_release.py"
PINNED = ("mod_editor/core/providers.py", "tests/mod_editor/test_provider_integrity.py")
LISTS = ("install-manifest.txt", "packaging/release-allowlist.txt")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _entry(path):
    raw = path.read_bytes()
    with Image.open(path) as im:
        return dict(height=im.height, sha256=sha(raw), size=len(raw), width=im.width)


def outputs():
    """{relative path: text} of every file that lists the logos."""
    folder = ROOT / REL
    names = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.png"))
    sourced = {line.split()[0] for line in (folder / "SOURCES.txt").read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.startswith("#")}
    if set(names) != sourced:
        raise SystemExit(f"SOURCES.txt and the folder differ: {sorted(set(names) ^ sourced)}")
    files = {}
    for name in names:
        files[name] = _entry(folder / name)
    old = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    out = {f"{REL}/manifest.json": json.dumps({**old, "files": files}, indent=2, sort_keys=True) + "\n"}
    catalog = json.loads((ROOT / CATALOG).read_text(encoding="utf-8"))
    catalog["files"] = {f"{REL}/{k}": v for k, v in files.items()}
    out[CATALOG] = json.dumps(catalog, indent=2, sort_keys=True) + "\n"
    lists = {CATALOG: out[CATALOG]}
    shipped = {}
    for top, rel in FOLDERS.items():
        raw = (ROOT / rel).read_text(encoding="utf-8")
        doc = json.loads(raw)
        listed = {k: v for k, v in doc["files"].items() if k.startswith(top + "/")}
        found = {p.relative_to(ROOT).as_posix(): _entry(p) for p in sorted((ROOT / top).rglob("*.png"))}
        # only the event pictures of a shared folder are new here; anything else unlisted is another tool's business
        shipped[top] = {k: v for k, v in found.items() if k in listed or top.endswith(("bowl_fields", "champion_props", "espn25_fields")) or "/field_" in k}
        doc["files"] = dict(sorted({**{k: v for k, v in doc["files"].items() if k not in listed}, **shipped[top]}.items()))
        lists[rel] = out[rel] = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    text = (ROOT / CHECKER).read_text(encoding="utf-8")
    for rel, body in lists.items():
        name = re.search(rf'^(\w+) = "{re.escape(rel)}"', text, re.M)
        text, hits = re.subn(rf'^({name[1]}_SHA256 = )"[0-9a-f]{{64}}"' if name else "(?!)",
                             rf'\g<1>"{sha(body.encode())}"', text, flags=re.M)
        if hits != 1:
            raise SystemExit(f"{CHECKER} does not pin {rel}")
    out[CHECKER] = text
    pins = {f"{REL}/manifest.json": sha(out[f"{REL}/manifest.json"].encode()),
            **{f"{REL}/{k}": v["sha256"] for k, v in files.items()}}
    fields = "data/nfl2k5_espn25_fields"
    known = {f"{fields}/manifest.json": sha((ROOT / fields / "manifest.json").read_bytes()),
             **{k: v["sha256"] for k, v in shipped[fields].items()}}
    for rel in PINNED:
        lines = (ROOT / rel).read_text(encoding="utf-8").split("\n")
        at = [i for i, line in enumerate(lines) if f'"{REL}/' in line]
        indent = re.match(r" *", lines[at[0]]).group()
        text = "\n".join(lines[:at[0]] + [f'{indent}"{k}": "{v}",' for k, v in pins.items()] + lines[at[-1] + 1:])
        out[rel] = re.sub(rf'"({fields}/[^"]+)": "[0-9a-f]{{64}}"',
                          lambda m: f'"{m[1]}": "{known[m[1]]}"' if m[1] in known else m[0], text)
    for rel in LISTS:
        lines = (ROOT / rel).read_text(encoding="utf-8").split("\n")
        for top, block in ((REL, [f"{REL}/SOURCES.txt", *pins]),
                           ("data/nfl2k5_super_bowl_fields", ["data/nfl2k5_super_bowl_fields/manifest.json",
                                                              *shipped["data/nfl2k5_super_bowl_fields"]])):
            at = [i for i, line in enumerate(lines) if line.startswith(top + "/")]
            if set(lines[at[0]:at[-1] + 1]) != set(block):
                lines[at[0]:at[-1] + 1] = sorted(block)
        props = "data/nfl2k5_champion_props"
        for name in (*shipped["data/nfl2k5_stadium_shared_art/venues"], *shipped[props], f"{props}/manifest.json",
                     f"{props}/retail_pins.json", f"{props}/SOURCES.txt"):
            if name not in lines:
                beside = name.rsplit("/", 1)[0] + "/"
                at = [i for i, line in enumerate(lines) if line.startswith(beside)] or [
                    i for i, line in enumerate(lines) if line.startswith((props, "data/nfl2k5_super_bowl_fields/"))]
                lines.insert(at[-1] + 1, name)
        out[rel] = "\n".join(lines)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail when a list differs from the folder")
    args = ap.parse_args()
    changed = [rel for rel, text in outputs().items() if (ROOT / rel).read_text(encoding="utf-8") != text]
    if not args.check:
        for rel, text in outputs().items():
            if rel in changed:
                (ROOT / rel).write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps(dict(changed=changed, checked=args.check)))
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
