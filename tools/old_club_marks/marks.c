/* A team of an earlier year on the scorebar: the mark and the colours of that year (beta 82).
 * Runs once, right behind the scorebar's own start (the call at 0x647E0).  The game has the mark of each side's uniform year
 * loaded by then, as "logo" of HOME and AWAY, the one the call screen and the pop-ups show; the scorebar itself only knows
 * today's clubs.  A historic team (category 4) whose uniform is not the club's own number 0 gets it here, and so does every team
 * the scorebar has no picture of (it shows its empty one, "sb--h0"): created teams and all-star teams.
 * The uniform's number comes from the game's own reader: for Redskins '82, '87 and '91 a stored 0 means their own uniform
 * (nfl2k5_classic_crowd). */
typedef unsigned int u32;
typedef unsigned short u16;
typedef short s16;
typedef unsigned char u8;
#define V(a) (*(volatile u32 *)(a))
#define FAST __attribute__((fastcall))
#define READABLE_BODY 0
#include "../team_select/readable.h"
struct Row {u16 key;u8 wing[3],plate[3];};             /* club number * 16 + uniform number, 0 behind the last one; red, green, blue */
struct Static {u32 vertex,tint,material,brand;};

static u32 rgb(const u8 *c);
static u32 bright(u32 c,u32 top) __attribute__((noinline));

void FAST old_marks(u32 state,const struct Row *rows) {
 ((void (FAST *)(void))0xfccd0)();
 u32 *s=(u32*)state,scene=s[0];                         /* the scorebar's State: scene, active, home, away, wings, plates, rims */
 if(!s[1] || V(0xa95528)!=scene)return;                /* no scorebar of ours on this disc */
 for(u32 side=0;side<2;side++){
  u32 team=side?0xb30a58:0xb30864,year=((u32 (FAST *)(void))(side?0xe30f0:0xe3010))(),none[4];
  none[0]=0x00620073;none[1]=0x002d002d;none[2]=0x00300068;none[3]=0;
  none[0]=((u32 (FAST *)(u32,u32,u32*))0x449e0)(0xe614b8,0x52545854,none)==s[2+side];
  u16 *code=(u16*)V(team+0x10c);
  u32 key=code?((code[0]-'0')*10+code[1]-'0')*16+year:0;
  u32 mark=((u32 (FAST *)(u32,u32,u32))0x449e0)(side?0xe85940:0xe85928,0x52545854,0xe85934);
  if(!mark)continue;
  /* two marks are lost on their own ground: the Giants' blue word (uniforms 2, 3 and 6) and the Saints' dark lily (2, 4, 5 and 7).
   * The colours of the loaded copy change, so the card before the kickoff, the coin toss, the call screen and the pop-ups have it
   * too, also when today's club wears the old uniform. */
  if(year<8)readable(mark,key>>4==18 && 0x4c>>year&1?WHITE_MARK:key>>4==17 && 0xb4>>year&1?GOLD_MARK:0);
  if(!none[0] && (V(team+0x128)!=4 || !year))continue;
  s[2+side]=mark;
  V(V(scene+0x20)+(side?10:3)*128+0x30)=mark;
  /* the mark is square, the scorebar's place is 5979 by 3511 units: it becomes square about its middle */
  struct Static *part=(struct Static*)(scene-256+V(scene-256+16512+20));
  while(part->material!=(side?8:5))part++;
  s16 *x=(s16*)(scene-256+0x2660+part->vertex*6);int middle=(x[0]+x[3]+x[6]+x[9])/4;
  for(int i=0;i<12;i+=3)x[i]=middle+(x[i]-middle)*37/63;
  if(none[0]){
   u32 own=((u32 (FAST *)(u32))0x68d70)(team),wing=bright(own,219);
   s[4+side]=wing;s[6+side]=bright(own,128);
   s[8+side]=0xff000000|(((wing&0xfefefe)>>1)+0x7f7f7f);
   continue;
  }
  for(const struct Row *r=rows;r->key;r++)if(r->key==key){
   u32 wing=rgb(r->wing);
   s[4+side]=wing;s[6+side]=rgb(r->plate);
   s[8+side]=0xff000000|(((wing&0xfefefe)>>1)+0x7f7f7f);
  }
 }
}

/* a colour of the menus as bright as the scorebar's own: its strongest part becomes ``top`` */
static __attribute__((noinline)) u32 bright(u32 c,u32 top) {
 u32 most=1,out=0xff;
 for(int at=16;at>=0;at-=8)if((c>>at&255)>most)most=c>>at&255;
 for(int at=16;at>=0;at-=8)out=out<<8|(most<48?top:(c>>at&255)*top/most);   /* black: white, as the clubs in black have it */
 return out;
}

static u32 rgb(const u8 *c) {return 0xff000000|c[0]<<16|c[1]<<8|c[2];}

#undef READABLE_BODY
#define READABLE_BODY 1
#include "../team_select/readable.h"
