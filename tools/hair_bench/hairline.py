"""where the painted hair starts on the faces helper's heads: elevation seen from the skull centre, per azimuth"""
from coils import *
import glob
TF=hi.tris(['SKIN_face']); TS=hi.tris(['SKIN_skull','SKIN_neck'])
def line(P,face,neck):
    f=h.load(face); n=h.load(neck); out=[]
    for az in(0,20,40,55,70,85):
        el=np.arange(5,62,1.5); D=dirs_from(np.full(len(el),float(az)),el); lum=[]
        for d in D:
            best=(0,None)
            for T,tx in((TF,f),(TS,n)):
                a,b,c=P[T[:,0]],P[T[:,1]],P[T[:,2]]; e1,e2=b-a,c-a; pv=np.cross(d,e2); det=(e1*pv).sum(1); inv=np.where(abs(det)>1e-9,1/np.where(det==0,1,det),0); tv=C0-a; u=(tv*pv).sum(1)*inv; qv=np.cross(tv,e1); v=(d*qv).sum(1)*inv; t=(e2*qv).sum(1)*inv; m=(u>=0)&(v>=0)&(u+v<=1)&(t>best[0]); 
                if m.any(): i=np.where(m)[0][np.argmax(t[m])]; uv=(1-u[i]-v[i])*hi.uv[T[i,0]]+u[i]*hi.uv[T[i,1]]+v[i]*hi.uv[T[i,2]]; H,W_=tx.shape[:2]; best=(t[i],tx[min(H-1,int(uv[1]%1*H)),min(W_-1,int(uv[0]%1*W_)),:3].mean())
            lum.append(best[1] if best[1] is not None else np.nan)
        lum=np.array(lum); skin=np.nanmedian(lum[(el>8)&(el<20)]) if az<60 else np.nanmax(lum); hair=np.nanmin(lum[el>35]); k=np.where((lum<(skin+hair)/2)&(el>(18 if az<50 else 6)))[0]; out.append(el[k[0]] if len(k) else np.nan)
    return out
if __name__=='__main__':
    A=[]
    for p in sorted(glob.glob(W+'out/*.json'))[:40]:
        g=os.path.basename(p)[:-5]
        if not os.path.exists(W+f'out/{g}_h.png'): continue
        j=json.load(open(p))
        if max(j['hair_rgb']['average'])>45: continue
        P,k=fhead(g); l=line(P,k['face'],k['neck']); A.append(l); print(g,l)
    A=np.array(A); print('median',np.nanmedian(A,0),'p25',np.nanpercentile(A,25,0),'p75',np.nanpercentile(A,75,0))
    print('Flowers',line(*(lambda q:(q[0],q[1]['face'],q[1]['neck']))(fhead('00-0039064'))))
