/* The CPU quarterback and MyPlayer: he sees MyPlayer as a target, and a button calls for the ball.
 *
 * The CPU passer scores each receiver along the receiver's PLANNED route: the target grid (0x19B1F0) asks 0x224CF0 for
 * the route's plan and spreads four catch points over its catch segment. A receiver under the stick is almost never on
 * that line at that second, so his row was scored where he was not (or closed once the planned times had passed).
 * And the release (0x19BFF4) waits for the receiver's "ball may come" flag, which his route PROGRAM raises at its last
 * step (0x1B87B4); a man under the stick does not run that program, so a pass picked for him was never let go.
 * 0x224CF0 comes here (home_plan) while a career is live. For MyPlayer's row this answers with a two-point segment made
 * of where he is and how he is moving now, asked again at every pass over his row, and raises the flag READY seconds
 * after the snap (or when he calls); everyone else keeps his route and his flag.
 * How far ahead of him (played on the same snaps: 0.4 to 1.6 seconds ahead 10 of 21 caught, half of the balls
 * more than a yard behind him; 1.3 to 2.1 ahead 17 of 25): the first point is where he will be when a ball thrown now
 * arrives. The game's own throw time for this passer and this distance (0x1995a0), solved in three rounds, plus LATE,
 * part of what the wind-up takes beyond it. The time written down stays the game's: the passer waits for
 * a point whose time is longer than his throw needs.
 *
 * home_target runs once a frame when MyPlayer's pad is read (mode_art_input), before the passer thinks:
 *  - the passer scores one receiver at a time, in the play's order, and throws to the best one he has scored so far.
 *    MyPlayer is often scored late, or before he has made his cut. So the passer glances at him every GLANCE seconds
 *    (GLANCE_FRAMES frames, the four catch points), then goes on where he was.
 *  - on some plays, drawn once a play by position and overall rating (look_share), he is in the passer's reads: the
 *    glances, and from a moment between 1.1 and 1.8 seconds after the snap MyPlayer gets the ball if he is clearly OPEN.
 *    On the other plays he keeps the native score and his turn in the reads.
 *  - calling for the ball (B; the native "switch player" does nothing in MyCareer): from then to the throw, whenever
 *    MyPlayer is at least HALF open, the read goes to him, no other receiver ranks above him, and a pass picked for
 *    somebody else but not yet thrown is picked again. When he is covered or two men are on him the call changes
 *    nothing.
 *
 * home_flight (12/22, played: 40 passes thrown to him, one caught): the ball is in the air to MyPlayer. A man who was
 * under the stick stays under it, so with the stick let go he stood still and never put his hands up. Now, as long as
 * the stick is neutral, the game's own receiver code has him (bit 4 of his control block's word +8, the game's own
 * "nobody has touched him yet"; 0x215070 clears it at the first input): he runs to the ball and catches it like every
 * other receiver, and a button changes nothing (played on the same 99 throws: 34 caught with the catch button
 * left to the native code, 47 without a button and 47 so). In the last moment, when the ball passes near him, that
 * code also has him while the stick is held. */
/* his_call: the passer runs the play that was called and snaps at an ordinary pace. MyPlayer's club is a computer offense to the game, so its passer changed plays the person had called, and with
 * a lead late in a half he let the play clock run to its last second or two on every down. While the person calls the plays
 * (mode_human; not with the coach's calls, not in Supersim) his passer
 *  - keeps the play: 0x400 in the side's play word, which the game sets itself when the passer has thought about an
 *    audible (0x2D3B33) and which 0x2D2B4D answers with "no change";
 *  - snaps at the game's ordinary pace: what is left of his wait (0x2D3360, the timer at +0x50 of his at-the-line routine
 *    0x2D38F0) is never more than SNAP. A kneel and every kick keep the game's own wait. */
#define SNAP 4.0f            /* s after the line is set: the longest wait of an ordinary down (played: 1.1 to 4.2) */
#define CALL_TIME 60.0f      /* a call holds until the throw, the sack or the end of the play (c->until is cleared between plays) */
#define CALL_BUTTON 0x200
#define READY 1.0f
/* The scale of the native score on the beta 81 tables (0x50C51C, 0x50C534 and the passer's own limit 0x50C394 are retail
 * again): one defender at his side reads about .8, a free man 1.2, and the passer himself wants 1.0 to 1.1. */
#define HALF .8f             /* open enough when he has called; without a call it takes OPEN */
#define FLOOR .8f            /* the points that are raised when he is in the reads without a call */
#define OPEN 1.0f
#define DEEP 2743.0f         /* cm: a catch point more than 30 yards from the passer ... */
#define FREE 457.0f          /* ... needs a man with nobody within five yards (played: 5 of 38 caught else, 69 of 119 nearer) */
#define GLANCE .35f
#define CALL_GLANCE .25f
#define GLANCE_FRAMES 5
#define ARRIVE .4f           /* s: the last moment of the flight. The game's own catch point (0xBF0DF0) is given up while the stick is held */
#define LATE .12f            /* played: 0.25 threw past him, 0 behind him. Under 17 yards less: with it backs caught 4 of 10 short
                             * ones, all four of them balls that came to where they were, not ahead of them */
#define WINDUP .7f            /* s: a man who is over the sideline by then is no target (played: 0 of 6, thrown at the line) */
#define SPREAD .4f          /* the last of the four points: this much later, for a passer who still waits */
#define AHEAD 137.0f        /* cm: he has to be a yard and a half nearer to the goal line than the passer, else it is a
                             * backward pass, a live ball on the ground (played 12/23: 15 of them on 84 pass plays) ... */
#define BACK 1.2f           /* s: ... also after this much more of a run toward his own goal, the wind-up and the flight */
#define SPOT 185.0f         /* cm: the ball passes within two yards of him */
#define F(p,n) (*(float *)((u8 *)(p)+(n)))
#define ROWS 0xBE4820
#define READ_INDEX 0xBE4810
#define NEXT_SWITCH 0xBE47C8
#define UNITS 0xB3EF60      /* 0x50 bytes a man; +0x18 body (+0x30 x, +0x38 z), +0x38 side */
struct point { float time,x,z; u32 flags; };       /* one entry of a native route plan; flag 0x20: the catch segment */
struct call { struct point plan[2]; float until,last; u32 drawn,wants; float from,glance; u32 left,back; float open; u32 held,flight; };
extern struct call home_call;

/* World units are centimetres (91.44 a yard): one yard inside the sideline and the end line. */
static NI float inside(float v,float limit) { return v>limit?limit:v<-limit?-limit:v; }
/* 0x1995a0: esi passer, ecx a point (x, y, z), the throw's height .75 as in the grid's own question; seconds */
static NI float throw_time(u32 qb,float *at) {
    float t; u32 c=(u32)at,a,d;
    __asm__ volatile("pushl $0x3f400000\n call *%4" : "=t"(t),"+c"(c),"=a"(a),"=d"(d) : "2"(0x1995a0),"S"(qb) : "memory","cc");
    return t;
}
/* MyPlayer's row in the passer's target grid, or 5 */
static NI u32 target_row(u32 p) {
    u32 i;
    for(i=0;i<5 && i<G(0xBE480C);i++) if(G(ROWS+0xa0*i)==p && G(ROWS+0xa0*i+0x10)) return i;
    return 5;
}
static NI float *open_at(u32 row,u32 k) { return (float *)(ROWS+0xa0*row+0x34+32*k); }
u32 FC home_plan(u32 receiver) {
    u32 i,qb,plan=0; u8 *p,*body; float now,t=1.0f,lead,at[4]; struct call *c=&home_call;
    for(i=0;i<5;i++) if(G(0xC16590+0x98*i)==receiver) { plan=0xC1659C+0x98*i; break; }
    /* Only the target grid's question; the receiver's own route code keeps his plan. */
    if((u32)__builtin_return_address(0)!=0x19b2fc || !(p=(u8 *)mode_unit_present()) || receiver!=(u32)p
       || W(W(p,0xc),0)==0xffffffff || (i=target_row(receiver))>4) return plan;
    now=F(G(0xE6029C),0x10);
    W(ROWS+0xa0*i,8)=1;   /* compute the four points again on this pass */
    body=(u8 *)W(p,0x18);
    qb=G(0xE5FC00)?W(G(0xE5FC00),0):0;
    for(i=0;i<5;i++) {                              /* three rounds for the time, then the two points */
        struct point *o=&c->plan[i==4];
        if(i==4) t+=SPREAD;
        lead=1.4f*t-.45f;                          /* a short throw comes to his body: he slows and turns for it */
        lead=lead<0?0:lead>t+LATE?t+LATE:lead;
        at[0]=o->x=inside(F(body,0x30)+lead*F(body,0x40),2330.0f); at[1]=0;
        at[2]=o->z=inside(F(body,0x38)+lead*F(body,0x48),5390.0f);
        if(i<3 && qb) t=inside(.02f+throw_time(qb,at),2.2f);
        o->time=now+t; o->flags=0x20;
    }
    return (u32)c->plan;
}
/* Not a man to throw to, whatever his score says (one catch point ahead of him can still read open): two opponents within
 * three and a half yards of him, one at his hip on a throw of more than 18 yards (played: 2 of 10 caught, against 5
 * of 13 as long with a step on his man), or a long throw to a man who is not free. */
static NI u32 doubled(u32 p) {
    u32 i,n=0,b=W(p,0x18),u,d,qb=G(0xE5FC00)?W(G(0xE5FC00),0):0; float x,z,r=0,far=0; struct point *o=home_call.plan;
    if(qb) {
        x=F(W(qb,0x18),0x30); z=F(W(qb,0x18),0x38);
        if(o->time>F(G(0xE6029C),0x10)) far=(o->x-x)*(o->x-x)+(o->z-z)*(o->z-z);
        x-=F(b,0x30); z-=F(b,0x38); r=x*x+z*z;
    }
    for(i=0,u=UNITS;i<22;i++,u+=0x50) {
        if(!(d=W(u,0x18)) || W(u,0x38)==W(p,0x38)) continue;
        x=F(d,0x30)-F(b,0x30); z=F(d,0x38)-F(b,0x38); x=x*x+z*z;
        n+=x<320.0f*320.0f; n+=x<120.0f*120.0f && r>1650.0f*1650.0f; if(x<FREE*FREE && far>DEEP*DEEP) n=2;
    }
    return n>1;
}
/* A ball thrown to him now would go backward. +0x38 his side, its +8 +0xc +4: the goal line it plays for. */
static NI u32 behind(u32 p) {
    u32 b=W(p,0x18),qb=G(0xE5FC00)?W(G(0xE5FC00),0):0; float z,v;
    if(!qb || qb==p) return 0;
    z=F(b,0x38)-F(W(qb,0x18),0x38); v=F(b,0x48);
    if(!(F(W(W(W(p,0x38),8),0xc),4)>0)) { z=-z; v=-v; }
    return z+(v<0?BACK*v:0)<AHEAD;
}
/* The passer's looking routine (0x19BB60) while a receiver is picked and the ball not yet on its way, or 0. The throwing
 * motion (0x19BAE0) reads the receiver again: nothing may be taken away there. */
static NI u32 looking(void) {
    u32 qb=G(0xE5FC00)?W(G(0xE5FC00),0):0,pick;
    if(!qb || W(qb,0x38)!=G(0xE60280) || !(pick=W(W(qb,0x20),0x310)) || W(pick,0)!=0x19bb60 || !W(pick,0x40)) return 0;
    return pick;
}
#define DIE() ((u32 (*)(void))0x48bc0)()
/* On how many plays of a hundred the passer looks for him: by position, all of it from 90 overall, a third at 60. The
 * others are ordinary plays, he is read in his turn (played 12/23, 80 overall as the first receiver: 61 of 295 throws). */
static NI u32 look_share(u8 *p) {
    static const u8 share[17]={0,0,0,30,0,0,0,15,12,19};
    int r=(int)CALL2(0x246d90,(u32)p,0);
    r=(r<60?60:r>90?90:r)-45;
    return share[p[0x35]%17]*(u32)r/45;
}
static NI void home_flight(u32 p) {
    struct call *c=&home_call; u32 ctl=W(p,0xc),ball=G(0xE537F0); float *b,*m=&F(W(p,0x18),0x30),x,z,u,v,t; int near=0;
    if(G(0xE602B8)!=14 || G(0xE602C0)!=4 || G(0xE3C000)!=p || W(p,0x38)!=G(0xE60280)) {
        if(c->flight) W(ctl,8)&=~4u;
        c->flight=0; return;
    }
    if(ball) {                                      /* how near the ball passes him as both of them move now, and when */
        b=(float *)W(ball,0x14); x=b[0]-m[0]; z=b[2]-m[2]; u=b[4]-m[4]; v=b[6]-m[6];
        t=u*u+v*v; t=t>1?-(x*u+z*v)/t:0;
        if(t<0) t=0;
        x+=t*u; z+=t*v; near=t<ARRIVE && x*x+z*z<SPOT*SPOT;
    }
    if(F(ctl,0x10)>.1f && !near) return;       /* he plays the ball himself */
    F(ctl,0x10)=0; W(ctl,0x1c)=0;
    if(!(W(ctl,8)&4)) { W(ctl,8)|=4; c->flight=1; }    /* a bit the game set itself stays the game's */
}
static NI void his_call(u32 side) {
    u8 *play=(u8 *)W(side,0xc),*body; u32 i,u,k;
    if(!play || !mode_human((u8 *)side)) return;
    W(play,0x24)|=0x400;
    if(G(0xE602BC)-4>1 || W(play,0xc)==W(play,0x30)) return;      /* a kick, or the kneel */
    for(i=0,u=UNITS;i<22;i++,u+=0x50)
        if(W(u,0x38)==side && (body=(u8 *)W(u,0x20)) && (k=W(body,0x310)) && W(k,0)==0x2d38f0 && F(k,0x60)>SNAP) F(k,0x60)=SNAP;
}
void home_target(void) {
    struct call *c=&home_call; u32 i,j,k,pick,bad; u8 *p; float now,best=0;
    now=F(G(0xE6029C),0x10);
    if(now<c->last || G(0xE602B8)!=14) {            /* no play is running: the next one starts afresh */
        c->until=0; c->drawn=0;
    }
    c->last=now;
    if(G(0xE602B8)-12<2) his_call(G(0xE60280));       /* at the line, ball not snapped */
    if((p=(u8 *)mode_unit_present()) && W(W(p,0xc),0)!=0xffffffff) home_flight((u32)p);
    if(G(0xE602B8)!=14 || G(0xE602C0)!=2) return;     /* live, and the ball in somebody's hands */
    if(!(p=(u8 *)mode_unit_present()) || W(p,0x38)!=G(0xE60280) || W(W(p,0xc),0)==0xffffffff) return;
    if((i=target_row((u32)p))>4) return;
    best=F(W(p,0x18),0x30)+WINDUP*F(W(p,0x18),0x40);
    if(inside(best,2438.0f)!=best || behind((u32)p)) {        /* out of bounds when the ball leaves, or a backward pass */
        for(k=0;k<4;k++) *open_at(i,k)=-1;
        c->held=0; pick=looking();
        if(pick && W(pick,0x40)==(u32)p) { W(pick,0x40)=0; F(pick,0x60)=.05f; }
        return;
    }
    best=0;
    if(!c->drawn) {
        k=((u8 *)W(p,0x3c))[0x35];
        c->wants=DIE()%100<look_share((u8 *)W(p,0x3c)); c->drawn=1; c->from=1.1f+.1f*(float)(int)(DIE()&7);
        c->glance=.7f; c->left=0; c->held=0;
        for(k=0;k<4;k++) *open_at(i,k)=-1;             /* nothing left over from the last play */
    }
    if(CALL2(0x70a10,S(32),0)&CALL_BUTTON) c->until=now+CALL_TIME;
    bad=doubled((u32)p);                           /* then neither a call nor his own plays bring the ball */
    /* The ball may come; and he has left his route (bit 0 of +0x584, the game's own word for it, which only a route program
     * sets): the release (0x2DA8E0) then leads him by the way he runs, not by where his route would have him (0x22671B). */
    if(now>READY || c->until>now) { W(W(p,0x20),0x420)|=0x20000; W(W(p,0x20),0x584)|=1; }
    if(c->left) {
        if(!--c->left && G(READ_INDEX)==i && c->back<5) G(READ_INDEX)=c->back;
    } else if(!bad && now>c->glance && (c->wants || c->until>now)) {
        c->glance=now+(c->until>now?CALL_GLANCE:GLANCE);
        if(G(READ_INDEX)!=i) { c->back=G(READ_INDEX); G(READ_INDEX)=i; W(ROWS+0xa0*i,4)=0; c->left=GLANCE_FRAMES; }
    }
    for(k=0;k<4;k++) if(*open_at(i,k)>best) best=*open_at(i,k);
    c->open=best;
    /* Covered: the read goes on as if he had not called. Holding it on him made the passer wait for him and go down with
     * the ball (12/22, played: 18 of 41 pass plays without a throw, 7 of 41 without a call). */
    if((!(c->until>now && best>=HALF) && !(c->wants && now>c->from && best>=OPEN)) || bad) {
        if(c->held || bad) for(k=0;k<4;k++) *open_at(i,k)=-1;   /* he was open, he is not now: score him again */
        c->held=0; return;
    }
    c->held=1; c->left=0;                          /* the glance has found him: the read stays */
    if(G(READ_INDEX)!=i) { G(READ_INDEX)=i; W(ROWS+0xa0*i,4)=0; }
    if(F(NEXT_SWITCH,0)<now+.3f) F(NEXT_SWITCH,0)=now+.3f;
    for(j=0;j<5;j++) for(k=0;k<4;k++) {
        float *o=open_at(j,k);
        if(j==i) { if(*o>=(c->until>now?HALF:FLOOR) && *o<1.3f) *o=1.3f; } else if(*o>best-.3f) *o=best-.3f;
    }
    /* A throw picked for somebody else is taken back (the passer's next look is now). */
    pick=looking();
    if(pick && W(pick,0x40)!=(u32)p) { W(pick,0x40)=0; F(pick,0x60)=.05f; }
}
