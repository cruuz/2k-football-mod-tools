"""Lawrence's hair down to the collarbone on both sides, outside the collar"""
import lawrence
from lawrence import *
def beside_jaw(P,W,seed=21,n=60,clear=(.6,.9)):
    """from behind the ear out over the collar and down the front of the shoulder to the collarbone, in three depths"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); sg=np.where(np.arange(n)%2,1,-1); u=(np.arange(n)//2+.5)/(n//2); dep=rng.permutation(np.arange(n)%3)/2.; G=[];dd=[]
    for i in range(n):
        D=dirs_from(np.linspace(94,106,8)+rng.normal(0,1.5),np.linspace(27,5,8)); D[:,0]*=sg[i]; r=scalp_point(P,T,D)
        if np.isnan(r).any(): continue
        _,g=W.sd(r,(0,)); q=r+g*np.linspace(.2,1.0+.5*dep[i],8)[:,None]; L=rng.uniform(.84,1.); v=u[i]; e=dep[i]*.7
        K=np.concatenate([q,[[sg[i]*(9.5+1.1*v+e),37.2,5.6-1.4*v],[sg[i]*(9.3+1.9*v+e),33.6,8.6-1.6*v],[sg[i]*(9.0+2.4*v+e),29.6,11.8-1.8*v],[sg[i]*(8.8+2.6*v+e),29.6-5.*L,13.8-1.6*v],[sg[i]*(8.4+2.6*v+e),29.6-10.5*L,15.0-1.6*v]]]); G.append(resample(gaussian_filter1d(resample(K),4.,axis=0,mode='nearest'))); dd.append(dep[i])
    G=np.array(G); m=len(G); q=G.reshape(-1,3); c=np.repeat(np.array(dd)*.7,64)
    for _ in range(16):
        for w_,o in(((0,),clear[0]),((1,),clear[1])): s_,g=W.sd(q,w_); q=q+g*np.clip(o+c-s_,0,.8)[:,None]*(s_>-6)[:,None]
        q=gaussian_filter1d(q.reshape(m,64,3),1.2,axis=1,mode='nearest').reshape(-1,3)
    G=q.reshape(m,64,3); t=np.linspace(0,1,64); G[...,0]+=.45*np.sin(t*9+rng.uniform(0,6,(m,1)))*np.clip(t*2-.7,0,1)
    return ribbons(W,G,rng.uniform(2.3,3.3,m),rng.choice((2,3,4,5,6,7),m),10,rng=rng,vr=(.3,1.),tilt=rng.normal(0,.12,m),taper=(.7,1.,.45))
def temple(P,W,seed=33,n=(22,26),off=(.45,.95),clear=(.75,1.05)):
    """from the parting loosely over the temple and the upper half of the ear, then into the ends beside the jaw: one mass (headshot 2026)"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); G=[]; dd=[]
    for layer,cnt in enumerate(n):
        for i in range(cnt):
            v=(i//2+rng.uniform(.2,.8))/(cnt//2); sg=1 if i%2 else -1; a=np.radians(38+26*v+rng.normal(0,1.5)); D0=np.array([.03+.05*rng.random(),np.sin(a),np.cos(a)])
            C=np.concatenate([[D0],dirs_from(np.array([46+12*v,72+10*v,86+9*v])+rng.normal(0,1.5,3),np.array([34+8*v,18+5*v,3+3*v])+rng.normal(0,1.2,3))]); D=resample(C,14); D=gaussian_filter1d(D,1.,axis=0,mode='nearest'); D/=np.linalg.norm(D,axis=1,keepdims=True); D[:,0]*=sg; r=scalp_point(P,T,D)
            if np.isnan(r).any(): continue
            r=gaussian_filter1d(r,1.,axis=0,mode='nearest'); _,g=W.sd(r,(0,)); q=r+g*(np.interp(np.arange(14),[0,3,13],[.12,.8,1.3])*(off[layer]+rng.uniform(-.05,.08)))[:,None]; L=rng.uniform(.8,1.); e=.5*layer
            E=[[sg*(9.6+1.0*v+e),37.0,6.2-1.6*v],[sg*(9.4+1.9*v+e),33.4,9.0-2.0*v],[sg*(9.0+2.7*v+e),29.6,12.0-2.4*v],[sg*(8.6+3.1*v+e),29.6-5.*L,14.0-2.2*v],[sg*(8.1+3.2*v+e),29.6-10.5*L,15.2-2.2*v]]; G.append(resample(gaussian_filter1d(resample(np.concatenate([q,E])),3.,axis=0,mode='nearest'))); dd.append(.5*layer)
    G=np.array(G); m=len(G); root=G[:,:5].copy(); q=G.reshape(-1,3); c=np.repeat(np.array(dd)*.7,64); lift=np.tile(np.clip(np.arange(64)/12,.2,1),m)
    for _ in range(18):
        for w_,o in(((0,),clear[0]),((1,),clear[1])): s_,g=W.sd(q,w_); q=q+g*np.clip((o+c)*lift-s_,0,.8)[:,None]*(s_>-6)[:,None]
        q=gaussian_filter1d(q.reshape(m,64,3),1.2,axis=1,mode='nearest'); q[:,:5]=root; q=q.reshape(-1,3)
    G=q.reshape(m,64,3); t=np.linspace(0,1,64); G[...,0]+=.4*np.sin(t*9+rng.uniform(0,6,(m,1)))*np.clip(t*2-.9,0,1)
    return ribbons(W,G,rng.uniform(2.5,3.4,m),rng.choice((2,3,4,5,6,7),m),12,rng=rng,vr=(.05,1.),tilt=rng.normal(0,.08,m),taper=(.7,1.,.5))
def crown(P,W,seed=5):
    """short dark strands over the end of the parting: no scalp at the crown"""
    rng=np.random.default_rng(seed); T=hi.tris(['SKIN_skull','SKIN_face']); el=np.linspace(84,150,16); G=[]
    for x in(-.3,-.18,-.06,.06,.18,.3):
        D=np.stack([np.full(16,x),np.sin(np.radians(el)),np.cos(np.radians(el))],1); D/=np.linalg.norm(D,axis=1,keepdims=True); r=scalp_point(P,T,D); r=r[~np.isnan(r[:,0])]; _,g=W.sd(r,(0,)); G.append(resample(r+g*.28,lawrence.NG))
    return ribbons(W,np.array(G),np.full(6,2.6),np.array([0,1,0,1,0,1]),7,rng=rng,vr=(.12,.42),taper=(1.,1.,1.),tilt=np.zeros(6))
def tex(tip=(148,117,89)): return tex_long((50,36,27),(88,67,51),tip)
if __name__=='__main__':
    P,k=law_head(); W=World(P); kn=dict(k,face=F+'hair/work/lawrence_h_sideburn.png',neck=F+'hair/work/lawrence_n_sideburn.png'); wisps(P,W,n=6,L=(9,14),near=(.3,.5),wave=.25,w=(.9,1.4)); lawrence.NG=NW[0]
    z=np.load('lawrence2_meshes.npz'); z=np.load('lawrence3_meshes.npz'); old=tuple(z[f'lawrence2_off_{i}'] for i in range(4)); new=soft_n(merge([parting(P,W),back(P,W,L=(24,30)),tucked(P,W),beside_jaw(P,W,n=36),temple(P,W),crown(P,W)])); s=W.sd(new[0],(1,))[0]; print('points',len(old[0]),'->',len(new[0]),'under the jersey',round(float((s<0).mean()),3),'before',round(float((W.sd(old[0],(1,))[0]<0).mean()),3))
    np.savez_compressed('lawrence4_meshes.npz',**{f'lawrence2_off_{i}':np.asarray(x,np.float32 if np.asarray(x).dtype.kind=='f' else np.int32) for i,x in enumerate(new)})
    LT=lambda c:(lambda t:np.dstack([np.clip(t[...,:3]*1.4,0,1)*GAIN,t[...,3]]).astype(np.float32))(np.asarray(hard(tex(c).astype(np.float32)))); TX={'r':LT((136,107,81)),'n':LT((148,117,89))}; V=[('',0),('',30),('',60),('',90),('',180)]; ph=crop(F+'faces/work/hs/00-0036971.png',(.5,.45,.36)); im=lambda x:(x if isinstance(x,Image.Image) else Image.fromarray(np.asarray(x).astype(np.uint8)[...,:3])).convert('RGB'); R_=[]
    for n,m in(('round 12',old),('round 13, hair over the temple and upper ear, crown closed',new)):
        r=row('0358','JAX',False,hh(m,TX['n' if '13' in n else 'r']),P=P,size=400,views=V,**kn); far=Image.new('RGB',(400,400),(84,88,96)); [far.paste(im(x).resize((66,66),Image.BOX).resize((198,198),0),(i%2*200,i//2*200)) for i,x in enumerate((ph,r[0],r[1],r[3]))]; R_.append((f'{n}: photo, model, right: coin toss distance',[ph]+list(r)+[far]))
    sheet(R_,'Trevor Lawrence, temple hair. Offline renders, not in-game pictures.',F+'hair/pics/lawrence_round13.png',views=[('',i) for i in range(7)])
