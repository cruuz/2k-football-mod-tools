/* Request Trade and Request Release. Compiled inside home.c; EXPERIMENTAL.
 *
 * Every roster, pick, contract, number, cap and log write is the game's own routine:
 *  - trade: the native evaluator 0x2BAE90 (caps, roster limits, injuries) and executor 0x2BC670 (as 0x348171 calls it), on a record in this
 *    section, never on the trade board, so nothing is pending at a save;
 *  - release and signing: 0x2BD900, 0x2425C0, 0x3228A0 (the franchise economy's market contract when installed),
 *    0x2BD260, 0xC3EE0 (the practice squad / arena append), 0x243790, 0xC3F00, 0x2BFDF0, and 0x2BF9A0 when a full club
 *    must cut one man, exactly as MyCareer's own mode_sign.
 * MyCareer resolves the player's club from the club lists every time, so the move needs no save field.
 *
 * Nothing changes before the last Yes. The release and the signing are one step: MyPlayer is never saved, simulated or
 * shown without a club because of this screen. A refused signing puts him back with his old contract. */
#include "../common/team_need.h"

#define OFFERS 3u
struct offer { u32 club,man[2]; u16 pick[4]; u32 edge; };  /* pick[3] stays 0; edge: points over the man he replaces */
extern struct offer home_offer[OFFERS];           /* this section's only run-time memory, with the two row tables */
extern u8 home_moves[], home_offers[], home_clubs[], home_offer_rows[], home_club_rows[], home_record[];
extern u32 home_offer_count;
extern const u16 home_text_back[], home_text_moves_note[], home_text_offers_note[], home_text_clubs_note[];
extern const u16 home_text_no_club[], home_text_reserve[], home_text_prospect[], home_text_deadline[], home_text_none_fit[];
extern const u16 home_text_injured[], home_text_week[], home_text_failed[], home_text_full[], home_text_release_ask[];
extern void FC mode_start(u32 manager);
extern void resolve_team(void),menu_team(void);

#define NOTICE(m,s) CALL2(0x14e520,m,(u32)(s))
#define ASK(m,s) CALL2(0x14e540,m,(u32)(s))
#define CLUB(i) ((u8 *)G(0xE5786C+4*(i)))
#define RATE(p) CALL2(0x246d90,p,0)
#define STAGE G(0xE576A4)
#define WEEK G(0xE576B4)
#define PICK_OWNER(round,slot,year) (((const u8 *)0xE3C094)[32*(7*(year)+(round))+(slot)])

static NI u32 pool_of(const u8 *p) { return p[0x35]<17?TN_POOL[p[0x35]]:16; }
/* The routine a retail call instruction reaches on this disc: other owners send the trade value (0x2BACCE) and the
 * Trade screen's executor (0x348171, the practice squad guard) to their own. */
#define REACHED(site) ((site)+5+*(volatile int *)((site)+1))
static NI u32 value_of(u8 *p) {
    return ((u32 (FC *)(u8 *,u32,u32,u32,u32))REACHED(0x2bacce))(p,0,1,1,W(p,0x24)&15)&0xffff;
}
/* The native evaluator (EAX = record; two outputs, no message). Reads only. */
static NI u32 evaluate(u32 *record) {
    u32 out[2],ok;
    __asm__ volatile("pushl $0\n\tpushl %2\n\tpushl %1\n\tmovl $0x2BAE90, %%ecx\n\tcall *%%ecx"
                     : "=a"(ok) : "r"(&out[0]), "r"(&out[1]), "a"(record) : "ecx", "edx", "memory", "cc");
    return ok;
}
/* Active limit of a club (MyCareer's helper takes its argument in EAX). */
static NI u32 limit_of(u8 *t) {
    u32 v; __asm__ volatile("call m3_sign_limit" : "=a"(v) : "a"(t) : "ecx", "edx", "memory", "cc"); return v;
}
static NI void copy(u8 *to,const u8 *from,u32 n) { while(n--) *to++=*from++; }
static NI u32 log_move(u32 kind,u8 *p,u8 *t,u32 years,u32 fresh) {
    return ((u32 (FC *)(u32,u8 *,u8 *,u32,u32,u32))0x2bfdf0)(kind,p,t,years,0,fresh);
}

/* Present men of a pool on a club rated at least `rate`, MyPlayer left out; the seat-th best rating in *seat. */
static NI u32 ahead(u8 *t,u32 pool,int rate,u8 *me,int *seat) {
    int best[4]={0,0,0,0}; u32 i,k,n=0,seats=TN_SEATS[pool];
    for(i=0;i<t[0x11c] && i<65;i++) {
        u8 *q=(u8 *)W(t,4*i); int r;
        if(!q || q==me || pool_of(q)!=pool || !tn_present(q)) continue;
        r=(int)RATE(q);
        if(r>=rate) n++;
        for(k=0;k<4;k++) if(r>best[k]) { int x=best[k]; best[k]=r; r=x; }
    }
    if(seat) *seat=best[seats?seats-1:0];
    return n;
}

static NI void fill_record(const struct offer *o,u8 *p) {
    u32 *r=(u32 *)home_record,i;
    for(i=0;i<15;i++) r[i]=0;
    r[0]=2; r[2]=S(2588); r[3]=(u32)p; r[8]=(u32)CLUB(o->club); r[9]=o->man[0]; r[10]=o->man[1];
    for(i=0;i<3;i++) ((u16 *)(r+12))[i]=o->pick[i];
}

static NI u32 apart(u32 a,u32 b) { return a>b?a-b:b-a; }
static NI u32 pick_key(u32 w) { return w&63?(w>>12)*8+(w&63):99; }
/* The return of one club: up to two of its men and three of its picks, near MyPlayer's own native trade value and in as
 * few pieces as it can. A man is healthy, under contract, not star-tagged, and leaves his club enough men at his
 * position; its starters count against the offer, except the man MyPlayer replaces. No club gives its quarterback, kicker or
 * punter for a man at another position, and a quarterback goes for MyPlayer only when MyPlayer is clearly better. At least `least` fifths of MyPlayer's value. */
static NI u32 build(struct offer *o,u8 *p,u32 worth,u32 least) {
    u8 *t=CLUB(o->club),*own=(u8 *)S(2588); u32 pool=pool_of(p),best=0xffffffff,i,j,k,n=0,m=0,same=0,tries=0;
    u32 piece=worth/12+1,theirs=t[0x11c],mine=own[0x11c],their_limit=limit_of(t),my_limit=limit_of(own);
    struct { u32 p,value,cost,same; } man[65]; u32 value[32]; u16 word[32]; int need[17];
    ((void (FC *)(int *,u8 *))0x2bd880)(need,t);
    /* His own club may not be left short of men who can play his position (two quarterbacks, one kicker): it then takes
     * one back in the trade. */
    for(i=0;i<mine && i<65;i++) {
        u8 *q=(u8 *)W(own,4*i); if(q!=p && pool_of(q)==pool && tn_present(q)) same++;
    }
    same=same<TN_CUT_MIN[pool];
    /* The coming draft's picks only once last year's draft is over (preseason and season). */
    for(k=STAGE<7;k<2;k++) for(i=1;i<8;i++) for(j=0;j<32 && n<32;j++) if(PICK_OWNER(i,j,k)==o->club) {
        word[n]=(u16)(i|j<<6|k<<12);
        value[n]=((u32 (SC *)(u16 *))0x2bab20)(&word[n]); n++;
    }
    for(i=0;i<theirs && i<65;i++) {
        u8 *q=(u8 *)W(t,4*i); u32 at,position;
        if(!q || (position=q[0x35])>=17) continue;
        at=pool_of(q);
        if(at<3 && (at!=pool || (!at && RATE(q)+5>RATE(p)))) continue;
        if(!tn_healthy(q) || q[0x53]&1 || !(q[0x24]&15) || (at!=pool && need[position]<1)) continue;
        man[m].p=(u32)q; man[m].same=at==pool;
        man[m].cost=piece+(at!=pool && ahead(t,at,(int)RATE(q),q,0)<TN_SEATS[at]?2*piece:0);
        man[m++].value=((u32 (FC *)(u8 *,u32,u8 *))0x2bacc0)(q,0,t);
    }
    for(i=0;i<=m;i++) for(j=0;j<=(i && worth>4000?i-1:0);j++) {
        u32 total=0,cost=0,men=(i!=0)+(j!=0),used=0; struct offer now=*o;
        now.man[0]=now.man[1]=0; now.pick[0]=now.pick[1]=now.pick[2]=now.pick[3]=0;
        if(i) { total=man[i-1].value; cost=man[i-1].cost; now.man[0]=man[i-1].p; }
        if(j) { total+=man[j-1].value; cost+=man[j-1].cost; now.man[1]=man[j-1].p; }
        if(same && !(i && man[i-1].same) && !(j && man[j-1].same)) continue;
        if(theirs+1-men>their_limit || theirs+1-men<44 || mine-1+men>my_limit || mine-1+men<42) continue;
        for(k=0;k<3 && total<worth;k++) {
            u32 x,at=32,gap=worth-total;
            for(x=0;x<n;x++) if(!(used>>x&1) && (at==32 || apart(gap,value[x])<apart(gap,value[at]))) at=x;
            if(at==32 || apart(gap,value[at])+piece>=gap) break;
            used|=1U<<at; now.pick[k]=word[at]; total+=value[at]; cost+=piece;
        }
        if(!men && !k) continue;
        if(4*total>5*worth+40 || 5*total<least*worth) continue;
        cost+=apart(total,worth);
        if(cost>=best || tries>=40) continue;
        fill_record(&now,p); tries++;
        if(evaluate((u32 *)home_record)) { best=cost; *o=now; }
    }
    if(best==0xffffffff) return 0;
    for(i=0;i<2;i++) for(j=0;j<2;j++) if(pick_key(o->pick[j])>pick_key(o->pick[j+1])) {
        u16 x=o->pick[j]; o->pick[j]=o->pick[j+1]; o->pick[j+1]=x;
    }
    return 1;
}

/* Up to three clubs where MyPlayer would start, the biggest upgrade first. Four fifths of his value at least; only a
 * star no club can match is offered at three fifths. */
static NI void search(u8 *p) {
    u32 club,i,pool=pool_of(p),worth=value_of(p); int mine=(int)RATE(p);
    struct offer list[32]; u32 n=0;
    home_offer_count=0;
    for(club=0;club<32;club++) {
        int seat; struct offer o;
        u8 *t=CLUB(club);
        if(club==S(56) || !t || ahead(t,pool,mine,p,&seat)>=TN_SEATS[pool]) continue;
        o.club=club; o.edge=(u32)(mine-seat);
        for(i=n++;i && list[i-1].edge<o.edge;i--) list[i]=list[i-1];
        list[i]=o;
    }
    for(club=4;club>=(worth>10000?3U:4U) && !home_offer_count;club--)
        for(i=0;i<n && home_offer_count<OFFERS;i++)
            if(build(&list[i],p,worth,club)) home_offer[home_offer_count++]=list[i];
}

static NI u16 *club_name(u16 *o,u8 *t,u32 city) {
    if(city) { o=put(o,(const u16 *)W(t,0x138),20); *o++=' '; }
    return put(o,(const u16 *)W(t,0x104),20);
}
/* "QB T. Name (81)" */
static NI u16 *man_name(u16 *o,u8 *p) {
    o=put(o,(const u16 *)G(0x4F26D0+4*p[0x35]),4); *o++=' ';
    if(W(p,16) && *(u16 *)W(p,16)) { *o++=*(u16 *)W(p,16); *o++='.'; *o++=' '; }
    o=put(o,(const u16 *)W(p,20),16); *o++=' '; *o++='(';
    o=number(o,(int)RATE(p)); *o++=')'; *o=0; return o;
}
/* "2027 round 3 pick": the draft that follows this season, and the one after. */
static NI u16 *pick_name(u16 *o,u32 word) {
    if(STAGE>=7) o=number(o,(int)(*(const u16 *)0x247AC7+G(0xE576B8)+1+(word>>12)));
    else o=ascii(o,"future");
    o=ascii(o," round "); o=number(o,(int)(word&63)); return ascii(o," pick");
}
/* The return as one sentence part: "QB A. Name (71), a 2027 round 2 pick and a 2028 round 5 pick". */
static NI u16 *return_name(u16 *o,const struct offer *f) {
    u32 i,n=0,left=(f->man[0]!=0)+(f->man[1]!=0);
    for(i=0;i<3;i++) left+=(f->pick[i]&63)!=0;
    for(i=0;i<5;i++) {
        if(i<2?!f->man[i]:!(f->pick[i-2]&63)) continue;
        if(n++) o=ascii(o,left==1?" and ":", ");
        left--;
        if(i<2) o=man_name(o,(u8 *)f->man[i]); else { o=ascii(o,"a "); o=pick_name(o,f->pick[i-2]); }
    }
    return o;
}

/* His club has played this week and others have not: a new club could then play the same week again. */
static NI u32 week_open(void) {
    const u8 *c=(const u8 *)(0xE57C40+136*WEEK); u32 i,mine=0,open=0;
    if(STAGE<7 || STAGE>9 || WEEK>=22) return 0;
    for(i=0;i<17 && c[0]!=7;i++,c+=8) {
        if(c[0]<2) open=1;
        if((c[1]==S(56) || c[2]==S(56)) && c[0]==3) mine=1;
    }
    return mine && open;
}
/* MyPlayer when a move may start from this menu, else 0 after saying why. */
static NI u8 *ready(u32 manager,u32 trade) {
    u8 *p; u32 state_now;
    if(!hub(manager) || !primary()) return 0;
    resolve_team(); state_now=S(24);
    if(state_now==2) { NOTICE(manager,home_text_prospect); return 0; }
    if(state_now==5) { NOTICE(manager,home_text_reserve); return 0; }
    if(state_now==4) { if(trade) { NOTICE(manager,home_text_no_club); return 0; } return (u8 *)primary(); }
    if(state_now!=3 || S(56)>=32) return 0;
    if(trade && !CALL2(0x247d10,0,0)) { NOTICE(manager,home_text_deadline); return 0; }
    if(week_open()) {
        if(!ASK(manager,home_text_week)) return 0;
        ((void (FC *)(u32))(WEEK<G(0xE576B0)?0x247D40:0x2480B0))(manager);
        resolve_team();
        if(!hub(manager) || S(24)!=3 || week_open()) return 0;
        if(trade && !CALL2(0x247d10,0,0)) { NOTICE(manager,home_text_deadline); return 0; }
    }
    p=(u8 *)primary();
    if(p && trade && !tn_healthy(p)) { NOTICE(manager,home_text_injured); return 0; }
    return p;
}

static NI void row(u8 *rows,u32 i,u32 label,void (FC *action)(u32)) {
    u32 k; for(k=0;k<13;k++) W(rows,52*i+4*k)=0;
    W(rows,52*i)=9; W(rows,52*i+4)=label; W(rows,52*i+40)=(u32)action;
}
void FC home_back(u32 manager) { CALL1(0x6e400,manager); }
void FC home_moves_open(u32 manager) {
    if(hub(manager) && top(manager)==(u32)apartment) { resolve_team(); CALL2(0x6e390,manager,(u32)home_moves); }
}

/* After a move: his club everywhere, his place on the depth chart, both clubs' charts and caps, then Career Home. */
static NI void settle_move(u32 manager,u8 *from) {
    if(from) { CALL1(0x243790,from); CALL1(0xc3f00,from); }
    resolve_team();
    if(S(2588)) {
        CALL1(0x243790,S(2588)); CALL1(0xc3f00,S(2588));
        menu_team(); mode_start(manager);
    }
    CALL2(0x6e450,manager,(u32)apartment);
}

void FC home_offer_take(u32 manager);
void FC home_trade_open(u32 manager) {
    u8 *p; u32 i;
    if(top(manager)!=(u32)home_moves || !(p=ready(manager,1))) return;
    search(p);
    if(!home_offer_count) { NOTICE(manager,home_text_none_fit); return; }
    for(i=0;i<home_offer_count;i++) row(home_offer_rows,i,W(CLUB(home_offer[i].club),0x104),home_offer_take);
    row(home_offer_rows,i,(u32)home_text_back,home_back);
    W(home_offer_rows,52*(i+1))=3;
    CALL2(0x6e390,manager,(u32)home_offers);
}
static NI u32 cursor(u32 manager) { return W(manager,8*W(manager,0x100)+4); }

void FC home_offer_take(u32 manager) {
    u16 line[320],*o; u32 i=cursor(manager); u8 *p,*from,*to; const struct offer *f=&home_offer[i];
    if(top(manager)!=(u32)home_offers || i>=home_offer_count || !hub(manager)) return;
    resolve_team();
    if(S(24)!=3 || !(p=(u8 *)primary())) return;
    from=(u8 *)S(2588); to=CLUB(f->club);
    o=ascii(line,"Accept a trade to the "); o=club_name(o,to,1); o=ascii(o,"? The ");
    o=club_name(o,from,0); o=ascii(o," get "); o=return_name(o,f); ascii(o,".");
    if(!ASK(manager,line)) return;
    /* The names are read before the trade: the ratings and lists are the ones he agreed to. */
    o=ascii(line,"Trade complete. You join the "); o=club_name(o,to,1); o=ascii(o,". The ");
    o=club_name(o,from,0); o=ascii(o," get "); o=return_name(o,f); ascii(o,".");
    fill_record(f,p);
    if(!((u32 (FC *)(u32 *,u32,u32))REACHED(0x348171))((u32 *)home_record,0,manager)) {
        NOTICE(manager,home_text_failed); return;
    }
    home_offer_count=0;
    settle_move(manager,from);
    NOTICE(manager,line);
}

void FC home_club_take(u32 manager);
void FC home_release_open(u32 manager) {
    u8 *p; u32 i;
    if(top(manager)!=(u32)home_moves || !(p=ready(manager,0))) return;
    if(S(24)==3 && !ASK(manager,home_text_release_ask)) return;
    for(i=0;i<32;i++) row(home_club_rows,i,W(CLUB(i),0x104),home_club_take);
    W(home_club_rows,52*32)=3;
    CALL2(0x6e390,manager,(u32)home_clubs);
}
/* The FA list row of MyPlayer: how many times he is on it (1 for a free agent, 0 under contract). */
static NI u32 listed(u8 *p) {
    u8 *root=(u8 *)G(0xB72918); u32 i,n=0;
    for(i=0;i<W(root,0x38);i++) if(W(W(root,0x3c),4*i)==(u32)p) n++;
    return n;
}
/* What the game's payroll count (0xC3F00) charges for a man: this year's salary and his bonus share. */
static NI int cap_cost(u8 *p) {
    u32 w=W(p,0x24);
    return (int)CALL1(0xe6380,p)+((int (FC *)(u32,u32,u32))0xe6020)(*(u16 *)(p+10),w>>20&15,w>>24&15);
}
/* The club pays what its cap allows: over the cap the game would refuse to finish the season (0x248193). His price
 * comes down to the room, never under the league's smallest deals. True when it came down. */
static NI u32 fit_cap(u8 *p,u8 *t) {
    u16 *price=(u16 *)(p+10); u32 cut=0; int room;
    CALL1(0xc3f00,t);
    room=((int (FC *)(u8 *,u32,u32))0x13eca0)(t,1,0)-(int)W(t,0x124);
    while(cap_cost(p)>room && *price>23*(W(p,0x24)&15)) { *price-=1+*price/64; cut=1; }
    return cut;
}

void FC home_club_take(u32 manager) {
    u16 line[256],*o; u32 club=cursor(manager),limit,old,years,cut; u8 *p,*from,*t,saved[84];
    if(top(manager)!=(u32)home_clubs || club>=32 || !hub(manager)) return;
    resolve_team();
    if((S(24)!=3 && S(24)!=4) || !(p=(u8 *)primary())) return;
    from=S(24)==3?(u8 *)S(2588):0; t=CLUB(club);
    if(!(limit=limit_of(t)) || listed(p)!=(from?0u:1u)) { NOTICE(manager,home_text_full); return; }
    o=ascii(line,"Sign with the "); o=club_name(o,t,1); *o++='?';
    if(from) { o=ascii(o," The "); o=club_name(o,from,0); o=ascii(o," release you."); }
    if(t!=from && t[0x11c]>=limit) ascii(o," They cut one player to make room.");
    if(!ASK(manager,line)) return;
    while(t!=from && t[0x11c]>=limit) {
        old=t[0x11c]; CALL2(0x2bf9a0,t,limit-1);
        if(t[0x11c]>=old) { NOTICE(manager,home_text_full); return; }
    }
    copy(saved,p,84);
    CALL1(0x2bb6e0,p);   /* pending offers that name him go, as after every native move */
    if(from) ((void (FC *)(u8 *,u8 *,u32,u32))0x2bd900)(from,p,0,1);
    /* 2 to 4 years: the CPU clubs' own free-agent range (0x322D98). */
    ((void (FC *)(u8 *,u32,u32,u32))0x3228a0)(p,2,4,0);
    cut=fit_cap(p,t);
    ((void (FC *)(u8 *,u8 *,u32))0x2bd260)(p,t,1);
    /* A new deal with his own club is no move: the captain marks (nfl2k5_captains, +13 bits 4..7) stay as they were. */
    if(t==from) p[13]=(u8)((p[13]&15)|(saved[13]&0xf0));
    if(!CALL2(0xc3ee0,t,p)) {
        copy(p,saved,84);
        if(from) {
            /* The place he just left is still free. The practice squad append checks the whole league and may refuse a
             * second time, so then his slot is written directly: he is never left without a club. The practice squad's
             * men stand right behind the active ones and move up by one. */
            if(!CALL2(0xc3ee0,from,p) && from[0x11c]<65) {
                u32 i; for(i=64;i>from[0x11c];i--) W(from,4*i)=W(from,4*i-4);
                W(from,4*i)=(u32)p; from[0x11c]++;
            }
            settle_move(manager,0); CALL1(0xc3f00,from);
        }
        NOTICE(manager,home_text_full); return;
    }
    /* The native choice of "released" or "waived" (0x2BD923), read before the record is his new club's. */
    if(from) log_move((W(p,0x24)>>8&31)>=4 && STAGE!=9 && !(STAGE==8 && WEEK>6)?9:8,p,from,0,1);
    else CALL2(0x2425c0,G(0xB72918)+0x38,p);
    years=W(p,0x24)&15;
    log_move(1,p,t,years,1);
    settle_move(manager,from);
    o=ascii(line,"Signed. You join the "); o=club_name(o,t,1); o=ascii(o," on a ");
    o=number(o,(int)years); o=ascii(o," year contract.");
    if(cut) ascii(o," They were tight under the cap, so the deal is below your market price.");
    NOTICE(manager,line);
}

/* ---- panels --------------------------------------------------------------- */
static NI void header(u8 *t) {
    u16 line[56],*o; u32 a=CALL1(0x68d70,t),b=CALL1(0x68dc0,t),k,n,w;
    quad(L,88,R,138,alpha(a,0xf0),alpha(b,0xf0),alpha(a,0xf0),alpha(b,0xf0),0);
    box(L,138,R,141,alpha(b,0xff));
    club_name(line,t,1); fit_left(line,L+12,115,R-L-24,1,0,0xffffffff);
    /* What the game counts for one week (0xC75A0 wins, 0xC7620 losses, 0xC76A0 ties), over the season's weeks (17, or 18 with the
     * longer season). Its sums for the year (0xC7720, 0xC7750, 0xC7780) go on into the playoffs, which are no part of a record. */
    for(o=line,k=0xc75a0;k<=0xc76a0;k+=0x80) {
        for(n=0,w=0;w<*(volatile u8 *)0x5151c4;w++) n+=((u32 (FC *)(u8 *,u32))k)(t,w);
        *o='-'; o=number(o+1,(int)n);
    }
    if(!n) o[-2]=0;                                                             /* ties only when there are some */
    text_left(line+1,L+12,132,3,0xffffffff);
}
static NI void card(int y,const char *caption,const u16 *value,u32 accent) {
    u16 line[48];
    box(L,y,R,y+44,0xc0101820); box(L,y,L+3,y+44,accent);
    ascii(line,caption); text_left(line,L+12,y+15,3,0xffc8c8c8);
    fit_left(value,L+12,y+34,R-L-20,0,3,0xffffffff);
}
/* His place on that club's chart: "STARTER, QB1", "BACKUP, WR5". */
static NI void role_card(int y,u8 *t,u8 *p) {
    u16 line[64],*o; u32 pool=pool_of(p),n,starts;
    if(t==(u8 *)S(2588)) {   /* his own club: the chart itself, by Career Home's rule */
        n=p[41]>>2&7; starts=!bench(p);
    } else { n=ahead(t,pool,(int)RATE(p),p,0); starts=n<TN_SEATS[pool]; }
    o=ascii(line,starts?"STARTER, ":"BACKUP, "); o=put(o,(const u16 *)G(0x4F26D0+4*p[0x35]),4);
    number(o,(int)n+1);
    card(y,t==(u8 *)S(2588)?"YOUR PLACE":"YOUR PLACE THERE",line,starts?0xff30c050:0xffe0a030);
}
/* The club list: MyCareer starts MyPlayer wherever he signs, so name the best man he joins; green when MyPlayer is better. */
static NI void rival_card(int y,u8 *t,u8 *p) {
    u16 line[64]; u32 i,pool=pool_of(p); int top_rate=-1; u8 *best=0;
    for(i=0;i<t[0x11c] && i<65;i++) {
        u8 *q=(u8 *)W(t,4*i); int now;
        if(!q || q==p || pool_of(q)!=pool || !tn_present(q)) continue;
        if((now=(int)RATE(q))>top_rate) { top_rate=now; best=q; }
    }
    if(best) man_name(line,best); else ascii(line,"NOBODY");
    card(y,"BEST AT YOUR POSITION NOW",line,(int)RATE(p)>top_rate?0xff30c050:0xffe0a030);
}
static NI void moves_draw(u32 manager,u32 screen) {
    u16 line[160],*o; u8 *p=(u8 *)primary(),*t=(u8 *)S(2588); u32 i=cursor(manager);
    if(!p) return;
    if(screen==(u32)home_moves) {
        if(t) {
            header(t);
            o=number(line,(int)(W(p,0x24)&15)); ascii(o,W(p,0x24)%16==1?" YEAR LEFT":" YEARS LEFT"); card(148,"CONTRACT",line,0xffc8c8c8);
            role_card(198,t,p);
        }
        ascii(line,CALL2(0x247d10,0,0)?"OPEN":"CLOSED UNTIL AFTER THE SEASON");
        card(248,"TRADES",line,CALL2(0x247d10,0,0)?0xff30c050:0xffe03838);
        text(home_text_moves_note,320,404,0,0xffffffff);
    } else if(screen==(u32)home_offers) {
        if(i<home_offer_count) {
            const struct offer *f=&home_offer[i]; int y=232; u32 k,n=(f->man[0]!=0)+(f->man[1]!=0);
            for(k=0;k<3;k++) n+=(f->pick[k]&63)!=0;
            header(t=CLUB(f->club)); role_card(148,t,p);
            o=club_name(line,(u8 *)S(2588),0); ascii(o," GET");
            box(L,198,R,(int)(224+17*n),0xc0101820); box(L,198,L+3,(int)(224+17*n),0xffc8c8c8);
            text_left(line,L+12,213,3,0xffc8c8c8);
            for(k=0;k<5;k++) {
                if(k<2?!f->man[k]:!(f->pick[k-2]&63)) continue;
                if(k<2) man_name(line,(u8 *)f->man[k]);
                else {
                    u32 w=f->pick[k-2]; o=pick_name(line,w);
                    if((w>>6&63)!=f->club) { o=ascii(o," ("); o=club_name(o,CLUB(w>>6&63),0); ascii(o,")"); }
                }
                fit_left(line,L+12,y,R-L-20,0,3,0xffffffff); y+=17;
            }
        }
        text(home_text_offers_note,320,404,0,0xffffffff);
    } else {
        if(i<32) {
            u32 limit=limit_of(t=CLUB(i));
            header(t);
            if(t==(u8 *)S(2588)) role_card(148,t,p); else rival_card(148,t,p);
            o=number(line,t[0x11c]); ascii(o,t==(u8 *)S(2588)?" PLAYERS, YOUR TEAM NOW":
                t[0x11c]>=limit?" PLAYERS, ONE IS CUT FOR YOU":" PLAYERS, ROOM FOR YOU");
            card(198,"ROSTER",line,0xffc8c8c8);
        }
        text(home_text_clubs_note,320,404,0,0xffffffff);
    }
}
