"""write the approved long hair (baseline 1) as plain arrays"""
import sys; sys.path.insert(0,'.')
from longhair import *
P2,kw=law_head(); PK=hi.pos.copy()
M=dict(lawrence_off=long_off(P2),lawrence_on=helmet_on(P=P2,length=(13,18)),kittle_off=long_off(PK,seed=8,L=(46,54),wave=.6),kittle_on=helmet_on(P=PK,seed=9,length=(22,30),wave=.7))
out=sys.argv[1]; d={}
for k,v in M.items():
    for i,a in enumerate(v): d[f'{k}_{i}']=np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32)
    print(k,[np.asarray(a).shape for a in v])
np.savez_compressed(out+'/long_hair_baseline1.npz',**d)
for n,t in(('strands_ash_brown',tex_lawrence()),('strands_strawberry',tex_kittle())): Image.fromarray((np.clip(t,0,1)*255).astype(np.uint8)).save(f'{out}/{n}.png')
