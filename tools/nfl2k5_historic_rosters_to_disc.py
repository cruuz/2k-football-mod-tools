#!/usr/bin/env python3
"""Put this tree's classic rosters into a disc that already carries the 75 season teams.

    python3 tools/nfl2k5_historic_rosters_to_disc.py DISC.iso [--dry-run]

Uses the build's own compile_team and archive writer, so the result equals a new build's entries byte for byte. Works in
place: give it a copy. Nothing but the HTS- entries changes; --dry-run only lists them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mod_editor.core import nfl2k5_historic_rosters as h  # noqa: E402
from mod_editor.core import nfl2k5_historic_styles as styles  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    edits, names = {}, {}
    with rr._outer_image()(args.disc) as archive:
        ids = {e.name_id: e.index for e in archive.entries}
        for team in h.require_build_ready()['teams']:
            at = ids.get(styles.name_id(team['alias']))
            h.require(at is not None, f"{team['alias']} is not on this disc: it was built without the season teams")
            new = h.compile_team(archive.read_entry(team['outer']), team)
            if archive.read_entry(at) != new:
                edits[at], names[at] = new, team['alias']
    print(json.dumps(dict(changed=len(edits), entries={str(k): names[k] for k in sorted(names)}), indent=None))
    if edits and not args.dry_run:
        receipt = styles.rewrite_archive(args.disc, edits, [])
        print(json.dumps(dict(image_growth=receipt['image_growth'], edited=len(receipt['edited_outers']))))
    if not args.dry_run:
        status = h.image_status(args.disc)
        print('status', status)
        return 0 if status == 'applied' else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
