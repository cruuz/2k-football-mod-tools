#!/usr/bin/env python3
"""Dry build: the real build engine in its real order on a scratch copy of the retail disc, with the picture-only options off.

It shows in minutes whether every executable step of a build still fits behind the ones before it. The address-table
generator and a full build found that out only after one to two hours (12/22: Majestic 13's light tables stopped every full
build at the CPU kicker range). Nothing here is a release disc; the scratch disc is removed when the build is done.

    tools/nfl2k5_dry_build.py RETAIL.xiso.iso SCRATCH_DIR JOB...

JOB: basic, advanced, experimental, table (the address-table generator itself) or the path of a build recipe
(SOFTDRINK-build-recipe.json; its files are read next to it). SCRATCH_DIR needs about 15 GB free.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]
from mod_editor.core import mod_build, nfl2k5_majestic13_rig as rig, nfl2k5_xbe_space as space  # noqa: E402

#: Options that write pictures and models only. Their steps read back their own files and never touch the executable.
PICTURE_OPTIONS = (
    "modern_metlife", "modern_venues_2026", "modern_metlife_model", "modern_sofi", "modern_highmark", "modern_att",
    "modern_levis", "modern_allegiant", "modern_mercedes_benz", "modern_usbank", "modern_lucas_oil", "modern_state_farm",
    "modern_hard_rock", "modern_everbank", "modern_gillette", "modern_lambeau", "modern_arrowhead", "modern_board_kit",
    "modern_surfaces", "espn_marks_2026", "espn_wipes_boards_2026", "modern_fans", "modern_officials", "modern_coaches")


def without_pictures(fields: dict) -> dict:
    """``fields`` with every picture-only option it names back at the plan's own default."""
    base = mod_build.BuildPlan("", "")
    return {name: getattr(base, name) if name in PICTURE_OPTIONS else value for name, value in fields.items()}


def _say(start: float):
    def say(message, *_):
        if not str(message).startswith("Copying disc image"):
            print(f"{time.time() - start:7.1f} {str(message)[:150]}", flush=True)
    return say


def dry_build(retail: Path, scratch: Path, job: str, progress=None) -> dict:
    """Build one plan; returns {steps, executable, space, light_tables, majestic13}. Raises what the build raises."""
    target = Path(scratch) / f"dry-{Path(job).parent.name if job.endswith('.json') else job}.xiso.iso"
    if job.endswith(".json"):
        from mod_editor.core import modpack_sources
        plan = modpack_sources.build_plan(json.loads(Path(job).read_text()), str(retail), str(target))
        fields = {f.name: getattr(plan, f.name) for f in dataclasses.fields(plan)}
        if plan.console_memory == 128:
            fields["majestic13"] = True          # the last owner of all has to be in the run
    else:
        fields = dict(mod_build.PRESETS[f"softdrink_{job}"], source=str(retail), target=str(target))
    plan = mod_build.BuildPlan(**without_pictures(dict(fields, overwrite=True)))
    try:
        receipt = mod_build.build(plan, progress or _say(time.time()))
        payload = mod_build._xbe_bytes(target)
    finally:
        target.unlink(missing_ok=True)
    return {"steps": [step["step"] for step in receipt["steps"]], "executable": payload, "space": space.status(payload),
            "light_tables": rig.status(payload), "majestic13": bool(plan.majestic13), "console_memory": plan.console_memory}


def dry_table(retail: Path, scratch: Path, retail_xbe: bytes, progress=None) -> dict:
    """The address-table generator, complete, over the Experimental preset without its picture-only options. The result is
    not a release table: its recorded preset differs."""
    from unittest import mock
    from mod_editor.core import nfl2k5_cave_manifest as manifest
    preset = without_pictures(mod_build.PRESETS["softdrink_experimental"])
    with mock.patch.dict(mod_build.PRESETS, {"softdrink_experimental": preset}):
        return manifest.build_manifest(retail_xbe, Path(retail), work_dir=Path(scratch), progress=progress or _say(time.time()))


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    retail, scratch = Path(argv[0]), Path(argv[1])
    failed = 0
    for job in argv[2:]:
        start = time.time()
        try:
            if job == "table":
                spans = dry_table(retail, scratch, mod_build._xbe_bytes(retail))["spans"]
                print(f"DRY OK table: {len(spans)} spans, {time.time() - start:.0f} s", flush=True)
            else:
                r = dry_build(retail, scratch, job)
                print(f"DRY OK {job}: {len(r['steps'])} steps, executable {len(r['executable']):,} bytes, space {r['space']}, "
                      f"Majestic 13 {r['majestic13']}, light tables {r['light_tables']}, {time.time() - start:.0f} s", flush=True)
        except Exception as exc:  # noqa: BLE001 - the next job still runs, and the exit code says it
            failed += 1
            print(f"DRY FAILED {job}: {type(exc).__name__}: {exc}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
