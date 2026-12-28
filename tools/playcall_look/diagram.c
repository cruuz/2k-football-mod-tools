// Freestanding i686. Coordinates in the 2x reference frame, relative to LOS.
// No mutable globals. Both art and button passes derive the same eleven spots.
#include "../ui_look/band_colors.h"
typedef unsigned U;
typedef unsigned char B;
typedef struct { float x,y; } V;
typedef struct { U desc; const B *nodes; } Chain;
typedef struct { U name, flags; Chain slot[11]; } Play;
// How far up a card a route may go. The audible panel is lower and has its own.
#ifndef TOP
#define TOP -74.f
#define LOW 32                                // how far behind the line a rusher's arrow may go
#endif
#define F(a) (*(float*)(a))
#define I(a) (*(int*)(a))
#define absf(x) __builtin_fabsf(x)
static float min(float a,float b){return a<b?a:b;}
static float bound(float a,float b,float c){return min(c,a<b?b:a);}
static V add(V a,V b){return (V){a.x+b.x,a.y+b.y};}
static V sub(V a,V b){return (V){a.x-b.x,a.y-b.y};}
static V scale(V a,float s){return (V){a.x*s,a.y*s};}
static V normal(V a){return (V){-a.y,a.x};}
static float len(V a){return __builtin_sqrtf(a.x*a.x+a.y*a.y);}
static V unit(V a){return scale(a,1/bound(len(a),.001f,10000));}
static int position(const B *cat,int i){return cat[5+i]&31;}
static int mirror(const B *form,int i){
 int j=form[27+i*14]>>4;
 return j<11?j:i;
}
static int flip(void){return I(0xbdfc10);}
static V origin(void){
 // The ball's own place, sideways as well as along the field.
 return (V){F(0xbd7150)+F(0xbdfbf0)*F(0xbd7120), F(0xbd7154)+F(0xbdfbf8)*F(0xbd7144)};
}
// The book's places as they are lined up now, FLIP included.
static int columns(const B *form,int *x,int *z){
 int rev=(flip()&1)&&(I(form+4)&0x100000);
 for(int i=0;i<11;i++){
  const B *r=form+14*(rev?mirror(form,i):i);
  z[i]=*(short*)(r+34);x[i]=*(short*)(r+28)*(rev?-1:1);
 }
 return rev;
}
// Twice the steps from the middle of the men in LINE, in the book's order.
static int rank(const int *x,U line,int i){
 int n=0;
 for(int j=0;j<11;j++)if(line>>j&1)n+=(x[j]<x[i])-(x[j]>x[i]);
 return n;
}
static int touch(V a,V b,float gap){V d=sub(a,b);return d.x*d.x+d.y*d.y<gap*gap;}
// A defender's distance from the ball's column.
static __attribute__((noinline)) float far(float a){return min(171,min(a*.135f,35+a*.09f));}
// Every man stands where the book lines him up: his side, his place from left
// to right and his place from front to back. One depth rule for all of a side,
// so whoever stands behind another man is drawn behind him, and the ball's
// column is the card's middle. Men are set from the ball outwards; where two
// symbols would touch, the outer one moves away from the ball, never inwards,
// never past a neighbour and never across the ball.
void spots(V *p,const B *cat,const B *form,int off){
 int column[11],depth[11];
 U set=0;
 columns(form,column,depth);
 for(int n=0;n<11;n++){
  int i=-1;
  for(int j=0;j<11;j++){
   // Half a foot either way is the middle, as in the game (17FF40).
   if(column[j]*column[j]<=225)column[j]=0;
   if(!(set>>j&1)&&(i<0||absf(column[j])<absf(column[i])||(!column[j]&&!column[i]&&depth[j]>depth[i])))i=j;
  }
  int side=column[i]<0?-1:1,skill=(U)(position(cat,i)-8)<4;
  float a=column[i]*side,z=-depth[i];
  float x=min(160,min(a*.19f,54+a*.071f));
  float y=min(min(8+z*.135f,13.8f+z*.104f),90);
  if(!off){
   x=far(a);
   y=-min(14-z*.09f,118-z*.004f);
  }
  for(int j=0;j<11;j++)if(set>>j&1){
   if(!a){
    // A stack in the middle: a button's width from man to man.
    if(off&&!column[j]&&depth[j]>depth[i])y=bound(y,p[j].y+26,200);
    continue;
   }
   int other=(U)(position(cat,j)-8)<4;
   float gap=!off?23:skill&other?32:skill|other?36:21;
   float room=y-p[j].y;
   room=gap*gap-room*room;
   if(a>column[j]*side&&room<9)room=9;
   if(room>0)x=bound(x,__builtin_sqrtf(room)-p[j].x*side,180);
  }
  // The game's projection (17FE60, 180120) has a negative sideways scale:
  // a positive stored column stands on the picture's left, as on the field.
  p[i]=(V){-x*side,y};
  set|=1<<i;
 }
}
void markers(V *p,const B *cat,const B *form){
 spots(p,cat,form,I(0xbdfc14));
 for(int i=0;i<11;i++)p[i]=add(origin(),scale(p[i],.5f));
}
// Formation selection has no play pointer. The snapper stands in the middle
// of the wide pane. The line keeps one tight spacing on every page, a tight
// end stands at the same step beside it, and each side draws its own
// receivers together until they fit. An empty side stays empty.
static int returns(const B *form){return (form[5]&63)==9;}
#define STEP 26
#define ROW 24
static void spread(V *p,const B *form){
 V o=origin();
 int kind=form[5]&63,off=kind<4,tight=kind<8,ret=returns(form);
 float top=F(0xbd7284)+(tight?13:21),bottom=F(0xbd7294)-(tight?16:21);
 float inner=tight?STEP*3/457.f:kind==12?.4f:.32f,room=tight?457:kind==10?365:302;
 float most[2]={room+1,room+1},gap=tight?23.9f:28;
 int x0[11],z0[11],rev=columns(form,x0,z0);
 // Shoulder to shoulder, in the book's order: the offensive line, the
 // defensive line, the return unit's blockers.
 U line=ret?0x7fc:off?0x3e:0;
 for(int i=0;i<11;i++){
  most[x0[i]<0]=bound(absf(x0[i]),most[x0[i]<0],32768);
  if(tight&&!off)line|=(z0[i]<100)<<i;
 }
 for(int i=0;i<11;i++){
  float a=absf(x0[i]),z=z0[i],near=min(a,room);
  float x=near*inner+(a-near)*min(tight?.26f:inner,(262-room*inner)/(most[x0[i]<0]-room));
  float y=o.y+(I(0xbdfc14)?9:0)-z*(I(0xbdfc14)?.055f:.04f);
  if(x0[i]<0)x=-x;
  if(line>>i&1)x=rank(x0,line,i)*(STEP*.5f);
  if(ret){
   p[i]=(V){o.x+(i<2?(i?55:-55):rank(x0,line,i)*(rev?29.5f:-29.5f)),top+(i<2?70:22)};
   if(i>1)p[i].x=2*o.x-p[i].x;
   continue;
  }
  if(off){
   // Whoever stands in the ball's column stands behind the man before him.
   y=9-z*.075f;
   if(a<100)for(int j=0;j<i;j++)if(absf(x0[j])<100&&z0[j]>z0[i])y=bound(y,p[j].y-o.y+ROW,200);
   if(!i&&y<9+ROW)y=9+ROW;
   y+=o.y;
  }else if(tight)y=o.y-(z<100?9:28+z*.022f);
  y=bound(y,top,bottom);
  p[i]=(V){o.x+x,y};
  // Preserve the centre column on stacked backs before shifting sideways.
  for(int step=0;step<596;step++){
   float dx=step<14?0:(step&1?step-13:12-step)*(rev?-1:1);
   float dy=step>=14?0:(step&1?step+1:-step);
   V a={o.x+x+dx,y+dy};
   if(absf(x+dx)>262||a.y<top||a.y>bottom)continue;
   if(absf(x)>=18&&(x+dx)*x<0)continue; // never across the ball
   int j=0;
   for(;j<i;j++)if(touch(p[j],a,gap))break;
   if(j==i){p[i]=a;break;}
  }
 }
 // Same side rule as spots(). The return unit is drawn from behind the
 // returner, so its columns already run the reader's way.
 if(!ret)for(int i=0;i<11;i++)p[i].x=2*o.x-p[i].x;
}
// A pair of stars splits the gap. A regular button or square needs
// only its own radius. Both passes measure clearance in display pixels.
static float clearance(const V *p,int i,const B **roster,float pixels){
 float room=45;
 for(int j=0;j<11;j++)if(i!=j){
  float d=len(sub(p[i],p[j]))*pixels;
  room=min(room,(!roster||(roster[j]&&(roster[j][83]&1)))?d*.5f-1.1f:d-12);
 }
 return room;
}
void prepare(V *p,const B *cat,const B *form,const Play *play,const B **roster){
 int wide=!play;
 // Paired formations use narrow windows even without a selected play.
 if(wide && F(0xbd7290)-F(0xbd7280)>400)spread(p,form);
 else markers(p,cat,form);
 float *r=(float*)(p+11);
 for(int i=0;i<11;i++){
  r[i]=clearance(p,i,wide?0:roster,2)*.5f;
  // One size for all: a star's points must not push its neighbours apart.
  if(wide&&(form[5]&63)<8)r[i]=min(r[i],12.8f);
  // Nobody is pushed off his place by the card's edge.
  r[i]=min(r[i],min(p[i].y-F(0xbd7284),F(0xbd7294)-3-p[i].y));
 }
}
extern void ink(U);
extern void point(V);
static void quad(V a,V b,V c,V d){point(a);point(b);point(c);point(d);}
enum { PASS, HOT, BLOCK, RUSH, BLITZ, MAN, DROP };
#define YELLOW 0xffffea00
#define GREY 0xff969fa8
#define RED 0xffff4038
// Art code order from player_star/shape.py, tones from the field design.
typedef struct { U light,mid,dark; } Tones;
static const Tones clubs[]={
 {0xffdb627f, 0xffa62645, 0xff711a2f}, // ARI
 {0xffe6566e, 0xffb11b33, 0xff791223}, // ATL
 {0xff7a5edf, 0xff4022aa, 0xff2c1774}, // BAL
 {0xff3d83ff, 0xff004acc, 0xff00328b}, // BUF
 {0xff40bbff, 0xff0085cf, 0xff005a8d}, // CAR
 {0xffff8757, 0xffe64100, 0xff9c2c00}, // CHI
 {0xfffda282, 0xfffb4f14, 0xffb53103}, // CIN
 {0xff3d83ff, 0xff0049cc, 0xff00328b}, // DAL
 {0xfffe9a70, 0xfffc4c02, 0xffab3401}, // DEN
 {0xff3dbbff, 0xff0084cc, 0xff005a8b}, // DET
 {0xffffd982, 0xffffb612, 0xffba8000}, // GB
 {0xff3f9afd, 0xff0262ca, 0xff014389}, // IND
 {0xff3de4ff, 0xff00afcc, 0xff00778b}, // JAX
 {0xfff17a8c, 0xffe31837, 0xff9a1025}, // KC
 {0xff3df3ff, 0xff00c0cc, 0xff00828b}, // MIA
 {0xff9869d3, 0xff5f2e9e, 0xff411f6c}, // MIN
 {0xfff44e6e, 0xffc60c30, 0xff870821}, // NE
 {0xffeee5d3, 0xffd3bc8d, 0xffad8a43}, // NO
 {0xff5078ec, 0xff143eb8, 0xff0e2a7d}, // NYG
 {0xff29d19a, 0xff177355, 0xff0f4e3a}, // NYJ
 {0xffbdbcbc, 0xff868383, 0xff5b5959}, // LV
 {0xff20b5c8, 0xff115d67, 0xff0b4046}, // PHI
 {0xffffd982, 0xffffb612, 0xffba8000}, // PIT
 {0xff3d83ff, 0xff0049cc, 0xff00328b}, // LA
 {0xff3dbaff, 0xff0084cc, 0xff005a8b}, // LAC
 {0xffff3d3d, 0xffcc0000, 0xff8b0000}, // SF
 {0xffa4e274, 0xff69be28, 0xff47811b}, // SEA
 {0xffe6566e, 0xffb11b33, 0xff791223}, // TB
 {0xff9ec8e8, 0xff4495d2, 0xff256798}, // TEN
 {0xffdc6060, 0xffa72525, 0xff711919}, // WAS
 {0xffff9270, 0xffff3c00, 0xffad2900}, // CLE
 {0xffff5c78, 0xffeb0028, 0xffa0001b}, // HOU
 {0xffb6eee8,0xff42b9ae,0xff15877e}
};
// Panel bands use the uniform asset number, independent of the scorebar
// and the brighter, three-tone route palette.
U __attribute__((fastcall)) band_color(const B *team){
 if(!team)return 0;
 const unsigned short *s=*(const unsigned short**)(team+0x10c);
 if(!s || (U)(s[0]-48)>9 || (U)(s[1]-48)>9)return 0;
 U n=(s[0]-48)*10+s[1]-48;
 return n<sizeof band_colors/sizeof *band_colors?band_colors[n]:0;
}
static const Tones *palette(const B *team){
 if(team && !(I(team+0x128)&~4)){
  const unsigned short *s=*(const unsigned short**)(team+0x10c);
  if(s){
   U n=(s[0]-48)*10+s[1]-48;
   if(n<31||n==37)return &clubs[n==37?31:n];
  }
 }
 return clubs+32;
}
typedef struct {
 int count,compact;
 float least;
 const Tones *club;
 V *men,heads[11],direction[11];
 const Tones *tint[11];
 float radius[11],clear[11];
} Layout;
#define EDGE 0xff090b10
#define SILVER 0xffb2c2ce
#define GOLD 0xfffff678
#define AMBER 0xffffc400
// Two mirrored quads per chevron. Coordinates are in thousandths of
// the star radius, measured back from the tip. Expand the dark silhouette
// separately so the notch, wings and tip all retain an edge at small sizes.
static void chevron(V tip,V d,float size,int back,const Tones *c){
 static const short shape[][6]={
  {-43,304,300,185,538,264},{0,256,306,174,471,207},
  {302,230,450,136,729,550},{347,182,545,124,661,492},
  {-28,288,222,288,390,156},{0,261,215,261,329,116},
  {163,288,413,288,581,347},{191,261,406,261,520,307}
 };
 V u=scale(d,-size*.001f),v=normal(u);
 for(int face=0;face<2;face++){
  const short *s=shape[2*back+face];
  // Traverse the two wings in opposite order.
  for(int j=0;j<8;j++){
   int k=j<4?j:7-j;
   V p=add(tip,scale(u,s[k==3?5:k*2]));
   if(k==1||k==2)p=add(p,scale(v,(j<4?-1:1)*s[k*2-1]));
   ink(!face?EDGE:!k?c->light:k==2?c->dark:c->mid);
   point(p);
  }
 }
}
// Reserve a disc enclosing both points. Try the authored endpoint first,
// then draw back along the same tangent if another man or tip occupies it.
static float reserve(Layout *l,V *end,V u,float length,float wanted,int backs){
 float best=l->least;
 V at=*end;
 for(int j=0;j<backs;j++){
  float back=j*5, r=min(wanted,(length-back)*1.18f);
  if(r<=best)break;
  V tip=sub(*end,scale(u,back));
  for(int attempt=0;attempt<5;attempt++){
   V c=sub(tip,scale(u,r*.35f));
   float limit=r,low=r*.79f;
   for(int k=0;k<11+l->count;k++){
    V delta=sub(c,k<11?l->men[k]:l->heads[k-11]);
    float gap=k<11?l->clear[k]:l->radius[k-11];
    gap+=21;
    if(absf(delta.x)>gap||absf(delta.y)>gap)continue;
    limit=min(limit,(len(delta)-gap+19)*2.38f);
    if(limit<low)break;
   }
   if(limit>=r){
    at=tip;best=r;
    if(r>=wanted*.75f)goto done;
    break;
   }
   // Recompute clearance as the centre moves towards the tip.
   // A single aggressive cut makes short arrows vanish into the stem.
   r=limit<low?low:limit;
   if(r<=best)break;
  }
 }
done:
 if(best<=l->least)return 0;
 *end=at;
 l->heads[l->count]=sub(at,scale(u,best*.35f));
 l->radius[l->count++]=best*.42f;
 return best;
}
extern void gold_band(V,V,V,V);
extern void band(V a,V b,V x,V y,float inner,float outer,U lo,U hi);
// The ridge fades out across both halves, including the transverse
// cap. Reuse the central two vertices to avoid cracks in narrow bars.
static void block(V a,V b,V w){
 band(a,b,w,w,0,2.4f,GREY,0xb0090b10);
 band(b,a,w,w,0,-2.4f,GREY,0xb0090b10);
}
static const Tones gold={GOLD,YELLOW,AMBER},red={0xffff9686,RED,0xffd51814};
static const Tones white={0xffffffff,0xffe2e9ef,SILVER};
static void path(Layout *l,V *p,int n,int type){
 if(n<2)return;
retry:;
 l->least=10;
 V end=p[n-1],delta=sub(end,p[n-2]),u=unit(delta);
 int hot=type==HOT,blitz=type==BLITZ,featured=hot||blitz;
 if(type==BLOCK){
  if(l->compact)return;
  V t=scale(normal(u),5);
  block(p[0],end,normal(u));
  block(sub(end,t),add(end,t),u);
  return;
 }
 float w=featured?3:type==PASS?2.5f:type==MAN?1.45f:1.95f;
 float wanted=hot?43:type==PASS?41:type==RUSH?23:30;
 // Reserve enough tangent for a rounded curl before trimming for the tip.
 // A clipped out-cut may have only a few pixels left after the bend.
 // Extend along the exit tangent. At the sideline move the bend in
 // instead of letting the viewport shear off a wing of the chevron.
 float length=len(delta);
 if((type==PASS||hot) && length<58){
  float need=30;
  if(n==2){
   for(int i=0;i<11;i++)
    if(p[0].x==l->men[i].x&&p[0].y==l->men[i].y)need=l->clear[i]+27;
  }
  if(length<need){
   float reach=need;
   V start=p[n-2],tip=add(start,scale(u,reach));
   if(absf(tip.x)>194)reach=min(reach,((u.x>0?194:-194)-start.x)/u.x);
   if(tip.y<TOP || tip.y>94)reach=min(reach,((u.y>0?94:TOP)-start.y)/u.y);
   end=add(start,scale(u,reach));
   if(n>2){
    p[n-2]=sub(end,scale(u,need));
    reach=need;
   }
   length=reach;
   wanted=min(wanted,29);
  }
 }else if(n==2 && length<46){
  float stub=26;
  for(int i=0;i<11;i++)
   if(p[0].x==l->men[i].x&&p[0].y==l->men[i].y)stub=bound(l->clear[i]+15,26,44);
  if(length<stub){
   end=add(p[0],scale(u,stub));
   wanted=min(wanted,15);
   length=stub;
  }
 }
 if(n>2){
  V prev=unit(sub(p[n-2],p[n-3]));
  if(prev.x*u.x+prev.y*u.y<-.3f)wanted=min(wanted,length*.91f);
 }
 float size=reserve(l,&end,u,length,wanted,9);
 // Behind a teammate the line runs on, or the bend moves a little, before
 // the head shrinks to a stub. Dropping the last leg shows another route.
 if(type<=HOT && size<22){
  int kept=l->count-(size>0);
  V head=l->heads[kept],bend={0,1},first=end;
  float room=99;
  if(n>2){bend=sub(p[n-2],p[n-3]);room=len(bend);bend=unit(bend);}
  float old=size;
  l->least=22;
  for(;;){
   for(int k=0;k<66;k++){
    int turn=k/6;
    float move=(turn+1)/2*(turn&1?11:-11);
    V trial=add(add(first,scale(u,k%6*9)),scale(bend,move));
    if(room+move<12||absf(trial.x)>189||trial.y<TOP||trial.y>90)continue;
    l->count=kept;
    // A flat route among men abreast slants past his neighbour instead.
    V way=n>2?u:unit(sub(trial,p[0]));
    float got=reserve(l,&trial,way,length+k%6*9,min(wanted,29),1);
    if(got>old){
     size=got;end=trial;u=way;
     if(n>2)p[n-2]=add(p[n-2],scale(bend,move));
     goto found;
    }
    if(n<3&&old&&k==5)break;
   }
   if(l->least==10)break;
   l->least=10;
  }
  l->count=kept;
  if(old){l->heads[kept]=head;l->radius[l->count++]=old*.42f;}
found:;
 }
 if(!size&&n>2&&!blitz&&type!=RUSH){n--;goto retry;}
 // Tight drops can terminate directly under a teammate. Keep their
 // heading and try a compact point on the same line beyond the traffic.
 if(!size){
  // Another man's arrow stands there: rather end earlier than not at all.
  for(int k=1;k<9&&!size;k++){
   int step=k<4?k:3-k;
   float run=length+step*9;
   // A rusher stays in his gap: he only ends earlier or later there.
   V trial=add(end,scale(blitz||type==RUSH?(V){0,1}:u,step*9));
   if(run<20||absf(trial.x)>189||trial.y<(I(0xbdfc14)?TOP:-155)||
      trial.y>(I(0xbdfc14)?94:LOW))continue;
   u=unit(sub(trial,p[n-2])); // only here: a trial behind his start would turn the head round
   size=reserve(l,&trial,u,run,14,9);
   if(size)end=trial;
  }
 }
 if(!size){
  // Two men in one gap, or a route with a few steps to the sideline: a small tip all the same.
  if(type<MAN){size=15;l->heads[l->count]=sub(end,scale(u,5));l->radius[l->count++]=6;}
 }
 p[n-1]=sub(end,scale(u,size*.6f));
 // A quadratic joins trimmed tangents. Reuse its normals across layers.
 V *q=__builtin_alloca(n*5*sizeof(V)*2), *axis=q+n*5;
 int count=1;
 q[0]=p[0];axis[0]=normal(unit(sub(p[1],p[0])));
 for(int i=1;i<n;i++){
  V a=p[i-1],b=p[i],d=unit(sub(b,a)),e={0};
  float r=0;
  if(i+1<n){
   e=unit(sub(p[i+1],b));
   r=min(featured?18:15,.46f*min(len(sub(b,a)),len(sub(p[i+1],b))));
  }
  // Spend more samples on square breaks than nearly straight legs.
  int steps=d.x*e.x+d.y*e.y>.8f?2:4;
  for(int j=0;j<=(r?steps:0);j++){
   float t=(float)j/steps,s=1-t;
   q[count]=add(b,sub(scale(e,r*t*t),scale(d,r*s*s)));
   axis[count++]=normal(unit(add(scale(d,s),scale(e,t))));
  }
 }
 const Tones *club=l->club;
 U halo=hot?0x9affd600:blitz?0x99ff2721:(club->light&0xffffff)|0x50000000;
 for(int k=l->compact?0:featured||type==PASS?2:1;k>=-(hot&&!l->compact);k--){
  for(int j=1;j<count;j++){
   V a=q[j-1],b=q[j],x=axis[j-1],y=axis[j];
   if(l->compact&&hot)gold_band(a,b,x,y);
   else if(k>0){
    float r=k==2?0:w-.55f;
    float h=k==2?(featured?15:11):w+1.25f;
    U c=k==2?halo:hot?0xffd69e06:blitz?0xffdb2920:0xff929ead;
    U edge=k==2?c&0xffffff:0xb0090b10;
    band(a,b,x,y,r,h,c,edge);
    band(b,a,y,x,-r,-h,c,edge);
   }else if(k<0)band(a,b,x,y,w*.3f,-w*.3f,0xffffffe2,0xffffffe2);
   else band(a,b,x,y,w-.55f,.55f-w,hot?AMBER:blitz?0xffed1210:SILVER,
                          hot?GOLD:blitz?0xffff6753:0xffffffff);
  }
 }
 if(size){
  l->direction[l->count-1]=u;
  l->tint[l->count-1]=hot?&gold:blitz?&red:type==RUSH||type==MAN?&white:club;
 }
}
// Finish all lines before any points. Crossings cannot obscure a tip.
static __attribute__((noinline)) void tips(const Layout *l){
 for(int i=0;i<l->count;i++){
  float size=l->radius[i]/.42f;
  V u=l->direction[i],end=add(l->heads[i],scale(u,size*.35f));
  const Tones *c=l->tint[i];
  chevron(end,u,size,1,l->compact&&c->mid!=YELLOW?&white:c);
  chevron(end,u,size,0,&white);
 }
}
static int slot_for(const Play *play,const B *form,int slot){
 return ((int(__attribute__((fastcall)) *)(const Play*,const B*,int,int))0x163c00)(play,form,flip(),slot);
}
static int primary(const Play *play,const B *form){
 int i=((int(__attribute__((fastcall)) *)(const Play*))0x1a8de0)(play);
 return (unsigned)i<11?slot_for(play,form,i):-1;
}
static void offense(const Play *play,const B *form,const B *cat,V *spots,Layout *l){
 int hero=primary(play,form),column[11];
 columns(form,column,column); // the sideways places, written last
 for(int k=0;k<12;k++){
  int i=k==11?hero:k;
  if(i<0||i>=11||(i==hero && k!=11))continue;
  int idx=slot_for(play,form,i);
  if((unsigned)idx>=11)continue;
  Chain c=play->slot[idx];
  V p[18];p[0]=spots[i];
  int n=1,block=0;
  int run=!(play->flags&0x2000),hole=-1;
  float dir=flip()&2?1:-1;
  float lean=0;
  // The side he runs from is his place in the book. The game (17FF40, and
  // 225070 at the snap) counts half a foot either way as the middle, and
  // there FLIP alone decides.
  float side=column[i]>15?1:column[i]<-15?-1:dir;
  for(int j=0;j<(c.desc&15);j++){
   const B *b=c.nodes+8*j;
   int op=b[0],t=b[4]&15;
   V v=p[n-1];
   if(run && i==hero){
    if(op==22){hole=b[7]>>4;continue;}
    if(op!=21 && op!=9 && op!=24)continue;
    // A follow references another assignment, NOT an absolute coordinate.
    int mode=op==21?b[5]>>6:0;
    int follow=b[4]>>4;
    float x=(b[7]-128)*dir*4.7f, depth=(b[6]-64)*3.9f;
    float gap=hole>0&&hole<9?(4.5f-hole)*29*dir:x;
    if(mode==2 && follow<11){
     int leader=slot_for(play,form,follow);
     if((unsigned)leader<11)x=spots[leader].x;
    }
    // Some paths end at the mesh or behind the line. Show their
    // direction through the authored gap; no gain is predicted.
    float cross=bound(gap,-147,147);
    // Run-path distances are relative to the carrier, not the LOS.
    // Retain a downfield endpoint when the record supplies one.
    float target_y=v.y-depth;
    if(mode==0 && absf(x)>absf(cross))cross=bound(x*.91f,-147,147);
    float end=bound(mode==2?cross+x*.18f:x,-163,163);
    if(target_y<0 && mode!=2)end=bound(v.x+x,-163,163);
    else if(hole>=0&&end*cross<0)end=cross;
    // On a wide sweep, turn behind a passer under the snap, in front of
    // one in the shotgun: the same lane clears both squares.
    if(l->compact){
     // Sweep out past the last blocker, then round a single corner.
     end=bound(cross*1.2f,-176,176);
     p[n++]=(V){end,v.y+9};
    }else if(absf(cross)>70 && v.y>30){
     p[n++]=(V){v.x*.42f+cross*.3f,48};
     p[n++]=(V){cross*.62f,48};
    }else p[n++]=(V){v.x+(cross-v.x)*.54f,v.y*.76f};
    if(!l->compact)p[n++]=(V){cross,2};
    p[n++]=(V){end,target_y<0?bound(target_y,TOP+2,-24):TOP+10};
    break;
   }
   // Some receivers chip before releasing into a route.
   if(op==17&&!run&&j+1<(c.desc&15)&&b[8]==18)continue;
   if(op==17){block=1;lean=bound((b[7]-128)*dir*3.4f,-13,13);break;}
   if(op!=18)continue;
   float dist=(b[7]-64)*3.9f;
   static const float dx[]={0,.5f,.7071f,.866f,1,-1,-.7071f};
   static const float dy[]={1,.866f,.7071f,.5f,0,0,.7071f};
   if(t<=6){
    if(t==0 && j+1<(c.desc&15) && b[8]==18 && (b[12]&15)<7)dist=min(dist,72);
    float lateral=dist*dx[t]*side;
    if(t==4||t==5)lateral=bound(lateral,-72,l->compact?84:72);
    v.x+=lateral;v.y-=dist*dy[t];
    // A back releasing to the flat needs a lane below the wideout
    // buttons. Compress the diagonal before the lateral leg.
    if(n==1 && t==6 && p[0].y>30 && j+1<(c.desc&15) &&
       b[8]==18 && (b[12]&15)==5)v.y=bound(p[0].y-4,45,55);
   }else if(t==7||t==11){
    v.x+=side*(t==7?-23:l->compact?41:23);v.y+=l->compact?36:18;
   }else if(t==8&&n>1){
    // A stick's terminal chip is a settle, never a blocking crossbar.
    v.x+=side*40;
   }else if(t==9){
    // A screen: he slips out under the line and turns to the side the sign
    // names, always his own. A stored positive is the picture's left (dir).
    // The books store 33 feet both ways; the game itself reads the sign only.
    dist*=dir*.2f;
    v.y=bound(v.y+24,44,60);
    p[n++]=(V){v.x+dist*.5f,v.y};
    v.x+=dist*2;
   // Kind 10 stays a block: a back who faked a run. No pass reads him.
   }else{block=1;break;}
   // Straight out from behind the passer means past him, on the side he goes on to.
   if(n==1&&p[0].y>40&&p[0].x==0&&absf(v.x)<12&&position(cat,i)>7)
    v.x=j+1<(c.desc&15)&&((b[12]&15)==5||(b[12]&15)==6)?-20*side:20*side;
   // A back who turns upfield takes his own lane, not a teammate's.
   if((t==4||t==5)&&p[0].y>40&&j+1<(c.desc&15))for(int k=0;k<11;k++)
    if(absf(v.x-spots[k].x)<20)v.x=spots[k].x+(v.x<0?-24:24);
   v.y=bound(v.y,TOP,90);v.x=bound(v.x,-184,184);
   if(len(sub(v,p[n-1]))>=3)p[n++]=v;
  }
  if(block){
   // The deepest back's mark would hang over the card's lower edge.
   if(!run&&p[0].y>76)continue;
   p[1]=add(p[0],run?(V){lean,position(cat,i)>=8?-33:-25}:(V){0,16});
   path(l,p,2,BLOCK);
  }
  else path(l,p,n,i==hero?HOT:PASS);
 }
}
#define DEEP 0xffb278ff
#define MIDDLE 0xff4096ff
#define FLAT 0xff48d68c
// Coverage opcodes take precedence over alignment nodes and placeholder
// assignments. Count explicit non-line pressures only for the blitz badge.
static const B *assignment(Chain c){
 for(int i=(c.desc&15)-1;i>=0;i--){
  const B *b=c.nodes+8*i;
  if((b[0]>=11&&b[0]<=14)||b[0]==16)return b;
 }
 return 0;
}
int coverage(const Play *play,const B *cat){
 int man=0,zone=0,pressure=0;
 if(!play||!cat||(play->flags&0x11c0)!=0x40)return 0;
 for(int i=0;i<11;i++){
  const B *b=assignment(play->slot[i]);
  if(!b)continue;
  if(*b==13)zone++;
  else if(*b==14)man++;
  else if(position(cat,i)>=14)pressure++;
 }
 if(pressure)return 3;
 return man>=4&&man>zone?2:zone>=4&&zone>man?1:0;
}
static void oval(V center,float rx,float ry,U color){
 // Sixteen vertical slices, then the rim, above the hashes, below the drops.
 for(int rim=0;rim<=1;rim++){
  ink(rim?color:(color&0xffffff)|0x60000000);
  V a={0},b={0};
  float x=1,y=0;
  for(int j=0;j<=(rim?32:16);j++){
   V c=add(center,(V){x*rx,y*ry});
   V d=add(center,rim?(V){x*(rx+1.65f),y*(ry+1.65f)}:(V){x*rx,-y*ry});
   if(j)quad(a,b,d,c);
   a=c;b=d;
   float next=.98078528f*x-.19509032f*y;
   y=.19509032f*x+.98078528f*y;x=next;
  }
 }
}
// Where a rusher crosses the line: the gap of his own instruction (0 to 16,
// 8 over the ball; the game's table 520FE8), on the scale the men stand on.
static float gap(int lane,float m){
 int k=lane<8?8-lane:lane-8;
 return far((k+(k>7))*76.2f)*(lane<8?-m:m);
}
static void defense(const Play *play,const B *form,const B *cat,V *spots,Layout *l){
 float way[11],m=flip()&2?1:-1;
 int open=0;
 for(int i=0;i<11;i++){
  int idx=slot_for(play,form,i),kind=position(cat,i);
  const B *b=(unsigned)idx<11?assignment(play->slot[idx]):0;
  way[i]=!b?(kind==12||kind==13)?spots[i].x*.84f:999:*b<13?gap(b[7]>>3,m):999;
  open|=(!b&&way[i]<999)<<i;
 }
 // A lineman without a gap of his own leaves a blitzer's gap to him.
 for(int i=0;i<11;i++)if(open>>i&1)for(int j=0;j<11;j++)
  if(!(open>>j&1)&&absf(way[i]-way[j])<21)way[i]=way[j]+(spots[i].x<way[j]?-21:21);
 for(int layer=0;layer<3;layer++)for(int i=0;i<11;i++){
  int idx=slot_for(play,form,i);
  if((unsigned)idx>=11)continue;
  const B *b=assignment(play->slot[idx]);
  int kind=position(cat,i),op=b?*b:0;
  V p[4];p[0]=spots[i];
  float x=p[0].x;
  if(op==13){
   float dx=(b[7]-128)*m,dy=b[6]-64;
   int deep=dy>=36,wide=absf(dx)>=18;
   U col=deep?DEEP:wide?FLAT:MIDDLE;
   p[1]=(V){bound(dx*3.1f,-140,140),-bound(dy*2.86f,50,140)};
   if(!layer)oval(p[1],deep?50:40,deep?22:15,col);
   if(layer==2){
    V d=sub(p[1],p[0]);
    float length=len(d);
    if(length>5){
     p[1]=sub(p[1],scale(unit(d),min(length*.18f,14)));
     static const Tones zones[]={{0xffdbbbff,DEEP,0xff9955e3},
       {0xff91ccff,MIDDLE,0xff2478d9},{0xff98ffbb,FLAT,0xff28a766}};
     l->club=zones+(deep?0:wide?2:1);
     path(l,p,2,DROP);
    }
   }
  }else if(op==14){
   if(layer==2){
    // The nearest gap to his own column that no lineman and no rush fills.
    float target=x;
    for(int step=1,j=0;j<11&&step<40;j++){
     int k=position(cat,j);
     if(((k==12||k==13)&&absf(target-spots[j].x)<17)||absf(target-way[j])<17){
      target=x+(step&1?-step-1:step)*3;step++;j=-1;
     }
    }
    p[1]=(V){bound(target,-180,180),17};
    path(l,p,2,MAN);
   }
  }else if((kind==12||kind==13)?layer==2:op&&layer==1){
   // Everyone up front rushes his own gap. A controlled rush ends early, a
   // fast one far in the backfield. Who waits (a stunt's looper, a delayed
   // blitz) first goes sideways behind the others, then up.
   static const B reach[]={8,13,25,20,17,10,25,25};
   int front=kind==12||kind==13,n=2,mode=op?b[4]&15:2;
   int late=op&&op<13?b[4]>>4|b[5]&3:0;
   float to=way[i]<999?way[i]:x*.66f;
   V end={to,late&&front?19:reach[mode&7]};
   if(late&&front){
    p[1]=(V){x+(to-x)*.3f,p[0].y-15};
    p[2]=(V){to,p[0].y-9};n=3;
   }else if(late){p[1]=(V){to,-28};
   }else p[1]=(V){to,end.y-(front?19:33)};
   // A blitzer ends behind the line's own arrows and is set before them: his
   // head keeps its room.
   if(!front)end.y+=7;
   if(LOW<32)end.y=min(end.y,LOW);
   p[n++]=end;
   path(l,p,n,front?RUSH:BLITZ);
  }
 }
}

// Kick phases 1 and 2 never toggle FLIP (AE497, AAF32). Slot 0 is
// its own partner. A short chain or another opcode cannot define a lane.
static int fourth(const Play *play,int op){
 Chain c=play->slot[0];
 if((c.desc&15)<4||!c.nodes||c.nodes[24]!=op)return 0;
 return (c.nodes[31]<128)-(c.nodes[31]>128);
}
// The returner's own side: above 0x80 he runs to his right, the reader's right (seen in the running game, 12/23).
static int return_lane(const Play *play){return -fourth(play,0x11);}
// Use the current formation's links, not neighbouring indices or the
// last page drawn. In mode 8 retail chains can be restored at call time.
static int has_lanes(const B *book,const B *form){
 if(I(0xe5ff80)==8)return 0;
 if(book)for(int i=0;i<40;i++){
  const Play *p=((const Play*(__attribute__((fastcall)) *)(const B*,int,const B*))0xe13f0)(book,i,form);
  if(!p)break;
  const unsigned short *s=(void*)p->name;
  if(s&&(*s|32)=='r'&&((s[7]|32)=='l'||(s[7]|32)=='r')&&return_lane(p))return 1;
 }
 return 0;
}
// 2B5BA0 negates the lateral target on bit 1. 163C00 permutes
// 1<->2 and 3<->4, leaving this unanimous front unchanged.
static int punt_lane(const Play *play){
 int x=0;
 for(int i=1;i<=5;i++){
  Chain c=play->slot[i];
  if((c.desc&15)!=3||!c.nodes||c.nodes[16]!=0x10)return 0;
  if(i>1&&x!=c.nodes[23])return 0;
  x=c.nodes[23];
 }
 return ((x>128)-(x<128))*(flip()&2?-1:1);
}

// 2 means no arrow. A zero lane still draws the middle choice.
int special_lane(int t,const Play *play,const B *form,const B *book){
 if(t==1&&(!I(form)||(*(B*)I(form)|32)!='o'))return has_lanes(book,form)?return_lane(play):2;
 if(t==3&&!(play->flags&0x80000))return punt_lane(play);
 if(!t)return play->flags&0x1000?-1:fourth(play,0x18); // onside: eight men and the ball go left
 return 0;
}

// Offsets in HUD units from the projected centre, independent of possession.
// The path samples include the shared edge normals so adjacent glow strips
// join exactly. Both wings use the same samples reflected about midfield.
void kick_arrow(float y,int lane,int h,int bend){
 V a={0,(y-origin().y)*2},b={lane*92,a.y-h};
 // Cubic samples (Y biased by 64) and unit normals in hundredths.
 static const signed char corner[][4]={
  {2,-56,91,41},{6,-50,80,60},{11,-44,67,74},
  {18,-39,58,82},{25,-34,52,85},{33,-30,51,86},{41,-25,52,85},
  {49,-20,57,82},{57,-14,63,77},{65,-6,72,70},{72,2,80,60},
  {79,12,88,48},{84,24,94,35},{88,37,98,21},{91,56,100,8},
  {92,92,100,0}};
 V start=a,d=bend?(V){0,-1}:unit(sub(b,a)),x=normal(d);
 V end=sub(b,scale(d,14));
 for(int j=bend?0:15;j<=15;j++){
  const signed char *s=corner[j];
  V q=j==15?end:add(start,(V){s[0]*bend,-64-s[1]});
  V y=bend?(V){s[2]*.01f,bend*s[3]*.01f}:x;
  gold_band(a,q,x,y);
  a=q;x=y;
 }
 chevron(b,d,46,3,&gold);
 chevron(b,d,46,2,&white);
}

// Pairs of HUD offsets from the specialist. Keep a clear channel down
// the middle. The two punt wings split behind the protection.
typedef signed char S;
extern const B row_size[];
const S rows[][22]={
 {-78,0,-62,0,-46,0,-30,0,-14,0,14,0,30,0,46,0,62,0,78,0}, // kickoff
 {-81,-47,-64,-47,-28,-47,-11,-47,6,-47,23,-47,40,-47,57,-47,74,-47},
 {-80,-50,-40,-50,-27,-50,-14,-50,14,-50,27,-50,40,-50,80,-50,-22,-27,22,-27},
 {-81,-47,-65,-47,-29,-47,-14,-47,1,-47,16,-47,31,-47,46,-47,61,-47,76,-47},
 {-66,-27,-51,-32,-36,-32,-21,-32,-8,-32,9,-32,23,-32,38,-32,53,-27},
 {-72,-35,-54,-35,-36,-35,-24,-35,-12,-35,0,-35,12,-35,24,-35,36,-35,54,-35,72,-35},
 {-80,-47,-65,-47,-50,-47,-35,-47,-20,-47,20,-47,35,-47,50,-47,65,-47,80,-47}
};
// The game aims each pane's camera at the ball: snapper, line and hashes are
// in the middle by themselves. The return units' uneven rows need a small
// step so that the line of men is centred. F is 144BA0's own frame.
void aim(const U *f){
 const B *form=(const B*)f[7];
 const Play *play=(const Play*)f[8];
 float step=F(0xbd7120);
 int t=form?(form[5]&63)-8:0;
 if(!step||!form)return;
 if(!play&&t<0&&f[11]&&F(0xbd7290)-F(0xbd7280)>400){
  // Offense, formation page: the line of scrimmage stands higher, so that
  // quarterback, fullback and tailback find room behind each other.
  F(0xbd70a4)+=(F(0xbd7284)+22.5f-origin().y)*F(0xbd7094)/F(0xbd7144);
 }else if(play&&(t==1||t==3)&&!(play->flags&0x80000)){
  int lane=special_lane(t,play,form,(const B*)f[5]);
  const S *row=rows[!(lane&1)?6:t];
  int a=0,b=0;
  for(int i=0;i<row_size[t];i++){int x=row[2*i];if(x<a)a=x;if(x>b)b=x;}
  F(0xbd70a0)-=(lane==1?-a-b:a+b)*.5f*F(0xbd7070)/step;
 }else return;
 ((void(__attribute__((fastcall)) *)(U))0x2b510)(0xbd7030);
 ((void(__attribute__((fastcall)) *)(U))0x2ac80)(0xbd7030);
}
void render(const B *cat,const B *form,const Play *play,int off,const B *team,const B **roster){
 V p[11];
 Layout l; spots(p,cat,form,off);l.count=0;l.men=p;l.club=palette(team);l.compact=(form[5]&63)>=8;
 for(int i=0;i<11;i++){
  int kind=position(cat,i);
  int skill=off&&kind>=8&&kind<=11;
  float margin=skill?14:12.5f;
  if(!roster||(roster[i]&&(roster[i][83]&1))){
   margin=min(skill?30:22.5f,clearance(p,i,roster,1));
  }
  l.clear[i]=margin;
 }
 if(off)offense(play,form,cat,p,&l);else defense(play,form,cat,p,&l);
 tips(&l);
}

// Popup context 1C0DA2. Only ask the streaming cache for numeric TXTRs.
// 42FF0 checks availability, 449E0 returns a resident entry or enqueues
// the read (443D0 -> 442F0). A pending entry returns zero. Never resolve
// "nophoto", wait for the queue or retain a binding across resource ticks.
typedef struct { U key,tick,texture,alpha; } Fade;
typedef U (__attribute__((fastcall)) *Lookup)(U,U,const unsigned short *);
static U picture(U id){
 unsigned short name[7];
 int n=id>=10000?5:4;
 name[n]=0;
 while(n){name[--n]='0'+id%10;id/=10;}
 if(!((Lookup)0x42ff0)(0xe85868,0x52545854,name))return 0;
 return ((Lookup)0x449e0)(0xe85868,0x52545854,name);
}
Fade *select_head(Fade *cache,U *frame){
 const Play *play=(const Play*)frame[8];
 const B *cat=(const B*)frame[6],*form=(const B*)frame[7];
 const B **roster=(const B**)frame[9];
 if(!cache||!play||!cat||!form||!roster||frame[10]==2)return 0;
 int i=-1;
 if(frame[11]){
  if(play->flags&0x11c0)return 0;
  i=((int(__attribute__((fastcall)) *)(const Play*))0x1a8de0)(play);
 }else{
  if((play->flags&0x11c0)!=0x40)return 0;
  for(int j=0;j<11;j++){
   const B *b=assignment(play->slot[j]);
   if(position(cat,j)<14||!b||*b==13||*b==14)continue;
   if(i>=0)return 0;
   i=j;
  }
 }
 if((unsigned)i>=11)return 0;
 i=((int(__attribute__((fastcall)) *)(const Play*,const B*,int,int))0x163c00)(play,form,frame[12],i);
 if((unsigned)i>=11||!roster[i])return 0;
 U id=*(const unsigned short*)(roster[i]+6);
 if(id==65535)return 0;
 // A clipped original may still be useful on its original Player Card.
 // Hide only its menu bust. No portrait-cache request for these IDs.
 extern const unsigned short unframed[24];
 for(int j=0;j<24&&unframed[j]<=id;j++)if(unframed[j]==id)return 0;
 U tick=I(0xb09574);
 // One shared native cache has three slots, even with two controllers.
 // Do not evict a portrait already submitted by the other pane this tick.
 int used=0;
 Fade *f=cache;
 for(int j=0;j<6;j++){
  Fade *entry=cache+j;
  if(entry->key && entry->tick==tick)used++;
  if(entry->key==id+1 && entry->tick==tick)return entry->texture?entry:0;
  if(f->key==id+1)continue;
  if(entry->key==id+1){f=entry;continue;}
  if(!entry->key||tick-entry->tick>tick-f->tick)f=entry;
 }
 if(used>=3)return 0;
 U tx=picture(id);
 if(f->key!=id+1||tick-f->tick!=1||!tx||f->texture!=tx)f->alpha=0;
 f->key=id+1;f->tick=tick;f->texture=tx;
 if(!tx)return 0;
 f->alpha=f->alpha<224?f->alpha+32:255;
 return f;
}
