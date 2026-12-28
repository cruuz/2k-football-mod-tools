/* Snow on the ground.  The game's own depth picture (snow_layer, 512 x 256, 16 levels) lies over the field; stock code fills it at
   random by running time until the field is one white sheet.  Here its depth follows the share of the game that is played. */
typedef unsigned int u32; typedef unsigned char u8;
#define F(a) (*(volatile float*)(a))
#define U(a) (*(volatile u32*)(a))
#define SNOWING 0xA87354
#define SPEED   0xA8735C   /* the game's own flakes per second; its loop goes on drawing its random numbers with it, plays share them */
#define DONE    0xA8736C   /* flakes laid so far (stock: dry fields only, set again when one loads) */
#define TEX     0xA873F0
#define LAYERMAT 0xA87370
#define FORMAT  0x08910B29
#define TEXELS  131072
#define ROUGH   1.1f       /* levels between bare and deep patches */
static float clamp(float v,float a,float b){ return v<a?a:v>b?b:v; }
#ifdef HAND
static float share(void){ return F(HAND); }
#else
static float share(void){                                  /* 0 kickoff .. 1 end of the fourth quarter; overtime stays at 1 */
    u32 p=U(0xE602C4),c=U(0xE6028C); float n=F(0xE602B0);
    if(p<1||p>99||!c||!(n>1.f)) return 0; if(p>4) return 1;
    return (p-1+clamp(1.f-F(c+0x10)/n,0,1))*.25f;
}
#endif
#ifndef PACE
#define PACE 13000.f
#endif
static float first(void){ return 3.5f+1.5f*clamp(F(0xE5FFAC),0,1); }
static float last(void){ return clamp(7.f+5.f*clamp(F(0xE5FFAC),0,1),0,11.f); }
/* patches: the texels lie in the chip's own order, so i>>2, i>>4, i>>6 name blocks of 2, 4 and 8 texels a side (23 cm each) */
static float grain(u32 i){
    float g=0; for(u32 k=0;k<4;k++,i>>=2) g+=(int)(((i+77*k)*2654435761u)>>24)-127.5f;
    return g*(1/127.5f);                                   /* -4..4, mostly within 2 */
}
static u32 depth(float want,u32 i){ return (u32)clamp(want+.5f+grain(i)*ROUGH,1.f,13.f); }
static u8 *texels(void){ u32 t=U(TEX); return t&&U(t+12)==FORMAT?(u8*)U(t+4):0; }
static void lay(void){
    u8 *p=texels(); float w=first(); for(u32 i=0;i<TEXELS;i++) p[i]=depth(w,i);
    U(DONE)=0;
}
/* in place of the stock fill while the field loads: ecx picture, edx level */
__attribute__((fastcall)) void snow_fill(u32 tex,u32 level){
    if(texels()) lay(); else ((__attribute__((fastcall)) void(*)(u32,u32))0x3CF6F0)(tex,level);
}
#define FLAKES (12.f*TEXELS)                               /* twice what untouched snow needs: footprints fill again */
/* what the game's crew clears (0x9BE70 with our table) gets no more flakes, or the falling snow hides the lines within minutes */
static float away(float v,float step){ v*=1/step; v-=(float)(int)(v+.5f); return (v<0?-v:v)*step; }      /* from the next multiple, v >= 0 */
static u32 swept(u32 i){
    int tx=(i>>16)<<8,ty=0; for(u32 k=0;k<8;k++){ tx|=(i>>2*k&1)<<k; ty|=(i>>(2*k+1)&1)<<k; }
    float z=(tx-255.5f)*22.86f,x=(ty-127.5f)*22.86f; if(z<0) z=-z; if(x<0) x=-x;
    if(x>2490.f||z>5530.f) return 0;
    if(x>2360.f||z>5440.f) return 1;                       /* side lines, end lines */
    if(z>4610.f) return 0;                                 /* end zones */
    if(z>4555.f||away(z,457.2f)<30.f||(x>280.f&&x<335.f)) return 1;                  /* goal lines, yard lines, hash rows */
    return x>1100.f&&x<1390.f&&(z<181.f||(z>700.f&&z<4000.f&&away(z-45.7f,914.4f)<206.f));       /* numbers */
}
/* the n-th flake's texel: every texel once in each round of 131072, in no visible order */
static u32 place(u32 n){ n+=(n>>17)*40503; n=n*0x9E3B5&0x1FFFF; n^=n>>8; n=n*0x5A2D7&0x1FFFF; n^=n>>9; n=n*0x1C6EF&0x1FFFF; return n^n>>8; }
/* in place of the conversion at the head of the stock loop: flakes = speed * time step */
__attribute__((stdcall)) int snow_grow(float flakes){
    u8 *p=texels(); float dt=flakes/F(SPEED);
    if(p&&dt>0){
        float s=share(),d=s*FLAKES-(float)(int)U(DONE);
        if(d<-.3f*FLAKES){ lay(); ((void(*)(void))0x9BE70)(); }              /* another game on the same field */
        else if(d>=1.f){
            float w=first()+(last()-first())*s; u32 n=(u32)clamp(d,0,clamp(dt,0,.05f)*PACE+1.f),x=U(DONE); U(DONE)=x+n;
            while(n--){ u32 i=place(x++); if(p[i]<depth(w,i)&&!swept(i)) p[i]++; }
        }
    }
    return (int)flakes;                                    /* the stock loop runs as often as ever */
}
/* in place of the stock flake: its two random draws are done, our depth is laid above */
__attribute__((stdcall)) void snow_flake(int more){}
/* the ground outside the field gets the same snow: bands that use the clean edge of the picture back and forth */
#define BANDS 17
#define ZIN 5664.f
#define ZTEX 5669.f
#define ZSTEP 340.f
static void corner(float x,float z,float bx,float bz){
    ((__attribute__((stdcall)) void(*)(float,float))0x2CB90)((bz+5852.16f)*(1/11704.32f),(2926.08f-bx)*(1/5852.16f));
    ((__attribute__((stdcall)) void(*)(float,float,float))0x2CB50)(x,0,z);
}
__attribute__((fastcall)) void snow_around(u32 outside){
    if(outside) ((__attribute__((fastcall)) int(*)(u32))0x21860)(outside);
    if(!U(SNOWING)||!texels()) return;
    for(u32 k=0;k<BANDS;k++){
        u32 h=0x2D2A0; __asm__ volatile("pushl $0; pushl %1; pushl $6; movl $1,%%edx; xorl %%ecx,%%ecx; call *%0":"+a"(h):"i"(LAYERMAT):"ecx","edx","memory","cc");
        for(u32 c=0;c<5;c++){
            float sx=(c==2||c==3)?-1.f:1.f,sz=(c==1||c==2)?1.f:-1.f;
            for(u32 o=2;o--;){ u32 far=(k+o)&1; corner(sx*(2616.f+305.f*(k+o)),sz*(ZIN+ZSTEP*(k+o)),sx*(far?2916.f:2621.f),sz*(far?5842.f:ZTEX)); }
        }
        ((void(*)(void))0x2CA00)();
    }
}
