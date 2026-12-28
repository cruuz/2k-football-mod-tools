"""headband (12/22: Mahomes and others, helmet off): wide cloth ring low on the forehead, over the top of the ears, club logo in front; the hair stays free above it"""
from coils import *
AZ_=[0,25,50,75,95,120,150,180]
LOWE=[8.5,8,6.3,4,2.5,-12,-24,-28]; TOPE={'wide':[35,34,31,28,24,12,-2,-7],'narrow':[31,30,25.5,19.5,14,1,-11,-15]}
def at(t,az): return np.interp(abs((np.asarray(az)+180)%360-180),AZ_,t)
def ucoord(az): return .5+np.sign(az)*np.interp(abs(az),[0,45,180],[0,.25,.5])       # the front quarter gets half the texture: that is where the logo sits
def band(P,kind='wide',segs=28,rows=4,off=.34,v0=0.,v1=1.):
    a=np.concatenate([np.linspace(-180,-60,8)[:-1],np.linspace(-60,60,segs-14+1),np.linspace(60,180,8)[1:]]); W=World(P); V=np.zeros((len(a),rows+1,3))
    for i,z in enumerate(a):
        e=np.linspace(at(TOPE[kind],z),at(LOWE,z),rows+1); q=skull_at(P,dirs_from(np.full(rows+1,z),e)); d=q-C0; r=np.linalg.norm(d,axis=1); V[i]=C0+d/r[:,None]*(r+off*np.interp(np.linspace(0,1,rows+1),[0,.25,.8,1],[.45,1,1,.5]))[:,None]
    V[-1]=V[0]; V[1:-1]=gaussian_filter1d(V,.8,axis=0,mode='wrap')[1:-1]
    for _ in range(5):          # nothing of the head may come through, between the points as well
        q=V.reshape(-1,3); s,g=W.sd(q,(0,)); V=(q+g*np.clip(.16-s,0,1)[:,None]).reshape(V.shape)
        for ax in(0,1):
            A=V[:-1] if ax==0 else V[:,:-1]; B=V[1:] if ax==0 else V[:,1:]
            for f in(.33,.67):
                m=A*(1-f)+B*f; s,g=W.sd(m.reshape(-1,3),(0,)); k=(g*np.clip(.14-s,0,.8)[:,None]*.7).reshape(m.shape); A+=k; B+=k
        V[-1]=V[0]
    n_=len(a); g=np.arange(n_*(rows+1)).reshape(n_,rows+1); TT=[t for i in range(n_-1) for j in range(rows) for t in((g[i,j],g[i+1,j],g[i,j+1]),(g[i+1,j],g[i+1,j+1],g[i,j+1]))]
    n=h.smooth(V.reshape(-1,3),np.array(TT)); n*=np.sign((n*(V.reshape(-1,3)-C0)).sum(1))[:,None]; n=n.reshape(V.shape); PP=[];T2=[];NN=[];UU=[];b=0
    for i in range(n_-1):
        for j in range(rows+1):
            for s in(0,1): PP.append(V[i+s,j]); NN.append(n[i+s,j]); UU.append((float(ucoord(a[i+s])),v0+(v1-v0)*(.01+.98*j/rows)))
        for j in range(rows): c=b+2*j; T2+=[(c,c+1,c+2),(c+1,c+3,c+2)]
        b+=2*(rows+1)
    return np.array(PP),np.array(T2),np.array(NN),np.array(UU)
def band_tex(rgb,logo=None,seed=1,size=(256,64),height=.56,up=.0,white_logo=False):
    """one band: soft jersey cloth in the club's colour, a few folds running into the sides, the club's real logo file in front"""
    Wd,Hd=size[0]*4,size[1]*4; rng=np.random.default_rng(seed); x=(np.arange(Wd)+.5)/Wd; y=(np.arange(Hd)+.5)/Hd; side=np.clip((abs(x-.5)-.14)/.12,0,1)
    f=np.zeros((Hd,Wd))
    for i in range(7):
        c=rng.uniform(.12,.92); sl=rng.uniform(-.5,.5); w=rng.uniform(.018,.045); f+=rng.uniform(.4,1)*(np.exp(-((y[:,None]-(c+sl*(abs(x-.5)-.25)[None]))/w)**2)-.8*np.exp(-((y[:,None]-(c+1.6*w+sl*(abs(x-.5)-.25)[None]))/w)**2))*side[None]
    g=gaussian_filter(rng.normal(0,1,(Hd,Wd)),(2.2,5)); g/=g.std(); edge=np.interp(y,[0,.035,.07,.93,.965,1],[.72,.8,1,1,.8,.72])[:,None]; lum=(1+.13*f+.02*g)*edge
    c=lin(rgb)[None,None]*np.clip(lum,.3,1.25)[...,None]
    if logo is not None:
        m=Image.open(logo).convert('RGBA'); m=m.crop(m.getchannel('A').getbbox()); asp=m.size[0]/m.size[1]; lh=Hd*height; cm=(15.0/ (Wd/2))/(BAND_CM/Hd); lw=lh*asp/cm; mx=Wd*.21
        if lw>mx: lh*=mx/lw; lw=mx
        m=m.resize((int(lw),int(lh)),Image.LANCZOS); a=np.asarray(m,np.float32)/255; al=a[...,3:]; col=np.ones_like(a[...,:3]) if white_logo else a[...,:3]; y0=int(Hd*(.47-up)-lh/2); x0=int(Wd/2-lw/2); s=c[y0:y0+a.shape[0],x0:x0+a.shape[1]]; s[:]=s*(1-al)+col*al*np.clip(lum[y0:y0+a.shape[0],x0:x0+a.shape[1]],.8,1)[...,None]
    o=c.reshape(size[1],4,size[0],4,3).mean((1,3)); return np.dstack([o,np.ones(o.shape[:2])]).astype(np.float32)
BAND_CM=6.
if __name__=='__main__':
    from curltop import curl_top; import sys
    from dart import with_eyes; with_eyes()
    from curltop import brown; ct=brown(); Image.fromarray((ct*255+.5).astype(np.uint8)).save(F+'hair/work/t_brown.png')
    P,k=fhead('00-0033873'); L=F+'fieldart/official/KC/KC_logo_nfl.png'; R_=F+'hair/refs/headband/'; V=[('',0),('',38),('',90),('',142),('',180)]
    KIT['KC']=dict(j=(.70,.04,.07),shell=(.6,.04,.06),mask=(.8,.6,.1)); KIT['KCw']=dict(j=(.88,.88,.88),shell=(.6,.04,.06),mask=(.8,.6,.1)); b=band(P); print('vertices',len(b[0]))
    red,wh=band_tex((200,16,46),L),band_tex((238,238,238),L); Image.fromarray((np.clip(np.concatenate([red,wh])[...,:3],0,1)*255).astype(np.uint8)).resize((1024,512)).save(F+'hair/work/t_band.png')
    def ph(f,x,y,r):
        m=Image.open(R_+f).convert('RGB'); w,h_=m.size; return m.crop((int(x*w-r*w),int(y*h_-r*w),int(x*w+r*w),int(y*h_+r*w))).resize((400,400),Image.LANCZOS)
    c=curl_top(P); print('curls',len(c[0])); bl=Image.new('RGB',(400,400),(18,19,22)); real=[ph('photo_mahomes_1.jpg',.487,.19,.15),ph('photo_mahomes_2.jpg',.535,.23,.19),crop(F+'faces/work/hs/00-0033873.png',(.5,.45,.36)),bl,bl]
    S=[('REAL: Patrick Mahomes (two photos, and the 2026 headshot)',real),('BEFORE: his new head today, flat hair',row('0709','KC',False,[],P=P,size=400,views=V,**k)),(f'NEW curls, no band ({len(c[0])} vertices)',row('0709','KC',False,hh(c,ct),P=P,size=400,views=V,**k)),(f'NEW, club colour with the coloured jersey ({len(b[0])} vertices)',row('0709','KC',False,hh(b,red)+hh(c,ct),P=P,size=400,views=V,**k)),('NEW, white with the white jersey',row('0709','KCw',False,hh(b,wh)+hh(c,ct),P=P,size=400,views=V,**k))]
    np.savez_compressed(F+'hair/work/headband_meshes.npz',**{f'headband_{kk}_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for kk in('wide','narrow') for i,a in enumerate(band(P,kk))})
    np.savez_compressed(F+'hair/work/curltop_meshes.npz',**{f'curltop_off_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for i,a in enumerate(c)})
    sheet(S,'Patrick Mahomes, headband with the helmet off. The lower rows are offline renders, not in-game pictures.',F+'hair/pics/headband_mahomes_round11.png',views=V)
