from hairgen import *
from show import *
sys.path.append(W)
def lin(c): return np.array(c)/255.
def dirs_from(az,el): a,e=np.radians(az),np.radians(el); return np.stack([np.sin(a)*np.cos(e),np.sin(e),np.cos(a)*np.cos(e)],1)
def long_off(P,seed=3,L=(34,41),wave=.75,n=(44,56,44),width=3.3,off=(.35,.75,1.15),segs=10,W=None,throat=38.,wide=12.):
    """helmet off: middle parting, over the ears, down to the collar. three layers, inner first"""
    rng=np.random.default_rng(seed); W=W or World(P); T=hi.tris(['SKIN_skull','SKIN_face']); parts=[]
    for layer,(cnt,of,cols) in enumerate(zip(n,off,((0,1),(2,3,4),(5,6,7)))):
        k=int(cnt*.58); z=(np.arange(k)+rng.uniform(.1,.9,k))/k; el=np.interp(z,[0,.45,1],[42,84,122]); sgn=np.where(np.arange(k)%2,1,-1); a=np.radians(el)
        sp=(.03+.16*rng.random(k)*np.clip((70-el)/30,0,1)+.05*rng.random(k)); D=np.stack([sgn*sp*np.where(layer==2,.6,1.),np.sin(a),np.cos(a)],1)
        kb=cnt-k; az=np.linspace(-100,100,kb)+rng.uniform(-7,7,kb); ee=np.where(np.arange(kb)%2,rng.uniform(48,72,kb),rng.uniform(15,45,kb)); D=np.concatenate([D,dirs_from(180+az,ee)]); D/=np.linalg.norm(D,axis=1,keepdims=True)
        r=scalp_point(P,T,D); ok=~np.isnan(r[:,0]); D=D[ok];r=r[ok]; fr=(np.arange(cnt)<k)[ok]; s,g=W.sd(r,(0,)); back=np.where(fr,np.interp(np.degrees(np.arctan2(D[:,1],D[:,2])),[40,75,120],[-.75,-.35,-.9]),-.05)
        out=np.stack([np.where(fr,np.sign(D[:,0])*np.interp(np.degrees(np.arctan2(D[:,1],D[:,2])),[40,75,122],[.9,1.,.35]),D[:,0]*.25),np.where(fr,-.1,-1.),back],1); out-=g*(out*g).sum(1,keepdims=True)
        Ln=rng.uniform(*L,len(r))*np.where(fr,1.,np.interp(D[:,1],[.2,.9],[.72,1.])); offs=np.maximum(.3,of+rng.uniform(-.2,.25,len(r)))
        G=grow(W,r+g*.1,out+.12*g,Ln,offs,throat=throat,over=(0,80,80)[layer],wide=wide,rng=rng,lock=.35,wave=wave,off_body=offs*.8,flick=.15)
        G=keepers(G); parts.append(ribbons(W,G,width*rng.uniform(.85,1.2,len(G)),rng.choice(cols,len(G)),segs,rng=rng,tilt=rng.normal(0,.07,len(G))))
    return merge(parts)
def keepers(G):
    """drop strands that would lie flat along the top of a shoulder pad"""
    bad=((abs(G[...,0])>13.2)&(G[...,1]>29)).any(1); return G[~bad]
def helmet_on(length=(11,15),seed=5,n=(26,46,40),wave=.7,az=112,W=None,width=3.5,tuck=2.2,P=None,segs=6,front=.45,flare=.3,wide=10.5):
    """what falls from under the back rim of the shell: three layers, starting inside the shell"""
    rng=np.random.default_rng(seed); W=World(P,'HI_HELMET_C'); T=hi.tris(['HI_HELMET_C']); q=hi.pos[np.unique(T)]; a=np.degrees(np.arctan2(q[:,0],-(q[:,2]-9)))
    A=np.linspace(-180,180,73); rim=np.array([q[abs((a-x+180)%360-180)<9][:,1].min() if (abs((a-x+180)%360-180)<9).any() else 32. for x in A]); parts=[]
    for layer,(cnt,cols) in enumerate(zip(n,((0,1),(2,3,4),(5,6,7)))):
        z=np.linspace(-1,1,cnt); z=np.sign(z)*abs(z)**1.25*az+rng.uniform(-3,3,cnt); ry=np.interp(z,A,rim)+tuck+rng.uniform(-.3,.6,cnt); rad=[]
        for x,y in zip(z,ry):   # radius: between the neck and the shell, nearer the shell for the outer layers
            d=np.array([np.sin(np.radians(x)),0,-np.cos(np.radians(x))]); o=np.array([0,y,9.]); t=np.linspace(4,14,60); pt=o+d*t[:,None]; sn,_=W.sd(pt,(0,)); st,_=W.shell[0].query(pt); inside=np.where(sn>.15)[0]; lo=t[inside[0]] if len(inside) else 8.; k=t[np.argmin(st)]; k=max(lo+.6,k-.55); rad.append(lo+(k-lo)*(.25,.6,.92)[layer])
        rad=np.array(rad); zr=np.radians(z); r=np.stack([np.sin(zr)*rad,ry,9-np.cos(zr)*rad],1); out=np.stack([np.sin(zr)*flare*(1+layer*.6),np.full(cnt,-1.),-np.cos(zr)*flare*(1+layer*.6)],1)
        Ln=rng.uniform(*length,cnt)*np.interp(abs(z),[0,60,az],[1,1.,front])*(1.,1.,.88)[layer]+tuck; offs=np.full(cnt,(.3,.7,1.1)[layer])+rng.uniform(-.1,.3,cnt)
        G=grow(W,r,out,Ln,offs,shell=True,throat=62.,over=(0,72,72)[layer],wide=wide,rng=rng,lock=.18,wave=wave,wl=6.,off_body=offs*.9,grav=.12)
        G=keepers(G); cnt=len(G); parts.append(ribbons(W,G,width*rng.uniform(.85,1.2,cnt),rng.choice(cols,cnt),segs,rng=rng,vr=(.12,1.),tilt=rng.normal(0,.08,cnt)))
    return merge(parts)
def tex_long(root,mid,tip,seed=1):
    r,m,t=lin(root),lin(mid),lin(tip)
    inn=dict(root=r*.7,mid=m*.68,tip=m*.75,dense=.72,end=.78,count=230,wave=.03,clumps=3,lock=.12); md=dict(root=r*.95,mid=m*.95,tip=t*.95,dense=.62,end=.66,count=250,wave=.045,clumps=3); out=dict(root=r*1.05,mid=m*1.08,tip=t*1.05,dense=.45,end=.52,count=200,wave=.06,clumps=3,lock=.2,knee=.45)
    return atlas([inn,dict(inn,end=.7),md,dict(md,dense=.55,clumps=4),dict(md,wave=.07,clumps=2),out,dict(out,dense=.3,count=150),dict(out,dense=.12,count=90,wave=.08,clumps=4)],seed=seed)
def tex_lawrence(): return tex_long((66,46,36),(122,90,69),(182,146,115))
def fhead(gsis):
    import facemorph as FM; j=json.load(open(W+f'out/{gsis}.json')); P=hi.pos.copy(); w=dict(j['weights'])
    for k in('GL_HAIRLINE_HIGH','GL_HAIRLINE_LOW','GL_HAIRLINE_LEFT','GL_HAIRLINE_RIGHT','GL_FACE_FLATTOP'): w[k]=0
    P[:len(FM.head()['pos'])]+=FM.morphed(w)-FM.head()['pos']; return P,dict(face=W+f'out/{gsis}_h.png',neck=W+f'out/{gsis}_n.png')
def game_head(gsis):
    """the head exactly as the game builds it, hairline values included (fhead leaves them out, for hair with its own hairline)"""
    import facemorph as FM; P=hi.pos.copy(); P[:len(FM.head()['pos'])]+=FM.morphed(dict(json.load(open(W+f'out/{gsis}.json'))['weights']))-FM.head()['pos']; return P
def outer_head(gsis,margin=0.):
    """cloth that several players share is fitted over the outermost point of all their heads, the plain head included"""
    P=hi.pos.copy(); r=np.linalg.norm(P-C0,axis=1); i=np.unique(hi.tris(['SKIN_skull','SKIN_face']))
    for g in gsis:
        Q=game_head(g); q=np.linalg.norm(Q-C0,axis=1); m=np.zeros(len(P),bool); m[i]=q[i]>r[i]; P[m]=Q[m]; r[m]=q[m]
    P[i]+=(P[i]-C0)/r[i][:,None]*margin; return P          # margin: for wearers whose head has not been measured
def law_head(): return fhead('00-0036971')
def tex_kittle(): return tex_long((92,60,38),(158,108,66),(206,158,106),seed=4)
def hh(H,tex): return [(H[0],H[1],H[2],H[3],tex,(1,1,1),.25)]
def crop(path,box,size=400):
    m=Image.open(path).convert('RGB') if not path.endswith('.png') else None
    if m is None:
        a=Image.open(path).convert('RGBA'); m=Image.new('RGBA',a.size,(84,89,97,255)); m.alpha_composite(a); m=m.convert('RGB')
    x,y,r=box; w=m.size[0]; return m.crop((int(x*w-r*w),int(y*m.size[1]-r*w),int(x*w+r*w),int(y*m.size[1]+r*w))).resize((size,size),Image.LANCZOS)
def compare(name,pid,kit,off,on,tex,P,kw,photos,out,tag):
    V=[('',0),('',38),('',90),('',180)]; o=old_hair('long_flow','strands_blond'); S=[('OLD, helmet off (12/10 candidate disc)',row(pid,kit,False,o,size=400,views=V)),('NEW, helmet off'+tag,row(pid,kit,False,hh(off,tex),P=P,size=400,views=V,**kw)),('OLD, helmet on',row(pid,kit,True,o,size=400,views=V)),('NEW, helmet on',row(pid,kit,True,hh(on,tex),P=P,size=400,views=V,**kw)),('REAL',photos)]
    sheet(S,f'{name}. OLD and NEW are offline renders, not in-game pictures.',out,views=V)
if __name__=='__main__':
    P2,kw=law_head(); tl=tex_lawrence(); tk=tex_kittle(); V=[('f',0),('q',38),('s',90),('bq',142),('b',180)]
    for n,t in(('t_law',tl),('t_kit',tk)): Image.fromarray((np.clip(t,0,1)*255).astype(np.uint8)).save(F+f'hair/work/{n}.png')
    a=long_off(P2); b=helmet_on(P=P2,length=(13,18)); PK=hi.pos.copy(); kk=dict(face=W+'cur/h2677.png',neck=W+'cur/n2677.png')
    c=long_off(PK,seed=8,L=(46,54),wave=.6); d=helmet_on(P=PK,seed=9,length=(22,30),wave=.7)
    print('verts law off/on, kittle off/on',[len(x[0]) for x in(a,b,c,d)])
    g=F+'hair/refs/gal/full/'
    if len(sys.argv)>1 and sys.argv[1]=='cmp':
        compare('TREVOR LAWRENCE','0358','JAX',a,b,tl,P2,kw,[crop(W+'hs/00-0036971.png',(.5,.42,.33)),crop(g+'J264.jpg',(.53,.3,.09)),crop(g+'K059.jpg',(.45,.3,.15)),crop(g+'K081.jpg',(.35,.33,.15))],F+'hair/pics/lawrence_old_new_real.png',' (with the faces helper\'s new head)')
        compare('GEORGE KITTLE','2677','SF',c,d,tk,PK,kk,[crop(W+'hs/00-0033288.png',(.5,.42,.36)),crop(g+'SF24.jpg',(.5,.38,.35)),crop(g+'SF4.jpg',(.54,.3,.09)),crop(g+'SF6.jpg',(.54,.4,.08))],F+'hair/pics/kittle_old_new_real.png',' (old face texture; his new face is not made yet)'); sys.exit()
    R_=[('LAWRENCE helmet off',row('0358','JAX',False,hh(a,tl),P=P2,size=400,views=V,**kw)),('LAWRENCE helmet on',row('0358','JAX',True,hh(b,tl),P=P2,size=400,views=V,**kw)),('KITTLE helmet off (his new face is not made yet)',row('2677','SF',False,hh(c,tk),P=PK,size=400,views=V,**kk)),('KITTLE helmet on',row('2677','SF',True,hh(d,tk),P=PK,size=400,views=V,**kk))]
    if len(sys.argv)>1:
        for i in range(4): R_[i]=(R_[i][0],R_[i][1][2:])
        V=V[2:]
    sheet(R_,'WORK IN PROGRESS, offline render',F+'hair/work/w2.png',views=V)
