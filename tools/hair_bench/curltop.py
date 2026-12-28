"""high curls, short sides (Mahomes and others): a springy top that starts where the fade ends and falls a little over the edge; the sides stay as painted on the head"""
import coils
from coils import *
TOPEDGE=[32.5,32,30.5,28,26,24,21,19]; TA=[0,20,45,70,90,115,150,180]
class edge:          # the coil builders ask coils.AZ/EL/LOW for the hairline: give them the edge of the top instead
    def __enter__(s): s.o=(coils.AZ,coils.EL,coils.LOW); coils.AZ,coils.EL,coils.LOW=TA,TOPEDGE,0.
    def __exit__(s,*a): coils.AZ,coils.EL,coils.LOW=s.o
def ring(P,n,seed,lo,hi,size,front=60.):
    """small single curls below the edge, thinning out downwards at an uneven depth: no line where the curls end (not on the forehead)"""
    rng=np.random.default_rng(seed); A=np.linspace(-180,180,n,endpoint=False)+rng.uniform(-4,4,n); wav=2.2*np.sin(np.radians(A)*5+1)+1.6*np.sin(np.radians(A)*11+2); dep=lo+(hi-lo)*rng.random(n)**1.6; e=np.interp(abs(A),TA,TOPEDGE)-np.where(abs(A)<front,.6,dep+wav); D=dirs_from(A,e); q=skull_at(P,D); PP=[];TT=[];NN=[];UU=[]; b=0
    for i in range(n):
        t=rng.normal(0,1,3); t-=D[i]*(t@D[i]); t+=np.array([0,-.9,0]); d=t/np.linalg.norm(t)*.95+D[i]*.04; d/=np.linalg.norm(d); s=np.cross(d,D[i]); s/=np.linalg.norm(s); w=rng.uniform(*size)*(1-.45*(dep[i]-lo)/max(hi-lo,1e-3)); o=q[i]+D[i]*.12-d*w*.3; f=rng.random()<.5
        for v,k in((.985,0),(.53,1)):
            for sd in(-1,1): PP.append(o+d*w*.95*k+s*sd*w*.5); nn=D[i]+s*sd*.3; NN.append(nn/np.linalg.norm(nn)); UU.append((.505 if (sd<0)!=f else .995,v))
        TT+=[(b,b+1,b+2),(b+1,b+3,b+2)]; b+=4
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
def single(P,th,n,seed,az=(-80,80),el=(38,84),size=(2.3,3.2),out=.62):
    """single curls that roll out of the mass at the top and in front: round, as wide as long, lying more than standing"""
    rng=np.random.default_rng(seed); az=rng.uniform(*az,n); el=rng.uniform(*el,n); D=dirs_from(az,el); q=skull_at(P,D); PP=[];TT=[];NN=[];UU=[]; b=0
    for i in range(n):
        t=rng.normal(0,1,3); t-=D[i]*(t@D[i]); t/=np.linalg.norm(t); d=D[i]*out+t*.6+np.array([0,.05,.12]); d/=np.linalg.norm(d); s=np.cross(d,D[i]); s/=np.linalg.norm(s); w=rng.uniform(*size); L=w*rng.uniform(.8,1.); o=q[i]+D[i]*float(th(0,el[i]))*rng.uniform(.8,1.); f=rng.random()<.5
        for v,k in((.985,0),(.53,1)):
            for sd in(-1,1): PP.append(o+d*L*k+s*sd*w*.5); nn=D[i]*.9+d*.4+s*sd*.35; NN.append(nn/np.linalg.norm(nn)); UU.append((.505 if (sd<0)!=f else .995,v))
        TT+=[(b,b+1,b+2),(b+1,b+3,b+2)]; b+=4
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
def over(P,part,top=(35,34,31,28,24,12,-2,-7),az=(0,25,50,75,95,120,150,180),clear=.95):
    """curls that hang down to the headband's upper edge lie on it as whole curls; nothing cuts through the cloth"""
    V=np.array(part[0],float); d=V-C0; a=abs(np.degrees(np.arctan2(d[:,0],d[:,2]))); e=np.degrees(np.arcsin(d[:,1]/np.linalg.norm(d,axis=1))); s,g=World(P).sd(V,(0,)); m=e<np.interp(a,az,top)+4; V=V+g*np.clip(clear-s,0,1.5)[:,None]*m[:,None]; return (V,)+tuple(part[1:])
def brown(path=F+'../b81-hair/wt/tools/hair_bench/baseline1/coils_dark.png'):
    """the curls' own texture: coils_dark, a little warmer, lit parts and the tips of the locks dark brown as in daylight"""
    from PIL import Image
    t=np.asarray(Image.open(path).convert('RGBA'),np.float32)/255; r=t[...,:3]; l=r.max(2); y=np.arange(256)/255.; lit=np.clip((l-.07)/.16,0,1)
    tip=np.zeros((256,256)); tip[128:,128:]=np.clip((.86-np.linspace(0,1,128))/.7,0,1)[:,None]; tip[:128,128:]=.35
    m=np.clip(.25*lit+.75*tip*(.6+.4*lit),0,1)[...,None]; w=np.array((1.10,1.0,.88)); o=r*w*(1+.15*lit[...,None]); o=o*(1-m)+np.array((92,63,42))/255*(.45+.45*tip[...,None]+.6*lit[...,None])*m
    return np.dstack([np.clip(o,0,1),t[...,3]]).astype(np.float32)
def curl_top(P,seed=1,h_=2.6,n=112,size=(2.5,3.8)):
    th=lambda a,e:np.interp(e,[15,30,42,58,78,90],[.12*h_,.38*h_,.86*h_,h_,.88*h_,.72*h_])
    with edge(): return merge([cap(P,th,seed,bands=22,rows=5,lump=.6,repeat=(.105,.105)),over(P,tufts(P,th,n=n,seed=seed+4,size=size,sink=.62,droop=.05,tilt=.85)),over(P,fringe(P,10,seed+20,(3.,4.2),az=36,lean=(1.0,.35,-.1),drop=2.2)),ring(P,64,seed+31,.5,9.,(1.5,2.5)),single(P,th,22,seed+41),single(P,th,18,seed+43,(-78,78),(22,46),(2.8,3.8),.95),single(P,th,12,seed+45,(-70,70),(46,72),(2.8,3.6),.8),single(P,th,18,seed+47,(75,285),(52,86),(2.4,3.3),.85)])
