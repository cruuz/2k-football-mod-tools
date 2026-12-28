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

import contextlib
import dataclasses
import importlib
import inspect
import json
from pathlib import Path
import sys
import time
from unittest import mock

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


#: Picture steps that ride with the 2026 season and have no option of their own: the modules whose apply_* calls are left out.
#: The build treats each as an optional step that failed: it restores the copy and goes on (build_steps.optional).
PICTURE_MODULES = (
    "nfl2k5_era_kits", "nfl2k5_unc_bowl_uniforms", "nfl2k5_nyg_numbers", "nfl2k5_kit_fixes_2026", "nfl2k5_glyph_fixes_2026",
    "nfl2k5_menu_icon_uf3", "nfl2k5_menu_helmet_w2026", "nfl2k5_menu_chiefs_2026", "nfl2k5_pants_hem_2026",
    "nfl2k5_moment_kits", "nfl2k5_nameplate_fixes_2026", "nfl2k5_relief_2026", "nfl2k5_broadcast_greens")
#: Steps of the same kind that the build would not go on without: replaced by nothing.
PICTURE_STEPS = ("_apply_playoff_field_art", "_apply_menu_helmet_fixes", "_apply_jaguars_logo_2026",
                 "_apply_uniform_fixes_b81s", "_apply_washington_alt_logos", "_apply_uniform_art_2026")


class PictureLeftOut(ValueError):
    """Raised in place of a picture step; build_steps.optional records it in the receipt's ``left_out``."""


@contextlib.contextmanager
def only_code():
    """The build engine without its picture steps, inside this block. Yields the list of modules it left out."""
    used: list[str] = []

    def refuse(name):
        def step(*_args, **_kwargs):
            used.append(name)
            raise PictureLeftOut(f"dry build: {name} writes pictures only")
        return step

    with contextlib.ExitStack() as stack:
        for name in PICTURE_MODULES:
            module = importlib.import_module("mod_editor.core." + name)
            for function, value in list(vars(module).items()):
                if inspect.isfunction(value) and value.__module__ == module.__name__ and function.startswith("apply"):
                    stack.enter_context(mock.patch.object(module, function, refuse(name)))
        color = importlib.import_module("mod_editor.core.nfl2k5_modern_color")      # its executable part, apply, stays
        stack.enter_context(mock.patch.object(color, "apply_to_image", refuse("nfl2k5_modern_color")))
        fields = importlib.import_module("mod_editor.core.nfl2k5_anniversary_pack")   # its Super Bowl walls want the materials
        stack.enter_context(mock.patch.object(fields, "apply_fields_to_image",         # of the rebuilt stadiums left out above
                                              refuse("nfl2k5_anniversary_pack")))
        touch = importlib.import_module("mod_editor.core.nfl2k5_menu_helmet_fixes")
        stack.enter_context(mock.patch.object(touch, "apply_helmet_touchups", refuse("nfl2k5_menu_helmet_fixes")))
        classic = importlib.import_module("mod_editor.core.nfl2k5_classic_teams")   # its kits are pictures, the teams are not
        left_out, kits_status = set(), classic.authored_kits_status

        def leave_kits_out(path, _retail=None):
            left_out.add(str(path))
            return {"status": "left out"}

        def without_kits(path, retail=None):      # the step's last look must not miss what this tool left out
            state = kits_status(path, retail)
            return "applied" if state == "retail" and str(path) in left_out else state

        stack.enter_context(mock.patch.object(classic, "install_authored_kits", leave_kits_out))
        stack.enter_context(mock.patch.object(classic, "authored_kits_status", without_kits))
        scans = importlib.import_module("mod_editor.core.nfl2k5_moment_scans")
        stack.enter_context(mock.patch.object(scans, "apply_to_image", lambda *_a, **_k: {"state": "left out"}))
        stack.enter_context(mock.patch.object(scans, "image_status", lambda *_a, **_k: "applied"))
        for name in PICTURE_STEPS:
            stack.enter_context(mock.patch.object(mod_build, name, lambda *_a, **_k: None))
        yield used


def _unexpected(receipt: dict) -> list[str]:
    """Steps the build left out for another reason than this tool: a real failure the build would only mention in a note."""
    return [f"{row.get('step')}: {row.get('reason') or row.get('error') or row}" for row in receipt.get("left_out", ()) or ()
            if "writes pictures only" not in json.dumps(row, default=str)]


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
        with only_code():
            receipt = mod_build.build(plan, progress or _say(time.time()))
        payload = mod_build._xbe_bytes(target)
    finally:
        target.unlink(missing_ok=True)
    failed = _unexpected(receipt)
    if failed:
        raise RuntimeError("the build left out: " + "; ".join(failed))
    return {"steps": [step["step"] for step in receipt["steps"]], "executable": payload, "space": space.status(payload),
            "light_tables": rig.status(payload), "majestic13": bool(plan.majestic13), "console_memory": plan.console_memory}


def dry_table(retail: Path, scratch: Path, retail_xbe: bytes, progress=None) -> dict:
    """The address-table generator, complete, over the Experimental preset without its picture-only options. The result is
    not a release table: its recorded preset differs."""
    from mod_editor.core import nfl2k5_cave_manifest as manifest
    preset = without_pictures(mod_build.PRESETS["softdrink_experimental"])
    real = mod_build.build

    def checked(plan, *args, **kwargs):
        receipt = real(plan, *args, **kwargs)
        failed = _unexpected(receipt)
        if failed:
            raise RuntimeError("the observed build left out: " + "; ".join(failed))
        return receipt

    with mock.patch.dict(mod_build.PRESETS, {"softdrink_experimental": preset}), only_code(), \
            mock.patch.object(mod_build, "build", checked):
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
