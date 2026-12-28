/* The loaded PLAY book and the jobs of a defensive call, for nfl2k5_play_calling.c and nfl2k5_coach_pick.c. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int i32;
#define U(p,o) (*(u32 *)((u8 *)(p)+(o)))
#define F32(p,o) (*(float *)((u8 *)(p)+(o)))
#define FAST __attribute__((fastcall))
#define FORM(b,i) ((b)+0x134+0xb4*(i))
#define PLAY(b,i) ((b)+0x33fc+0x60*(i))
#define LINK(b,i,j) (*(u16 *)((b)+0x245c+0x50*(i)+2*(j))&0x1ff)
#define RNG ((u32 *)0xe5fca0)
#define OFFENSE ((u8 *)U(0xe60280,0))
#define DEFENSE ((u8 *)U(0xe60284,0))
#define RECENT 8
#define DEEP_BYTE 109               /* 64 + 45 feet: a zone landmark 15 yards or deeper */

#ifndef OFFENSE_ONLY
/* One defensive play and what each of its eleven assignments does: 0 not used in this play, else ON plus what it is. */
enum { ON=128, RUSH=1, DEEP=2, HALF=4 };
struct Jobs { u8 *play; u8 job[11]; u8 pad; };

static void jobs(struct Jobs *out, u8 *play) {
    u32 s;
    out->play=play;
    for (s=0;s<11;s++) {
        u8 *n=(u8 *)U(play,12+8*s), v=0;
        u32 k;
        if (((U(play,8+8*s)>>4)&255)!=15)
            for (v=ON,k=0;k<12;k++,n+=8) {
                if (n[0]==0x0b) v=ON|RUSH;
                else if (n[0]==0x0d) {
                    if (n[6]>=DEEP_BYTE) v=(n[5]&15)==11?ON|DEEP|HALF:ON|DEEP;
                } else if (n[0]!=0x0e && n[0]!=0x0f && n[0]!=0x18 && !(n[1]&2)) continue;
                break;
            }
        out->job[s]=v;
    }
}

/* The whole call: rushers, deep zones, deep halves, and in a three-man line how many of the rushers are edges (a pair of
 * edge rushers counts as one there). The coverage's own men replace the front's. 0 when a man has no job. */
static u32 whole(struct Jobs *front, struct Jobs *cover, u32 odd) {
    u32 s, v, key=1u<<16;
    for (s=0;s<11;s++) {
        v=cover->job[s]?cover->job[s]:front->job[s];
        if (!v) return 0;
        if (v&RUSH) { key++; if (odd && (0x71u>>s&1)) key+=0x1000; }
        if (v&DEEP) key+=0x10;
        if (v&HALF) key+=0x100;
    }
    return key;
}
#endif

/* The personnel group's code (base 13, nickel 14, dime 15; the offense's groups 0 to 10). */
#define GROUP(b,f) (U(b,0x993c+16*(U(b,0x245c+0x50*(((f)-(b)-0x134)/0xb4)+0x48)&63)+4)&63)
#define NUMBER(b,p) (((u8 *)(p)-PLAY(b,0))/0x60)
#define KIND(f) (U(f,4)>>8&63)
static int in_book(u8 *b, u32 form, u32 play) {
    return form>=(u32)FORM(b,0) && form<(u32)FORM(b,50) && play>=(u32)PLAY(b,0) && play<(u32)PLAY(b,270);
}
