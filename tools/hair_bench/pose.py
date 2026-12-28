"""One standing pose taken from the game (uniform work's bind -> posed point pairs), as a body for the hair bench."""
import numpy as np, hrend as h
from scipy.spatial import cKDTree
def posed_body():
    z=np.load(__import__('os').environ.get('B81_WORK','.')+'/b81-uniform-exact/work/posed_pairs.npz'); b=np.concatenate([z['tb'],z['sb']]);p=np.concatenate([z['tp'],z['sp']]); t=cKDTree(b); P=h.rig()['body'].pos
    d,i=t.query(P,k=6); w=1/(d+.05)**2; w/=w.sum(1,keepdims=True); D=((p-b)[i]*w[...,None]).sum(1)
    # undo the torso's own rigid motion: collar and upper chest stay where the head expects them
    m=(abs(z['tb'][:,0])<9)&(z['tb'][:,1]>50); X,Y=z['tb'][m],z['tp'][m]; cx,cy=X.mean(0),Y.mean(0); U,S,V=np.linalg.svd((Y-cy).T@(X-cx)); s=np.sign(np.linalg.det(V.T@U.T)); Rm=V.T@np.diag([1,1,s])@U.T
    Q=(P+D-cy)@Rm.T+cx; res=np.linalg.norm((Y-cy)@Rm.T+cx-X,axis=1); return Q,d[:,0],res
if __name__=='__main__':
    Q,d,res=posed_body(); P=h.rig()['body'].pos; j=np.unique(h.rig()['body'].tris(['UNIF_jersey','UNIF_sleeve'])); print('jersey verts',len(j),'nearest pair p95 %.2f'%np.percentile(d[j],95),'collar residual p95 %.2f'%np.percentile(res,95)); print('bind shoulder top',P[j][:,1].max(),'posed',Q[j][:,1].max())
