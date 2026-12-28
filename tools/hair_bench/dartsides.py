"""Dart and McCarthy: golden on top, brown over the ears and at the nape (main 12/22). Only texture coordinates and textures change:
locks that end low use atlas columns 0-2 (light near the crown, fading to brown), locks that end on top 3-6 (light tips),
what shows under the helmet column 7 (brown)."""
import numpy as np
from hairgen import atlas
from longhair import lin
def columns(m,P_low=43.,all_dark=False):
    P,T,N,UV=[np.array(x) for x in m]; UV=UV.astype(float); T=T.astype(int); n=len(P); j=np.zeros(n,bool)
    for t in T: j[min(t)+1:max(t)+1]=True
    s=[i for i in range(n) if not j[i]]+[n]; cnt=0
    for a,b in zip(s,s[1:]):
        u=UV[a:b,0]*8; c=int(np.floor(u.mean())); v=UV[a:b,1]; e=P[a:b][v>=v.max()-.05].mean(0); low=e[1]<P_low or (e[1]<50. and abs(e[0])>6.3); nape=P[a:b,1].max()<48.5
        new=7 if all_dark or nape else ((c if c<3 else (c+a)%3) if low else (c if 3<=c<7 else 3+(c+a)%4)); UV[a:b,0]=(u-c+new)/8; cnt+=new!=c
    print('cards moved',cnt,'of',len(s)-1); return P,T,N,UV
def tex(root,mid,tip,dark,seed=6,side_light=.45,deep=1.):
    r,m,t,d=lin(root),lin(mid),lin(tip),lin(dark); r=r*deep; top=m*(1-side_light)+t*side_light
    side=dict(root=r,mid=top,tip=np.maximum(top+(d-top)*1.95,d*.45),knee=.22,dense=.72,end=.74,count=240,wave=.03,clumps=3,lock=.12); up=dict(root=r*1.05,mid=m,tip=t*.97,dense=.62,end=.66,count=250,wave=.045,clumps=3)
    return atlas([side,dict(side,mid=top*.8,end=.7,wave=.04),dict(side,mid=top*1.08,clumps=4),up,dict(up,dense=.55,clumps=4),dict(up,mid=m*1.12,tip=t*1.05,wave=.06,lock=.2),dict(up,mid=m*1.05,tip=t,dense=.55,count=200),dict(side,root=d*.9,mid=d*1.2,tip=d*.95,knee=.4)],seed=seed)
DART=((34,24,17),(80,61,43),(176,142,102),(52,38,27)); MCC=((30,20,14),(64,46,34),(112,82,58),(48,33,24))

def strands(t,seed=9,reach=.14,streak=.13,ends=.14):
    """every fine strand gets its own start and end of the light part and its own brightness: a card shows many thin
    highlights that run with the hair instead of one light area with a straight edge. The transparency stays, and so does
    the mean colour of each atlas column"""
    from scipy.ndimage import gaussian_filter1d as g1
    rng=np.random.default_rng(seed); t=np.array(t,np.float32); H,W,_=t.shape; cw=W//8; v=np.arange(H)/H; o=t.copy()
    for c in range(8):
        n=g1(rng.normal(0,1,cw),.8); n/=n.std(); b=g1(rng.normal(0,1,cw),.8); b/=b.std()
        for x in range(cw):
            X=c*cw+x; src=np.clip(v+reach*np.clip(n[x],-1.6,1.6)*np.interp(v,[0,.1,.8,1],[0,1,.7,.2]),0,1)*(H-1)
            for k in range(3): o[:,X,k]=np.interp(src,np.arange(H),t[:,X,k])*(1+streak*np.clip(b[x],-1.5,1.5))
        a=t[:,c*cw:(c+1)*cw,3]>.5; q=o[:,c*cw:(c+1)*cw,:3]; q*=t[:,c*cw:(c+1)*cw,:3][a].mean(0)/np.maximum(q[a].mean(0),1e-4)
        if 3<=c<=6: q*=(1+ends*np.clip((v-.62)/.25,0,1))[:,None,None]
    o[...,:3]=np.clip(o[...,:3],0,1); return o
