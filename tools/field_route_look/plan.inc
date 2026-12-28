#define PLAN __attribute__((section(".plan"),noinline))
#define SLOT R(0xbdfc5c)
#define HERO R(0xbd9400)
#define OFF R(0xbdfc14)
#define SIGN (*(signed char*)0xbdfbe0)
#define BALL point((Pen*)0xbdfbf0)
#define PLAY R(0xbdfc1c)
#define RUN (!(R(PLAY+4)&0x2000))
#define YD 91.44f
typedef unsigned char Byte;
typedef struct {V p; float x,z;} Box;
typedef struct { U desc; Byte *nodes; } Chain;
typedef struct {
 Path *active;
 struct {int n; Segment seg[22];} last;
 U hero, color, play, next;
 V feet[11]; Box box[45];
 int nt; struct {V at, last;} prev[11];
 int napex; V apex[11];
 int nh; Head head[12];
 U tone[3];
} Frame;
_Static_assert(sizeof(Frame)<=2048,"scratch");
#define frame (*(Frame*)scratch)

// Convert the menu's signed hole, follow and sweep to field coordinates.
// One formation yard at .19 px/cm. Run deltas use feet, relative to
// the carrier. Never extend an already downfield target.
static PLAN int lane(Segment *s,Chain *chain){
 int hole=-1;
 for(int j=0;j<(chain->desc&15);j++){
  Byte *b=chain->nodes+j*8;
  // A final hole with no path operand (fullback counter) still
  // identifies the gap. There is no displacement to apply to it.
  if(*b==22){
   hole=b[7]>>4;
   if(j+1!=(chain->desc&15) || hole<1 || hole>8)continue;
  }else if(*b!=21 && *b!=9 && *b!=24)continue;
  int mode=*b==21?b[5]>>6:0;
  float dir=(R(0xbdfc10)&2)?-SIGN:SIGN;
  V p=s->a,ball=BALL;
  float x=*b==22?0:(b[7]-128)*dir*(4.7f/.19f);
  float cross=hole>0&&hole<9?(4.5f-hole)*(29/.19f)*dir:x;
  if(mode==2 && (b[4]>>4)<11){
   U leader=((int(__attribute__((fastcall)) *)(U,U,U,int))0x163c00)(PLAY,R(0xbdfc20),R(0xbdfc10),b[4]>>4);
   if(leader<SLOT)x=frame.feet[leader].x-ball.x;
  }
  if(!mode && absf(x)>absf(cross))cross=x*.91f;
  cross=clamp(cross,-147/.19f,147/.19f);
  float finish=mode==2?cross+.18f*x:x;
  float depth=(p.z-ball.z)*SIGN+(b[6]-64)*30.48f;
  if(depth>0 && mode!=2)finish=p.x-ball.x+(b[7]-128)*dir*30.48f;
  else if((finish-cross)*cross<0)finish=cross;
  float z=SIGN*(depth>0?depth:4.95f*YD);
  V gap={ball.x+cross,ball.z};
  V mid={p.x+.64f*(gap.x-p.x),ball.z+.64f*(p.z-ball.z)};
  s[0]=(Segment){p,mid,LANE};
  s[1]=(Segment){mid,gap,LANE};
  s[2]=(Segment){gap,{ball.x+finish,ball.z+z},LANE};
  if(*b==22){s->b=gap;s[1]=s[2];return 2;}
  if(depth>0)s[0].type=s[1].type=s[2].type=RECORDED;
  return 3;
 }
 return 0;
}

// Move the back into the nearest open seam. Only change the release
// when a deep back is running straight at the centre.
static PLAN void release(Segment *s,int n){
 V p=s->a,ball=BALL;
 if((p.z-ball.z)*SIGN>-3*YD || absf(p.x-ball.x)>YD || n<2)return;
 float x=s->b.x-ball.x;
 if(absf(x)>YD || (s->b.z-p.z)*SIGN<2*YD)return;
 float seam=ball.x+(x>0?-1:1)*.9f*YD;
 s->b.x=seam;
 s->b.z=p.z+SIGN*1.65f*YD;
 for(int i=1;i<n;i++){
  s[i].a=s[i-1].b;
  if(absf(s[i].b.x-ball.x)>YD)break;
  s[i].b.x=seam;
 }
}

// Separate the legs of the return. Merge the native two-centimetre
// heading cue into the last leg. A deeper crown leaves room to turn.
static PLAN int hook(Segment *s,int n){
 Segment *t=s+n-1;
 if(n>2 && len(sub(t->b,t->a))<3 && t->b.x==t->a.x){
  t[-1].b=t->b;t--;n--;
 }
 V d=sub(t->b,t->a);
 if(n<2 || d.z*SIGN>=0 || t[-1].b.z*SIGN<BALL.z*SIGN)return n;
 float dx=d.x;
 if(n>2 && dx==0 && t[-1].a.z==t->a.z){
  dx=t->a.x-t[-1].a.x;
  float x=t[-1].a.x+(dx>0?1:-1)*2.26f*YD;
  t[-1].a.z+=SIGN*3.05f*YD;
  t[-2].b=t[-1].a;
  t->a=t[-1].b=(V){x,t[-1].a.z};
  t->b.x=x;
 }else if(absf(dx)>1 && absf(dx)<1.6f*YD && n<40){
  V endpt={t->a.x+(dx>0?1:-1)*min(1.66f*YD,absf(dx)+YD),t->b.z};
  t[-1].b.z+=SIGN*2*YD;
  t->a=t[-1].b;
  t->b=(V){endpt.x,t[-1].b.z};
  t[1]=(Segment){t->b,endpt,LINE};n++;
 }
 return n;
}

// Menu op 18 distances are feet along a leg. The world walker
// sometimes supplies a ten-foot stub in place of that last leg.
static PLAN int assignment(Segment *s,int n,Byte *b){
 Segment *t=s+n-1;
 int k=b[4]&15;
 V d=sub(t->b,t->a),p=s->a;
 float depth=(t->a.z-BALL.z)*SIGN;
 // A curve followed by another break has an extra 2 cm pointing
 // cue. Treat the intermediate curl as the menu's lateral chip.
 if(n>=6 && len(sub(t[-1].b,t[-1].a))<3 && t[-3].a.z==t[-3].b.z){
  V a=t[-4].a;
  V corner={t->a.x,a.z+SIGN*YD};
  if(!k)corner.z=a.z;
  else if(k==5)corner.z=a.z+SIGN*2*YD;
  t[-5].b=a;
  t[-4]=(Segment){a,corner,LINE};
  t[-3]=(Segment){corner,add(corner,d),LINE};
  n-=3;t-=3;depth=(corner.z-BALL.z)*SIGN;
 }
 if(!k && b[7]>74 && !d.x && depth<22*YD){
  t->b.z=t->a.z+SIGN*min((b[7]-64)*30.48f,22*YD-depth);
  // On a short seam after a diagonal release, use the panel's
  // 3.9 units/foot and map the top of its 88-unit box to 22 yd.
  if(n==2 && b[7]==94 && depth<2*YD && s->a.x!=s->b.x){
   float y=8+clamp((BALL.z-p.z)*SIGN*.052f,0,46);
   float advance=(s->b.z-p.z)*SIGN*3.9f/30.48f;
   t->b.z=BALL.z+SIGN*min(88,advance+117-y)*(YD/4);
  }
 }else if((k<=3 || k==6) && b[7]>=88 && depth>=5*YD && depth<22*YD && d.z*SIGN>0){
  float l=min((b[7]-64)*30.48f/len(d),(22*YD-depth)/(d.z*SIGN));
  t->b=add(t->a,scale(d,l));
 }else if(k==4 && n>1 && absf(t->b.z-BALL.z)<3*YD && absf(d.x)>8*YD){
  t->a.z=t->b.z=BALL.z+SIGN*(SLOT<8?4:6)*YD;
  t[-1].b=t->a;
 }else if(n>=3 && !d.z && !t[-1].type && t[-1].a.z==t->a.z && (t->a.x-t[-1].a.x)*d.x<0){
  t->a.z=t[-1].b.z+=SIGN*1.7f*YD;
  t->b.z=t->a.z;
 }else if((k==9 && absf(p.z-BALL.z)<3*YD) || len(sub(t->b,p))<3*YD){
  // Give the swing space under the line. Retain its lateral sign,
  // even when an inside receiver breaks toward the ball.
  float side=t->b.x<p.x?-1:1;
  V end={p.x+side*4.8f*YD,p.z-SIGN*2.35f*YD};
  if(n==1){s->b=end;return 1;}
  s->b=(V){p.x+side*1.5f*YD,end.z};
  s[1]=(Segment){s->b,end,LINE};
  return 2;
 }
 return n;
}
