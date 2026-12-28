"""long locs and do-rag under the guardian cap (helmets helper's mesh, plain grey, no team art)"""
from coils import *
import pickle
def zmesh(n,p): z=np.load(F+f'hair/work/{n}.npz'); k=n.split('_')[0]; return tuple(z[f'{k}_{p}_{i}'] for i in range(4))
c=pickle.load(open(F+'helmets/work/cap2.pkl','rb')); g=np.ones((8,8,4),np.float32)
def capitem(l,col): return [(x['pos'],x['tri'],x['nrm'],x['uv'],g,col,.25) for x in (c[l][0],)]
KIT['DAL']=dict(j=(.86,.86,.88),shell=(.55,.58,.62),mask=(.5,.5,.55)); V=[('',90),('',142),('',180),('',218)]
print('ranges',c['hi'][0]['pos'].min(0),c['hi'][0]['pos'].max(0),hi.pos[hi.tris(['HI_HELMET_C'])].reshape(-1,3).min(0),hi.pos[hi.tris(['HI_HELMET_C'])].reshape(-1,3).max(0))
P,k=fhead('00-0036358'); t=coil_tex(*DARK); r=[]
for lab,p,l in(('Long locs with the guardian cap, near version','on','hi'),('Long locs with the guardian cap, distance version','far','lo')): r.append((lab,row('0816','DAL',True,hh(zmesh('longlocs_meshes',p),t)+capitem(l,(.45,.47,.50)),P=P,size=480,views=V,**k)))
import durag; P,k=fhead('00-0039917'); r.append(('Do-rag with the guardian cap',row('0340','DAL',True,hh(zmesh('durag_meshes','on'),durag.cloth_tex())+capitem('hi',(.45,.47,.50)),P=P,size=480,views=V,**k)))
sheet(r,'Guardian cap check. Offline render, not in-game.',F+'hair/pics/guardian_cap_check.png',views=V)
