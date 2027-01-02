#!/usr/bin/env python3
"""Who stands first on a classic team: the man who started most games that season.

The season article names no starters for most of the 75 teams, so the roster step before this one fell back to the
original game's row and then to the alphabet: Steve Bono stood ahead of Joe Montana. It also left out everybody the
article lists as hurt at the end of the season: no Phil Simms in 1990, no Steve Grogan in 1985.

Rules, the same for every team, no team by hand:
1. Everybody with four or more starts is on the team.
2. A starter plays the position the season's starts give him.
   Where he started at two, he stands where the eleven with most starts comes out.
3. Order at a position: starts, then games, then the order he had. Two men level on starts: the one who started the
   season's last game (LAST_GAME, sourced). The teams are seasons, not single games; a Moment has its own line-up.
4. The original game's rows carry invented numbers, so a number match says little: the row that wears Bono's 13 is the
   original's first quarterback. The original's first row at a position now belongs to the first man there.

Games and starts: ht/evidence/season_starts.json (evidence, not part of the product).
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'tools'))
from mod_editor.core import nfl2k5_historic_rosters as h  # noqa: E402
from mod_editor.core import nfl2k5_roster_records as rr  # noqa: E402
from nfl2k5_historic_rosters_build import norm  # noqa: E402

STARTS, AUDIT = ROOT/'ht/evidence/season_starts.json', ROOT/'ht/evidence/retail_audit.json'
LEAST = 4
FIRST = dict(QB=1, HB=1, FB=1, WR=2, TE=1, C=1, G=2, T=2, DE=2, DT=2, ILB=2, OLB=2, CB=2, FS=1, SS=1, K=1, P=1)
MINIMUM = dict(QB=1, HB=1, FB=1, WR=2, TE=1, C=1, G=2, T=2, DE=2, DT=1, ILB=1, OLB=2, CB=2, FS=1, SS=1, K=1, P=1)
PAIRED = {'T', 'G', 'DE', 'DT', 'OLB', 'ILB', 'CB', 'WR'}
ROLES = dict(QB='QB', HB='HB', RB='HB', LH='HB', RH='HB', LOH='HB', ROH='HB', FB='FB', WR='WR', FL='WR', SE='WR', TE='TE', HBK='TE',
             C='C', LOG='G', ROG='G', OG='G', LOT='T', ROT='T', OT='T', LDE='DE', RDE='DE', DE='DE', LDT='DT', RDT='DT', DT='DT',
             NT='DT', MG='DT', UT='DT', LCB='CB', RCB='CB', CB='CB', LDH='CB', RDH='CB', SS='SS', LS='SS', FS='FS', RS='FS', S='FS',
             WS='FS', MLB='ILB', LILB='ILB', RILB='ILB', ILB='ILB', LLB='OLB', RLB='OLB', LOLB='OLB', ROLB='OLB', WLB='OLB',
             SLB='OLB', LB='OLB', K='K', P='P')
LOOSE = {'LS': ('SS', 'FS'), 'RS': ('SS', 'FS'), 'S': ('SS', 'FS'), 'WS': ('SS', 'FS'), 'LB': ('OLB', 'ILB'), 'HBK': ('TE', 'FB')}
NEAR = dict(FB=('HB', 'TE'), HB=('FB',), ILB=('OLB',), OLB=('ILB', 'DE'), DT=('DE',), DE=('DT', 'OLB'), FS=('SS', 'CB'), SS=('FS', 'CB'),
            CB=('FS', 'SS'), TE=('WR', 'FB'), WR=('HB', 'CB'), G=('T', 'C'), T=('G',), C=('G',))
SWAP = dict(DE=('DT', 'OLB'), DT=('DE',), OLB=('ILB', 'DE'), ILB=('OLB',), G=('T', 'C'), T=('G',), C=('G',), CB=('FS', 'SS'), FS=('CB',), SS=('CB',))
# Level on starts: who started the season's last game.
LAST_GAME = {"Ravens '00": ('Trent Dilfer', 'https://en.wikipedia.org/wiki/List_of_Baltimore_Ravens_starting_quarterbacks')}


def key(name):
    return re.sub(r'(jr|sr|iii|ii)$', '', norm(name))


def citation(label, **kw):
    return dict(label=label, **kw)


def season(people, page):
    """{person: (games, starts, position, source row)}: same name, else same number and last name."""
    named = {}
    for p in people:
        for n in {key(re.sub(r'\s*\(.*\)$', '', n)) for n in p['aliases'] + [p['name']]}:
            named.setdefault(n, []).append(p)

    def by_name(row):                                   # two men of one name (Bob Smith twice, Lions '53): the number decides
        men = named.get(key(row[0]), [])
        return next((p['name'] for p in men if p['jersey'] == row[1]), None) or (men[0]['name'] if len(men) == 1 else None)

    by_number = {(p['jersey'], key(p['name'].rsplit(' ', 1)[-1])): p['name'] for p in people if p['jersey'] is not None}
    found, left = {}, []
    for row in page['players']:
        name = by_name(row) or by_number.get((row[1], key(row[0].rsplit(' ', 1)[-1])))
        if name is None:
            left.append(row)
        elif name not in found or row[6] > found[name][1]:
            found[name] = (row[5], row[6], row[2], row)
    return found, left


def chain(slot):
    k = min(slot['depth_rank'], slot['depth_side']) if slot['position'] in PAIRED else slot['depth_rank']
    return k, slot['depth_rank'] != k, slot['slot']


def person(p, url, row=None):
    """A player of the season who was left out: the same fields every other row has."""
    src = [dict(s, label='PROVED OFFLINE') for s in p['sources']]
    name = re.sub(r'\s*\(.*\)$', '', p.get('display_name') or p['name'])
    fields = {'player': citation('PROVED OFFLINE', sources=src),
              'membership': citation('PROVED OFFLINE', sources=src, scope='Four or more starts that season')}
    for field in ('jersey', 'height', 'weight'):
        fields[field] = citation('PROVED OFFLINE', sources=src, method='season source') if p[field] is not None else None
    return dict(player=p['name'], display_source_name=name, aliases=sorted(set(p['aliases'])), pfr_id=None, jersey=p['jersey'],
                special_roles=[], allowed_positions=list(p['positions']), starter=False, fields=fields, sources=p['sources'],
                blockers=[], retail_slot=None, disagreements=[], height=p['height'], weight=p['weight'], position=None)


def order_team(team, audit, page, everybody):
    url, rows = page['url'], [dict(r, fields=dict(r['fields'])) for r in team['players']]
    known = {r['player'] for r in rows}
    people = {p['name']: p for p in audit['people']}
    pool = [dict(name=r['player'], aliases=r['aliases'], jersey=r['jersey']) for r in rows] + \
           [p for p in audit['people'] if p['name'] not in known and not {key(n) for n in p['aliases']} &
            {key(n) for r in rows for n in r['aliases'] + [r['player']]}]
    found, left = season(pool, page)
    for p in pool[len(rows):]:
        if found.get(p['name'], (0, 0))[1] >= LEAST:
            rows.append(person(people[p['name']], url))
    for row in left:                                    # started, but in none of our sources
        if row[6] >= LEAST:
            feet = row[3].split('-')
            p = dict(name=row[0], aliases=[row[0]], jersey=row[1], positions=[ROLES.get(row[2].split('-')[0], 'HB')],
                     height=int(feet[0])*12+int(feet[1]) if len(feet) == 2 else None, weight=row[4],
                     sources=[dict(url=url, kind='season_starts')])
            rows.append(person(p, url)); found[row[0]] = (row[5], row[6], row[2], row)
    games = lambda r: found.get(r['player'], (0, 0, '', None))
    cite = [dict(url=url, kind='season_starts', label='PROVED OFFLINE')]
    before = {r['player']: r['position'] for r in rows}
    for r in rows:
        gp, gs, text, _ = games(r)
        role = text.split('-')[0]
        pos = ROLES.get(role) if gs else None
        if pos and role in LOOSE and r['position'] in LOOSE[role]:
            pos = r['position']
        if pos is None:
            pos = r['position'] or next(iter(r['allowed_positions']), None) or ROLES.get(role)
        if pos != r['position']:
            r['fields']['position'] = citation('PROVED OFFLINE', sources=cite, method='position of his starts that season',
                                               source_position=text, previous=r['position'])
        r['position'] = pos
    rank = lambda r: (-games(r)[1], -games(r)[0])
    at = lambda pos: sorted((r for r in rows if r['position'] == pos), key=rank)
    def move(r, pos, why):
        r['fields']['position'] = citation('INFERRED', sources=cite, method=why, previous=r['position'],
                                           source_position=games(r)[2])
        r['position'] = pos

    # A kicker or punter who started elsewhere plays there: Blanda and Van Brocklin were quarterbacks. The running game
    # finds both by position, and a team without a kicker lets its punter kick. So a backup carries the punter's position
    # and both men's kicking values. The roster's kicker byte still names the real one; it needs the first at a position.
    for r in rows:
        if 'K' in r['special_roles'] and r['position'] != 'K' and at(r['position'])[0] is not r:
            move(r, 'K', 'kicker, and not first at the position he also played')
    # Two starting runners named only "RB": five pounds heavier is the fullback, otherwise the one with fewer carries.
    backs, full, carries = at('HB')[:2], at('FB'), lambda r: games(r)[3][7] if games(r)[3] else 0
    if len(backs) > 1 and games(backs[1])[1] >= 8 and (not full or games(full[0])[1] < LEAST):
        weight = lambda r: games(r)[3][4] or r['weight'] or 0       # both from the same page
        light, heavy = sorted(backs, key=weight)
        move(heavy if weight(heavy)-weight(light) >= 5 else min(backs, key=carries), 'FB',
             'second starting runner: the heavier by five pounds, otherwise fewer carries')
    elif backs and full and games(backs[0])[3] and carries(backs[0])*5 < carries(full[0]):
        why = 'the runner with five times the carries stands at halfback'      # Eddie George, called FB by the source
        move(full[0], 'HB', why); move(backs[0], 'FB', why)
    safeties = sorted((r for r in rows if r['position'] in ('FS', 'SS')), key=rank)[:2]
    if len(safeties) == 2 and safeties[0]['position'] == safeties[1]['position']:
        other = 'SS' if safeties[0]['position'] == 'FS' else 'FS'
        says = lambda r: other in [ROLES.get(x) for x in games(r)[2].split('-')]
        move(next((r for r in safeties if says(r)), safeties[1]), other, 'the two starting safeties stand side by side')
    for pos, least in MINIMUM.items():                  # the play books need every position
        if pos == 'K' and any('K' in r['special_roles'] for r in rows):
            continue
        while len(at(pos)) < least:
            spare = [r for r in rows if r['position'] != pos and 'K' not in r['special_roles'] and
                     len(at(r['position'])) > MINIMUM[r['position']]]
            fits = lambda r: before[r['player']] == pos or pos in r['allowed_positions']
            first = lambda r: games(r)[1] and r in at(r['position'])[:FIRST[r['position']]]
            lineman = lambda r: pos == 'P' and r['position'] in ('C', 'G', 'T', 'DE', 'DT')
            # never a starter; then who has played it, the neighbor position, and for the punter the man we miss least
            move(min(spare, key=lambda r: (bool(first(r)), not fits(r), before[r['player']] != pos, r['position'] == 'QB',
                                           r['position'] not in NEAR.get(pos, ()), r['player'] not in found, lineman(r),
                                           games(r)[1] if pos == 'P' else -games(r)[1], games(r)[0], r['player'])),
                 pos, 'the play books need this position')
    # A starter who also started next door makes room for a third man with more starts than the one next door: Hampton
    # moved to end when Perry started at tackle. In the secondary only for three starts more.
    for _ in range(4):
        best = None
        for pos, others in SWAP.items():
            line, n = at(pos), FIRST[pos]
            if len(line) <= n or games(line[n])[1] < LEAST:
                continue
            for r in line[:n]:
                for other in set(others) & {ROLES.get(x) for x in games(r)[2].split('-')}:
                    gain = games(line[n])[1]-games(at(other)[:FIRST[other]][-1])[1]
                    if gain >= (3 if pos in ('CB', 'FS', 'SS') else 1) and (best is None or gain > best[0]):
                        best = gain, r, other
        if best is None:
            break
        move(best[1], best[2], 'he also started there, and the man behind him started more than the one there')
    assert not (few := [r['player'] for r in rows if r['position'] not in rr.POSITIONS]), (team['name'], few)
    # the original game's rows, by number only where name, number and position agree
    slots = [s for s in audit['slots']]
    match = {s['candidates'][0]: s for s in slots if s['match'] == 'unique_number_position' and len(s['candidates']) == 1}
    last = LAST_GAME.get(team['name'])
    out = []
    for pos in rr.POSITIONS:
        men = sorted((r for r in rows if r['position'] == pos),
                     key=lambda r: rank(r) + (not (last and r['player'] == last[0]), match.get(r['player'], {}).get('slot', 1000), key(r['player']))
                     if not last else (-games(r)[1], r['player'] != last[0], -games(r)[0], match.get(r['player'], {}).get('slot', 1000), key(r['player'])))
        line = sorted((s for s in slots if s['position'] == pos), key=chain)
        n = FIRST.get(pos, 1)
        first, rest = line[:n], line[n:]
        own = lambda r, where: next((s for s in where if s is match.get(r['player'])), None)
        take = {}
        for group, where in ((men[:n], first), (men[n:], rest)):
            for r in group:
                take[r['player']] = own(r, where)
            used = [s['slot'] for s in take.values() if s]
            if group is not men[n:] and where is first:
                spare = [s for s in first if s['slot'] not in used]
                for r in group:
                    if take[r['player']] is None and spare:
                        take[r['player']] = spare.pop(0)
        for depth, r in enumerate(men, 1):
            gp, gs, text, _ = games(r); slot = take[r['player']]
            r['starter'] = bool(depth <= n and gs)
            if slot:
                r['ratings'] = slot['ratings']
                r['ratings_basis'] = citation('INFERRED', retail_slot=slot['slot'], retail_sha256=team['retail_sha256'],
                    method="the original game's row for this place in the line-up" if depth <= n and slot is not match.get(r['player'])
                    else 'retail same number, position and place in the line-up')
            else:
                r['ratings'], r['ratings_basis'] = h.era_ratings(everybody, team['season'], pos, r['starter'] or gs >= 8)
            if pos == 'P' and depth == 1 and 'P' not in r['special_roles'] and not any(x['position'] == 'K' for x in rows):
                foot = next(x for x in sorted(slots, key=chain) if x['position'] == 'K')['ratings']
                r['ratings'] = dict(r['ratings'], **{k: max(foot[k], r['ratings'][k]) for k in ('kick_power', 'kick_accuracy')})
            r['retail_slot'] = slot['slot'] if slot else None
            r['retail_rating_preserved'] = bool(slot)
            r['depth'], r['slot'] = depth, len(out)
            r['fields']['ratings'] = r['ratings_basis']
            r['fields']['depth'] = citation('PROVED OFFLINE' if gp else 'DESIGN', method='starts that season, then games', games=gp, starts=gs,
                                            **({'sources': cite} if gp else {}))
            if len(games(r)[3] or ()) > 8:
                r['fields']['depth'].update(label='INFERRED', note=games(r)[3][8])
            if last and r['player'] == last[0]:
                r['fields']['depth']['level_on_starts'] = dict(method="started the season's last game", url=last[1])
            finish(r, team, audit, {x['jersey'] for x in rows if x['jersey'] is not None})
            out.append(r)
    names = {key(n) for r in out for n in r['aliases'] + [r['player']]}
    return dict(team, players=out, omitted=[o for o in team['omitted'] if key(o['player']) not in names])


def finish(r, team, audit, used):
    """Size, number, printed name and template of a row, as the roster step before this one writes them."""
    if r['jersey'] is None:
        r['jersey'] = next(n for n in range(1, 100) if n not in used)
        r['fields']['jersey'] = citation('DESIGN', method='first free number', source_absent=True)
    for field in ('height', 'weight'):
        if r[field] is None:
            r[field] = round(statistics.median([s[field] for s in audit['slots'] if s['position'] == r['position']] or [s[field] for s in audit['slots']]))
            r['fields'][field] = citation('DESIGN', method='same-team retail position median; no sourced measurement')
    r['weight'] = max(150, min(405, r['weight']))
    if 'first' not in r:
        name = re.sub(r'\s+(Jr\.?|Sr\.?|II|III)$', '', r['display_source_name'])
        r['first'], r['last'] = name.rsplit(' ', 1)
        if len(r['last']) > 15:
            r['last'] = r['last'].replace('-', '')
        rr.validate_name(r['first']); rr.validate_name(r['last'])
        r['fields']['display_name'] = citation('PROVED OFFLINE', sources=r['fields']['player']['sources'], method='source spelling')
        r['fields']['equipment'] = citation('DESIGN', method='hm-compatible same-position equipment; Standard shell and masks 0..11')
    part = re.fullmatch(r'(.+) (Van|van|Von|von|Del|Den|St\.)', r['first'])
    if part:                                            # "Norm Van / Brocklin": the game shows the last name alone
        r['first'], r['last'] = part[1], f"{part[2]} {r['last']}"
        rr.validate_name(r['last'])
    r['fields']['game_template'] = citation('DESIGN', method='Remaining game-only fields inherited from the retail row or the first same-position '
        'retail row; not historical biography or appearance', retail_slot=r['retail_slot'], retail_sha256=team['retail_sha256'])


def apply_starts(manifest, audit=None, starts=None):
    audit = audit or json.loads(AUDIT.read_text(encoding='utf-8'))
    starts = starts or json.loads(STARTS.read_text(encoding='utf-8'))
    by_file = {t['filename']: t for t in audit['teams']}
    teams = [order_team(t, by_file[t['filename']], starts['teams'][t['name']], audit['teams']) for t in manifest['teams']]
    return dict(manifest, teams=teams, selection='Active season-article snapshot and everybody with four or more starts; '
                'order by starts that season; omitted source-union members listed per team')


def main():
    path = h.DATA_DIR/'manifest.json'
    done = apply_starts(json.loads(path.read_text(encoding='utf-8')))
    path.write_text(json.dumps(done, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    n = Counter(len(t['players']) for t in done['teams'])
    print(len(done['teams']), 'teams,', sum(k*v for k, v in n.items()), 'players, per team', min(n), 'to', max(n))


if __name__ == '__main__':
    main()
