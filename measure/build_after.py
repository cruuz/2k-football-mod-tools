#!/usr/bin/env python3
"""b81 stream-gameplay lane: the after disc.

No Studio in-place step installs the played-game owners (edit-sim-qb, edit-gadget-play, edit-cpu-decisions,
edit-team-building, edit-helmet-sides, edit-modern-numbers all work inside their own owner's bytes), so the lane
installs the branch's played-game owners on the Nov-30 full build with the repository's own installers -- the same
modules and the same default.xbe writer that the Studio's build steps call -- and verifies every one of them by
reading the executable back.

usage: measure/build_after.py BASE.xiso.iso OUT.xiso.iso [--receipt OUT.json] [--no-sim]
"""
import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from mod_editor.core import mod_build                                    # noqa: E402
from mod_editor.core import nfl2k5_cpu_passer_iq as passer_iq           # noqa: E402
from mod_editor.core import nfl2k5_cpu_qb_reads as qb_reads             # noqa: E402
from mod_editor.core import nfl2k5_cpu_scrambles as scrambles           # noqa: E402
from mod_editor.core import nfl2k5_db_ball_play as db_ball_play         # noqa: E402
from mod_editor.core import nfl2k5_pass_protection as pass_protection   # noqa: E402
from mod_editor.core import nfl2k5_runner_vision as runner_vision       # noqa: E402
from mod_editor.core import nfl2k5_sim_realism as sim_realism           # noqa: E402


def sha(path, chunk=1 << 24):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--no-sim", action="store_true", help="leave the simulated-game owner alone")
    parser.add_argument("--reuse", metavar="SHA256",
                        help="the output already is a verified byte copy of the base with this SHA-256: skip the copy")
    args = parser.parse_args()

    report = {"base": str(args.base), "base_sha256": sha(args.base), "out": str(args.out), "steps": []}
    if args.reuse:
        if not args.out.exists() or sha(args.out) != args.reuse:
            raise SystemExit(f"{args.out} is not a copy of the base with sha256 {args.reuse}")
        log(f"reusing the copy, sha {args.reuse} matches the base")
    else:
        if args.out.exists():
            raise SystemExit(f"{args.out} exists")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        log(f"copying {args.base} -> {args.out}")
        started = time.time()
        shutil.copyfile(args.base, args.out)
        copied = sha(args.out)
        log(f"copied in {time.time() - started:.0f} s, sha {copied}")
        if copied != report["base_sha256"]:
            raise SystemExit("the copy does not match the base")

    payload = mod_build._xbe_bytes(args.out)
    report["xbe_bytes"] = len(payload)
    report["xbe_sha256_before"] = hashlib.sha256(payload).hexdigest()

    order = []
    if not args.no_sim:
        order.append(("sim_realism", lambda p: sim_realism.apply(p)))
    order += [
        ("cpu_qb_reads", lambda p: qb_reads.apply(p, zone_windows=True, recheck=True, tiers=True)),
        ("cpu_passer_iq", lambda p: passer_iq.apply(p)),
        ("db_ball_play", lambda p: db_ball_play.apply(p)),
        ("pass_protection", lambda p: pass_protection.apply(p)),
        ("cpu_scrambles", lambda p: scrambles.apply(p)),
    ]
    # runner_vision (the I46 backwards-juke owner) is NOT installable on this base: its canonical slot sits before
    # four owners the Nov-30 build already placed (audible_legend, lineup_roles, injured_reserve,
    # rookie_faces_hair), so nfl2k5_xbe_space.extend_scaleout refuses -- "appending the owner would move an existing
    # allocation". The beta 81 recipe does not enable it either (receipt plan cpu_runner_vision=False, result
    # "retail"), so no beta 81 disc carries it; witnessing that fix needs a full 6 h build with the owner on.
    report["skipped"] = {"runner_vision": "not part of the beta 81 recipe, and its canonical allocation slot would "
                                         "move four owners already placed by the Nov-30 build"}
    for name, fn in order:
        before = payload
        payload, receipt = fn(payload)
        changed = sum(1 for a, b in zip(before, payload) if a != b) + abs(len(payload) - len(before))
        report["steps"].append({"step": name, "receipt_status": receipt.get("status"),
                                "changed_bytes": changed, "receipt": receipt})
        log(f"{name}: {receipt.get('status')} changed={changed}")

    log("writing default.xbe back into the disc")
    mod_build._write_xbe_bytes(args.out, payload)
    final = mod_build._xbe_bytes(args.out)
    if final != payload:
        raise SystemExit("the written default.xbe does not read back")
    report["xbe_sha256_after"] = hashlib.sha256(final).hexdigest()
    report["status"] = {
        "sim_realism": sim_realism.status(final),
        "cpu_qb_reads": qb_reads.read_settings(final),
        "cpu_passer_iq": passer_iq.status(final),
        "db_ball_play": db_ball_play.status(final),
        "pass_protection": pass_protection.status(final),
        "pass_start_bonus": pass_protection.start_bonus_state(final),
        "cpu_scrambles": scrambles.status(final),
    }
    report["disc_sha256"] = sha(args.out)
    log(f"status {json.dumps(report['status'])}")
    log(f"disc sha256 {report['disc_sha256']}")
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(report, indent=1) + "\n")
        log(f"receipt {args.receipt}")
    bad = [k for k, v in report["status"].items()
           if (v.get("status") if isinstance(v, dict) else v) not in ("applied", "legacy")]
    if bad:
        raise SystemExit(f"owners not applied: {bad}")


if __name__ == "__main__":
    main()
