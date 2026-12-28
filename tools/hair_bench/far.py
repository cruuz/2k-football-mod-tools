"""distance meshes: a few wide cards of the same helmet hair"""
import sys; sys.path.insert(0,'.')
from longhair import *
P2,kw=law_head(); PK=hi.pos.copy(); src,dst=sys.argv[1:3]; d=dict(np.load(src))
for k,v in dict(lawrence_far=helmet_on(P=P2,length=(13,18),n=(5,9,8),segs=3,width=6.5),kittle_far=helmet_on(P=PK,seed=9,length=(22,30),wave=.5,n=(5,9,8),segs=3,width=6.5)).items():
    for i,a in enumerate(v): d[f'{k}_{i}']=np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32)
    print(k,len(v[0]))
np.savez_compressed(dst,**d)
