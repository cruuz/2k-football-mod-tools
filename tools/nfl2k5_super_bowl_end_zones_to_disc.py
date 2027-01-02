#!/usr/bin/env python3
"""Give the Super Bowl stadiums of a finished disc the clubs' whole end zone pictures.

    python3 tools/nfl2k5_super_bowl_end_zones_to_disc.py DISC.iso [--dry-run]

For a disc built before the repair in nfl2k5_espn25_fields: the same change with the build's own writer, so every file comes
out as a new build writes it. In place: give it a copy. Full and Lite, with or without the Redskins option.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mod_editor.core import nfl2k5_espn25_fields as fields  # noqa: E402
from mod_editor.core import nfl2k5_historic_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_modern_metlife as metlife  # noqa: E402
from mod_editor.core import nfl2k5_music_archive as archive  # noqa: E402
from mod_editor.core import nfl2k5_super_bowl_hosts as hosts  # noqa: E402


def repaired(bundle):
    """The stadium file with whole end zone panels (the file itself when they are whole already)."""
    chunk, rec, decoded = fields._field_chunk(bundle)
    out = bytearray(decoded)
    ranges = fields._whole_end_zones(out, rec)
    if not ranges:
        return bundle
    span, _ = fields._seal_field(bundle, chunk, rec, decoded, out, [], ranges)
    return bundle[:chunk.offset] + span + bundle[chunk.offset + len(metlife.scene_span(bundle, chunk)):]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    edits, rows = {}, []
    with archive.Disc(args.disc, descriptors=()) as disc:
        target = hs.Target(disc)
        for host in hosts.HOSTS + hosts.LATER_HOSTS:
            for variant in hosts.VARIANTS:
                name = f"{host['code']}{variant}.iff"
                if not target.has(name):
                    continue
                now = target.get(name)
                new = repaired(now)
                if new != now:
                    edits[target.outer(name)] = new
                    rows.append(dict(name=name, entry=target.outer(name), size=[len(now), len(new)], before=hashlib.sha256(now).hexdigest(),
                                     after=hashlib.sha256(new).hexdigest()))
    print(json.dumps(dict(changed=len(rows), files=rows)))
    if edits and not args.dry_run:
        receipt = hs.rewrite_archive(args.disc, edits, [])
        print(json.dumps(dict(image_growth=receipt['image_growth'], edited=len(receipt['edited_outers']))))
        with archive.Disc(args.disc, descriptors=()) as disc:
            target = hs.Target(disc)
            fields.require(all(target.get(r['name']) == edits[r['entry']] for r in rows), 'read-back failed')
        print('status applied')


if __name__ == '__main__':
    main()
