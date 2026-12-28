// Freestanding Pentium III. No runtime, heap, global play cache or texture.
typedef unsigned U;
#define R(a) (*(volatile U*)(a))
#define COLOR R(0xbd9398)
#define MASK R(0xbd93e0)
#define BLEND R(0xbd93f0)
typedef struct { float x,y,z,w; } Pen;
typedef struct { float x,z; } V;
typedef struct { V a,b; int type; } Segment;
typedef struct { V apex,along,side; const U *tint; } Head;
typedef struct { int n; Segment seg[40]; } Path;
_Static_assert(sizeof(Path)<=1024,"frame too small");
extern char scratch[2048];
#define context (*(Path**)scratch)
extern void begin(void);
#define end() ((void(__attribute__((stdcall)) *)(void))0x2ca00)()
static void vertex(float x,float y,float z){
 ((void(__attribute__((stdcall,regparm(0))) *)(float,float,float))0x2cb50)(x,y,z);
}
static V point(Pen *p){return (V){p->x,p->z};}
static V add(V a,V b){return (V){a.x+b.x,a.z+b.z};}
static V sub(V a,V b){return (V){a.x-b.x,a.z-b.z};}
static V scale(V a,float s){return (V){a.x*s,a.z*s};}
static V normal(V a){return (V){-a.z,a.x};}
static float dot(V a,V b){return a.x*b.x+a.z*b.z;}
static float len(V a){return __builtin_sqrtf(dot(a,a));}
static float min(float a,float b){ return a<b?a:b; }
static V mid(Pen *a,Pen *b){return scale(add(point(a),point(b)),.5f);}
#define DIFF R(0xa6b2ac)
#define WHITE 0xffffffff
#define EDGE 0xe6090b10
#define SHADE 0xf4090b10
#define QUIET 0xb4ccd4dc
#define Y 6.f


#define absf __builtin_fabsf
#define AUX __attribute__((section(".extra"),noinline))
static const U white[]={0xffffffff,0xffe2e9ef,0xffb2c2ce},gold[]={0xfffff678,0xffffea00,0xffffc400},
 red[]={0xffff9686,0xffff4038,0xffd51814},
 zones[]={0xffdbbbff,0xffb278ff,0xff9955e3,0xff91ccff,0xff4096ff,0xff2478d9,0xff98ffbb,0xff48d68c,0xff28a766};
#include "optics.inc"
// The physical side of the offense, as in player_star/runtime.S.
extern const unsigned char clubs[];
static const unsigned char *team(void){
 U side=R(0xe60280)==0xe5fc20?0xb30864:0xb30a58;
 U i=32;
 unsigned short *code=(void*)R(side+0x10c);
 if(!(R(side+0x128)&~4)&&code){
  U n=10*code[0]+code[1]-528;
  if(n<31)i=n;
  if(n==37)i=31;
 }
 return clubs+9*i;
}
#define RGB(p) (*(const U*)(p)|0xff000000)

enum { LINE, BLOCK, BAR, TIP, ZONE, DASH, SET, STUB, LANE, RECORDED };
#include "plan.inc"
#include "clear.inc"
// The call screen's own chevron: tip, wing (side, back), inner wing
// (side, back), notch. Thousandths of its size, measured back from the tip.
// Rear point, its rim, front point, its rim. Sides are mirrored.
static const short heads[][6]={
 {302,230,450,136,729,550},{347,182,545,124,661,492},
 {-43,304,300,185,538,264},{0,256,306,174,471,207}};
static AUX void head(Head *h){
 const U *tone=h->tint;
 for(int j=0;j<4;j++){
  const short *s=heads[j];
  begin();
  // Inner wing, wing, notch, tip, then the mirrored pair.
  for(int k=0;k<6;k++){
   int i=k<2?3-2*k:k==2?5:k==3?0:k==4?3:1;
   float x=k==2||k==3?0:s[i]*(k<2?-.001f:.001f);
   float z=s[k==2||k==3?i:i+1]*.001f;
   V v=add(h->apex,sub(scale(h->side,x),scale(h->along,z)));
   const U *c=j<2?tone:white;
   DIFF=j&1?(k==3?c[0]:k==1||k==2||k==5?c[1]:c[2]):EDGE;
   vertex(v.x,Y,v.z);
  }
  end();
 }
}
// One layer of a line: the same rounded samples, two offsets in points.
typedef struct { V p,side; } Sample;
static __attribute__((noinline)) void layer(Sample *q,int n,float a,float b,U in,U out){
 begin();
 for(int i=0;i<n;i++,q++){
  V v=add(q->p,scale(q->side,a));
  DIFF=in;vertex(v.x,Y,v.z);
  v=add(q->p,scale(q->side,b));
  DIFF=out;vertex(v.x,Y,v.z);
 }
 end();
}
static AUX void band(Sample *q,int n,float w,U a,U b){
 // A thin dark edge that fades out instead of a hard outline.
 layer(q,n,w-.5f,w+2.2f,SHADE,0x02090b10);
 layer(q,n,.5f-w,-2.2f-w,SHADE,0x02090b10);
 layer(q,n,w,-w,a,b);
}
static AUX void oval(Row *cam,V at,float rx,float rz,U c){
  // Soft flat fill, then a rim whose outside fades away.
  Sample rim[25];
  float x=1,z=0;
  for(int i=0;i<=24;i++){
   if(i==12||i==24){x=i==12?-1:1;z=0;}
   V d={-z*rx,x*rz};
   rim[i].p=add(at,(V){x*rx,z*rz});
   V out=unit3(cam,rim[i].p,scale(d,1/len(d)),0);
   rim[i].side=dot(out,(V){x,z})<0?scale(out,-1):out;
   float t=x*.965925826f-z*.258819045f;
   z=x*.258819045f+z*.965925826f;
   x=t;
  }
  begin();DIFF=(c&0xffffff)|0x50000000;
  for(int i=0;i<=12;i++){
   vertex(rim[i].p.x,Y,rim[i].p.z);
   if(i&&i<12)vertex(rim[24-i].p.x,Y,rim[24-i].p.z);
  }
  end();
  layer(rim,25,-1.f,2.4f,c&0xe0ffffff,c&0x02ffffff);
}
static __attribute__((noinline)) int trace(Row *cam,Sample *q,Segment *s,int n,int stub){
  V u={0},p=s->a;
  float prev=0;
  int m=0;
  for(int i=0;i<=n;i++){
   V d=i<n?sub(s[i].b,p):(V){0,0};
   float l=len(d),t=0;
   V v=scale(d,1/max(l,.01f));
   int steps=0;
   if(i==n)v=u;
   else if(i){
    // Rounded bend between two tangents. Fewer samples on slight turns.
    // The first and the last leg serve one bend only.
    t=min(s->type==LANE?222:170,min(l*(i==n-1?.9f:.48f),prev*(i==1?.8f:.48f)));
    float c=dot(u,v);
    steps=stub?2:c>.97f?2:c>.7f?5:7;
    if(m+steps>62)steps=0,t=0;
   }else{
    u=v;
    if(!stub){
     // Round off the start instead of a blunt cut.
     V along;
     q->side=scale(unit3(cam,p,v,&along),.42f);
     q->p=sub(p,scale(along,2.2f));
     m=1;
    }
   }
   for(int j=0;j<=steps;j++){
    float a=steps?(float)j/steps:1,b=1-a;
    V c=add(scale(u,b),scale(v,a));
    float k=len(c);
    c=k>.05f?scale(c,1/k):normal(v);
    if(m<64){
     q[m].p=add(p,sub(scale(v,t*a*a),scale(u,t*b*b)));
     q[m].side=unit3(cam,q[m].p,c,0);
     m++;
    }
   }
   u=v;prev=l;
   if(i<n)p=s[i].b;
  }
  return m;
}
static void draw(Segment *s,int n,int tip,U color){
 Row *cam=camera();
 int off=OFF, stub=s->type==STUB||s->type==SET||s->type==BLOCK||s->type==BAR||color==0x80b0b0b0;
 int hero=0;
 float w=2.9f,size=52;
 const unsigned char *club=team();
 for(int i=0;i<3;i++)frame.tone[i]=RGB(club+3*i);
 const U *line=white,*tint=frame.tone;
 Segment *tail=s+n-1;
 if(s->type==ZONE){
  V delta=sub(s->b,point((Pen*)0xbdfbf0));
  int deep=absf(delta.z)>=1097.28f;
  line=tint=zones+3*(deep?0:absf(delta.x)>=548.64f?2:1);
  w=1.8f;size=38;
  oval(cam,s->b,deep?438:320,deep?314:162,line[1]);
 }else if(stub)w=1.15f;
 else if(!off){
  w=1.5f;size=34;tint=white;
  if(color==0xffc0c000&&R(0xbdfc58)>13){line=tint=red;w=3.1f;size=52;}
 }else if(R(0xbd9400)){hero=1;line=tint=gold;w=3.3f;size=55;}
 if(cam && off && context && !stub && s->type!=DASH && (tip || s->type==LINE)){
  // In front of his own man, never in the gap beside him.
  V d=sub(s->b,s->a);
  // Backs have room, their line starts outside the foot.
  float l=len(d),f=min(1,.4f*l/50),r=absf(s->a.z-BALL.z)>2.5f*YD?58:20;
  s->a=add(s->a,(V){clamp(d.x,-r,r)*f,d.z*SIGN>-20?45*SIGN*f:0});
  if(tip)place(cam,tail,n);
 }
 V apex=tail->b,along,side;
 if(tip&&!stub){
  V u=sub(apex,tail->a);
  float l=len(u);
  u=scale(u,1/max(l,.01f));
  side=unit3(cam,apex,u,&along);
  float step=len(along),room=l/step;
  // A short leg grows along its own direction until head and line both fit.
  float need=n==1?46:38;
  if(cam && off && s->type<LANE && room<need){
   apex=add(tail->a,scale(along,need));
   room=need;
  }
  size=min(size,room*(off?1.2f:.8f));
  side=scale(unit3(cam,sub(apex,scale(along,.35f*size)),u,&along),size);
  along=scale(along,size);
  tail->b=sub(apex,scale(along,.6f));
 }
 if(s->type!=TIP){
  Sample q[64];
  int m=trace(cam,q,s,n,stub);
  if(stub){
   layer(q,m,w,-w,QUIET,QUIET);
   if(s->type==STUB||s->type==SET||tip){
    // Small bar across the end, as on the call screen. A man who
    // pulls to a block ends in the same quiet bar.
    Sample cap[2];
    V reach=scale(q[m-1].side,5.5f);
    cap[0].p=sub(q[m-1].p,reach);cap[1].p=add(q[m-1].p,reach);
    cap[0].side=cap[1].side=unit3(cam,q[m-1].p,scale(reach,1/len(reach)),0);
    layer(cap,2,w,-w,QUIET,QUIET);
   }
   return;
  }
  if(hero){
   layer(q,m,0,12.5f,0x84ffd600,0x02ffd600);
   layer(q,m,0,-12.5f,0x84ffd600,0x02ffd600);
  }
  band(q,m,w,line[0],line[2]);
  if(hero)layer(q,m,w*.3f,-w*.3f,0xffffffe2,0xffffffe2);
 }
 if(tip){
  // Kept until every line of the play is drawn, so none crosses it.
  Head *h=&frame.head[frame.nh];
  *h=(Head){apex,along,side,tint};
  if(cam && off && context)frame.nh++;
  else head(h);
 }
}
static void render(Segment *s,int n){
 U color=COLOR,blend=BLEND,mask=MASK;
 // 2FD1E emits 0358 and 035C. Keep color mask and scene depth test.
 // Side ownership is also checked here for shared local games.
 U sides=0;
 for(int i=0;i<8;i++)sides|=R(0xe5fe88+28*i);
 if((sides&3)==3)return;
 COLOR=WHITE;
 MASK=mask&~0x100000;
 BLEND=blend|2;
 if(!s)for(int i=0;i<frame.nh;i++)head(frame.head+i);
 while(n){
  int i=1;
  while(i<n && (s->type<=BLOCK || s->type>=STUB) && s[i].type==s->type &&
        s[i-1].b.x==s[i].a.x && s[i-1].b.z==s[i].a.z)i++;
  int tip=s->type==ZONE||s->type==TIP;
  int attached=i<n && s[i].type==TIP && len(sub(s[i-1].b,s[i].b))<.01f;
  // Only pass sets step backward. Move the accompanying cap with
  // the stem, preserving the orientation retail selected for it.
  if(camera() && color==0x80b0b0b0 && s->type==BLOCK && i==1 && n>1 && s[1].type==BAR &&
     (s->b.z-s->a.z)* *(signed char*)0xbdfbe0<0){
   V d=sub(s->b,s->a);
   s->b=add(s->a,scale(d,54.864f/len(d)));
   s->type=SET;i=2;
  }
  draw(s,s->type==SET?1:i,tip||attached||(OFF && camera() && (s->type>=LANE || (s->type==LINE && i==n))),color);
  i+=attached;s+=i;n-=i;
 }
 MASK=mask;BLEND=blend;COLOR=color;
 begin();end();
}
#include "flush.inc"
// World model substitutes. Preserve the marker pen and tangent writes
// even when the shadow pass suppresses all rendering.
static AUX void guide(Segment *s,float x,float z){
 if(!R(0xbdfc18)&&context&&context->n<39){
  s->b=(V){x,z};
  context->seg[context->n++]=*s;
  s->a=s->b;
 }
}
PLAN void capture(U *r){
 if(R(0xbdfc44))return;
 U pc=r[9];
 Pen *a=(Pen*)r[6],*b=(Pen*)r[5];
 Segment s;
 s.type=LINE;
 if(pc==0x165a90){
  s.a=mid((Pen*)r[0],(Pen*)r[1]);s.b=mid((Pen*)r[10],(Pen*)r[11]);
  s.type=DASH;
 }else if(pc==0x180ca4){
  if(!R(0xbdfc18)&&context&&context->n)context->seg[context->n-1].type=ZONE;
  return;
 }else{
  if(pc==0x18064b){Pen *t=a;a=b;b=t;s.type=TIP;}
  if(pc==0x18058a){
   U caller=((U*)r[2])[1];
   if(caller>=0x181cc0 && caller<0x182110)s.type=BLOCK;
  }else if(pc==0x164e6e)s.type=BAR;
  else if(pc!=0x18064b){
   // Match 164E80 / 164910 pen writes, including the separate
   // tangent pointer used for native head direction. No model submit.
   s.a=point(a);
   *b=*a;
   if(pc==0x180798||pc==0x1807d8){
    a->x+=(r[10]==r[11]?4:-4)*30.48f;
    // SCNE 58 FULL_CURVE02 spans four feet. Its return leg
    // ends in the two-centimetre heading cue at 182426.
    float z=a->z+(r[11]?60.96f:-60.96f);
    guide(&s,b->x,z);
    guide(&s,a->x,z);
   }else{
    a->x+=(r[10]?-11:11)*30.48f;
    a->z+=(r[11]?-1:1)*(pc==0x180716?11:1)*30.48f;
    b->z=a->z+(r[11]?-15:15)*30.48f;
    // ROLLOUT and HALF_CURVE01 exit along the native tip vector.
    guide(&s,a->x+(b->x-a->x)*.3f,a->z+(b->z-a->z)*.3f);
   }
   s.b=point(a);
   goto store;
  }
  s.a=point(a);s.b=point(b);
  if(s.type==BAR){
   V center=mid(a,b),off=scale(sub(s.b,s.a),.4191f);
   s.a=sub(center,off);s.b=add(center,off);
  }
 }
store:
 if(R(0xbdfc18)||len(sub(s.b,s.a))<.001f)return;
 if(context&&s.type!=DASH&&context->n<40)context->seg[context->n++]=s;
 else render(&s,1);
}
