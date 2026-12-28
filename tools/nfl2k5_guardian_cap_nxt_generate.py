"""Guardian Cap NXT 2.0 for the player models: shape, both meshes and the detail texture. Development use only.

Shape and panel layout follow the maker's pictures and a 2026 game photo. The cap is worn over whichever helmet a
player owns: it encloses shells A, B and C. The team's own helmet art is laid on by direction; where any team paints
hardware (screws, flags, shields, ear holes) the cap shows plain shell colour; seams, stitching, openings and clips are one baked texture on a second mesh.
Baseline approved from the offline render on 2026-12-22. The club looks follow 2026 game photos: smaller and
higher logos, three stripe versions, name plates, stickers, numbers, the Rams' panels.

    python3 tools/nfl2k5_guardian_cap_nxt_generate.py OUTER3.bin [--check]

OUTER3.bin is outer entry 3 of a disc built with Modern helmets. Needs numpy, scipy, matplotlib and Pillow.
"""
from __future__ import annotations

import base64
import io
import json
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MP
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import Delaunay

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import nfl_scne_gltf as topo  # noqa: E402
from mod_editor.core import nfl2k5_hair_styles as hs  # noqa: E402
from mod_editor.core import nfl2k5_models as models  # noqa: E402

DATA = ROOT / "data" / "nfl2k5_guardian_cap_nxt"
LO_OFFSET = np.array([0.0, 33.89, -4.581])      # hi_head frame to lo_body frame (as Modern helmets uses)


def tris_of(d,row):
    out=[]
    for mode,b in topo.decode_batches(d,row['command'],row['words']):
        b=list(b)
        if mode==6:
            for i in range(len(b)-2):
                a,c,e=b[i:i+3]
                if a!=c and c!=e and a!=e: out.append((a,c,e) if i%2==0 else (c,a,e))
        elif mode==5: out+= [tuple(b[i:i+3]) for i in range(0,len(b)-2,3)]
        else: raise SystemExit(f'mode {mode}')
    return out
class Sc:
    def __init__(s,key,d):
        s.key,s.d=key,d; s.L=hs.layout(key,d); L=s.L; n=L.vertex_count
        sc=struct.unpack_from('<f',d,L.shape+0x10)[0]; of=np.array(struct.unpack_from('<3f',d,L.shape+0x20))
        s.scale,s.off=sc,of
        o,st=L.streams[0]; raw=np.frombuffer(d,np.uint8,n*st,o).reshape(n,st)
        q=raw[:,:6].copy().view('<i2').astype(float); s.pos=(np.maximum(q/32767,-1) if 0 else (2*q+1)/65535)*sc+of
        w=raw[:,6:10].copy().view('<u4')[:,0].astype(np.int64)
        def sx(v,b): v=v&((1<<b)-1); return np.where(v>=1<<(b-1),v-(1<<b),v)
        s.nrm=np.stack([sx(w,11)/1023,sx(w>>11,11)/1023,sx(w>>22,10)/511],1)
        o,st=L.streams[1]; raw=np.frombuffer(d,np.uint8,n*st,o).reshape(n,st); uq=raw[:,:4].copy().view('<i2').astype(float)
        us=np.array(struct.unpack_from('<2f',d,L.shape+0x30)); uo=np.array(struct.unpack_from('<2f',d,L.shape+0x38))
        s.uvraw=uq; s.sel=raw[:,4:6].copy().view('<i2')[:,0]; s.uv=(2*uq+1)/65535*us+uo
    def rows(s,name): return [r for r in s.L.submesh_rows if r['name']==name]
    def part(s,name):
        t=[]
        for r in s.rows(name): t+=tris_of(s.d,r)
        return np.array(t)

C=np.array([0.,42.,9.]); CM=4.1     # chart degrees per cm, about
def to_chart(p):
    d=(np.asarray(p,float)-C); d=d/np.linalg.norm(d,axis=-1,keepdims=True); r=np.degrees(np.arccos(np.clip(d[...,0],-1,1))); a=np.arctan2(d[...,1],d[...,2]); return np.stack([r*np.cos(a),r*np.sin(a)],-1)
def to_dir(q):
    q=np.asarray(q,float); r=np.hypot(q[...,0],q[...,1]); a=np.arctan2(q[...,1],q[...,0]); r=np.radians(r); return np.stack([np.cos(r),np.sin(r)*np.sin(a),np.sin(r)*np.cos(a)],-1)
def ray(d,A,B,Cc,far=True):
    """d (n,3), triangles (m,3) -> t (n), tri index"""
    e1,e2=B-A,Cc-A; T=np.full(len(d),-1.); I=np.full(len(d),-1)
    s=C-A; q=np.cross(s,e1); eq=(e2*q).sum(1)
    for i,x in enumerate(d):
        h=np.cross(x,e2); a=(e1*h).sum(1); ok=np.abs(a)>1e-9; f=np.where(ok,1/np.where(ok,a,1),0); u=f*(s*h).sum(1); v=f*(q@x); t=f*eq
        m=ok&(u>-1e-5)&(v>-1e-5)&(u+v<1+1e-5)&(t>0)
        if m.any(): j=np.flatnonzero(m); k=j[np.argmax(t[j]) if far else np.argmin(t[j])]; T[i]=t[k]; I[i]=k
    return T,I
class Env:
    """radius that encloses every shell, smoothed and continued below the rims"""
    def __init__(s,sc,shells,step=2.,sm=1.6):
        g=np.arange(-104,104.1,step); s.g=g; s.step=step; X,Y=np.meshgrid(g,g); q=np.stack([X.ravel(),Y.ravel()],1); d=to_dir(q); R=np.zeros(len(q)); 
        for n in shells:
            T=sc.part(n); T=T[[len({tuple(sc.pos[i]) for i in t})==3 for t in T]]; t,_=ray(d,sc.pos[T[:,0]],sc.pos[T[:,1]],sc.pos[T[:,2]]); R=np.maximum(R,t)
        R=R.reshape(X.shape); hit=R>5; F=np.where(hit,R,0); w=hit.astype(float); 
        for sg in (1,2,4,8,16):          # continue outward from the known part
            a=gaussian_filter(F*hit,sg); b=gaussian_filter(w,sg); fill=(F==0)&(b>.05); F[fill]=(a/np.maximum(b,1e-9))[fill]
        F[F==0]=F[F>0].mean(); s.hit=hit; s.raw=F; S=gaussian_filter(F,sm); s.R=np.maximum(S,gaussian_filter(np.maximum(S,F),sm)+.05)
    def __call__(s,q,arr=None):
        A=s.R if arr is None else arr; q=np.asarray(q,float); f=(q-s.g[0])/s.step; i=np.clip(np.floor(f).astype(int),0,len(s.g)-2); w=f-i; x,y=i[...,0],i[...,1]; u,v=w[...,0],w[...,1]
        return A[y,x]*(1-u)*(1-v)+A[y,x+1]*u*(1-v)+A[y+1,x]*(1-u)*v+A[y+1,x+1]*u*v
def dens(P,step,closed=False):
    P=np.asarray(P,float); P=np.vstack([P,P[:1]]) if closed else P; o=[]
    for a,b in zip(P[:-1],P[1:]):
        n=max(1,int(np.ceil(np.hypot(*(b-a))/step))); o+= [a+(b-a)*i/n for i in range(n)]
    return np.array(o if closed else o+[P[-1]])
def spline(P,n=12,closed=False):
    P=np.asarray(P,float); m=len(P); o=[]
    for i in range(m if closed else m-1):
        a,b,c,d=(P[(i+k)%m] if closed else P[min(max(i+k,0),m-1)] for k in(-1,0,1,2))
        for t in np.arange(n)/n: o.append(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t**3))
    if not closed: o.append(P[-1])
    return np.array(o)
def dist(q,L,closed=False):
    L=np.vstack([L,L[:1]]) if closed else L; a,b=L[:-1],L[1:]; q=np.asarray(q,float).reshape(-1,2); D=np.full(len(q),1e9)
    for p,r in zip(a,b):
        e=r-p; t=np.clip(((q-p)@e)/max(e@e,1e-12),0,1); D=np.minimum(D,np.hypot(*(q-p-t[:,None]*e).T))
    return D

def ss(x): x=np.clip(x,0,1); return x*x*(3-2*x)
def soft(h,n):
    """a slot with rounded corners (corner cutting), grown to keep its size"""
    h=np.asarray(h,float)
    for _ in range(n): b=np.roll(h,-1,0); h=np.stack([h*.84+b*.16,h*.16+b*.84],1).reshape(-1,2)
    c=h.mean(0); return c+(h-c)*1.06
class Cap:
    def __init__(s,sc,shells=('HI_HELMET_C','HI_HELMET_B','HI_HELMET_A'),full=2.45):
        s.sc=sc; s.env=Env(sc,shells); s.full=full; e=s.env
        def solve(make,lo,hi):                       # point on the envelope with two coordinates given
            f=lambda v:(lambda p:np.linalg.norm(p-C)-e(to_chart(p)))(np.array(make(v),float))
            for _ in range(40):
                m=(lo+hi)/2
                if f(m)<0: lo=m
                else: hi=m
            return to_chart(np.array(make(lo),float))
        side=lambda z,y:solve(lambda v:(v,y,z),0.,14.); top=lambda x,z:solve(lambda v:(x,v,z),42.,62.); front=lambda x,y:solve(lambda v:(x,y,v),9.,27.); back=lambda x,y:solve(lambda v:(x,y,-v),-9.,8.)
        s.fn=(side,top,front,back)
        s.outline=np.vstack([spline([front(0,46.3),front(3,46.3),front(6,46.0),front(8.2,44.9),side(16.6,42.9),side(15.3,40.6),side(15.0,38.0),side(14.9,35.9)],6)[:-1],
                             spline([side(14.9,35.9),side(14.3,34.2),side(12.8,33.5),side(9.5,34.4),side(5.5,36.5),side(3.0,37.9)],6)[:-1],
                             spline([side(3.0,37.9),back(7.6,37.6),back(6.2,36.7),back(3,36.2),back(0,36.1)],6)])
        s.seam=spline([front(7.3,45.6),front(7.4,48.6),front(7.0,52),top(6.6,15),top(6.2,10),top(5.8,5),top(5.3,1.6),back(4.6,52.0)],6)
        s.gro=[(s.seam,.95,1.05),
               (spline([front(7.1,51.2),front(4.5,51.2),front(0,51.7)],6),1.0,1.25),
               (spline([top(6.0,12.4),top(3,11.3),top(0,11.0)],6),.85,1.25),
               (spline([side(15.2,39.2),side(13.0,41.6),side(10.6,44.8),side(8.6,45.7),side(4.5,45.2),back(9.2,43.8)],6),.9,1.25),
               (spline([side(8.0,46.6),side(4.0,49.2),side(1.2,51.0)],6),.22,1.6)]
        s.flap=spline([back(0,51.4),back(3.8,51.0),back(6.6,49.0),back(8.3,45.6),back(8.4,41.2),back(7.2,37.9),back(6.2,36.7),back(3,36.2),back(0,36.1)],5)
        s.flap_poly=np.vstack([s.flap,[to_chart(np.array([-4,36,-5.])),to_chart(np.array([-4,52,-5.]))]])
        s.slots=[np.array([side(9.9,36.9),side(9.3,39.5),side(7.3,39.1),side(7.7,36.8)]),
                 np.array([side(4.6,53.6),side(1.6,51.9),side(1.2,50.7),side(4.2,52.3)]),
                 np.array([back(4.0,46.4),back(4.6,48.3),back(6.0,47.0),back(5.6,45.2)])]
        s.holes=[soft(h,1) for h in s.slots]                     # corners cut once for the mesh, three times for the picture
        s.round=[soft(h,3) for h in s.slots]
        s.S=dens(spline([a for a in s.outline[::4]]+[s.outline[-1]],4),2.)
    def t(s,q):
        q=np.asarray(q,float); sh=q.shape[:-1]; q=q.reshape(-1,2); T=np.full(len(q),s.full)
        cut=np.zeros(len(q))
        for L,dep,w in s.gro: cut=np.maximum(cut,dep*(1-ss(dist(q,L)/CM/w))**1.0)
        T-=cut
        inside=MP(s.flap_poly).contains_points(q,radius=-1e-9)|MP(s.flap_poly).contains_points(q,radius=1e-9); d=dist(q,s.flap)/CM
        T=np.where(inside,s.full+.35-.7*(1-ss(d/1.7)),np.where(d<1.0,np.minimum(T,s.full-.9*(1-ss(d/1.0))),T))
        for H in s.round: h=MP(H).contains_points(q); d=dist(q,H,True)/CM; T=np.where(h,T-1.0*ss(d/.25),T-.35*(1-ss(d/.9)))
        e=dist(q,s.outline)/CM; u=np.clip(e/2.0,0,1); T=T*(.52+.48*np.sqrt(np.clip(1-(1-u)**2,0,1)))
        return T.reshape(sh)
    def P(s,q): q=np.asarray(q,float); return C+to_dir(q)*(s.env(q)+s.t(q))[...,None]
    def N(s,q,h=1.6):
        q=np.asarray(q,float); a=s.P(q+[h,0])-s.P(q-[h,0]); b=s.P(q+[0,h])-s.P(q-[0,h]); n=np.cross(a,b); n/=np.linalg.norm(n,axis=1,keepdims=True); sg=np.sign((n*to_dir(q)).sum(1,keepdims=True)); return n*sg

DARK=np.array([0.2754,0.8613])
KEEP=[(0.53,0.745,0.0,0.085),(0.0,0.14,0.765,0.915),(0.0,0.14,0.085,0.235),(0.39,0.55,0.41,0.59),(0.225,0.375,0.81,0.9),(0.225,0.375,0.1,0.19)]
# the stripe strip: 90 - r = degrees off the middle, angle in the middle plane from the front (17 = brow edge, 180 = back)
BANDW=8.0; GAPS=[(34.5,42.5),(79.5,86.5),(126.,131.5),(135.5,141.)]; BROW=44.5
def polar(x,a): t=np.radians(a); r=90-np.asarray(x,float); return np.stack([r*np.cos(t),r*np.sin(t)],-1)
def strip_lines(lo=17.,hi=150.):
    """points along the cuts of the stripe and its outer border, so that cuts follow triangle edges"""
    A=sorted({x for g in GAPS for x in g}|{BROW}); o=[(x,a) for a in A for x in(0.,4.6,BANDW)]
    e=[lo]+A+[hi]
    for a,b in zip(e,e[1:]): m=max(1,int(round((b-a)/6.))); o+=[(BANDW,a+(b-a)*k/m) for k in range(1,m)]
    o=np.array(o); return polar(o[:,0],o[:,1])
# the Rams' horn on the cap, as directions: top edge and lower edge from the brow over the top to the tip behind the ear
HORN_TOP=[(72.5,a) for a in(8,20,40,60,80,100)]+[(69,120),(64.5,140),(56,160),(47,180),(40.5,197)]
HORN_LOW=[(49.5,a) for a in(8,20,40,60,80,100)]+[(44,120),(38.5,140),(34,160),(35,180),(40.5,197)]
def horn_lines():
    f=lambda L:spline([np.array([r*np.cos(np.radians(a)),r*np.sin(np.radians(a))]) for r,a in L],8); return f(HORN_TOP),f(HORN_LOW)
def horn_poly():
    t,l=horn_lines(); return MP(np.vstack([t,l[::-1]]))
def strip_at(q):
    q=np.asarray(q,float); r=np.hypot(q[...,0],q[...,1]); return 90-r,np.degrees(np.arctan2(q[...,1],q[...,0]))%360
class Art:
    """texture coordinates of helmet shell C, by direction"""
    def __init__(s,sc):
        T=sc.part('HI_HELMET_C'); P,U=sc.pos,sc.uv; T=np.array([t for t in T if len({tuple(P[i]) for i in t})==3]); u=U[T][:,:,0].mean(1); x=P[T][:,:,0].mean(1)
        big=np.ptp(U[T].reshape(len(T),-1)[:,::2],axis=1)+np.ptp(U[T].reshape(len(T),-1)[:,1::2],axis=1)>.004
        vv=U[T][:,:,1]; ear=(np.abs(U[T][:,:,0]-.314)<.004).all(1)
        crown=(u>.508)&(np.abs(x)<6.9)&((vv>.02)&(vv<.96)).all(1)&~ear
        # islands by connectivity
        par={}
        def f(a):
            while par.setdefault(a,a)!=a: a=par[a]
            return a
        for t in T:
            for a,b in((0,1),(1,2)): par[f(t[a])]=f(t[b])
        g={}
        for i,t in enumerate(T): g.setdefault(f(t[0]),[]).append(i)
        L=sorted(g.values(),key=len,reverse=True)[:3]; s.isl={}
        for ix in L:
            xx=P[T[ix]][:,:,0]; s.isl['crown' if xx.min()<-2 and xx.max()>2 else ('R' if xx.mean()>0 else 'L')]=T[ix]
        s.P,s.U=P,U
        k=lambda n:{tuple(P[i].round(3)) for i in np.unique(s.isl[n])}; sh=np.array(list(k('crown')&k('R'))); q=to_chart(sh); 
        s.seam=q[np.argsort(-np.arctan2(sh[:,2]-9,sh[:,1]-42))]; s.seam3=sh
        # chart of every island on the +x half; the L island is reached by mirroring
        s.tri={n:(to_chart(P[s.isl[n]]),U[s.isl[n]]) for n in('crown','R')}
        s.triL=(to_chart(P[s.isl['L']]*[-1,1,1]),U[s.isl['L']])
    def uv(s,q,n):
        Q,U=s.triL if n=='L' else s.tri[n]; out=np.zeros((len(q),2))
        a,b,c=Q[:,0],Q[:,1],Q[:,2]; D=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(b[:,1]-a[:,1]); ok=np.abs(D)>1e-6; D=np.where(ok,D,1)
        for i,p in enumerate(q):
            w1=((p[0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(p[1]-a[:,1]))/D; w2=((b[:,0]-a[:,0])*(p[1]-a[:,1])-(p[0]-a[:,0])*(b[:,1]-a[:,1]))/D; w0=1-w1-w2
            m=np.where(ok,np.minimum(np.minimum(w0,w1),w2),-9); j=int(np.argmax(m))
            if m[j]<-1e-6:     # outside: nearest point of the island
                best=(1e9,None)
                for e,f in((0,1),(1,2),(2,0)):
                    A,B=Q[:,e],Q[:,f]; E=B-A; t=np.clip(((p-A)*E).sum(1)/np.maximum((E*E).sum(1),1e-9),0,1); d=np.hypot(*(p-A-t[:,None]*E).T); k=int(np.argmin(d))
                    if d[k]<best[0]: best=(d[k],U[k,e]*(1-t[k])+U[k,f]*t[k])
                out[i]=best[1]
            else: out[i]=w0[j]*U[j,0]+w1[j]*U[j,1]+w2[j]*U[j,2]
        return out
def thin(P,pts,r):
    """points of P no closer than r to any kept point"""
    o=[]; K=list(map(tuple,pts))
    A=np.array(K) if K else np.zeros((0,2))
    for p in P:
        if len(A) and np.hypot(*(A-p).T).min()<r: continue
        A=np.vstack([A,p]); o.append(p)
    return o
def build(cap,art,step,lip,rin,groove=5,holes=3,vents=True,cuts=False,fixed=()):
    """step: spacing along lines; lip: groove shoulder offset (chart deg); rin: interior spacing"""
    inside=lambda q:poly.contains_points(q)&(np.hypot(q[:,0],q[:,1])<=89.99)
    arc=np.array([to_chart(np.array([0.,42+20*np.sin(a),9+20*np.cos(a)])) for a in np.linspace(0,2*np.pi,721)[:-1]])
    f,b=cap.outline[0],cap.outline[-1]; af,ab=np.degrees(np.arctan2(f[1],f[0])),np.degrees(np.arctan2(b[1],b[0]))%360
    A=np.radians(np.linspace(ab,af,60)); mid=np.stack([90*np.cos(A),90*np.sin(A)],1); poly=MP(np.vstack([cap.outline,mid]))
    keep=[]; 
    out=dens(cap.outline[::2] if len(cap.outline)%2 else np.vstack([cap.outline[::2],cap.outline[-1:]]),step); out=np.array([out[0]]+thin(out[1:-1],[out[0],out[-1]],step*.8)+[out[-1]])
    keep+=list(out)
    for f in fixed: keep+=list(f)                                          # small rings round the painted screws
    if cuts: sl=strip_lines(af+.8,ab-.8); keep+=[p for p in sl if dist(p[None],cap.outline)[0]>.8]; hl=np.vstack([dens(l,step*1.25) for l in horn_lines()]); keep+=thin(hl[inside(hl)],keep,step*.4)
    n=max(6,int((ab-af)/step)); A=np.radians(np.linspace(ab,af,n+1)[1:-1]); keep+=thin(np.stack([90*np.cos(A),90*np.sin(A)],1),keep,step*.5)
    us=dens(art.seam,step); us=us[(np.hypot(*us.T)<89)]; us=us[poly.contains_points(us)]; keep+=thin(us,keep,step*.45); seamline=np.vstack([art.seam[0]+(art.seam[0]-art.seam[1])*3,art.seam,art.seam[-1]+(art.seam[-1]-art.seam[-2])*3])
    H=[h for h in cap.holes][:holes] if vents else []
    for h in H:
        c=h.mean(0); keep+=[p for p in np.vstack([h,c+(h-c)*.82]) if inside(p[None])[0]]
        keep+=thin([p for p in c+(h-c)*1.55 if inside(p[None])[0]],keep,lip*.6)
    if True:                                                    # a row of points between the logo and the painted ear hole
        g=np.stack(np.meshgrid(np.arange(-80,81,1.),np.arange(-80,81,1.)),-1).reshape(-1,2); g=g[inside(g)]; u=art.uv(g,'R'); k=(np.abs(u[:,1]-.7865)<.004)&(u[:,0]>.16)&(u[:,0]<.46); keep+=thin(g[k],keep,step*.62)
        k=(np.abs(u[:,1]-.588)<.004)&(u[:,0]>.12)&(u[:,0]<.44); keep+=thin(g[k],keep,step*.8)     # and one under the logo
    for (L,dep,w) in cap.gro[:groove]:
        l=dens(L,step); t=np.gradient(l,axis=0); nn=np.stack([-t[:,1],t[:,0]],1); nn/=np.maximum(np.hypot(*nn.T),1e-9)[:,None]
        for o,rr in((0,.5),(lip*w,.45),(-lip*w,.45)):
            p=l+nn*o; p=p[inside(p)]; keep+=thin(p,keep,step*rr if o==0 else min(step*rr,lip*.62*w))
    fl=dens(cap.flap,step); cen=fl.mean(0)
    for k in(1.0,.86): p=cen+(fl-cen)*k; p=p[inside(p)]; keep+=thin(p,keep,min(step*.5,lip*.6))
    # the rounded edge
    c=np.array([0.,10.]); t=np.gradient(out,axis=0); nn=np.stack([-t[:,1],t[:,0]],1); nn/=np.hypot(*nn.T)[:,None]; g=out+nn*4.5; bad=~inside(g); g[bad]=(out-nn*4.5)[bad]; g=g[inside(g)]; keep+=thin(g,keep,step*.5)
    hexg=[np.array([x+(j%2)*rin/2,y]) for j,y in enumerate(np.arange(-90,91,rin*.866)) for x in np.arange(-90,91,rin)]; hexg=[p for p in hexg if inside(p[None])[0] and dist(p,cap.outline)[0]>rin*.4 and np.hypot(*p)<90-rin*.35]
    keep+=thin(hexg,keep,rin*.62)
    if cuts:                                                    # nothing else close to the border of the stripe strip
        q=np.array(keep); x,_=strip_at(q); own=np.array([np.hypot(*(sl-p).T).min()<1e-6 for p in q]); edge=np.array([dist(p[None],cap.outline)[0]<.3 for p in q]); keep=list(q[own|edge|(np.abs(x-BANDW)>1.7)])
    if len(fixed):
        q=np.array(keep)
        for f in fixed: c=f.mean(0); q=q[np.hypot(*(q-c).T)>np.hypot(*(f-c).T).max()*1.35]
        keep=list(q)+[p for f in fixed for p in f]
    q=np.array(keep); r=np.hypot(*q.T); q[r>89.6]*= (90/r[r>89.6])[:,None]
    T=Delaunay(q).simplices; cc=q[T].mean(1); T=T[(MP(poly.vertices).contains_points(cc))]; 
    a=q[T]; ar=np.abs((a[:,1,0]-a[:,0,0])*(a[:,2,1]-a[:,0,1])-(a[:,2,0]-a[:,0,0])*(a[:,1,1]-a[:,0,1])); T=T[ar>.15]; cc=q[T].mean(1)
    # islands
    sp=np.vstack([seamline,[[-200,seamline[-1][1]],[-200,300],[200,300],[200,seamline[0][1]]]]); crown=MP(sp).contains_points(cc); isl=np.where(crown,0,1)
    
    P=cap.P(q); N=cap.N(q); 
    V=[];tri=[];ix={}
    def vert(i,k,side):
        mid=np.hypot(*q[i])>89.8; key=(i,k,side if not(mid and k==0) else 1)
        if key not in ix:
            m=np.array([side if not mid else 0.,1,1]) if mid else np.array([side,1,1]); p=P[i]*m; nr=N[i]*(np.array([0,1,1]) if mid else np.array([side,1,1])); ix[key]=len(V); V.append([p,nr/np.linalg.norm(nr),i,k,side])
        return ix[key]
    for sd in(1,-1):
        for t,k in zip(T,isl):
            v=[vert(i,k,sd) for i in t]; p=[V[j][0] for j in v]; n=np.cross(p[1]-p[0],p[2]-p[0]); o=sum(V[j][1] for j in v)
            if len(set(v))<3 or np.linalg.norm(n)<1e-6: continue
            tri.append(v if n@o>0 else [v[0],v[2],v[1]])
    pos=np.array([v[0] for v in V]); nrm=np.array([v[1] for v in V]); uv=np.zeros((len(V),2)); I=np.array([v[2] for v in V]); K=np.array([v[3] for v in V]); Sd=np.array([v[4] for v in V])
    uv[K==2]=DARK; m=(K==1)&(Sd>0); uv[m]=art.uv(q[I[m]],'R'); m=(K==1)&(Sd<0); uv[m]=art.uv(q[I[m]],'L')
    m=(K==0)&(Sd>0); uv[m]=art.uv(q[I[m]],'crown'); m=(K==0)&(Sd<0)
    if m.any(): uv[m]=art.uvm(q[I[m]]) 
    # turned-under edge: gives the padding its visible thickness
    ob=[]; O=[i for i in range(len(q)) if dist(q[i],cap.outline)[0]<.05]; Oset=set(O); B={}
    tt=np.array(tri); from collections import Counter
    E=Counter(); D={}
    for t in tri:
        for a_,b_ in((t[0],t[1]),(t[1],t[2]),(t[2],t[0])): E[frozenset((a_,b_))]+=1; D[frozenset((a_,b_))]=(a_,b_)
    newp,newn,newu=[],[],[]; mp={}
    for e,c_ in E.items():
        a_,b_=D[e]
        if c_!=1 or I[a_] not in Oset or I[b_] not in Oset: continue
        w=[]
        for j in(a_,b_):
            if j not in mp:
                d=(pos[j]-C); L=np.linalg.norm(d); inn=C+d/L*(cap.env(q[I[j]][None])[0]+.12); mp[j]=len(pos)+len(newp); newp.append(inn); nn_=nrm[j]*.25-np.array([0,.6,0])-d/L*.2; newn.append(nn_/np.linalg.norm(nn_)); newu.append(uv[j])
            w.append(mp[j])
        tri+=[[b_,a_,w[0]],[b_,w[0],w[1]]]
    if newp: pos=np.vstack([pos,newp]); nrm=np.vstack([nrm,newn]); uv=np.vstack([uv,newu])
    return dict(pos=pos,nrm=nrm,uv=uv,tri=np.array(tri),isl=np.concatenate([K,K[list(mp)]]) if mp else K,src=np.concatenate([I,I[list(mp)]]) if mp else I),q
def uvm(s,q):
    """crown art for the mirrored half: the crown island is one piece, so sample it by true direction"""
    if not hasattr(s,'cm'): T=s.isl['crown']; s.cm=(to_chart(s.P[T]*[-1,1,1]),s.U[T])
    keep=s.tri['crown']; s.tri['crown']=s.cm; r=s.uv(q,'crown'); s.tri['crown']=keep; return r
Art.uvm=uvm
def straps(cap,seg=3):
    """the black clips: two over the brow pad down to the mask, one at each jaw corner"""
    pos,nrm,tri=[],[],[]
    side,top,front,back=cap.fn
    def box(path,wv,lift,thick):
        path=np.array(path,float); wv=np.array(wv,float); base=len(pos)
        for i,(p,n) in enumerate(path.reshape(-1,2,3)):
            for w,l,nn in((-1,0,-wv),(-1,1,n),(1,1,n),(1,0,wv)): pos.append(p+wv*w+n*(lift+thick*l)); nrm.append(nn/np.linalg.norm(nn))
        m=len(path)//2
        for i in range(m-1):
            for k in range(3):
                a,b,c,d=base+4*i+k,base+4*i+k+1,base+4*i+4+k,base+4*i+5+k; tri.extend([[a,b,c],[b,d,c]])
        for i in(0,m-1): a=base+4*i; tri.extend([[a,a+1,a+2],[a,a+2,a+3]])
    for sd in(1,-1):
        pth=[]
        for y in(49.0,47.9,46.8): q=front(5.0,y); pth+=[cap.P(q[None])[0]*[sd,1,1],cap.N(q[None])[0]*[sd,1,1]]
        n=np.array([sd*.2,-.2,1.]); n/=np.linalg.norm(n); pth+=[pth[-2]+np.array([0,-1.0,-.5]),n,np.array([sd*5.0,44.2,23.7]),n]
        box(pth,np.array([sd*.93,0,-.32])*1.05,.02,.38)
        pth=[]
        for z in(11.6,12.9,14.0): q=side(z,35.7); pth+=[cap.P(q[None])[0]*[sd,1,1],cap.N(q[None])[0]*[sd,1,1]]
        pth+=[np.array([sd*11.1,35.9,16.6]),np.array([sd*.9,0,.4])]
        box(pth,np.array([0,1.0,0])*1.0,.02,.35)
    pos=np.array(pos); nrm=np.array(nrm); t2=[]
    for t in tri:
        n=np.cross(pos[t[1]]-pos[t[0]],pos[t[2]]-pos[t[0]]); o=nrm[t].sum(0); t2.append(t if n@o>=0 else [t[0],t[2],t[1]])
    return dict(pos=pos,nrm=nrm,uv=np.tile(DARK,(len(pos),1)),tri=np.array(t2))
def merge(a,b): return dict(pos=np.vstack([a['pos'],b['pos']]),nrm=np.vstack([a['nrm'],b['nrm']]),uv=np.vstack([a['uv'],b['uv']]),tri=np.vstack([a['tri'],b['tri']+len(a['pos'])]))
HI=dict(step=6.,lip=3.6,rin=10.); LO=dict(step=17.,lip=5.0,rin=21.,groove=4,vents=False)
def both(s):
    cap=Cap(s); art=Art(s); hi,_=build(cap,art,**HI); lo,_=build(cap,art,**LO); st=straps(cap); return cap,art,merge(hi,st),merge(lo,st)

TS=256; X0,X1,Y0,Y1=-91.,91.,-78.,104.       # chart window of the detail texture (182 x 182 degrees)
def duv(q): q=np.asarray(q,float); return np.stack([(q[:,0]-X0)/(X1-X0),(Y1-q[:,1])/(Y1-Y0)],1)
BLACKQ=np.array([-86.,98.])                  # a corner no part of the cap uses: solid black
CLOTH=.085
def bake(cap,n=512):
    xs=X0+(np.arange(n)+.5)/n*(X1-X0); ys=Y1-(np.arange(n)+.5)/n*(Y1-Y0); X,Y=np.meshgrid(xs,ys); q=np.stack([X.ravel(),Y.ravel()],1); r=np.hypot(*q.T); qq=q.copy(); m=r>90; qq[m]*=((180-r[m])/r[m])[:,None]     # mirror past the midline
    H=(cap.t(qq)).reshape(n,n); R=(cap.env(qq)).reshape(n,n); px=(X1-X0)/n; d=to_dir(q).reshape(n,n,3)
    def nrm(h): P=C+d*(R+h)[...,None]; a=np.gradient(P,axis=1); b=-np.gradient(P,axis=0); N=np.cross(a,b); N/=np.maximum(np.linalg.norm(N,axis=2,keepdims=True),1e-9); s=np.sign((N*d).sum(2,keepdims=True)); return N*s
    l=np.array([0,.93,.37]); Nd,Ns=nrm(gaussian_filter(H,.5/px)),nrm(gaussian_filter(H,5.5/px)); sh=(Nd@l-Ns@l)*.62
    ao=np.clip((gaussian_filter(H,4.5/px)-H)/1.0,0,1)*.62
    v=sh-ao; blk=np.clip(-v,0,.72); wht=np.clip(v,0,.32)
    S=dist(q,cap.seam).reshape(n,n)/CM; dash=1.0
    for o,a in((.0,.42),(.3,.30)): blk=np.maximum(blk,a*np.exp(-((S-o)/.085)**2))
    e=dist(q,cap.outline).reshape(n,n)/CM; blk=np.maximum(blk,.34*np.exp(-((e-.55)/.09)**2)); blk=np.maximum(blk,.30*np.exp(-(e/.22)**2))
    f=dist(q,cap.flap).reshape(n,n)/CM; blk=np.maximum(blk,.55*np.exp(-(f/.16)**2)); ins=MP(cap.flap_poly).contains_points(q).reshape(n,n); blk=np.where(ins,np.maximum(blk,.3*np.exp(-((f-.5)/.08)**2)),np.maximum(blk,.34*np.exp(-f/.7)*(f<3)))
    rng=np.random.default_rng(7); w=gaussian_filter(rng.normal(size=(n,n)),.8); w/=w.std(); blk=np.clip(blk+.022*np.clip(w,0,2),0,1); wht=np.clip(wht+.022*np.clip(-w,0,2),0,1)
    L=np.maximum(CLOTH,wht+CLOTH*(wht>0)); a=1-(1-L)*(1-blk); col=(L*(1-blk)/a*255)[...,None]*np.ones(3)     # matte cloth: black is charcoal
    for h in cap.round:
        D=dist(q,h,True).reshape(n,n)/CM; I=MP(h).contains_points(q).reshape(n,n); k=np.where(I,np.clip(.6+D*3,0,1),np.clip(.6-D*3,0,1)*1.0); a=np.where(k>a,k,a); col=np.where((k>.3)[...,None],6,col)
    o=np.dstack([col,a*255]); blkm=(X<-76)&(Y>90); o[blkm]=(8,8,9,255)
    # average down with the colour weighted by its alpha
    k=n//TS; A=o[...,3:]/255; c=(o[...,:3]*A).reshape(TS,k,TS,k,3).sum((1,3)); aa=A.reshape(TS,k,TS,k,1).sum((1,3)); c=np.where(aa>1e-6,c/np.maximum(aa,1e-6),0); return paint_stickers(np.dstack([c,aa/k/k*255]).round().astype(np.uint8))
UC=.6345; PLAIN=np.array([.125,.064])       # stripe centre; a spot of plain shell colour on all 64 team helmets
# 64 x 64 map of the side art: where at least one team paints a flag, shield, screw or ear hole
JUNK=np.unpackbits(np.frombuffer(bytes.fromhex(
    'f80003fff0000000f80003fff0000000f8001bfff0000000f8001ffff0000000f8003ffff0000000fc003f20f0000000fc00'
    '1ffff0000000fc00f8ff10000000fc00feff90000000fc03fefff0000000fc03fefff0000000fc01fefff00000000000000f'
    'f00000000000000ff00000000000000ff00000000000000ff00000000000000ff00000000000000ff00000000000000fd000'
    '00000000000fc000000000000000000000000000000000000000000000000000000000000000000000000000000000000000'
    '0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000'
    '0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000'
    '0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000'
    '00000000000fd00000000000000ff00000000000000ff00000000000000ff00000000000000ff00000000000000ff0000000'
    '0000000ff00000000000000ff0000000ff81ffffe0000000ff83ffffe0000000ff83fffff0000000ff80fffff0000000ff80'
    'ffff70000000ff801ffff000000000003ffcf000000000003ffff000000000001ffff000000000001ffff0000000000007ff'
    'f0000000000007fff0000000'),np.uint8)).reshape(64,64).astype(bool)
SNAPS=[(.195,.23,.022),(.195,.772,.022),(.1975,.424,.009),(.1975,.576,.009)]    # screws inside the logo area, both halves
#: the logo on the side: size, height, shift; and whether it may reach down to where some clubs paint the ear hole's rim
VIEWS=((.77,.008,0.,False),(.77,.008,0.,True),(.97,.0,0.,False))      # every club / a logo with a long foot (Buccaneers, Falcons) / large (Ravens)
PANEL=np.array([.0285,.955])               # a second plain spot; the Rams texture paints it yellow
KSIGN=1
def side_uv(u,view=0):
    """the logo at 77 percent and higher, as clubs put it on the cap; u: helmet art coordinates of the side islands"""
    SCALE,LIFT,SHIFT,_=VIEWS[view]; v0=np.where(u[:,1]<.5,.317,.683); up=np.where(u[:,1]<.5,1,-1); return np.stack([.30+(u[:,0]-.30-SHIFT)/SCALE,v0+(u[:,1]-v0-up*LIFT)/SCALE],1)
def touches(u,foot=False):
    """does this triangle of the picture (3 x 2) cover painted hardware?"""
    lo,hi=u.min(0),u.max(0); w=np.arange(0,1.001,.1); q=np.array([u[0]*(1-a)*(1-b)+u[1]*a*(1-b)+u[2]*b for a in w for b in w]); g=np.clip((q*64).astype(int),0,63); b=np.minimum(q[:,1],1-q[:,1]); g=g[~((b>.168)&(b<.19)&(q[:,0]<.42))] if foot else g
    return bool(JUNK[g[:,1],g[:,0]].any()) or any((np.hypot(q[:,0]-x,q[:,1]-y)<r*.8).any() for x,y,r in SNAPS)
# angle over the head -> place along the stripe; three screws on the middle line (.316-.328, .543-.559, .727-.738) are left out
VMAP=([17.,79.5,86.5,126.,131.5,135.5,141.,209.],[.108,.305,.340,.532,.568,.590,.612,.718])
def clean(uv,tri,isl,pos,yellow,view=0):
    """the stripe keeps to its own strip of the picture; side triangles off the logo window or over painted hardware become plain shell"""
    uv=uv.copy(); c=isl==0; pc=to_chart(pos*np.where(pos[:,:1]<0,[-1,1,1],[1,1,1])); x=(90-np.hypot(*pc.T))*np.where(pos[:,0]<0,-1,1); ku=.0575/BANDW*KSIGN; near=np.abs(x)<=BANDW+.05
    uv[c,0]=UC+ku*np.clip(x[c],-BANDW,BANDW); uv[c,1]=np.interp(strip_at(pc[c])[1],*VMAP)
    S=~c; half=uv[:,1]<.5; uv[S]=side_uv(uv[S],view); art=np.zeros(len(tri),bool); hal=np.where(half,0,1)
    T=tri.copy(); extra=[];src=[]; n=len(uv); cache={}
    for i,t in enumerate(tri):
        spot=int(yellow[i])
        if isl[t[0]]==0:                                        # crown: beside the stripe nothing but shell colour is wanted
            if (np.abs(x[t])<BANDW+.05).all(): continue
        else:
            u=uv[t]; h=hal[t[0]]; a,b=u[:,0],np.where(u[:,1]<.5,u[:,1],1-u[:,1])        # b: the same window on both halves
            ok=((u[:,1]<.5)==(h==0)).all() and a.min()>.004 and a.max()<.50 and b.min()>.03 and b.max()<.445 and not (a.min()<.115 and (b.min()<.205 or b.max()>.43)) and not (a.max()>.44 and (b.min()<.24 or b.max()>.39))
            if ok and not touches(u,VIEWS[view][3]): art[i]=True; continue
            on=[min(abs(np.hypot(p[0]-x_,p[1]-y_)/r_-1.3) for x_,y_,r_ in SNAPS)<.12 for p in u]
            if all(on) and VIEWS[view][0]==VIEWS[0][0]:
                art[i]=True                                          # the small spot over a painted screw takes the colour beside it
                for k_,j in enumerate(t):
                    if (j,'s',t[0]) not in cache: cache[j,'s',t[0]]=n+len(extra); extra.append(uv[t[0]]); src.append(j)
                    T[i,k_]=cache[j,'s',t[0]]
                continue
            spot=int(yellow[i])
        for k_,j in enumerate(t):
            if (j,spot) not in cache: cache[j,spot]=n+len(extra); extra.append(PANEL if spot else PLAIN); src.append(j)
            T[i,k_]=cache[j,spot]
    return (np.vstack([uv,extra]) if extra else uv),T,np.array(src,int),art
def make(cap,art,**kw):
    m,q=build2(cap,art,**kw); return m
def screw_rings(art,n=6): return [screw_ring(art,k,n) for k in(0,2)]
def screw_ring(art,k=0,n=6):
    """chart points round the place where the helmet art has a screw inside the logo area"""
    g=np.arange(-80,81,1.); Q=np.stack(np.meshgrid(g,g),-1).reshape(-1,2); Q=Q[np.hypot(*Q.T)<78]; u=side_uv(art.uv(Q,'R')); lower=u[:,1].mean()>.5; x,y,r=SNAPS[k+lower]
    w=np.radians(np.arange(n)*360/n); want=np.stack([x+r*1.3*np.cos(w),y+r*1.3*np.sin(w)],1); from scipy.interpolate import LinearNDInterpolator
    _,j=np.unique(u.round(4),axis=0,return_index=True); return LinearNDInterpolator(u[j],Q[j])(want)
def build2(cap,art,step,lip,rin,groove=5,holes=3,cuts=True):
    """mesh in the chart -> (base, detail) parts"""
    saved=cap.N; cap.N=lambda q,h=None: saved(q,5.0)
    inside=None
    m,q=build(cap,art,step,lip,rin,groove=groove,holes=holes,cuts=cuts,fixed=screw_rings(art)); 
    m['true']=m['uv'].copy()
    for f in screw_rings(art):                                  # pull each ring together: the logo closes over the screw
      c=f.mean(0); Q=q[m['src']]; near=(np.hypot(*(Q[:,None]-f[None]).transpose(2,0,1)).min(1)<.3)&(m['isl']!=0); z=c+(Q[near]-c)*.25; right=m['pos'][near][:,0]>0
      m['true'][near]=np.where(right[:,None],art.uv(z,'R'),art.uv(z,'L')); X=np.where(m['pos'][near][:,:1]<0,-1,1)*[1,0,0]+[0,1,1]; m['pos'][near]=cap.P(z)*X; m['nrm'][near]=cap.N(z)*X; q=np.vstack([q,z]); m['src']=m['src'].copy(); m['src'][near]=len(q)-len(z)+np.arange(len(z))
    cap.N=saved; return m,q
def compact(m):
    u,inv=np.unique(np.asarray(m['tri']).ravel(),return_inverse=True); return dict(pos=m['pos'][u],nrm=m['nrm'][u],uv=m['uv'][u],tri=inv.reshape(-1,3))
def weld(m):
    k={};mp=[];keep=[]
    for i in range(len(m['pos'])):
        key=tuple(m['pos'][i].round(3))+tuple(m['uv'][i].round(4))+tuple(m['nrm'][i].round(1))
        if key not in k: k[key]=len(keep); keep.append(i)
        mp.append(k[key])
    t=np.array(mp)[m['tri']]; t=t[(t[:,0]!=t[:,1])&(t[:,1]!=t[:,2])&(t[:,0]!=t[:,2])]; return dict(pos=m['pos'][keep],nrm=m['nrm'][keep],uv=m['uv'][keep],tri=t)
def yellow_at(cap,art,q):
    """the Rams' yellow at chart points: a panel beside the crown seam over front and top (2026 photos), the helmet's horn behind"""
    q=np.asarray(q,float); return horn_poly().contains_points(q).astype(float)
def plates(cap):
    """white name plate between the clips and white name band under the back edge; both carry the club's own lettering"""
    side,top,front,back=cap.fn; pos,nrm,uv,tri=[],[],[],[]
    def grid(rows,n0,uvf,flip):
        b=len(pos); w=len(rows[0])
        for r in rows:
            for p in r: pos.append(p[0]); nrm.append(p[1]); uv.append(p[2])
        for i in range(len(rows)-1):
            for j in range(w-1):
                a=b+i*w+j; t=[[a,a+1,a+w],[a+1,a+w+1,a+w]]; tri.extend([x[::-1] for x in t] if flip else t)
    xs=np.linspace(-3.7,3.7,7); R=[]
    for y,dz,sc,v in((47.15,.16,.90,.318),(46.0,.42,1.,.362),(44.75,.52,.97,.412)):
        r=[]
        for x in xs:
            q=front(abs(x)*sc,max(y,46.45)); p=cap.P(q[None])[0]*[np.sign(x) or 1,1,1]; p=np.array([x*sc,y,p[2]+dz]); n=np.array([x*.09,.12,1.]); r.append((p,n/np.linalg.norm(n),(.742+(x+3.7)/7.4*.236,v)))
        R.append(r)
    grid(R,0,0,False)
    xs=np.linspace(-7.4,7.4,11); R=[]
    for dy,v,out in((.45,.228,.12),(-1.1,.268,.50),(-2.9,.306,.25)):
        r=[]
        for x in xs:
            q=back(abs(x),36.1+max(0,abs(x)-2)**1.6*.10); p=cap.P(q[None])[0]; y0=36.1+max(0,abs(x)-2)**1.6*.10; n=np.array([x*.11,0,-1.]); n/=np.linalg.norm(n); p=np.array([x,y0+dy,p[2]])+n*out; r.append((p,n,(.742+np.clip((-x+4.)/8.,0,1)*.236,v)))
        R.append(r)
    grid(R,0,0,True); return dict(pos=np.array(pos),nrm=np.array(nrm),uv=np.array(uv),tri=np.array(tri))
STICK=[((3.9,41.0),1.35,.95,(232,4,252,16)),((-3.9,41.0),.95,1.2,(236,20,252,40))]      # flag, shield: place at the back, half size, cell of the detail picture
def stickers(cap):
    """the flag and the league shield on the back pad (2026 photos: Packers, Colts, Falcons)"""
    back=cap.fn[3]; pos,nrm,uv,tri=[],[],[],[]
    for (cx,cy),hw,hh,(x0,y0,x1,y1) in STICK:
        b=len(pos)
        for dy in(1,-1):
            for dx in(-1,1):
                x,y=cx+dx*hw,cy+dy*hh; qq=back(abs(x),y)[None]; m=np.array([np.sign(x),1,1]); n=cap.N(qq)[0]*m; pos.append(cap.P(qq)[0]*m+n*.14); nrm.append(n); uv.append(((x1-.5 if dx<0 else x0+.5)/256,(y0+.5 if dy>0 else y1-.5)/256))
        tri+=[[b,b+2,b+1],[b+1,b+2,b+3]]
    P=np.array(pos); T=[t if np.cross(P[t[1]]-P[t[0]],P[t[2]]-P[t[0]])@nrm[t[0]]>0 else [t[0],t[2],t[1]] for t in tri]; return dict(pos=P,nrm=np.array(nrm),uv=np.array(uv),tri=np.array(T))
def paint_stickers(o):
    from PIL import ImageDraw
    w=h=1; f=Image.new('RGB',(190,100),'white'); d=ImageDraw.Draw(f)
    for i in range(0,13,2): d.rectangle((0,i*100/13,190,(i+1)*100/13),fill=(178,34,52))
    d.rectangle((0,0,76,100*7/13),fill=(60,59,110)); [d.ellipse((6+i*11.5-1.8+(j%2)*5.7,5+j*5.4-1.8,6+i*11.5+1.8+(j%2)*5.7,5+j*5.4+1.8),fill='white') for j in range(9) for i in range(6-(j%2))]
    sh=Image.open(io.BytesIO(base64.b64decode(SHIELD)))
    for im,(_,_,_,(x0,y0,x1,y1)) in zip((f.convert('RGBA'),sh),STICK): o[y0:y1,x0:x1]=np.array(im.resize((x1-x0,y1-y0),Image.LANCZOS))
    return o
#: the league's official shield, reduced to the cell's size
SHIELD=(
    'iVBORw0KGgoAAAANSUhEUgAAABAAAAAUCAYAAACEYr13AAAECklEQVR4nHWUa0zVdRjHv7/f//e/nAuHQ8I54CAjE0NILjPLiEGItkVzks1eNFs6yyQgR69ga7woNtt0c6u13HJhOFvWmGxKmcRpMq'
    '2JDVm28ICM4nI4B4Rz5dz+///TC9nCFz7b8+7zvPleHng8HkFEEhGx1eX9/V4VAIhoLxE1AkB/v1clIr6Gkzwej8Cjhoi2nDw3OH+iZ8BPRCWPBGcDwbNEVEdEDiKyEFHRUnClvf2ziyEUHSSUvEOt'
    'n14IBZaiHURUtMo4iKhuNhA8y7q6f6FLV2+huCjP77BbUt4pf553ellM3L6Lhobt9MzmfCQSOrvy+zgK1zv0osJcXzgaV8a8PnfDrm3g9/6ZTUkKJ01V3ae+vFzwbOkTIp6I6ofe3kXth19hu3eUsE'
    '+a95A726pvLcoXp073F1g0zc1kRhNTs2muKrIIR1bYtG+RZKtieqfmKSvDJvbUlLE79+ZQU7kJ04Egm5lbFP/6l0m2CHPat0iRSJxpihAcAGRZwKLKTBESV4TEHnNYoSoCR/ZVg4jQcfIH6GkdNlVm'
    'iiRxTZWZkCUAgDBME5oqQ7VaEAsEkZOdiSvDXvT8dAs37kzhTO91zI2M4/HnipHptCN2PwKLpsCiKtANE6zp+LfG5KSPV23Jhy1nHUL3g7AKDoMI8aQOi+CwOzOQSKYRi8TgcGYgQQxDN8dQuMFNIp'
    'bSsW9nOQ53f4yV7VWwVr+IQGsrXG1tCH/3DUzThJFIwHngAILdZ5Dx3lEoR5vxldOKodFJcCRTWMlwIlG+DWPHTyCs2bEYjiP12huY9S3CePd9UEsboqUV8PkWEHmqGLpuIBxNgDMGDgCcM6iuHCCZ'
    'QHJwENr6PAhNhZqTjdTobag52XC8sANCkqDY7RBCAuf8gYgP8shA8Ti0wkKEe3thplKAaYIpCsJ9fUhPTcFWWwsYBqCnH0oyZ4yIyTKMRBKOvY3gmZnQfT5wTYMZCiG3qwsF58+DkkkwVQXPykL8ow'
    '7o8/Ngqkrc4LKExQWTBq8iMT4ObWc90sEQIElgmgWk64CiIB2OILW0jJmmJvDLfZA1xdR1k4uayo1/n/txpLjq4DF9M4vDUvU8s/7xGze9YywyfBP2+dfBAGjDN2jDy3Umyivo7pOluHh9Qby5e+sY'
    'I6KSz78f6hkYnalw5TiRaxXY5LKhbuM6I7u/V4KhI3TkA+Pna39KE2Edvmga/tkA6ssKRpr3V7/FVruvAHj16wue2kl/6Gn/crRsPph01ddXgqJRDFz7C3kue8CdZRstdDvHDu1/6VcAlxhjKRARX6'
    'uqReEgoqxIJN7SeOyLZOOHp5PBWLyFiLKsykPo/7dExDwej+js9AgAfA3QQkQta13r7PSI1TfIAOA/HIL/xhEO7cAAAAAASUVORK5CYII=')
def helmet_spot(cap,art,p):
    """a point of the helmet's side art -> chart direction on the cap where that art now sits"""
    from scipy.interpolate import LinearNDInterpolator
    g=np.arange(-80,81,2.); Q=np.stack(np.meshgrid(g,g),-1).reshape(-1,2); Q=Q[np.hypot(*Q.T)<78]; s_='R'
    u=side_uv(art.uv(Q,s_)); _,j=np.unique(u.round(4),axis=0,return_index=True); return LinearNDInterpolator(u[j],Q[j])(art.uv(to_chart(p),s_))
DIGIT_MOVE=np.array([0.,0.])
def split(q,U,T,X):
    """every triangle into four"""
    q,U,X=list(q),list(U),list(np.broadcast_to(X,(len(q),3))); mid={}; out=[]
    def m(a,b):
        k=(min(a,b),max(a,b))
        if k not in mid: mid[k]=len(q); q.append((q[a]+q[b])/2); U.append((U[a]+U[b])/2); X.append(X[a])
        return mid[k]
    for a,b,c in T: d,e,f=m(a,b),m(b,c),m(c,a); out+=[[a,d,f],[d,b,e],[f,e,c],[d,e,f]]
    return np.array(q),np.array(U),np.array(out),np.array(X)
def digits(cap,art,sc,lift):
    """player number: beside the logo on both sides (Chargers) and split around the stripe on the brow pad (Steelers); left and right digit"""
    o=[]
    for part in('NUMBER_helmet_E_L','NUMBER_helmet_E_R'):
        T=np.array([t for t in sc.part(part) if len(set(t))==3]); i=np.unique(T); P=sc.pos[i]; U=sc.uv[i]; mp={k:n for n,k in enumerate(i)}; T=np.vectorize(mp.get)(T); X=np.sign(P[:,:1])*[1,0,0]+[0,1,1]; q=helmet_spot(cap,art,P*X)
        for _ in range(2): q,U,T,X=split(q,U,T,X)                # fine enough to follow the padding
        q=q+DIGIT_MOVE; n=cap.N(q); o.append(dict(pos=(cap.P(q)+n*lift)*X,nrm=n*X,uv=U,tri=T))
    front=cap.fn[2]
    for c in(-2.35,2.35):
        pos,nrm,uv,tri=[],[],[],[]
        for r,y in enumerate((50.6,48.9,47.2)):
            for k,x in enumerate((c-1.05,c+1.05)): q=front(abs(x),y)[None]; X=np.array([np.sign(x),1,1]); n=cap.N(q)[0]*X; pos.append(cap.P(q)[0]*X+n*.3); nrm.append(n); uv.append((.05+k*.16,r*.25))
        for r in range(2): a=2*r; tri+=[[a,a+2,a+1],[a+1,a+2,a+3]]
        o.append(dict(pos=np.array(pos),nrm=np.array(nrm),uv=np.array(uv),tri=np.array(tri)))
    return o
def cut(m,sel): return weld(compact(dict(m,tri=m['tri'][sel])))
def pieces(cap,art,s_c,lift,strap=True,**kw):
    """-> shell, detail, three versions of the stripe (running through, cut at the seams, none on the brow pad), name plates, digits, three versions of the logo area"""
    m,q=build2(cap,art,**kw); isl=m['isl']; P=m['pos']; pc=P*np.where(P[:,:1]<0,[-1,1,1],[1,1,1]); qc=to_chart(pc)
    yellow=horn_poly().contains_points(q[m['src']][m['tri']].mean(1)); looks=[]
    for v in range(len(VIEWS)):
        uv,T,src,art_=clean(m['uv'] if v<2 else m['true'],m['tri'],isl,P,yellow,v); ext=lambda a:np.vstack([a,a[src]]) if len(src) else a; looks.append((dict(pos=ext(P),nrm=ext(m['nrm']),uv=uv,tri=T),art_))
    base=looks[0][0]; logo=np.any([a for _,a in looks],0)
    d=dict(pos=P+m['nrm']*lift,nrm=m['nrm'],uv=duv(qc),tri=m['tri'])
    if strap: s=straps(cap); s['uv']=np.tile(duv(BLACKQ[None]),(len(s['pos']),1)); d=merge(merge(d,s),stickers(cap))
    x,a=strip_at(q[m['src']][m['tri']].mean(1)); crown=isl[m['tri'][:,0]]==0;     gap=np.zeros(len(a),bool)
    for lo,hi in GAPS: gap|=(a>lo)&(a<hi)
    band=crown&(x<BANDW)&(gap|(a<BROW))
    bd=dict(base,uv=base['uv'].copy())                         # inside a seam the stripe repeats one row of the picture: no screw shows
    for (lo,hi),v in zip(GAPS[1:],(.305,.532,.590)): j=np.unique(base['tri'][band&(a>lo)&(a<hi)]); k=np.abs(bd['uv'][j]-PLAIN).max(1)>.01; bd['uv'][j[k],1]=v
    def plain(sel):
        b=dict(bd,tri=base['tri'].copy()); n=len(b['pos']); j=np.unique(b['tri'][sel&band]); mp=np.zeros(n,int); mp[j]=n+np.arange(len(j)); b['pos']=np.vstack([b['pos'],b['pos'][j]]); b['nrm']=np.vstack([b['nrm'],b['nrm'][j]]); b['uv']=np.vstack([b['uv'],np.tile(PLAIN,(len(j),1))]); b['tri'][sel&band]=mp[b['tri'][sel&band]]; return cut(b,band)
    return cut(base,~band&~logo),weld(compact(d)),[cut(bd,band),plain(gap),plain(a<BROW)],plates(cap),digits(cap,art,s_c,.2),[cut(b,logo) for b,_ in looks]
def club_texture(cap,art,n=128,k=4):
    """the Rams' cap in the cap's own layout: blue cloth, yellow panels"""
    from scipy.interpolate import LinearNDInterpolator
    blue,gold=np.array([11.0, 57.0, 154.0])/255,np.array([252.0, 207.0, 0.0])/255           # the club's own helmet art (kit 23)
    g=np.arange(-90,91,1.); Q=np.stack(np.meshgrid(g,g),-1).reshape(-1,2); Q=Q[np.hypot(*Q.T)<90]; y=np.zeros((n*k,n*k)); c=(np.arange(n*k)+.5)/(n*k); G=np.stack(np.meshgrid(c,c),-1)
    for side in 'RL':
        u=art.uv(Q,side); d=np.hypot(*(np.roll(u,1,0)-u).T); val=yellow_at(cap,art,Q); u=side_uv(u); _,j=np.unique(u.round(4),axis=0,return_index=True); z=LinearNDInterpolator(u[j],val[j],0.)(G); half=(G[...,1]<.5) if u[:,1].mean()<.5 else (G[...,1]>=.5); y=np.where(half,z,y)
    y=(gaussian_filter(y,1.6)>.5).astype(float); r=int(PANEL[1]*n*k),int(PANEL[0]*n*k); s=2*k; y[r[0]-s:r[0]+s,r[1]-s:r[1]+s]=1; p=int(PLAIN[1]*n*k),int(PLAIN[0]*n*k); y[p[0]-s:p[0]+s,p[1]-s:p[1]+s]=0; y[:,int(.55*n*k):]=0
    y=y.reshape(n,k,n,k).mean((1,3))[...,None]; return ((blue*(1-y)+gold*y)*255).round().astype(np.uint8)

# ------------------------------------------------------------------------------------------------ game data

def strips_of(tri):
    """Triangle strips that keep every triangle's winding; joined into one list with repeated indices."""
    tri=[tuple(int(x) for x in t) for t in tri]; edge={}
    for i,t in enumerate(tri):
        for k in range(3): edge.setdefault((t[k],t[(k+1)%3]),[]).append(i)
    used=[False]*len(tri); out=[]
    def grow(i,k,mark):
        t=tri[i]; s=[t[k],t[(k+1)%3],t[(k+2)%3]]; seen={i}
        while True:
            a,b=s[-2],s[-1]; e=(b,a) if len(s)%2 else (a,b)   # the next triangle's directed edge
            n=next((j for j in edge.get(e,()) if not used[j] and j not in seen),None)
            if n is None: break
            seen.add(n); s.append(next(v for v in tri[n] if v not in e))
        if mark:
            for j in seen: used[j]=True
        return s,seen
    for i in range(len(tri)):
        if used[i]: continue
        k=max(range(3),key=lambda k:len(grow(i,k,False)[0])); s,_=grow(i,k,True); out.append(s)
    one=list(out[0])
    for s in out[1:]:
        one+=[one[-1],s[0]]
        if len(one)%2: one.append(s[0])
        one+=s
    return one
def strip_triangles(s):
    return [((s[i],s[i+1],s[i+2]) if i%2==0 else (s[i+1],s[i],s[i+2])) for i in range(len(s)-2) if len({s[i],s[i+1],s[i+2]})==3]
def canonical(t):
    k=t.index(min(t)); return t[k:]+t[:k]
def ordered(m):
    """vertices renumbered in the order the strip meets them: short draw commands"""
    s=strips_of(m['tri']); new={}; 
    for i in s: new.setdefault(i,len(new))
    old=sorted(new,key=new.get); r=dict(pos=m['pos'][old],nrm=m['nrm'][old],uv=m['uv'][old],strip=[new[i] for i in s])
    want=Counter(canonical((new[int(a)],new[int(b)],new[int(c)])) for a,b,c in m['tri']); got=Counter(canonical(t) for t in strip_triangles(r['strip']))
    assert want==got,'the strips do not hold exactly the mesh'
    return r
def tangent_frame(m):
    P,U,N=m['pos'],m['uv'],m['nrm']; T=np.zeros_like(P); B=np.zeros_like(P)
    for a,b,c in strip_triangles(m['strip']):
        e,f=P[b]-P[a],P[c]-P[a]; (x,y),(z,w)=U[b]-U[a],U[c]-U[a]; r=x*w-z*y
        if abs(r)<1e-12: continue
        for i in (a,b,c): T[i]+=(e*w-f*y)/r; B[i]+=(f*x-e*z)/r
    n=N/np.linalg.norm(N,axis=1,keepdims=True); T-=n*(T*n).sum(1,keepdims=True); bad=np.linalg.norm(T,axis=1)<1e-9; T[bad]=np.cross(n[bad],[0.,0.,1.])
    T/=np.maximum(np.linalg.norm(T,axis=1,keepdims=True),1e-9); X=np.cross(n,T); s=np.sign((X*B).sum(1,keepdims=True)); s[s==0]=1; return T,X*s
#: (scene, part) -> triangle the first strip starts from; only the order of the list changes, not the mesh. The list that starts at
#: triangle 0 happened to number 19 corners in a row like a list of the original player model (release comparison, 12/22).
FIRST_TRIANGLE={('o3c114','GCAP_s0'):1}
def encode(sc,m,selector,offset,first=0):
    m=ordered(dict(m,tri=np.roll(m['tri'],-first,axis=0))); out=bytearray(); three=len(sc.L.streams)==3; us=struct.unpack_from('<4f',sc.d,sc.L.shape+0x30)
    if three: T,B=tangent_frame(m)
    for i,p in enumerate(m['pos']+offset):
        q=[models.encode_normshort(float((p[a]-sc.off[a])/sc.scale)) for a in range(3)]; n=m['nrm'][i]/np.linalg.norm(m['nrm'][i])
        out+=struct.pack('<3hI',*q,models.encode_normpacked3(*map(float,n)))+struct.pack('<2hh',*models.uv_from_gltf(float(m['uv'][i][0]),float(m['uv'][i][1]),us[:2],us[2:]),selector)
        if three: out+=struct.pack('<2I',models.encode_normpacked3(*map(float,T[i])),models.encode_normpacked3(*map(float,B[i])))
    return dict(vertices=len(m['pos']),triangles=len(strip_triangles(m['strip'])),records=base64.b64encode(bytes(out)).decode(),strip=m['strip'])
MATERIALS=('GCAP_shell','GCAP_l0','GCAP_l1','GCAP_l2','GCAP_s0','GCAP_s1','GCAP_s2','GCAP_plate','GCAP_detail','GCAP_n0','GCAP_n1','GCAP_n2','GCAP_n3')
HEAD_JOINT=29                                   # the head in the close-up body's joint list
BODY_SLOT=51                                    # a free place in the skin palette of the close-up body's neck roll: the head
def in_order(p): shell,detail,stripes,plate,number,logos=p; return dict(zip(MATERIALS,(shell,*logos,*stripes,plate,detail,*number)))
def shape(sc):
    """(close-up parts, distance parts, RGBA detail texture, the Rams' texture)"""
    cap=Cap(sc); art=Art(sc); return in_order(pieces(cap,art,sc,.03,step=5.5,lip=3.4,rin=9.5)),in_order(pieces(cap,art,sc,.05,step=13.,lip=5.,rin=16.,groove=2,holes=0)),bake(cap),club_texture(cap,art)
def document(outer3):
    rows=hs._chunks(outer3); hi,body,lo=(Sc(k,hs.decode_span(hs._chunk_span(outer3,rows[i]))) for k,i in (('o3c115',115),('o3c114',114),('o3c113',113)))
    H,L,tex,rams=shape(hi); sel=int(lo.sel[lo.part('HI_HELMET_C')[0][0]])
    return dict(schema='nfl2k5-guardian-cap-nxt/2',palette=[[BODY_SLOT,HEAD_JOINT,[[HEAD_JOINT,1.0]]]],scenes={'o3c114':{n:encode(body,m,3*BODY_SLOT,LO_OFFSET,FIRST_TRIANGLE.get(('o3c114',n),0)) for n,m in H.items()},'o3c113':{n:encode(lo,m,sel,LO_OFFSET,FIRST_TRIANGLE.get(('o3c113',n),0)) for n,m in L.items()}}),tex,rams
def main(argv=None):
    a=list(sys.argv[1:] if argv is None else argv); check='--check' in a; a=[x for x in a if x!='--check']; doc,tex,rams=document(Path(a[0]).read_bytes()); text=json.dumps(doc,separators=(',',':'),sort_keys=True)+'\n'
    if check:
        ok=(DATA/'geometry.json').read_text()==text and np.array_equal(np.array(Image.open(DATA/'detail.png')),tex) and np.array_equal(np.array(Image.open(DATA/'rams.png')),rams); print('current' if ok else 'STALE'); return 0 if ok else 1
    DATA.mkdir(parents=True,exist_ok=True); (DATA/'geometry.json').write_text(text); Image.fromarray(tex,'RGBA').save(DATA/'detail.png'); Image.fromarray(rams,'RGB').save(DATA/'rams.png')
    for k,v in doc['scenes'].items(): print(k,{n:(p['vertices'],p['triangles'],len(p['strip'])) for n,p in v.items()})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
