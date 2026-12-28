"""Release check: does a finished disc carry the roster's face masks? Run on the recommended build, 128 and 64 MB.

    python3 tools/b81/b81_face_mask_gate.py DISC ROSTER_EDITS

Exit 1 when any listed man has another mask (for one: Modern helmets was off), so the release stops."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mod_editor.core import nfl2k5_roster_records as rr, nfl2k5_roster_refresh as refresh  # noqa: E402


def main(argv):
    disc, edits = argv
    plan = rr.read_edits(Path(edits))["roster_refresh"]
    listed = len((plan.get("face_masks") or {}).get("rows", ()))
    document = (rr.RosterDocument(Path(disc).read_bytes(), scheme="one_pool", reference_year=2026, modern_ir=True)
                if disc.endswith(".body") else rr.load_image(disc))     # .body: a main roster written out on its own
    misses = refresh.face_mask_misses(document.players, plan)
    print(f"face masks: {listed - len(misses)} of {listed} on the disc")
    for row in misses[:10]:
        print("  MISSING", row)
    return 0 if listed and not misses else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
