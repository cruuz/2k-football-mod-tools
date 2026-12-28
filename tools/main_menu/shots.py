"""The six shots behind the main menu: shots.py OUT NUMBER... writes OUT/<n>.bin, 24 textures (512x1024 DXT1) with four pictures of 512x256 each: 96 pictures, 3.2 s.
The sources are clips of this season (MENU_FILM_CLIPS = the folder with espn/clips and fieldart/clips/sec)."""
import os,sys,subprocess,struct,time; from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from mod_editor.core.nfl2k5_player_heads import dxt1_encode
from tools import nfl_txtr as tx
F=os.getenv('MENU_FILM_CLIPS','/media/user/Storage/2K5-project/beta81-feedback-1222')+'/'; E=F+'espn/clips/'; S=F+'fieldart/clips/sec/'
# file, first picture, every which picture, crop x y width. All are close shots of the television's slow repeats: with
# every second picture they run about as fast as they were played, and the pictures a repeat shows twice fall out.
SHOTS=[(E+'IFMku2Sz3bA',378.1,2,0,120,1600),(E+'6Hdk00wyWZk',623.45,2,0,60,1600),(E+'iXTg27Lenug',942.0,2,0,100,1600),
       (E+'2_ruHrqYSI4',244.85,2,0,120,1600),(E+'IFMku2Sz3bA',575.0,2,0,120,1600),(S+'PHI_w15_27',6.2,2,120,100,1600)]
N,PW,PH,PER=96,512,256,4
def pictures(i):
    p,t,s,x,y,w=SHOTS[i]; h=w*9//16
    raw=subprocess.run(['nice','-n','15','ffmpeg','-v','error','-threads','1','-ss',str(t),'-i',p+'.mp4','-vf',f'select=not(mod(n\\,{s})),crop={w}:{h}:{x}:{y},scale={PW}:{PH}:flags=lanczos,eq=saturation=.92:contrast=1.03,format=rgb24','-fps_mode','passthrough','-frames:v',str(N),'-f','rawvideo','-'],capture_output=True).stdout
    a=np.frombuffer(raw,np.uint8).reshape(-1,PH,PW,3); assert len(a)==N,len(a)
    d=np.abs(np.diff(a.astype(np.int16),axis=0)).mean((1,2,3)); assert d.min()>max(.8,.25*np.median(d)) and d.max()<3.2*np.median(d),(i,d.round(1).tolist())      # every picture new, no cut
    return a,d
def texture(name,rgb):
    h,w,_=rgb.shape; video=b''.join(dxt1_encode(rgb[y:y+w]) for y in range(0,h,w)); assert len(video)==w*h//2
    raw=(name+'\0').encode('utf-16-le'); system,at=bytearray(128),(32+len(raw)+3)&~3
    system[12:20]=b'TXTR'+struct.pack('<I',0x11); struct.pack_into('<I',system,0x14,at-0x13); system[32:32+len(raw)]=raw
    struct.pack_into('<IIIIIII',system,at,0,0,0,0x06610B29&~0x0FF0FF00|0x0C<<8|(w.bit_length()-1)<<20|(h.bit_length()-1)<<24,0,0x80000000,0x1ffff)
    return struct.pack('<4s7I',b'TXTR',128+len(video),128,len(video),0,0,0,0)+bytes(system)+video
def bundle(i):
    a,d=pictures(i); out=[]
    for t in range(N//PER):
        sheet=np.zeros((1024,PW,3),np.uint8); sheet[:]=a[t*PER:t*PER+PER].reshape(-1,PW,3)
        out.append(texture(f'menushot{i}{t:02d}',sheet))
    b=b''.join(out); c=tx.parse_chunks(b); info=tx.parse_texture(tx.decode_chunk(b,c[-1])[0],c[-1]); assert len(c)==24,(len(c)); return b,d,info
if __name__=='__main__':
    o=Path(sys.argv[1]); o.mkdir(exist_ok=True)
    for i in map(int,sys.argv[2:]):
        t=time.time(); b,d,info=bundle(i); (o/f'{i}.bin').write_bytes(b); print(i,len(b),info.name,info.format_name,info.width,info.height,'change from picture to picture: least, middle, most',*(round(float(v),1) for v in (d.min(),np.median(d),d.max())),round(time.time()-t,1),flush=True)
