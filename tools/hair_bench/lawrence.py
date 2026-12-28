"""Lawrence, second pass after the game pictures: closed parting, fine strands beside the face, his own blonder texture"""
from longhair import *
from scipy.ndimage import gaussian_filter1d
GAIN=.68                      # measured 12/22 in a day game: the game shows a hair texture at about two thirds of its brightness
NG=None; NW=[]
def parting(P,W,seed=2):
    """two dark root ribbons along the middle under the strands: no scalp shows in the parting"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); el=np.linspace(33,128,16); G=[]
    for x in(-.055,.055):
        D=np.stack([np.full(16,x),np.sin(np.radians(el)),np.cos(np.radians(el))],1); D/=np.linalg.norm(D,axis=1,keepdims=True); r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); r=r[ok]; s,g=W.sd(r,(0,)); q=r+g*.3; i=np.linspace(0,len(q)-1,NG); G.append(np.stack([np.interp(i,np.arange(len(q)),q[:,c]) for c in range(3)],1))
    return ribbons(W,np.array(G),np.array([1.9,1.9]),np.array([0,0]),8,rng=rng,vr=(.02,.30),taper=(1.,1.,1.),tilt=np.zeros(2))
def wisps(P,W,seed=11,n=14,L=(24,37),near=(.9,1.5),wave=.8,w=(1.5,2.4)):
    """thin loose strands in front of the outer edge, so the hair beside the face does not end in one straight line"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); el=rng.uniform(46,66,n); sgn=np.where(np.arange(n)%2,1,-1); a=np.radians(el); D=np.stack([sgn*rng.uniform(.05,.2,n),np.sin(a),np.cos(a)],1); D/=np.linalg.norm(D,axis=1,keepdims=True)
    r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); r=r[ok]; D=D[ok]; s,g=W.sd(r,(0,)); out=np.stack([np.sign(D[:,0]),np.full(len(r),-.1),np.full(len(r),-.25)],1); out-=g*(out*g).sum(1,keepdims=True); of=rng.uniform(*near,len(r))
    G=keepers(grow(W,r+g*.1,out+.12*g,rng.uniform(*L,len(r)),of,throat=38.,over=80,wide=12.,rng=rng,lock=.1,wave=wave,wl=10.,off_body=of*.8,flick=.3))
    NW.append(G.shape[1]); return ribbons(W,G,rng.uniform(*w,len(G)),rng.choice((6,7),len(G)),10,rng=rng,tilt=rng.normal(0,.12,len(G)),taper=(.5,1.,.5))
def resample(G,n=64):
    c=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(G,axis=0),axis=1))]); x=np.linspace(0,c[-1],n); return np.stack([np.interp(x,c,G[:,k]) for k in range(3)],1)
def soft_n(m,top=38.5,low=33.,keep=.3):
    """strands that turn over the shoulders do not catch all the light from above: no hard step from dark to light"""
    P,T,N,U=m; f=1-(1-keep)*np.clip((top-P[:,1])/(top-low),0,1); N=N*np.stack([np.ones(len(N)),f,np.ones(len(N))],1); return P,T,N/np.linalg.norm(N,axis=1,keepdims=True),U
def tucked(P,W,seed=3,n=(32,36,28),L=(31,36),off=(.2,.46,.74),width=3.1,wave=.55):
    """from the parting along the temple, over the top of the ear and only behind it down to the collar (his 2026 headshot)"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); parts=[]
    for layer,(cnt,of,cols) in enumerate(zip(n,off,((0,1),(2,3,4),(5,6,7)))):
        z=(np.arange(cnt)+rng.uniform(.1,.9,cnt))/cnt; el=np.interp(z,[0,.25,.6,1],[35,44,78,120]); sg=np.where(np.arange(cnt)%2,1,-1); f=np.clip((el-35)/85,0,1); GG=[];fr=[]
        for i in range(cnt):
            a=np.radians(el[i]); D0=np.array([.03+.05*rng.random(),np.sin(a),np.cos(a)]); az1,el1=np.interp(f[i],[0,.12,.5,1],[42,52,88,140])+rng.normal(0,3),np.interp(f[i],[0,.12,.5,1],[26,38,52,50])+rng.normal(0,2)
            az2,el2=np.interp(f[i],[0,.12,.5,1],[100,104,118,150])+rng.normal(0,3),np.interp(f[i],[0,.12,.5,1],[7,6,3,0])+rng.normal(0,1.5); D1,D2=dirs_from(np.array([az1]),np.array([el1]))[0],dirs_from(np.array([az2]),np.array([el2]))[0]
            t=np.linspace(0,1,26)[:,None]; D=D0*(1-t)**2+D1*2*t*(1-t)*1.1+D2*t**2; D/=np.linalg.norm(D,axis=1,keepdims=True); D[:,0]*=sg[i]; r=scalp_point(P,T,D)
            if np.isnan(r).any(): continue
            r=gaussian_filter1d(r,1.2,axis=0,mode='nearest'); o=np.interp(np.arange(26),[0,5,25],[.12,1,1])*(of+rng.uniform(-.04,.05)); o=np.where(np.arange(26)<1,.12,o); _,g=W.sd(r,(0,)); q=r+g*o[:,None]; GG.append(q); fr.append(f[i])
        Q=np.stack(GG); m=len(Q); used=np.linalg.norm(np.diff(Q,axis=1),axis=2).sum(1); d0=Q[:,-1]-Q[:,-4]; d0/=np.linalg.norm(d0,axis=1,keepdims=True); ff=np.array(fr); bx=np.sign(Q[:,-1,0])*(1-ff); d0=d0*.35+np.stack([bx*.45,np.full(m,-1.),(1-ff)*.12],1); Ln=np.maximum(rng.uniform(*L,m)-used,9.); offs=np.full(m,of)+rng.uniform(-.08,.15,m)+(1-ff)*np.array([1.0,1.7,2.4])[layer]
        R=grow(W,Q[:,-1],d0,Ln,offs,throat=30.,over=80,wide=12.6,rng=rng,lock=.3,wave=wave,wl=8.,off_body=np.full(m,of)*.9,flick=.15)
        G=np.stack([gaussian_filter1d(resample(np.concatenate([Q[i],R[i][1:]])),1.,axis=0,mode='nearest') for i in range(m)]); G=keepers(G); parts.append(ribbons(W,G,width*rng.uniform(.85,1.2,len(G)),rng.choice(cols,len(G)),11,rng=rng,tilt=rng.normal(0,.02,len(G)),taper=(.6,1.,.7)))
    return merge(parts)
def back(P,W,seed=7,n=(20,24,18),L=(22,27),off=(.25,.52,.82)):
    """the back of the head: also the middle of the neck; a strand that starts low starts in a lighter part of the texture"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); parts=[]
    for layer,(cnt,of,cols) in enumerate(zip(n,off,((0,1),(2,3,4),(5,6,7)))):
        for low in(0,1):
            k=cnt//2; az=np.linspace(-72,72,k)+rng.uniform(-6,6,k); ee=rng.uniform(8,34,k) if low else rng.uniform(42,74,k); D=dirs_from(180+az,ee); r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); r=r[ok]; D=D[ok]; _,g=W.sd(r,(0,)); out=np.stack([D[:,0]*.2,np.full(len(r),-1.),np.full(len(r),-.05)],1); out-=g*(out*g).sum(1,keepdims=True); offs=of+rng.uniform(-.05,.07,len(r))
            G=keepers(grow(W,r+g*.1,out+.1*g,rng.uniform(*L,len(r))*(.82 if low else 1.12),offs,throat=38.,over=80,wide=11.5,rng=rng,lock=.12,wave=.6,off_body=offs*.8,flick=.1)); G=gaussian_filter1d(G,2.2,axis=1,mode='nearest'); parts.append(ribbons(W,G,3.5*rng.uniform(.9,1.2,len(G)),rng.choice(cols,len(G)),9,rng=rng,vr=((.34,1.) if low else (.05,1.)),tilt=rng.normal(0,.02,len(G))))
    return merge(parts)
def beside_jaw(P,W,seed=21,n=34):
    """from behind the ear forward again beside the jaw onto the front of the shoulder, thinner toward the ends (2026 headshot)"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); sg=np.where(np.arange(n)%2,1,-1); u=(np.arange(n)//2+.5)/(n//2); G=[]
    for i in range(n):
        D=dirs_from(np.linspace(94,108,8)+rng.normal(0,1.5),np.linspace(34,4,8)); D[:,0]*=sg[i]; r=scalp_point(P,T,D)
        if np.isnan(r).any(): continue
        _,g=W.sd(r,(0,)); q=r+g*np.linspace(.35,1.0,8)[:,None]; L=rng.uniform(.86,1.); x=9.0+2.6*u[i]+rng.normal(0,.2); z=5.5+5.0*(1-u[i])+rng.normal(0,.3)
        K=np.concatenate([q,[[sg[i]*(9.3+.9*u[i]),36.6,4.2],[sg[i]*(9.4+1.7*u[i]),33.2,5.0+(z-5)*.35],[sg[i]*x,29.4,z*.9+1.2],[sg[i]*(x-.2),29.4-3.6*L,z+2.6],[sg[i]*(x-.5),29.4-7.6*L,z+3.6]]]); G.append(resample(gaussian_filter1d(resample(K),4.,axis=0,mode='nearest')))
    G=np.array(G); m,_,_=G.shape; q=G.reshape(-1,3)
    for _ in range(14):
        for w_,o in(((0,),.45),((1,),.5)): s_,g=W.sd(q,w_); q=q+g*np.clip(o-s_,0,.8)[:,None]*(s_>-6)[:,None]
        q=gaussian_filter1d(q.reshape(m,64,3),1.2,axis=1,mode='nearest').reshape(-1,3)
    G=q.reshape(m,64,3); t=np.linspace(0,1,64); G[...,0]+=.35*np.sin(t*9+rng.uniform(0,6,(m,1)))*np.clip(t*2-.7,0,1)
    return ribbons(W,G,rng.uniform(2.2,3.2,m),rng.choice((2,3,4,5,6,7),m),11,rng=rng,tilt=rng.normal(0,.12,m),taper=(.7,1.,.4))
def sideburn(src,dst,mid=(164,120,83)):
    """the dark painted hair in front of the ear gets the colour of his hair and fades out downward; a copy, the file of the faces job stays"""
    a=np.asarray(Image.open(src).convert('RGB'),np.float32); H_,W2=a.shape[:2]; y,x=np.mgrid[0:H_,0:W2]/np.array([H_,W2]).reshape(2,1,1); l=a.mean(2); zone=np.clip((.30-y)/.02,0,1)*np.clip((abs(x-.5)-.30)/.05,0,1)
    m=np.clip((128-l)/34,0,1)*zone; m=gaussian_filter1d(gaussian_filter1d(m,1.,axis=0),1.,axis=1); ref=np.median(l[m>.8]); hair=np.array(mid)*np.clip((l/ref),.6,1.5)[...,None]**.45
    skin=np.stack([np.where(x<.5,a[int(.31*H_),:int(.1*W2),c].mean(),a[int(.31*H_),int(.9*W2):,c].mean()) for c in range(3)],2); f=np.clip((.17-y)/.12,0,1)[...,None]*.8; o=a*(1-m[...,None])+(hair*f+skin*(1-f))*m[...,None]; Image.fromarray(np.clip(o+.5,0,255).astype(np.uint8)).save(dst); return dst
def neck_hair(src,dst,mid=(140,103,71)):
    """second face texture: all painted hair in his colour, the strip in front of the ear faded into the skin; a copy as well"""
    a=np.asarray(Image.open(src).convert('RGB'),np.float32); H_,W2=a.shape[:2]; y,x=np.mgrid[0:H_,0:W2]/np.array([H_,W2]).reshape(2,1,1); l=a.mean(2)
    left=np.clip((.56-y)/.03,0,1)*(x<.484); m=np.clip((118-l)/26,0,1)*np.maximum(left,(x>=.484)*(x<.975)); m=gaussian_filter1d(gaussian_filter1d(m,.8,axis=0),.8,axis=1); ref=np.median(l[m>.8])
    hair=np.array(mid)*np.clip(l/ref,.55,1.6)[...,None]**.8; skin=a[int(.24*H_):int(.34*H_),:int(.03*W2)].mean((0,1)); f=np.clip((x-.12)/.07,0,1)[...,None]; o=a*(1-m[...,None])+(hair*f+skin*(1-f))*m[...,None]; Image.fromarray(np.clip(o+.5,0,255).astype(np.uint8)).save(dst); return dst
def hard(t):                  # the same edge as tools/nfl2k5_hair_pieces_generate.py gives the texture
    t=t.copy(); t[...,3]=np.clip((t[...,3]-.3)*3+.55,0,1); return t
def tex(): return tex_long((66,47,34),(117,86,59),(159,123,87))
if __name__=='__main__':
    P,k=law_head(); W=World(P); kn=dict(k,face=sideburn(k['face'],F+'hair/work/lawrence_h_sideburn.png'),neck=neck_hair(k['neck'],F+'hair/work/lawrence_n_sideburn.png')); B=__import__('os').environ.get('B81_WORK','.')+'/b81-hair/wt/tools/hair_bench/baseline1/'; Z=np.load(B+'long_hair_baseline2.npz'); old=tuple(Z[f'lawrence_off_{i}'] for i in range(4)); on=tuple(Z[f'lawrence_on_{i}'] for i in range(4))
    b=wisps(P,W,n=6,L=(9,14),near=(.3,.5),wave=.25,w=(.9,1.4)); NG=NW[0]; a=parting(P,W); new=soft_n(merge([a,back(P,W),tucked(P,W),beside_jaw(P,W)])); print('vertices',len(old[0]),'->',len(new[0]))
    t0=np.asarray(Image.open(B+'strands_ash_brown.png').convert('RGBA'),np.float32)/255; t1=tex().astype(np.float32); Image.fromarray((np.clip(t1,0,1)*255+.5).astype(np.uint8)).save(F+'hair/work/t_ashblond.png')
    np.savez_compressed(F+'hair/work/lawrence2_meshes.npz',**{f'lawrence2_off_{i}':np.asarray(x,np.float32 if np.asarray(x).dtype.kind=='f' else np.int32) for i,x in enumerate(new)})
    LIT=lambda t:np.dstack([np.clip(t[...,:3]*1.4,0,1)*GAIN,t[...,3]]).astype(np.float32)       # 1.4 = HAIR_LIGHT of the generator
    g=lambda t:np.dstack([t[...,:3]*GAIN,t[...,3]]).astype(np.float32); V=[('',0),('',30),('',60),('',90),('',180)]
    ph=[crop(W_+'hs/00-0036971.png',(.5,.42,.33)) for W_ in(F+'faces/work/',)]; bl=Image.new('RGB',(400,400),(18,19,22)); G_=F+'hair/refs/gal/full/'
    ph+=[crop(G_+'J264.jpg',(.53,.3,.09)),crop(G_+'K059.jpg',(.45,.3,.15)),crop(G_+'K081.jpg',(.35,.33,.15)),Image.open(F+'r10/out/hairbody2/shots/xemu-2026-12-22-06-49-46.png').convert('RGB').crop((1320,420,1610,710)).resize((400,400),Image.LANCZOS)]
    R_=[('REAL (headshot, three game photos) and, right, the GAME today',ph),('NOW, darkened like the game',row('0358','JAX',False,hh(old,g(t0)),P=P,size=400,views=V,**k)),('NEW, darkened like the game',row('0358','JAX',False,hh(new,LIT(hard(t1))),P=P,size=400,views=V,**kn)),('NEW, helmet on',row('0358','JAX',True,hh(on,LIT(hard(t1))),P=P,size=400,views=V,**kn))]
    sheet(R_,'Trevor Lawrence, second pass. Rows 2 to 4 are offline renders with the brightness measured in the game.',F+'hair/pics/lawrence_round11.png',views=V)
