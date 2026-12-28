"""Build just the authored lanes, from retail animation and the b76 strip author."""
import math
from pathlib import Path
import struct
import sys
import zlib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"reports/b76_km"), str(ROOT/"tools")]
import author_kick_meter as a
import nfl_tset_png_import as palettes
import nfl_txtr as tx
from mod_editor.core import nfl2k5_kick_meter_2026 as km


def frame():
    # Supersample the channel against the actual marker path. Leave colour
    # in the transparent rim pixels for straight-alpha texture filtering.
    x, y = a.grid(128, 128, -64, 64, 1, 1)
    r = np.hypot(x, y)
    buf = np.zeros((*x.shape, 4))

    def layer(rgb, mask, alpha=1.):
        buf[mask, :3] = np.broadcast_to(rgb, (*x.shape, 3))[mask]
        buf[mask, 3] = alpha

    layer((7, 8, 11), r < 62.8)
    layer(a.lerp((100,105,115), (240,242,248), .5+y/120), r < 61.8)
    layer(a.lerp((7,8,12), (36,37,42), .5+y/115), r < 60.7, .94)
    # Inner disc gets tinted by the kick side's live primary colour.
    layer(a.lerp((21,22,25), (240,240,245), (r/38)**2 * (.82-y/110)), r < 40, .91)
    layer((5,7,12), (r > 37.2) & (r < 41))
    layer((110,118,131), abs(r-38) < .38)
    # Wind plate and hairlines. A single row fits the longest caption.
    plate = np.hypot(np.maximum(abs(x-2.4)-18.5,0),y+20.6)-8.5
    layer((9,10,14), plate < 0)
    layer((141,151,166), (plate < 0) & (plate > -.75))
    layer(a.lerp((3,3,5),(35,36,41),(y+28)/16), plate <= -1)
    # Compass graduations at the four cardinal points
    q = np.hypot(x+1,y-10)
    layer((205,210,220), (q>16)&(q<20)&(np.minimum(abs(x+1), abs(y-10))<.6))
    pts = [tuple(a.path_at(t)-a.C) for t in np.linspace(0, 3.46, 60)]
    d, _ = a.seg_distance(x,y,pts)
    layer((5,5,9), d<7.2)
    layer((100,109,128), (d<6.5)&(d>=5.8))
    hot, _ = a.seg_distance(x,y,[tuple(a.path_at(t)-a.C) for t in (3.46*.969,3.46)])
    layer((255,236,0),hot<8.1)
    layer((0,0,0), d<5.8, 0)
    # Widen the visual bracket only. The engine still scores the last 2%.
    for t in (.969,1.):
        p = a.path_at(t*3.46)-a.C
        n = a.normal_at(t*3.46)
        dx, dy = x-p[0], y-p[1]
        layer((255,244,62), (abs(n[0]*dy-n[1]*dx)<1.05)&(dx*dx+dy*dy<67))
    return a.finish(buf,128,128)


def band():
    x,y = a.grid(64,64,0,0,1,1)
    y = -y
    buf = np.zeros((*x.shape,4))
    track = a.lerp((15,16,19),(58,61,68), (y-50)/14)
    white = a.lerp((248,251,255),(129,148,173),(x-19)/19)
    buf[..., :3] = np.where((x<19)[...,None],track,white)
    buf[..., 3] = y>=50
    # Compass ring on h_wind and quiet horizontal strokes on e_nowind.
    cx,cy=x-19,y-19
    radius=np.hypot(cx,cy)
    ring=abs(radius-17)<.48
    ticks=(abs(np.sin(6*np.arctan2(cy,cx)))<.16)&(radius<17)&(radius>14.8)
    buf[ring]=[194,201,213,140/255]
    buf[ticks]=[225,229,239,230/255]
    dx0,dy0=abs(x-51),abs(y-12)
    still=((dx0<10)&(dy0<.8))|((dx0<6.5)&(abs(dy0-4)<.8))
    buf[still]=[210,220,233,.92]
    # Football on the rotating bone. A gutter separates this island from
    # the scrolling band, the wind compass and the calm weather strokes.
    u,v=x-51,y-36
    edge = np.hypot(abs(u)+7,v)-14.7
    leather = a.lerp((106,39,15),(244,138,60),.58-u/14-v/32)
    buf[edge<0]=[9,8,11,1]
    inside=edge<-1.1
    buf[inside,:3]=leather[inside]
    buf[(abs(u)<.7)&inside]=[69,26,12,1]
    lace=((abs(u)<.65)&(abs(v)<5))|((abs(u)<2.9)&(abs((v+1.5)%3-1.5)<.85)&(abs(v)<4.4))
    buf[lace|(inside&(abs(abs(v)-7.5)<.9))]=[255,248,217,1]
    return a.finish(buf,64,64)


def design(game):
    rows, shape = a.retail_curves(game)
    row = km._pins()["resources"][1]
    with km._outer_image()(game) as arc:
        start = arc.entries[346].virtual_offset+row["chunk_offset"]
        span = arc.read(start,row["span_size"])
    d = km._decode(span)[1]
    old = np.frombuffer(d, '<i2',12,km.METER_POSITIONS+80*6).reshape(4,3)
    a.P0 = tuple((old.mean(0)*shape["scale"]/32767+shape["offset"])[:2])
    a.SS=4
    a.load_path(rows)
    a.R_EDGE=63
    a.BAND_HALF=6.7
    vertices, strips = a.build_geometry()
    radial=np.array(a.P0)-a.C
    radial/=np.linalg.norm(radial)
    tangent=np.array([-radial[1],radial[0]])
    for j,(t,r) in enumerate(((-1,1),(1,1),(-1,-1),(1,-1))):
        x,y=np.array(a.P0)+t*tangent*7.2+r*radial*10.4
        _,_,z,_,_,c,b=vertices[80+j]
        vertices[80+j]=(x,y,z,(51+10*t)/64,(36-13*r)/64,c,b)
    for first, size, uv in [(257,19,(40,1,62,23)), (459,24,(0,0,38,38))]:
        for j in range(4):
            x,y,z,u,v,c,b=vertices[first+j]
            right=j%2
            top=j<2
            vertices[first+j]=(-1+(1 if right else -1)*size,10+(1 if top else -1)*size,z,
                               uv[2*right]/64,uv[3-2*top]/64,c,b)
    q = a.quantize(vertices,shape)
    # Preserve all three coordinate sums exactly, including quantisation.
    for j,delta in enumerate(old.sum(0)-np.sum(q[80:84],axis=0)[:3]):
        q[80][j]+=int(delta)
    body=bytearray(d)
    for k,(x,y,z,u,v,c,b) in enumerate(q):
        struct.pack_into('<3h',body,km.METER_POSITIONS+6*k,x,y,z)
        struct.pack_into('<I3h',body,km.METER_ATTRIBUTES+10*k,c,u,v,b)
    for key,(at,n,*_) in km.METER_SUBMESHES.items():
        body[at:at+n*4]=km._commands(strips[key],n)
    for im,(_,w,h,pix,pal) in zip((band(),frame()),km.METER_TEXTURES):
        palette,levels,_=palettes.quantize_levels([palettes.MipLevel(0,w,h,im.tobytes())],256)
        start=km.METER_SYSTEM
        body[start+pix:start+pix+w*h]=tx.swizzle_2d(levels[0],w,h,1)
        body[start+pal:start+pal+1024]=palettes.palette_bytes(palette)
    assert not km.changed_outside('KickMeter',d,body)
    return zlib.compress(b''.join(body[l:r] for l,r in km.CHANGED['KickMeter']),9)


if __name__=='__main__':
    (ROOT/'data/nfl2k5_field_bars.bin').write_bytes(design(ROOT/'extracted/ESPN NFL 2K5 (USA)'))
