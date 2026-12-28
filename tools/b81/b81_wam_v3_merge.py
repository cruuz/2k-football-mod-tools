"""v3 = v2 everywhere except the players the two new rules touch: the production rule, and receivers/tight ends held at -8."""
import json,csv,sys,os
sys.path[:0]=['wt','wt/tools/ratings_v2']
from mod_editor.core import nfl2k5_roster_records as rr
import ovr
emu=ovr.OvrEmu(os.environ['XBE'])
body=open('work/c_128.body','rb').read()
D=rr.RosterDocument(body,scheme='one_pool',reference_year=2026,modern_ir=True)
P={p.index:p for p in D.by_pool('primary')}
v2={(e['pool'],e['index']):e for e in json.load(open('release/b81_v2_128_roster-edits.json'))['final_ratings']}
doc=json.load(open('work/c_128r.json')); v3={(e['pool'],e['index']):e for e in doc['final_ratings']}
season=json.load(open('work/rv2/b81_season_2026.json'))
moved={('primary',m['index']):m for m in json.load(open('work/rv2/production_rule.json'))}
def game(i,values):
    p=P[i]; rec=bytearray(body[p.offset:p.offset+0x54])
    for k,v in values.items(): rec[rr.RATING_OFFSETS[k]]=v
    return emu.display(bytes(rec))
receivers={('primary',i) for i,p in P.items() if p.record.position_name in ('WR','TE') and season['rec_yards'].get(str(i),0)>=400}
# the production rule raises the season's limit from 6 to 10: from the v2 ratings the man moves by what the season may
# now add (10 toward the holder of his production place, less what v2 already moved him). His Consistency and place in
# every other list stay as in v2.
import subprocess
s2=json.loads(subprocess.run(['git','-C','wt','show','f21bed949:tools/b81/b81_season_2026_20261222.json'],capture_output=True,text=True,check=True).stdout)['deltas']
SHIFT=('pass_accuracy','pass_read_coverage','break_tackle','catch','run_route','hold_onto_ball','tackle','run_coverage','pass_rush','coverage')
final={}; report=[]
for key,e in v3.items():
    old=v2.get(key)
    if old is None: final[key]=e; continue
    values=old['values']; born=e['born']
    if key in receivers and key not in moved and game(key[1],e['values'])>game(key[1],values): values=e['values']
    m=moved.get(key)
    if m:
        i=key[1]; p=P[i]; base=game(i,{})
        delta=s2.get(str(i),{}).get('ratings',{})
        had=game(i,{k:max(0,min(99,p.record.values[k]+c)) for k,c in delta.items()})-base
        before=game(i,old['values']); want=m['want']
        extra=want-had
        if (want>0 and extra<0) or (want<0 and extra>0): extra=0
        target=before+extra
        t=0; now=before; step=1 if extra>0 else -1; values=dict(old['values'])
        while extra and abs(t)<60 and (now<target if step>0 else now>target):
            t+=step
            values={k:max(0,min(99,v+(t if k in SHIFT and v>30 else 0))) for k,v in old['values'].items()}
            now=game(i,values)
    final[key]={**e,'values':values}
    if key[0]=='primary' and P[key[1]].teams:
        a,b=game(key[1],old['values']),game(key[1],values)
        if a!=b:
            p=P[key[1]]
            report.append((b-a,p.record.position_name,p.first+' '+p.last,a,b,f"#{m['ours']} here, #{m['made']} of {m['of']} by 2026; {m['why']}" if m else 'receiver held at -8 through the level'))
doc['final_ratings']=[final[k] for k in sorted(final)]
json.dump(doc,open('release/b81_v3_128_roster-edits.json','w'),indent=1)
report.sort(key=lambda r:(r[0],r[2]))
open('ratings/production_rule_v3.txt','w').write('\n'.join(f"{n:24} {pos:4} v2 {a:>3} -> v3 {b:>3}  {w}" for d,pos,n,a,b,w in report)+'\n')
import collections
print('moved on a club',len(report),'down',sum(r[0]<0 for r in report),'up',sum(r[0]>0 for r in report),'by 4 or more',sum(abs(r[0])>=4 for r in report))
for r in report[:14]+report[-12:]: print(f"{r[2]} {r[1]} {r[3]}->{r[4]}")
names={'Kyle Pitts','Trey McBride','Brock Bowers','Tommy Togiai','Chris Jones','Saquon Barkley','Chris Godwin','Cooper Kupp','DK Metcalf','Brian Thomas','Devin Lloyd','Patrick Mahomes'}
for i,p in P.items():
    n=p.first+' '+p.last
    if n in names and p.teams and ('primary',i) in final:
        print('NAMED',n,game(i,v2['primary',i]['values']),'->',game(i,final['primary',i]['values']))
for pos in ('QB','HB','WR','TE','EDGE','DT','LB'):
    t=lambda src:sum(sorted((game(i,src['primary',i]['values']) for i,p in P.items() if p.teams and p.record.position_name==pos and ('primary',i) in src),reverse=True)[:10])/10
    print('TOP10',pos,t(v2),'->',t(final))
import csv as _csv
club={q.index:t.abbreviation for t in D.teams[:32] for q in D.team_players(t.index)}
with open('ratings/ratings_v3.csv','w',newline='') as f:
    w=_csv.writer(f); w.writerow(['team','first','last','jersey','position',*rr.RATING_BYTE_ORDER])
    for i,abbr in sorted(club.items(),key=lambda x:(x[1],x[0])):
        p=P[i]; vals={**p.record.values,**final.get(('primary',i),{}).get('values',{})}
        w.writerow([abbr,p.first,p.last,p.record.values['jersey'],p.record.position_name,*[vals[k] for k in rr.RATING_BYTE_ORDER]])
