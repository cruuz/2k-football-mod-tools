"""tables.py OUT: the passes as one small file. Per view a list of sample points (two per point across, one down, of the old render):
row and column, part, u, v, light, gloss. The numbers lie as extra lists over the body."""
import numpy as np,json,os,sys,lzma,hashlib
O=os.path.expanduser('~/b81-render/mm/bake/out/'); out=sys.argv[1]; raw=bytearray(); doc={}
BOX={'helm':(0,0,1024,952),'body_P':(215,170,750,1050),'body_Q':(960-750,170,960-215,1050)}      # P is seen from +16 degrees (home), Q from -16
def pack(name,arrays):
    row={}
    for k,a in arrays.items():
        d=a if a.dtype==np.uint8 else np.diff(a.astype(np.int32),prepend=0).astype(np.uint16).view(np.uint8).reshape(-1,2).T.copy()
        if a.dtype==np.uint8: d=np.diff(a,prepend=np.uint8(0))
        z=lzma.compress(d.tobytes(),preset=6); row[k]=dict(offset=len(raw),size=len(z),type=a.dtype.name,count=len(a)); raw.extend(z)
    doc[name]=row; print(name,{k:(r['count'],r['size']) for k,r in row.items()},flush=True)
Q=lambda x,top:np.round(np.sqrt(np.clip(x,0,top)/top)*4095).astype(np.uint16)
def load(n,box):
    x0,y0,x1,y1=box; s=(slice(2*y0,2*y1,2),slice(2*x0,2*x1)); f=lambda k:np.load(O+n+'.'+k+'.npy',mmap_mode='r')[s]
    return f('uv'),f('light').mean(-1),f('gloss').mean(-1)
def lists(n,box,want):
    uv,l,g=load(n,box); N={v:k for k,v in json.load(open(O+n[:4]+'_parts.json')).items()}; ids=np.round(uv[...,2]).astype(int); lut=np.zeros(max(N)+1,np.uint8)
    for i,k in N.items(): lut[i]=want.get(k,0)
    part=lut[ids]; m=part>0; c=np.flatnonzero(m).astype(np.int64); seen=np.packbits(m)
    return dict(seen=seen,part=part[m],u=np.round((uv[...,0][m]+1)*21845).clip(0,65535).astype(np.uint16),v=np.round((uv[...,1][m]+1)*21845).clip(0,65535).astype(np.uint16),light=Q(l[m],4.),gloss=Q(g[m],16.))
HP={'HI_HELMET_C':1,'HELMET_C_accessories':1,'LOGO_helmet_C':1,'FACEMASK12':2}; BP={'UNIF_jersey':1,'UNIF_sleeve':2,'UNIF_pants':3}
for s in 'HA': pack('helmet_'+s,lists('helm_'+s,BOX['helm'],HP))
for s,q in (('H','P'),('A','Q')):
    b=BOX['body_'+q]; pack('body_'+s,lists(f'body_{q}_none',b,BP))
    for a in range(5):
        for k in 'ML':
            arm=[None,'NUMBER_shoulder_B','NUMBER_shoulder_A','NUMBER_sleeve_B','NUMBER_sleeve_A'][a]     # the kit's own word for where the arm number sits
            i=0 if a==0 else {'NUMBER_shoulder_A':1,'NUMBER_shoulder_B':2,'NUMBER_sleeve_A':3,'NUMBER_sleeve_B':4}[arm]
            # 1 and 2: first and second digit on the chest, 3 and 4 on the arms; a single digit is always the second
            w={'NUMBER_M':2} if k=='M' else {'NUMBER_L':1,'NUMBER_R':2}
            if a: w.update({arm+'_M':4} if k=='M' else {arm+'_L':3,arm+'_R':4})
            pack(f'number_{s}_{a}_{1 if k=="M" else 2}',lists(f'body_{q}_{i}{k}',b,w))
open(out+'.bin','wb').write(raw); json.dump(dict(schema='nfl2k5-team-select-tables/1',boxes=dict(helmet=BOX['helm'],body_H=BOX['body_P'],body_A=BOX['body_Q']),tables=doc,sha256=hashlib.sha256(raw).hexdigest(),size=len(raw)),open(out+'.json','w')); print(len(raw))
