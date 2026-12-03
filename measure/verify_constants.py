#!/usr/bin/env python3
"""verify_constants.py DISC : read the played-game owner state straight out of a disc image.

Prints, for the image built by ``build_after.py``: every owner's own status reader, and the raw bytes/float that the
lane's fixes moved (the CPU QB read windows, the passer IQ dwell curve, the pass-protection shed delay and the I38
pass start bonus operand at 0x230398). Run from the repository root:

    python3 measure/verify_constants.py path/to/disc.xiso.iso
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from mod_editor.core import (  # noqa: E402
    mod_build, nfl2k5_cave_oracle, nfl2k5_cpu_passer_iq, nfl2k5_cpu_qb_reads, nfl2k5_cpu_scrambles,
    nfl2k5_db_ball_play, nfl2k5_pass_protection, nfl2k5_pass_protection_code as assembly,
)

image = Path(sys.argv[1])
payload = mod_build._xbe_bytes(image)
xbe = nfl2k5_cave_oracle.XbeImage(payload)

start_name, start_va, start_retail, start_label = nfl2k5_pass_protection.START_HOOK
start_raw = xbe.read(start_va, 4)
start_target = struct.unpack("<I", start_raw)[0]
bonus_va = start_target + assembly.LABELS[start_label]
# The owner's code lives in the appended allocation pool, whose VAs do not map through XbeImage; the allocator's own
# rows carry the file offset, so the constant is read straight out of the payload.
from mod_editor.core import nfl2k5_xbe_space as space  # noqa: E402
rows = [row for row in space._scale_allocations(space._validate(payload)[2])
        if row["owner"] == nfl2k5_pass_protection.OWNER and row["kind"] == "code"]
bonus = struct.unpack("<f", payload[rows[0]["raw"] + assembly.LABELS[start_label]:][:4])[0] if rows else None

report = {
    "disc": str(image),
    "disc_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
    "xbe_sha256": hashlib.sha256(payload).hexdigest(),
    "owners": {
        "cpu_qb_reads": nfl2k5_cpu_qb_reads.read_settings(payload),
        "cpu_passer_iq": nfl2k5_cpu_passer_iq.status(payload),
        "db_ball_play": nfl2k5_db_ball_play.status(payload),
        "pass_protection": nfl2k5_pass_protection.status(payload),
        "cpu_scrambles": nfl2k5_cpu_scrambles.status(payload),
    },
    "branch_constants": {
        "ZONE_Y": nfl2k5_cpu_qb_reads.ZONE_Y,
        "TIER_THRESHOLD_Y": nfl2k5_cpu_qb_reads.TIER_THRESHOLD_Y,
        "DWELL_Y": nfl2k5_cpu_passer_iq.DWELL_Y,
        "PASS_START_BONUS": nfl2k5_pass_protection.START_BONUS,
        "DEFENDER_BEARING": None,
    },
    "i38_start_bonus": {
        "operand_va": hex(start_va),
        "retail_operand": start_retail.hex(),
        "operand_now": start_raw.hex(),
        "points_at": hex(bonus_va),
        "float": bonus if 0.0 < bonus < 1.0 else None,
        "float_note": "read through XbeImage at a pool VA; only reported when it is a plausible 0..1 constant" if not (0.0 < bonus < 1.0) else "plausible 0..1 constant",
        "state": nfl2k5_pass_protection.start_bonus_state(payload),
    },
}
print(json.dumps(report, indent=1))
