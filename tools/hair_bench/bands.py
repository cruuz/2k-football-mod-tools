"""the headband textures: bands.py NAMES.json OUT_DIR TMP_DIR. Club logo files: fieldart/official. The values are saved as they are: no gamma"""
import sys,json
from headband import band_tex,F
from PIL import Image
import numpy as np
CLUB={'KC':(200,16,46),'BUF':(0,51,141),'CHI':(11,22,42),'DEN':(251,79,20),'LAC':(16,30,52),'NE':(0,34,68),'SEA':(0,34,68),'TEN':(12,35,64)}
LIGHT={'DET':(176,183,188)}                 # the Lions' light band is silver
BIG=('KC','NYG','DET','CAR')                # shown close most often: 256 x 64, the others 128 x 32
FILES={'CHI':'bears_c_logo','PHI':'PHI_logo_primary'}
def logo(c,tmp):
    """the club's real file; the Jets' and Browns' bands carry only the word, taken out of the real file"""
    import os
    from scipy.ndimage import label
    c={'LAR':'LA'}.get(c,c)                 # the game's letters for the Rams are LAR, the files say LA
    D=F+f'fieldart/official/{c}/'
    if c=='NYJ':
        a=np.asarray(Image.open(D+'NYJ_logo_nfl.png').convert('RGBA')).copy(); w=(a[...,:3].min(2)>150)&(a[...,3]>128); l,n=label(w); xs=[np.ptp(np.where(l==i)[1]) for i in range(1,n+1)]
        ring=1+int(np.argmax(xs)); a[...,3]=np.where(w&(l!=ring),255,0); a[...,:3]=255
    elif c=='CLE':
        a=np.asarray(Image.open(D+'Cleveland_Browns_wordmark.png').convert('RGBA')).copy(); r=np.where((a[...,3]>128).any(1))[0]; mid=(r[0]+r[-1])//2; gap=[y for y in range(mid-40 if mid>40 else 0,mid+40) if not (a[y,:,3]>128).any()]; a=a[(gap[len(gap)//2] if gap else mid):]; a[...,:3]=(49,29,0)
    else:
        f=D+FILES.get(c,c+'_logo_nfl')+'.png'; return f if os.path.exists(f) else None
    f=f'{tmp}/hair_logo_{c}.png'; Image.fromarray(a).save(f); return f
if __name__=='__main__':
    for n in json.load(open(sys.argv[1])):
        k=n[5:]
        if k in('black','white'): t=band_tex((22,22,24) if k=='black' else (238,238,238),None,seed=4,size=(128,32))
        else:
            kind=k[-1] if k[-1] in 'wb' else ''; c=k[:-1] if kind else k; L=logo(c,sys.argv[3]); z=(256,64) if c in BIG else (128,32)
            if L is None: print('no logo file:',c); continue
            t=band_tex({'':CLUB.get(c),'w':LIGHT.get(c,(238,238,238)),'b':(22,22,24)}[kind],L,seed=3 if kind=='b' else 1,height=.66 if kind=='b' else .56,size=z)
        Image.fromarray((np.clip(t[...,:3],0,1)*255+.5).astype(np.uint8)).save(f'{sys.argv[2]}/{n}.png')
