// The at-line panel's own drawing. The play itself comes from the call
// screen's source, so both screens always show the same routes, sides and
// colours. Only what no function here needs is dropped by the linker.
#define TOP -57.f
#define LOW 22
#include "../playcall_look/diagram.c"
typedef signed char S8;
typedef unsigned short W;
extern void hud(V);
extern const float scales[2];
extern void digits(V *,W *);
static float unit_of(void){return scales[I(0xbdfc14)!=0];}
void band(V a,V b,V x,V y,float inner,float outer,U lo,U hi){
 ink(lo);point(add(a,scale(x,inner)));point(add(b,scale(y,inner)));
 ink(hi);point(add(b,scale(y,outer)));point(add(a,scale(x,outer)));
}
void gold_band(V a,V b,V x,V y){
 for(int i=0;i<4;i++){
  float s=i&1?-1:1;
  if(i<2)band(a,b,x,y,3*s,15*s,0x4affc600,0x00ffd600);
  else band(a,b,x,y,0,3.6f*s,0xffffffe2,0xffffb900);
 }
}
// Rounded rim, in HUD units: dark edge outside, one thin light line inside.
static const S8 arc[16][2]={
 {-100,0},{-87,-50},{-50,-87},{0,-100},{0,-100},{50,-87},{87,-50},{100,0},
 {100,0},{87,50},{50,87},{0,100},{0,100},{-50,87},{-87,50},{-100,0}};
void rim(float x0,float y0,float x1,float y1){
 static const float radius[2][2]={{.04f,.021f},{.034f,.025f}};
 for(int k=0;k<2;k++)for(int i=0;i<16;i++)for(int j=0;j<4;j++){
  int n=(i+j/2)&15,in=(j+1)&2;
  float r=radius[k][in/2];
  ink(!k?0xff060608:n<8?0xffc2c4c8:0xff58595c);
  hud((V){((n-4)&15)<8?x1+arc[n][0]*r:x0+arc[n][0]*r,(n<8?y0:y1)+arc[n][1]*r});
 }
}
// The call screen's small label plate: 13 high, its corners cut in three.
void plate_of(float x,float y,float w,U color){
 static const S8 side[8][2]={{10,-26},{5,-25},{1,-21},{0,-16},{0,16},{1,21},{5,25},{10,26}};
 ink(color);
 for(int i=0;i<7;i++)for(int j=0;j<4;j++){
  int n=i+(j==1||j==2);
  float dx=side[n][0]*.25f;
  hud((V){j<2?x+dx:x+w-dx,y+side[n][1]*.25f});
 }
}
extern const S8 star_points[],plain_square[],plain_disc[];
static void figure(V p,const S8 *s,float r,U color){
 ink(color);
 for(int n=*s++;n;n--,s+=2)hud((V){p.x+s[0]*r*(1/120.f),p.y+s[1]*r*(1/120.f)});
}
static int starred(const B **roster,int i){return roster&&roster[i]&&(roster[i][83]&1);}
static V place(V p){return add(origin(),scale(p,unit_of()));}
void men(const B *cat,const B *form,int off,const B **roster,int text){
 V p[11];
 float s=unit_of();
 spots(p,cat,form,off);
 for(int i=0;i<11;i++){
  int k=position(cat,i);
  V at=place(p[i]);
  if(starred(roster,i)){
   float r=min(11.25f*2*s,clearance(p,i,roster,1)*s);
   if(text){
    U n=(*(const U*)(roster[i]+32)>>3)&127;
    W word[4];int j=0;
    if(n>99)word[j++]='0',word[j++]='0';
    else{if(n>9)word[j++]='0'+n/10;word[j++]='0'+n%10;}
    word[j]=0;
    digits(&at,word);
   }else{
    figure(at,plain_disc,r*.7f,0xff0c1112);
    figure(at,star_points,r,0xfffafbfd);
   }
  }else if(!text){
   int line=off?k<8:k==12||k==13;
   figure(at,line?plain_square:plain_disc,line?4.3f*2*s:10*s,line?0xff8c939b:0xffeef1f4);
  }
 }
}
