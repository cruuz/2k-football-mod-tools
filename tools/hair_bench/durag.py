"""do-rag: satin cloth close to the skull, seam over the middle, straight band on the forehead, knot, flap and two tails at the nape"""
from coils import *
from locks import taut
RA=[0,30,60,85,100,120,150,180]; RE=[8,7.5,5.5,4.5,4,-24,-39,-43]        # edge of the cloth: elevation per azimuth, over the ear
def rag_low(az): return np.interp(abs((np.asarray(az)+180)%360-180),RA,RE)
def cloth_tex(light=(104,104,110),base=(9,9,10),seed=3,S=512):
    """left 3/4: the cloth, front at the top, back at the bottom, folds run front to back; right 1/4: flap and tails"""
    rng=np.random.default_rng(seed); out=np.zeros((S,S,4),np.float32); b,l=lin(base),lin(light); y=np.arange(S)/S; w=S*3//4; x=(np.arange(w)+.5)/w
    f=np.zeros((S,w))
    for i in range(26):      # folds: faint on the front, deeper toward the knot
        c=rng.uniform(0,1); dr=rng.uniform(-.05,.05); ww=rng.uniform(.006,.020); f+=rng.uniform(.4,1.)*np.exp(-((x[None]-(c+dr*y[:,None]))/ww)**2)*np.interp(y,[0,.25,.6,1],[.12,.35,.8,1.])[:,None]
    f=f/np.percentile(f,99); sheen=np.exp(-((y-.20)/.10)**2)[:,None]*(.35+.65*np.exp(-((abs(x-.5)-.16)/.13)**2)[None])+.35*np.exp(-((y-.55)/.12)**2)[:,None]
    g=gaussian_filter(rng.normal(0,1,(S,w)),(40,3)); g/=g.std(); lum=.05+.50*sheen*(1+.18*g)+.30*np.clip(f,0,1)+.03*g
    seam=abs(x-.5); lum*=1-.75*np.exp(-(seam/.006)**2)[None]; lum+=.16*np.exp(-((seam-.013)/.006)**2)[None]; band=abs(y-.085); lum*=1-.6*np.exp(-(band/.004)**2)[:,None]; lum[:int(S*.012)]*=.45
    out[:,:w,:3]=b+(l-b)*np.clip(lum,0,1.1)[...,None]
    w2=S-w; x2=(np.arange(w2)+.5)/w2; g=gaussian_filter(rng.normal(0,1,(S,w2)),(70,5)); g/=g.std(); lum=.14+.16*np.clip(g,-1,2)*.6+.10*np.sin(x2*9+1)[None]; lum[:,:4]*=.4; lum[:,-4:]*=.4; out[:,w:,:3]=b+(l-b)*np.clip(lum,0,1)[...,None]; out[...,3]=1
    o=out.reshape(S//2,2,S//2,2,4).mean((1,3)); return o.astype(np.float32)
def rag_cap(P,strips=18,rows=8,off=.50,front_only=False):
    a=np.linspace(-1,1,strips+1); V=np.zeros((strips+1,rows+1,3)); T=hi.tris(['SKIN_skull','SKIN_face'])
    for i,s in enumerate(a):
        az=s*88; F_=dirs_from(np.array([az]),np.array([rag_low(az)]))[0]; ab=180-np.sign(s or 1)*(6+abs(s)*52); B_=dirs_from(np.array([ab]),np.array([rag_low(ab)]))[0]; al=np.radians(s*74); U_=np.array([np.sin(al),np.cos(al),-.10])
        t=np.linspace(0,.16 if front_only else 1,rows+1)[:,None]; D=F_*(1-t)**2+U_*2*t*(1-t)*1.15+B_*t**2; D/=np.linalg.norm(D,axis=1,keepdims=True); q=skull_at(P,D); r=np.linalg.norm(q-C0,axis=1); r=gaussian_filter1d(r,.7,mode='nearest'); o=np.interp(np.linspace(0,1,rows+1),[0,.12,1],[.16,off,off*.9]); V[i]=C0+D*np.maximum(r+o,np.linalg.norm(q-C0,axis=1)+.12)[:,None]
    W=World(P)
    if not front_only: V[:,2:-1]=gaussian_filter1d(V,.8,axis=0,mode='nearest')[:,2:-1]; m=strips//2; c=V[m,1:]-C0; V[m,1:]+=c/np.linalg.norm(c,axis=1,keepdims=True)*.14
    fine=np.linspace(0,1,5)[1:-1]
    for _ in range(7 if not front_only else 1):      # the scalp must stay under the cloth, between the points as well
        q=V.reshape(-1,3); s_,gr=W.sd(q,(0,)); need=np.tile(np.interp(np.linspace(0,1,rows+1),[0,.12,1],[.14,off,off]),strips+1) if not front_only else np.full(len(q),.12); V=(q+gr*np.clip(need-s_,0,1)[:,None]).reshape(V.shape)
        for ax in((0,1) if not front_only else ()):
            A=V[:-1] if ax==0 else V[:,:-1]; B=V[1:] if ax==0 else V[:,1:]
            for f in fine:
                m=A*(1-f)+B*f; s_,_=W.sd(m.reshape(-1,3),(0,)); lack=np.clip(.34-s_,0,1).reshape(m.shape[:2])[...,None]; dA=(A-C0)/np.linalg.norm(A-C0,axis=2,keepdims=True); dB=(B-C0)/np.linalg.norm(B-C0,axis=2,keepdims=True); A+=dA*lack*.7; B+=dB*lack*.7
    g=np.arange((strips+1)*(rows+1)).reshape(strips+1,rows+1); TT=[]
    for i in range(strips):
        for j in range(rows): TT+=[(g[i,j],g[i+1,j],g[i,j+1]),(g[i+1,j],g[i+1,j+1],g[i,j+1])]
    n=h.smooth(V.reshape(-1,3),np.array(TT)); n*=np.sign((n*(V.reshape(-1,3)-C0)).sum(1))[:,None]; n=n.reshape(V.shape); PP=[];T2=[];NN=[];UU=[];b=0; vm=.16 if front_only else 1
    for i in range(strips):
        for j in range(rows+1):
            for s in(0,1): PP.append(V[i+s,j]); NN.append(n[i+s,j]); UU.append((.745*(i+s)/strips+.002,.004+.99*vm*j/rows))
        for j in range(rows): a0=b+2*j; T2+=[(a0,a0+1,a0+2),(a0+1,a0+3,a0+2)]
        b+=2*(rows+1)
    return np.array(PP),np.array(T2),np.array(NN),np.array(UU)
def strips_down(P,helmet,seed=2,flap=3.4,tail=5.6,segs=3,fw=3.4,tw=1.3):
    """a short flap and two short ends, tucked on the neck"""
    rng=np.random.default_rng(seed); W=World(P,'HI_HELMET_C') if helmet else World(P); G=[];w=[];c=[]
    for x,L,ww,cl in((-15,flap,fw,.35),(0,flap*1.04,fw,.45),(15,flap*.97,fw,.35),(-9,tail,tw,1.0),(8,tail*.86,tw,1.15)):
        o=np.array([np.sin(np.radians(x)),0,-np.cos(np.radians(x))])
        if helmet: y=rim_height(np.array([[o[0]*8,0,9+o[2]*8]]))[0]+1.2
        else: y=skull_at(P,dirs_from(np.array([180.-x]),np.array([-37.])))[0][1]
        t=np.linspace(4,14,90); pt=np.array([0,y,9.])+o*t[:,None]; hd,_=W.sd(pt,(0,)); a=np.where(hd>.35)[0]; p0=pt[a[0]] if len(a) else pt[-1]; d=np.array([o[0]*(.10 if ww==fw else .9),0,-1.]); d/=np.linalg.norm(d)
        g,_=taut(W,p0+o*(cl-.35),d,L,cl); s=np.linspace(0,1,64); side=np.array([d[2],0,-d[0]]); G.append(g+np.outer(np.sin(s*5+x)*(.15 if ww==fw else .7)*s,side)); w.append(ww); c.append(0)
    P_,T_,N_,U_=ribbons(W,np.array(G),np.array(w),np.zeros(len(G),int),segs,rng=rng,ncol=4,vr=(.02,.98),taper=(.85,1.,1.05),rnd=.2); U_=U_.copy(); U_[:,0]=.752+(U_[:,0]/.25)*.246; return P_,T_,N_,U_
def knot(P):
    q=skull_at(P,dirs_from(np.array([180.]),np.array([-36.])))[0]; PP=[];TT=[];NN=[];UU=[]; o=np.array([0,0,-1.]); c=q+o*.9; k=6
    for i in range(k):
        for j in range(4):
            for s in(0,1): a=2*np.pi*(i+s)/k; b=np.pi*j/3; n=np.array([np.cos(a)*np.sin(b),np.cos(b)*.0+np.sin(a)*np.sin(b),-np.cos(b)]); PP.append(c+n*np.array([1.7,1.0,.8])); NN.append(n); UU.append((.76+.22*((i+s)%2),.1+.25*j))
        b0=8*i; TT+=[x for j in range(3) for x in((b0+2*j,b0+2*j+1,b0+2*j+2),(b0+2*j+1,b0+2*j+3,b0+2*j+2))]
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
def rag_off(P): return merge([rag_cap(P),strips_down(P,False),knot(P)])
# with the helmet on nothing of the cloth shows, near or far (12/22), so there is no helmet and no distance mesh
if __name__=='__main__':
    P,k=fhead('00-0039917'); t=cloth_tex(); Image.fromarray((np.clip(t,0,1)*255).astype(np.uint8)).save(F+'hair/work/t_rag.png'); KIT['IND']=dict(j=(.0,.13,.37),shell=(.9,.9,.9),mask=(.9,.9,.9)); KIT['ATL']=dict(j=(.62,.05,.09),shell=(.05,.05,.06),mask=(.05,.05,.06)); V=[('',0),('',38),('',90),('',142),('',180)]
    P=outer_head(('00-0039917','00-0041043','00-0038120','00-0035700'),margin=.12); off=rag_off(P); P,k=fhead('00-0039917'); print(len(off[0])); R_=F+'hair/refs/penix/'
    def ph(f,x,y,r):
        m=Image.open(R_+f).convert('RGB'); w,h_=m.size; return m.crop((int(x*w-r*w),int(y*h_-r*w),int(x*w+r*w),int(y*h_+r*w))).resize((400,400),Image.LANCZOS)
    S=[('REAL: Michael Penix Jr. (black, black, white from the side)',[ph('im00.jpg',.54,.32,.155),ph('im01.jpg',.535,.27,.15),ph('im08.jpg',.285,.40,.12),crop(F+'faces/work/hs/00-0039917.png',(.5,.45,.36))]+[Image.new('RGB',(400,400),(18,19,22))]),
       (f'NEW, helmet off ({len(off[0])} vertices)',row('0340','ATL',False,hh(off,t),P=P,size=400,views=V,**k)),('NEW on the head that stuck out most, A.J. Haulcy',row('0562','IND',False,hh(off,t),P=fhead('00-0041043')[0],size=400,views=V,**fhead('00-0041043')[1])),('NEW, helmet on: nothing of the do-rag shows, near or far',row('0340','ATL',True,[],P=P,size=400,views=V,**k))]
    np.savez_compressed(F+'hair/work/durag_meshes.npz',**{f'durag_off_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for i,a in enumerate(off)})
    sheet(S,'Michael Penix, do-rag, round 3 (fits every wearer). The lower rows are offline renders, not in-game pictures.',F+'hair/pics/durag_round3.png',views=V)
