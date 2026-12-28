import sys; sys.argv=['x']; exec(open('hair_47b.py').read().split("out=[]\nfor i in(9")[0])
import glob,os
B=__import__('os').environ.get('B81_WORK','.')+'/b81-hair/wt/tools/hair_bench/baseline1/'; z=np.load(B+'dart_meshes.npz'); M=tuple(np.array(z[f'dart_off_{i}']) for i in range(4)); BN,RW=22,6; K_=2*(RW+1)
U=M[3]; print('cap v range',U[:BN*K_,1].min(),U[:BN*K_,1].max(),'next',U[BN*K_:BN*K_+14,1].min(),U[BN*K_:BN*K_+14,1].max())
j0=M[0][:BN*K_].reshape(BN,RW+1,2,3)[:,:,:,1].mean((0,2)); print('mean height per row',j0.round(1)); RIM=0 if j0[0]<j0[-1] else RW; print('rim is row',RIM)
def rim(M,lift=0.,temple=0.,seed=4):
    """the cap's front rim ends in single strand tips; lift / temple: the rim moves up toward the next row, more at the temples, unevenly"""
    P,T,N,U=[np.array(a) for a in M]; rng=np.random.default_rng(seed); P0=P.copy(); o=(lambda j:RW-j) if RIM==0 else (lambda j:j); cnt=0
    for i in range(BN):
        r=np.arange(i*K_,i*K_+K_)
        for q in(0,1):
            k=r[2*RIM+q]; a=float(np.degrees(np.arctan2(abs(P0[k,0]),P0[k,2]-3.))); f=float(np.clip((78-a)/14,0,1)); e=.90+rng.uniform(-.10,.10); cnt+=f>0
            if f>0:
                for j in range(RW+1): m=r[2*j+q]; U[m,1]=(1-f)*U[m,1]+f*e*np.interp(o(j)/RW,[0,1],[.28,1.])
                w=f*(lift+rng.uniform(-.12,.12)*(lift>0)+temple*np.exp(-((a-42)/16)**2)); w=float(np.clip(w,0,.9)); m=r[2*(1 if RIM==0 else RW-1)+q]; P[k]=P0[k]*(1-w)+P0[m]*w
    print('rim corners changed',cnt); return P,T,N,U
def tx_(p): t=np.asarray(Image.open(p).convert('RGBA'),np.float32)/255; t=t.copy(); t[...,3]=np.clip((t[...,3]-.3)*3+.55,0,1); t[...,:3]=np.clip(t[...,:3]*1.4,0,1)*.68; return t
H=F0+'hv/'; new=lambda n,s:H+f'qb_{n}_B_{s}.png'; print(new('Allen','h'),new('Herbert','n'))
G={'Josh Allen #17':('00-0034857',new('Allen','h'),new('Allen','n'),'t_deep_brown2.png'),'Justin Herbert #10':('00-0036355',new('Herbert','h'),new('Herbert','n'),'t_deep_brown2.png'),'Jaxson Dart #6':('00-0040691',F0+'out/00-0040691_h.png',F0+'out/00-0040691_n.png',B+'strands_dirty_blond.png'),'J.J. McCarthy #18':('00-0039923',F0+'out/00-0039923_h.png',F0+'out/00-0039923_n.png',B+'strands_dark_brown.png')}
VR=[('today',M),('A',rim(M,.25,.0)),('B',rim(M,.35,.45))]; S_=[]; gi=lambda x:(x if isinstance(x,Image.Image) else Image.fromarray(np.asarray(x).astype(np.uint8)[...,:3])).convert('RGB')
for nm,(g,h_,n_,t) in G.items():
    P=headw(F0+f'out/{g}.json',0.); ph=crop(F0+f'hs/{g}.png',(.5,.45,.36)); c=[ph]; f=[ph]; t=tx_(t)
    for lab,m in VR: r=[gi(x) for x in row('0358','HAIR',False,hh(m,t),P=P,size=800,views=[('',0),('',45)],face=h_,neck=n_)]; f.append(r[0]); c+=[x.crop((190,90,630,530)).resize((400,400)) for x in r]
    far=Image.new('RGB',(400,400),(84,88,96)); [far.paste(gi(x).resize((66,66),Image.BOX).resize((198,198),0),(i%2*200,i//2*200)) for i,x in enumerate(f)]; S_.append((nm+': headshot; today front, turned; A front, turned; B front, turned; coin toss distance: headshot, today / A, B',c+[far]))
sheet(S_,'Front edge of the swept shape. Offline renders, not in-game pictures.',F+'hair/pics/front_edge2.png',views=[('',i) for i in range(8)])
np.savez_compressed('rim_test2.npz',**{f'{v}_{i}':a for v,(l,m) in zip(('today','A','B'),VR) for i,a in enumerate(m)})
