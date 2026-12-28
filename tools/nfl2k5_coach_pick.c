/* Coach's Pick, the human's L button at 0xAA660 (b81-playbooks). One fixed code page; it writes only its own data request.
 * The game's own selector is asked with a fresh personnel roll (it keeps one roll for a whole down, which is why repeated
 * presses offered the same set again). Offense: its first answer decides run or pass, up to three
 * decide the personnel; the team's whole book
 * then offers every play of those sets, and the one that fits the situation best is suggested. Defense: the game's one
 * suggestion for a set that suits the down, then up to three more coverages behind the same front. Choosing the front is
 * nearly all of the work (6.5 of 8 million instructions), so it is done once per press, as in the game. Nothing here looks at what the
 * opponent has called now; the defense only counts his earlier plays in the play log. */
#include "nfl2k5_play_calling.h"

#define TRIES 8
struct Data {
    u32 down[2];                /* the play log's length when these were offered */
    u16 offered[2][TRIES], last[2];
    u8 presses[2], kind[TRIES]; /* kind: what sort of play was offered (offense) */
};
extern struct Data data;
extern float FAST random_float(u32 *);
extern void FAST native_offense(u8 *, u32 *);
extern void FAST native_defense(u8 *, u32 *, u32);
extern u32 FAST category_of(u8 *, u32);
extern u32 FAST random_native(u32 *);

/* the defense's personnel for the present roll (0x20B400), and one more coverage for a set and front (0x20AA40) */
static u32 personnel(void) {
    u32 r=0;
    asm volatile("call native_personnel" : "+a"(r) : : "ecx","edx","memory","cc");
    return r;
}
static u32 coverage(u8 *team, u32 *t) {
    u32 r=t[2], form=t[1], group=t[0];
    asm volatile("pushl %1\n\tpushl %2\n\tpushl %0\n\tcall native_coverage" : "+a"(r), "+c"(group), "+d"(form) : "b"(team) : "memory","cc");
    return r;
}

#define F(p,o) (*(float *)((u8 *)(p)+(o)))
#define LOG_COUNT (*(u32 *)0xe53804)
#define LOG(n) ((u8 *)0xe53874+20*((n)%768))
#define WRONG 250                /* cannot work now: worse than offering a play twice */
#define WEAK 0x20000000u         /* our books mark runs that bring under three yards in full games (bit 29 of the play's flags) */
struct Now { int down, togo, goal, lead, clock, half_end, rush, last, ahead; };

static void now(struct Now *n, u8 *team, u8 *other) {
    u8 *st=(u8 *)U(0xe602ec,0), *info=(u8 *)U(team,8), *his=(u8 *)U(other,8);
    u32 quarter=U(0xe602c4,0);
    float d;
    if (!his) his=info;         /* outside a game of two teams one side has no score sheet yet: count it as level */
    if (!info) info=his;
    d=F(U(info,12),4)>0?1.0f:-1.0f;
    n->down=U(st,4);
    n->togo=(int)((F(st,0x28)-F(st,0x18))*d/91.44f+0.9f);
    n->goal=(int)(50.0f-F(st,0x18)*d/91.44f+0.9f);
    n->lead=(int)U(info,0)-(int)U(his,0);
    n->clock=(int)F(U(0xe6028c,0),0x10);
    n->half_end=quarter==2||quarter>=4;
    n->ahead=quarter>=4 && n->lead>0 && n->lead<17 && n->clock<=150;
    n->last=n->clock<=15 && ((quarter==2 && n->goal<75) || (quarter>=4 && n->lead<0));        /* one or two plays left */
    n->rush=(quarter>=4 && n->clock<=150 && n->lead<0) || (quarter==2 && n->clock<=50 && n->goal<75);
}

/* The deepest point of a pass play's routes, in yards. */
static int deepest(u8 *play) {
    static const signed char up[16]={8,7,6,4,0,0,6,-8,0,0,8,0,0,0,0,0};
    int s, best=0;
    for (s=1;s<11;s++) {
        u8 *n=(u8 *)U(play,12+8*s);
        int k=U(play,8+8*s)&15, y=0;
        for (;k>0;k--,n+=8) if (n[0]==0x12) { y+=up[n[4]&15]*(n[7]-64); if (y>best) best=y; }
    }
    return best/24;
}

static int offered(u32 side, u32 call, u32 same_mask) {
    int i, n=0;
    for (i=0;i<TRIES;i++) if (data.offered[side][i] && !(((u32)(data.offered[side][i]-1)^call)&same_mask)) n++;
    return n;
}

/* What sort of play it is: a run by how the ball is given and to which hole, a pass by its depth, play action and quickness. */
static u32 sort_of(u8 *play, int deep) {
    u32 h=U(play,4), k, s, v=0;
    if (!(h&0x8000)) return 0x40|(h&0x200000?0x10:0)|(h&0x4000000?0x20:0)|(deep>=20?3:deep>=12?2:deep>=6?1:0);
    for (s=0;s<11;s++) {
        u8 *n=(u8 *)U(play,12+8*s);
        for (k=U(play,8+8*s)&15;k>0;k--,n+=8) if (n[0]==0x16) v=0x80|(n[4]>>1&0x3f)|(s>=6&&s<=9?0x40:0);
    }
    return v;       /* 0: nobody takes a handoff, the quarterback keeps it */
}

static int judge_offense(struct Now *n, u8 *b, u32 *c, u32 side, u32 last, int gained, u32 like, u32 *sort) {
    u8 *p=(u8 *)c[2];
    u32 h=U(p,4), number=NUMBER(b,p), form=((u8 *)c[1]-FORM(b,0))/0xb4, i;
    int bad=0, run=(h&0x8000)!=0, deep=run?0:deepest(p), longer=n->togo>=7, late=n->down>=3;
    *sort=sort_of(p,deep);
    bad+=100*offered(side,number,511)+8*offered(side,form<<9,0x7e00);
    for (i=0;i<TRIES;i++) if (data.offered[side][i] && data.kind[i]==(u8)*sort) bad+=4;
    if ((like^h)&0x8000) bad+=30;                           /* the game wanted the other: only when that does not fit */
    if (number==((u32)(data.last[side]-1)&511)) bad+=20;
    if (number==last) bad+=gained<=0?60:20;
    if (run) {
        if (h&WEAK) bad+=WRONG;                             /* only when nothing else can work */
        if (late && longer) bad+=WRONG;
        if (n->rush) bad+=n->togo<=2 && !n->last?30:WRONG;
        if (!*sort && n->togo>1) bad+=30;                   /* a sneak is for a yard */
        if (gained<=0 && last<U(b,0x38) && (U(PLAY(b,last),4)&0x8000)) bad+=10;
    } else {
        if (late && deep<n->togo && deep<n->goal) bad+=n->togo>=3?WRONG:40;
        if (n->down==2 && n->togo>=12 && deep<8) bad+=10;
        if (n->togo<=2 && !n->rush && deep>18) bad+=8;
        if (deep>n->goal+9 && n->goal<=8) bad+=20;
        if (deep>=38 && !(n->half_end && n->clock<=15)) bad+=50;        /* the desperation throw */
        if (h&0x200000) { if (n->rush) bad+=WRONG; if (n->goal>=97 || (late && n->togo>=10)) bad+=30; }
        if (n->ahead && !(late && n->togo>=4)) bad+=4*WRONG;      /* the clock has to run: rather a run once more */
        if (n->last && deep<20 && deep<n->goal) bad+=WRONG;
    }
    if (n->goal>=96 && !run && deep<4) bad+=10;
    return bad;
}

/* How badly a defensive set suits the down: the set's number in the game's order of personnel groups. */
static int judge_set(struct Now *n, u32 code, int runs) {
    int bad=0;
    if (n->togo<=2 && !n->rush) {
        if (code>=15) bad+=runs>=0?40:15;
    } else if (code==11 && n->goal>5) bad+=60;
    if (runs>0 && code>=15 && n->togo<8) bad+=25;           /* he runs here: not the six defensive backs */
    if (runs<0 && code==13 && n->togo>=5) bad+=15;          /* he throws here: not the base set */
    return bad;
}

static int judge_defense(struct Now *n, u8 *b, u32 *c, u32 side, u32 *last, int gave) {
    struct Jobs front, cover;
    u32 fr=NUMBER(b,c[2]), cv=NUMBER(b,c[3]), call=cv|(fr&127)<<9, key;
    int bad=100*offered(side,call,0xffff)+30*offered(side,cv,511), rush, deep;
    if (call==(u32)data.last[side]-1) bad+=20;
    jobs(&front,(u8 *)c[2]); jobs(&cover,(u8 *)c[3]);
    key=whole(&front,&cover,0); rush=key&15; deep=key>>4&15;
    if (gave>=12 && last[4]==c[3]) bad+=last[3]==c[2]?60:40;
    if (n->togo>=10 && n->down>=3) {
        if (key && !deep) bad+=60;
        if (rush>=6) bad+=40;
    }
    if (n->half_end && n->clock<=15) {
        if (key && !deep) bad+=60;
        if (rush>=6) bad+=40;
    }
    return bad;
}

/* The last play of this side's offense (own=1) or of the one it faces, in yards; 0 when there is none. */
static int last_gain(u32 attacker) {
    u32 n=LOG_COUNT;
    u8 *e;
    if (!n) return 1;
    e=LOG(n-1);
    return (e[0]&15)>6 || (u32)(e[0]>>7)!=attacker ? 1 : (signed char)e[4];
}

/* What the attacker did so far on this kind of down: 1 mostly runs, -1 mostly passes, 0 not clear. */
static int habit(u32 attacker, int down, int togo) {
    u32 n=LOG_COUNT, i, run=0, all=0;
    for (i=n>400?n-400:0;i<n;i++) {
        u8 *e=LOG(i);
        int k=e[0]&15;
        if ((u32)(e[0]>>7)!=attacker || !k || k>6 || k==5 || ((e[0]>>4&7)>=3)!=(down>=3)) continue;
        if ((e[7]<=3)!=(togo<=3) || (e[7]>=7)!=(togo>=7)) continue;
        all++; run+=k==1;
    }
    return all<4?0:run*10>=all*7?1:run*10<=all*3?-1:0;
}

#define OTHER(team) ((team)==(u8 *)0xe5fc20?(u8 *)0xe5fc60:(u8 *)0xe5fc20)

static void remember(u32 side, u32 call) { data.offered[side][data.presses[side]++&(TRIES-1)]=call+1; }

/* A new down: forget what was offered, but keep the last one. */
static void new_down(u32 side) {
    u32 i;
    if (data.down[side]==LOG_COUNT+1) return;
    if (data.presses[side]) data.last[side]=data.offered[side][(data.presses[side]-1)&(TRIES-1)];
    data.down[side]=LOG_COUNT+1; data.presses[side]=0;
    for (i=0;i<TRIES;i++) data.offered[side][i]=0;
}
static void keep(u32 *out, u32 *t) { out[0]=t[0]; out[1]=t[1]; out[2]=t[2]; out[3]=t[3]; }

void FAST pick_offense(u8 *team, u32 *out) {
    u32 side=team==(u8 *)0xe5fc60, i, j, k, w, t[4], c[4], flags, kept, sort=0, kind=0, last, own, like=0, ties=0, *state=(u32 *)(U(team,12)+0x24), *cur=(u32 *)U(team,12);
    float *roll=(float *)(side?0xbf1484:0xbf1244), before=*roll;
    u8 *b=(u8 *)U(team,0x20), *f, *seen=0;
    int best=0x7fffffff, bad, gain;
    struct Now n;
    new_down(side); now(&n,team,OTHER(team)); gain=last_gain(side);
    last=in_book(b,(u32)FORM(b,0),cur[3])?NUMBER(b,cur[3]):0xffff;
    kept=flags=*state;
    for (k=0;k<3 && best>0;k++) {
        *state=flags;
        if (k) *roll=random_float(RNG);
        native_offense(team,t);
        if (!k) { keep(out,t); kept=*state; }
        /* kicks, the kneel-down, the spike and anything unusual: the game's own suggestion stays */
        if (!in_book(b,t[1],t[2]) || KIND(t[1])>=4 || ((U(t[2],4)&0x8000000) && !(U(t[2],4)&0xa000))) { if (!k) break; continue; }
        own=GROUP(b,(u8 *)t[1]);
        if (!like) like=U(t[2],4)|1u<<31;
        for (i=0;i<U(b,0x34);i++) {
            f=FORM(b,i);
            /* a long way to go or no time: every set of the book with two or more wide receivers, few have enough deep plays alone */
            if (KIND(f)>=4 || ((w=GROUP(b,f))!=own && (w<3 || (!n.last && !(n.down>=3 && n.togo>=15))))) continue;
            for (j=0;j<36;j++) {
                if ((w=LINK(b,i,j))>=U(b,0x38)) continue;
                c[1]=(u32)f; c[2]=(u32)PLAY(b,w);
                if ((U(c[2],4)&0x8000000) || !(U(c[2],4)&0xa000)) continue;
                bad=judge_offense(&n,b,c,side,last,gain,like,&sort);
                if (bad>best) continue;
                if (bad<best) { best=bad; ties=0; }
                if (random_native(RNG)%++ties==0) { out[1]=c[1]; out[2]=c[2]; out[3]=t[3]; kind=sort; kept=*state; seen=f; }
            }
        }
    }
    if (seen) { out[0]=category_of(b,(u32)seen); data.kind[data.presses[side]&(TRIES-1)]=kind; }
    *state=kept; *roll=before;
    if (in_book(b,out[1],out[2])) remember(side,NUMBER(b,out[2])|(((u8 *)out[1]-FORM(b,0))/0xb4&63)<<9);
}

void FAST pick_defense(u8 *team, u32 *out, u32 arg) {
    u32 side=team==(u8 *)0xe5fc60, i, t[4], group, *cur=(u32 *)U(team,12);
    float *roll=(float *)(side?0xbf1484:0xbf1244), before=*roll, use=before;
    u8 *b=(u8 *)U(team,0x20);
    int best=0x7fffffff, bad, gain, runs;
    struct Now n;
    new_down(side); now(&n,OTHER(team),team); gain=last_gain(!side); runs=habit(!side,n.down,n.togo);
    /* the set: the game's roll on the first press, a fresh one after that and while the set does not suit the down */
    for (i=0;i<6 && best>0;i++) {
        if (i || data.presses[side]) *roll=random_float(RNG);
        group=personnel();
        bad=group>=(u32)b && group<(u32)b+0x13390?judge_set(&n,U(group,4)&63,runs):0;
        if (bad<best) { best=bad; use=*roll; }
    }
    *roll=use; best=0x7fffffff;
    native_defense(team,out,arg);
    *roll=before;
    keep(t,out);
    for (i=0;i<4 && best>0;i++) {
        if (i) t[3]=coverage(team,t);
        if (!in_book(b,t[1],t[2]) || !in_book(b,t[1],t[3]) || (KIND(t[1])!=4 && KIND(t[1])!=5 && KIND(t[1])!=7)) {
            if (!i) return;
            continue;
        }
        bad=judge_defense(&n,b,t,side,cur,gain);
        if (bad<best) { best=bad; out[3]=t[3]; }
    }
    cur[0x5c/4]=cur[0x60/4]=out[3];         /* where the game itself notes the coverage it suggested (0x204AB0) */
    remember(side,NUMBER(b,out[3])|(NUMBER(b,out[2])&127)<<9);
}
