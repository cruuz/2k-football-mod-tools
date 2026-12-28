"""twists, second pass: nothing hangs at the nape, loose strands of different length over the forehead, no strands standing
up in the middle; and a short round afro, scaled from the wide one (higher on top, close at the sides)"""
from trialheads import *; import coils; from coils import *
EL2=[29.5,29.5,24,17,9,3,-8,-24,-34,-37]             # the front hairline without square corners
def edge2(): coils.EL[:]=EL2
def twists_(P,n=190,seed=4,length=(3.3,4.6),width=1.6,segs=2,stand=.9,droop=.45,base=.45):
    rng=np.random.default_rng(seed); W=World(P); az,el=spots(n,seed,.5); D=dirs_from(az,el); q=skull_at(P,D); G=[]; NZ=noise3(seed+5,f=.35); aa=abs(az)
    up=np.interp(el-low(az),[0,14],[.65,1.])*np.interp(el,[62,82],[1.,.72])                              # shorter on the crown: nothing stands up alone
    back=np.clip((aa-95)/35,0,1)*np.clip((8-el)/30,0,1); up=up*(1-.62*back)                              # toward the hairline at the neck: short
    for i in range(len(az)):
        side=np.clip((el[i]-55)/30,0,1); d=D[i]*stand+np.clip(rng.normal(0,.30+.25*side,3),-.6,.6)*np.array([1,1-side*.6,1])+(0,.08*(1-side),0); d/=np.linalg.norm(d)
        L=rng.uniform(*length)*(1+.10*NZ(q[i:i+1])[0])*up[i]; t=np.linspace(0,1,64); bend=np.clip(rng.normal(0,.30,3),-.4,.4); bend[1]=min(bend[1],.05); dr=droop*rng.uniform(.5,1.2)*(1-.8*back[i])*(1+.6*side); G.append(q[i]+D[i]*base+np.outer(t*L,d)+np.outer(t**2*L,bend+np.array([0,-dr,0])))
    # loose strands from behind the front hairline, falling 1 to 2 cm over its edge, every one a different length
    m=26; A=np.linspace(-62,62,m)+rng.uniform(-3.,3.,m); E=low(A)+rng.uniform(3,11,m); DD=dirs_from(A,E); Q=skull_at(P,DD)
    for i in range(m):
        t=np.linspace(0,1,64); out=DD[i]*np.array([1.,.25,1.]); out/=np.linalg.norm(out); L=rng.uniform(2.4,4.9); sw=np.array([rng.normal(0,.28),0,0]); G.append(Q[i]+DD[i]*(base+.35)+np.outer(t*L,out*.55+np.array([0,.22,0])+sw)+np.outer(t**2*L,np.array([0,-1.05*rng.uniform(.75,1.15),0])-out*.12))
    G=np.array(G); s,gr=W.sd(G.reshape(-1,3),(0,)); need=np.tile(np.interp(np.linspace(0,1,64),[0,.3,1],[.3,.8,.8]),len(G)); G=(G.reshape(-1,3)+gr*np.clip(need-s,0,2)[:,None]).reshape(G.shape)
    s,_=W.sd(G[:,-1],(0,)); cap_=np.percentile(s,72)*np.concatenate([np.interp(el,[66,80],[1.,.72]),np.ones(m)]); f=np.clip(cap_/np.maximum(s,1e-3),0,1)[:,None,None]; G=G[:,:1]+(G-G[:,:1])*f
    return ribbons(W,G,width*rng.uniform(.85,1.15,len(G)),rng.integers(0,2,len(G)),segs,rng=rng,vr=(.02,.99),ncol=4,taper=(1.,1.1,1.15),rnd=.45,tilt=rng.uniform(-1.3,1.3,len(G)))
def twist_top2(P,seed=1): edge2(); return merge([cap(P,lambda a,e:np.full(np.shape(e),.9) if np.ndim(e) else .9,seed,bands=20,rows=6,lump=.3),twists_(P,seed=seed+3),fringe(P,20,seed+20,(1.8,2.7),az=80,lean=(.7,.1,-.1),drop=1.6)])
def afro_short(P,seed=1,side=2.6,top=4.3,front=3.2,back=2.6,n=120):
    edge2(); th=lambda a,e:(np.interp(abs(a),[0,40,85,120,180],[front,side*1.15,side,side*.95,back])*np.clip(1-np.asarray(e)/80.,0,1)**1.1+top*(1-np.clip(1-np.asarray(e)/80.,0,1)**1.1))*np.interp(e,[-37,-10,20],[.35,.7,1.])
    return merge([cap(P,lambda a,e:th(a,e)*.78,seed,lump=.22),tufts(P,th,n,seed+2,(2.6,4.0),sink=.62,tilt=.6),fringe(P,34,seed+20,(1.7,2.6),az=95,drop=.8)])
if __name__=='__main__':
    O=hi.pos.copy(); tw,af=twist_top2(O),afro_short(O); print('vertices twists',len(tw[0]),'short afro',len(af[0]),'heights',tw[0].min(0).round(1),af[0].min(0).round(1))
    z=dict(np.load(B+'coils_meshes.npz'))
    for k,m in(('twists_off',tw),('afroshort_off',af)):
        for i,a in enumerate(m): a=np.asarray(a); z[f'{k}_{i}']=a.astype(np.float32 if a.dtype.kind=='f' else np.int32)
    np.savez_compressed(F+'hair/work/coils_meshes2.npz',**z)
    t=tx('coils_dark.png'); t[...,:3]=np.clip(t[...,:3]*1.4,0,1)*.68; KIT['HAIR']=dict(j=(.35,.37,.40),shell=(.3,.3,.3),mask=(.5,.5,.5)); R={int(r['photo']):r for r in json.load(open(D+'roster_joined.json')) if r.get('photo') is not None}; rows=[]; V=[('',0),('',45),('',90),('',180)]
    for ph,nm,m in((2071,'Lenoir SF, twists',tw),(2170,'Paye LV, twists',tw),(3549,'Belton GB, short afro',af),(334,'Jones BAL, short afro',af),(None,'Pitre HOU, short afro',af)):
        r=R[ph] if ph else next(x for x in R.values() if x['last']=='Pitre'); g=str(r['gsis']); k=dict(face=D+f'out/{g}_h.png',neck=D+f'out/{g}_n.png'); rows.append((nm,[crop(D+f'hs/{g}.png',(.5,.45,.36))]+list(row('0358','HAIR',False,hh(m,t),P=headw(D+f'out/{g}.json',0.),size=400,views=V,**k))))
    sheet(rows,'Twists second pass and short afro. Left the photo, then offline renders with the brightness of the game.',F+'hair/pics/twists_afro_round5.png',views=[('',0)]+V)
