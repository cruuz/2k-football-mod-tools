// USA Xbox. HUD units are half the reference pixel size. Only stack locals.
#include "../ui_look/band_colors.h"

typedef unsigned U;
typedef unsigned short W;
typedef const W *Text;
typedef struct { U descriptor, focus; } Frame;
typedef struct { Frame frames[32]; U depth, dt, changed; U *state; } Menu;
typedef struct { U unused, source, hidden, disabled, data[6]; Text text; } Row;
typedef struct { Text text; U id; } Answer;
typedef struct { U closed, style, align; Text text; Answer *answers; U selected, callback, cancel; } Question;
typedef struct { float x,y,z; } Point;
typedef struct { float scale, max; U color, align, slot; float width; U keep_case; float center; } Style;
#define V(a) (*(volatile U *)(a))
#define FAST __attribute__((fastcall))
#define WHITE 0xfffcfcfc
#define MUTED 0xffced3da
#define INK 0xff0e0e10
#define DIM 0xff7a7f87
#define PAPER 0xfffafafa
#define HOME 0xb30864
#define AWAY 0xb30a58
#define ROOT 0x4e9078
#define END 0x4e935c          // "End Of Game": rematch, statistics, exit
#define CHALLENGE 0x52dc20    // the reasons, opened from the pause list
#define DRILL 0x509844        // Basic Training's own pause
#define DRILL_END 0x509a04    // the same page after a drill
#define DRILLS 0x509710       // "Basic Training", the list of drills: its title fits the small panel
static int drill(U d){return d-DRILL<=DRILL_END-DRILL;}      // no other page of ours lies between the two
static int first(U d){return d==ROOT || d==END || drill(d);}
extern const U wide;
extern void write_label(const Point*,Text,const Style*);
extern void crest(U,float,float,float,float);
typedef U (FAST *Lookup)(U,U,U);
typedef void (FAST *Gradient)(U,U,float,float,float,float,float,U,U);
typedef void (FAST *Backdrop)(Menu*,U);
typedef U (FAST *Color)(U);

static U scene(void){
 U s=V(0xa95528);
 return s && V(s-160)==0x35525053 && V(s-156)==16512 ? s : 0;
}
// The regular backdrop hook at 6c096 moves all score quads to PAUSE_TOP.
// For pause panels with a live SPR5 bar, call the same background and
// native HUD draw here, without that displacement or any owner writes.
void FAST backdrop(Menu *m){
 U desc=m->frames[m->depth].descriptor;
 U s=scene();
 if(!s || (int)V(0xa83a14)<=0 || V(0xa83f14)!=1 ||
    V(s+16512-256)!=0x35525053 || V(0x6c097)==0xffffff35){
  ((Backdrop)0xf2810)(m,0);
  return;
 }
 ((Backdrop)0x6bfd0)(m,V(desc+40)&15);
 // SIMULATE TO END (6EE97 sets this word, a new game clears it) leaves the
 // live score and clock where play stopped. Do not show that bar as a result.
 if(desc==END && V(0xa83a20))return;
 U old=V(0xa95524);
 V(0xa95524)=1;
 ((void (*)(void))0xfc360)();
 V(0xa95524)=old;
}

static U plate(U team){
 U s=scene();
 if(s && team && V(team+0x10c)){
  U table=s+0x3f74+V(s+0x3f98);
  U size=V(s+0x3f98),kind=V(team+0x128);
  if(kind==4)kind=0;
  if(size>=12 && size<=16384 && V(table)==0x35544e54 &&
     V(table+4)<=52 && V(table+8)>=16544 &&
     V(table+8)==16512+size-12-20*V(table+4)){
   U p=s-256+V(table+8);
   for(U i=0;i<V(table+4);i++,p+=20)
    if(V(p)==V(V(team+0x10c)) && V(p+4)==kind)return V(p+16)|0xff000000;
  }
 }
 return team && V(team+0x10c)?((Color)0x6b5b0)(team):0xff405777;
}
static void box(float x,float y,float w,float h,U top,U bottom){
 ((Gradient)0x69880)(top,top,x,y,30,w,h,bottom,bottom);
}
static void label(float x,float cy,Text text,float size,float room,U color,U align,U keep_case){
 U button=*text=='|' && align==3;
 Point p={x,cy,20};
 Style style={size,room,color,align,button?0:7,button?1:.78f,keep_case,button?12:17};
 write_label(&p,text,&style);
}
static void type(float x,float cy,Text text,float size,float room,U color,U align){
 label(x,cy,text,size,room,color,align,0);
}
static U pad(void){
 U p=V(0xb35058);
 return p<8?p:0;
}
static U side(void){return V(0xe5fe88+28*pad());}
static U dim(U c,U n){
 U value=0xff000000;
 for(int i=0;i<24;i+=8)value|=((((c>>i)&255)*n)>>8)<<i;
 return value;
}
extern void strip(U *);
static void end(void){((void(*)(void))0x2ca00)();}
static void point(float x,float y,U c){
 float p[]={x,y,30,1};
 ((void(FAST *)(U))0x2cbe0)(c);
 ((void(FAST *)(float*))0x2ca70)(p);
}
// Coordinates in HUD units, relative to (213,32) at 1706x960.
#define LIMIT 10
typedef struct { float l,r,top,split,footer; } Glass;
typedef struct { Row *rows[32]; U n,focus; } List;
static const signed char arc[]={0,38,71,92,100};

static U band(U c){
 // Keep black clubs distinct from the glass. Limit weighted channel
 // squares (a conservative approximation of linear-light brightness).
 U r=c>>16&255,g=c>>8&255,b=c&255;
 if(r+g+b<120)c+=0x24272d;
 for(;;){
  r=c>>16&255;g=c>>8&255;b=c&255;
  if(213*r*r+715*g*g+72*b*b<=109*109*1000)return c|0xff000000;
  c=dim(c,240);
 }
}
// Kinds 0 and 4 share the NFL art. Other clubs keep the native fallback.
static U club_code(U team){
 if(team && !(V(team+0x128)&~4u)){
  Text code=(Text)V(team+0x10c);
  if(code && (U)(code[0]-'0')<10 && (U)(code[1]-'0')<10){
   U n=10*(code[0]-'0')+code[1]-'0';
   if(n<sizeof(band_colors)/sizeof(*band_colors) && band_colors[n])return n;
  }
 }
 return ~0u;
}
static void rounded(float l,float r,float y,float h,float radius,U c){
 U mat[40];
 strip(mat);
 for(int i=0;i<10;i++){
  int k=i<5?i:9-i;
  float dx=radius*(1-.01f*arc[k]),dy=radius*(1-.01f*arc[4-k]);
  float v=i<5?y+dy:y+h-dy;
  point(l+dx,v,c);
  point(r-dx,v,c);
 }
 end();
}
static void logo(U club,float x,float y,float size){
 U texture=((Lookup)0x449e0)(club==1?0xe85928:0xe85940,0x52545854,0xe85934);
 if(texture)crest(texture,x-size,x+size,y-size,y+size);
 else type(x,y,club==1?u"HOME":u"AWAY",.35f,size*2,WHITE,3);
}
static Glass begin(U rows,U compact,Text title){
 float l=wide?10:44,s=wide?216.667f:234,r=compact?l+206.5f:640-l;
 if(compact)s=r-1.5f;
 // Pin the rim at pixel 254. Shift all contents up 99 px together.
 // Eight rows end at 707, ten at 791 (24 px clear of the scorebar).
 const float rim=111,y=110.5f,top=y+26;
 if(rows<8)rows=8;
 if(rows>LIMIT)rows=LIMIT;
 float footer=top+10+21*rows,endY=footer+23;
 Glass g={l,r,top,s,footer};
 U club=side(),team=club==1?HOME:club==2?AWAY:0;
 U code=club_code(team),mat[40];
 U tint=code==~0u?band(plate(team)):band_colors[code];
 rounded(l,r,rim,endY-rim,3.5f,0xff060608);
 for(int pass=0;pass<3;pass++){
  int foot=pass==2;
  strip(mat);
  for(int i=0;i<6;i++){
   int k=foot?5-i:i;
   float dx=k==5?0:2-.02f*arc[k],v=k==5?0:2-.02f*arc[4-k];
   float ty=foot?(k==5?footer:endY-1.5f-v):(k==5?top:y+1.5f+v);
   U c=pass?tint:(k==5?0xff08080a:0xff222226);
   point(l+1.5f+dx,ty,c);
   point(pass==1?(compact?r-30:l+215):r-1.5f-dx,ty,pass==1?c&0xffffff:c);
  }
  end();
 }
 box(l+1.5f,top,r-l-3,footer-top,0xff1b1e22,0xff0d0f12);
 if(!compact){
  box(l+1.5f,top,s-l-1.5f,footer-top,0xff0e1013,0xff08090b);
  box(s,top,1,footer-top,0xff464a51,0xff464a51);
 }
 strip(mat);
 for(int j=0;j<=20;j++){
  int k=j%20,corner=k/5,i=k%5;
  int right=corner==1||corner==2,bottom=corner>=2;
  float ox=right?r-3.5f:l+3.5f,oy=bottom?endY-3.5f:rim+3.5f;
  float nx=(right?1:-1)*arc[corner&1?i:4-i];
  float ny=(bottom?1:-1)*arc[corner&1?4-i:i];
  U color=bottom?0xff595a5c:0xffc1c3c6;
  point(ox+.025f*nx,oy+.025f*ny,color);
  point(ox+.035f*nx,oy+.035f*ny,color);
 }
 end();
 if(team)logo(club,l+24,y+13.5f,11.5f);
 float x=l+(team?46:14);
 U port=pad()&3;
 type(x,y+13.5f,title,.7f,r-x-(port?75:10),WHITE,1);
 if(port){
  W player[]=u"PLAYER 1";player[7]+=port;
  type(r-10,y+13.5f,player,.4f,62,MUTED,2);
 }
 return g;
}
static void help(const Glass *g,int root,int back,int change,int challenge){
 float x=g->l+17,y=g->footer+11;
 if(change){
  type(x,y,u"|CIRCLE|",.64f,24,WHITE,3);
  type(x+13,y,u"BACK",.45f,48,WHITE,1);
  type(x+76,y,u"< >  CHANGE",.45f,96,WHITE,1);
  return;
 }
 type(x,y,u"|CROSS|",.64f,24,WHITE,3);
 type(x+13,y,challenge?u"CHALLENGE":u"SELECT",.45f,79,WHITE,1);
 if(challenge)x+=26;
 if(back){
  type(x+80.5f,y,u"|CIRCLE|",.64f,24,WHITE,3);
  type(x+93.5f,y,root?u"RESUME":u"BACK",.45f,g->r-x-99,WHITE,1);
 }

}
static W *number(W *s,int n){
 if(n<0){*s++='-';n=-n;}
 if(n>=10)s=number(s,n/10);
 *s++='0'+n%10;
 *s=0;
 return s;
}
static U row(float l,float r,float y,Text name,int selected,int disabled,int parent,float reserve){
 if(selected)rounded(l+4.5f,r-4.5f,y+1,19,2,parent?0xff3a3e45:PAPER);
 U color=disabled?DIM:selected?(parent?WHITE:INK):parent?0xffa8adb5:WHITE;
 // FONT 7's Q extends below the other capitals on the Quit row.
 float cy=y+10.5f;
 if((name[0]|32)=='q' && (name[1]|32)=='u' && (name[2]|32)=='i' &&
    (name[3]|32)=='t' && !name[4])cy-=.8f;
 type(l+14,cy,name,.5f,r-l-28-reserve,color,1);
 return color;
}
static int practice(void){return V(0xe5ff80)<=2;}
static int absent(Row *r){
 U id=V(r->source+4);
 return practice() && r->disabled &&
        (id==0xe62540 || id==0xe62550 || id==0xe6256c || id==0xe62588);
}
// Disabled rows are focusable in retail. Make the native cursor skip
// permanently absent practice actions before it consumes a direction.
void filter_input(Menu *m){
 Row *r=(Row*)(m->state+4);
 if(practice())for(U i=0;i<m->state[2] && i<32;i++)if(absent(r+i))r[i].hidden=1;
}
static List visible(U *state,U focus,int root){
 List list;
 list.n=list.focus=0;
 Row *r=(Row*)(state+4);
 for(U i=0;i<state[2] && i<32;i++,r++){
  if(r->hidden || (root && absent(r)))continue;
  if(i==focus)list.focus=list.n;
  list.rows[list.n++]=r;
 }
 return list;
}
typedef struct { U head[4]; Row rows[32]; U unused,pad; } Scratch;
// Only the current page has a row buffer. Rebuild the parent from its
// live list on the stack. A null descriptor swallows row notifications
// (6E4E0), leaving the actual menu and its event handlers untouched.
static List parent(Menu *m,Scratch *tmp){
 Menu copy;
 U depth=m->depth;
 while(depth && !first(m->frames[depth].descriptor))depth--;
 U top=m->frames[depth].descriptor;
 U focus=m->frames[depth].focus;
 if(depth==m->depth)return visible(m->state,focus,1);
 copy.state=tmp->head;
 copy.depth=copy.frames[0].descriptor=0;
 tmp->pad=pad();
 U src=V((first(top)?top:ROOT)+16),n=0;
 for(;n<32 && V(src)!=3;n++,src+=52){
  Row *r=tmp->rows+n;
  r->source=src;r->text=(Text)V(src+4);
  r->hidden=r->disabled=0;
 }
 tmp->head[2]=n;
 if(top==END)return visible(tmp->head,focus,1);
 // Replay availability temporarily selects the live replay context.
 U replay=V(0xa9c220);
 ((void(FAST *)(Menu*))0x6f070)(&copy);
 V(0xa9c220)=replay;
 return visible(tmp->head,focus,1);
}
static U viewport(U n,U focus,float right,float top){
 if(n<=LIMIT)return 0;
 U first=focus>5?focus-5:0;
 if(first>n-LIMIT)first=n-LIMIT;
 float unit=21.f*LIMIT/n;
 box(right-3,top+5+unit*first,1.5f,unit*LIMIT,MUTED,MUTED);
 return first;
}
static void menu(const Glass *g,List *list,int left,int inactive){
 float l=left?g->l+1.5f:g->split+1,r=left?g->split:g->r-1.5f;
 U first=viewport(list->n,list->focus,r,g->top);
 U stats=side()==1?V(0xe5fc28):side()==2?V(0xe5fc68):0;
 for(U i=first;i<list->n && i<first+LIMIT;i++){
  Row *item=list->rows[i];
  U id=V(item->source+4);
  Text name=item->text,v=0;
  W buf[12];
  if(left){
   int challenge=id==0xe62550 || id==0xe6256c || id==0xe62588;
   if(challenge)name=u"CHALLENGE";
   if(!item->disabled && stats && (challenge || id==0xe62540)){
    number(buf,V(stats+(challenge?8:4)));v=buf;
   }
  }else if(!item->disabled){
   if(id==0xe7e038){name=u"CAMERA";v=((Text(*)(void))0x2c66c0)();}
   if(id==0xe7def0)v=((Text(*)(void))0x14c420)();
  }
  float y=g->top+5+(i-first)*21;
  U c=row(l,r,y,name,i==list->focus,item->disabled,inactive,v?(left?26:160):0);
  if(v)type(r-14,y+10.5f,v,.5f,left?24:150,c,2);
 }
}

// Bank zero, same IDs and entry point as retail Box Score (3636B0).
// CA4C0 silently returns null on a stale team binding. Reject the pair
// instead of converting that failure into a plausible pair of zeroes.
static float stat(int home,U id,U period){
 return ((float(FAST *)(U,U,U))0xcb2d0)(home?HOME:AWAY,id,period);
}
// After the whistle the head of the table is the final score. Statistic 5B
// holds it for played and simulated games alike; the live score does not know
// the simulated points. Period 5 is overtime, and only overtime ends level.
static void statistics(const Glass *g,int final){
 static const Text titles[]={u"TOTAL YARDS",u"PASSING",u"RUSHING",u"FIRST DOWNS",
                             u"3RD DOWN",u"TURNOVERS",u"POSSESSION"};
 static const unsigned char ids[]={0xd0,0x4c,0x50,0xe,0x53,0x42,0x5f,0x27};
 if(V(0xb72a50)!=HOME || V(0xb72a54)!=AWAY ||
    !V(0xb72a58) || !V(0xb72a5c) || V(0xb72a58)==V(0xb72a5c))return;
 float a=g->split+1,b=g->r-1.5f,m=(a+b)/2;
 float x[]={a+60,b-60};
 int v[2][8];
 U mask=127;
 if((int)V(0xe53800)>=0 && !V(0xe6028c))mask&=~64;
 for(int j=0;j<2;j++){
  for(int i=0;i<8;i++){
   if(i==6 && !(mask&64))continue;
   float value=stat(j,ids[i],0);
   if(!(value>= (i<3?-99999:0) && value<=99999)){
    mask&=~(1<<(i==7?4:i));continue;
   }
   v[j][i]=(int)value;
  }
  if((mask&16) && v[j][4]>v[j][7])mask&=~16;
 }
 // Until its first play is logged the game counts from 0:00 of the first
 // quarter. A situation, a Moment and the 2-Minute Drill start later than
 // that: only what each team's book holds by then is true.
 if(!(V(0xe53804) | (V(0xe5ff80)^8))){v[0][6]=V(V(0xb72a5c)+0x274);v[1][6]=V(V(0xb72a58)+0x274);}
 if(!mask)return;
 for(int j=0;j<2;j++)logo(2-j,x[j],g->top+19,17);
 Text title=u"TEAM STATS";
 if(final){
  int points[2],extra=0;
  for(int j=0;j<2;j++){
   W buf[12];
   points[j]=(int)stat(j,0x5b,0);
   if(stat(j,0x5b,5)>0)extra=1;
   number(buf,points[j]);
   type(j?b-120:a+120,g->top+19,buf,1.15f,64,WHITE,3);
  }
  title=extra || points[0]==points[1]?u"FINAL/OT":u"FINAL";
 }
 type(m,g->top+19,title,final?.6f:.45f,b-a-(final?310:220),final?WHITE:MUTED,3);
 int n=0;
 for(U k=mask;k;k&=k-1)n++;
 float y=g->top+36,h=(g->footer-5-y)/n;
 int stripe=1;
 for(int i=0;i<7;i++)if(mask>>i&1){
  if(stripe)rounded(a+7,b-7,y,h,1.5f,0x0cffffff);
  stripe=!stripe;
  type(m,y+h/2,titles[i],.4f,b-a-220,MUTED,3);
  for(int j=0;j<2;j++){
   W buf[16],*p;
   int k=v[j][i];
   if(i==6){
    p=number(buf,k/60);*p++=':';
    if(k%60<10)*p++='0';
    number(p,k%60);
   }else{
    p=number(buf,k);
    if(i==4){*p++='-';number(p,v[j][7]);}
   }
   type(x[j],y+h/2,buf,.6f,98,WHITE,3);
  }
  y+=h;
 }
}
void panel(Menu *m){
 if(m->state[0xa88/4])return;
 Frame f=m->frames[m->depth];
 int root=first(f.descriptor);
 Scratch tmp;
 List left=parent(m,&tmp),right=visible(m->state,f.focus,root);
 U n=left.n>right.n?left.n:right.n;
 // Basic Training's two pages stand alone, like the pause in practice.
 int training=drill(f.descriptor),alone=training || (root && practice());
 Glass g=begin(n,alone,f.descriptor==0x4e8d70?u"QUIT":f.descriptor==CHALLENGE?u"CHALLENGE":
               (Text)V(training?DRILLS:f.descriptor));
 menu(&g,&left,1,!root);
 if(!root)menu(&g,&right,0,0);
 else if(!alone)statistics(&g,f.descriptor==END);
 // Bit 4: B leaves the page. Not after the whistle, not in Basic Training.
 help(&g,root,V(f.descriptor+40)&16,0,f.descriptor==CHALLENGE);
}
// Preserve explicit breaks. Break long words only when a whole line has
// no whitespace. The FONT pass fits each line independently.
static Text line(Text s,W *out){
 int n=0,space=0;
 while(*s==' ')s++;
 while(s[n] && s[n]!='\n' && s[n]!='\r' && n<44){
  if(s[n]==' ')space=n;
  n++;
 }
 if(n==44 && s[n] && s[n]>' ' && space)n=space;
 for(int i=0;i<n;i++)out[i]=s[i];
 out[n]=0;
 s+=n;
 while(*s==' ')s++;
 if(*s=='\r')s++;
 if(*s=='\n')s++;
 return s;
}
void question(Question *q,Menu *m){
 U lines=0,answers=0;
 W buf[45];
 Text text=q->text;
 for(Text s=text;s && *s;) {s=line(s,buf);lines++;}
 if(q->answers)while(q->answers[answers].text)answers++;
 int quit=text==(Text)0xe62778;
 Text title=q->answers==(Answer*)0x5090e8?u"TIMEOUT":
            q->answers==(Answer*)0x5042e4 || q->answers==(Answer*)0x5042d4?u"CHALLENGE":
            quit?u"QUIT GAME":text==(Text)0xe62870?u"REMATCH":
            text==(Text)0xe62988?u"SIMULATE TO END":
            text==(Text)0xe71568?u"CHEATS":u"CONFIRM";
 Text subject=quit?u"LEAVE THIS GAME?":text==(Text)0xe62870?u"PLAY AGAIN?":
              text==(Text)0xe62988?u"SIMULATE TO END?":
              q->answers==(Answer*)0x5090e8?u"CALL TIMEOUT?":
              q->answers==(Answer*)0x5042e4?u"CHALLENGE THIS PLAY?":
              q->answers==(Answer*)0x5042d4?u"CHALLENGE UNAVAILABLE":u"CONTINUE?";
 Scratch tmp;
 List left=parent(m,&tmp);
 U n=answers+(lines*14+76)/21;
 Glass g=begin(left.n>n?left.n:n,0,title);
 menu(&g,&left,1,1);
 float x=g.split+19,w=g.r-18-x,y=g.top+47,ay=g.footer-8-answers*21;
 float pitch=lines && lines*14>ay-y-4?(ay-y-4)/lines:14;
 type(x,g.top+29,subject,.75f,w,WHITE,1);
 while(text && *text){
  text=line(text,buf);
  if(*buf)label(x,y+pitch*.5f,buf,pitch*(.45f/14),w,MUTED,1,1);
  y+=pitch;
 }
 for(U i=0;i<answers;i++){
  Text name=q->answers[i].text;
  if(quit && q->answers==(Answer*)0x504324)name=q->answers[i].id==3?u"NO, KEEP PLAYING":u"YES, QUIT";
  row(g.split+1,g.r-1.5f,ay+21*i,name,i==q->selected,0,0,0);
 }
 help(&g,0,q->cancel,0,0);
}
// Option cells are bound by 27C080 after the native per-row filters run.
// Read exactly the same row pointer and cursor as the change handler.
typedef struct {
 U kind;
 Text label;
 U unused;
 float (*high)(void),(*low)(void),(*current)(void);
 U right,left;
 Text (*value)(void);
} Setting;

static void arrows(float x,float cy,float width,U color){
 U material[40];
 for(int i=0;i<2;i++){
  float tip=x+(i?width:0),base=tip+(i?-4:4);
  strip(material);
  point(base,cy+(i?-4:4),color);
  point(tip,cy,color);
  point(base,cy+(i?4:-4),color);
  end();
 }
}
static void value(const Glass *g,float y,Setting *s,int active){
 float endx=g->r-15.5f;
 U c=active?INK:WHITE;
 arrows(endx-103,y,103,c);
 if(s->kind!=4){
  type(endx-10,y,s->value(),.5f,83,c,2);
  return;
 }
 float lo=s->low(),hi=s->high(),v=s->current();
 float ratio=hi>lo?(v-lo)/(hi-lo):0;
 ratio=ratio<0?0:ratio>1?1:ratio;
 float x=endx-93,fill=50*ratio;
 box(x,y-1.5f,50,3,0xff444953,0xff333942);
 if(fill>0)box(x,y-1.5f,fill,3,c,c);
 box(x+fill-1,y-4,2,8,c,c);
 W buf[6],*p=number(buf,(U)(ratio*100+.5f));
 *p++='%';*p=0;
 type(endx-10,y,buf,.4f,28,c,2);
}
int options(Menu *m,U event){
 U *state=m->state,grid=(U)state+0x65c;
 U n=V(grid+0xa4),focus=V(grid+0xbc),table=V(grid+0x3c);
 Row *rows[32];
 // Decline both passes before emitting anything for an unrecognised grid.
 if(!n || n>32 || focus>=n || !table || V(grid+0xa0)!=2)return 0;
 for(U i=0;i<n;i++){
  U cell=V(table+4*i);
  if(!cell)return 0;
  Row *r=(Row*)V(cell+0x28);
  if(!r || !r->source || !r->text || (Row*)V(cell+44+0x28)!=r)return 0;
  Setting *s=(Setting*)r->source;
  if(s->kind==4){
   if(!s->low || !s->high || !s->current)return 0;
  }else if((s->kind!=5 && s->kind!=7) || !s->value)return 0;
  rows[i]=r;
 }
 if(event==8)return 1;
 backdrop(m);
 if(state[0xa88/4])return 1;
 U desc=m->frames[m->depth].descriptor;
 Scratch tmp;
 List left=parent(m,&tmp);
 Glass g=begin(left.n>n?left.n:n,0,(Text)V(desc));
 menu(&g,&left,1,1);
 U first=viewport(n,focus,g.r-1.5f,g.top);
 for(U i=first;i<n && i<first+LIMIT;i++){
  Row *r=rows[i];
  float y=g.top+5+21*(i-first);
  row(g.split+1,g.r-1.5f,y,r->text,i==focus,r->disabled,0,110);
  if(!r->disabled)value(&g,y+10.5f,(Setting*)r->source,i==focus);
 }
 help(&g,0,1,1,0);
 return 1;
}
