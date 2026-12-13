#!/usr/bin/env python3
"""Build the staged 128 MB stream-roster-logic source, save it, reload it and compare bytes.

The proof answers the release question "does the edited document survive the build
and a save/load cycle?", not just "does the JSON parse".  Captured as
B81/stream-roster-logic/SAVE_LOAD_PROOF.txt.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from b81_stream_roster_logic_paths import RELEASE  # noqa: E402
from tests.mod_editor.test_b780_m64b_console_memory import users_dump_base
from mod_editor.core import nfl2k5_roster_arena as arena
from mod_editor.core import nfl2k5_roster_records as rr
from mod_editor.core import nfl2k5_roster_refresh as refresh

SOURCE = RELEASE / "roster-edits-b81-refresh-20261125.json"


def main() -> int:
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    body = users_dump_base(source)
    grown, _ = arena.migrate(body, reserves_16=False,
                             capacity_records=source["free_agent_capacity"]["records"])
    built, receipt = refresh.apply_body(grown, source["roster_refresh"])
    doc = rr.RosterDocument(built, scheme="one_pool", reference_year=2026)
    saved = doc.to_body()
    reloaded = rr.RosterDocument(saved, scheme="one_pool", reference_year=2026)
    again = reloaded.to_body()
    findings = rr.validate_membership(reloaded)
    hard = [f for f in findings if f.get("level") == "error"]
    print("b81 stream-roster-logic save/load proof")
    print(f"source: {SOURCE}")
    print(f"source sha256: {hashlib.sha256(SOURCE.read_bytes()).hexdigest()}")
    print(f"built body bytes: {len(built)}")
    print(f"built body sha256: {hashlib.sha256(built).hexdigest()}")
    print(f"saved body sha256: {hashlib.sha256(saved).hexdigest()}")
    print(f"round-trip: byte-identical {saved == built}")
    print(f"reload: byte-identical {again == saved}")
    print(f"players: {len(reloaded.players)}")
    print(f"teams: {len(reloaded.teams)}")
    print(f"free agents: {len(reloaded.free_agents)}")
    print(f"primary: {reloaded.summary()['primary']}")
    print(f"membership findings: {len(findings)} ({len(hard)} errors)")
    for finding in findings:
        if finding.get("level") == "error":
            print(f"  ERROR {finding}")
    return 0 if saved == built and again == saved and not hard else 1


if __name__ == "__main__":
    raise SystemExit(main())
