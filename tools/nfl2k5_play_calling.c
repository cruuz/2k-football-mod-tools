/* Play calling (b81-playbooks). Five jobs on one fixed code page; every word it writes is in its own data request.
 *
 * 1. The repeat brake (ring_offense, fit_call): the computer does not call the same offensive play again and again. A play
 *    of its last 6 calls (a run: 4), or one it called five times this game (a run: 6), rests. A call from the automatic coach's list (eight plays
 *    per situation) is drawn from the list again, then taken from the lists for the same situation at another score; the
 *    game's own choice (third downs, the end of a half) is made once more without the resting plays. Always for the same
 *    kind, a run for a run and a pass for a pass, and when nothing else fits the play called longest ago comes back, so
 *    the computer never runs out of calls. Goal line, third and fourth down with two yards or less, the last two minutes
 *    of a half and special calls (kneel, spike, Hail Mary) are left alone.
 *    A person's Ask Coach does not get a run our books mark as weak while something else fits (suggestion).
 * 2. pistol_wait (play_calling.S), for the plays inside_handoff names.
 * 3. same_row: the call screen's rows of shotgun formations.
 * 4. one_in_motion: the men a computer quarterback may send in motion before the snap. The game sends every man on the
 *    list, one after the other; the original's formations list one or two, ours up to five, and then the play clock ran out
 *    before the snap. So on a disc with our motion spots the computer sends nobody (CPU_MOTION), as before them. A person
 *    sends whom he likes. Without them (own_motion 0) the list stays as the game made it.
 * 5. lean and seal: Return Left, Middle and Right each have a lane, stored in the play itself (nfl2k5_kickoff_returns). A
 *    computer returner runs to it first, and a blocker takes a man on the far side of him from the lane and meets him on
 *    the lane's side. The other deep man takes the first man in the lane. Who stands still before the catch still does.
 *
 * Only the game's own random generator is used. */
#define OFFENSE_ONLY
#include "nfl2k5_play_calling.h"

enum { GAP=6, MOST=5, RUN_GAP=4, RUN_MOST=6, LOG=96 };      /* rest for so many calls; so often in a game */
struct Data {
    u8 log[2][LOG];             /* side: the numbers of the offensive plays it called this game, the last one last: */
    u8 high[2][LOG/8], n[2];    /* the low eight bits, and one bit each for the plays above 255 (a book holds 270) */
    u8 quarter, list;           /* the quarter of the last call; the call on its way comes from a coach's list */
    u8 open[2];                 /* side: the last note may still be of a call nobody played */
    u32 spot[2];                /* side: down, distance and place of the last note */
    u32 first[3];               /* the game's own choice before it chose once more */
};
extern struct Data data;
extern const u8 own_motion;                        /* 1: the books of this disc have motion spots from us */
extern const u8 brake_on;                          /* 0: a build without the repeat brake */
extern u8 coach_code[], coach_code_end[];          /* the automatic coaches' own code: only its draws are drawn again */
extern u32 FAST random_native(u32 *);
extern u32 FAST offense_draw(u32 *, u32 *, u32 *, u32 *, u32 *);    /* formation, play, a flag, flipped, a number */

extern void __attribute__((stdcall)) block_point(u8 *, u8 *, float *);      /* the game's own answer to the last question */

/* The situation as the league's numbers are counted: whole yards, the clock of the quarter in seconds. */
struct Now { int down, togo, goal, clock; };
static void now(struct Now *n, u8 *team) {
    u8 *st=(u8 *)U(0xe602ec,0), *info=(u8 *)U(team,8);
    float d=F32(U(info,12),4)>0?1.0f:-1.0f;
    n->down=U(st,4);
    n->togo=(int)((F32(st,0x28)-F32(st,0x18))*d/91.44f+0.9f);
    n->goal=(int)(50.0f-F32(st,0x18)*d/91.44f+0.9f);
    n->clock=(int)F32(U(0xe6028c,0),0x10);
}

static u32 noted(u32 side, u32 i) { return data.log[side][i]|(u32)(data.high[side][i>>3]>>(i&7)&1)<<8; }
static void note(u32 side, u32 i, u32 play) {
    data.log[side][i]=play;
    data.high[side][i>>3]=(data.high[side][i>>3]&~(1<<(i&7)))|(play>>8&1)<<(i&7);
}

/* Plays that share a name (the same play from another formation) count as one. */
static int held(u8 *b, u32 side, u32 play, u32 gap, int capped) {
    u32 i, n=data.n[side], count=0, run=U(PLAY(b,play),4)&0x8000;
    if (run && gap>RUN_GAP) gap=RUN_GAP;
    for (i=0;i<n;i++) if (U(PLAY(b,noted(side,i)),0)==U(PLAY(b,play),0)) { if (n-i<=gap) return 1; count++; }
    return capped && count>=(run?RUN_MOST:MOST);
}

/* 0: not a computer's offense call, 1: left alone, 2: judged. The game asks for a call several times before one snap and
 * plays the last answer; the same down, distance and place means the last note is of a call nobody played, so it goes. */
static int judged(struct Now *n, u8 *team, u32 *v) {
    u8 *b=(u8 *)U(team,0x20);
    u32 quarter=U(0xe602c4,0), side=team==(u8 *)0xe5fc60, spot;
    if (U(team,0x30) || U(0xe602b4,0)!=4 || !in_book(b,v[0],v[1]) || KIND(v[0])>=4 || U(v[1],4)&0x8000000) return 0;
    now(n,team);
    if (quarter<data.quarter) data.n[0]=data.n[1]=0;            /* a new game */
    data.quarter=quarter;
    spot=n->down<<16|(n->togo&255)<<8|(n->goal&255);
    if (spot==data.spot[side] && data.open[side] && data.n[side]) data.n[side]--;
    data.spot[side]=spot; data.open[side]=0;
    return 1+(n->goal>n->togo+1 && !(n->down>=3 && n->togo<=2) && !((quarter==2 || quarter>=4) && n->clock<=120));
}

/* The list has nothing fresh: the coach's other lists do. The same kind of play (header word: tosses and reverses are
 * kinds of their own) that does not rest; a run must have a hand-off, so no quarterback sneak comes on first and 10. Only the
 * lists of ordinary first and second downs (0 to 2) and, for passes, of third and three or more (12 to 14); none of a late
 * half, short yardage or the goal line, and no goal line personnel (group 0) for a call that had other men. The entry brings
 * its own direction (bit 0 of its first byte, as the game reads it). */
static int handoff(u8 *play) {
    u32 s, k;
    for (s=0;s<11;s++) {
        u8 *n=(u8 *)U(play,12+8*s);
        for (k=U(play,8+8*s)&15;k>0;k--,n+=8) if (n[0]==0x13) return 1;
    }
    return 0;
}
static int other_lists(u8 *b, u32 side, int down, u32 *form, u32 *play, u32 *flip) {
    u8 *c=(u8 *)U(0xba04b0+4*side,0), *e, *p, *k=(u8 *)*play;
    u32 i, total=0, f=0, q=0, way=0;
    if (!c) return 0;
    for (i=down<3?0:96;i<120;i++) {
        if (i==24) { if (U(k,4)&0x8000) break; i=96; }
        e=c+0x3c+128*(i>>3)+16+14*(i&7);
        if (e[7]>=U(b,0x34) || e[8]>=U(b,0x38)) continue;
        p=PLAY(b,e[8]);
        if (!GROUP(b,FORM(b,e[7])) && GROUP(b,(u8 *)*form)) continue;
        if (((U(p,4)^U(k,4))&0x4fffffffu) || held(b,side,e[8],GAP,1) || ((U(p,4)&0x8000) && !handoff(p))) continue;
        if (!(random_native(RNG)%++total)) { f=(u32)FORM(b,e[7]); q=(u32)p; way=e[0]&1; }
    }
    if (total) { *form=f; *play=q; *flip=way; }
    return total!=0;
}

/* The game's own choice only takes plays whose flag bit 31 is set. While it chooses once more, the resting plays lose that
 * bit; bit 28, which the game never looks at, marks them, so exactly these get it back when the choice comes. */
#define CALLABLE 0x80000000u
#define RESTING 0x10000000u
static int wake(u8 *b) {
    u32 i, any=0;
    for (i=0;i<U(b,0x38) && i<270;i++) if (U(PLAY(b,i),4)&RESTING) { U(PLAY(b,i),4)=(U(PLAY(b,i),4)&~RESTING)|CALLABLE; any=1; }
    return any;
}

/* What the game suggests to a person (Ask Coach, Coach's Pick). A run our books mark as weak (bit 29 of the play's flags, which
 * the game never looks at: under three yards in full games) is not suggested while anything else fits: the game chooses once more
 * without the marked runs, and when that brings nothing, the first one stands. A book without marks is left alone. */
#define WEAK 0x20000000u
static u32 suggestion(u8 *b, u32 *v) {
    u32 i;
    if (wake(b)) {
        if (!in_book(b,v[1],v[2]) || KIND(v[1])>=4) for (i=0;i<3;i++) v[i]=data.first[i];
        return 0;
    }
    if (U(0xe602b4,0)!=4 || !in_book(b,v[1],v[2]) || KIND(v[1])>=4 || !(U(v[2],4)&WEAK)) return 0;
    for (i=0;i<3;i++) data.first[i]=v[i];
    for (i=0;i<U(b,0x38) && i<270;i++) if ((U(PLAY(b,i),4)&(WEAK|CALLABLE))==(WEAK|CALLABLE)) U(PLAY(b,i),4)^=CALLABLE|RESTING;
    return 1;
}

/* Every offense call of the computer on its way (0x20B7C0), from a coach's list or the game's own choice; v: personnel
 * category, formation, play. 1: the game chooses once more. When that brings another kind or nothing, the first one stands. */
u32 FAST fit_call(u8 *team, u32 *v) {
    u8 *b=(u8 *)U(team,0x20), *p;
    u32 side=team==(u8 *)0xe5fc60, i, list=data.list, again, play;
    struct Now n;
    if (U(team,0x30)) return suggestion(b,v);
    if (!brake_on) return 0;
    data.list=0;
    again=wake(b);
    if (again && (!in_book(b,v[1],v[2]) || KIND(v[1])>=4 || (U(v[2],4)^U(data.first[2],4))&0x8008000u)) for (i=0;i<3;i++) v[i]=data.first[i];
    if (!(i=judged(&n,team,v+1))) return 0;
    play=NUMBER(b,v[2]);
    if (i==2 && !list && !again && held(b,side,play,GAP,1)) {
        for (i=0;i<3;i++) data.first[i]=v[i];
        for (i=0;i<U(b,0x38) && i<270;i++) {
            p=PLAY(b,i);
            if (U(p,4)&CALLABLE && held(b,side,i,GAP,1)) U(p,4)=(U(p,4)&~CALLABLE)|RESTING;
        }
        return 1;
    }
    if (data.n[side]==LOG) { for (i=1;i<LOG;i++) note(side,i-1,noted(side,i)); data.n[side]--; }
    note(side,data.n[side]++,play); data.open[side]=1;
    return 0;
}

static int coach_drew(void *caller) { return (u8 *)caller>=coach_code && (u8 *)caller<coach_code_end; }

/* A draw from the coach's list: 16 more draws, then the coach's other lists, then the limits loosen step by step down to no
 * rest at all. When not even that brings a call of the same kind, the first draw stands. */
u32 FAST ring_offense(u32 *form, u32 *play, u32 *a, u32 *flip, u32 *d) {
    u32 r=offense_draw(form,play,a,flip,d), t, run, gap, v[2], first[5], side=OFFENSE==(u8 *)0xe5fc60;
    u8 *b=(u8 *)U(OFFENSE,0x20);
    struct Now n;
    if (!brake_on || !coach_drew(__builtin_return_address(0)) || !*form || !*play) return r;
    v[0]=*form; v[1]=*play;
    first[0]=*form; first[1]=*play; first[2]=*a; first[3]=*flip; first[4]=*d;
    if (judged(&n,OFFENSE,v)==2) for (run=U(*play,4)&0x8000, t=0;;t++) {
        if (t==54 || !*form || !*play) { *form=first[0]; *play=first[1]; *a=first[2]; *flip=first[3]; *d=first[4]; break; }
        if ((U(*play,4)&0x8000)==run) {
            gap=t<17?GAP:t<35?GAP-(t-17)/3:0;
            if (!held(b,side,NUMBER(b,*play),gap,t<50)) break;
            if (t>=16 && t<24 && other_lists(b,side,n.down,form,play,flip)) break;
        }
        r=offense_draw(form,play,a,flip,d);
    }
    if (!U(OFFENSE,0x30)) data.list=1;      /* (a person's suggestion says nothing about the computer's next call) */
    return r;
}

/* Is the offense's play a plain handoff to an inside hole (3 to 6)? Only those have the back at the exchange too early:
 * counter, toss, power and draw time their own exchange, and play action loses its protection when the back is late. */
u32 inside_handoff(void) {
    u8 *play=(u8 *)U(U(OFFENSE,12),12);
    u32 s, k, give=0, take=0;
    if (!in_book((u8 *)U(OFFENSE,0x20),(u32)FORM((u8 *)U(OFFENSE,0x20),0),(u32)play) || !(U(play,4)&0x8000)) return 0;
    for (s=0;s<11;s++) {
        u8 *n=(u8 *)U(play,12+8*s);
        for (k=U(play,8+8*s)&15;k>0;k--,n+=8) {
            if (n[0]==0x13) give=!(n[4]>>4);
            if (n[0]==0x16) take=n[7]>>4>=3 && n[7]>>4<=6;
        }
    }
    return give && take;
}

/* The call screen's rows of shotgun formations. The game puts every formation with the quarterback back in one row (18 on
 * average, 22 for one club); here the pistol, the empty backfield, balanced shotgun sets and three-receiver sides are
 * four rows. Depth in cm: shotgun quarterbacks stand at -461 or deeper, pistol at -366; a back stands at -330 or deeper. */
static u32 row(u8 *f) {
    u32 s, back=0;
    int side=0;
    if (*(short *)(f+0x22)>-450) return 1;
    for (s=6;s<11;s++) {
        if (*(short *)(f+0x22+14*s)<=-330) back++;
        else side+=*(short *)(f+0x1c+14*s)<0?-1:1;
    }
    return !back?2:side>-2 && side<2?3:4;
}
u32 FAST same_row(u8 *a, u8 *b) { return row(a)==row(b); }

enum { CPU_MOTION=0, CLOCK_FOR_MOTION=0x41600000 };     /* of 100 snaps; at least 14 seconds on the play clock */
void FAST one_in_motion(u8 *team) {
    u32 *men=(u32 *)0xc8f168, *way=(u32 *)0xc8f17c, n=U(0xc8f190,0), r;
    if (!own_motion || !n || U(team,0x30)) return;
    r=random_native(RNG);
    if ((int)(r%100)>=CPU_MOTION || (int)U(U(0xe60294,0),0x10)<CLOCK_FOR_MOTION) n=0;
    else { r=(r>>8)%n; men[0]=men[r]; way[0]=way[r]; n=1; }
    U(0xc8f190,0)=n;
}

/* The lane of a kick return: 1 and its place across the field (world, in cm) when this man's team called one of the books' three
 * returns and holds the ball. It is the side value of the first deep man's fourth node, one foot a step, as the kicking team
 * sees it. The original's own returns (the 25th Anniversary moments) have another node there and stay as they are. A flipped
 * call keeps its lane: the stored play is read, so Return Left stays left. */
struct Lane { float x, way; u8 *runner; };
static int lane_of(u8 *p, struct Lane *l) {
    u8 *team=(u8 *)U(p,0x38), *call=(u8 *)U(team,12), *play=call?(u8 *)U(call,12):0, *ball=(u8 *)U(0xe5fc00,0), *node;
    if (U(0xe602b4,0)!=2 || !play || !ball || !(l->runner=(u8 *)U(ball,0)) || U(l->runner,0x38)!=(u32)team) return 0;
    if ((U(play,8)&15)!=4) return 0;
    node=(u8 *)U(play,12)+24;
    if (*node!=0x11 || (U(node,4)&0xffffff)!=0x408020) return 0;
    l->way=F32(U(U(team,8),12),4)>0?1.0f:-1.0f;
    l->x=(0x80-node[7])*30.48f*l->way;
    return 1;
}
static float within(float v, float most) { return v>most?most:v<-most?-most:v; }

/* The sideways push of the man with the ball, away from the defenders around him: a computer returner also leans into the
 * lane until he has passed his own 32, full strength five yards or more away from it. */
void FAST lean(u8 *p, float *push) {
    struct Lane l;
    if (U(U(p,12),0)!=0xffffffff || !lane_of(p,&l) || F32(U(p,0x18),0x38)*l.way>-18*91.44f) return;
    *push+=within(l.x-F32(U(p,0x18),0x30),5*91.44f)*(2.4f/(5*91.44f));
}

/* A return blocker's man, and the point where he meets him (out). The game puts him between the man and the runner; here the
 * runner counts as if he stood as far beyond the lane as he is short of it, for this one question. */
u8 *FAST seal(u8 *p, u8 *man, float *out) {
    struct Lane l;
    float *at=0, keep=0;
    if ((u8)p[0x2e]<11 && U(p,0x1c)==1 && !U(p,0x48) && !(*(u8 *)(U(p,0x24)+0x38)&2) && lane_of(p,&l) && l.runner!=p) {
        float px=F32(U(p,0x18),0x30), pz=F32(U(p,0x18),0x38), best=1e30f;
        u8 *q=(u8 *)U(U(U(p,0x38),0),4), *old=man;
        int n=22;
        at=(float *)(U(l.runner,0x18)+0x30); keep=*at;
        if ((u8)p[0x2e]<2) { px=l.x; pz=F32(U(l.runner,0x18),0x38)+l.way*(8*91.44f); }
        else px+=within(px-l.x,91.44f);
        for (;q && n--;q=(u8 *)U(q,0x34)) {
            u8 *t=(u8 *)U(q,0x18);
            float dx=F32(t,0x30)-px, dz=(F32(t,0x38)-pz)*l.way, s=4*dx*dx+dz*dz;
            if (U(q,0x48) || (u8)(q[0x2e]-1)>9 || dz<0 || F32(t,0x48)*l.way>1 || s>=best) continue;   /* in front and coming */
            best=s; man=q;
        }
        if (man!=old) U(U(U(p,0x20),0x310),0x40)=(u32)man;
        *at=keep+2*(l.x-keep);
    }
    block_point(p,man,out);
    if (at) *at=keep;
    return man;
}
