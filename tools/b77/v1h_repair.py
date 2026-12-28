#!/usr/bin/env python3
"""Repair the pinned SOFTDRINK 2K28 v0.6 MyCareer Fast Forward handoff.

Writes a new default.xbe and a byte-scope receipt. The v1f defensive-menu
repair changes playbook resources, so apply this executable to the v1f disc.
No input file is modified. Stacked inputs require the exact shipped executable
as a reference; only its recognized MyCareer revision may be replaced.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mod_editor.core import nfl2k5_my_career_mode as mode
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_bump_strength import _sections, section_digest
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tools.b77.g2_repair import read, scope_receipt, sha, write_new

V06_SHA256 = "f67e6fc1cb76c9ea1f1ad504e4a6491ff126483d66a9da8ddb92950bbaf740ba"
# b780 re-pin (int2): the tool relinks the Studio's current MyCareer owner into the pinned v0.6 base, and that owner
# changed after the beta-77.1 pin (b778/b779, then beta-80's draft need, footer admission, defensive camera, punt hand
# back, previous reading and companion status), so b544c801... was already stale at beta-79 (its private fixture was
# absent, so the test skipped). Derived from repair() on the pinned base with every postcondition holding: 69 spans,
# 19,247 changed bytes, all 70 other reservations unchanged, seals and directory intact, idempotent.
# b780-int re-pin 2 (after mc1 290936cd1 / a4b2f2d13, the MyCareer fixes and the MyPlayer star setting): the same
# derivation, 69 spans, 19,342 changed bytes, every postcondition holding.
# The integrated beta 81 Settings footer leaves 31 padding bytes. The exact outputs
# of the earlier beta 80 and beta 81 tools can also upgrade from their recognized templates.
# b81 re-pin 2 (12/12, at 8595b30ac): beta 81's stream UI text fixes changed the MyCareer owner on purpose (a5398030c
# and the merge 346522a08: Super Sim score order, career HUD line, menu team, Upgrades table with a compact cap mask,
# and the new save-label hook), so c06b264e went stale. The same derivation: 71 spans, 19,349 changed bytes, nothing
# outside the scope, all 70 other reservations unchanged, seals and directory intact, idempotent; the cap mask frees
# 124 bytes, so the code padding is 155. The 11/18 output c06b264e rebuilds to the same executable.
# 12/24: the MyCareer owner of the closed release head leaves 28 bytes (output 8b17ace9).
# 12/26: MyCareer with First Person Football and the last fixes leaves 37 bytes (output b0aafc57).
# 12/27: his first place in the depth chart and Sim to Next Appearance leave 35 bytes (output 7286c33e).
# 12/27: MyPlayer sees the kick meter (output 058219a2).
# 12/27: his own kick meter after Supersim, 33 bytes left (output 6b6314f0).
# 12/27: the save list says MyCareer (output b984be64).
# 12/28: a drafted player plays his first preseason, 18 bytes left (output abaa2903).
PREVIOUS_V06_REPAIRS = frozenset((
    "b984be644c580dcff0f91b91e5da8285bfd0b66f4018874ead38eded7bc863f0",
    "6b6314f04893c2dd879d971b0875be1a11300f3cd821e5eb69e6855c54d297f5",
    "058219a24c2a30035b428dd281d3f1a5cb51f0fec5c8d1e5f8aa87a8ac97b9bf",
    "7286c33e8d34cd93e98e2663a32a4aaac02b7bc090aed1f2bd45df3d22dda776",
    "b0aafc5737c9b6a623615485eb9d0e097dbc4a08b35f3c951dcb0431d3d62967",
    "8b17ace964f737d1819cc4831b5f71cebbb68d67ddf69edbb244440d996328f7",
    "22ca4130e81205af5089f769c617c029587c5739904b64a4d7316fe45229dd32",
    "2b22a68bb8c6173f50276c67800fc0f4dc8ae34a22aa6b1688e74d10a0414da8",
    "3271e27fd949b940b277646a1889929598b67824023aeb3da27ab1a4e2979546",
    "c06b264e2b1a08bfa468e219e2657bed4c836b4e73c156cb870d3dbc0754ca4d",
))
REPAIRED_SHA256 = "abaa2903340e1c1d79751f2c32cc139a645a23015633f9a32c56c9a35e450c41"


def repair(payload: bytes, *, reference: bytes | None = None) -> tuple[bytes, dict]:
    digest = sha(payload)
    if reference is not None:
        if sha(reference) != V06_SHA256:
            raise ValueError("unrecognized v0.6 reference executable")
        canonical, _ = repair(reference)
        if space.layout(payload)["allocations"] != space.layout(reference)["allocations"]:
            raise ValueError("stacked owner allocations differ from the reference")
        ref_code, ref_state = mode.legacy.allocations(reference)
        ref_image = XbeImage(reference)
        private = [(ref_code["raw"], ref_code["size"])]
        private += [(ref_image.offset(va, len(after)), len(after))
                    for _name, va, _before, after in mode.sites(
                        ref_code["va"], ref_state["va"], season_birth_dates=True)]
        if digest not in PREVIOUS_V06_REPAIRS and not any(all(payload[at:at + size] == candidate[at:at + size]
                       for at, size in private) for candidate in (reference, canonical)):
            raise ValueError("mixed or foreign MyCareer code or hooks in stacked input")
    elif digest not in (V06_SHA256, REPAIRED_SHA256) and digest not in PREVIOUS_V06_REPAIRS:
        raise ValueError(f"unrecognized v0.6 executable: {digest}")
    if space.status(payload) != "applied":
        raise ValueError("invalid allocator seals")
    image = XbeImage(payload)
    code, state = mode.legacy.allocations(payload)
    requests = space._read_scale_directory(payload)
    content, labels = mode.code_for(code["va"], state["va"])
    spans = [(code["raw"], code["size"])]
    buf = bytearray(payload)
    buf[code["raw"]:code["raw"] + code["size"]] = content
    # Relinking the owner's template also moves its native hook destinations.
    # The whole input pin admits the shipped revision, including its hooks.
    for name, va, before, after in mode.sites(code["va"], state["va"], season_birth_dates=True):
        at = image.offset(va, len(after))
        spans.append((at, len(after)))
        buf[at:at + len(after)] = after
    spans += [(space.SCALE_DIRECTORY + 12, 32),
              (space.DIRECTORY + len(space.SCALE_TAG) + 8, 32)]
    space._seal_scaleout(buf, requests)
    for section in _sections(buf):
        lo, size = section.raw_offset, section.raw_size
        if payload[lo:lo + size] != buf[lo:lo + size]:
            at = section.header_offset + 36
            spans.append((at, 20))
            buf[at:at + 20] = section_digest(bytes(buf), section)
    result = bytes(buf)
    # b780 int2: the shipped v0.6 executable carries older templates of owners revised since, which the whole-image
    # check of the neighbours (check_context, beta-79) cannot recognize; the MyCareer owner itself (allocation, code,
    # state pages, hooks) is checked exactly, as in mc2_repair.
    if (reference is None and sha(result) != REPAIRED_SHA256) or mode.status(result, context=False) != "applied":
        raise ValueError("repair template differs from the validated revision")
    if space.status(result) != "applied" or space._read_scale_directory(result) != requests:
        raise ValueError("allocator postcondition failed")
    allocations = space.layout(payload)["allocations"]
    if space.layout(result)["allocations"] != allocations:
        raise ValueError("an owner allocation moved")
    preserved = []
    for row in allocations:
        if (row["owner"] == mode.OWNER and row["kind"] == "code") or row["owner"] == space.DIRECTORY_OWNER:
            continue
        at, size = row["raw"], row["size"]
        if payload[at:at + size] != result[at:at + size]:
            raise ValueError(f"changed another reservation: {row['owner']}")
        preserved.append(dict(owner=row["owner"], kind=row["kind"],
                              va=hex(row["va"]), size=size, sha256=sha(result[at:at + size])))
    receipt = dict(schema="b77/v1h_native_repair/v1",
                   status="already_applied" if result == payload else "repaired",
                   file="default.xbe", scope=scope_receipt(payload, result, sorted(set(spans))),
                   code=code, primary_state=state, extra_state_va=hex(mode.EXTRA_VA),
                   code_padding=code["va"] + mode.TAG_OFFSET - labels["content_end"],
                   preserved_reservations=preserved,
                   reference_sha256=sha(reference) if reference is not None else None,
                   stack_with="v1f defensive-menu playbook repair")
    return result, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xbe", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--reference-xbe", type=Path,
                        help="exact shipped v0.6 executable, required to validate a stacked input")
    args = parser.parse_args()
    target = args.out_dir / "default.xbe"
    if any(path.resolve() in (target.resolve(), args.receipt.resolve())
           for path in (args.xbe, args.reference_xbe) if path is not None):
        parser.error("input and outputs must be different files")
    result, receipt = repair(read(args.xbe),
                             reference=read(args.reference_xbe) if args.reference_xbe else None)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_new(target, result)
    write_new(args.receipt, (json.dumps(receipt, indent=2) + "\n").encode())
    print(json.dumps(dict(status=receipt["status"], output=str(target), sha256=sha(result))))


if __name__ == "__main__":
    main()
