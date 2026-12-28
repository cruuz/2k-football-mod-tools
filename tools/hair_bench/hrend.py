"""Hair render bench: the game's own scenes, blended and depth-tested the way the game sets the hair material. numba, no Blender."""
import sys,math,functools
WT=__import__('os').environ.get('B81_WORK','.')+'/b81-hair/wt'; sys.path[:0]=[WT,WT+'/tools']
import numpy as np, numba as nb
from PIL import Image
from mod_editor.core import nfl2k5_hair_styles as hs
import nfl2k5_hair_styles_generate as gen
F=__import__('os').environ.get('B81_WORK','.')+'/beta81-feedback-1222/'
OUT3=F+'equipment/work/outer3.bin'
B=gen.BODY_FROM_HEAD
@nb.njit(cache=True,fastmath=True)
def _tri(C,Z,S,W,N,UV,T,tex,col,ref,zw,blend,L,LW,amb,two):
    H,Wd=Z.shape; th,tw=tex.shape[:2]
    for t in range(T.shape[0]):
        i,j,k=T[t]; ax,ay,az=S[i];bx,by,bz=S[j];cx,cy,cz=S[k]
        if az<1 or bz<1 or cz<1: continue
        d=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(d)<1e-9: continue
        x0=max(0,int(min(ax,bx,cx)));x1=min(Wd-1,int(max(ax,bx,cx))+1);y0=max(0,int(min(ay,by,cy)));y1=min(H-1,int(max(ay,by,cy))+1)
        for y in range(y0,y1+1):
            for x in range(x0,x1+1):
                px=x+.5;py=y+.5
                w0=((by-cy)*(px-cx)+(cx-bx)*(py-cy))/d; w1=((cy-ay)*(px-cx)+(ax-cx)*(py-cy))/d; w2=1-w0-w1
                if w0<0 or w1<0 or w2<0: continue
                p0=w0/az;p1=w1/bz;p2=w2/cz;z=1/(p0+p1+p2)
                if z>=Z[y,x]: continue
                p0*=z;p1*=z;p2*=z
                u=(p0*UV[i,0]+p1*UV[j,0]+p2*UV[k,0])*tw-.5;v=(p0*UV[i,1]+p1*UV[j,1]+p2*UV[k,1])*th-.5
                iu=math.floor(u);iv=math.floor(v);fu=u-iu;fv=v-iv
                r=0.;g=0.;b=0.;a=0.
                for dy in range(2):
                    for dx in range(2):
                        q=(fu if dx else 1-fu)*(fv if dy else 1-fv); X=min(max(iu+dx,0),tw-1);Y=min(max(iv+dy,0),th-1)
                        r+=q*tex[Y,X,0];g+=q*tex[Y,X,1];b+=q*tex[Y,X,2];a+=q*tex[Y,X,3]
                if a<ref: continue
                nx=p0*N[i,0]+p1*N[j,0]+p2*N[k,0];ny=p0*N[i,1]+p1*N[j,1]+p2*N[k,1];nz=p0*N[i,2]+p1*N[j,2]+p2*N[k,2]
                n=math.sqrt(nx*nx+ny*ny+nz*nz)+1e-9; s=amb
                for l in range(L.shape[0]):
                    q=(nx*L[l,0]+ny*L[l,1]+nz*L[l,2])/n
                    if two and q<0: q=-q*.4
                    if q>0: s+=LW[l]*q
                if not blend: a=1.
                C[y,x,0]=C[y,x,0]*(1-a)+a*r*col[0]*s;C[y,x,1]=C[y,x,1]*(1-a)+a*g*col[1]*s;C[y,x,2]=C[y,x,2]*(1-a)+a*b*col[2]*s
                if zw: Z[y,x]=z
WHITE=np.ones((1,1,4),np.float32)
class View:
    def __init__(s,yaw,pitch=4.,dist=95.,target=(0,38.,3.),fov=30.,size=520,ss=2,bg=(.33,.35,.38),key=(.45,.75,.6)):
        s.ss=ss;s.n=size*ss;s.C=np.zeros((s.n,s.n,3),np.float32);s.C[:]=bg;s.Z=np.full((s.n,s.n),1e9,np.float32)
        t=np.array(target,float);y,p=math.radians(yaw),math.radians(pitch); e=t+dist*np.array([math.sin(y)*math.cos(p),math.sin(p),math.cos(y)*math.cos(p)])
        f=(t-e)/np.linalg.norm(t-e);r=np.cross(f,(0,1,0));r/=np.linalg.norm(r);u=np.cross(r,f);s.e,s.f,s.r,s.u=e,f,r,u;s.k=.5*s.n/math.tan(math.radians(fov)/2)
        k=np.array(key,float);k=k[0]*r+k[1]*u-k[2]*f; L=np.array([k,-f*.4+u*.5-r*.8,(0,1,0)],float);s.L=(L/np.linalg.norm(L,axis=1,keepdims=True)).astype(np.float64);s.LW=np.array([.62,.2,.16])
    def draw(s,P,T,N,UV=None,tex=None,col=(1,1,1),ref=.008,zw=True,blend=False,amb=.36,two=False):
        if len(T)==0:return
        d=P-s.e;z=d@s.f;S=np.stack([s.n/2+s.k*(d@s.r)/z,s.n/2-s.k*(d@s.u)/z,z],1)
        _tri(s.C,s.Z,S,P,N,np.zeros((len(P),2)) if UV is None else UV,T.astype(np.int64),WHITE if tex is None else tex,np.array(col,float),ref,zw,blend,s.L,s.LW,amb,two)
    def image(s):
        c=np.clip(s.C,0,1); 
        if s.ss>1: c=c.reshape(s.n//s.ss,s.ss,s.n//s.ss,s.ss,3).mean((1,3))
        return Image.fromarray((c*255+.5).astype(np.uint8))
def smooth(P,T,weld=True):
    """vertex normals from the geometry, welded by position"""
    key=np.round(P*50).astype(np.int64); _,inv=np.unique(key,axis=0,return_inverse=True); inv=inv.ravel()
    fn=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); A=np.zeros((inv.max()+1,3))
    for k in range(3): np.add.at(A,inv[T[:,k]],fn)
    N=A[inv]; return N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-9)
def load(p): return np.asarray(Image.open(p).convert('RGBA'),np.float32)/255
@functools.lru_cache(1)
def rig():
    raw=open(OUT3,'rb').read(); ch=hs._chunks(raw); d={i:hs.decode_span(hs._chunk_span(raw,ch[i])) for i in(113,114,115)}
    tx=hs._tool('nfl_txtr'); T={}
    for k,(i,span) in hs._texture_spans(raw).items():
        c=tx.parse_chunks(span)[0];o,_=tx.decode_chunk(span,c);t=tx.parse_texture(o,c);T[k]=np.frombuffer(tx.texture_to_rgba(o,c,t),np.uint8).reshape(t.height,t.width,4).astype(np.float32)/255
    return dict(hi=gen.Scene('o3c115',d[115]),body=gen.Scene('o3c114',d[114]),lo=gen.Scene('o3c113',d[113]),tex=T)
