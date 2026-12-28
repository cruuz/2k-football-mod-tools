#!/usr/bin/env python3
"""Draws the shipped pictures of the room before a game (loading.iff, first scene) in the look of SportsCenter's new studio: dark
steel, black glass, thin cool rims, red accents, the show's own name on the desk. Author's tool, not part of a build.

Nothing here reads the game. OWN names the part of a picture that is drawn; the rest of its file is empty and the build fills it from
the user's own disc (nfl2k5_loading_show.DISC): the rail's grille, the desk round its screen, the text of the paper.

Pictures at their old sizes; x and y below count picture points. wall.png becomes the whole 256 x 256 wall: 0-183 the screen
(art.py), 184-254 the frame, drawn for the brighter light of its material."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(Path(__file__).parent)]
import art
from mod_editor.core import nfl2k5_loading_show as show
OUT, LOGO = art.OUT, art.OUT / "lettering.png"
COOL=np.array((206,220,232.)); RED=np.array((214,20,28.)); PAPER=216; Z=4
def grid(w,h): y,x=np.mgrid[0:h*Z,0:w*Z]; return (x+.5)/Z,(y+.5)/Z
def gray(g): return np.stack([g*.95,g*.985,g*1.07],-1)
def down(a,w,h): return np.asarray(Image.fromarray(a.clip(0,255).astype(np.uint8)).resize((w,h),Image.LANCZOS),float)
def line(a,d,c,half=.6,glow=0,k=.3):                     # d: distance to the line in picture points
    m=np.clip(half+.5-abs(d),0,1)[...,None]; g=(np.exp(-(d/glow)**2)*k)[...,None] if glow else 0
    a+=c*g; a[:]=a*(1-m)+c*m
def shelf(a,x,y,x0,x1,y0,n,step,lit,seed):               # a case of n shelves, lit red from inside; light low at the back
    r=np.random.default_rng(seed)
    for i in range(n):
        t=y0+i*step; m=(x>=x0)&(x<x1)&(y>=t)&(y<t+step); u=(x-x0)/(x1-x0); v=(y-t)/step; on=(.62+.38*r.random()) if r.random()<lit else .10
        g=on*np.sin(np.pi*np.clip(u,0,1))**.7*(.16+.84*np.clip(v/.84,0,1)**1.4)*(.80+.20*np.cos(2*np.pi*(u*3-.5))); hot=np.clip(g-.62,0,1)*1.5
        f=np.stack([26+208*g,24+16*g+110*hot,27+12*g+62*hot],-1); a[m]=f[m]
        b=m&(v>.86); e=np.where(v<.93,118*(.45+.55*np.sin(np.pi*np.clip(u,0,1)))*(.5+.5*on),44); a[b]=gray(e)[b]
def steel(x,y,x0,x1,base,edge):                          # a post: rounded, a cool edge on one side
    u=(x-x0)/(x1-x0); return gray(base*(.72+.5*np.sin(np.pi*np.clip(u,0,1)))+edge*np.exp(-((u-.16)/.07)**2))
def back():
    x,y=grid(128,128); a=gray(30+10*(1-y/128)); W=[(0,9,'p'),(9,41,'s'),(41,52,'p'),(52,83,'g'),(83,94,'p'),(94,124,'s'),(124,128,'p')]
    for i,(p,q,k) in enumerate(W):
        m=(x>=p)&(x<q)
        if k=='p': a[m]=steel(x,y,p,q,58,70)[m]
        elif k=='s': shelf(a,x,y,p,q,5,5,17.6,.85,3+i)
        else:                                            # dark glass with a slanted light in it
            s=x+.45*y; g=30+15*np.exp(-((s-82)/9)**2)+9*np.exp(-((s-100)/4)**2); a[m]=gray(g)[m]
    m=y>93; a[m]=gray(56+12*np.sin((y-93)/35*np.pi))[m]
    for q in (32,64,96): a[m&(abs(x-q)<.8)]=gray(np.full(a.shape[:2],22.))[m&(abs(x-q)<.8)]
    line(a,y-94.5,COOL,.7,3.2,.32); line(a,y-124,RED*.8,.9); a[y<4]=gray(np.full(a.shape[:2],34.))[y<4]
    return down(a,128,128)
def left():                                              # drawn upright, 64 wide and 128 high; the wall takes it lying on its side
    x,y=grid(64,128); a=gray(30+8*(1-y/128))
    shelf(a,x,y,31,54,5,5,17.6,.9,21)
    m=((x>=24)&(x<31)); a[m]=steel(x,y,24,31,56,70)[m]
    m=x<24; s=x+.45*y; a[m]=gray(30+16*np.exp(-((s-34)/8)**2)+9*np.exp(-((s-50)/4)**2))[m]
    m=y>93; a[m]=gray(56+12*np.sin((y-93)/35*np.pi))[m]; a[m&(abs(x-29)<.6)]=22
    line(a,y-94.5,COOL,.7,3.2,.32); line(a,y-124,RED*.8,.9)
    m=x>=54; a[m]=steel(x,y,54,64,54,60)[m]; line(a,(x-60.2)+1e3*(y<5)+1e3*(y>122),COOL,.55,2.,.25)
    u=down(a,64,128); return np.transpose(u[::-1],(1,0,2))
def rail():
    x,y=grid(128,128); a=gray(66+16*np.exp(-((y-74)/4)**2))
    e=np.minimum(x,128-x); y=np.maximum(y,0); m=(y>=83)&(y<120)&(e>3.2); a[m]=gray(88+46*(np.maximum(y-83,0)/37)**1.6-10*np.exp(-((e-3)/3)**2))[m]
    m=((y>=81)&(e<=3.2))|(y>=120)|((y>=80.5)&(y<83)); a[m]=gray(np.full(a.shape[:2],20.))[m]
    line(a,(y-118.2)+1e3*(e<5),COOL,.8,3.,.35); n=down(a,128,128); n[64:68]=RED; return n
def frame():                                             # the wall's frame; the screen itself comes from the wall's own picture
    x,y=grid(256,256); dx=np.maximum(23-x,x-238); dy=np.maximum(16-y,y-217); d=np.maximum(dx,dy)
    side=(dx>dy); g=70+18*np.exp(-((d-7)/3)**2)+np.where(side,np.where(x<128,8,-8),np.where(y<128,12,-10)); a=gray(g)
    a[d<2.2]=12; line(a,d-3.6,COOL,.75,2.6,.35); line(a,d-10.6,np.array((24,25,28.)),.7)
    m=y>=229; a[m]=gray(62+14*np.sin((y-229)/27*np.pi))[m]
    line(a,(y-229.4),np.array((18,19,22.)),.8); line(a,y-232.4,RED,.9,2.4,.22)
    for q in (89,172): a[(y>=234)&(abs(x-q)<1.1)]=18
    a[y>253]=gray(np.full(a.shape[:2],110.))[y>253]
    for q in (0,256): a[(abs(x-q)<1.2)]=gray(np.full(a.shape[:2],30.))[abs(x-q)<1.2]
    a[y<5.5]=gray(np.full(a.shape[:2],54.))[y<5.5]
    return down(a,256,256)
EDGE=[(-65.5,45.9),(-65.5,55.5),(-64.2,65),(-59.7,79.8),(-52.9,93.3),(-44.6,105.2),(-39.5,110.4),(-34.3,115.3),(-29.3,119.2),(-23.7,122.4),(-17.9,125.4),(-11.9,128.1),(12.2,137.1),(41,141.9),(70.2,141.2),(99,138.8),(126.4,129.7),(153.5,118.8),(178.1,103.1),(196.2,85.1),(211.8,64.6),(220.3,37.2),(219.9,6.8)]
def top_uv(x,z): return (x+70)/296.,(z+32)/178.          # the desk's top once over its picture
def desk_top():                                          # black glass, one soft light across it, a thin rim along the front edge
    x,y=grid(128,128); u,v=x/128,y/128; s=u+.35*v; a=gray(38+10*v+26*np.exp(-((s-.62)/.09)**2)+13*np.exp(-((s-.95)/.05)**2)); q=30*np.exp(-((s-.80)/.06)**2); a[...,0]+=q
    im=Image.new('L',(128*Z,128*Z),0); ImageDraw.Draw(im).line([tuple(c*128*Z for c in top_uv(X*.985+1,W*.985+.6)) for X,W in EDGE],fill=255,width=round(.9*Z),joint='curve')
    m=np.asarray(im,float)/255; g=np.asarray(im.filter(ImageFilter.GaussianBlur(1.6*Z)),float)/255; a+=COOL*(g*.10)[...,None]; m=m[...,None]*.62; return down(a*(1-m)+COOL*m,128,128)
def screen(w, h):
    x,y=grid(w,h); u,v=x/w,y/h; asp=w/h; a=gray(34+26*(1-v)+14*np.exp(-((u-.5)**2)/.07))
    s=u*asp+.45*v; t=(1-u)*asp+.45*(1-v)
    a[s<.36]=RED*.86; m=(s>.385)&(s<.41); a[m]=COOL; m=t<.30; a[m]=(150,154,162); m=(t>.325)&(t<.345); a[m]=RED
    return a
def lay(a,pic,cx,cy,w):                                  # pic centred at (cx,cy) in picture points, w wide
    p=pic.crop(pic.getchannel('A').getbbox()); p=p.resize((round(w*Z),round(w*Z*p.height/p.width)),Image.LANCZOS); i=Image.fromarray(a.clip(0,255).astype(np.uint8)).convert('RGBA'); i.alpha_composite(p,(round(cx*Z-p.width/2),round(cy*Z-p.height/2))); return np.asarray(i.convert('RGB'),float)


def pictures():
    """{index: 0..255 RGB array}; 0 = the frame only (the screen is the wall's own)"""
    n={}
    n[0]=frame(); n[1]=back(); n[2]=left(); n[4]=rail()
    l=Image.open(LOGO).convert('RGBA'); espn,cd=l.crop((0,0,122,64)),l.crop((126,0,512,64))
    d=np.zeros((128,256,3)); s=screen(118,60); s=lay(s,espn,59,17,34); s=lay(s,cd,59,38,80); d[48:108,87:205]=down(s,118,60); n[6]=d
    n[7]=desk_top()
    a=np.full((128*Z,128*Z,3),PAPER,float); q=cd.crop(cd.getchannel('A').getbbox()); e=np.asarray(q).copy(); w=e[...,:3].min(-1)>150; w&=~((np.arange(e.shape[1])[None]>70)&(np.arange(e.shape[1])[None]<108)); e[w,:3]=30
    n[8]=down(lay(a,Image.fromarray(e),64,2.4+30*q.height/q.width,60),128,128); n[9]=floor()
    return n


def floor():                                             # tiles of 128 points and a quarter of the red ring
    x,y=grid(256,256); a=gray(np.full(x.shape,104.)); s=np.minimum(np.minimum(abs(x-128.5),abs(y-128.5)),np.minimum(np.minimum(x,256-x),np.minimum(y,256-y))); a[s<.5]=gray(np.full(x.shape,58.))[s<.5]
    line(a,np.hypot(x-255.2,y-191.3)-179.2,RED,1.9); return down(a,256,256)
OWN={"room_rail":((64,128,0,128),95),"room_desk":((48,108,87,205),95),"room_paper":((2,12,33,94),48)}   # {file: (rows and columns drawn, colours)}


def few(a,n,seed=1):
    from scipy.cluster.vq import kmeans2,vq
    q=a.round().clip(0,255); f=q.reshape(-1,3); u=np.unique(f,axis=0)
    c=u if len(u)<=n else np.unique(kmeans2(f,n,iter=25,minit='++',seed=seed)[0].round(),axis=0)
    out=np.zeros(q.shape[:2],int); e=np.zeros((q.shape[0]+1,q.shape[1]+2,3))
    if len(u)<=n: return vq(f,c)[0].reshape(q.shape[:2]),c
    for y in range(q.shape[0]):
        for x in range(q.shape[1]):
            v=q[y,x]+e[y,x+1]; k=((c-v)**2).sum(1).argmin(); out[y,x]=k; r=np.clip(v-c[k],-5,5); e[y,x+2]+=r*.44; e[y+1,x]+=r*.19; e[y+1,x+1]+=r*.31; e[y+1,x+2]+=r*.06
    return out,c
def save(i,c,name,**more): im=Image.fromarray(i.astype(np.uint8),'P'); im.putpalette(c.round().clip(0,255).astype(np.uint8).tobytes()); im.save(OUT/f'{name}.png',optimize=True,**more); print(name,im.size,len(c),(OUT/f'{name}.png').stat().st_size)


if __name__ == "__main__":
    n = pictures()
    for name, k in show.ROOM.items():
        if name in OWN:
            (top, end, left, right), most = OWN[name]
            i, c = few(n[k][top:end, left:right], most)
            whole = np.zeros(n[k].shape[:2], int)
            whole[top:end, left:right] = 1 + i
            save(whole, np.vstack([[0, 0, 0], c]), name, transparency=0)
        else:
            save(*few(n[k], 256), name)
    art.wall()
    w = Image.open(OUT / "wall.png")
    colours = np.array(w.getpalette()[:184 * 3]).reshape(-1, 3)
    i, c = few(n[0] * .75, 71)
    i = 184 + i
    i[16:217, 23:238] = np.asarray(w)
    save(i, np.vstack([colours, c]), "wall")
