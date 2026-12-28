"""Jaxson Dart: tousled dirty blond hair with dark roots, over the headband and the ears, down to the nape"""
from coils import *
from locks import helmet_locks
from headband import band,band_tex
TEX=lambda:tex_long((50,36,24),(108,80,52),(194,160,112),seed=6)
def waves(W,G,L,amp,wl,az,rng):
    """loose waves on short hair too (grow() only bends the part beyond 6 cm); neighbours swing together, so locks form"""
    s=np.linspace(0,1,64)[None,:]*L[:,None]; T=np.gradient(G,axis=1); T/=np.maximum(np.linalg.norm(T,axis=2,keepdims=True),1e-9); _,g=W.sd(G.reshape(-1,3)); g=g.reshape(G.shape); S=np.cross(T,g); S/=np.maximum(np.linalg.norm(S,axis=2,keepdims=True),1e-9)
    ph=np.radians(az)*3.+rng.uniform(-.7,.7,len(G)); a=amp*np.clip((s-1)/5,0,1); w=s/wl*6.28+ph[:,None]
    return G+S*(a*np.sin(w))[...,None]+g*(a*.35*(1+np.sin(w*.9+1.3)))[...,None]
ENDA=[0,28,50,65,100,112,130,180]; ENDE=[29,27,22,15,13,-8,-26,-32]
def shell(P,seed=2,h_=1.75,bands=22,rows=6):
    """closed layer of hair on the scalp: no bald spot between the locks; strand picture running from the crown to the edge"""
    th=lambda a,e:np.interp(e,[-20,10,30,55,90],[.5*h_,.6*h_,.9*h_,1.05*h_,.95*h_]); H=cap(P,th,seed,bands=bands,rows=rows,lump=.32,repeat=(.105,.105)); rng=np.random.default_rng(seed); U=np.array(H[3],float); k=2*(rows+1)
    for i in range(bands):
        c=int(rng.choice([0,1,2])); f=rng.random()<.5
        for j in range(rows+1):
            for q in(0,1): U[i*k+2*j+q]=((c+(.04 if (q==0)!=f else .96))/8,.50-.46*j/rows)
    return H[0],H[1],H[2],U
def clear_ears(G):
    d=G-C0; az=np.degrees(np.arctan2(abs(d[...,0]),d[...,2])); el=np.degrees(np.arcsin(d[...,1]/np.linalg.norm(d,axis=2))); return ~(((az>42)&(az<106)&(el<6))|((az<=42)&(el<20))).any(1)
def locksof(P,W,T,rng,az,el,L,of,cols,w,segs,C,amp,wl,part,down,wild):
    D=dirs_from(az,el); r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); D,r,az,el=D[ok],r[ok],az[ok],el[ok]; s,g=W.sd(r,(0,)); out=D-C*(D@C)[:,None]; near=np.linalg.norm(out,axis=1); out/=np.maximum(near[:,None],1e-6); out+=np.cross(D,out)*.15+rng.normal(0,wild,out.shape); out[:,0]+=part*(D[:,2]>.1)*(el>35); out[:,1]-=down; out-=g*(out*g).sum(1,keepdims=True); out/=np.linalg.norm(out,axis=1,keepdims=True)
    q=D+out*.9; q/=np.linalg.norm(q,axis=1,keepdims=True); a2=abs(np.degrees(np.arctan2(q[:,0],q[:,2]))); up=np.where((abs((az+180)%360-180)>90)&(a2<90),180-el,el)
    L=(np.maximum((up-np.interp(a2,ENDA,ENDE))*np.pi/180*11.,3.) if L is None else L[ok])*rng.uniform(.86,1.12,len(r)); L=np.minimum(L,17.); o=np.maximum(.6,of+rng.uniform(-.2,.35,len(r)))
    G=grow(W,r+g*.5,out+g*rng.uniform(.3,.7,(len(r),1)),L,o,throat=36.,over=80,wide=12.,rng=rng,lock=.3,wave=0.,off_body=np.maximum(o*.6,.5)); G=waves(W,G,L,amp,wl,az,rng); k=clear_ears(G); G=G[k]
    return ribbons(W,G,w*rng.uniform(.8,1.2,len(G)),np.asarray(cols)[rng.integers(0,len(cols),len(G))],segs,rng=rng,ncol=8,vr=(.02,.99),taper=(.85,1.05,.55),rnd=.3,tilt=rng.normal(0,.2,len(G)))
def layered(P,seed=5,n_top=150,n_nape=64,amp=.42,wl=8.5,curl=.75,part=.45):
    rng=np.random.default_rng(seed); W=World(P); C=dirs_from(np.array([165.]),np.array([60.]))[0]; T=hi.tris(['SKIN_skull','SKIN_face']); parts=[shell(P)]
    for lowest,of,cols,w in((30,1.5,(2,3,4),3.3),(48,2.1,(4,5,6),2.8)):
        az,el=spots(n_top,int(rng.integers(1e6)),margin=0.); m=(el>lowest)&(rng.random(len(el))<.8); parts.append(locksof(P,W,T,rng,az[m],el[m],None,of,cols,w,8,C,amp,wl,part,0.,.2))
    n=n_nape; az=np.concatenate([rng.uniform(108,180,n//2),-rng.uniform(108,180,n-n//2)]); el=rng.uniform(-14,26,n); L=np.interp(el,[-14,26],[4.8,9.5]); parts.append(locksof(P,W,T,rng,az,el,L,.8,(1,3,5,6),2.5,8,C,curl,4.6,0.,.9,.25))
    return merge(parts)
def flow(P,seed=5,n=(34,50,40),fill=32,width=3.3,off=(.45,.95,1.5),wave=.55,wl=9.,segs=6,W=None):
    """round 4: broad locks like Lawrence's, loosely parted in the middle and swept back, cut off in uneven layers: at the brow in
    front, at the top of the ear at the side, in the nape behind it. The ears stay free because every lock ends there"""
    rng=np.random.default_rng(seed); W=W or World(P); T=hi.tris(['SKIN_skull','SKIN_face']); parts=[]
    for layer,(cnt,of,cols) in enumerate(zip(n,off,((0,1),(2,3,4),(3,5,6)))):
        k=int(cnt*.62); z=(np.arange(k)+rng.uniform(.1,.9,k))/k; el=np.interp(z,[0,.5,1],[50,88,128]); sgn=np.where(np.arange(k)%2,1,-1); a=np.radians(el); sp=.03+.34*rng.random(k)*(1-.35*(layer==2)); D=np.stack([sgn*sp+.06,np.sin(a),np.cos(a)],1)
        kb=cnt-k; az=np.linspace(-95,95,kb)+rng.uniform(-7,7,kb); ee=np.where(np.arange(kb)%2,rng.uniform(40,68,kb),rng.uniform(-2,38,kb)); D=np.concatenate([D,dirs_from(180+az,ee)]); D/=np.linalg.norm(D,axis=1,keepdims=True)
        r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); D=D[ok];r=r[ok]; fr=(np.arange(cnt)<k)[ok]; s,g=W.sd(r,(0,)); e=np.degrees(np.arctan2(D[:,1],D[:,2])); back=np.where(fr,np.interp(e,[45,62,90,125],[-.35,-.9,-1.15,-1.2]),-.05)
        out=np.stack([np.where(fr,np.sign(D[:,0]-.06)*np.interp(e,[45,75,125],[.75,1.,.4]),D[:,0]*.25),np.where(fr,-.1,-1.),back],1); out+=rng.normal(0,.12,out.shape); out-=g*(out*g).sum(1,keepdims=True)
        offs=np.maximum(.35,of+rng.uniform(-.2,.3,len(r))); G=grow(W,r+g*.1,out+(.12+.16*layer)*g,np.full(len(r),30.),offs,throat=0.,over=80,wide=12.,rng=rng,lock=.3,wave=0.,grav=.075,off_body=offs*.8); G=close(W,G,.5+.28*layer); G,L=trim(G,rng,layer); q=L>3.2; G=waves(W,G[q],L[q],wave*(.7+.3*layer),wl,np.degrees(np.arctan2(D[q][:,0],D[q][:,2])),rng)
        G=close(W,G,.5+.28*layer); parts.append(ribbons(W,G,width*rng.uniform(.8,1.2,len(G)),tone(G,D[q],layer,rng),segs,rng=rng,taper=(.8,1.05,.6),rnd=.2,tilt=rng.normal(0,.1,len(G))))
    if fill:   # tousled locks across the parting and the crown, in every direction: no stripe, no hole
        el=np.linspace(50,116,fill)+rng.uniform(-3,3,fill); a=np.radians(el); D=np.stack([rng.uniform(-.24,.24,fill),np.sin(a),np.cos(a)],1); D/=np.linalg.norm(D,axis=1,keepdims=True); r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); D,r,el=D[ok],r[ok],el[ok]; m=len(r); s,g=W.sd(r,(0,)); out=np.stack([rng.uniform(-1.,1.,m),np.full(m,-.1),np.interp(el,[50,72,95,138],[.9,.5,-.6,-1.])],1); out-=g*(out*g).sum(1,keepdims=True)
        offs=rng.uniform(1.2,2.2,m); G=grow(W,r+g*.1,out+.25*g,np.full(m,30.),offs,throat=0.,over=80,wide=12.,rng=rng,lock=.2,wave=0.,off_body=offs*.8); G,L=trim(G,rng,0); L=np.minimum(L,rng.uniform(8,14,m)); G=np.stack([np.stack([np.interp(np.linspace(0,l,64),np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(x,axis=0),axis=1))]),x[:,c]) for c in range(3)],1) for x,l in zip(G,L)]); G=waves(W,G,L,wave*1.3,wl*.8,rng.uniform(-180,180,m),rng); G=close(W,G,1.05)
        parts.append(ribbons(W,G,width*rng.uniform(.65,1.,m),np.where(el<100,rng.choice((5,6,6),m),rng.choice((2,3,5),m)),segs,rng=rng,taper=(.7,1.05,.45),rnd=.25,tilt=rng.normal(0,.05,m)))
    return merge(parts)
def close(W,G,k=1.):
    """the hair lies close to the head at the sides and behind the ears"""
    q=G.reshape(-1,3); d=q-C0; a=abs(np.degrees(np.arctan2(d[:,0],d[:,2]))); e=np.degrees(np.arcsin(d[:,1]/np.linalg.norm(d,axis=1))); s,g=W.sd(q,(0,)); top=k*np.interp(e,[-30,-12,10,45,80],[.85,1.1,1.15,2.,2.])+np.interp(a,[40,60,120,150],[.8,0,0,.35]); return gaussian_filter1d((q-g*np.clip(s-top,0,7)[:,None]*(s<9)[:,None]).reshape(G.shape),2.,axis=1,mode='nearest')
def tone(G,D,layer,rng):
    """brown underneath, at the sides and in the nape; light only in the top strands towards the front"""
    d=G[:,44]-C0; a=abs(np.degrees(np.arctan2(d[:,0],d[:,2]))); light=np.interp(a,[35,75,130],[1.,.4,.05])*(layer>0); x=rng.random(len(G)); return np.where(x<light*(.45+.25*layer),rng.choice((5,6,3),len(G)),rng.choice(((0,1),(1,1,2),(1,2,2))[layer],len(G)))
def trim(G,rng,layer):
    """cut every guide where the haircut ends in its direction"""
    out=[];Ls=[]
    for g in G:
        d=g-C0; a=abs(np.degrees(np.arctan2(d[:,0],d[:,2]))); e=np.degrees(np.arcsin(d[:,1]/np.linalg.norm(d,axis=1))); lim=np.interp(a,[0,25,45,58,98,108,125,180],[25,23,17,9,8,-10,-22,-26])+rng.uniform(-3.,9.)*(1+.35*layer)*np.where((a>50)&(a<104),.5,1.); s=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(g,axis=0),axis=1))]); hit=np.where((e<lim)&(s>2.))[0]; L=s[hit[0]] if len(hit) else s[-1]; L=min(L,24.); x=np.linspace(0,L,64); out.append(np.stack([np.interp(x,s,g[:,c]) for c in range(3)],1)); Ls.append(L)
    return np.array(out),np.array(Ls)
def nape(P,seed=9,n=62):
    rng=np.random.default_rng(seed); W=World(P); T=hi.tris(['SKIN_skull','SKIN_face']); C=dirs_from(np.array([165.]),np.array([60.]))[0]; az=np.concatenate([rng.uniform(110,180,n//2),-rng.uniform(110,180,n-n//2)]); el=rng.uniform(-16,12,n); return locksof(P,W,T,rng,az,el,np.interp(el,[-16,12],[3.2,8.])*rng.uniform(.75,1.2,n),1.,(1,1,2,2,2),2.3,6,C,1.05,4.4,0.,.75,.45)
def dart_off(P,seed=5,**k): return merge([shell(P,h_=1.),flow(P,seed,**k),nape(P)])
def dart_on(P): return helmet_locks(P,seed=4,length=(2.4,6.6),wave=.85,wl=4.2,locks=15,spread=.3,az=84,layers=((14,.2,(0,1),2.8),(13,.55,(1,2),2.5),(9,.9,(2,3),2.2)),gather=.1,tilt=.2,taper=(1.,.9,.35),segs=4)
def dart_far(P): return helmet_locks(P,seed=4,length=(5.5,6.5),wave=.2,wl=6.,locks=5,spread=.1,az=80,layers=((10,.7,(2,),4.8),),gather=.1,tilt=0.,taper=(1.,1.,.7),segs=2)
def with_eyes():
    q=row.__globals__; old=q['scene']
    def scene(v,pid,kit,helmet=True,face=None,**k):
        old(v,pid,kit,helmet,face=face,**k)
        if face and 'P' in k: f=h.load(face); t=hi.tris(['SKIN_eyegloss']); v.draw(k['P'],t,h.smooth(k['P'],t),hi.uv,f,ref=-1)
    q['scene']=scene
if __name__=='__main__':
    with_eyes()
    g='00-0040691'; new=os.path.exists(F+f'faces/work/out/{g}_h.png')
    P,k=fhead(g) if new else (morphed('0344'),{}); L=F+'fieldart/official/NYG/NYG_logo_nfl.png'; KIT['NYG']=dict(j=(.88,.88,.88),shell=(.03,.10,.42),mask=(.75,.75,.78)); V=[('',0),('',38),('',90),('',142),('',180)]
    t=TEX(); off=dart_off(P); alt=dart_off(P,seed=21,wave=.7,wl=8.); on=dart_on(P); far=dart_far(P); b=band(P,'narrow'); bt=band_tex((22,22,24),L,seed=3,height=.66,white_logo=False); print('new head',new,'vertices',len(off[0]),len(on[0]),len(far[0]),'band',len(b[0]))
    D='faces/refs/dart/photo_dart_1_road_headband.jpg'
    def ph(x,y,r):
        m=Image.open(F+D).convert('RGB'); w,h_=m.size; return m.crop((int(x*w-r*w),int(y*h_-r*w),int(x*w+r*w),int(y*h_+r*w))).resize((400,400),Image.LANCZOS)
    bl=Image.new('RGB',(400,400),(18,19,22)); md=lambda n:Image.open(F+f'faces/work/dart/f/md_{n}.png').convert('RGB').resize((400,400),Image.LANCZOS); real=[md('00'),ph(.485,.24,.13),md('07'),md('01'),crop(F+f'faces/work/hs/{g}.png',(.5,.45,.36))]; hn='his new head' if new else "today's head"
    R_=[('REAL: Jaxson Dart (2026 Media Day, 2026 headshot)',real),(f'B: other draw ({len(alt[0])} vertices)',row('0344','NYG',False,hh(b,bt)+hh(alt,t),P=P,size=400,views=V,**k)),(f'A: {len(off[0])} vertices',row('0344','NYG',False,hh(off,t),P=P,size=400,views=V,**k)),('A with his black headband',row('0344','NYG',False,hh(b,bt)+hh(off,t),P=P,size=400,views=V,**k)),(f'NEW, helmet on ({len(on[0])} vertices)',row('0344','NYG',True,hh(on,t),P=P,size=400,views=V,**k))]
    np.savez_compressed(F+'hair/work/dart_meshes.npz',**{f'dart_{p}_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for p,m in(('off',off),('on',on),('far',far)) for i,a in enumerate(m)})
    Image.fromarray((np.clip(t,0,1)*255+.5).astype(np.uint8)).save(F+'hair/work/t_dart.png'); sheet(R_,'Jaxson Dart, hair and headband. The lower rows are offline renders, not in-game pictures.',F+'hair/pics/dart_round9.png',views=V)
