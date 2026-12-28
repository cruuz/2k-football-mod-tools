"""Run tools/ratings_v2 on the current roster twice: as shipped (2024+2025) and with 2026 (weeks 1-15) weighted highest.
usage: run_model.py STEP   (features | reference | honors | rate)"""
import csv, gzip, json, os, sys, time
from pathlib import Path
ROOT = Path(__import__('os').environ.get('B81_WORK', '.')) / 'beta81-feedback-1222/rosters'      # B81_WORK: the folder of the job's inputs
sys.path[:0] = [str(ROOT / 'wt/tools/ratings_v2'), str(ROOT / 'wt')]
import common
from common import CFG, rr
CFG.update(nflverse=str(ROOT / 'sources/nflverse_v2'), work=str(ROOT / 'work/rv2/data'), retail=os.environ['NFL2K5_RETAIL_XISO'])
step = sys.argv[1]
if step == 'features':
    import features
    plain = common.read_csv
    def read_csv(path):
        if not Path(path).exists():
            print('missing, treated as empty:', Path(path).name)
            return []
        return plain(path)
    features.read_csv = read_csv
    pfr2gsis, gsis = features.id_maps()
    for season in (2024, 2025, 2026):
        F, team_pp = features.season_features(season, pfr2gsis)
        for kind in ('def', 'pass', 'rec', 'rush'):
            for g, row in features.pfr_season(kind, season, pfr2gsis).items():
                F[g]['pfr_' + kind] = row
        for kind in ('passing', 'receiving', 'rushing'):
            for g, row in features.ngs_season(kind, season).items():
                F[g]['ngs_' + kind] = row
        out = {g: {k: dict(v) for k, v in groups.items()} for g, groups in F.items()}
        json.dump({'season': season, 'players': out, 'team_pressure': {t: dict(v) for t, v in team_pp.items()}},
                  open(common.work(f'features_{season}.json'), 'w'))
        print(season, len(out), 'players', flush=True)
elif step == 'reference':
    import reference
    reference.build()
elif step == 'honors':
    import honors
    honors.fetch(); honors.main()
elif step == 'rate':
    import model
    from mod_editor.core.nfl2k5_ratings_model import name_key
    doc = rr.RosterDocument((ROOT / 'work/c_128.body').read_bytes(), scheme='one_pool', reference_year=2026, modern_ir=True)
    nv = common.read_csv(ROOT / 'sources/roster_2026.csv')
    people = common.read_csv(common.nfl('players.csv.gz'))
    by_birth, by_club = {}, {}
    for r in people:
        by_birth[name_key(r['display_name']), r.get('birth_date', '')[:10]] = r['gsis_id']
    for r in nv:
        by_birth[name_key(r['full_name']), r.get('birth_date', '')[:10]] = r['gsis_id']
        by_club[name_key(r['full_name']), r['team']] = r['gsis_id']
    years = {r['gsis_id']: r.get('years_exp') for r in nv}
    exp = {r['gsis_id']: r.get('years_of_experience') for r in people}
    rows, missing = [], []
    for team in doc.teams[:32]:
        for p in doc.team_players(team.index):
            v = p.record.values
            born = '%04d-%02d-%02d' % (p.record.birth_year, v['birth_month'], v['birth_day'])
            key = name_key(p.first + ' ' + p.last)
            g = by_birth.get((key, born)) or by_club.get((key, team.abbreviation))
            if not g:
                missing.append(f'{p.display} {team.abbreviation}')
                continue
            rows.append(dict(pool='primary', index=p.index, gsis_id=g, source_name=p.first + ' ' + p.last,
                             source_birth_date=born, source_years_exp=years.get(g) or exp.get(g) or 0,
                             team_document=f'/teams/{team.abbreviation}/x'))
    print('rows', len(rows), 'no gsis', len(missing), missing[:8])
    draft = {}
    for r in people:
        try:
            draft[r['gsis_id']] = int(float(r['draft_pick']))
        except (TypeError, ValueError, KeyError):
            draft[r['gsis_id']] = None
    by = {(p.pool, p.index): p for p in doc.players}
    out = {}
    for label, weights in (('before', {2025: 1.0, 2024: 0.5}), ('with2026', {2026: 1.6, 2025: 0.8, 2024: 0.4})):
        t = time.time()
        model.W = weights
        D = model.Data(())
        players = model.build_players(D, rows, doc, by)
        model.rate_all(D, players, draft)
        out[label] = {p['index']: p['ratings'] for p in players}
        print(label, len(players), round(time.time() - t), 's', flush=True)
    games = {g: (x.get('stats') or {}).get('games', 0) for g, x in
             json.load(open(common.work('features_2026.json')))['players'].items()}
    out['games2026'] = {r['index']: games.get(r['gsis_id'], 0) for r in rows}
    out['gsis'] = {r['index']: r['gsis_id'] for r in rows}
    json.dump(out, open(ROOT / 'work/rv2/model.json', 'w'))
