"""model.json (before / with 2026) -> the season's change per player, at most 4 game-overall points (rookies 8)."""
import csv,json,os,sys
from pathlib import Path
ROOT = Path(os.environ.get('B81_ROSTER_WORK') or Path.cwd())  # the folder with sources/, work/ and wt/
sys.path[:0]=[str(ROOT/'wt'),str(ROOT/'wt/tools/ratings_v2')]
from mod_editor.core import nfl2k5_roster_records as rr
import ovr
emu=ovr.OvrEmu(sys.argv[1])
body=(ROOT/'work/c_128.body').read_bytes()
D=rr.RosterDocument(body,scheme='one_pool',reference_year=2026,modern_ir=True)
M=json.load(open(ROOT/'work/rv2/model.json'))
# only what a season can show: not the body's measures, not the style switches, not what the Wam pass rebuilds
SKIP={'speed','agility','strength','jumping','stamina','durability','scramble','power_run_style','kicking_style','consistency','composure','aggressiveness','leadership'}
S={}
for r in csv.DictReader(open(ROOT/'sources/stats_week.csv')):
    if r['season_type']!='REG': continue
    s=S.setdefault(r['player_id'],{'g':0})
    s['g']+=1
    for k in ('passing_yards','passing_tds','passing_interceptions','carries','rushing_yards','rushing_tds','receptions','receiving_yards','receiving_tds','def_sacks','def_interceptions','def_pass_defended','def_tackles_solo','def_tackle_assists','def_tackles_for_loss','passing_epa','rushing_epa','def_qb_hits'):
        s[k]=s.get(k,0)+float(r.get(k) or 0)
roster=list(csv.DictReader(open(ROOT/'sources/roster_2026.csv')))
rookie={r['gsis_id'] for r in roster if r.get('rookie_year')=='2026'}
def words(pos,s):
    g=int(s.get('g',0))
    n=lambda k:int(s.get(k,0))
    if pos=='QB': t=f"{n('passing_yards')} yds {n('passing_tds')} TD {n('passing_interceptions')} INT {n('rushing_yards')} rush"
    elif pos in('HB','FB'): t=f"{n('rushing_yards')} rush {n('receiving_yards')} rec yds {n('rushing_tds')+n('receiving_tds')} TD"
    elif pos in('WR','TE'): t=f"{n('receptions')} rec {n('receiving_yards')} yds {n('receiving_tds')} TD"
    elif pos in('EDGE','DT','LB','CB','FS','SS'): t=f"{s.get('def_sacks',0):g} sacks {n('def_interceptions')} INT {n('def_pass_defended')} PD {n('def_tackles_solo')+n('def_tackle_assists')} tkl"
    else: t='snaps and blocking measures'
    return f"{g} g, {t}"
def game(p,change,scale):
    rec=bytearray(body[p.offset:p.offset+0x54])
    for k,c in change.items(): rec[rr.RATING_OFFSETS[k]]=max(0,min(99,p.record.values[k]+round(c*scale)))
    return emu.display(bytes(rec))
# The model reads a defensive lineman mostly from tackle counts and a receiver barely from his volume, so for DT, EDGE,
# WR and TE the season also counts by what it produced: pressures per snap for the line, yards a game for receivers,
# as a percentile against the man's own place today. The model's share of those positions is halved.
def table(name):
    import gzip
    path=ROOT/'sources/nflverse_v2'/name
    with gzip.open(path,'rt') as f: return list(csv.DictReader(f))
people={r['gsis_id']:r for r in table('players.csv.gz')}
snaps={}
for r in table('snap_counts_2026.csv.gz'):
    if r['game_type']=='REG':
        snaps[r['pfr_player_id']]=snaps.get(r['pfr_player_id'],0)+float(r['defense_snaps'] or 0)
press={r['pfr_id']:float(r['prss'] or 0) for r in table('advstats_season_def.csv.gz') if r['season']=='2026'}
LINE=('DT','EDGE'); CATCH=('WR','TE')
def production(pos,g):
    s=S.get(g)
    if not s or s['g']<4: return None
    if pos in LINE:
        pfr=people.get(g,{}).get('pfr_id')
        n=snaps.get(pfr,0)
        if n<150: return None
        return (press.get(pfr,0)+s.get('def_sacks',0)+0.5*s.get('def_tackles_solo',0)*0.25)/n
    if s.get('receptions',0)<8: return None
    return s.get('receiving_yards',0)/s['g']
def percentile(values,x):
    return (sum(v<x for v in values)+0.5*sum(v==x for v in values))/len(values)
form={}
for pos in LINE+CATCH:
    group=[]
    for p in D.by_pool('primary'):
        i=str(p.index)
        if p.record.position_name!=pos or i not in M['gsis']: continue
        x=production(pos,M['gsis'][i])
        if x is not None: group.append((i,x,game(p,{},1)))
    for i,x,ovr_now in group:
        form[i]=percentile([v[1] for v in group],x)-percentile([v[2] for v in group],ovr_now)
FORM_KEYS={'DT':('pass_rush','run_coverage','tackle'),'EDGE':('pass_rush','run_coverage','tackle'),
           'WR':('catch','run_route','break_tackle'),'TE':('catch','run_route','break_tackle')}
out={};rush={};capped=0;games_of={};yards={};rookies=[]
for p in D.by_pool('primary'):
    i=str(p.index)
    if i not in M['before'] or i not in M['with2026']: continue
    g=M['gsis'][i]; s=S.get(g,{'g':0}); games=s['g']
    if p.record.position_name=='QB' and games>=4: rush[i]=round(s.get('rushing_yards',0)/games)
    a,b=M['before'][i],M['with2026'][i]
    change={k:b[k]-a[k] for k in b if k in rr.RATING_BYTE_ORDER and k not in SKIP and b[k]!=a[k]}
    pos=p.record.position_name
    games_of[i]=games
    if g in rookie: rookies.append(i)
    yards[i]=int(s.get('rushing_yards',0))
    if pos in LINE+CATCH:
        change={k:c*0.5 for k,c in change.items()}
        for k in FORM_KEYS[pos]:
            change[k]=change.get(k,0)+max(-12,min(12,30*form.get(i,0)))
    change={k:c for k,c in change.items() if c}
    if not change: continue
    weight=min(1.0,games/8)  # few games (injury) say little
    step=12 if g in rookie else 8  # one noisy measure may not swing a single rating
    change={k:max(-step,min(step,c))*weight for k,c in change.items()}
    limit=8 if g in rookie else 6 if games>=12 else 4
    base=game(p,{},1); scale=1.0
    while scale>0.05 and abs(game(p,change,scale)-base)>limit: scale*=0.85
    capped+=scale<1
    final={k:round(c*scale) for k,c in change.items() if round(c*scale)}
    if final:
        out[i]={'first':p.first,'last':p.last,'why':words(p.record.position_name,s)+(', rookie' if g in rookie else '')+(f', production {100*form[i]:+.0f} points of percentile vs his rating' if i in form else ''),'ratings':final}
# One rule for a season the model misses: 12 or more games, and his place at his position today and
# his place by what he produced in 2026 are more than 15 apart -> the season may move him 10 points, toward the man who
# holds that place today. Only where a count measures the play itself: halfbacks, receivers, tight ends, edge rushers, defensive tackles.
def made(pos,g):
    s=S.get(g)
    if not s or s['g']<12: return None
    if pos=='HB': return s.get('rushing_yards',0)+s.get('receiving_yards',0)
    if pos in CATCH: return s.get('receiving_yards',0)
    if pos in LINE:  # the pass rush only (sacks, pressures, hits), never tackles
        n=snaps.get(people.get(g,{}).get('pfr_id'),0)
        if n<150: return None
        return (press.get(people[g]['pfr_id'],0)+s.get('def_sacks',0)+s.get('def_qb_hits',0))/n
    return None
SHIFT=('pass_accuracy','pass_read_coverage','break_tackle','catch','run_route','hold_onto_ball','tackle','run_coverage','pass_rush','coverage')
moved=[]
for pos in ('HB','WR','TE','EDGE','DT'):
    cohort=[]
    for p in D.by_pool('primary'):
        i=str(p.index)
        if p.record.position_name!=pos or i not in M['gsis'] or not p.teams: continue
        x=made(pos,M['gsis'][i])
        if x is not None: cohort.append((p,x,game(p,{},1)))
    ours=sorted(cohort,key=lambda c:(-c[2],c[0].index)); theirs=sorted(cohort,key=lambda c:(-c[1],c[0].index))
    place={c[0].index:n for n,c in enumerate(theirs)}
    for n,(p,x,base) in enumerate(ours):
        m=place[p.index]
        if abs(n-m)<=len(cohort)/3: continue
        want=max(-10,min(10,ours[m][2]-base))
        i=str(p.index); g=M['gsis'][i]
        have=out.get(i,{}).get('ratings',{})
        def change(t):
            return {k:have.get(k,0)+(t if k in SHIFT and p.record.values[k]>30 else 0) for k in set(have)|set(SHIFT)}
        now=game(p,have,1)-base
        t=0; step=1 if want>now else -1
        while abs(t)<40 and (now<want if step>0 else now>want):
            t+=step; now=game(p,change(t),1)-base
        final={k:v for k,v in change(t).items() if v}
        s_=S[g]
        out[i]={'first':p.first,'last':p.last,'why':words(pos,s_)+f', {pos} #{n+1} here, #{m+1} of {len(cohort)} by 2026 production'+(', rookie' if g in rookie else ''),'ratings':final}
        moved.append({'index':p.index,'name':p.first+' '+p.last,'pos':pos,'ours':n+1,'made':m+1,'want':want,'of':len(cohort),'why':words(pos,s_),'t':t})
json.dump(moved,open(ROOT/'work/rv2/production_rule.json','w'))
print('production rule moves',len(moved))
rec_yards={str(p.index):int(S.get(M['gsis'][str(p.index)],{}).get('receiving_yards',0)) for p in D.by_pool('primary') if str(p.index) in M['gsis']}
json.dump({'rec_yards':rec_yards,'source':'tools/ratings_v2 run with and without 2026 (weeks 1-15, nflverse)','deltas':out,'rush':rush,'games':games_of,'rush_yards':yards,'rookies':rookies},open(ROOT/'work/rv2/b81_season_2026.json','w'),indent=0)
print('players changed',len(out),'scaled to the limit',capped,'rookies',sum('rookie' in v['why'] for v in out.values()))
