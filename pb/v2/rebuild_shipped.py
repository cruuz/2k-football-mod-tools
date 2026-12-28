#!/usr/bin/env python3
"""The command that makes the shipped offense books: the books before beta 81 plus the repairs of beta 81, in this order.

``generator.py`` drew the books once.  Since then they are repaired in place and not drawn again: a new drawing chooses other plays
wherever a rule changed, and what was measured in the games would no longer be what ships.  So the shipped books do not equal the
output of today's generator, and ``generator.py --write`` would replace them with other books.

``books_before_b81.json.xz`` holds the starting point: the 32 books as they stood before the first repair (the beta 80 books plus the
note on motion and ``offset_toss_flip``) with their catalogs and the two manifests.  ``STEPS`` are the repair commands; each one
runs as written here, in a folder of its own.  Nothing in the working tree is changed.

    python3 pb/v2/rebuild_shipped.py --check        # 0 when the result is data/playbooks byte for byte, all 32 books
    python3 pb/v2/rebuild_shipped.py --out DIR      # also write the rebuilt books there

A new repair of the shipped books goes to the end of ``STEPS``.
"""
from __future__ import annotations

import argparse
import json
import lzma
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BEFORE = ROOT / "pb/v2/books_before_b81.json.xz"
STEPS = (
    ("gun_run_side.py",),
    ("split_zone_side.py",),
    ("outside_runs.py", "--repair", "pin-pull"),
    ("outside_runs.py", "--repair", "off-tackle"),
    ("outside_runs.py", "--repair", "sweep"),
    ("outside_runs.py", "--repair", "stretch"),
    ("outside_runs.py", "--repair", "lead-stretch"),
    ("run_order.py",),
    ("twin_plays.py",),
    ("hurry_b778.py", "--rule", "no_huddle"),     # picks that pointed at a play the new order had moved
    ("handoff_point.py",),
    ("run_swap.py",),
    ("handoff_point.py",),                        # the meeting points of the runs that came in
    ("gun_counters.py",),                         # no long counter out of the shotgun or pistol
    ("audible_plays.py",),                        # no screen, quarterback run or trick play as an audible; No Huddle picks with it
)


def rebuild(progress=lambda _line: None) -> dict[str, bytes]:
    """{file name: bytes} of the 32 offense books, made from ``BEFORE`` by ``STEPS``."""
    with tempfile.TemporaryDirectory(prefix="books-") as tmp:
        tree = Path(tmp)
        # the repairs work on the tree their own file lies in; mod_editor and tools come from this one
        shutil.copytree(ROOT / "pb/v2", tree / "pb/v2",
                        ignore=shutil.ignore_patterns("__pycache__", "catalogs", "defense", "receipts", "manifest.json", BEFORE.name))
        for name, text in json.loads(lzma.decompress(BEFORE.read_bytes())).items():
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(ROOT), str(ROOT / "tools"))), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONUTF8="1")
        for script, *options in STEPS:
            run = subprocess.run([sys.executable, str(tree / "pb/v2" / script), *options, "--apply"], cwd=tree, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
            if run.returncode:
                raise RuntimeError(f"{script} {' '.join(options)} ended with {run.returncode}:\n{run.stdout[-2000:]}")
            progress(f"{script} {' '.join(options)}: {(run.stdout.strip().splitlines() or [''])[-1]}")
        return {p.name: p.read_bytes() for p in sorted((tree / "data/playbooks").glob("softdrink_*_modern.2k5book"))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 unless every book equals the shipped one")
    ap.add_argument("--out", type=Path, help="write the rebuilt books to this folder")
    a = ap.parse_args(argv)
    books = rebuild(print)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        for name, raw in books.items():
            (a.out / name).write_bytes(raw)
    shipped = {p.name: p.read_bytes() for p in (ROOT / "data/playbooks").glob("softdrink_*_modern.2k5book")}
    other = sorted(n for n in books.keys() | shipped.keys() if books.get(n) != shipped.get(n))
    print(f"{len(shipped) - len(other)} of {len(shipped)} shipped books rebuilt byte for byte", *other)
    return 1 if a.check and other else 0


if __name__ == "__main__":
    raise SystemExit(main())
