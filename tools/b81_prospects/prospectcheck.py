"""Content check of the prospect head bank: prospectcheck.py BANK --retail DIR [--checker bankcheck.py]

Runs tools/b81_faces/bankcheck.py as it is (structure, and every stored tile against the disc's own heads). That check
allows one lookalike tile per hundred heads; this bank of 4,249 heads has 82, so on its own it answers YES. The 82 are listed
by name in known_tiles.json: man, texture, place, and the disc's head it resembles. None is the head the man was drawn from, and
the same count against the disc's heads mirrored left to right gives 94 (evidence of chance, not proof: faces are nearly
symmetric). Taking the tiles from the disc instead left visible squares on brows and chins, so the faces stay as drawn.

Passes only for the very bank the list was made for (SHA-256 of its index) and only with exactly those 82: one more, one
fewer or another one fails."""
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compare(found, known) -> list[str]:
    """What differs between the tiles found, rows (photo, texture, place, head on the disc), and the listed ones."""
    found, known = {tuple(r) for r in found}, {tuple(r) for r in known}
    text = "man {} {} tile {} like head {}".format
    return (["not listed: " + text(*r) for r in sorted(found - known)]
            + ["listed but not found: " + text(*r) for r in sorted(known - found)])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("bank", type=Path)
    p.add_argument("--retail", type=Path, required=True)
    p.add_argument("--checker", type=Path, default=HERE.parent / "b81_faces" / "bankcheck.py")
    p.add_argument("--known", type=Path, default=HERE / "known_tiles.json")
    a = p.parse_args(argv)
    spec = importlib.util.spec_from_file_location("bankcheck", a.checker)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    known = json.loads(a.known.read_text(encoding="utf-8"))
    if hashlib.sha256((a.bank / "index.json").read_bytes()).hexdigest() != known["bank_index_sha256"]:
        print("FAILED: the list of known tiles was made for another bank")
        return 1
    doc, seen = checker.check(a.bank)
    rows = [(int(x[0]), x[1], int(x[2]), str(x[3])) for x in checker.retail(doc, seen, a.retail) if x[4] > .95 and x[5] < 4]
    wrong = compare(rows, known["tiles"])
    print("\n".join(wrong[:40]))
    print(f"FAILED: {len(wrong)} differences from the list" if wrong else
          f"passed: exactly the {len(rows)} listed lookalike tiles, no other")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
