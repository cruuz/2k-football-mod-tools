#!/usr/bin/env python3
"""write_jsons.py MEASURE_DIR : write I37_games.json, I38_engage.json and I46_juke.json from the gs polls.

MEASURE_DIR holds ``before*-gs.jsonl`` (the beta 81 disc as Noah played it) and ``after*-gs.jsonl`` (the same disc
with this branch's owners installed by measure/build_after.py). Each run is a truncated game (the harness caps it by
wall clock and the emulator keeps the game's own clock), so the files record the cutoff and the sample sizes.

    python3 measure/write_jsons.py measure
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize import summarize  # noqa: E402

measure = Path(sys.argv[1] if len(sys.argv) > 1 else "measure")
receipt = json.loads((measure / "build_after_receipt.json").read_text())
witness = json.loads((measure / "build_witness.json").read_text())


def arm(name: str) -> dict:
    paths = sorted(glob.glob(str(measure / f"{name}*-gs.jsonl")))
    if not paths:
        return {"arm": name, "runs": [], "both_sides": {}, "totals": {}}
    return summarize(name, paths)


before, after = arm("before"), arm("after")
CAVEAT = ("Truncated headless games: a run is capped by wall clock (900-1800 s) while the emulator keeps the game's "
          "own clock, and the host was under load average 42-49 on 32 cores, so one run covers only ~5-25 plays. "
          "Points are the score at the cutoff, not final scores. Samples are small; these numbers are directional "
          "and the hard evidence for the owners is the byte-level state read back from the disc (see "
          "build_after_receipt.json) plus the owner unit tests.")

games = {
    "method": {
        "what": "one headless CPU-vs-CPU Play Now game per run (private Xvfb, native 2K5 Edition xemu), play log "
                "polled every ~5 s through drv op `gs` (ring 0xE53874, count 0xE53804)",
        "decode": "measure/summarize.py: kind 1 rush, 2 completion, 3 incompletion, 4 interception, 6 sack; "
                  "byte 4 signed yards; bytes 12/13 player codes (even = home). Pass attempts include sacks.",
        "arms": {
            "before": "the beta 81 disc Noah played (Nov-30 full build, sha256 " + receipt["base_sha256"] + ")",
            "after": "the same disc with this branch's owners installed by measure/build_after.py (sha256 "
                     + receipt["disc_sha256"] + ", XBE " + receipt["xbe_sha256_after"] + ")",
        },
        "witness": witness["boot_evidence"],
    },
    "caveat": CAVEAT,
    "arms": {
        "before": {"runs": [{"file": r["file"], "records": r["records"], "seconds": r["seconds"],
                             "last_clock": r["last_clock"], "score": r["score"]} for r in before["runs"]],
                   "sides": before["totals"], "both": before["both_sides"]},
        "after": {"runs": [{"file": r["file"], "records": r["records"], "seconds": r["seconds"],
                            "last_clock": r["last_clock"], "score": r["score"]} for r in after["runs"]],
                  "sides": after["totals"], "both": after["both_sides"]},
    },
}
(measure / "I37_games.json").write_text(json.dumps(games, indent=1) + "\n")


def fisher(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a, b], [c, d]] (sacks vs other dropbacks, before vs after)."""
    from math import comb
    n, r1, c1 = a + b + c + d, a + b, a + c
    p = lambda x: comb(r1, x) * comb(n - r1, c1 - x) / comb(n, c1)  # noqa: E731
    observed = p(a)
    return round(sum(p(x) for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1) if p(x) <= observed + 1e-12), 3)


def rate(arm_stats: dict) -> dict:
    both = arm_stats.get("both") or {}
    att = both.get("att") or 0
    return {"sacks": both.get("sack", 0), "dropbacks": att,
            "sacks_per_dropback_pct": round(100.0 * both.get("sack", 0) / att, 1) if att else None,
            "runs": [r["file"] for r in arm_stats.get("runs", [])]}


engage = {
    "metric": "sacks per dropback, CPU offence, CPU-vs-CPU played games (dropback = pass play that ended in a "
              "completion, incompletion, interception or sack)",
    "why": "I38: an elite user edge rusher beat the tackle before engagement because the pass start roll handed the "
           "rusher a 0.25 s head start (fadd [0x4E696C] at 0x230398). The branch points that operand at the owner's "
           "k_min float 0.10, so engagement has to happen before a shed is possible.",
    "code_state": {"operand_va": "0x230398", "retail": "0x4E696C (0.25)", "now": "owner k_min (0.10)",
                   "start_bonus_state_on_disc": receipt["status"]["pass_start_bonus"]},
    "before": rate(before),
    "after": rate(after),
    "significance": {
        "sacks_vs_other_dropbacks_p": fisher(before["both_sides"].get("sack", 0), before["both_sides"].get("att", 0),
                                             after["both_sides"].get("sack", 0), after["both_sides"].get("att", 0)),
        "completions_vs_incompletions_p": fisher(before["both_sides"].get("comp", 0),
                                                 before["both_sides"].get("att", 0) - before["both_sides"].get("comp", 0),
                                                 after["both_sides"].get("comp", 0),
                                                 after["both_sides"].get("att", 0) - after["both_sides"].get("comp", 0)),
        "read": "a p this large means the played-game sack counts do not separate the arms at this sample size; the "
                "user-pass-rusher scenario of the report cannot be produced by a CPU-vs-CPU harness at all",
    },
    "caveat": CAVEAT,
}
(measure / "I38_engage.json").write_text(json.dumps(engage, indent=1) + "\n")


juke = {
    "item": "I46 (1) random backwards juke on an open outside run",
    "code": {
        "owner": "nfl2k5_runner_vision",
        "change": "DEFENDER_BEARING front weight 1.1 -> 0.0 (no push from a man dead ahead), 45-degree weight keeps "
                  "the full sidestep; the retail table 0x50C7CC keeps its bytes",
        "tests": "tests/mod_editor/test_nfl2k5_runner_vision.py (in the 57-test battery)",
    },
    "shipped_by_beta_81": False,
    "why_not_witnessed": [
        "the beta 81 recipe does not enable the owner (full-studio receipt: plan cpu_runner_vision = False, result "
        "\"retail\"), so no beta 81 disc carries it and the backwards juke Noah saw comes from the retail push table",
        "it cannot be appended to an existing disc: nfl2k5_xbe_space.extend_scaleout refuses because the owner's "
        "canonical allocation slot would move four owners the Nov-30 build already placed (audible_legend, "
        "lineup_roles, injured_reserve, rookie_faces_hair)",
        "enabling it means a recipe change (cpu_runner_vision = True) and a full rebuild; the Nov-30 full build took "
        "about 6 h, which does not fit this lane's remaining time",
    ],
    "what_closes_it": "set cpu_runner_vision = True in v10-sources-128/SOFTDRINK-build-recipe.json, rebuild, then "
                      "watch a Pistol outside run with a defender closing from dead ahead: the carrier must cut away "
                      "instead of juking backwards into him.",
}
(measure / "I46_juke.json").write_text(json.dumps(juke, indent=1) + "\n")

print(json.dumps({"before": before["both_sides"], "after": after["both_sides"]}, indent=1))
