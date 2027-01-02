/* MyNFL captains (beta 81): name and remove captains in the player popup, count their seasons, follow club changes.
 *
 * All it stores is the captain code of a player, record byte +0x0D bits 4 to 7, which the game saves with the player:
 *   0        never set in this save: the 2026 table of the captain patch page decides
 *   1 to 5   captain now, with that many seasons (5 = five or more); these are the patches 0x1545000 shows
 *   6 to 9   former captain with 1 to 4 (4 = four or more) seasons
 *   10 to 14 captain earlier this season with 1 to 5 seasons, this one included
 *   15       no captain and no earlier season
 * Everything runs only in franchise mode.  In a MyCareer season 0xC4D50 answers "computer" for every club, so the
 * popup row stays away and the computer names the captains, the career player on merit like anyone else.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define FC __attribute__((fastcall))
#define NI __attribute__((noinline))
#define W(p,n) (*(u32 *)((u8 *)(p)+(n)))
#define G(n) (*(u32 *)(n))
#define CALL0(a) ({ u32 ax_; __asm__ volatile("call %c1" : "=a"(ax_) : "i"(a) : "ecx", "edx", "memory", "cc"); ax_; })
#define CALL2(a,x,y) ({ u32 cx_=(u32)(x),dx_=(u32)(y),ax_; \
 __asm__ volatile("call %c3" : "=a"(ax_), "+c"(cx_), "+d"(dx_) : "i"(a) \
 : "memory", "cc", "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)"); ax_; })

enum { MODE=0xe576a0, STAGE=0xe576a4, SEASON=0xe576b8, ROOT=0xb72918, SELECTED=0xacecd4, FREE_AGENTS=0xaced60 };
enum { FRANCHISE=2, REGULAR=8, PLAYOFFS=9, ACTION=11, LIMIT=8 /* for a club that announced more for 2026: that many */, NONE=15, STRIDE=0x54, CLUB=500 };

/* the 2026 captains in the patch page (keys ascending, one code each), and each club's captain count this season */
extern const u32 captain_keys[];
extern const u8 captain_codes[], captain_total[] /* its address is the number */, club_target[32];

static const u16 text_add[]=L"Add as captain", text_remove[]=L"Remove as captain";
static const char text_full[]="You already have %d captains, counting injured reserve. Remove one first.";
static const char text_named[]="%s %s is now a captain. This is season %d for him as a captain.";
static const char text_gold[]="%s %s is now a captain. He has five or more seasons as a captain and wears the gold C.";
static const char text_gone[]="%s %s is no longer a captain.";

/* the long texts are stored with one byte a letter and widened when they are shown */
static NI u16 *add(u16 *at,const char *s) { while((*at=(u8)*s++)) at++; return at; }
static NI u32 franchise(void) { return G(MODE)==FRANCHISE && G(ROOT); }
static NI u32 in_season(void) { return G(STAGE)==REGULAR || G(STAGE)==PLAYOFFS; }

/* the patch page's key: FNV-1a over the lower-case names (32 characters each at most) with '|' between, then the birth */
static NI u32 fold(u32 h,const u16 *s) {
    u32 i;
    for(i=0;i<32 && s[i];i++) { u32 c=s[i]&255; if(c-'A'<26) c|=32; h=(h^c)*0x01000193; }
    return h;
}
static NI u32 table_code(const u8 *p) {
    const u16 *first=(const u16 *)W(p,0x10),*last=(const u16 *)W(p,0x14);
    u32 h,lo=0,hi=(u32)captain_total;
    if(!first || !last) return 0;
    h=(fold(0x811c9dc5,first)^'|')*0x01000193;
    h=(fold(h,last)^(W(p,0x18)&0x0ffff000))*0x01000193;
    while(lo<hi) {
        u32 mid=(lo+hi)>>1;
        if(captain_keys[mid]==h) return captain_codes[mid];
        if(captain_keys[mid]<h) lo=mid+1; else hi=mid;
    }
    return 0;
}
static NI u32 code_of(const u8 *p) { u32 c=p[0xd]>>4; return c?c:table_code(p); }
static NI void put(u8 *p,u32 c) { p[0xd]=(u8)((p[0xd]&15)|c<<4); }
static NI u32 captain(u32 c) { return c-1<5; }
/* the code of a man who is no captain now, with n finished seasons */
static NI u32 former(u32 n) { return !n?NONE:5+(n<4?n:4); }
/* the code when he is named now */
static NI u32 named(u32 c) { return captain(c)?c:c-6<4?c-4:c-10<5?c-9:1; }
/* the code when he stops being a captain now: a season under way counts, one that has not begun does not */
static NI u32 stopped(u32 n) { return in_season()?9+n:former(n-1); }

static NI u32 rating(const u8 *p) { return CALL2(0x246d90,p,0); }
static NI u32 count(const u8 *club) { u32 n=club[0x11c]; return n<65?n:65; }
static NI u32 listed(const u8 *club,const u8 *p) {
    u32 i,n=count(club);
    for(i=0;i<n;i++) if(W(club,4*i)==(u32)p) return 1;
    return 0;
}
/* players on injured reserve are not in the club's list; the game's own two routines know them */
static NI u32 reserves(const u8 *club) { return CALL2(0x246e50,club,0); }
static NI u8 *reserve(const u8 *club,u32 i) { return (u8 *)CALL2(0x246ec0,club,i); }
static NI u32 captains(const u8 *club) {
    u32 i,n=count(club),total=0;
    for(i=0;i<n;i++) if(W(club,4*i)) total+=captain(code_of((u8 *)W(club,4*i)));
    n=reserves(club);
    for(i=0;i<n;i++) { u8 *p=reserve(club,i); if(p) total+=captain(code_of(p)); }
    return total;
}
static NI u32 clubs(void) { return CALL0(0xc4be0); }
static NI u8 *club_at(u32 i) { return (u8 *)CALL2(0xc4c50,i,0); }
static NI u32 target_of(const u8 *club) { u32 at=((u32)club-W(G(ROOT),0x1c))/CLUB; return at<32?club_target[at]:6; }
static NI u32 by_user(const u8 *club) { return CALL2(0xc4d50,club,0); }
static NI u32 employed(const u8 *p) {
    u32 i,j,n=clubs();
    for(i=0;i<n;i++) {
        u8 *club=club_at(i);
        if(!club) continue;
        if(listed(club,p)) return 1;
        for(j=reserves(club);j--;) if(reserve(club,j)==p) return 1;
    }
    return 0;
}

/* ---- the practice squad (hotfix 81.2): a free agent, or a man of the own 53, goes to the user's squad ---------------- */
/* Only where MyNFL has its Practice Squad page (its rows stand in page 0x154E000): from there he can be elevated again.
 * A man above SQUAD_BEST says no, so nobody gets a star at the league minimum that way: nine of ten men on the real
 * 2026 squads are at 70 or below.  A man of the 53 first loses his contract as in a release, the bonus still owed stays
 * on the cap.  Every condition is asked before the first write; a refused move puts him back. */
enum { SIGN=12, MOVE=13, SQUAD_BEST=70, FEWEST=42, INJURED=0x70000000 };
enum { MENU_ROWS=0x52534c, ARENA=0xb72808, PRESEASON=7 };
extern u32 FC irs_minimum(const u8 *);             /* the squad page's own salary: the league minimum for his years */
static const u16 text_sign[]=L"Sign to Practice Squad", text_move[]=L"Move to Practice Squad";

static NI u8 *user_club(void) { u8 *club=(u8 *)CALL0(0x13ec80); return club && by_user(club)?club:0; }
static NI u32 squad_open(void) { return G(MENU_ROWS)>>12==0x154e && G(STAGE)-PRESEASON<3; }
static NI u32 squad_limit(const u8 *club) {
    const u8 *root=(const u8 *)G(ROOT),*b=root+G(ARENA)-0x400;
    u32 at=((u32)club-W(root,0x1c))/CLUB;
    return W(b,0)==0x52354b32 && W(b,28)&0x100?16+(W(b,24)>>at&1):12;
}
static NI u32 is_free(const u8 *p) {
    const u8 *list=(const u8 *)G(ROOT)+0x38;
    u32 i;
    for(i=0;i<W(list,0);i++) if(W(W(list,4),4*i)==(u32)p) return 1;
    return 0;
}
static NI void squad_pick(u8 *frame,u8 *p,u32 action) {
    u32 i,cost,keep[STRIDE/4],*man=(u32 *)p,manager=W(frame,0x10),list=G(ROOT)+0x38;
    u8 *club=user_club();
    u16 line[200],*at=line;
    const char *no="He cannot be moved now.";
    if(!club) return;
    if(W(p,0x24)&INJURED || p[0x23]&0x80) no="Injured players cannot go to the practice squad.";
    else if(rating(p)>SQUAD_BEST) no="He is too good for the practice squad. He wants a place on a roster.";
    else if(club[0x1f2]>=squad_limit(club)) no="Your practice squad is full. Elevate a player first.";
    else if(action==MOVE && club[0x11c]<=FEWEST) no="You should aim to keep at least 42 players on your roster.";
    else {
        at=add(at,action==SIGN?"Sign him to your practice squad?":"Move him to your practice squad? His contract ends, and any bonus still owed stays on your cap.");
        at=add(at," One year at $");
        cost=irs_minimum(p);
        CALL2(0x31e580,cost,at);
        while(*at) at++;
        add(at,", the league minimum.");
        if(!CALL2(0x14e540,manager,line)) return;
        for(i=0;i<STRIDE/4;i++) keep[i]=man[i];
        if(action==SIGN) {
            ((void (FC *)(u8 *,u8 *,u32))0x2bd260)(p,club,1);              /* a number nobody on the roster wears */
            if(!CALL2(0x295320,club,p)) goto undo;                        /* onto the list, also as a 54th for a moment */
            CALL2(0x2425c0,list,p);
        }
        if(!CALL2(0x3dcbe8,club,p)) {                                     /* the squad owner's own move to the squad */
            if(action==SIGN && CALL2(0x2952fc,list,p)) CALL2(0xc3eb0,club,p);
undo:       for(i=0;i<STRIDE/4;i++) man[i]=keep[i];
        } else {
            if(action==MOVE) {
                u32 c=code_of(p);
                if(captain(c)) put(p,stopped(c));
                if(W(p,0x24)&15 && !(p[8]&8)) ((void (FC *)(u8 *,u8 *,u32))0x13ed30)(club,p,0);  /* the bonus still owed */
                CALL2(0x2bb6e0,p,0);                                      /* and no offer names him any more */
            }
            *(u16 *)(p+10)=(u16)(cost/10);
            W(p,0x24)=(W(p,0x24)&0xf000fff0)|0x01020001;
            no="He is on your practice squad now.";
        }
        CALL2(0xc3f00,club,0);
        CALL2(0x174c70,W(frame,0x18),0);                                  /* the list behind the popup, as after a release */
    }
    add(line,no);
    CALL2(0x14e520,manager,line);
}

/* ---- the popup of a player (0x2B83F0): frame is its ESP, player its EBX ------------------------------------------ */
/* room for twelve rows with the end mark; the game's own are ten at most */
static NI void row(u8 *frame,const u16 *text,u32 action) {
    u32 n=W(frame,0x24);
    if(n>10) return;
    W(frame,0x5c+8*n)=(u32)text;
    W(frame,0x60+8*n)=action;
    W(frame,0x24)=n+1;
}
u32 FC captain_row(u8 *frame,u8 *p) {
    u32 c;
    const u8 *club=(const u8 *)W(frame,0x14);
    if(W(frame,0x24) && p && franchise()) {
        if(G(SELECTED)==G(FREE_AGENTS)) {
            if(squad_open() && user_club() && (p[8]&0x1c)==4 && is_free(p)) row(frame,text_sign,SIGN);
        } else if(club && by_user(club) && listed(club,p)) {
            c=code_of(p);
            if(c) put(p,c);                    /* a man of the 2026 table keeps his years when he is renamed */
            row(frame,captain(c)?text_remove:text_add,ACTION);
            if(squad_open() && club==user_club()) row(frame,text_move,MOVE);
        }
    }
    return W(frame,0x24);
}
void FC captain_pick(u8 *frame,u8 *p,u32 action) {
    u16 line[160],form[96];
    u32 args[3],c,manager=W(frame,0x10);
    const char *text=text_gone;
    if(action!=ACTION) { squad_pick(frame,p,action); return; }
    c=code_of(p);
    if(captain(c)) c=stopped(c);
    else {
        const u8 *club=(const u8 *)W(frame,0x14);
        u32 have=captains(club),most=target_of(club);
        if(have>=(most>LIMIT?most:LIMIT)) { args[0]=have; text=text_full; goto say; }
        c=named(c); text=c==5?text_gold:text_named;
    }
    put(p,c);
    args[0]=W(p,0x10); args[1]=W(p,0x14); args[2]=c;
say:
    add(form,text);
    ((void (FC *)(u16 *,u32,const u16 *,u32 *))0x49f00)(line,160,form,args);
    CALL2(0x14e520,manager,line);
}

/* ---- a player joins a club: called before he is on its list ------------------------------------------------------ */
void FC captain_join(u8 *p,const u8 *club) {
    u32 c;
    if(!p || !club || !franchise() || listed(club,p)) return;
    c=code_of(p);
    if(captain(c)) put(p,stopped(c));
}

/* ---- the season is over: the end of the game's rollover (0x247B40), once a season --------------------------------- */
void captain_rollover(void) {
    const u8 *root=(const u8 *)G(ROOT);
    u32 i,n;
    if(!franchise()) return;
    n=W(root,0);
    for(i=0;i<n;i++) {
        u8 *p=(u8 *)W(root,4)+STRIDE*i;
        u32 c=code_of(p);
        if(captain(c)) c=employed(p)?(c<5?c+1:5):former(c);
        else if(c-10<5) c=former(c-9);
        if(c) put(p,c);
    }
}

/* ---- the regular season begins: men without a club are no captains, and the computer clubs name theirs ------------ */
static const u8 starters[17]={1,1,1,2,2,1,1,1,1,1,2,2,1,2,2,2,2};
enum { OFFENCE=1<<0|1<<3|1<<7|1<<8|1<<9|1<<12|1<<13|1<<14, KICKERS=1<<1|1<<2 };
static NI u32 position(const u8 *p) { return p[0x35]<17?p[0x35]:0; }
static NI int merit(const u8 *club,const u8 *p) {
    u32 i,n=count(club),pos=position(p),own=rating(p),better=0,c=code_of(p),years=p[0x25]&31;
    int score=(int)own+(int)(years<10?years:10);
    for(i=0;i<n;i++) {
        const u8 *q=(const u8 *)W(club,4*i);
        if(q && q!=p && position(q)==pos) { u32 r=rating(q); better+=r>own || (r==own && q<p); }
    }
    if(better>=starters[pos]) score-=30; else if(!pos) score+=14;
    if(1u<<pos&KICKERS) score-=12;
    if(years<2) score-=25;                     /* a drafted rookie has 1: the class gets its first year before the draft */
    if(captain(c)) score+=16+3*(int)c; else if(c-6<4) score+=3*(int)(c-5);
    return score+(int)(((W(p,0x18)>>12^W(p,0x18)>>20)+7*G(SEASON))%6);
}
static NI void name_captains(const u8 *club,u32 target) {
    int score[65];
    u32 i,k,n=count(club),side[2]={0,0},have=0;
    for(i=reserves(club);i--;) { u8 *p=reserve(club,i); if(p) have+=captain(code_of(p)); }
    for(i=0;i<n;i++) score[i]=W(club,4*i)?merit(club,(u8 *)W(club,4*i)):-999;
    for(k=have;k<target;k++) {
        u32 best=65,left=target-k,open=!side[0]+!side[1];
        for(i=0;i<n;i++) {
            u32 pos,group;
            if(score[i]==-999) continue;
            pos=position((u8 *)W(club,4*i)); group=1u<<pos&KICKERS?2:!(1u<<pos&OFFENCE);
            if(left<=open && (group==2 || side[group])) continue;   /* at least one for offence and one for defence */
            if(best==65 || score[i]>score[best]) best=i;
        }
        if(best==65) break;
        { u8 *p=(u8 *)W(club,4*best); u32 pos=position(p);
          if(!(1u<<pos&KICKERS)) side[!(1u<<pos&OFFENCE)]=1;
          put(p,named(code_of(p))); score[best]=-999; }
    }
    /* whoever was not chosen again: his score is still there */
    for(i=0;i<n;i++) if(score[i]!=-999) { u8 *p=(u8 *)W(club,4*i); u32 c=code_of(p); if(captain(c)) put(p,former(c-1)); }
}
void captain_season(void) {
    const u8 *root=(const u8 *)G(ROOT);
    u32 i,n;
    if(!franchise()) return;
    n=W(root,0);
    for(i=0;i<n;i++) {
        u8 *p=(u8 *)W(root,4)+STRIDE*i;
        u32 c=code_of(p);
        if(captain(c) && !employed(p)) put(p,former(c-1));
    }
    if(!G(SEASON)) return;                     /* the first season starts with the real captains of 2026 */
    n=clubs();
    for(i=0;i<n;i++) {
        const u8 *club=club_at(i);
        u32 target;
        if(!club) continue;
        target=target_of(club);
        if(!target || (by_user(club) && captains(club))) continue;
        name_captains(club,target);
    }
}
