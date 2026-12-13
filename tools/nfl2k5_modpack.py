#!/usr/bin/env python3
"""Share NFL 2K5 disc edits without sharing the disc: ``.2k5patch`` files.

    export   diff a patched copy against the base it was built from and write a
             patch file (byte runs + the creator's source assets + a recipe)
    inspect  show what a patch file contains without touching any disc
    check    dry run: does this disc image carry the expected bytes?
    apply    copy your own disc image and apply the patch to the copy
             (or --in-place to patch an existing copy)
    extract  write the bundled assets, recipe and manifest to a folder
    build-sources  run Make my disc with an extracted editable source recipe
    edit-sim-qb    change only quarterback simulation on a new copy of a built standard disc
    edit-gadget-play  turn only the gadget player on gadget plays on or off on a new copy of a built standard disc
    edit-team-building  add only CPU team building (needs-based CPU drafts and signings) to a new copy of a built
                      standard disc

Every run is verified against the SHA-256 of the bytes it replaces before
anything is written; a wrong base is refused, not patched.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import modpack  # noqa: E402


def cmd_export_files(args):
    from mod_editor.core import modpack_files, modpack_sources
    with tempfile.TemporaryDirectory(prefix="pack-sources-", dir=Path(args.out).parent) as work:
        recipe, assets = ({}, {}) if not args.recipe else modpack_sources.prepare(
            args.recipe, work, stack=ROOT, marks_pack=args.marks_pack, patched_image=args.patched)
        if args.sources_out:
            modpack._require(bool(assets), "--sources-out requires --recipe")
            recipe["sources_bundle"] = modpack_sources.write_bundle(args.sources_out, recipe, assets, overwrite=args.overwrite)
            # Keep the exact frozen recipe available even without the source download.
            assets = {"assets/documents/frozen-recipe.json": Path(args.recipe)}
        receipt = modpack_files.export(args.base, args.patched, args.out, name=args.name, recipe=recipe,
                                       source_assets=assets, overwrite=args.overwrite, progress=_progress(not args.json))
    print(json.dumps(receipt, indent=2))
    return 0


def _progress(enabled: bool):
    last = {"stage": None, "tick": -1}

    def report(stage: str, done: int, total: int) -> None:
        if not enabled:
            return
        if total:
            tick = done * 40 // total
            if stage == last["stage"] and tick == last["tick"]:
                return
            last["stage"], last["tick"] = stage, tick
            bar = "#" * tick + "." * (40 - tick)
            sys.stderr.write(f"\r{stage:<28} [{bar}] {done / total * 100:5.1f}%")
            if done >= total:
                sys.stderr.write("\n")
        elif stage != last["stage"]:
            last["stage"], last["tick"] = stage, -1
            sys.stderr.write(f"{stage}...\n")
        sys.stderr.flush()

    return report


def _human(count: int) -> str:
    value = float(count)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{count} B"
        value /= 1024
    return f"{count} B"


def _print_inspect(info: dict) -> None:
    base = info["base"]
    print(f"{info['name']}  v{info['version'] or '-'}  by {info['author'] or 'unknown'}")
    if info["description"]:
        print(f"  {info['description']}")
    print(f"  created {info['created'] or '?'}  tool {info['tool'].get('name')} {info['tool'].get('version')}")
    print(f"  base: {base['label']}  size {base['size']}  sha256 {base['sha256'] or 'unknown'}"
          + ("  [retail]" if base["is_retail"]
             else "  [retail-equivalent: every changed byte was proved against the retail image]"
             if base.get("is_retail_equivalent")
             else "  [NOT the retail image: the author built on a modified copy]"))
    print(f"  runs: {info['runs']}  changed bytes: {_human(info['bytes'])}  pack file: {_human(info['pack_bytes'])}")
    for region in info["regions"]:
        print(f"    {region['name']}: {region['runs']} run(s), {_human(region['bytes'])}")
    if info["recipe_lines"]:
        print("  recipe:")
        for line in info["recipe_lines"]:
            print(f"    - {line}")
    if info["assets"]:
        print(f"  assets ({len(info['assets'])}, {_human(info['assets_bytes'])}):")
        for asset in info["assets"]:
            role = f"  [{asset['role']}]" if asset.get("role") else ""
            print(f"    {asset['path']}  {_human(asset['size'])}{role}")


def cmd_export(args: argparse.Namespace) -> int:
    operations = []
    if args.recipe:
        document = json.loads(Path(args.recipe).read_text(encoding="utf-8"))
        operations = document.get("operations", document) if isinstance(document, dict) else document
    receipt = modpack.export(
        args.base, args.patched, args.out,
        {"name": args.name, "author": args.author or "", "version": args.version or "",
         "description": args.description or "", "base_label": args.base_label or "",
         "assets": [Path(item) for item in args.asset], "operations": operations, "project": args.project},
        overwrite=args.overwrite, recipe=not args.no_recipe, retail_image=args.retail_image,
        progress=_progress(not args.json),
    )
    if args.json:
        print(json.dumps(receipt, indent=1))
    else:
        print(f"Wrote {receipt['pack']} ({_human(receipt['pack_bytes'])}): {receipt['runs']} run(s), "
              f"{_human(receipt['bytes'])} changed, {len(receipt['assets'])} asset(s), in {receipt['elapsed_seconds']} s")
        base = receipt["base"]
        print("  base: " + ("retail disc image" if base["is_retail"]
                            else f"retail-equivalent ({base['label']})" if base.get("is_retail_equivalent")
                            else f"custom base ({base['label']})"))
        proof = receipt.get("retail_equivalence")
        if proof is not None:
            print(f"  proved against {proof['image']}: {proof['matching']}/{proof['runs']} run(s) match retail"
                  + (f" ({proof['reason']})" if proof["reason"] else ""))
        for line in receipt["recipe_lines"]:
            print(f"  - {line}")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    info = modpack.inspect(args.pack)
    if args.json:
        print(json.dumps(info, indent=1))
    else:
        _print_inspect(info)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    report = modpack.check(args.pack, args.image, hash_image=args.hash, progress=_progress(not args.json))
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        counts = report["counts"]
        print(f"{report['state'].upper()}: {report['explanation']}")
        print(f"  match {counts['match']}  applied {counts['applied']}  mismatch {counts['mismatch']}  out of range {counts['out_of_range']}")
        if report["image_sha256"]:
            print(f"  image sha256 {report['image_sha256']}"
                  + ("  [retail]" if report["image_is_retail"] else "")
                  + ("  [same base as the author]" if report["image_matches_base_sha256"] else ""))
        if report.get("identity"):
            print(f"  this image is: {report['identity']['headline']}")
            print(f"    {report['identity']['detail']}")
        for run in report["runs"]:
            if run["state"] != "match":
                print(f"    run {run['index']} @0x{run['file_offset']:x} ({run['length']} B, {run['region'] or 'no file'}): {run['state']}")
    return 0 if report["state"] == "ready" else 1


def cmd_apply(args: argparse.Namespace) -> int:
    from mod_editor.core import nfl2k5_marks_store
    pack = modpack.load(args.pack)
    if args.in_place:
        receipt = modpack.apply_in_place(args.pack, args.in_place, progress=_progress(not args.json))
    else:
        if not args.source or not args.out:
            print("apply needs --source and --out (or --in-place IMAGE)", file=sys.stderr)
            return 2
        receipt = modpack.apply(args.pack, args.source, args.out, overwrite=args.overwrite,
                                hash_streams=not args.no_hash, progress=_progress(not args.json))
    nfl2k5_marks_store.after_install(pack, receipt)
    if receipt.get("official_marks"):
        print(f"SOFTDRINK logos saved for your builds: {receipt['official_marks']['folder']}",
              file=sys.stderr if args.json else sys.stdout)
    if receipt.get("official_marks_error"):
        print(receipt["official_marks_error"], file=sys.stderr)
    if args.json:
        print(json.dumps(receipt, indent=1))
    elif receipt.get("format") == 3:
        print(f"Installed '{receipt['name']}': {receipt['files_verified']} game files verified in {receipt['elapsed_seconds']} s. "
              f"Open {receipt['target']['path']} in xemu." +
              (" " + receipt["memory_tip"] if receipt["memory_tip"] else ""))
        if receipt["target"].get("matches_author_result") is False:
            # coordinator 12/10: the file-copy packs said nothing here; a plain warning, never an error
            print("  warning: the finished disc is not byte-identical to the pack author's disc (your disc image is laid "
                  "out differently or carries other files); every file the pack writes was checked")
    else:
        target = receipt["target"]
        print(f"Applied '{receipt['name']}': {receipt['runs']} run(s), {_human(receipt['bytes'])} written to {target['path']} "
              f"in {receipt['elapsed_seconds']} s")
        if receipt["mode"] == "copy":
            source = receipt["source"]
            if source["sha256"]:
                print("  your source image: " + ("the retail disc image" if source["is_retail"] else "not the retail disc image")
                      + ("; the same base the author used" if source["matches_base_sha256"] else
                         "; a different base from the author's" if source["matches_base_sha256"] is False else ""))
            if target["matches_author_result"] is not None:
                print("  result: " + ("byte-identical to the author's patched image" if target["matches_author_result"]
                                      else "every run verified, but the whole file differs from the author's image outside the patch "
                                           "(your base is not the author's base)"))
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    from mod_editor.core import modpack_sources
    pack = modpack.load(args.pack)
    if args.sources_file:
        recipe = modpack_sources.extract_bundle(args.sources_file, args.out, pack.manifest.recipe.get("sources_bundle", {}))
        receipt = dict(directory=args.out, assets=pack.manifest.recipe["sources_bundle"].get("asset_count", 0), files=[])
    else:
        receipt = modpack.extract_assets(pack, args.out, overwrite=args.overwrite)
        recipe = pack.manifest.recipe
    if args.customize:
        from mod_editor.core import nfl2k5_marks_store
        saved, error = nfl2k5_marks_store.try_register(pack)
        if saved:
            receipt["official_marks"] = saved
        if error:
            receipt["official_marks_error"] = error
            print(error, file=sys.stderr)
        receipt["customization"] = modpack_sources.materialize(recipe, args.out)
    if args.json:
        print(json.dumps(receipt, indent=1))
    else:
        print(f"Extracted {receipt['assets']} asset(s) plus recipe.json and manifest.json to {receipt['directory']}")
    return 0


def cmd_build_sources(args: argparse.Namespace) -> int:
    """Use the same source-project builder as the Studio Make my disc button."""
    from mod_editor.core import modpack_sources, nfl2k5_build_settings
    from mod_editor.core.errors import ModEditorError
    recipe = json.loads(Path(args.recipe).read_text(encoding="utf-8"))
    modpack._require(isinstance(recipe, dict) and recipe.get("schema") == "softdrink_sources/v1"
                     and all(isinstance(recipe.get(k), str) and recipe[k] for k in ("preset", "project"))
                     and isinstance(recipe.get("overrides"), dict),
                     "Choose the materialized SOFTDRINK-build-recipe.json from Extract sources")
    try:
        plan = modpack_sources.build_plan(recipe, args.source, args.out)
        mode = getattr(args, "sim_qb_injuries", None)
        if mode is not None:
            plan.sim_qb_injuries = mode
            if mode in ("realistic", "custom"):
                plan.sim_realism = plan.k128_memory = True
        rate = getattr(args, "qb_injury_rate", None)
        if rate is not None:
            modpack._require(plan.sim_qb_injuries == "custom", "--qb-injury-rate requires the Custom injury setting")
            plan.sim_qb_injury_rate = rate
        room = getattr(args, "qb_room", None)
        if room is not None:  # b81 qb34: otherwise the recipe's own key, or the quarterback injury setting, decides
            plan.qb_room = room
        cpu_trades = getattr(args, "cpu_trades", None)
        if cpu_trades is not None:  # b81 trades-all (R6): otherwise the recipe's own key, or the quarterback option
            plan.cpu_trades = cpu_trades
        nfl2k5_build_settings.validate_sim_qb_injuries(plan.sim_qb_injuries, plan.sim_qb_injury_rate)
        nfl2k5_build_settings.validate_qb_room(plan.qb_room)
        nfl2k5_build_settings.validate_cpu_trades(plan.cpu_trades)
    except KeyError as exc:
        raise modpack.ModpackError(f"Source recipe requires an unsupported Studio preset: {recipe['preset']}") from exc
    try:
        receipt = modpack_sources.build_project(plan, recipe["project"], _progress(not args.json))
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, receipt, (args.recipe, args.source, args.out))


def _print_build_result(args, receipt, inputs):
    if args.receipt:
        from mod_editor.core import modpack_files
        with modpack_files._transaction(args.receipt, inputs) as part:
            part.write_text(json.dumps(receipt, indent=2, default=str) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt, indent=2, default=str))
    return 0


def cmd_update_v09(args: argparse.Namespace) -> int:
    """Make the same verified copy as selecting these options on the Build page."""
    from mod_editor.core import mod_build
    if args.qb_injury_rate is not None and args.sim_qb_injuries != "custom":
        raise ValueError("--qb-injury-rate requires Custom mode.")
    rate = mod_build.BuildPlan.sim_qb_injury_rate if args.qb_injury_rate is None else args.qb_injury_rate
    plan = mod_build.v09_disc_update(args.source, args.out, save_list_type_guard=args.save_list_guard,
                                     modern_injured_reserve=args.modern_ir, backfield_cards=args.backfield_cards,
                                     gadget_play=args.gadget_play, team_building=getattr(args, "team_building", False),
                                     sim_qb_injuries=args.sim_qb_injuries, custom_rate=rate,
                                     qb_room=getattr(args, "qb_room", None),
                                     cpu_trades=getattr(args, "cpu_trades", None), overwrite=args.overwrite)
    receipt = mod_build.build(plan, _progress(not args.json), require_change=True)
    print(json.dumps(receipt, indent=2, default=str))
    return 0


def cmd_edit_gadget_play(args):
    """Beta 81 Q62: the gadget player on gadget plays alone, on a new copy of a built 128 MB standard disc."""
    from mod_editor.core import mod_build
    from mod_editor.core.errors import ModEditorError
    plan = mod_build.gadget_disc_edit(args.source, args.out, enabled=args.mode == "on")
    try:
        result = mod_build.build(plan, _progress(not args.json), require_change=True)
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, result, (args.source, args.out))


def cmd_edit_cpu_decisions(args):
    """Beta 81 fake kicks: CPU decisions (Modern 2) alone, on a new copy of a built 128 MB standard disc."""
    from mod_editor.core import mod_build
    from mod_editor.core.errors import ModEditorError
    plan = mod_build.cpu_decisions_disc_edit(args.source, args.out)
    try:
        result = mod_build.build(plan, _progress(not args.json), require_change=True)
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, result, (args.source, args.out))


def cmd_edit_team_building(args):
    """b81 team building: CPU team building alone, on a new copy of a built 128 MB standard disc."""
    from mod_editor.core import mod_build
    from mod_editor.core.errors import ModEditorError
    plan = mod_build.team_building_disc_edit(args.source, args.out)
    try:
        result = mod_build.build(plan, _progress(not args.json), require_change=True)
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, result, (args.source, args.out))


def cmd_edit_helmet_sides(args):
    """b81 helmet-sides: the Chargers' helmet side numbers alone, on a new copy of a built 128 MB standard disc."""
    from mod_editor.core import mod_build
    from mod_editor.core.errors import ModEditorError
    plan = mod_build.helmet_sides_disc_edit(args.source, args.out)
    try:
        result = mod_build.build(plan, _progress(not args.json), require_change=True)
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, result, (args.source, args.out))


def cmd_edit_modern_numbers(args):
    """b81 modern numbers: modern jersey numbers (or Retail) alone, on a new copy of a built disc."""
    from mod_editor.core import mod_build
    from mod_editor.core.errors import ModEditorError
    plan = mod_build.modern_numbers_disc_edit(args.source, args.out, mode=args.mode)
    try:
        result = mod_build.build(plan, _progress(not args.json), require_change=True)
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, result, (args.source, args.out))


def cmd_edit_sim_qb(args):
    from mod_editor.core import mod_build
    from mod_editor.core.errors import ModEditorError
    rate = args.qb_injury_rate
    if rate is not None and args.mode != "custom":
        raise ValueError("--qb-injury-rate requires Custom mode.")
    plan = mod_build.sim_qb_disc_edit(args.source, args.out, args.mode,
                                      custom_rate=mod_build.BuildPlan.sim_qb_injury_rate if rate is None else rate,
                                      qb_room=getattr(args, "qb_room", None),
                                      cpu_trades=getattr(args, "cpu_trades", None))
    try:
        result = mod_build.build(plan, _progress(not args.json), require_change=True)
    except ModEditorError as exc:
        raise modpack.ModpackError(str(exc)) from exc
    return _print_build_result(args, result, (args.source, args.out))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    files = sub.add_parser("export-files", help="make a layout-independent finished-disc pack, without rebuilding")
    files.add_argument("--base", required=True, help="clean USA Xbox retail image")
    files.add_argument("--patched", required=True, help="finished SOFTDRINK image")
    files.add_argument("--out", required=True)
    files.add_argument("--name", default="SOFTDRINK 2K28")
    files.add_argument("--recipe", help="frozen ultimate recipe; embeds the league project, roster and all referenced sources")
    files.add_argument("--sources-out", help="optional separate .2k5sources ZIP, pinned by the main pack")
    files.add_argument("--marks-pack", help="official marks source folder for recipes frozen before the external marks boundary")
    files.add_argument("--overwrite", action="store_true")
    files.add_argument("--json", action="store_true")
    files.set_defaults(run=cmd_export_files)

    export = sub.add_parser("export", help="write a .2k5patch from base + patched images")
    export.add_argument("--base", required=True, help="the disc image the patched copy was built from")
    export.add_argument("--patched", required=True, help="the patched copy")
    export.add_argument("--out", required=True, help="output .2k5patch")
    export.add_argument("--name", required=True)
    export.add_argument("--author")
    export.add_argument("--version")
    export.add_argument("--description")
    export.add_argument("--base-label", help="how to describe the base when it is not the retail image")
    export.add_argument("--retail-image", metavar="IMAGE",
                        help="a retail disc image every run is proved against; when all of them hold the "
                             "retail bytes the pack records a retail-equivalent base instead of a custom one")
    export.add_argument("--asset", action="append", default=[], metavar="FILE",
                        help="bundle a source file (PNG, WAV, JSON...) under assets/; repeatable")
    export.add_argument("--recipe", metavar="JSON", help="a JSON list of recipe operations ({'op': ..., parameters}) to record")
    export.add_argument("--project", metavar="PROJECT.2k5mod", help="embed a studio project archive as the pack's sources")
    export.add_argument("--no-recipe", action="store_true", help="skip recognising studio edits")
    export.add_argument("--overwrite", action="store_true")
    export.add_argument("--json", action="store_true")
    export.set_defaults(run=cmd_export)

    inspect = sub.add_parser("inspect", help="describe a .2k5patch")
    inspect.add_argument("pack")
    inspect.add_argument("--json", action="store_true")
    inspect.set_defaults(run=cmd_inspect)

    check = sub.add_parser("check", help="dry run against a disc image")
    check.add_argument("pack")
    check.add_argument("--image", required=True)
    check.add_argument("--hash", action="store_true", help="also hash the whole image (slow) to say whether it is retail")
    check.add_argument("--json", action="store_true")
    check.set_defaults(run=cmd_check)

    apply = sub.add_parser("apply", help="apply a .2k5patch to a copy of your own disc image")
    apply.add_argument("pack")
    apply.add_argument("--source", help="your own disc image (never modified)")
    apply.add_argument("--out", help="the patched copy to create")
    apply.add_argument("--in-place", metavar="IMAGE", help="patch this existing copy in place instead")
    apply.add_argument("--overwrite", action="store_true")
    apply.add_argument("--no-hash", action="store_true", help="skip the whole-file digests (faster; runs are still verified)")
    apply.add_argument("--json", action="store_true")
    apply.set_defaults(run=cmd_apply)

    extract = sub.add_parser("extract", help="write the bundled assets, recipe and manifest to a folder")
    extract.add_argument("pack")
    extract.add_argument("--out", required=True)
    extract.add_argument("--overwrite", action="store_true")
    extract.add_argument("--json", action="store_true")
    extract.add_argument("--customize", action="store_true", help="resolve portable sources into editable Studio recipe/project JSON")
    extract.add_argument("--sources-file", help="matching optional .2k5sources companion")
    extract.set_defaults(run=cmd_extract)

    build = sub.add_parser("build-sources", help="run Studio Make my disc on an extracted source recipe")
    build.add_argument("--recipe", required=True, help="materialized SOFTDRINK-build-recipe.json")
    build.add_argument("--source", required=True, help="your unmodified retail image")
    build.add_argument("--out", required=True, help="new output image")
    build.add_argument("--receipt", help="new JSON receipt file")
    build.add_argument("--sim-qb-injuries", choices=("retail", "realistic", "custom"),
                       help="override the source recipe's simulated quarterback injury setting")
    build.add_argument("--qb-injury-rate", type=float, metavar="PERCENT",
                       help="Custom base chance per eligible play, from 0.000 to 100.000 percent")
    build.add_argument("--qb-room", choices=("retail", "realistic"), help="set the quarterback room rules explicitly (default: they follow the quarterback injury setting)")
    build.add_argument("--cpu-trades", choices=("retail", "realistic"),
                       help="set computer trades at every position explicitly (default: they follow the quarterback option)")
    build.add_argument("--json", action="store_true")
    build.set_defaults(run=cmd_build_sources)

    upgrade = sub.add_parser("update-v09", help="update selected features on a copy of the released v0.9 standard disc")
    upgrade.add_argument("--source", required=True, help="original SOFTDRINK 2K28 v0.9 standard image")
    upgrade.add_argument("--out", required=True, help="updated disc copy")
    upgrade.add_argument("--save-list-guard", action="store_true", help="repair title-screen freezes when the game lists a malformed save")
    upgrade.add_argument("--modern-ir", action="store_true", help="upgrade the existing modern franchise injured reserve")
    upgrade.add_argument("--backfield-cards", action="store_true", help="add starting backfield cards")
    upgrade.add_argument("--gadget-play", action="store_true",
                         help="add the gadget player on gadget plays (the SPECIAL GAD row; experimental)")
    upgrade.add_argument("--team-building", action="store_true",
                         help="add CPU team building: CPU clubs draft and sign to their weakest starters (experimental)")
    upgrade.add_argument("--sim-qb-injuries", choices=("retail", "realistic", "custom"),
                         help="set the simulated quarterback injury option on the same copy")
    upgrade.add_argument("--qb-injury-rate", type=float, metavar="PERCENT", help="Custom base injury chance per eligible play")
    upgrade.add_argument("--qb-room", choices=("retail", "realistic"), help="set the quarterback room rules explicitly (default: they follow the quarterback injury setting)")
    upgrade.add_argument("--cpu-trades", choices=("retail", "realistic"),
                         help="set computer trades at every position explicitly (default: they follow the quarterback option)")
    upgrade.add_argument("--overwrite", action="store_true")
    upgrade.add_argument("--json", action="store_true", help="omit progress and print only the resulting receipt")
    upgrade.set_defaults(run=cmd_update_v09)
    edit = sub.add_parser("edit-sim-qb", help="change only quarterback simulation on a copy of a built 128 MB disc")
    edit.add_argument("--source", required=True, help="built 128 MB disc with Simulated season realism")
    edit.add_argument("--out", required=True, help="new output disc")
    edit.add_argument("--mode", required=True, choices=("retail", "realistic", "custom"))
    edit.add_argument("--qb-injury-rate", type=float, metavar="PERCENT", help="base chance in Custom mode")
    edit.add_argument("--qb-room", choices=("retail", "realistic"), help="set the quarterback room rules explicitly (default: they follow the quarterback injury setting)")
    edit.add_argument("--cpu-trades", choices=("retail", "realistic"),
                      help="set computer trades at every position explicitly (default: they follow the quarterback option)")
    edit.add_argument("--receipt", help="new JSON receipt file")
    edit.add_argument("--json", action="store_true")
    edit.set_defaults(run=cmd_edit_sim_qb)
    gadget = sub.add_parser("edit-gadget-play", help="turn only the gadget player on gadget plays on or off, on a copy of a "
                                                     "built 128 MB standard disc")
    gadget.add_argument("--source", required=True, help="built 128 MB standard disc with the SPECIAL rows")
    gadget.add_argument("--out", required=True, help="new output disc")
    gadget.add_argument("--mode", required=True, choices=("on", "off"))
    gadget.add_argument("--receipt", help="new JSON receipt file")
    gadget.add_argument("--json", action="store_true")
    gadget.set_defaults(run=cmd_edit_gadget_play)
    decisions = sub.add_parser("edit-cpu-decisions", help="update only CPU decisions (Modern 2: fourth downs, fake kicks, "
                                                          "two-point tries) on a copy of a built 128 MB standard disc")
    decisions.add_argument("--source", required=True, help="built 128 MB standard disc with CPU decisions at Modern 2")
    decisions.add_argument("--out", required=True, help="new output disc")
    decisions.add_argument("--receipt", help="new JSON receipt file")
    decisions.add_argument("--json", action="store_true")
    decisions.set_defaults(run=cmd_edit_cpu_decisions)
    building = sub.add_parser("edit-team-building", help="add only CPU team building (needs-based CPU drafts and "
                                                          "signings) to a copy of a built 128 MB standard disc")
    building.add_argument("--source", required=True, help="built 128 MB standard disc with the draft AI and the economy")
    building.add_argument("--out", required=True, help="new output disc")
    building.add_argument("--receipt", help="new JSON receipt file")
    building.add_argument("--json", action="store_true")
    building.set_defaults(run=cmd_edit_team_building)
    sides = sub.add_parser("edit-helmet-sides", help="add only the helmet side numbers (Chargers) to a copy of a built "
                                                     "128 MB standard disc with Hair styles")
    sides.add_argument("--source", required=True, help="built 128 MB standard disc with Hair styles")
    sides.add_argument("--out", required=True, help="new output disc")
    sides.add_argument("--receipt", help="new JSON receipt file")
    sides.add_argument("--json", action="store_true")
    sides.set_defaults(run=cmd_edit_helmet_sides)
    numbers = sub.add_parser("edit-modern-numbers", help="set only modern jersey numbers (players who join a club get "
                                                         "today's numbers) on a copy of a built disc")
    numbers.add_argument("--source", required=True, help="built disc (v0.9, beta 80 or beta 81)")
    numbers.add_argument("--out", required=True, help="new output disc")
    numbers.add_argument("--mode", choices=("modern", "retail"), default="modern")
    numbers.add_argument("--receipt", help="new JSON receipt file")
    numbers.add_argument("--json", action="store_true")
    numbers.set_defaults(run=cmd_edit_modern_numbers)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
