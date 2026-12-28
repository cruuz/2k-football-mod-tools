"""locs that end at the shoulder: the long locs with the same roots and paths, only shorter (same texture); helmet on; distance"""
from longlocs import *
import os
from PIL import Image
def shoulder_locs(P): return long_locs(P,L=(24,31.5),n=(50,54),width=2.9,segs=7)   # round 2: a little longer, more locs beside the face
def shoulder_on(P): return rim_locs(P,n=40,seed=8,length=(9,14.5),width=2.6,az=88,segs=4,clear=(.4,1.3),wave=.35,cols=(0,1),ncol=4,spread=.12)
def shoulder_far(P): return rim_locs(P,n=14,seed=5,length=(11,14),width=5.4,az=74,segs=2,flat=0,clear=(.7,.7),cols=(0,),ncol=2,spread=.12)
if __name__=='__main__':
    t=np.asarray(__import__('PIL.Image',fromlist=['Image']).open(__import__('os').environ.get('B81_WORK','.')+'/b81-hair/wt/tools/hair_bench/baseline1/coils_dark.png').convert('RGBA'),np.float32)/255.; t[...,:3]=np.clip(t[...,:3]*1.4,0,1)*.68
    KIT['DAL']=dict(j=(.35,.37,.40),shell=(.55,.58,.62),mask=(.5,.5,.55)); g=F+'faces/work/hs/'; V=[('',0),('',38),('',90),('',180)]; S=[]
    R={(p['last'],p.get('nteam')):p for p in json.load(open(F+'faces/work/roster_joined.json'))}; P,_=fhead('00-0036358'); off,on,far=shoulder_locs(P),shoulder_on(P),shoulder_far(P); print([len(m[0]) for m in(off,on,far)],off[0].min(0),on[0].min(0),far[0].min(0))
    z=np.load('longlocs_meshes.npz'); long=tuple(z[f'longlocs_off_{i}'] for i in range(4))
    for who in(('Stingley','HOU'),('Kiner','NE'),('Settle','WAS'),('Bullock','HOU')):
        i=R[who]['gsis']; j=i if os.path.exists(F+f'faces/work/out/{i}.json') else '00-0036358'; Q,k=fhead(j); ph=crop(g+i+'.png',(.5,.45,.36))
        S+=[(f'{who[0]}: photo, shoulder length ({len(off[0])} points, today {len(long[0])})',[ph]+row('0816','DAL',False,hh(off,t),P=Q,size=400,views=V,**k))]
    tl=coil_tex(*DARK,tip=(178,106,58)).astype(np.float32); Image.fromarray((np.clip(tl,0,1)*255).astype(np.uint8)).save('t_coils_light_tips.png'); tl[...,:3]=np.clip(tl[...,:3]*1.4,0,1)*.68
    for who in(('Jeanty','LV'),('Judkins','CLE')):
        i=R[who]['gsis']; j=i if os.path.exists(F+f'faces/work/out/{i}.json') else '00-0036358'; Q,k=fhead(j); p2=crop(g+i+'.png',(.5,.45,.36)); S+=[(f'{who[0]}: photo, shoulder length with light ends',[p2]+row('0816','DAL',False,hh(off,tl),P=Q,size=400,views=V,**k))]
    S+=[(f'helmet on ({len(on[0])} points)',[ph]+row('0816','DAL',True,hh(on,t),P=Q,size=400,views=V,**k)),(f'distance ({len(far[0])} points)',[ph]+row('0816','DAL',True,hh(far,t),P=Q,size=400,views=V,**k))]
    np.savez_compressed('shoulderlocs_meshes.npz',**{f'shoulderlocs_{p}_{i}':np.asarray(a,np.float32 if np.asarray(a).dtype.kind=='f' else np.int32) for p,m in(('off',off),('on',on),('far',far)) for i,a in enumerate(m)})
    sheet(S,'Shoulder-length locs, round 2. Offline renders, not in-game pictures.',F+'hair/pics/shoulderlocs_round2.png',views=[('',0)]+V)
