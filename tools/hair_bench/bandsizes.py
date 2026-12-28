"""the headband in two sizes: the standard one over the outermost point of all normal heads, the large one only for men it does not fit.
Heads as the build packs them: positive hairline values of band wearers are 0. Run again when the head shapes are frozen."""
from trialheads import *; from headband import band
W0=__import__('os').environ.get('B81_WORK','.')+'/b81-hair/wt/'; I=np.unique(hi.tris(['SKIN_skull','SKIN_face']))
def wearers():
    L=json.load(open(W0+'data/nfl2k5_hair_styles_2026_league.json')); R={int(r['photo']):r for r in json.load(open(D+'roster_joined.json')) if r.get('photo') is not None}; o=[]
    def walk(x):
        if isinstance(x,dict):
            if x.get('photo') is not None and x.get('band'): o.append((str(R.get(int(x['photo']),{}).get('gsis') or ''),x['last'],x.get('team'),x['band']))
            else: [walk(v) for v in x.values()]
        elif isinstance(x,list): [walk(v) for v in x]
    walk(L); return o
def outer(Ps,margin):
    P=hi.pos.copy(); r=np.linalg.norm(P-C0,axis=1)
    for Q in Ps: q=np.linalg.norm(Q-C0,axis=1); m=np.zeros(len(P),bool); m[I]=q[I]>r[I]; P[m]=Q[m]; r[m]=q[m]
    P[I]+=(P[I]-C0)/r[I][:,None]*margin; return P
def check(b,P): V,T=b[0],b[1].astype(int); s=World(P).sd(np.einsum('kj,tjc->tkc',bc,V[T]).reshape(-1,3),(0,))[0]; return round(float((s<0).mean()),3),round(float(s.min()),2),round(float(np.median(s)),2),round(float(np.percentile(s,95)),2)
if __name__=='__main__':
    H_=[(n,t,k,headw(D+f'out/{g}.json',0.)) for g,n,t,k in wearers() if os.path.exists(D+f'out/{g}.json')]; big=[x for x in H_ if x[0] in sys.argv[1:]]; norm=[x for x in H_ if x not in big]
    res={}
    for size,group in(('',norm),('big',big)):
        if not group: continue
        P=outer([x[3] for x in group],.0)
        for kind in('wide','narrow'): res[kind+size]=band(P,kind,off=.24)
        print(size or 'standard',len(group),'wearers (under skin, deepest, middle, 95%)'); [print('  ',n,t,k,check(res['wide'+size],Q)) for n,t,k,Q in group]
        if not size: [print('   large man in the standard band:',n,t,k,check(res['wide'],Q)) for n,t,k,Q in big]
    np.savez_compressed(F+'hair/work/headband_sizes.npz',**{f'headband_{k}_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for k,b in res.items() for i,a in enumerate(b)}); print('saved')
