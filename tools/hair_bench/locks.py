"""helmet on, second version: smooth locks. Every strand lies in its own vertical plane, starts inside the shell, passes
under the rim and is pulled taut over the collar and the back (upper hull of the body's profile in that plane)."""
from longhair import *
def taut(W,p0,d,length,clear,dive=1.6):
    """path from p0 (inside the shell, above the rim) along horizontal direction d. returns (64,3) and arc length"""
    q=W.sets[1][1]; n=np.array([d[2],0,-d[0]]); rel=q-p0; m=(abs(rel@n)<1.3)&(rel@d>-6); s=rel[m]@d; y=q[m][:,1]
    c=np.array([-3.,p0[1]-22.]); th=np.degrees(np.arctan2(s-c[0],y-c[1])); r=np.hypot(s-c[0],y-c[1])   # 0 = up, 90 = backwards
    A=np.arange(0,130,2.); R=np.array([r[abs(th-a)<2.6].max() if (abs(th-a)<2.6).any() else 0 for a in A])+clear
    e=np.array([0.,p0[1]-dive])                          # the rim: it leaves the helmet here
    a0=np.degrees(np.arctan2(e[0]-c[0],e[1]-c[1])); pts=[(e[0],e[1])]+[(c[0]+R[i]*np.sin(np.radians(A[i])),c[1]+R[i]*np.cos(np.radians(A[i]))) for i in range(len(A)) if A[i]>a0+2 and R[i]>clear+4]
    pts=np.array(pts); hull=[pts[0]]; i=0                # taut string: from each point go to the outermost next one
    while i<len(pts)-1:
        v=pts[i+1:]-pts[i]; ang=np.degrees(np.arctan2(v[:,0],v[:,1])); ang=np.where(ang<-40,ang+360,ang); L=np.hypot(*v.T); k=np.argmin(ang+ (L>16)*1e3); i=i+1+k; hull.append(pts[i])
    hull=np.array([[0-.15,p0[1]]]+hull); seg=np.concatenate([[0],np.cumsum(np.hypot(*np.diff(hull,axis=0).T))]); t=np.arange(0,min(seg[-1],length+6),.25); g=np.stack([np.interp(t,seg,hull[:,k]) for k in(0,1)],1); g=gaussian_filter1d(g,3.5,axis=0,mode='nearest'); g[0]=hull[0]
    P=p0+np.outer(g[:,0],d); P[:,1]=g[:,1]; seg=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1))]); T=np.linspace(0,min(length,seg[-1]),64); return np.stack([np.interp(T,seg,P[:,k]) for k in range(3)],1),T[-1]
def helmet_locks(P=None,seed=5,length=(14,19),az=80,locks=8,layers=((18,.25,(0,1,2),3.9),(22,.6,(2,3,4),3.6),(16,.95,(5,6),3.4)),wave=.75,wl=8.,segs=8,pull=.5,spread=.2,front=.6,tilt=.06,gather=0.,taper=(.9,1.,.6)):
    rng=np.random.default_rng(seed); W=World(P,'HI_HELMET_C'); st,sp,sn=W.shell; parts=[]
    lz=np.linspace(-az*.93,az*.93,locks)+rng.uniform(-3,3,locks); lp=rng.uniform(0,6.28,locks); ll=rng.permutation(np.linspace(*length,locks)); near=[]
    for depth,clear,cols,width in layers:
        cnt=depth; z=np.linspace(-az,az,cnt)+rng.uniform(-2,2,cnt); G=[]; LN=[]
        for i,x in enumerate(z):
            k=np.argmin(abs(lz-x)); o=np.array([np.sin(np.radians(x)),0,-np.cos(np.radians(x))]); ry=rim_height(np.array([[o[0]*8,0,9+o[2]*8]]))[0]
            t=np.linspace(5,14,70); pt=np.array([0,ry+1.4,9.])+o*t[:,None]; ds,_=st.query(pt); sh=t[np.argmin(ds)]; hd,_=W.sd(pt,(0,)); a=np.where(hd>.2)[0]; lo=t[a[0]] if len(a) else sh-2.5
            rr=max(lo+.15,sh-1.5+clear*.8); p0=np.array([0,ry+1.4,9.])+o*rr; f=abs(x)/az; d=np.array([o[0]*spread*(1-f*.6),0,-1.]); d/=np.linalg.norm(d)
            g,L=taut(W,p0,d,ll[k]*np.interp(f,[0,.6,1],[1,1,front])*rng.uniform(.9,1.06)*(1.04 if clear<.3 else 1),clear)
            u=np.linspace(0,1,64); s=u*L; side=np.array([d[2],0,-d[0]]); c=(lz[k]-x)*np.pi/180*rr*-1; b=pull*np.clip((s-4)/12,0,1)**1.3
            lat=np.sin(s/wl*6.28+lp[k])*wave*np.clip((s-2)/8,0,1)+np.sin(s/wl*9+lp[k]*2+i)*wave*.22*np.clip((s-2)/8,0,1); g=g+np.outer(b*c*np.sign((side@np.array([np.cos(np.radians(x)),0,np.sin(np.radians(x))])) or 1)*-1+lat,side)
            G.append(g); LN.append(L)
        G=np.array(G); K=np.array([np.argmin(abs(lz-x)) for x in z]); u=np.linspace(0,1,64)
        if gather:
            for k in range(locks):
                i=np.where(K==k)[0]
                if len(i): mx=G[i][...,0].mean(0)+np.sin(lp[k])*1.6*u**2; G[i,:,0]+=(mx-G[i][...,0])*gather*np.clip((u-.15)/.6,0,1)**1.2
        q=G.reshape(-1,3); s,gr=W.sd(q,(1,)); w=np.tile(np.linspace(0,64,64)>14,len(G)); push=np.clip(clear*.8-s,0,1.5)*(s>-4)*w; G=gaussian_filter1d((q+gr*push[:,None]).reshape(G.shape),1.5,axis=1,mode='nearest')
        parts.append(ribbons(W,G,width*rng.uniform(.9,1.12,cnt),rng.choice(cols,cnt),segs,rng=rng,vr=(.14,1.),tilt=rng.normal(0,tilt,cnt),taper=taper))
    return merge(parts)
if __name__=='__main__':
    KONLY=len(sys.argv)>1
    P2,kw=law_head(); PK=hi.pos.copy(); kk=dict(face=W+'cur/h2677.png',neck=W+'cur/n2677.png'); tl=tex_lawrence(); tk=tex_kittle(); Z=np.load(F+'hair/work/meshes1.npz'); B=lambda n:tuple(Z[f'{n}_{i}'] for i in range(4))
    Zl=np.load(F+'hair/work/locks_law_accepted.npz'); a=tuple(Zl[f'lawrence_on_{i}'] for i in range(4)); b=helmet_locks(PK,seed=12,length=(16,24.5),wave=.3,wl=13.,locks=7,spread=.1,az=74,layers=((13,.3,(1,),3.2),(16,.8,(3,),2.9),(11,1.3,(5,6),2.5)),gather=.5,tilt=0.,taper=(1.,.95,.45),segs=8); V=[('',0),('',38),('',90),('',142),('',180)]
    np.savez(F+'hair/work/locks.npz',**{f'{n}_{i}':x for n,m in(('lawrence_on',a),('kittle_on',b)) for i,x in enumerate(m)})
    R_=[]
    for nm,pid,kit,P,k,t,o,n in(('LAWRENCE','0358','JAX',P2,kw,tl,B('lawrence_on'),a),('KITTLE','2677','SF',PK,kk,tk,B('kittle_on'),b)):
        if KONLY and nm!='KITTLE': continue
        R_+=[(f'{nm} version seen before ({len(o[0])} vertices)',row(pid,kit,True,hh(o,t),P=P,size=400,views=V,**k)),(f'{nm} new helmet edge ({len(n[0])} vertices)',row(pid,kit,True,hh(n,t),P=P,size=400,views=V,**k))]
    sheet(R_,'Helmet on. Offline render, not an in-game picture.',F+'hair/work/w3.png',views=V)
