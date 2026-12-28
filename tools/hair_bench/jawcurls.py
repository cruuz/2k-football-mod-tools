"""loose curls to the jaw, full at the sides, half over the ears (Goedert, Stafford, Drake Thomas and others): a closed
shape like the afro's with many round, drooping curls on it, and a texture of loose ringlets instead of coils"""
import coils
from coils import *
from curltop import single
JA=[0,20,45,60,75,90,105,130,180]; JE=[27,26,20,11,3,-4,-13,-25,-30]
class edge:
    def __enter__(s): s.o=(coils.AZ,coils.EL,coils.LOW); coils.AZ,coils.EL,coils.LOW=JA,JE,0.
    def __exit__(s,*a): coils.AZ,coils.EL,coils.LOW=s.o
def tex_curls(root,mid,tip,seed=5):
    """right half like coil_tex (closed field on top, tuft below, roots at the bottom), with loose ringlets: bundles of
    parallel strands that run in S-shaped arcs. The left half is not used"""
    rng=np.random.default_rng(seed); H=512; r,m,t=lin(root),lin(mid),lin(tip)
    def ringlets(n,at,wrap,R):
        """round ribbons: each ringlet is a broad band (dark edges, lit where it turns outwards) drawn over the ones before"""
        L=np.full((H,H),-1.,np.float32)
        for i in range(n):
            y,x=at(); ra=rng.uniform(*R); a0=rng.uniform(0,6.28); turn=rng.uniform(2.6,5.2)*rng.choice((-1,1)); w=ra*rng.uniform(.30,.46); th=np.linspace(0,1,int(ra*9)); e=rng.uniform(.6,.95); lit=rng.uniform(.45,1.); drop=rng.uniform(10,40); ph=rng.uniform(0,6.28)
            for o in np.arange(-w/2,w/2,.9):
                u=o/(w/2); q=ra*(1-.35*th)+o*np.interp(th,[0,.15,.8,1],[.5,1,1,.2]); X=x+q*np.cos(a0+turn*th); Y=y+q*e*np.sin(a0+turn*th)+th*drop; l=lit*(.10+.90*np.clip(.5+.5*np.sin(a0+turn*th*1.+4.2),0,1)**1.3)*(1-.75*u*u)*(.80+.20*np.sin(u*9+ph))
                if wrap: X%=H; Y%=H
                ok=(X>=1)&(X<H-2)&(Y>=1)&(Y<H-2); Xi,Yi=X[ok].astype(int),Y[ok].astype(int); L[Yi,Xi]=l[ok]; L[Yi+1,Xi]=l[ok]; L[Yi,Xi+1]=l[ok]
        return L
    col=lambda v:np.where(v[...,None]<.45,r+(m-r)*np.clip(v/.45,0,1)[...,None],m+(t-m)*np.clip((v-.45)/.55,0,1)[...,None])
    out=np.zeros((1024,1024,4),np.float32); md='wrap'
    L=ringlets(150,lambda:rng.uniform(0,H,2),True,(44,100)); big=gaussian_filter(rng.normal(0,1,(H,H)),30,mode=md); big/=big.std(); v=np.clip(gaussian_filter(np.maximum(L,0),.8,mode=md)*(1+.18*big),0,1.1); out[:H,H:,:3]=col(v); out[:H,H:,3]=1
    g=lambda:(H*(1-min(.95,abs(rng.normal(0,.44)))),H*(.5+np.clip(rng.normal(0,.21),-.44,.44))); L=ringlets(64,g,False,(38,84)); yy,xx=np.mgrid[0:H,0:H]; fuzz=gaussian_filter(rng.normal(0,1,(H,H)),12); fuzz/=fuzz.std(); core=((xx/H-.5)/.34)**2+((1-yy/H)/.60)**2; core=np.clip((1.+.3*fuzz-core)*5,0,1)
    a=np.maximum(gaussian_filter((L>=0).astype(np.float32),1.),core); a*=np.clip(np.minimum(xx,H-1-xx)/18,0,1)*np.clip(yy/18,0,1); v=np.clip(gaussian_filter(np.maximum(L,0),.8)*1.02+.05,0,1.1); out[H:,H:,:3]=col(v); out[H:,H:,3]=np.clip(a*1.15,0,1)
    o=out.reshape(256,4,256,4,4); A=o[...,3:]; rgb=(o[...,:3]*np.maximum(A,1e-3)).mean((1,3))/np.maximum(A,1e-3).mean((1,3)); return np.concatenate([rgb,A.mean((1,3))],-1).astype(np.float32)
def thick(a,e):
    a=abs(np.asarray(a)); side=np.interp(a,[0,40,70,100,140,180],[1.6,1.9,2.1,2.4,2.2,1.9]); f=np.interp(e,[-30,-5,30,60,90],[.75,1.,1.,0.,0.]); return side*f+2.1*(1-f)
def jaw(P,seed=3,n=140,size=(3.9,5.4)):
    with edge():
        return merge([cap(P,lambda a,e:thick(a,e)*.74,seed,bands=22,rows=7,lump=.55),tufts(P,thick,n=n,seed=seed+2,size=size,sink=.6,droop=.5,tilt=1.),
            fringe(P,30,seed+20,(2.8,4.2),az=170,lean=(.75,-.45,-.05),drop=2.2),*[single(P,lambda a,e:thick(a,e),k,seed+s,az,el,z,o) for k,s,az,el,z,o in((24,41,(-70,70),(34,80),(3.6,5.),.7),(40,43,(70,290),(-16,50),(3.6,5.2),.75))]])
BROWN=((26,19,14),(82,63,47),(146,117,88)); BLACK=((10,8,7),(32,27,25),(82,72,66))
