#!/usr/bin/env python3
"""The newer classic teams: nobody who started at least four games that season is missing (2027-01-02).

Their 53 men are one week's roster, so a starter who was hurt or gone by then was left out. This step runs on the finished
files of tools/nfl2k5_classic_teams_build.py and can run again without changing anything:

- a man with four or more starts joins; for each one the man with the fewest starts, then games (playoffs count), at a
  position with more men than it needs leaves. Never a kicker, punter, long snapper or returner, never a man with four starts;
- where somebody joins, the men with the most starts stand first at that position. Starters keep their side.

The newcomers' rows come from the same roster files and ratings model as everybody else (ht/evidence/classic_teams_starts.json).
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/nfl2k5_classic_teams'
EVIDENCE = ROOT / 'ht/evidence/classic_teams_starts.json'
LEAST = 4
ORDER = ('QB', 'HB', 'FB', 'WR', 'TE', 'T', 'G', 'C', 'DE', 'DT', 'OLB', 'ILB', 'CB', 'FS', 'SS', 'K', 'P')
FIRST = dict(WR=2, T=2, G=2, DE=2, DT=2, OLB=2, ILB=2, CB=2)
# What a position keeps when somebody leaves: its starters and at least one more.
NEED = dict(QB=2, HB=2, FB=1, WR=4, TE=2, T=3, G=3, C=1, DE=3, DT=3, OLB=3, ILB=3, CB=4, FS=1, SS=1, K=1, P=1)


def arrange(group, starts, first):
    """The men with the most starts first. A starter who stays one keeps his place, so left and right stay as they were."""
    best = sorted(group, key=lambda p: -starts(p))                          # stable: equal starts keep their order
    top = best[:first]
    places = [p if any(p is q for q in top) else None for p in group[:first]]
    rest = [p for p in top if not any(p is q for q in places)]
    return [p or rest.pop(0) for p in places] + best[first:]


def apply_team(rows, people, looks, team):
    """One team: lists of CSV rows, manifest players and looks in the same order; returns the three lists again."""
    men = [dict(row=dict(r), person=dict(p), look=look) for r, p, look in zip(rows, people, looks)]
    starts = {name: s for name, (_g, s) in team['starts'].items()}
    gone = {o['source_name'] for o in team['out']}
    have = {m['person']['source_name'] for m in men}
    men = [m for m in men if m['person']['source_name'] not in gone]
    for new in team['in']:
        if new['source_name'] not in have:
            men.append(dict(row=dict(new['row']), person=dict(new['person'], source_name=new['source_name']), look=new['look']))
    joined = {m['row']['position'] for m in men if m['person']['source_name'] in {n['source_name'] for n in team['in']}}
    out = []
    for position in ORDER:
        group = sorted((m for m in men if m['row']['position'] == position), key=lambda m: int(m['row']['depth']))
        if position in joined:
            group = arrange(group, lambda m: starts.get(m['person']['source_name'], 0), FIRST.get(position, 1))
        for depth, m in enumerate(group, 1):
            m['row']['depth'] = str(depth)
        out += group
    for i, m in enumerate(out):
        m['row']['index'] = str(i)
        m['person']['index'] = i
    return [m['row'] for m in out], [m['person'] for m in out], [m['look'] for m in out]


def apply(files, evidence=None):
    """{file name: bytes} of the data folder in, the changed files out."""
    sys.path[:0] = [p for p in (str(ROOT), str(ROOT / 'tools')) if p not in sys.path]
    import nfl2k5_espn25_more_moments_build as build
    evidence = evidence or json.loads(EVIDENCE.read_text(encoding='utf-8'))
    manifest, appearance = json.loads(files['manifest.json']), json.loads(files['appearance.json'])
    out = {}
    for key, team in evidence['teams'].items():
        if not team['in']:
            continue
        rows = list(csv.DictReader(io.StringIO(files[f'{key}.csv'].decode('utf-8'))))
        info = manifest['teams'][key]
        new, info['players'], appearance['teams'][key] = apply_team(rows, info['players'], appearance['teams'][key], team)
        text = io.StringIO()
        writer = csv.DictWriter(text, list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(new)
        out[f'{key}.csv'] = text.getvalue().encode('utf-8')
        info['csv_sha256'] = hashlib.sha256(out[f'{key}.csv']).hexdigest()
        info['jerseys_from_pbp'] = sum(p['jersey_source'] == 'pbp' for p in info['players'])
        info['speed_sources'] = dict(sorted(collections.Counter(build.speed_source(p['ratings_basis']) for p in info['players']).items()))
        info['season_starters'] = {'source': team['url'], 'rule': f'{LEAST} or more starts that season',
                                   'in': [n['source_name'] for n in team['in']], 'out': [o['source_name'] for o in team['out']]}
    out['manifest.json'] = (build.compact_json(manifest) + '\n').encode()
    out['appearance.json'] = (json.dumps(appearance, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    return {name: data for name, data in out.items() if files[name] != data}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data', type=Path, default=DATA)
    args = parser.parse_args()
    changed = apply({p.name: p.read_bytes() for p in args.data.iterdir() if p.suffix in ('.csv', '.json')})
    for name, data in changed.items():
        (args.data / name).write_bytes(data)
    print(f'{len(changed)} files changed: {" ".join(sorted(changed))}')


if __name__ == '__main__':
    main()
