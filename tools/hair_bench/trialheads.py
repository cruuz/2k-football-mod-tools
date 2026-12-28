"""Mahomes and Dart with the hairline values taken back: the check against the band, and pictures with and without it"""
from longhair import *; import facemorph as FM, warnings, os, sys; warnings.filterwarnings('ignore')
D=F+'faces/work/'; B=__import__('os').environ.get('B81_WORK','.')+'/b81-hair/wt/tools/hair_bench/baseline1/'
HL=('GL_HAIRLINE_HIGH','GL_HAIRLINE_LOW','GL_FACE_FLATTOP')
def headw(path,share=1.):
    """his head with the positive hairline values at this share of today's; negative ones stay"""
    w={k:(v*share if k in HL and v>0 else v) for k,v in json.load(open(path))['weights'].items()}
    P=hi.pos.copy(); P[:len(FM.head()['pos'])]+=FM.morphed(w)-FM.head()['pos']; return P
def mesh(f,k): z=np.load(B+f); return tuple(z[f'{k}_{i}'] for i in range(4))
def tx(n): return (np.asarray(Image.open(B+n).convert('RGBA'),np.float32)/255)
bc=np.array([(a,b,1-a-b) for a in np.linspace(0,1,4) for b in np.linspace(0,1,4) if a+b<=1.001])
if __name__=='__main__':
    band=mesh('headband_meshes.npz','headband_wide'); S=np.einsum('kj,tjc->tkc',bc,band[0][band[1].astype(int)]).reshape(-1,3)
    KIT['KC']=dict(j=(.70,.04,.07),shell=(.6,.04,.06),mask=(.8,.6,.1)); KIT['NYG']=dict(j=(.02,.08,.40),shell=(.02,.08,.4),mask=(.6,.6,.6)); V=[('',0),('',45),('',90)]; rows_=[]
    for g,nm,club,hd,hr,t,bt in(('00-0033873','Mahomes','KC','0709',mesh('curltop_meshes.npz','curltop_off'),'coils_brown.png','band_KC.png'),('00-0040691','Dart','NYG','0344',mesh('dart_meshes.npz',sorted({k[:-2] for k in np.load(B+'dart_meshes.npz').files if 'off' in k})[0]),'strands_dirty_blond.png','band_NYGb.png')):
        k=dict(face=D+f'out/{g}_h.png',neck=D+f'out/{g}_n.png')
        for lab,p in(('today',1.),('quarter',.25),('zero',0.)):
            P=headw(D+f'out/{g}.json',p); s=World(P).sd(S,(0,))[0]; print(nm,lab,'under skin',round(float((s<0).mean()),3),'deepest',round(float(s.min()),2),'middle',round(float(np.median(s)),2),flush=True); H=hh(hr,tx(t))
            if lab!='quarter': a=row(hd,club,False,H,P=P,size=400,views=V,**k); b=row(hd,club,False,H+hh(band,tx(bt)),P=P,size=400,views=V,**k); rows_.append((f'{nm}, hairline {lab}: left without band, right with band',list(a)+list(b)))
    sheet(rows_,'Hairline values taken back for band wearers. Offline renders, not in-game pictures.',F+'hair/pics/band_trial_heads.png',views=V+V)
