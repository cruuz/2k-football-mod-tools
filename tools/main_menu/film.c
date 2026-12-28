// The moving pictures behind the main menu. USA Xbox, 128 MB.
// Six shots of this season at their real speed, 30 pictures a second. A shot is one file on the disc: 24 textures of four
// finished pictures each (tools/main_menu/shots.py), read by the game's own background loader in about a second. No film
// player, no decoder, no sound.
// Two shots lie in memory at a time: the one that runs and the next. Every picture stands alone, nothing is blended in a
// shot; from shot to shot one goes over into the other while both run. If the next shot is late, this one runs back the way
// it came: no picture ever stands still.
// The first picture of every shot is part of the menu's own file (menustill0, menustill1), so there is one at once.
#include "../menu_look/menu.h"
#define PICTURES 96
#define EACH 4                                                             // pictures in a texture
#define TEXTURES 24
#define SHOTS 6
#define RATE 30.f                                                          // as filmed; two of the screen's 60 for each picture
#define FADE .25f
#define ROOM (18u<<20)                                                     // so much must be free before a shot is read (one takes 6.3 MB)
typedef struct { U job[12],tex[TEXTURES],shot,state; float age; } Reel;    // state: 0 empty, 1 being read, 2 there, 3 failed
typedef struct { Reel r[2]; U now,next,failed; float fade,up; } Film;
Film film;
extern void picture_part(U,float,float,float,float,U,float,float,float,float,float);
static const W names[2][8]={u"menuA",u"menuB"};
static const W files[SHOTS][20]={u"crib_berman.mov",u"crib_celectra.mov",u"crib_darquette.mov",u"crib_fflex.mov",u"crib_jkennedy.mov",u"crib_nfl2k.mov"};
#ifdef MEASURE                                                             // test builds only
extern U count[8];                                                        // frames, frames without film, longest such run, picture now, swaps, run now, longest frame in ms, shots read
#define COUNT(x) x
#else
#define COUNT(x)
#endif
static void drop(U i){
 Reel *r=film.r+i;
 if(r->state)((void(FAST *)(const W*))0x432f0)(names[i]);                  // stops the reading if it still runs, waits for the chip, gives the memory back
 r->state=0;
}
static void load(U i){
 Reel *r=film.r+i;
 if(V(0xb04eac)<ROOM || film.failed>=SHOTS)return;
 if(++film.next>=SHOTS)film.next=0;                                        // the first one is shot 1, the Cowboys' catch: whole player, calm ground
 r->shot=film.next;r->age=0;
 for(U *p=r->job;p<r->job+12;)*p++=0;
 r->state=((U(FAST *)(const W*,const W*,U*,U,U,U))0x43f50)(names[i],files[r->shot],r->job,0xb04e24,0,0)?1:3;
}
static void ready(U i){
 Reel *r=film.r+i;
 if(r->state==1 && ((U(*)(void))0x432c0)()){
  W name[]=u"menushot000";
  name[8]='0'+r->shot;
  r->state=2;
  for(U t=0;t<TEXTURES;t++){
   name[9]='0'+t/10;name[10]='0'+t%10;
   r->tex[t]=((U(FAST *)(U,U,const W*))0x449e0)(0,0x52545854,name);
   if(!r->tex[t])r->state=3;
  }
  COUNT(count[7]++);
 }
 if(r->state==3){drop(i);film.failed++;}
}
void film_open(void){
 film.now=film.failed=0;film.fade=film.up=0;
 load(0);
}
void film_close(void){
 drop(0);drop(1);
}
// once a frame, outside the drawing
void film_step(void){
 U a=film.now,b=a^1;
 ready(a);ready(b);
 if(!film.r[a].state)load(a);
 else if(film.r[a].state==2 && film.fade>=FADE){                           // the next one covers it: change places
  drop(a);film.now=b;film.fade=0;COUNT(count[4]++);
 }else if(film.r[a].state==2 && !film.r[b].state)load(b);
}
static void layer(U tex,U n,float cover){
 float c=255*(cover<1?cover:1);
 if(!tex || c<1)return;
 picture_part(tex,0,640,0,448,(U)c<<24|0xffffff,.01f,.99f,(n+.01f)*(1.f/EACH),(n+.99f)*(1.f/EACH),30);          // the depth of the page's surfaces: behind them (31) the ground hides it
}
static void draw(Reel *r,float dt,float cover){
 U k=(U)((r->age+=dt)*RATE+.25f)%(2*PICTURES-2);                          // .25: far from the edge between two pictures at 60 a second
 if(k>=PICTURES)k=2*PICTURES-2-k;                                          // late: back the same way
 COUNT(count[3]=r->shot*100+k);
 layer(r->tex[k/EACH],k%EACH,cover);
}
// The colour of the club the shot is about, for the light on the menu's glass; goes over with the pictures.
U film_light(void){
 static const unsigned char club[SHOTS]={6,7,24,15,1,26};                   // file numbers: Bengals, Cowboys, Chargers, Vikings, Falcons, Seahawks
 Sides s,t;                                                               // each alone: two clubs of like colours must not make one of them take its second
 U a=film.now,n=film.fade<FADE?film.fade/FADE*256:256,v=0xff000000;
 sides_by_code(NOBODY,club[film.r[a].shot],&s);sides_by_code(NOBODY,club[film.r[a^1].shot],&t);
 for(int i=0;i<24;i+=8)v|=(((s.plate[1]>>i&255)*(256-n)+(t.plate[1]>>i&255)*n)>>8)<<i;
 return v;
}
// draws the film; the caller has laid a dark ground
void film_draw(float dt){
 Reel *a=film.r+film.now,*b=film.r+(film.now^1);
 COUNT(count[0]++;if(dt*1000>count[6] && count[0]>9)count[6]=dt*1000;
       if(a->state==2)count[5]=0;else{count[1]++;if(++count[5]>count[2])count[2]=count[5];})
 float up=film.up+=dt;                                                     // a second from dark
 if(a->state!=2){                                                          // still being read: its first picture stands there
  W name[]=u"menustill0";
  name[9]+=a->shot/EACH;
  layer(((U(FAST *)(U,U,const W*))0x449e0)(0,0x52545854,name),a->shot%EACH,up);
  return;
 }
 draw(a,dt,up);
 if(b->state==2 && a->age>=(PICTURES-1)/RATE-FADE){
  film.fade+=dt;
  float f=film.fade/FADE;
  draw(b,dt,f<1?f:1);
 }
}
