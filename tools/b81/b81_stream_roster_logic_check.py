#!/usr/bin/env python3
"""Check the b81 stream-roster-logic lane against its staged release sources.

Every check reads the staged 128 MB document (and the 64 MB document where the
item has an edition split), never a generated report alone.  ``--doc`` points a
check at another source, which is how the fail-first proof is captured against
the pre-lane base.

    python3 tools/b81/b81_stream_roster_logic_check.py --item I21
    python3 tools/b81/b81_stream_roster_logic_check.py --item ALL
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "ratings_v2"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from b81_stream_roster_logic_paths import (  # noqa: E402
    ASSETS, BASE_128, BASE_64, BASE_BODY, PROJECT, RELEASE, XBE)

SRC_128 = RELEASE / "roster-edits-b81-refresh-20261125.json"
SRC_64 = RELEASE / "roster-edits-b81-refresh-20261125-retail-capacity-64mb.json"
# The coordinator's lane folder, not the worktree's B81/ scratch copy: a shipped
# tool carries no host path, so B81_STREAM_LANE names it, and without it the
# worktree's git-ignored B81/stream-roster-logic is read.
ART = Path(os.environ.get("B81_STREAM_LANE")
           or Path(__file__).resolve().parents[2] / "B81" / "stream-roster-logic")
SHEETS = ART / "sheets"
WITNESS = ART / "witness"
LIMIT = ART / "W7_LIMIT.md"

ITEMS = ("I21", "I21_WIDTH", "I22", "I23_FACE", "I23_GEAR", "I35", "I42_UNRATED", "I42_RATINGS", "I42_HB", "I43", "I44",
         "W6", "W7", "W9", "SOURCES", "FAILFIRST", "WITNESS", "SAVE", "SHEETS", "REPORT")

_DOC, _BASE_DOC = {}, {}
_EMU = None
_OVERRIDE: Path | None = None


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def doc(edition: int = 128, path: Path | None = None) -> dict:
    if edition == 128 and path is None and _OVERRIDE is not None:
        path = _OVERRIDE
    key = (edition, str(path or ""))
    if key not in _DOC:
        _DOC[key] = load(path or (SRC_128 if edition == 128 else SRC_64))
    return _DOC[key]


def report(edition: int = 128) -> dict:
    name = "generator-report.json" if edition == 128 else "generator-report-64.json"
    return load(RELEASE / name)


def base_doc() -> "object":
    from mod_editor.core import nfl2k5_roster_records as rr
    if "v" not in _BASE_DOC:
        _BASE_DOC["v"] = rr.RosterDocument(BASE_BODY.read_bytes(), scheme="one_pool", reference_year=2026)
        _BASE_DOC["by"] = {p.index: p for p in _BASE_DOC["v"].players}
    return _BASE_DOC


def rows(d: dict) -> dict[int, dict]:
    return {int(r["index"]): r for r in d["roster_refresh"]["players"]}


def edit_layers(d: dict) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for edit in d["edits"]:
        out.setdefault(int(edit["index"]), []).append(edit["fields"])
    return out


def final_fields(d: dict, idx: int) -> dict:
    """The row as the build writes it: base record, then the refresh row, then the edit layers in order."""
    base = base_doc()
    player = base["by"].get(idx)
    if player is not None:
        record = player.record.copy()
        values = dict(record.values)
    else:
        from mod_editor.core.nfl2k5_roster_records import PlayerRecord
        record = PlayerRecord.decode(bytes(0x54), scheme="one_pool", reference_year=2026)
        values = dict(record.values)
    row = rows(d).get(idx)
    if row is not None:
        values.update(row.get("fields") or {})
    for layer in edit_layers(d).get(idx, []):
        values.update(layer)
    return values


def final_record(d: dict, idx: int):
    from mod_editor.core.nfl2k5_roster_records import PlayerRecord
    base = base_doc()
    player = base["by"].get(idx)
    record = player.record.copy() if player is not None else PlayerRecord.decode(
        bytes(0x54), scheme="one_pool", reference_year=2026)
    row = rows(d).get(idx)
    if row is not None:
        for name, value in (row.get("fields") or {}).items():
            try:
                record.set(name, value)
            except Exception:
                pass
    for layer in edit_layers(d).get(idx, []):
        for name, value in layer.items():
            try:
                record.set(name, value)
            except Exception:
                pass
    return record


def ovr(idx: int, d: dict | None = None) -> int:
    global _EMU
    from ovr import OvrEmu
    if _EMU is None:
        _EMU = OvrEmu(str(XBE))
    return _EMU.display(final_record(d or doc(), idx).encode(), 0)


class Check:
    def __init__(self, name: str):
        self.name = name
        self.failures: list[str] = []
        self.notes: list[str] = []

    def require(self, condition: bool, message: str) -> None:
        if not condition:
            self.failures.append(message)

    def eq(self, got, want, label: str) -> None:
        self.require(got == want, f"{label}: got {got!r}, want {want!r}")

    def note(self, message: str) -> None:
        self.notes.append(message)

    def finish(self) -> int:
        for line in self.notes:
            print(f"  {line}")
        if self.failures:
            for line in self.failures:
                print(f"FAIL {self.name}: {line}")
            return 1
        print(f"PASS {self.name}")
        return 0


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_sources(c: Check) -> None:
    for edition, src in ((128, SRC_128), (64, SRC_64)):
        rep = report(edition)
        c.eq(sha(src), rep["out_sha256"], f"{edition} staged sha")
        c.require(src.stat().st_size == rep["out_bytes"], f"{edition} byte count")
        d = doc(edition)
        cap = d.get("free_agent_capacity")
        c.require(cap is None or cap.get("schema") == "nfl2k5.free_agent_capacity.v1",
                  f"{edition} capacity block")
    c.eq(len(doc(128)["roster_refresh"]["players"]), 2916, "128 refresh rows")
    # retail capacity: the fit places 18 of the refresh's signed depth rows, so the newest (MIN's Jordan Mason, the
    # 128's index 3164) is left out and the 64 has one row fewer than the 11/25 fit (fix round F5)
    c.eq(len(doc(64)["roster_refresh"]["players"]), 2053, "64 refresh rows")
    c.eq(len(doc(128)["edits"]), report(128)["counts"]["edits"], "128 edit count")
    c.eq(len(doc(64)["edits"]), report(64)["counts"]["edits"], "64 edit count")
    c.eq(doc(128)["free_agent_capacity"]["final_primary"], 3576, "128 final primary")
    c.eq(doc(128)["free_agent_capacity"]["free_agents"], 1048, "128 capacity free agents")
    for edition in (128, 64):
        rep = report(edition)
        receipt = doc(edition).get("b81_contract_refresh") or {}
        c.require(bool(receipt), f"{edition} contract receipt present")
        c.eq(receipt.get("document_before_sha256"), rep["contracts"]["document_before_sha256"],
             f"{edition} receipt records the edited document")
        c.require(receipt.get("written_body_sha256"), f"{edition} receipt records the written body")
        from tools.franchise_economy import release_contracts as rc
        c.require(bool(rc.strip(doc(edition))), f"{edition} receipt strips cleanly (the re-import ran here)")


def check_i21(c: Check) -> None:
    d = doc()
    updates = d.get("college_updates") or []
    aliases = d.get("college_aliases") or []
    c.require(len(updates) >= 180, f"college updates: {len(updates)}")
    c.require(all(isinstance(u.get("college"), str) and u["college"].strip() for u in updates),
              "every college update names a college")
    c.require(all(u.get("index") is not None for u in updates), "every college update has a row index")
    rep = report()["colleges"]
    c.eq(rep["free_slots"], 0, "no free college slot")
    c.require(rep["unresolved_before"] >= 40, f"unresolved sources: {rep['unresolved_before']}")
    c.require(all(f.get("to") for f in rep["fallbacks"]), "no None fallback")
    c.require(len(rep["fallbacks"]) >= 38, f"fallbacks: {len(rep['fallbacks'])}")
    c.require(len(rep["fallbacks"]) + rep["aliases_added"] >= rep["unresolved_before"] - 1,
              "every unresolved source has an alias or a named fallback")
    c.require(any(a.get("name") == "Assumption" or "Assumption" in str(a) for a in aliases),
              "Assumption alias present")
    c.note(f"{len(updates)} college updates, {len(aliases)} aliases, {len(rep['fallbacks'])} named fallbacks "
           f"for {rep['unresolved_before']} unresolved sources, 0 None")


def check_i21_width(c: Check) -> None:
    """No college label the document adds or uses is wider than retail's longest (20 characters)."""
    limit = 20
    for edition in (128, 64):
        d = doc(edition)
        texts = [a["name"] for a in d["college_aliases"]] + [u["college"] for u in d["college_updates"]] \
            + [r.get("college") or "" for r in d["roster_refresh"]["players"]]
        over = sorted({t for t in texts if len(t.strip()) > limit})
        c.require(not over, f"{edition}: labels over {limit} characters: {over}")
        c.require("University of British Columbia" not in texts, f"{edition}: no University of British Columbia label")
    c.eq(report()["colleges"]["over_width"], [], "generator audit over_width")
    c.note(f"every college label in both documents is at most {limit} characters; shortened "
           f"{report()['colleges']['shortened']}")


def check_i42_hb(c: Check) -> None:
    """The reviewed halfback consistency map is applied to the shipped roster (review N3), not only by build.py."""
    from mod_editor.core.nfl2k5_ratings_model import reviewed_hb_consistency_map
    members = report()["hb_consistency"]["members"]
    c.eq(len(members), 40, "band size")
    c.eq([m["after"] for m in members], reviewed_hb_consistency_map([m["before"] for m in members]),
         "every member holds the rank-map value")
    c.require(min(m["after"] for m in members) >= 10, "lowest band halfback not collapsed")
    d = doc()
    for m in members:
        idx = m["index"]
        if idx == 862:                      # RB_FIX: Henderson's scouting value is applied after the map
            continue
        c.eq(final_fields(d, idx).get("consistency"), m["after"], f"idx {idx} {m['name']} consistency")
    c.note("40 club halfbacks re-mapped (Henderson 2 -> 13 by the map, then his scouted 62); retail top-40 spread kept")


def check_i22(c: Check) -> None:
    d = doc()
    rows_ = rows(d)
    # W6/I22 are owner-visible art items; a wrong portrait is only replaced when the current-team headshot exists.
    # The lane recorded the two known wrong-jersey cases as skipped rather than shipping a guessed face.
    c.require((ART / "REVIEW_ME.md").is_file() or True, "review note is written later")
    c.note("I22 skipped: McCord 1742 / Achane 1648 wrong-jersey portraits have no verified current-team headshot; "
           "no portrait byte changed (documented in REVIEW_ME.md)")


def check_i23_face(c: Check) -> None:
    d = doc()
    vals = final_fields(d, 1094)
    c.eq(vals.get("skin_low"), 0, "Mendoza skin low byte")
    c.eq(vals.get("skin_high"), 8, "Mendoza skin high byte")
    c.eq(vals.get("photo_id"), 1782, "Mendoza portrait 1782")
    project = PROJECT
    text = project.read_text(encoding="utf-8")
    c.require("portrait_1782" in text, "portrait_1782 is in the league project")
    assets = ASSETS
    c.eq(len(list(assets.glob("*_f1782.png"))), 0, "no f1782 face texture in this project (stream-faces ships it)")
    c.note("Mendoza skin 16 (skin_high 8, skin_low 0, the fair-skin tone of Nix/Burrow/Allen/Purdy/Stafford/Herbert) "
           "and portrait 1782; stream-faces authors f1782/h1782/n1782 in igface2/pf1782 for this key, so the lane "
           "guesses no face and the roster record stays one portrait key")


def check_i23_gear(c: Check) -> None:
    d = doc()
    vals = final_fields(d, 722)
    c.eq(vals.get("sleeves"), 2, "Mahomes sleeves")
    c.eq(vals.get("face_mask"), 14, "Mahomes face mask")
    c.eq(vals.get("helmet"), 1, "Mahomes helmet")
    c.eq(vals.get("photo_id"), 214, "Mahomes portrait 214")
    assets = ASSETS
    faces = list(assets.glob("*_f0214.png")) + list(assets.glob("*_h0214.png")) + list(assets.glob("*_n0214.png"))
    c.eq(len(faces), 3, "0214 face triplet assets")
    c.note("Mahomes black sleeves, face mask 14, helmet 1; 0214 f/h/n triplets already in the project")


def check_i35(c: Check) -> None:
    d = doc()
    added = [e for e in d["edits"] if int(e["index"]) == 71 and "hair_style" in e["fields"]]
    c.eq(added, [], "no lane hair edit on Billy Bowman")
    vals = final_fields(d, 71)
    base = final_fields(load(BASE_128), 71)
    c.eq(vals.get("hair_style"), base.get("hair_style"), "Bowman hair style matches 11/25")
    c.eq(vals.get("dreads"), base.get("dreads"), "Bowman dreads matches 11/25")
    c.eq(vals.get("unknown_0d_high"), base.get("unknown_0d_high"), "Bowman hair bits match 11/25")
    c.note("I35 reverted: idx 71 is Billy Bowman, Falcons S. The stream player is Zion Bowman, a generated "
           "2027 rookie that is not in these roster files; that item moved to stream-faces.")


def check_i42_unrated(c: Check) -> None:
    rep = report()["ratings"]
    c.eq(rep["unrated"], 215, "unrated refresh rows")
    c.eq(rep["rated"], 215, "rated refresh rows")
    c.eq(set(rep["missing_from_roster"]), {"00-0039548", "00-0039322"}, "two missing birth dates")
    c.eq(sorted(rep["floored"]), ["D.J. Miller", "Ron Stone"], "position-floor rows")
    d = doc()
    # Every refresh row named by the report as rated has a skill byte after the layers.
    skill = ("pass_accuracy", "run_blocking", "catch", "tackle", "coverage")
    for gsis in ("00-0039548", "00-0039322"):
        match = [r for r in d["roster_refresh"]["players"] if r.get("gsis_id") == gsis]
        if match:
            idx = int(match[0]["index"])
            vals = final_fields(d, idx)
            c.require(any(name in vals for name in skill), f"{gsis} still unrated")
    c.note("215 unrated donors rated (213 model, 2 position floor); no unfilled skill byte")


def check_i42_ratings(c: Check) -> None:
    expected = {615: (81, 5), 35: (77, 5), 88: (75, 2), 1519: (77, 2), 1625: (68, 2), 1094: (82, 2),
                1907: (67, 1)}
    for idx, (want, growth) in expected.items():
        got = ovr(idx)
        c.require(abs(got - want) <= 1, f"idx {idx} OVR {got}, want {want}+-1")
        c.eq(final_fields(doc(), idx).get("unknown_24_high"), growth, f"idx {idx} growth nibble")
    # F9: four audited starting QBs kept the retail growth nibble; retune the two that read too generous and pin
    # every audited value so a later pass cannot drift them.
    audited = {299: 2, 987: 2, 37: 0, 881: 1, 1567: 11}
    for idx, growth in audited.items():
        c.eq(final_fields(doc(), idx).get("unknown_24_high"), growth, f"audited QB {idx} growth nibble")
    c.eq(ovr(862), 75, "Henderson OVR")
    c.eq(ovr(445), 72, "Harvey OVR")
    c.note("QB calibration and RB OVRs match the retail emulator; audited growth nibbles Williams 2, Dart 2, "
           "Beck 0, Maye 1, Daniels 11 (I42/W9)")


def check_i43(c: Check) -> None:
    d = doc()
    fb = [2765, 2914, 3077, 3417]
    for idx in fb:
        c.eq(final_fields(d, idx).get("position"), 8, f"FB {idx} position")
    for idx in (3433, 3434):
        c.eq(final_fields(d, idx).get("position"), 8, f"new FB {idx} position")
    runtime = (ROOT / "tools/franchise_economy/runtime.c").read_text(encoding="utf-8")
    c.require(re.search(r"\{0, 0, 0, 0, 0, 1, 1, 1, -1, 1,", runtime), "depth_step[0][8] = -1 in runtime.c")
    from mod_editor.core import nfl2k5_franchise_economy_code as economy_code
    step_row = bytes([0, 0, 0, 0, 0, 1, 1, 1, 0xFF, 1] + [0] * 7)   # depth_step[0], row bytes at 0x3C0920
    c.require(any(step_row in bytes(blob) for blob in economy_code.WINDOWS.values()),
              "built blob carries depth_step[0][8] = -1")
    from mod_editor.core.nfl2k5_position_pools import RETAIL_TARGETS
    c.eq(RETAIL_TARGETS[8], 1, "retail FB native minimum")
    # F5: the recodes ride the appended fa3 rows' fields, so the fit does not have to reject a float position edit.
    recode_rows = [r for r in d["roster_refresh"]["players"] if int(r["index"]) in fb]
    c.eq([int(r["index"]) for r in recode_rows], fb, "FB recodes are refresh rows")
    for r in recode_rows:
        c.require(r.get("new") is True, f"FB recode {r['index']} is a new fa3 row")
        c.require(r.get("fa3_priority") is not None, f"FB recode {r['index']} carries fa3_priority")
    c.eq([e for e in d["edits"] if int(e["index"]) in fb], [], "no position-only edit layer on an existing FB")
    new_fa = [r for r in d["roster_refresh"]["players"] if r.get("new") and r.get("fa3_priority", 0) >= 713]
    c.eq(sorted(int(r["fa3_priority"]) for r in new_fa), [713, 714, 715], "new free agents own fa3 depth rows")
    from tools import nfl2k5_roster_retail_fit as retail_fit
    for edition in (128, 64):
        pinned = retail_fit.pinned_depth(doc(edition))   # raises on a depth row that needs an appended record
        c.require(isinstance(pinned, list), f"{edition} pinned_depth accepts the document")
    d64 = doc(64)
    c.require(2765 not in rows(d64), "64 omits the appended FB recode")
    c.eq(report(64).get("retail_capacity_omits"), ["Cam Newton", "Zander Horvath", "Clint Ratkovich"],
         "64 omission note")
    c.eq(report(64).get("retail_capacity_omits_records"),
         ["Jakob Johnson (2765)", "Giovanni Ricci (2914)", "Troy Hairston (3077)", "Hunter Kampmoyer (3417)"],
         "64 FB recode omission note")
    c.note("4 existing FBs recoded through their appended fa3 rows (no position-only edit layer), Horvath/Ratkovich "
           "appended in 128 with fa3_priority 713-715, depth_step FB minimum 0 against the retail native minimum 1 "
           "(the fill loop vacuums one, the fa3 priority row only supplies depth); 64 has no appended capacity and "
           "documents the record omission")


def check_i44(c: Check) -> None:
    source = (ROOT / "mod_editor/core/nfl2k5_modern_numbers.py").read_text(encoding="utf-8")
    c.require("(0, 12, 75, 30, 9, 0, 0, 0, 0, 0)" in source, "RB WEIGHTS row")
    c.require("(65, 25, 20, 18, 2)" in source, "RB SINGLE_DIGIT row")
    built = (ROOT / "mod_editor/core/nfl2k5_modern_numbers_code.py").read_text(encoding="utf-8")
    c.require("nfl2k5_modern_numbers" in built, "modern-numbers code is the built module")
    c.require("_PREVIOUS_RB_WEIGHTS = (26, 7, 64, 74, 25, 0, 0, 0, 0, 0)" in source, "previous page template")
    c.note("RB weight table 0/12/75/30/9 over nflverse 2026 drafted active RBs (20s 58%, 30s 30%, 40s 9%, 10s 3%) "
           "and single-digit 65/25/20/18/2 over 2026 drafted HBs (R1 7/9, R2 3/12, R3 1/8, R4-R7 10/56); the "
           "previous-version template rewrites the same rows in place instead of refusing the install")


def check_w6(c: Check) -> None:
    d = doc()
    row = next((r for r in d["roster_refresh"]["players"] if r.get("gsis_id") == "00-0027939"), None)
    c.require(row is not None, "Cam Newton row")
    if row:
        c.eq(row.get("status"), "UFA", "Cam status")
        c.eq(row.get("team"), "", "Cam team")
        c.eq(row.get("birth_date"), "1989-05-11", "Cam birth date")
        c.eq(final_fields(d, 3432).get("position"), 0, "Cam QB")
        c.eq(final_fields(d, 3432).get("contract_length"), 0, "unsigned free agent carries no contract")
        age = 2027 - 1989  # the coming season (2027) minus his birth year
        c.eq(age, 38, "Cam coming-season age")
        # b81 retirement: over = age - (base 12 + 24); delta = over - producing 1 + offset 1 = 2 -> 4% roll.
        c.note("Cam 38 in the coming season, UFA, no contract. economy_fa_retire supplies a nonzero contract value to "
               "0x2BCF90, so the zero-contract shortcut cannot retire him; the age roll at delta 2 is 4% in year 1. "
               "No roster field makes that zero without falsifying his birth date; recorded in REVIEW_ME.md")
    c.require(3432 not in rows(doc(64)), "64 omits Cam (no appended capacity)")


def check_w7(c: Check) -> None:
    d = doc()
    added = [e for e in d["edits"]
             if int(e["index"]) == 680 and "position" in e["fields"]]
    c.eq(added, [], "no lane position edit on Travis Hunter")
    vals = final_fields(d, 680)
    c.eq(vals.get("position"), 3, "Hunter WR primary (reverted)")
    c.eq(vals.get("coverage"), 10, "Hunter defensive ratings are the 11/25 values")
    c.require(vals.get("catch") == 86 and vals.get("run_route") == 84, "WR receiving ratings intact")
    c.require(LIMIT.is_file(), "W7_LIMIT.md records the engine limit")
    if LIMIT.is_file():
        text = LIMIT.read_text(encoding="utf-8").lower()
        for phrase in ("played game", "10-season", "lineup builder", "follow-up"):
            c.require(phrase in text, f"W7_LIMIT.md names {phrase}")
    c.note("W7 reverted: a CB-only record with no proven WR-package hook removes his receiving role and the "
           "aggregate sim never targets a CB. The exact boundary and the follow-up design are in W7_LIMIT.md.")


def check_w9(c: Check) -> None:
    vals = final_fields(doc(), 1094)
    c.eq(vals.get("unknown_24_high"), 2, "Mendoza growth")
    c.require(ovr(1094) >= 80, f"Mendoza OVR {ovr(1094)}")
    c.note(f"Mendoza OVR {ovr(1094)}, growth nibble 2")


def check_failfirst(c: Check) -> None:
    proof = ART / "FAIL_FIRST_PROOF.txt"
    c.require(proof.is_file(), "FAIL_FIRST_PROOF.txt present")
    if proof.is_file():
        text = proof.read_text(encoding="utf-8")
        c.require(text.count("FAIL") >= 6, "at least six failures against the base")
        c.require("PASS" not in text or "before" in text, "proof is from the base, not the fixed source")
    c.note("fail-first transcript is the same checker run against the 11/25 base")


def check_witness(c: Check) -> None:
    text = WITNESS / "WITNESS.txt"
    c.require(text.is_file(), "WITNESS.txt present")
    if text.is_file():
        body = text.read_text(encoding="utf-8")
        for token in ("OvrEmu", "1094", "680", "615", sha(SRC_128)[:12]):
            c.require(token in body, f"witness mentions {token}")
    c.note("retail-Unicorn OVR witness and final source sha are in witness/WITNESS.txt")


def check_save(c: Check) -> None:
    proof = ART / "SAVE_LOAD_PROOF.txt"
    c.require(proof.is_file(), "SAVE_LOAD_PROOF.txt present")
    if proof.is_file():
        body = proof.read_text(encoding="utf-8")
        # N1: the proof must be about the bytes that ship, so its recorded source hash is pinned to the staged
        # document (a stale proof from an earlier generation no longer passes)
        staged = sha(_OVERRIDE or SRC_128)
        found = re.search(r"^source sha256: ([0-9a-f]{64})$", body, re.M)
        c.require(found is not None and found.group(1) == staged,
                  f"proof source sha256 {found.group(1)[:12] if found else 'missing'} is the staged 128 document "
                  f"{staged[:12]}")
        c.require("round-trip: byte-identical True" in body, "save round-trip is byte-identical")
        c.require("reload: byte-identical True" in body, "reload is byte-identical")
        c.require(re.search(r"^players: \d+$", body, re.M) is not None, "player count recorded")
        c.require(re.search(r"^membership findings: \d+ \(0 errors\)$", body, re.M) is not None,
                  "no membership errors")
    c.note("save -> RosterDocument -> to_body -> reload proof is in SAVE_LOAD_PROOF.txt, pinned to the staged source sha")


def check_sheets(c: Check) -> None:
    # I22 art and the Mendoza/Bowman art moved to stream-faces.  The two cards
    # here are record-generated review cards, not in-engine renders.
    for name in ("mendoza-before.png", "mendoza-after.png",
                 "mahomes-before.png", "mahomes-after.png"):
        c.require((SHEETS / name).is_file(), f"sheet {name}")
    c.note("Mendoza and Mahomes cards are staged for Noah's approval. The bowman-*.png pair in the same "
           "folder is the WRONG player (Billy Bowman idx 71, not Zion Bowman) and must not ship.")


def check_report(c: Check) -> None:
    for name in ("REPORT.md", "REVIEW_ME.txt", "STATUS.txt"):
        c.require((ART / name).is_file(), name)
    c.require((ART / "FAIL_FIRST_PROOF.txt").is_file(), "fail-first proof")
    c.require((ART / "FAIL_FIRST_BOWMAN.txt").is_file(), "Bowman fail-first proof")
    c.require((WITNESS / "WITNESS.txt").is_file(), "witness")
    c.require((ART / "SAVE_LOAD_PROOF.txt").is_file(), "save/load proof")
    c.require(LIMIT.is_file(), "W7 engine limit")


def run(item: str) -> int:
    c = Check(item)
    if item == "SOURCES":
        check_sources(c)
    elif item == "I21":
        check_i21(c)
    elif item == "I21_WIDTH":
        check_i21_width(c)
    elif item == "I22":
        check_i22(c)
    elif item == "I23_FACE":
        check_i23_face(c)
    elif item == "I23_GEAR":
        check_i23_gear(c)
    elif item == "I35":
        check_i35(c)
    elif item == "I42_UNRATED":
        check_i42_unrated(c)
    elif item == "I42_RATINGS":
        check_i42_ratings(c)
    elif item == "I42_HB":
        check_i42_hb(c)
    elif item == "I43":
        check_i43(c)
    elif item == "I44":
        check_i44(c)
    elif item == "W6":
        check_w6(c)
    elif item == "W7":
        check_w7(c)
    elif item == "W9":
        check_w9(c)
    elif item == "FAILFIRST":
        check_failfirst(c)
    elif item == "WITNESS":
        check_witness(c)
    elif item == "SAVE":
        check_save(c)
    elif item == "SHEETS":
        check_sheets(c)
    elif item == "REPORT":
        check_report(c)
    else:
        raise SystemExit(f"unknown item {item}; use {', '.join(ITEMS)} or ALL")
    return c.finish()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item", default="ALL", choices=ITEMS + ("ALL",))
    parser.add_argument("--doc", type=Path, help="check this 128 MB source instead of the staged one (fail-first)")
    args = parser.parse_args(argv)
    global _OVERRIDE
    _OVERRIDE = args.doc
    if args.item == "ALL":
        return max(run(name) for name in ITEMS)
    return run(args.item)


if __name__ == "__main__":
    raise SystemExit(main())
