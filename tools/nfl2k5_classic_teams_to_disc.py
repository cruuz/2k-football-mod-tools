#!/usr/bin/env python3
"""Put this tree's newer classic teams (2005-2025) into a finished disc that already carries them.

    python3 tools/nfl2k5_classic_teams_to_disc.py DISC.iso RETAIL.iso [--dry-run]

Uses the build's own compile_files and archive writer, in place: give it a copy. A man who is already on the disc keeps the
photo, helmet and face mask later build steps gave him, and the team keeps its coach and the
years of its uniforms. Only the teams whose names or depth chart differ are written.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mod_editor.core import nfl2k5_classic_teams as ct  # noqa: E402
from mod_editor.core import nfl2k5_coach_staff as staff  # noqa: E402
from mod_editor.core import nfl2k5_espn25_rosters as rosters  # noqa: E402
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_historic_teams_quick_game as h1  # noqa: E402
from mod_editor.core import nfl2k5_music_archive as archive  # noqa: E402
from mod_editor.core import nfl2k5_position_pools as pools  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402

LATER = ('photo_id', 'helmet', 'face_mask')
KIT_YEARS, KITS = 0x15A, 14 * 4  # first and last year of each uniform, in the team record


def carry(now, new):
    """The new file with the coach, and LATER for everybody who is in both, taken from the disc's file."""
    body, before = bytearray(new[32:]), rr.RosterDocument(now[32:])
    have = {(p.first, p.last, p.record.values['jersey']): p.record.values for p in before.players}
    at, was = ct._team_offset(new) + KIT_YEARS - 32, ct._team_offset(now) + KIT_YEARS
    body[at:at + KITS] = now[was:was + KITS]
    here, there = rr.RosterDocument(bytes(body)).teams[0].coach_offset, before.teams[0].coach_offset
    body[here + staff.CONTENT_START:here + staff.RECORD_SIZE] = now[32 + there + staff.CONTENT_START:32 + there + staff.RECORD_SIZE]
    for p in rr.RosterDocument(bytes(body)).players:
        old = have.get((p.first, p.last, p.record.values['jersey']))
        if old:
            record = rr.PlayerRecord.decode(bytes(body[p.offset:p.offset + rr.PLAYER_SIZE]))
            record.values.update({k: old[k] for k in LATER})
            body[p.offset:p.offset + rr.PLAYER_SIZE] = record.encode()
    return new[:32] + bytes(body)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc', type=Path)
    ap.add_argument('retail', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    data, payload = ct.Data.load(), rosters.read_xbe(args.disc)
    ct.require(ct.xbe_status(payload) == 'applied', 'this disc was built without the newer classic teams')
    main_rost, templates, spares, has_kit, present = ct._inputs(args.disc, args.retail, data)
    files, _ = ct.compile_files(main_rost, templates, data, spares=spares, has_kit=has_kit, one_pool=pools.status(payload) == 'applied',
                                prefix='HTS-' if h1.season_routing_status(payload) else '')
    ct.require(present == {name for name, _raw in files}, 'this disc carries other classic teams')
    edits, names = {}, {}
    with archive.Disc(args.disc, descriptors=()) as disc:
        target = hs.Target(disc)
        for name, raw in files:
            now = target.get(name)
            new = carry(now, raw)
            if new != now:
                edits[target.outer(name)], names[target.outer(name)] = new, name
    print(json.dumps(dict(changed=len(edits), entries={str(k): names[k] for k in sorted(names)})))
    if edits and not args.dry_run:
        receipt = hs.rewrite_archive(args.disc, edits, [])
        print(json.dumps(dict(image_growth=receipt['image_growth'], edited=len(receipt['edited_outers']))))
        with archive.Disc(args.disc, descriptors=()) as disc:
            target = hs.Target(disc)
            ct.require(all(target.get(names[k]) == raw for k, raw in edits.items()), 'read-back failed')
        print('status applied')


if __name__ == '__main__':
    main()
