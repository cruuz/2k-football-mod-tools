#!/usr/bin/env python3
"""cw1 (b81): re-pin the coaches after ``cw1_coach_wardrobe`` wrote their clothes, build and face.

The fields the wardrobe chose per club (``disc_tints``: trousers and hands recoloured by palette; ``donor``: the retail
archive his model comes from, for a cap or glasses the club's own 2004 model lacks; ``hide_glasses``) come from
``--fields``, the JSON the wardrobe tool writes. A club that is not in it keeps the fields its row already has. Every
re-pinned row carries its previous applied digest in ``superseded_sha256``, so a disc built with the earlier look is
recognised and rebuilt from the user's retail image.

``--clothes`` first writes what the game draws on the sideline (``sideline_dry``, ``sideline_rain``, the club's shared
clothes texture) from the head coach's own shirt, cap and jacket, smoothed only as far as the retail span needs.

  python3 tools/b77/cw1_record_pins.py --retail RETAIL.iso --fields tints.json [--teams SF,PIT] [--clothes] [--write]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tools" / "b77")]
from mod_editor.core import nfl2k5_modern_coaches as mc  # noqa: E402

FIELDS = ("disc_tints", "donor", "hide_glasses", "glasses")


def clothes(retail, rows, teams):
    """The head coach's own shirt and cap (dry) and jacket (rain) into the club's shared clothes texture."""
    import cw1_coach_wardrobe as cw
    planes = json.loads(cw.PLANES.read_text(encoding="utf-8"))
    with mc._outer_image()(retail) as archive:
        entries = {e.name_id: e for e in archive.entries}
        for team in teams:
            printed = cw.distant(team, retail, rows[team].get("donor") or rows[team]["archive"])
            for design, art in cw.sideline(team, retail, rows[team].get("donor") or rows[team]["archive"]).items():
                spans, under = {}, printed if design == "sideline_dry" and team in planes else None
                for pkg in rows[team]["sideline"]:
                    if pkg["design"] == design:
                        _at, span = mc._package_span(archive, entries, pkg["package"], pkg["chunk_index"])
                        spans[mc.sha(span)] = span
                for colours, soft, block in cw.SMOOTHER:
                    image = cw.smooth(art, soft, block)
                    if under:
                        image = cw.breast_print(team, *under, image, plane=planes[team])
                    try:
                        if all(mc.compile_sideline(v, image, colours)[1]["fit"]["encoder"] == "greedy" for v in spans.values()):
                            break
                    except mc.ModernCoachesError:
                        continue
                else:
                    raise SystemExit(f"{team} {design}: does not fit")
                Image.fromarray(image).save(mc.art_path(team, design))
                print(team, design, "colours", colours, "smoothed", soft, block, "mean change",
                      round(float(np.abs(image[..., :3] - art).mean()), 2), flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--retail", required=True)
    p.add_argument("--fields", required=True)
    p.add_argument("--teams", help="comma-separated clubs; every club without it")
    p.add_argument("--clothes", action="store_true")
    p.add_argument("--write", action="store_true")
    a = p.parse_args(argv)
    fields = json.loads(Path(a.fields).read_text(encoding="utf-8"))
    doc = json.loads(mc.PINS_PATH.read_text(encoding="utf-8"))
    rows = {r["team"]: r for r in doc["teams"]}
    teams = [t for t in (a.teams or ",".join(rows)).split(",") if t]
    if a.clothes:
        clothes(a.retail, rows, teams)
    spec, superseded = {}, {}
    for team in teams:
        row = rows[team]
        new = fields.get(team, {k: row[k] for k in FIELDS if k in row})
        spec[team] = dict(team_code=row["team_code"], body_code=row["body_code"], head_recipe=row.get("head_recipe"),
                          hide_glasses=new.get("hide_glasses", row["hide_glasses"]),
                          disc_tints=new.get("disc_tints"), donor=new.get("donor"), glasses=new.get("glasses"))
        superseded[row["archive"]] = [row["applied_sha256"]] + list(row.get("superseded_sha256", ()))
        for pkg in row["sideline"]:
            superseded[pkg["package"]] = [pkg["applied_sha256"]] + list(pkg.get("superseded_sha256", ()))
    check = mc._check_pins
    mc._check_pins = lambda document: document           # a partial document; the whole one is checked below
    try:
        fresh = mc.record_pins(a.retail, spec, [], superseded)
    finally:
        mc._check_pins = check
    for new in fresh["teams"]:
        old = rows[new["team"]]
        if "superseded_body_codes" in old:              # record_pins does not write it (cm2)
            new["superseded_body_codes"] = old["superseded_body_codes"]
        print(new["team"], new["archive"], new.get("donor", ""), "palette", new["palette_max"], "applied",
              new["applied_sha256"][:12], "superseded", len(new["superseded_sha256"]), flush=True)
        rows[new["team"]] = new
    doc["teams"] = [rows[r["team"]] for r in doc["teams"]]
    mc._check_pins(doc)
    if a.write:
        mc.PINS_PATH.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
