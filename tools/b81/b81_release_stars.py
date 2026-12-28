"""Star list of a release recipe, worked out on the very roster the recipe builds.

    python3 tools/b81/b81_release_stars.py SOURCES_FOLDER [SOURCES_FOLDER ...] [--write] [--gates] [--names]
    python3 tools/b81/b81_release_stars.py --disc FINISHED_DISC [--disc ...]

A recipe names its star players by record number (``player_tags``). The numbers fit one roster only: after a roster
update some of them stand for other men, and new starters have none. So the list is never typed or carried over. This
tool replays the recipe's own ``roster_edits`` on the original roster and applies the approved rule: the best third of
the starters at each position by the game's own overall (tools/ratings_v2/rank.py, 250 players), and everyone the game
rates 90 or better, linemen by the lineman rating of the release.

--disc reads the roster of a finished disc and compares the stars marked on it with the rule on that very roster.

It needs the user's own original disc: NFL2K5_RETAIL_XISO (the image) and NFL2K5_RETAIL_EXTRACTION (its files).

Without --write it only checks and ends with 1 when a list does not fit. --write puts the right list into the three
recipe documents of each folder, --gates puts the 128 MB folder's list into data/nfl2k5_release_gates.json.
tests/mod_editor/test_b81_release_stars.py runs the same check, so a new roster with an old list cannot pass.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tools" / "ratings_v2")]
DOCUMENTS = ("recipe.json", "SOFTDRINK-build-recipe.json", "assets/documents/frozen-recipe.json")
GATES = ROOT / "data" / "nfl2k5_release_gates.json"


def retail_folder() -> Path:
    """The user's own extracted original disc."""
    root = Path(os.environ.get("NFL2K5_RETAIL_EXTRACTION", ROOT / "extracted"))
    return root if (root / "default.xbe").is_file() else root / "ESPN NFL 2K5 (USA)"


def star_rows(document) -> list[dict]:
    """Every active club player with rank, the overall the game shows, and star, best first."""
    from mod_editor.core.nfl2k5_my_career_prospects import native_overall
    from mod_editor.core.nfl2k5_player_tags import STAR_MIN_OVERALL
    import common
    common.CFG["retail"] = str(retail_folder())
    from rank import rank
    players = [(p.pool, p.index, p.record.get("position"), p.record.encode(), f"{p.first} {p.last}")
               for p in document.players
               if p.pool == "primary" and p.record.get("player_type") & 4 and any(0 <= t < 32 for t in p.teams)]
    record = {p.index: p.record for p in document.players if p.pool == "primary"}
    rows = rank(players)[0]
    for row in rows:
        row["shown"] = native_overall(record[row["index"]], lineman=row["pos"] in ("C", "G", "T"))
        row["star"] = row["star"] or row["shown"] >= STAR_MIN_OVERALL
    return rows


def disc_misses(disc: Path) -> tuple[int, list[str], list[str]]:
    from mod_editor.core import nfl2k5_roster_records as rr
    return misses(rr.load_image(disc))


def misses(document) -> tuple[int, list[str], list[str]]:
    """(stars by the rule, men without the star they should have, men with one they should not have) in a finished roster."""
    rows = star_rows(document)
    marked = {p.index for p in document.players if p.pool == "primary" and p.record.get("star_tag")}
    name = {r["index"]: f"{r['label']} {r['pos']} {r['shown']}" for r in rows}
    rule = {r["index"] for r in rows if r["star"]}
    return len(rule), [name[i] for i in sorted(rule - marked)], [name[i] for i in sorted(marked & set(name) - rule)]


def roster_of(folder: Path):
    """The main roster a sources folder builds, by the build's own steps (tools/franchise_economy/release_contracts.py)."""
    from mod_editor.core import nfl2k5_roster_records as rr
    from tools.franchise_economy import release_contracts
    overrides = json.loads((folder / "recipe.json").read_text(encoding="utf-8"))["overrides"]
    edits = str(overrides["roster_edits"])
    path = folder / edits.removeprefix("@pack/") if edits.startswith("@pack/") else Path(edits)
    document = json.loads(path.read_text(encoding="utf-8"))
    ratings = document.pop("final_ratings", None)
    body = release_contracts.written_body(document, overrides.get("console_memory", 128))
    if ratings:
        body = rr.apply_final_ratings(body, ratings, "one_pool", True)
    return rr.RosterDocument(bytes(body), scheme="one_pool", reference_year=2026, modern_ir=True), path.name


def stars_of(folder: Path) -> tuple[list[str], list[dict], str]:
    document, name = roster_of(folder)
    rows = star_rows(document)
    return [str(i) for i in sorted(r["index"] for r in rows if r["star"])], rows, name


def saved(path: Path) -> list[str]:
    return [str(t) for t in json.loads(path.read_text(encoding="utf-8"))["overrides"].get("player_tags", [])]


def gate_lists() -> dict[str, list[str]]:
    gates = json.loads(GATES.read_text(encoding="utf-8"))["gates"]
    return {g["id"]: [str(t) for t in g["overrides"]["player_tags"]] for g in gates if g.get("overrides", {}).get("player_tags")}


def put(path: Path, tags: list[str], find) -> None:
    raw = path.read_text(encoding="utf-8")
    document = json.loads(raw)
    layout = next((o for o in (dict(indent=n, ensure_ascii=a, sort_keys=s) for n in (2, 1, 4, None) for a in (False, True)
                               for s in (False, True)) if json.dumps(document, **o) == raw.rstrip("\n")), None)
    if layout is None:
        raise SystemExit(f"{path}: unknown layout of the file; nothing written")
    for overrides in find(document):
        overrides["player_tags"] = tags
    path.write_text(json.dumps(document, **layout) + raw[len(raw.rstrip("\n")):], encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="*", type=Path)
    ap.add_argument("--disc", action="append", type=Path, default=[])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--gates", action="store_true")
    ap.add_argument("--names", action="store_true")
    args = ap.parse_args()
    wrong = 0
    if not args.folders and not args.disc:
        ap.error("name a sources folder or --disc")
    for disc in args.disc:
        count, missing, extra = disc_misses(disc)
        print(f"{disc.name}: {count} stars by the rule, {len(missing)} missing on the disc, {len(extra)} that do not belong")
        for title, names in (("missing", missing), ("does not belong", extra)):
            if names:
                print(f"  {title}: {', '.join(names)}")
        wrong |= bool(missing or extra)
    for folder in args.folders:
        tags, rows, roster = stars_of(folder)
        label = {str(r["index"]): f"{r['label']} {r['pos']} {r['shown']}" for r in rows}
        for name in DOCUMENTS:
            have = saved(folder / name)
            out, new = [t for t in have if t not in tags], [t for t in tags if t not in have]
            print(f"{folder.name}/{name}: {roster}, {len(tags)} stars, {len(out)} to take off, {len(new)} to add")
            if args.names and name == DOCUMENTS[0]:
                print("  off:", ", ".join(label.get(t, f"#{t} (no club)") for t in out), "\n  new:", ", ".join(label[t] for t in new))
            if have != tags and args.write:
                put(folder / name, tags, lambda d: [d["overrides"]])
            elif have != tags:
                wrong = 1
        if args.gates and json.loads((folder / "recipe.json").read_text(encoding="utf-8"))["overrides"].get("console_memory", 128) == 128:
            put(GATES, tags, lambda d: [g["overrides"] for g in d["gates"] if g.get("overrides", {}).get("player_tags")])
            print(f"{GATES.name}: written; its checksum in providers.py and test_provider_integrity.py has to follow")
    return wrong


if __name__ == "__main__":
    raise SystemExit(main())
