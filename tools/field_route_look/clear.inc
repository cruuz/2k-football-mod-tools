// Cache projected obstacles once per eleven-slot pass. Keep actual
// apex coordinates separately from the visual centres of the chevrons.
static PLAN void obstacle(V p,float x,float z){
 if(frame.nt>=45)return;
 Box *b=&frame.box[frame.nt++];
 b->p=p;b->x=x;b->z=z;
}
static PLAN int crowded(V p){
 for(int i=0;i<frame.napex;i++)
  if(len(sub(frame.apex[i],p))<1.201f*YD)return 1;
 return 0;
}
static PLAN void place(Row *cam,Segment *t,int n){
 float w;
 int run=t->type>=LANE;
 if(!frame.nt)for(int i=0;i<29;i++){
  V q;
  int kind=actor(cam,i,&q,&w);
  if(!kind)continue;
  // Include the feet and space for the field star on a carry.
  obstacle(q,(run?52000:38500)/w,(run?106000:80000)/w);
  if(kind==2){
   q.z-=92000/w+19;
   obstacle(q,18,18);
  }
 }
 V p=t->b,best=p,center={0};
 float score=1e10f;
 V dir=sub(p,t->a);
 // Half a head in the picture, from a yard at this depth.
 V side=project(cam,add(p,(V){YD,0}),Y,&w);
 float half=8+.28f*len(sub(side,project(cam,p,Y,&w)));
 int curl=dir.z*SIGN<0;
 int deep=(p.z-BALL.z)*SIGN>=14*YD;
 for(int x=-3;x<=5;x++)for(int z=-3;z<=3;z++){
  int r=x*x+z*z;
  V q;
  if(run){
   // A recorded finish keeps its depth and only steps aside.
   if(x<0 || z<0 || (z && t->type==RECORDED))continue;
   q=add(p,(V){x*(t->a.x<BALL.x?-1:1)*.75f*YD,z*SIGN*(2*YD/3)});
  }else{
   if(r>9 || (curl && (z*SIGN>0 || x)))continue;
   if(deep && z)continue;
   q=add(p,(V){x*45.72f,z*45.72f});
  }
  if(!curl && dot(sub(q,t->a),dir)<=0)continue;
  V c=project(cam,q,Y,&w);
  // Reject foreshortened featured finishes on short slants. Compare
  // the projected chord to a lateral yard at the release point.
  if(HERO && !run && n<=2){
   V a=t[1-n].a;
   V from=project(cam,a,Y,&w);
   if(len(sub(c,from))<2.25f*len(sub(project(cam,add(a,(V){YD,0}),Y,&w),from)))continue;
  }
  // The head lies behind its point, along the leg as seen.
  V back=sub(project(cam,t->a,Y,&w),c);
  c=add(c,scale(back,half/max(len(back),half)));
  float cost=run && frame.nt?x*x*110+(3-z)*180:r*10;
  if(!curl && dir.x && absf(q.x-BALL.x)<2.4f*YD)cost+=950;
  if(run && absf(t->a.x-BALL.x)<4*YD && frame.nt)cost+=(3-z)*1600;
  for(int i=0;i<frame.nt;i++){
   Box *b=&frame.box[i];
   V d=sub(c,b->p);
   float dx=b->x+half-absf(d.x);
   float dz=b->z+half-absf(d.z);
   float overlap=max(0,min(dx,dz));
   // The buttons are drawn over the art, whatever they cover is lost.
   cost+=overlap*overlap*(b->x==18?20:2);
  }
  if(cost<score){score=cost;best=q;center=c;}
 }
 typeof(frame.prev[0]) *prev=&frame.prev[SLOT];
 if(p.x==prev->at.x && p.z==prev->at.z && (!run || (prev->last.x-t->a.x)*(t->a.x-BALL.x)>=0))best=add(prev->last,scale(sub(best,prev->last),run?.09f:.18f));
 if(curl && n>=3 && !dir.x && t[-1].a.z==t->a.z){
  t[-2].b.x=t[-1].a.x+=best.x-p.x;
  t->a.x=t[-1].b.x=best.x;
 }
 // Slide either way along the last leg, nearest first. Enforce
 // separation after smoothing so a camera transition cannot undo it.
 if(crowded(best)){
  V v=sub(best,t->a);
  float l=len(v);
  for(int i=1;i<=32;i++){
   float step=(i&1?i+1:-i)*(.125f*YD);
   V q=add(best,scale(v,step/l));
   if(run && absf((q.z-BALL.z)*SIGN-5.5f*YD)>1.5f*YD)continue;
   if(l+step>1.8f*YD && (q.z-BALL.z)*SIGN<=22*YD && !crowded(q)){
    best=q;break;
   }
  }
 }
 prev->at=p;prev->last=best;
 t->b=best;
 if(frame.napex<11)frame.apex[frame.napex++]=best;
 obstacle(center,half,half);
}
