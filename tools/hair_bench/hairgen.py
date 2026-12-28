"""Strand based hair cards: guides grown from the scalp, draped over head, neck and jersey, turned into layered ribbons."""
import sys; sys.path.insert(0,__import__('os').environ.get('B81_WORK','.')+'/beta81-feedback-1222/hair/work')
import numpy as np, hrend as h, pose
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
R=h.rig(); hi,body=R['hi'],R['body']; C0=np.array([0,42.,8.])
def samples(P,T,step=.45):
    out=[];nn=[]; N=h.smooth(P,T)
    for t in T:
        a,b,c=P[t]; m=max(np.linalg.norm(b-a),np.linalg.norm(c-a),np.linalg.norm(c-b)); k=max(1,int(m/step))
        for i in range(k+1):
            for j in range(k+1-i):
                w=np.array([1-(i+j)/k,i/k,j/k]); out.append(w@P[t]); nn.append(w@N[t])
    nn=np.array(nn); return np.array(out),nn/np.maximum(np.linalg.norm(nn,axis=1,keepdims=True),1e-9)
def orient(p,n,c): s=np.sign(((p-c)*n).sum(1)); return n*np.where(s==0,1,s)[:,None]
class World:
    def __init__(s,P=None,helmet=None):
        P=hi.pos if P is None else P
        hp,hn=samples(P,hi.tris(['SKIN_skull','SKIN_neck','SKIN_face'])); axis=np.stack([hp[:,0]*0,np.clip(hp[:,1],30,44),np.full(len(hp),8.)],1); hn=orient(hp,hn,axis)
        bp,bn=samples(pose.posed_body()[0]-h.B,body.tris(['UNIF_jersey','UNIF_sleeve']),.9); cx=np.stack([np.clip(bp[:,0],-14,14),np.minimum(bp[:,1],8.),np.full(len(bp),4.)],1); bn=orient(bp,bn,cx)
        s.sets=[(cKDTree(hp),hp,hn),(cKDTree(bp),bp,bn)]
        if helmet:
            sp,sn=samples(hi.pos,hi.tris([helmet])); s.shell=(cKDTree(sp),sp,orient(sp,sn,np.stack([sp[:,0]*0,np.clip(sp[:,1],38,46),np.full(len(sp),9.)],1)))
    def sd(s,p,which=(0,1)):
        best=np.full(len(p),1e9);g=np.zeros_like(p)
        for k in which:
            t,q,n=s.sets[k]; d,i=t.query(p,k=4); w=1/(d+.05); w/=w.sum(1,keepdims=True); nn=(n[i]*w[...,None]).sum(1); nn/=np.maximum(np.linalg.norm(nn,axis=1,keepdims=True),1e-9)
            v=((p-(q[i]*w[...,None]).sum(1))*nn).sum(1); m=v<best; best[m]=v[m]; g[m]=nn[m]
        return best,g
def scalp_point(P,T,dirs,c=C0):
    a,b,cc=P[T[:,0]],P[T[:,1]],P[T[:,2]]; e1,e2=b-a,cc-a; out=np.full((len(dirs),3),np.nan)
    for i,d in enumerate(dirs):
        pv=np.cross(d,e2); det=(e1*pv).sum(1); ok=abs(det)>1e-9; inv=np.where(ok,1/np.where(ok,det,1),0); tv=c-a; u=(tv*pv).sum(1)*inv; qv=np.cross(tv,e1); v=(d*qv).sum(1)*inv; t=(e2*qv).sum(1)*inv
        m=ok&(u>=-1e-6)&(v>=-1e-6)&(u+v<=1+1e-6)&(t>0)
        if m.any(): out[i]=c+d*t[m].max()
    return out
COL=None
def collar():
    """crest of the jersey collar per direction (0 = straight back): radius and height, head frame. The jersey is closed against the neck."""
    global COL
    if COL is None:
        P=pose.posed_body()[0]-h.B; q,_=samples(P,body.tris(['UNIF_jersey']),.5); a=np.degrees(np.arctan2(q[:,0],-(q[:,2]-9))); rr=np.hypot(q[:,0],q[:,2]-9); A=np.arange(-180,181,5); R_=[];Y=[]
        for x in A: m=(abs((a-x+180)%360-180)<5)&(rr<13.2); i=np.argmax(q[m,1]-.0*rr[m]); R_.append(rr[m][i]); Y.append(q[m,1][i])
        COL=(A,gaussian_filter1d(np.array(R_),1,mode='wrap'),gaussian_filter1d(np.array(Y),1,mode='wrap'))
    return COL
RIMQ=None
def rim_height(p):
    """height of the shell's lower edge at each point's direction"""
    global RIMQ
    if RIMQ is None:
        q=hi.pos[np.unique(hi.tris(['HI_HELMET_C']))]; a=np.degrees(np.arctan2(q[:,0],-(q[:,2]-9))); A=np.arange(-180,181,5); r=[]
        for x in A:
            m=abs((a-x+180)%360-180)<8; r.append(q[m][:,1].min() if m.any() else 40.)
        RIMQ=(A,gaussian_filter1d(np.array(r),1.,mode='wrap'))
    return np.interp(np.degrees(np.arctan2(p[:,0],-(p[:,2]-9))),*RIMQ)
def solve(W,p,off,ob,shell,throat,it=3,over=0.,wide=0.):
    """push points out of the head, over the jersey, away from the throat, and (helmet on) inside the shell above the rim"""
    for _ in range(it):
        for which,o,lim in(((0,),off,-2.5),((1,),ob,-6.)):
            s,g=W.sd(p,which); push=np.clip(o-s,0,1.6)*(s>lim); p=p+g*push[:,None]
        if over:
            A,Rc,Yc=collar(); a=np.degrees(np.arctan2(p[:,0],-(p[:,2]-9))); r=np.hypot(p[:,0],p[:,2]-9); rc=np.interp(a,A,Rc)+.5; yc=np.interp(a,A,Yc)+ob; m=(abs(a)<over)&(r<rc)&(p[:,1]<yc)
            if m.any():   # over the crest: mostly straight back, only a little sideways
                t=np.radians(a[m]*.45); f=np.minimum(rc[m]+.1-r[m],.55)+.02; p[m,0]+=np.sin(t)*f; p[m,2]-=np.cos(t)*f; e=np.clip((rc[m]-r[m])/2.5,0,1); p[m,1]=np.maximum(p[m,1],yc[m]-.0*e)
        if wide:
            m=(p[:,1]<33)&(p[:,2]<2)&(abs(p[:,0])>wide); p[m,0]-=np.sign(p[m,0])*np.minimum(abs(p[m,0])-wide,.5)
        if throat:
            a=np.degrees(np.arctan2(p[:,0],p[:,2]-5)); m=(p[:,1]<31)&(abs(a)<throat)
            if m.any(): r=np.hypot(p[m,0],p[m,2]-5); t=np.radians(np.sign(a[m]+1e-6)*(abs(a[m])+np.minimum(throat-abs(a[m]),7))); p[m,0]=np.sin(t)*r; p[m,2]=5+np.cos(t)*r
        if shell:
            m=p[:,1]>rim_height(p)-.2
            if m.any():
                k,q,n=W.shell; d,i=k.query(p[m],k=3); s=((p[m]-q[i].mean(1))*n[i].mean(1)).sum(1); p[m]-=n[i].mean(1)*np.clip(s+.45,0,2)[:,None]
    return p
def grow(W,roots,d0,length,off,*,lock=0.,step=.6,grav=.16,keep=.86,off_body=None,wave=0.,wl=7.,rng=None,shell=False,throat=0.,ahead=2.6,over=0.,wide=0.,**_):
    """guides (n,64,3). off = clearance per strand, length per strand"""
    n=len(roots); p=roots.copy(); d=d0/np.linalg.norm(d0,axis=1,keepdims=True); K=int(np.ceil(length.max()/step)); out=[p.copy()]; ph=(rng or np.random).uniform(0,6.28,(n,2)); ob=off if off_body is None else off_body
    for k in range(K):
        d=d*keep+np.array([0,-grav,0]); s,g=W.sd(p+d/np.linalg.norm(d,axis=1,keepdims=True)*ahead,(1,)); m=(s<ob+.2)&(s>-6)   # look ahead: turn over the collar and pads
        g=g*np.array([.35,1,1]); g/=np.maximum(np.linalg.norm(g,axis=1,keepdims=True),1e-9); d[m]+=g[m]*.30; dn=(d*g).sum(1); q=m&(dn<0); d[q]-=g[q]*dn[q,None]*.45
        d/=np.linalg.norm(d,axis=1,keepdims=True); q=p+d*step; o_=np.minimum(off,.15+k*step*.55); q=solve(W,q,o_,np.minimum(ob,o_+.2),shell,throat,2,over,wide); v=q-p; L=np.linalg.norm(v,axis=1,keepdims=True); v/=np.maximum(L,1e-9); p=p+v*np.clip(L,step*.7,step*1.25); d=d*.55+v*.45; out.append(p.copy())
    G=np.stack(out,1); acc=np.concatenate([np.zeros((n,1)),np.cumsum(np.linalg.norm(np.diff(G,axis=1),axis=2),1)],1); res=[]
    for i in range(n):
        g=gaussian_filter1d(G[i],2.0,axis=0,mode='nearest'); g[0]=G[i,0]; res.append(np.stack([np.interp(np.linspace(0,length[i],64),acc[i],g[:,a]) for a in range(3)],1))
    G=np.array(res); t=np.linspace(0,1,64)[None,:,None]
    if lock:   # neighbouring strands gather into locks toward the ends
        k=max(2,n//3); E=G[:,-1]; c=E[(rng or np.random).choice(n,k,replace=False)]; q=np.argmin(((E[:,None]-c[None])**2).sum(2),1)
        for a in range(k):
            i=np.where(q==a)[0]
            if len(i)>1 and np.ptp(E[i],0).max()<9: G[i]+=(G[i].mean(0,keepdims=True)-G[i])*lock*np.clip((t-.35)/.65,0,1)**1.5
    if wave:
        s=t[...,0]*length[:,None]; T=np.gradient(G,axis=1); T/=np.maximum(np.linalg.norm(T,axis=2,keepdims=True),1e-9); _,g=W.sd(G.reshape(-1,3)); g=g.reshape(G.shape); S=np.cross(T,g); S/=np.maximum(np.linalg.norm(S,axis=2,keepdims=True),1e-9)
        a=wave*np.clip((s-(0 if shell else 6))/10,0,1); G=G+S*(a*np.sin(s/wl*6.28+ph[:,:1]))[...,None]+g*(a*.25*(1+np.sin(s/wl*6.28*.8+ph[:,1:])))[...,None]
    q=G[:,1:].reshape(-1,3); r=lambda x:np.repeat(x,63); G[:,1:]=solve(W,q,np.minimum(r(off),.2+(t[:,1:,0]*length[:,None]).ravel()*.55)*.8,np.minimum(r(ob),9)*.8,shell,throat,3,over,wide).reshape(n,63,3)
    G=gaussian_filter1d(G,.9,axis=1,mode='nearest'); return G
def ribbons(W,G,width,col,segs,*,tilt=None,taper=(.55,1.,.75),vr=(0,1),ncol=8,rng=None,centre=None,rnd=.1):
    """cards along the guides. col: atlas column per card. returns verts, tris, normals, uv"""
    P=[];T=[];N=[];U=[]; b=0; cen=np.array([0,40.,6.]) if centre is None else centre
    for i,g in enumerate(G):
        t=np.linspace(0,1,segs+1); idx=t*63; ft=np.gradient(g,axis=0); ft/=np.maximum(np.linalg.norm(ft,axis=1,keepdims=True),1e-9); _,fn=W.sd(g); fn=gaussian_filter1d(fn,4.,axis=0,mode='nearest'); fs=np.cross(ft,fn); fs/=np.maximum(np.linalg.norm(fs,axis=1,keepdims=True),1e-9)
        for k in range(1,64):
            if fs[k]@fs[k-1]<0: fs[k]*=-1
        fs=gaussian_filter1d(fs,6.,axis=0,mode='nearest'); fs-=ft*(fs*ft).sum(1,keepdims=True); fs/=np.maximum(np.linalg.norm(fs,axis=1,keepdims=True),1e-9); fm=np.cross(fs,ft); fm*=np.sign((fm*fn).sum())
        cv=np.concatenate([[0],np.cumsum(.25+6*np.linalg.norm(np.diff(ft,axis=0),axis=1))]); idx=np.interp(t*cv[-1],cv,np.arange(64)); t=idx/63.   # more rings where it bends
        at=lambda X:np.stack([np.interp(idx,np.arange(64),X[:,c]) for c in range(3)],1); q=at(g); side=at(fs); nn=at(fm); nn/=np.linalg.norm(nn,axis=1,keepdims=True)
        a=0 if tilt is None else tilt[i]; side=side*np.cos(a)+nn*np.sin(a)
        w=width[i]*np.interp(t,[0,.35,1],taper)/2; on=q-cen; on[:,1]*=.45; on/=np.linalg.norm(on,axis=1,keepdims=True); shade=nn*.55+on*.6
        u0=(col[i]+.03)/ncol;u1=(col[i]+.97)/ncol; fl=(rng.random()<.5) if rng is not None else False
        for k in range(segs+1):
            for s in(-1,1):
                P.append(q[k]+side[k]*s*w[k]); m=shade[k]+side[k]*s*rnd; N.append(m/np.linalg.norm(m)); U.append((u1 if (s>0)!=fl else u0,vr[0]+(vr[1]-vr[0])*t[k]))
        for k in range(segs):
            a0=b+2*k; T+=[(a0,a0+1,a0+2),(a0+1,a0+3,a0+2)]
        b+=2*(segs+1)
    return np.array(P),np.array(T),np.array(N),np.array(U)
def merge(parts):
    P=[];T=[];N=[];U=[];b=0
    for p,t,n,u in parts: P.append(p);T.append(t+b);N.append(n);U.append(u);b+=len(p)
    return tuple(np.concatenate(x) for x in(P,T,N,U))
# ---- strand atlas -------------------------------------------------------------------------------------------------
import numba as nb
@nb.njit(cache=True)
def _stroke(C,A,xs,w,c,al):
    H,Wd=A.shape
    for y in range(len(xs)):
        x=xs[y]
        if x<0: continue
        ww=w[y]
        for X in range(int(x-ww-1),int(x+ww+2)):
            if X<0 or X>=Wd: continue
            k=min(1.,max(0.,ww+.5-abs(X+.5-x)))*al[y]
            if k<=0: continue
            for q in range(3): C[y,X,q]=C[y,X,q]*(1-k)+c[y,q]*k
            A[y,X]=A[y,X]+(1-A[y,X])*k
def atlas(cols,size=256,ncol=8,ss=4,seed=1):
    """cols: list of dicts(root,mid,tip rgb; dense,end,dark,wave,count). RGBA float array"""
    rng=np.random.default_rng(seed); H=size*ss; cw=size//ncol*ss; out=np.zeros((H,H,4),np.float32); y=np.arange(H)/H
    for i,c in enumerate(cols):
        C=np.zeros((H,cw,3),np.float32);A=np.zeros((H,cw),np.float32); base=np.stack([np.interp(y,[0,c.get('knee',.4),1],[c['root'][k],c['mid'][k],c['tip'][k]]) for k in range(3)],1)*c.get('dark',1.); C[:]=base[:,None]*.72; sheen=1+c.get('sheen',.22)*np.exp(-((y-.2)/.09)**2)
        n=c.get('count',150); order=np.sort(rng.random(n)); clumps=np.linspace(.12,.88,c.get('clumps',4))+rng.uniform(-.06,.06,c.get('clumps',4)); cl_l=rng.uniform(1-c.get('lock',.16),1+c.get('lock',.16),len(clumps))
        for j in range(n):
            top=order[j]; x0=rng.uniform(.03,.97); cl=clumps[np.argmin(abs(clumps-x0))]; pull=c.get('pull',.45)*np.clip((y-.45)/.55,0,1)**1.3
            x=x0*(1-pull)+cl*pull; ph=rng.uniform(0,6.28); x=x+c.get('wave',.02)*np.sin(y*c.get('wf',9)+ph*.3+cl*9)*np.clip(y*2,0,1)+.012*np.sin(y*23+ph)
            e=1-(1-c.get('end',.62))*rng.random()**c.get('endp',1.); st=c.get('start',0.)*rng.random()
            cj=int(np.argmin(abs(clumps-x0))); tw=.5+.5*np.sin(y*c.get('tw',7)+cl*17); lum=(.78+.34*top)*rng.uniform(.88,1.12)*cl_l[cj]; hue=rng.normal(0,.02,3); col=np.clip(base*(lum*(.9+.2*tw))[:,None]*(1+hue)*sheen[:,None],0,1).astype(np.float32)
            w=np.full(H,rng.uniform(.35,.8)*ss*.5); w*=np.clip((e-y)/.12,0,1)**.6; al=np.where((y<e)&(y>=st),1.,0.)*np.clip((y-st)/.04+.001,0,1)*rng.uniform(.75,1)
            _stroke(C,A,(x*cw).astype(np.float64),w.astype(np.float64),col,al.astype(np.float64))
        d=c.get('dense',.5); fill=np.clip((d-y)/.18,0,1)*np.clip((y-c.get('start',0))/.05+(c.get('start',0)==0),0,1); xx=np.arange(cw)/cw; ed=np.clip(np.minimum(xx,1-xx)/.10,0,1); fill=fill[:,None]*ed[None]; A=np.maximum(A,fill)
        A*=np.clip(np.minimum(xx,1-xx)/.03,0,1)[None]
        out[:,i*cw:(i+1)*cw,:3]=C; out[:,i*cw:(i+1)*cw,3]=A
    o=out.reshape(size,ss,size,ss,4); a=o[...,3:4]; rgb=(o[...,:3]*np.maximum(a,1e-4)).mean((1,3))/np.maximum(a,1e-4).mean((1,3)); return np.concatenate([rgb,a.mean((1,3))],-1).astype(np.float32)
