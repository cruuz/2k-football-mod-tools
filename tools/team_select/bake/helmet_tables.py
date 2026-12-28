"""helmet_tables.py FOLDER OUT: data/nfl2k5_team_select/tables with the two helmet views from the fresh passes; every uniform view keeps its bytes."""
import json,lzma,hashlib,sys,os,numpy as np
O,out=os.path.join(sys.argv[1],''),sys.argv[2]; view='t25'; D=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../data/nfl2k5_team_select/')
doc=json.load(open(D+'tables.json')); raw=open(D+'tables.bin','rb').read(); assert hashlib.sha256(raw).hexdigest()==doc['sha256']
N=json.load(open(O+'helm_parts.json')); INSIDE=np.zeros((1024,1024),bool); INSIDE[8:100,920:1020]=True; Q=lambda x,top:np.round(np.sqrt(np.clip(x,0,top)/top)*4095).astype(np.uint16)
def fresh(s):
    f=lambda k:np.load(O+f'{view}_{s}.{k}.npy',mmap_mode='r')[0:1904:2]; uv,l,g=f('uv'),f('light').mean(-1),f('gloss').mean(-1); ids=np.round(uv[...,2]).astype(int); lut=np.zeros(max(N.values())+1,np.uint8)
    for k,w in {'HI_HELMET_C':1,'HELMET_C_accessories':1,'LOGO_helmet_C':1,'FACEMASK12':2}.items(): lut[N[k]]=w
    part=lut[ids]; m=part>0; b=m&(part==1)&INSIDE[np.clip((uv[...,1]*1024).astype(int),0,1023),np.clip((uv[...,0]*1024).astype(int),0,1023)]
    g=np.where(b,.35*g+.012,g); l=np.where(b,0,l)                              # the brown lining of the ear holes: dark padding
    return dict(seen=np.packbits(m),part=part[m],u=np.round((uv[...,0][m]+1)*21845).clip(0,65535).astype(np.uint16),v=np.round((uv[...,1][m]+1)*21845).clip(0,65535).astype(np.uint16),light=Q(l[m],4.),gloss=Q(g[m],16.))
new=bytearray(); tables={}
for name,row in doc['tables'].items():
    r={}
    if name.startswith('helmet_'):
        for k,a in fresh(name[-1]).items():
            d=np.diff(a,prepend=np.uint8(0)) if a.dtype==np.uint8 else np.diff(a.astype(np.int32),prepend=0).astype(np.uint16).view(np.uint8).reshape(-1,2).T.copy()
            z=lzma.compress(d.tobytes(),preset=6); r[k]=dict(offset=len(new),size=len(z),type=a.dtype.name,count=len(a)); new+=z
    else:
        for k,at in row.items(): z=raw[at['offset']:at['offset']+at['size']]; r[k]=dict(at,offset=len(new)); new+=z
    tables[name]=r
os.makedirs(out,exist_ok=True); open(out+'/tables.bin','wb').write(new); json.dump(dict(doc,tables=tables,sha256=hashlib.sha256(new).hexdigest(),size=len(new)),open(out+'/tables.json','w')); print(view,len(raw),'->',len(new))
