"""locs or hair tied high at the crown: thin ropes pulled flat over the top of the head into a tie, loose ends above it"""
import sys; sys.path.insert(0,__import__('os').environ.get('B81_WORK','.')+'/beta81-feedback-1222/hair/work')
from coils import *
def nz(v): return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-9)
def card(path,side,width,c,nrm,v0=0.,v1=1.):
    k=len(path); t=np.linspace(0,1,k); P=[];N=[];U=[];T=[]; u0,u1=c/8+.004,(c+1)/8-.004
    for i in range(k):
        for s,u in((-1,u0),(1,u1)): P.append(path[i]+side[i]*s*width[i]/2); N.append(nrm[i]); U.append((u,1-(v0+(v1-v0)*t[i])))
    for i in range(k-1): a=2*i; T+=[(a,a+1,a+2),(a+1,a+3,a+2)]
    return P,T,N,U
def join(L):
    P=[];T=[];N=[];U=[]
    for p,t,n,u in L: b=len(P); P+=list(p);N+=list(n);U+=list(u);T+=[(x+b,y+b,z+b) for x,y,z in t]
    return np.array(P),np.array(T),nz(np.array(N)),np.array(U)
def topknot(P,seed=5,at=(0,80),flat=22,ends=92,length=(7.0,10.2),front=16,lift=.20,start=9.,reach=.8,wide=1.85,cw=1.08,fl=.95):
    r=np.random.default_rng(seed); g=dirs_from(np.array([at[0]]),np.array([at[1]]))[0]; G=skull_at(P,g[None])[0]; L=[]
    x=nz(np.cross([1.,0,0],g)); y=np.cross(g,x)                    # directions around the tie
    for i in range(flat):                                         # flat ropes from the fade line up to the tie
        a=i/flat*2*np.pi; w=nz(np.cos(a)*x+np.sin(a)*y); far=nz(g*np.cos(reach)+w*np.sin(reach)); ths=np.linspace(.12,reach,40); D=nz(g[None]*np.cos(ths)[:,None]+w[None]*np.sin(ths)[:,None])
        el=np.degrees(np.arcsin(D[:,1])); az=np.degrees(np.arctan2(D[:,0],D[:,2])); ok=el>low(az)+start; k=len(ths) if ok.all() else int(np.argmin(ok)); th=np.linspace(ths[max(k-1,3)],.12,6); D=nz(g[None]*np.cos(th)[:,None]+w[None]*np.sin(th)[:,None]); q=skull_at(P,D)
        h_=np.interp(np.linspace(0,1,6),[0,.2,1],[.04,lift,lift*1.6])+(i%2)*.06; q=q+D*h_[:,None]; s=nz(np.cross(D,-w[None]+0*D)); s=nz(np.cross(np.gradient(q,axis=0),D)); L.append(card(q,s,2*np.pi*9.3*np.sin(th)/flat*1.28+.12,i%4,D,.05,.62))
    fw=np.array([0,0,1.]); fa=np.arctan2(fw@y,fw@x); top=G+g*1.25
    for i in range(8):                                            # the tie: a short upright tube of ropes
        a=i/8*2*np.pi; w=np.cos(a)*x+np.sin(a)*y; s=np.cross(g,w); p=np.array([G+w*1.35-g*.1,G+w*.95+g*.75,G+w*1.25+g*1.6]); L.append(card(p,np.array([s]*3),np.array([1.25,.95,1.2]),i%4,np.array([w,w,nz(w+g*.4)]),.05,.4))
    for i in range(ends):                                         # loose ends: up and out, then falling over
        a=i*2.39996+r.uniform(-.3,.3); o=(i+.5)/ends; f=i>=ends-front    # the last ones fall over the front of the hairline
        if f: a=fa+r.uniform(-.75,.75); o=r.uniform(.72,.95)
        w=np.cos(a)*x+np.sin(a)*y; tilt=.25+1.45*o**.62+r.uniform(-.12,.12); d=nz(g*np.cos(tilt)+w*np.sin(tilt)); l=r.uniform(*length)*(fl if f else 1.); t=np.linspace(0,1,5)
        q=top+w*wide*o+d[None]*(l*t)[:,None]-np.array([0,1.,0])[None]*(t**2.1*l*(.22+.50*o))[:,None]; q+=np.cross(d,g)[None]*(np.sin(t*3.1+r.uniform(0,6))*.3)[:,None]
        R=np.linalg.norm(q-C0,axis=1); sk=np.linalg.norm(skull_at(P,nz(q-C0))-C0,axis=1)+.45; q=C0+nz(q-C0)*np.maximum(R,sk)[:,None]      # never into the head
        T_=nz(np.gradient(q,axis=0)); s=nz(np.cross(T_,nz(q-top-0*g+g*.01+w*.2))+r.normal(0,.35,3)); s=nz(s-(s*T_).sum(1,keepdims=True)*T_); nn=nz((q-(G+g*1.5))+g*1.2); L.append(card(q,s,np.interp(t,[0,.3,1],[1.2*cw,1.95*cw,1.6*cw]),r.integers(0,4),nn,.0,1.))
    return join(L)
if __name__=='__main__':
    m=topknot(hi.pos if not hasattr(hi,'pos0') else hi.pos0); print([a.shape for a in m]); np.savez('topknot_meshes.npz',**{f'topknot_off_{i}':m[i] for i in range(4)})
