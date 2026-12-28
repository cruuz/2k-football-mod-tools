"""afro, short standing twists, medium locs: a dark textured cap that follows the skull, and curls, twists or locs that break the outline"""
import os
from longhair import *
from scipy.ndimage import gaussian_filter
def noise3(seed,k=26,f=.55):
    r=np.random.default_rng(seed); K=r.normal(0,f,(k,3)); ph=r.uniform(0,6.28,k); return lambda p:np.sin(p@K.T+ph).mean(1)*np.sqrt(k)*.7
AZ=[0,20,40,55,70,85,105,125,150,180]; EL=[31,30.5,21,15,8,3,-8,-24,-34,-37]   # hairline: lowest hair elevation seen from the skull centre
LOW=0.
def low(az): return np.interp(abs((np.asarray(az)+180)%360-180),AZ,EL)-LOW*np.interp(abs((np.asarray(az)+180)%360-180),[0,60,90],[1,1,0])
def coil_tex(base,light,seed=2,tip=None):
    """256 x 256: left half four ropes (tips at the bottom), right top a closed curl field, right bottom a curl tuft (roots at the bottom)"""
    rng=np.random.default_rng(seed); S=1024; out=np.zeros((S,S,4),np.float32); b,l=lin(base),lin(light); t=l if tip is None else lin(tip); y=np.arange(S)/S
    for c in range(4):
        w=128; x=(np.arange(w)+.5)/w*2-1; ye=(1.,.9,.97,.83)[c]; half=np.interp(y/ye,[0,.1,.75,.93,1,1.001],[.66,.76,.72,.52,.08,0])*(1+.10*np.sin(y*(70+9*c)+c)+.05*np.sin(y*151+c*2)); half=np.maximum(half,1e-3); u=x[None]/half[:,None]; a=np.clip((1-abs(u))*half[:,None]*w/2/2.2,0,1)
        wob=np.interp(y,np.linspace(0,1,24),np.cumsum(rng.uniform(1.6,5.2,24)))[:,None]; tw=np.sin(wob+gaussian_filter(rng.normal(0,1,(S,1)),(14,0))*4+u*1.9*(1 if c%2 else -1)); round_=np.sqrt(np.clip(1-u*u,0,1)); lum=.12+.34*np.clip(tw*.5+.5,0,1)**1.8*round_+.22*round_+gaussian_filter(rng.normal(0,1,(S,w)),(5,1.4))*.75
        col=b+(l-b)*np.clip(lum,0,1.15)[...,None]; m=np.interp(y,[.62,.95],[0,1])[:,None,None]*(tip is not None); col=col*(1-m)+(t*(.55+.6*np.clip(lum,0,1)))[...,None].reshape(S,w,1)*m if False else col*(1-m)+(t[None,None]*(.5+.6*np.clip(lum,0,1.1)[...,None]))*m
        col=col*(.78,1.25,.95,1.45)[c]*(.72+.42*round_[...,None]); out[:,c*w:(c+1)*w,:3]=col; out[:,c*w:(c+1)*w,3]=a
    H=512; acc=np.zeros((H,H)); A=np.zeros((H,H)); yy,xx=np.mgrid[0:H,0:H]     # curls: many small arcs, lit from the top
    def rings(n,cy,cx,wrap,den):
        L=np.zeros((H,H),np.float32); D=np.zeros((H,H),np.float32)
        for i in range(n):
            q,p=cy(),cx(); r=rng.uniform(7,17); a0=rng.uniform(0,6.28); a1=a0+rng.uniform(2.2,5.5); th=np.linspace(a0,a1,60); e=rng.uniform(.55,1); X=(p+r*np.cos(th)); Y=(q+r*e*np.sin(th)); 
            if wrap: X%=H;Y%=H
            k=(X>=1)&(X<H-1)&(Y>=1)&(Y<H-1); lum=np.clip(.35+.65*(-np.sin(th)),0,1)*rng.uniform(.5,1)
            for dx in(0,1):
                for dy in(0,1): L[Y[k].astype(int)+dy,X[k].astype(int)+dx]=lum[k]; D[Y[k].astype(int)+dy,X[k].astype(int)+dx]=1
        return L,D
    L,D=rings(2600,lambda:rng.uniform(0,H),lambda:rng.uniform(0,H),True,1); L=gaussian_filter(L,1.1,mode='wrap')*1.5; big=gaussian_filter(rng.normal(0,1,(H,H)),26,mode='wrap'); big/=big.std(); lum=np.clip(.10+L*.85+big*.07,0,1.1); out[:H,H:,:3]=b*.75+(l-b*.75)*lum[...,None]; out[:H,H:,3]=1
    r=lambda:abs(rng.normal(0,.42)); L,D=rings(1500,lambda:H*(1-min(.97,r()*1.05)),lambda:H*(.5+np.clip(rng.normal(0,.2),-.46,.46)),False,1); core=((xx/H-.5)/.36)**2+((1-yy/H)/.62)**2; fuzz=gaussian_filter(rng.normal(0,1,(H,H)),9); fuzz/=fuzz.std(); core=np.clip((1.0+.28*fuzz-core)*5,0,1)
    a=np.maximum(gaussian_filter(D,1.),core); rad=((xx/H-.5)/.49)**2+(np.clip(.52-yy/H,0,1)/.50)**2; a*=np.clip((1.+.10*fuzz-rad)*4,0,1)*np.clip(np.minimum(xx,H-1-xx)/18,0,1)*np.clip(yy/18,0,1); lum=np.clip(.10+gaussian_filter(L,1.1)*1.35+.10*(1-yy/H),0,1.1); out[H:,H:,:3]=b*.75+(l-b*.75)*lum[...,None]; out[H:,H:,3]=np.clip(a,0,1)
    o=out.reshape(256,4,256,4,4); A=o[...,3:]; rgb=(o[...,:3]*np.maximum(A,1e-3)).mean((1,3))/np.maximum(A,1e-3).mean((1,3)); return np.concatenate([rgb,A.mean((1,3))],-1).astype(np.float32)
def skull_at(P,D):
    T=hi.tris(['SKIN_skull','SKIN_face','SKIN_neck']); D=np.array(D,float); q=scalp_point(P,T,D)
    for _ in range(12):          # a direction under the nape can miss: tip it up until it meets the skin
        bad=np.isnan(q[:,0])
        if not bad.any(): break
        D[bad]+=(0,.06,0); D[bad]/=np.linalg.norm(D[bad],axis=1,keepdims=True); q[bad]=scalp_point(P,T,D[bad])
    return q
def cap(P,thick,seed=1,bands=26,rows=8,lump=.35,repeat=(.105,.105),f=.55,edge=.12):
    """closed shell over the scalp. thick(az,el): thickness in cm at full height"""
    N=noise3(seed,f=f); az=np.linspace(-180,180,bands+1); V=np.zeros((bands+1,rows+1,3)); K=np.zeros((bands+1,rows+1))
    for i,a in enumerate(az):
        e=low(a)+(90-low(a))*np.linspace(0,1,rows+1)**.92; D=dirs_from(np.full(rows+1,a),e); q=skull_at(P,D); r=np.linalg.norm(q-C0,axis=1); ramp=np.array([edge/max(thick(a,e[0]),.2)]+list(np.interp(np.linspace(0,1,rows+1)[1:],[0,.13,.25,1],[.2,.72,.95,1.]))); t=thick(a,e)*ramp*(1+lump*N(q)*np.minimum(1,ramp*1.2)); V[i]=C0+D*(r+np.maximum(t,.08))[:,None]; K[i]=e
    V[-1]=V[0]; V[:,-1]=V[:,-1].mean(0); g=np.arange((bands+1)*(rows+1)).reshape(bands+1,rows+1); T=[]
    for i in range(bands):
        for j in range(rows): T+=[(g[i,j],g[i+1,j],g[i,j+1]),(g[i+1,j],g[i+1,j+1],g[i,j+1])]
    n=smooth(V.reshape(-1,3),np.array(T)) if False else h.smooth(V.reshape(-1,3),np.array(T)); c=V.reshape(-1,3)-C0; n*=np.sign((n*c).sum(1))[:,None]; n=n.reshape(V.shape)
    PP=[];TT=[];NN=[];UU=[]; b=0
    for i in range(bands):
        for j in range(rows+1):
            for s in(0,1): p=V[i+s,j]; PP.append(p); NN.append(n[i+s,j]); 
        for j in range(rows+1):      # curl field: mirrored tiles, never crossing the tile's edge
            for s in(0,1): x=((i+s)%2); yv=abs(((j*.5)%2)-1); UU.append((.5+.5*(.02+.96*x),.5*(.02+.96*yv)))
        for j in range(rows): a=b+2*j; TT+=[(a,a+1,a+2),(a+1,a+3,a+2)]
        b+=2*(rows+1)
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
def spots(n,seed,margin=1.,top=1.):
    """even points over the scalp (azimuth, elevation): a spiral with just as many points as fit, so no gaps"""
    rng=np.random.default_rng(seed)
    def lay(N): k=np.arange(N)+.5; y=1-1.65*k/N; return np.degrees(k*2.39996)%360-180,np.degrees(np.arcsin(np.clip(y,-1,1)))
    N=n
    while (lambda q:(q[1]>low(q[0])+margin).sum())(lay(N))<n: N+=2
    az,el=lay(N); ok=el>low(az)+margin; az,el=az[ok],el[ok]; return az+rng.uniform(-4,4,len(az)),np.minimum(el+rng.uniform(-3,3,len(az)),89)
def fringe(P,n=30,seed=21,size=(2.0,2.9),az=88,lean=(.55,.75,-.1),drop=1.2,col=None,seg=1):
    """short tufts along the front hairline: they hide the edge of the cap and break the line on the forehead"""
    rng=np.random.default_rng(seed); A=np.linspace(-az,az,n)+rng.uniform(-1.5,1.5,n); e=low(A)+rng.uniform(-drop,drop*1.5,n); D=dirs_from(A,e); q=skull_at(P,D); PP=[];TT=[];NN=[];UU=[]; b=0
    for i in range(n):
        up=np.array([0,1.,0]); d=D[i]*lean[0]+up*lean[1]+rng.normal(0,.22,3); d/=np.linalg.norm(d); s=np.cross(up,D[i]); s/=np.linalg.norm(s); s=s+rng.normal(0,.18,3); s/=np.linalg.norm(s); w=rng.uniform(*size); fl=rng.random()<.5; o=q[i]+D[i]*.12-d*.35
        for v,k in((.985,0),(.53,1)):
            for sd in(-1,1): PP.append(o+d*w*.95*k+s*sd*w*.5); nn=D[i]+np.array([0,.35,0])+s*sd*.3; NN.append(nn/np.linalg.norm(nn)); UU.append((.505 if (sd<0)!=fl else .995,v))
        TT+=[(b,b+1,b+2),(b+1,b+3,b+2)]; b+=4
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
def tufts(P,thick,n=110,seed=3,size=(4.4,6.4),sink=.55,droop=.15,tilt=.45):
    """curl tufts standing out of the cap: two crossed directions are not needed, they are many and turned at random"""
    rng=np.random.default_rng(seed); az,el=spots(n,seed); D=dirs_from(az,el); q=skull_at(P,D); PP=[];TT=[];NN=[];UU=[]; b=0
    for i in range(len(az)):
        t=thick(az[i],el[i])*np.interp(el[i]-low(az[i]),[0,14],[.6,1.]); d=D[i]+rng.normal(0,tilt*.5,3)+(0,-droop,0); d/=np.linalg.norm(d); s=np.cross(d,rng.normal(0,1,3)); s/=np.linalg.norm(s); w=rng.uniform(*size)*(.6+.4*min(1,t/3)); ht=w*rng.uniform(.75,1.); o=q[i]+D[i]*t*sink
        fl=rng.random()<.5
        for v,k in((.985,0),(.515,1)):
            for sd in(-1,1): p=o+d*ht*k*.75+s*sd*w*.5; PP.append(p); nn=D[i]*.9+d*.5+s*sd*.35+np.array([0,.25,0]); NN.append(nn/np.linalg.norm(nn)); UU.append((.505 if (sd<0)!=fl else .995,v))
        TT+=[(b,b+1,b+2),(b+1,b+3,b+2)]; b+=4
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
def twists(P,n=190,seed=4,length=(3.4,4.8),width=1.6,segs=2,stand=.9,droop=.55,base=.45):
    """cards that carry two thin twists each"""
    rng=np.random.default_rng(seed); W=World(P); az,el=spots(n,seed,.5); D=dirs_from(az,el); q=skull_at(P,D); G=[]; NZ=noise3(seed+5,f=.35); up=np.interp(el-low(az),[0,14],[.65,1.])
    for i in range(len(az)):
        d=D[i]*stand+np.clip(rng.normal(0,.30,3),-.42,.42)+(0,.08,0); d/=np.linalg.norm(d); L=rng.uniform(*length)*(1+.10*NZ(q[i:i+1])[0])*up[i]; t=np.linspace(0,1,64); bend=np.clip(rng.normal(0,.30,3),-.4,.4); G.append(q[i]+D[i]*base+np.outer(t*L,d)+np.outer(t**2*L,bend+np.array([0,-droop*rng.uniform(.5,1.2),0])))
    G=np.array(G); s,gr=W.sd(G.reshape(-1,3),(0,)); need=np.tile(np.interp(np.linspace(0,1,64),[0,.3,1],[.3,.9,.9]),len(G)); G=(G.reshape(-1,3)+gr*np.clip(need-s,0,2)[:,None]).reshape(G.shape)
    s,_=W.sd(G[:,-1],(0,)); cap_=np.percentile(s,80); f=np.clip(cap_/np.maximum(s,1e-3),0,1)[:,None,None]; G=G[:,:1]+(G-G[:,:1])*f
    m=ribbons(W,G,width*rng.uniform(.85,1.15,len(G)),rng.integers(0,2,len(G)),segs,rng=rng,vr=(.02,.99),ncol=4,taper=(1.,1.1,1.15),rnd=.45,tilt=rng.uniform(-1.3,1.3,len(G))); return m
def locs(P,n=112,seed=6,length=(6.2,9.2),width=2.1,segs=4,off=(1.2,3.0),throat=60.,fall=8):
    """locs that start at the front hairline, stand a little at the root and bend over; ``fall`` of them drop onto the forehead"""
    rng=np.random.default_rng(seed); W=World(P); az,el=spots(n,seed,.5); D=dirs_from(az,el); q=skull_at(P,D); s,g=W.sd(q,(0,)); ho=D*np.array([1,0,1]); ho/=np.maximum(np.linalg.norm(ho,axis=1,keepdims=True),1e-6); front=(abs(az)<50)&(el<62); ho[:,0]+=np.sign(D[:,0]+.02)*np.where(front,1.3,np.interp(el,[40,60],[.1,.5])); j=np.where(front&(abs(az)<34))[0]; pick=rng.permutation(j)[:fall]; ho[pick]=D[pick]*(1,0,1)+np.clip(rng.normal(0,.3,(len(pick),3)),-.4,.4)*(1,0,0)
    d=ho*.55+D*np.interp(el,[0,45,80],[.35,.6,1.])[:,None]+np.clip(rng.normal(0,.24,(len(q),3)),-.38,.38); Ln=rng.uniform(*length,len(q))*np.interp(el-low(az),[0,20,60],[.62,.85,1.]); Ln[pick]=rng.uniform(4.6,7.4,len(pick))
    G=grow(W,q+g*.25,d,Ln,rng.uniform(*off,len(q)),rng=rng,wave=.55,wl=5.,throat=throat,grav=.26,keep=.84,off_body=np.full(len(q),.7)); a=np.degrees(np.arctan2(G[...,0],G[...,2]-5)); face=(abs(a)<42)&(G[...,1]<46.); keep=face.mean(1)<.08; keep[pick]=True; G=G[keep]; u=np.linspace(0,1,64)
    c=np.clip(rng.normal(0,.9,(len(G),3)),-1.2,1.2)*(1,.4,1); G=G+(c[:,None]*(u**2.2)[None,:,None])      # each one curls its own way at the end
    q2=G.reshape(-1,3); s,gr=W.sd(q2,(0,)); need=np.tile(np.interp(u,[0,.2,.6,1],[.4,1.7,1.4,.7]),len(G)); G=(q2+gr*np.clip(need-s,0,2)[:,None]).reshape(G.shape)
    return ribbons(W,G,width*rng.uniform(.8,1.15,len(G)),rng.integers(0,4,len(G)),segs,rng=rng,vr=(.02,.99),taper=(1.,1.05,.95),rnd=.75,tilt=rng.uniform(-.5,.5,len(G)))
def rim_locs(P,n=46,seed=8,length=(5,8),width=1.5,az=95,segs=4,clear=(.4,1.),wave=.25,front=.7,cols=(0,1,2,3),spread=.35,ncol=8,flat=.35):
    """what hangs out under the shell: single locs or twists, each pulled over the collar like the long hair"""
    from locks import taut
    rng=np.random.default_rng(seed); W=World(P,'HI_HELMET_C'); st,sp,sn=W.shell; G=[]
    for i,x in enumerate(np.linspace(-az,az,n)+rng.uniform(-2.5,2.5,n)):
        o=np.array([np.sin(np.radians(x)),0,-np.cos(np.radians(x))]); ry=rim_height(np.array([[o[0]*8,0,9+o[2]*8]]))[0]; t=np.linspace(5,14,70); pt=np.array([0,ry+1.2,9.])+o*t[:,None]; ds,_=st.query(pt); sh=t[np.argmin(ds)]; hd,_=W.sd(pt,(0,)); a=np.where(hd>.2)[0]; lo=t[a[0]] if len(a) else sh-2.5
        c=clear[i%2]; rr=max(lo+.12,min(sh-1.7+c*.8,sh-.75-width*.10)); p0=np.array([0,ry+1.2,9.])+o*rr; f=abs(x)/az; d=np.array([o[0]*spread+rng.normal(0,.10),0,-1.]); d/=np.linalg.norm(d); g,L=taut(W,p0,d,rng.uniform(*length)*np.interp(f,[0,.6,1],[1,1,front])+1.2,c)
        s=np.linspace(0,1,64)*L; g=g+np.outer(np.sin(s/6*6.28+rng.uniform(0,6.28))*wave*np.clip((s-2)/4,0,1),np.array([d[2],0,-d[0]])); G.append(g)
    G=np.array(G); q=G.reshape(-1,3); s,gr=W.sd(q,(1,)); push=np.clip(.35-s,0,1.2)*(s>-4)*np.tile(np.linspace(0,1,64)>.25,len(G)); G=gaussian_filter1d((q+gr*push[:,None]).reshape(G.shape),1.5,axis=1,mode='nearest')
    return ribbons(W,G,width*rng.uniform(.85,1.15,len(G)),rng.choice(cols,len(G)),segs,rng=rng,ncol=ncol,vr=(.12,.99),taper=(1.,1.05,.9),rnd=.75,tilt=rng.uniform(-.35,.35,len(G))*flat)
def afro_rim(P,n=30,seed=9,az=100,wide=1.):
    """the curls that puff out under the back of the shell"""
    rng=np.random.default_rng(seed); W=World(P,'HI_HELMET_C'); st,sp,sn=W.shell; PP=[];TT=[];NN=[];UU=[];b=0
    for i,x in enumerate(np.linspace(-az,az,n)+rng.uniform(-2,2,n)):
        o=np.array([np.sin(np.radians(x)),0,-np.cos(np.radians(x))]); ry=rim_height(np.array([[o[0]*8,0,9+o[2]*8]]))[0]; t=np.linspace(5,14,70); ds,_=st.query(np.array([0,ry+1,9.])+o*t[:,None]); sh=t[np.argmin(ds)]; k=(.55,1.5)[i%2]; p0=np.array([0,ry+.9,9.])+o*(sh-k); side=np.array([o[2],0,-o[0]]); w=rng.uniform(3.6,4.8)*wide; d=np.array([o[0]*.25,-1,o[2]*.25])+side*rng.normal(0,.15); d/=np.linalg.norm(d); ht=rng.uniform(2.6,3.6)*np.interp(abs(x)/az,[0,.7,1],[1,1,.7])
        for v,q in((.985,0),(.56,1)):
            for sd in(-1,1): PP.append(p0+d*ht*q+side*sd*w*.5); nn=o*.9+np.array([0,.2,0])+side*sd*.3; NN.append(nn/np.linalg.norm(nn)); UU.append((.505 if (sd<0)!=(i%3==0) else .995,v))
        TT+=[(b,b+1,b+2),(b+1,b+3,b+2)]; b+=4
    return np.array(PP),np.array(TT),np.array(NN),np.array(UU)
DARK=((8,7,7),(50,43,39))
def afro(P,seed=1,side=7.2,top=4.4,front=3.8,back=4.8,n=130):
    th=lambda a,e:np.interp(abs(a),[0,40,85,180],[front,side*.85,side,back])*np.clip(1-np.asarray(e)/90.,0,1)**.8+top*(1-np.clip(1-np.asarray(e)/90.,0,1)**.8)
    return merge([cap(P,lambda a,e:th(a,e)*.72,seed,lump=.3),tufts(P,th,n,seed+2),fringe(P,34,seed+20,(2.6,3.8),az=95)])
def twist_top(P,seed=1): return merge([cap(P,lambda a,e:np.full(np.shape(e),.9) if np.ndim(e) else .9,seed,bands=20,rows=6,lump=.3),twists(P,seed=seed+3),fringe(P,30,seed+20)])
def loc_top(P,seed=1): return merge([cap(P,lambda a,e:np.interp(e,[0,40,60,90],[1.,1.8,1.7,1.25]),seed,bands=20,rows=6,lump=.45),locs(P,seed=seed+5),fringe(P,26,seed+20,(1.9,2.6))])
if __name__=='__main__':
    t=coil_tex(*DARK); Image.fromarray((np.clip(t,0,1)*255).astype(np.uint8)).save(F+'hair/work/t_coil.png'); V=[('',0),('',38),('',90),('',142),('',180)]; R_=[]; BARE=[]; g=F+'faces/work/hs/'
    KIT['BAL']=dict(j=(.17,.11,.40),shell=(.05,.05,.06),mask=(.05,.05,.06)); KIT['CLE']=dict(j=(.20,.12,.08),shell=(.8,.3,.05),mask=(.8,.8,.8))
    Pf,kf=fhead('00-0039064'); O=hi.pos.copy(); ph=lambda i:dict(face=W+f'cur/h{i}.png',neck=W+f'cur/n{i}.png')
    for nm,pid,kit,P,k,m in(('FLOWERS, wide afro','1138','BAL',Pf,kf,afro),('YOUNG, short standing twists','3330','BAL',O,None,twist_top),('WARD, medium locs','5128','CLE',O,None,loc_top)):
        if k is None: k=ph(pid) if os.path.exists(W+f'cur/h{pid}.png') else kf
        H=m(P); BARE.append(H); R_.append((f'{nm} ({len(H[0])} vertices)',row(pid,kit,False,hh(H,t),P=P,size=400,views=V,**k)))
    ph=[crop(g+f'{i}.png',(.5,.42,.33)) for i in('00-0039064','00-0041494','00-0034856')]
    S=[(R_[i][0]+', offline render; last picture is real',R_[i][1][:4]+[ph[i]]) for i in range(3)]
    
    zz=[]
    if 1: sheet(S,'Three new hair shapes. Offline renders, not in-game pictures. Young and Ward are on borrowed or old faces.',F+'hair/pics/afro_twists_locs_round3.png',views=V)
    import sys
    if len(sys.argv)>1: sys.exit()
    SET={'afro':(Pf,kf,'1138','BAL','FLOWERS',afro_rim(Pf,n=20),afro_rim(Pf,n=8,wide=2.3)),
         'twists':(O,None,'3330','BAL','YOUNG',rim_locs(O,n=26,length=(2.2,3.4),width=1.6,segs=1,cols=(0,1),ncol=4),rim_locs(O,n=9,length=(2.4,3.2),width=5.2,segs=1,cols=(0,),ncol=2)),
         'locs':(O,None,'5128','CLE','WARD',rim_locs(O,n=34,length=(3.5,6.5),width=1.9,segs=2),rim_locs(O,n=12,length=(4.5,6.),width=5.4,segs=2,cols=(0,),ncol=2,clear=(.6,.6)))}
    O2=[]; out={}
    for (key,(P,k,pid,kit,nm,on,far)),bare in zip(SET.items(),BARE):
        if k is None: k=dict(face=W+f'cur/h{pid}.png',neck=W+f'cur/n{pid}.png') if os.path.exists(W+f'cur/h{pid}.png') else kf
        print(key,'bare',len(bare[0]),'helmet',len(on[0]),'distance',len(far[0]))
        for part,m in(('off',bare),('on',on),('far',far)):
            for i,a in enumerate(m): a=np.asarray(a); out[f'{key}_{part}_{i}']=a.astype(np.float32 if a.dtype.kind=='f' else np.int32)
        O2.append((f'{nm}: helmet on {len(on[0])} vertices (first three), distance version {len(far[0])} vertices (last two)',row(pid,kit,True,hh(on,t),P=P,size=400,views=[('',38),('',142),('',180)],**k)+row(pid,kit,True,hh(far,t),P=P,size=400,views=[('',142),('',180)],**k)))
    np.savez_compressed(F+'hair/work/coils_meshes.npz',**out)
    sheet(O2,'Helmet on. Offline renders, not in-game pictures.',F+'hair/pics/afro_twists_locs_helmet_on.png',views=V)
    sheet(R_,'Work in progress, offline render',F+'hair/work/w4.png',views=V)
