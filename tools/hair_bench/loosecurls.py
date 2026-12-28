"""loose waves to the jaw for Goedert, Stafford, Drake Thomas and others: a thin closed layer, on it few broad locks that
fall from a swept-back front over the top of the ears into the nape. The waves are in the texture, the cards bend softly"""
import dart
from dart import *
from longhair import lin
JA=[0,22,45,62,80,100,125,150,180]; JE=[30,29,20,7,-2,-10,-18,-25,-28]
def tex_waves(root,mid,tip,seed=4):
    """8 columns, roots at the top. Each column: 3 or 4 broad strands swinging together in an S, dark where they turn in,
    light where they turn out; closed down to two thirds, then every strand ends in a soft point of its own"""
    rng=np.random.default_rng(seed); S=1024; cw=S//8; r,m,t=lin(root),lin(mid),lin(tip); out=np.zeros((S,S,4),np.float32); y=np.arange(S)/S
    for c in range(8):
        Lm=np.full((S,cw),.02,np.float32); A=np.zeros((S,cw),np.float32); A[:int(S*.60)]=1; ph=rng.uniform(0,6.28); per=rng.uniform(2.7,3.5); k=int(rng.integers(4,6)); xs=np.arange(cw)/cw
        for j in rng.permutation(k):
            x0=(j+.5)/k; end=rng.uniform(.80,.99); sw=.155*np.sin(y*per*6.28+ph+rng.uniform(-.35,.35))*np.interp(y,[0,.2,1],[.3,1,1.25]); cx=np.clip(x0+sw+rng.uniform(-.03,.03),.08,.92); w=np.interp(y/end,[0,.55,.85,1,1.001],[.125,.13,.10,.02,0])
            u=(xs[None]-cx[:,None])/np.maximum(w[:,None],1e-3); q=(abs(u)<1)&(y[:,None]<end); sl=np.sin(y*per*6.28+ph+j*.35+.9)[:,None]; fine=.05*np.sin(u*7+j); l=(.30+.42*np.clip(.5+.5*sl,0,1)**1.6+fine)*(1-.88*u*u)*rng.uniform(.8,1.2)*np.interp(y,[0,.25,1],[.6,1.,1.1])[:,None]
            Lm[q]=l[q] if l.shape==Lm.shape else np.broadcast_to(l,Lm.shape)[q]; A[q]=1
        v=np.clip(gaussian_filter(Lm,1.2),0,1)[...,None]*(1.,.82,1.12,.95,1.2,.75,1.05,.9)[c]; col=np.where(v<.38,r+(m-r)*np.clip(v/.38,0,1),m+(t-m)*np.clip((v-.38)/.5,0,1)); e=np.clip(np.minimum(np.arange(cw),cw-1-np.arange(cw))/6,0,1); out[:,c*cw:(c+1)*cw,:3]=col; out[:,c*cw:(c+1)*cw,3]=gaussian_filter(A,1.2)*np.where(y[:,None]<.5,1,e[None])
    o=out.reshape(256,4,256,4,4); a=o[...,3:]; rgb=(o[...,:3]*np.maximum(a,1e-3)).mean((1,3))/np.maximum(a,1e-3).mean((1,3)); return np.concatenate([rgb,a.mean((1,3))],-1).astype(np.float32)
def keep(G):
    d=G-C0; az=np.degrees(np.arctan2(abs(d[...,0]),d[...,2])); el=np.degrees(np.arcsin(d[...,1]/np.linalg.norm(d,axis=2))); d3=SKIN.sd(G.reshape(-1,3),(0,))[0].reshape(G.shape[:2]); far=np.maximum(d3.max(1),(d3*(el>58)).max(1)*1.32); return ~(((az<=46)&(el<20))|((az>46)&(az<76)&(el<0))).any(1)&(far<3.1)
def loose(P,seed=7,n=(78,112),nap=40,of=(1.25,1.8),w=(4.6,4.2),amp=(.35,.5),wl=9.,segs=6,h_=.95):
    old=dart.ENDA,dart.ENDE,dart.clear_ears; dart.ENDA,dart.ENDE,dart.clear_ears=JA,JE,keep
    try:
        global SKIN; rng=np.random.default_rng(seed); W=SKIN=World(P); C=dirs_from(np.array([4.]),np.array([40.]))[0]; T=hi.tris(['SKIN_skull','SKIN_face']); parts=[shell(P,h_=h_)]
        for i,cols in enumerate(((0,1,3,5,7),(2,3,4,6,0))):
            az,el=spots(n[i],int(rng.integers(1e6)),margin=0.); m=el>(8,22)[i]; parts.append(locksof(P,W,T,rng,az[m],el[m],None,of[i],cols,w[i],segs,C,amp[i],wl,.15,.25,.16))
        az=np.concatenate([rng.uniform(95,180,nap//2),-rng.uniform(95,180,nap-nap//2)]); el=rng.uniform(-12,20,nap); parts.append(locksof(P,W,T,rng,az,el,np.interp(el,[-12,20],[4.5,8.5]),.8,(1,3,5,7),3.6,5,C,.5,7.,0.,.9,.2))
        return merge(parts)
    finally: dart.ENDA,dart.ENDE,dart.clear_ears=old
BROWN=((20,14,11),(58,43,32),(112,87,65)); DARK=((13,9,7),(38,28,20),(84,64,47))      # Goedert; Stafford and Thomas
