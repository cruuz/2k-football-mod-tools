"""b81: the stadium art a SOFTDRINK build reads from outside the program is complete, home by home.

The 2026 venue art lives in a folder of its own (the pack brings it; nothing of it ships with the Studio). The build
paints what the folder holds, so a folder from an older pack, or one that lost files, gave old fields and signs without a
word. ``data/nfl2k5_pack_inputs.json`` lists every file this version was made with, by name and SHA-256.

* A release build (``NFL2K5_BUILD_STRICT=1``) stops when one is missing or different.
* Every other build goes on and says in one sentence which homes are affected.

The official marks pack is checked by its own manifest (``nfl2k5_official_marks``) and refuses an incomplete pack itself.

The banks of player and prospect heads come the same way: too large for the program, listed in
``data/nfl2k5_head_banks.json`` by name, size and SHA-256, one entry per bank. A build only reads a bank whose files are
exactly the listed ones, because its pictures are copied into the game unseen.

    python3 -m mod_editor.core.nfl2k5_pack_inputs check ART_FOLDER
    python3 -m mod_editor.core.nfl2k5_pack_inputs write ART_FOLDER      (new release art only)
    python3 -m mod_editor.core.nfl2k5_pack_inputs check-heads league|prospects BANK_FOLDER
    python3 -m mod_editor.core.nfl2k5_pack_inputs write-heads league|prospects BANK_FOLDER      (new release bank only)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
INDEX_PATH = ROOT / "data" / "nfl2k5_pack_inputs.json"
SCHEMA = "nfl2k5_pack_inputs/v1"
LEAGUE = "_league"
HEADS_PATH = ROOT / "data" / "nfl2k5_head_banks.json"
HEADS_SCHEMA = "nfl2k5_head_banks/v1"
HEAD_BANKS = {"league": "the league's players", "prospects": "the draft prospects"}
#: The 31 home folders (New York has one field for two clubs) and how a sentence names them.
HOMES = {
    "ARI": "Arizona", "ATL": "Atlanta", "BAL": "Baltimore", "BUF": "Buffalo", "CAR": "Carolina", "CHI": "Chicago",
    "CIN": "Cincinnati", "CLE": "Cleveland", "DAL": "Dallas", "DEN": "Denver", "DET": "Detroit", "GB": "Green Bay",
    "HOU": "Houston", "IND": "Indianapolis", "JAX": "Jacksonville", "KC": "Kansas City", "LAC": "the Chargers",
    "LAR": "the Rams", "LV": "Las Vegas", "MIA": "Miami", "MIN": "Minnesota", "NE": "New England", "NO": "New Orleans",
    "NYJ": "New York (Giants and Jets)", "PHI": "Philadelphia", "PIT": "Pittsburgh", "SEA": "Seattle",
    "SF": "San Francisco", "TB": "Tampa Bay", "TEN": "Tennessee", "WAS": "Washington", LEAGUE: "the league's own marks"}


def files_of(folder: Path | str) -> dict[str, str]:
    """{path under the art folder: SHA-256} of every file of the home folders and the league's; loose files beside them
    (previews, notes) are not read by a build and not listed."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"the venue art folder was not found: {root}")
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for name in sorted(HOMES) for path in sorted((root / name).rglob("*")) if path.is_file()}


def load_index(path: Path | None = None) -> dict[str, str]:
    document = json.loads(Path(path or INDEX_PATH).read_text(encoding="utf-8"))
    rows = document.get("venue_art") if isinstance(document, dict) and document.get("schema") == SCHEMA else None
    if not isinstance(rows, dict) or {name.split("/", 1)[0] for name in rows} != set(HOMES):
        raise ValueError("the list of the stadium art files is not the supported one")
    return rows


def compare(folder: Path | str, index: dict[str, str] | None = None) -> dict[str, Any]:
    """{"missing": [...], "different": [...], "homes": [folder codes]}. A file the list does not know is no fault."""
    want, have = load_index() if index is None else index, files_of(folder)
    missing = sorted(name for name in want if name not in have)
    different = sorted(name for name in want if name in have and have[name] != want[name])
    return {"missing": missing, "different": different,
            "homes": sorted({name.split("/", 1)[0] for name in missing + different})}


def sentence(result: dict[str, Any]) -> str:
    """One sentence for the person who builds, or "" when everything is there."""
    if not result["homes"]:
        return ""
    homes = [code for code in result["homes"] if code != LEAGUE]
    names = (", ".join(HOMES[code] for code in result["homes"]) if len(homes) <= 6
             else f"{len(homes)} of the {len(HOMES) - 1} homes")
    return (f"The stadium art folder is incomplete or from another version for {names}, so fields and signs there can "
            "look old; install the current SOFTDRINK 2K28 pack on the Share tab, unless you changed this art yourself.")


def require_complete(folder: Path | str, *, strict: bool) -> str:
    """The sentence for the user, or "". With ``strict`` (release builds) anything missing or different is an error."""
    result = compare(folder)
    if strict and result["homes"]:
        rows = [f"missing {name}" for name in result["missing"]] + [f"different {name}" for name in result["different"]]
        raise ValueError(f"release build: the venue art is not the listed one ({len(rows)} files, homes "
                         f"{', '.join(result['homes'])}): " + "; ".join(rows[:12]) + ("; ..." if len(rows) > 12 else ""))
    return sentence(result)


def head_files(folder: Path | str) -> dict[str, dict[str, Any]]:
    """{name: {"size", "sha256"}} of a bank folder. A bank is one flat folder; anything else in it is an error."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"the folder with the player heads was not found: {root}")
    rows = {}
    for path in sorted(root.iterdir()):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"the folder with the player heads holds something that is not a plain file: {path.name}")
        with path.open("rb") as stream:
            rows[path.name] = {"size": path.stat().st_size, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
    return rows


def load_head_banks(path: Path | None = None) -> dict[str, dict[str, Any]]:
    document = json.loads(Path(path or HEADS_PATH).read_text(encoding="utf-8"))
    banks = document.get("banks") if isinstance(document, dict) and document.get("schema") == HEADS_SCHEMA else None
    if not isinstance(banks, dict) or not set(banks) <= set(HEAD_BANKS):
        raise ValueError("the list of the player head banks is not the supported one")
    return banks


def head_bank_problem(kind: str, folder: Path | str, *, strict: bool, banks: dict | None = None) -> str:
    """Why this bank must not be read, or "". With ``strict`` (release builds) a problem is an error."""
    want = (load_head_banks() if banks is None else banks).get(kind)
    if want is None:
        problem = f"This version of the Studio knows no heads for {HEAD_BANKS[kind]}."
    else:
        have = head_files(folder)
        rows = ([f"missing {name}" for name in sorted(set(want) - set(have))]
                + [f"unknown {name}" for name in sorted(set(have) - set(want))]
                + [f"different {name}" for name in sorted(set(have) & set(want)) if have[name] != want[name]])
        problem = "" if not rows else (
            f"The heads for {HEAD_BANKS[kind]} are not the ones this version of the Studio was made with "
            f"({'; '.join(rows[:6])}{'; ...' if len(rows) > 6 else ''}), so the faces stay as they are on your disc.")
    if problem and strict:
        raise ValueError("release build: " + problem)
    return problem


def _heads_main(command: str, kind: str, folder: str) -> int:
    if command == "check-heads":
        problem = head_bank_problem(kind, folder, strict=False)
        print(problem or "complete")
        return 1 if problem else 0
    banks = load_head_banks() if HEADS_PATH.exists() else {}
    banks[kind] = head_files(folder)
    HEADS_PATH.write_text(json.dumps({"schema": HEADS_SCHEMA, "banks": banks}, indent=1, sort_keys=True) + "\n",
                          encoding="utf-8", newline="\n")
    print(f"{len(banks[kind])} files listed, {sum(row['size'] for row in banks[kind].values())} bytes")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 3 and args[0] in ("check-heads", "write-heads") and args[1] in HEAD_BANKS:
        return _heads_main(*args)
    if len(args) != 2 or args[0] not in ("check", "write"):
        print(__doc__)
        return 2
    if args[0] == "write":
        rows = files_of(args[1])
        if {name.split("/", 1)[0] for name in rows} != set(HOMES):
            print("this folder does not hold every home")
            return 1
        INDEX_PATH.write_text(json.dumps({"schema": SCHEMA, "venue_art": rows}, indent=1) + "\n", encoding="utf-8",
                              newline="\n")
        print(f"{len(rows)} files listed")
        return 0
    result = compare(args[1])
    print(json.dumps({"missing": len(result["missing"]), "different": len(result["different"]), "homes": result["homes"]}))
    print(sentence(result) or "complete")
    return 1 if result["homes"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
