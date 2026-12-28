import sys,json; sys.path.insert(0,__import__('os').environ.get('B81_WORK','.')+'/beta81-feedback-1222/hair/work')
import numpy as np, hrend as h
from PIL import Image,ImageDraw,ImageFont
F=h.F; W=F+'faces/work/'; FT=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',17)
h.View.draw.__defaults__=tuple(.56 if x==.36 else x for x in h.View.draw.__defaults__)   # LIGHT: skin as bright as its texture, like the faces helper's pictures
R=h.rig(); hi,body,lo=R['hi'],R['body'],R['lo']
CUR=json.load(open(W+'cur/shapes.json'))
KIT={'JAX':dict(j=(.02,.42,.46),shell=(.04,.04,.05),mask=(.05,.05,.06)),'SF':dict(j=(.86,.86,.86),shell=(.62,.49,.28),mask=(.5,.5,.52))}
import pose; BODY=pose.posed_body()[0]
_mo={}
def morphed(pid):
    if pid not in _mo:
        import importlib; sys.path.insert(0,W); FM=importlib.import_module('facemorph'); sh=CUR[pid]['shape'] if isinstance(pid,str) else pid
        q=FM.morphed(sh)-FM.head()['pos']; P=hi.pos.copy(); P[:len(q)]+=q; _mo[pid]=P
    return _mo[pid]
_N={}
def nrm(name,P,T):
    if name not in _N: _N[name]=h.smooth(P,T)
    return _N[name]
SKN=(.80,.60,.48)
def scene(v,pid,kit,helmet=True,face=None,neck=None,hair=(),shell='C',P=None):
    k=KIT[kit]; off=-h.B; bp=BODY+off
    for names,col in((['UNIF_jersey','UNIF_sleeve'],k['j']),(['SKIN_arm'],SKN)):
        T=body.tris(names); v.draw(bp,T,h.smooth(bp,T),col=col)
    P=morphed(pid) if P is None else P
    f=h.load(face or W+f'cur/h{pid}.png'); n=h.load(neck or W+f'cur/n{pid}.png')
    TT=hi.tris(['SKIN_face','SKIN_skull','SKIN_neck']); N=h.smooth(P,TT)
    v.draw(P,hi.tris(['SKIN_face']),N,hi.uv,f,ref=-1); v.draw(P,hi.tris(['SKIN_skull','SKIN_neck']),N,hi.uv,n,ref=-1)
    if helmet:
        T=hi.tris([f'HI_HELMET_{shell}']); v.draw(hi.pos,T,h.smooth(hi.pos,T),col=k['shell'])
        T=hi.tris(['FACEMASK20' if shell=='C' else 'FACEMASK05']); v.draw(hi.pos,T,h.smooth(hi.pos,T),col=k['mask'])
    for HP,T,HN,UV,tex,col,ref in hair: v.draw(HP,T,HN,UV,tex,col=col,ref=ref,blend=True,two=True)
def old_hair(mesh,tex):
    T=hi.tris([hi_name:='HAIR_'+mesh]); return [(hi.pos,T,h.smooth(hi.pos,T),hi.uv,R['tex'][tex],(1,1,1),.008)]
VIEWS=[('front',0),('three quarter',35),('side',90),('back three quarter',142),('back',180)]
def row(pid,kit,helmet,hair,size=380,views=VIEWS,**kw):
    out=[]
    for n,y in views:
        v=h.View(y,size=size); scene(v,pid,kit,helmet,hair=hair,**kw); out.append(v.image())
    return out
def sheet(rows,title,path,views=VIEWS):
    w,H=rows[0][1][0].size; S=Image.new('RGB',(w*len(rows[0][1]),34+len(rows)*(H+26)),(18,19,22)); d=ImageDraw.Draw(S); d.text((8,7),title,font=FT,fill=(255,255,255)); y=34
    for lab,ims in rows:
        d.text((8,y+3),lab,font=FT,fill=(255,210,90)); y+=26
        for i,m in enumerate(ims): S.paste(m,(i*w,y))
        y+=H
    S.save(path)
if __name__=='__main__':
    o=old_hair('long_flow','strands_blond')
    sheet([('LAWRENCE, helmet off',row('0358','JAX',False,o)),('LAWRENCE, helmet on',row('0358','JAX',True,o)),('KITTLE, helmet off',row('2677','SF',False,o)),('KITTLE, helmet on',row('2677','SF',True,o))],'OLD: hair on the 12/10 candidate disc. Offline render, not an in-game picture.',F+'hair/pics/old_lawrence_kittle.png')
