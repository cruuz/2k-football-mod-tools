"""long locs (style 2): thin locs, two to a card, from a loose middle parting beside the face onto the shoulders; helmet on; distance"""
from coils import *
def long_locs(P,seed=3,L=(33,42),n=(40,50),width=2.7,off=(.6,1.5),segs=9,throat=40.,wide=12.5,wave=.55):
    rng=np.random.default_rng(seed); W=World(P); T=hi.tris(['SKIN_skull','SKIN_face']); parts=[cap(P,lambda a,e:np.interp(e,[0,40,90],[.8,1.3,1.1]),seed,bands=20,rows=6,lump=.35),fringe(P,26,seed+20,(1.9,2.6))]
    for layer,(cnt,of) in enumerate(zip(n,off)):
        k=int(cnt*.56); z=(np.arange(k)+rng.uniform(.1,.9,k))/k; el=np.interp(z,[0,.45,1],[44,84,122]); sgn=np.where(np.arange(k)%2,1,-1); a=np.radians(el)
        sp=.05+.30*rng.random(k); D=np.stack([sgn*sp,np.sin(a),np.cos(a)],1); kb=cnt-k; az=np.linspace(-105,105,kb)+rng.uniform(-7,7,kb); ee=np.where(np.arange(kb)%2,rng.uniform(48,72,kb),rng.uniform(12,42,kb)); D=np.concatenate([D,dirs_from(180+az,ee)]); D/=np.linalg.norm(D,axis=1,keepdims=True)
        r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); D,r=D[ok],r[ok]; fr=(np.arange(cnt)<k)[ok]; s,g=W.sd(r,(0,)); e_=np.degrees(np.arctan2(D[:,1],D[:,2])); back=np.where(fr,np.interp(e_,[40,75,120],[-.30,-.25,-.9]),-.05)
        out=np.stack([np.where(fr,np.sign(D[:,0])*np.interp(e_,[40,75,122],[1.,1.,.4]),D[:,0]*.25),np.where(fr,.05,-1.),back],1); out-=g*(out*g).sum(1,keepdims=True)
        Ln=rng.uniform(*L,len(r))*np.where(fr,1.,np.interp(D[:,1],[.2,.9],[.86,1.])); offs=np.maximum(.4,of+rng.uniform(-.3,.5,len(r)))
        G=grow(W,r+g*.5,out+.35*g,Ln,offs,throat=throat,over=80,wide=wide,rng=rng,lock=.10,wave=wave,wl=5.5,off_body=np.maximum(offs*.7,.6)); G=keepers(G)
        parts.append(ribbons(W,G,width*rng.uniform(.85,1.2,len(G)),rng.integers(0,2,len(G)),segs,rng=rng,ncol=4,vr=(.02,.99),taper=(1.,1.05,.95),rnd=.5,tilt=rng.normal(0,.35,len(G))))
    return merge(parts)
def locs_on(P,seed=8): return rim_locs(P,n=40,seed=seed,length=(15,23),width=2.6,az=88,segs=6,clear=(.4,1.3),wave=.35,cols=(0,1),ncol=4,spread=.12)
def locs_far(P): return rim_locs(P,n=14,seed=5,length=(17,21),width=5.4,az=74,segs=3,flat=0,clear=(.7,.7),cols=(0,),ncol=2,spread=.12)
if __name__=='__main__':
    import sys
    t=coil_tex(*DARK); KIT['DAL']=dict(j=(.86,.86,.88),shell=(.55,.58,.62),mask=(.5,.5,.55)); g=F+'faces/work/hs/'; V=[('',0),('',38),('',90),('',142),('',180)]
    P,k=fhead('00-0036358'); o=old_hair('locs','locs_dark') if 0 else old_hair('long_locs','locs_dark'); off=long_locs(P); print(len(off[0])); ph=crop(g+'00-0036358.png',(.5,.45,.36))
    S=[('OLD (style 2 today), offline render; last picture is real',row('0816','DAL',False,o,size=400,views=V[:4])+[ph]),(f'NEW, helmet off ({len(off[0])} vertices), offline render',row('0816','DAL',False,hh(off,t),P=P,size=400,views=V,**k))]
    if len(sys.argv)<2:
        on,far=locs_on(P),locs_far(P); print(len(on[0]),len(far[0])); S+=[('OLD, helmet on',row('0816','DAL',True,o,size=400,views=V)),(f'NEW, helmet on ({len(on[0])} vertices)',row('0816','DAL',True,hh(on,t),P=P,size=400,views=V,**k)),(f'NEW, distance version ({len(far[0])} vertices)',row('0816','DAL',True,hh(far,t),P=P,size=400,views=V,**k))]
        np.savez_compressed(F+'hair/work/longlocs_meshes.npz',**{f'longlocs_{p}_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for p,m in(('off',off),('on',on),('far',far)) for i,a in enumerate(m)})
    sheet(S,'CeeDee Lamb, long locs. Offline renders, not in-game pictures.',F+'hair/pics/longlocs_old_new_real.png',views=V)
