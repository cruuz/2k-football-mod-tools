// Player tables (roster and contracts, free agents, trades): every rating side by side.
// The game's table engine keeps the rows, the row cursor, the buttons and the sort. It holds ONE number per row, the
// key of the column we sort by; all columns are read from the player record while drawing.
#include "../menu_look/shown.h"
#include "../mynfl_pages/spot.h"
#include "reorder.h"
#include "../menu_look/positions.h"
typedef U (FAST *F1)(U);
typedef U (FAST *F2)(U, U);
typedef U (FAST *F3)(U, U, U);
#define B(a) (*(volatile unsigned char *)(a))
#define MODE  V(0xacecd0)                   // 2 = MyNFL
#define HISTORIC (MODE == 5)                // an old team: its players' birth years say nothing about their age then
#define CLUB  V(0xacecd4)
#define FREE_AGENTS V(0xaced60)
#define CLUB_RECORD ((F1)0x2b8140)
#define TARGETS 0x3630c0                    // the count function of the men a person has made an offer to
#define CLUBS()  ((U (*)(void))0x2b80f0)()
#define LIST(menu, msg) ((F2)0xf40f0)(menu, msg)
#define SOUND(s) ((void (FAST *)(U))0x14d390)(s)
#define CURSOR_SOUND 0xe839f4

U draft_words(W *left, W *right, W *wait) __attribute__((weak));       // tools/mynfl_pages/phone.c
void draft_buttons(void) __attribute__((weak));                         // the same file
// The offer so far, drawn into the free space under a short table. Belongs to the front office pages; missing = nothing.
void trade_offer(const Area *free, U club_shown) __attribute__((weak));
// Create Team's players and the pages with the team needs: the box with the positions under the table (tools/roster_table/needs.c).
void needs_box(const Area *box, U club, U choose) __attribute__((weak));
U marked(U man) __attribute__((weak));
#define CHOOSE_PAGE 0x571e58
#define NEEDS_PAGE(p) ((p) == 0x582ea0 || (p) == 0x583040 || (p) == 0x583230 || (p) == 0x583470)      // needs, needs in the draft, combine, wire
#define TRADE_PAGE 0x55a0f0
#define BLOCK_PAGE 0x55a31c
#define AGENTS_PAGE 0x53ec38
#define DRAFT_PAGE 0x5603e4
extern const U season_base;                 // first season of the disc, 2026 on ours
typedef struct { U sort, up, cursor, page, all, home, first, sheet, man; } Look;      // how the person left a page
typedef struct {
  U sort, up, cursor, page, all, home, first, sheet, man, mine, fresh, return_to;      // starts like a Look
  Look kept[8];                             // by the place of the page in the game's stack of pages
} Roster;
Roster roster;                              // our own writable words

enum { NO, NAME, POS, AGE, OVR, FIXED, RATING = FIXED,
       SPD = RATING, AGL, STR, JMP, PST, STM, AGG, CON, KPW, KST, DUR, CVR, RRT, TKL, BTK, PAC, PRC, CAT, RBK, PBK, SEC,
       PRS, RCO, KAC, LDR, COM, SCR, CONTRACT,
       EXP = CONTRACT, YEARS, LEFT_, SALARY, VALUE, PENALTY, HEALTH, END,
       // a prospect of the draft: only what the game itself shows of him, never his ratings
       SCOUTED = END, FORTY, BENCH, JUMP, SHUTTLE, HANDS, GPA, TALL, HEAVY, LAST, AS_LISTED, ASKS, STATUS };
#define RECORD(c) (0x541288 + 0xb0 * ((c) - SPD))
_Static_assert(SCR - SPD == (0x542468 - 0x541288) / 0xb0, "the game's record list");

// What counts at a position comes first; the rest follows in the order of the common list.
static const unsigned char common[] = {SPD, AGL, STR, PAC, PST, BTK, CAT, RRT, RBK, PBK, PRS, TKL, RCO, CVR,
                                       PRC, SCR, COM, LDR, SEC, JMP, STM, DUR, CON, AGG, KPW, KAC};
#define RATINGS (sizeof common)
enum { QB, K, P, WR, CB, FS, SS, HB, FB, TE, OLB, ILB, C, G, T, DT, DE, ALL };
static const unsigned char first_ones[][11] = {
  [QB] = {PAC, PST, PRC, COM, SCR, LDR, SPD, AGL, STR, SEC},
  [K] = {KPW, KAC, CON, COM},
  [WR] = {SPD, AGL, CAT, RRT, JMP, STR, SEC, BTK, RBK, STM},
  [CB] = {CVR, SPD, AGL, JMP, TKL, CAT, STR, RCO, PRS, AGG},
  [HB] = {SPD, AGL, BTK, SEC, CAT, STR, RBK, PBK, RRT, STM},
  [TE] = {CAT, RBK, SPD, STR, RRT, PBK, BTK, AGL, JMP, SEC},
  [OLB] = {TKL, RCO, PRS, SPD, CVR, STR, AGL, CAT, AGG, JMP},
  [C] = {RBK, PBK, STR, AGL, SPD, STM, DUR, CON, AGG, LDR},
  [DT] = {PRS, RCO, TKL, STR, SPD, AGL, STM, DUR, AGG, CVR},
};
static const unsigned char group[] = {QB, K, K, WR, CB, CB, CB, HB, HB, TE, OLB, OLB, C, C, C, DT, DT};
// Order when sorting by position: offence, defence, kickers.
static const unsigned char order[] = {0, 15, 16, 3, 12, 14, 13, 1, 2, 4, 10, 11, 7, 6, 5, 9, 8};

typedef struct { unsigned char id[CONTRACT + 8]; U n, per, pages, ratings; } View;
#define PROSPECTS 0x35fd40                  // the draft room's count function: its list is one of prospects

static U live(U menu) { return ((F1)0x6e2d0)(menu); }
static U page_of(U menu) { return V(menu + 8 * V(menu + 0x100)); }
static U table_of(U menu) { return live(menu) + 0x65c; }
static U sheet_of(U t) { return V(V(t + 0x5c)); }
static U filter_of(U t) { return V(sheet_of(t) + 32); }
U FAST sort_value(U, U, U);
// The one column of our sheets, in the layout of the game's column records: a number, its function, a width.
const U column[44] = {5, 3, (U)sort_value, 0x3029a, [20] = 0x42200000, [26] = 0x27ccd0, 0x10000, (U)u"", [32] = 0x27ccd0, 0x10000, (U)u""};
const int by_column[] = {0, -999};             // what a new page is sorted by
static U ours(U t) { return V(sheet_of(t) + 0x9c) == (U)column; }
#ifdef WITHOUT_DRAFT                       // the player tables' own program: the draft room has its own (tools/mynfl_pages), with this same file
static U prospects(U t) { (void)t; return 0; }
#define ON_DRAFT_PAGE(menu) 0
#else
static U prospects(U t) { return V(sheet_of(t) + 48) == PROSPECTS; }
#define ON_DRAFT_PAGE(menu) (page_of(menu) == DRAFT_PAGE)
#endif
// The two first steps of the offseason, opened from the offseason's list: the same table, but only the men the step is about.
// RETIRING: the mark in his record (bit 3 of byte 8), which the game sets for the whole league at the end of the playoffs (0x2BDB00);
// whoever still has it when the step ends is gone (0x2BD980). EXPIRED: no years left on his contract; at the end of that step the game
// asks each club about them (0x323720). RETIRED: after the first step, out of the league's list of moves, until the draft.
extern const U career_state;               // the installed MyCareer's own words, 0 on a disc without it
#ifdef WITHOUT_DRAFT                       // only the player tables' own program: the MyNFL pages compile this file too
enum { RETIRING = 1, EXPIRED, RETIRED, UNDRAFTED };
#define OFFSEASON_PAGE 0x522828              // the schedule, which shows the list of the six steps in the offseason
#define CONTRACTS_PAGE 0x540650
#define PHASE V(0xe576a4)                   // 1 retirements, 2 re-signings, 3 free agency, 4 combine, 5 draft
#define TASK_VIEW (V(0xc177ec) == 2)        // the schedule page shows the offseason's list
#define TASK_ROW V(0xc177f0 + 0xbc)
#define ANYONE 99
#define MARKED(p) (B((p) + 8) & 8)
#define YEARS_LEFT(p) (V((p) + 0x24) & 15)
static struct { U mode, final, key, n; W man[40]; } off;      // man: numbers of the own men the step began with
#define SHOWN_CHANGES 48                     // 16 bytes each; a club has 7 to 20
static struct { U open, n, first, cursor, made; Change list[SHOWN_CHANGES]; } plan;      // the depth chart's change list, see there
// What a man asks for, kept like the overall: total, years in the upper four bits. It lies in the depth chart's change list, which is
// written anew whenever that opens; the two never stand on the screen together, and our own words have no room for a second place.
typedef struct { U man, asks; } Price;
#define price ((Price *)plan.list)
_Static_assert(sizeof plan.list >= 32 * sizeof(Price), "room for the prices");
static U my_club(void) { return ((U (*)(void))0x13ec80)(); }
static W man_number(U p) { return (W)((p - V(V(0xb72918) + 4)) / 84); }
static U settled(U p) {                                       // one of them with whom an agreement was reached
  if (off.mode == EXPIRED ? !YEARS_LEFT(p) : MARKED(p)) return 0;
  for (U i = 0; i < off.n; i++) if (off.man[i] == man_number(p)) return 1;
  return 0;
}
static U concerned(U p, U mine) { return (off.mode == EXPIRED ? !YEARS_LEFT(p) : MARKED(p)) || (mine && settled(p)); }
static U retired_club(U p) {                                  // whose man he was
  for (U r = 0xe3f070; r < 0xe3f070 + 12 * 600; r += 12) if ((V(r) & 31) == 2 && V(r + 4) == p) return V(r + 8);
  return 0;
}
// UNDRAFTED, step 6: this year's class without a club, except the ones who were drafted and let go again (off.man then holds those).
#define FIRST_YEAR(p) ((V((p) + 0x24) >> 8 & 31) == 1)
static U undrafted(U p) {
  if (!FIRST_YEAR(p)) return 0;
  for (U i = 0; i < off.n; i++) if (off.man[i] == man_number(p)) return 0;
  return 1;
}
// How many men the list has (row = -1), or the man in a row.
static U only(U club, U filter, U row) {
  U n = 0, p;
#define TAKE if (filter == ALL || B(p + 0x35) == filter) { if (n == row) return p; n++; }
  if (off.mode == RETIRED) {
    U whose = club == ANYONE ? 0 : CLUB_RECORD(club);
    for (U r = 0xe3f070; r < 0xe3f070 + 12 * 600; r += 12)
      if ((V(r) & 31) == 2 && (p = V(r + 4)) && V(r + 8) && MARKED(p) && (club == ANYONE || V(r + 8) == whose)) TAKE
  } else if (off.mode == UNDRAFTED) {
    U list = V(0xb72918) + 0x38, all = ((F1)0x2424f0)(list);
    for (U k = 0; k < all; k++) if ((p = ((F2)0x242500)(list, k)) && undrafted(p)) TAKE
  } else if (club == FREE_AGENTS) {
    U list = V(0xb72918) + 0x38, all = ((F1)0x2424f0)(list);
    for (U k = 0; k < all && off.mode == RETIRING; k++) if ((p = ((F2)0x242500)(list, k)) && MARKED(p)) TAKE
  } else for (U i = 0; i < 32; i++) {
    if (club != ANYONE && club != i) continue;
    U t = CLUB_RECORD(i), mine = t == my_club();
    for (U k = 0; k < B(t + 0x11c); k++) if (concerned(p = V(t + 4 * k), mine)) TAKE
  }
#undef TAKE
  return row == ~0u ? n : 0;
}
// One's own draft picks sign by themselves, as they do for the computer's clubs. A pick for whom the club has no roster spot waits as
// an offer of kind 0 (the original's own way, which wrote his contract already) and signs as soon as there is one.
static U in_career(void) {
  U at = career_state;
  return at && V(at) == 0x4251434d && V(at + 4) == 0x31303030 && V(at + 24) - 1 < 6;
}
// Is there a roster spot? The compare at 0x325B9E: with a practice squad it is a call that knows the reserved places.
static U room(U club) {
  if (B(0x325b9e) != 0xe8) return B(club + 0x11c) < 65;
  U a = club, c, d, at = V(0x325b9f) + 0x325ba3;
  __asm__ volatile("call *%3\n\tsbb %%eax, %%eax" : "+a"(a), "=c"(c), "=d"(d) : "r"(at) : "memory", "cc");
  return a;
}
static U settle(U club) {                                      // how many still wait
  U n = 0;
  for (U o = 0xe3c600; o < 0xe3c600 + 16 * 100; o += 16) {
    U p = V(o), w = V(o + 8);
    if (!p || V(o + 4) != club || !(w & 0x3000000) || w & 0x1c000000) continue;
    if (!room(club)) { n++; continue; }
    U deal = V(p + 0x24), pay = V(p + 8);                      // the contract of his pick, written when he was drafted
    V(o + 8) = w & 0xfcffffff;
    U men = B(club + 0x11c);
    ((U (FAST *)(U, U, U))0x325b50)(p, club, 0);
    if (B(club + 0x11c) == men) { V(o + 8) = w; n++; continue; }          // refused after all: he goes on waiting
    V(p + 0x24) = deal;
    *(volatile W *)(p + 10) = pay >> 16;
    ((F1)0xc3f00)(club);
  }
  return n;
}
#define ON_THE_CLOCK ((U (*)(void))0x3254d0)()
// 0x325BE6 and 0x326569, where the original asks who signs the picks: true = he signs now.
U pick_signs(void) { return in_career() ? V(0xe60134) : room(ON_THE_CLOCK); }
// 0x325BA5 and 0x32654C, a full club: the original lets the pick go by. A person's club still makes it, and he waits.
__attribute__((used)) static U pick_waits(void) { return !in_career() && ((F1)0x13ec30)(ON_THE_CLOCK) && ((U (*)(void))0x323040)(); }
__asm__(".globl full_clock\nfull_clock: call pick_waits\n test %eax, %eax\n jnz 1f\n jmp 0x325cf6\n1: jmp 0x325bab\n"
        ".globl full_own\nfull_own: call pick_waits\n test %eax, %eax\n jnz 1f\n jmp 0x3265f8\n1: jmp 0x326552\n"
        // 0x248157, the first thing asked before step 6 ends (ebx = the menu); its own way out returns 0, the step stays
        ".globl leave_step\nleave_step: mov %ebx, %ecx\n call step_stays\n test %eax, %eax\n jnz 1f\n jmp 0x13ec40\n1: add $4, %esp\n jmp 0x2481bb\n");
// 0x24806A, after every step: the original lets a computer club, and a person's one with AUTO SIGN AND CUT on, release its weakest men
// until it is under the cap. After the draft those would be the picks who have just signed, one after the other. So a person's club
// first lets as few as it can go: the weakest ones who earn enough, nobody in their first year. Without that option nobody is released.
static U let_go(U club, int least) {                           // the weakest man who earns that much
  U best = 0, lowest = 0;
  for (U k = 0; k < B(club + 0x11c); k++) {
    U p = V(club + 4 * k), place = B(p + 0x35);
    if (FIRST_YEAR(p) || !YEARS_LEFT(p) || ((F2)0xc3cb0)(club, place) <= (place ? 1u : 2u)) continue;
    if ((int)((F1)0xe6380)(p) < least) continue;
    float worth = ((float (FAST *)(U, U))0x246d80)(p, 0);
    U sure = worth * 1000;
    if (!best || sure < lowest) best = p, lowest = sure;
  }
  if (best) ((U (FAST *)(U, U, U, U))0x2bd900)(club, best, 1, 1);
  return best;
}
static U too_dear(U club) {                                    // over the cap: what the man to go should earn at least
  int cap = ((int (FAST *)(U, U, U))0x13eca0)(club, 1, 0), over;
  ((F1)0xc3f00)(club);
  over = (int)V(club + 0x124) - cap;
  return over <= 0 ? 0 : over < cap / 64 ? over : cap / 64;
}
static void trim(U club) {
  int least;
  if (V(0xe6013c) == 1 && !in_career()) for (U i = 0; i < 40 && (least = too_dear(club)) && let_go(club, least); i++) {}
}
void FAST cap_cut(U club) {
  if (((F1)0x13ec30)(club) && PHASE > 5 && PHASE < 9) trim(club);
  ((F1)0x2bfbe0)(club);
}
// 0x248517, the draft has just ended: the same before the 2026 economy looks at every club (0x248628).
__attribute__((used)) static void draft_ends(void) {
  for (U i = 0; i < 32; i++) if (((F1)0x13ec30)(((F1)0xc4c50)(i))) trim(((F1)0xc4c50)(i));
}
__asm__(".globl draft_over\ndraft_over: pusha\n call draft_ends\n popa\n mov $0xe3c27c, %esi\n ret\n");
__attribute__((used)) U FAST step_stays(U menu) {
  if (in_career()) return 0;
  for (U i = 0; i < 32; i++) {
    U club = ((F1)0xc4c50)(i), n;
    if (!((F1)0x13ec30)(club)) continue;
    for (U tries = 0; tries < 24 && (n = settle(club)); tries++) {
      if (((F1)0x24c080)(6) == 1) {                            // the person does this step: they choose who goes
        W b[128], *e = put_number(put(b, u"Your roster is full. Release "), n);
        put(e, n == 1 ? u" player to make room for your draft pick." : u" players to make room for your draft picks.");
        ((F2)0x14e520)(menu, (U)b);
        off.final = 2;                                         // the page of the own team, not the step's list
        if (club == my_club()) ((F2)0x6e390)(menu, CONTRACTS_PAGE);
        return 1;
      }
      if (let_go(club, 0)) continue;                           // SIM and FRONT OFFICE: the weakest men make the room, no rookies
      U men = B(club + 0x11c);                                 // nobody left who can be spared: the game's own cut
      ((F2)0x2bf9a0)(club, men - n);
      if (B(club + 0x11c) >= men) break;
    }
    trim(club);
  }
  return 0;
}
static void opened(U menu) {
  U at = V(menu + 0x100), phase = PHASE;
  off.mode = 0;
  if (MODE != 2 || !at || page_of(menu) != CONTRACTS_PAGE || V(menu + 8 * (at - 1)) != OFFSEASON_PAGE || !TASK_VIEW) return;
  off.mode = off.final ? phase == 2 ? RETIRED : 0 : phase == 1 ? RETIRING : phase == 2 ? EXPIRED : phase == 6 ? UNDRAFTED : 0;
  if (!off.mode || off.mode == RETIRED) return;
  if (off.mode == UNDRAFTED) {
    U list = V(0xb72918) + 0x38, all = ((F1)0x2424f0)(list), p;
    off.key = my_club() ? settle(my_club()) : 0;                              // picks without a roster spot
    off.n = 0;
    for (U k = 0; k < all; k++) if ((p = ((F2)0x242500)(list, k)) && FIRST_YEAR(p))
      for (U r = 0xe3f070; r < 0xe3f070 + 12 * 600; r += 12)
        if ((V(r) & 31) == 4 && V(r + 4) == p && off.n < sizeof off.man / sizeof *off.man) { off.man[off.n++] = man_number(p); break; }
    return;
  }
  U t = my_club(), key = V(0xe576b8) << 4 ^ phase ^ t;
  if (off.key != key) { off.key = key; off.n = 0; }
  for (U k = 0; t && k < B(t + 0x11c); k++) {
    U p = V(t + 4 * k), i = 0;
    while (i < off.n && off.man[i] != man_number(p)) i++;
    if (i == off.n && i < sizeof off.man / sizeof *off.man && concerned(p, 0)) off.man[off.n++] = man_number(p);
  }
}
// START on a row of the offseason's list. The game does nothing on a step that is over: the first one shows who retired. Only while
// step 2 runs: at its end 32 clubs re-sign their men, and the game's log of 600 moves, which alone knows a retired man's club, is full.
void __attribute__((stdcall)) task_start(U menu) {
  off.final = TASK_VIEW && !TASK_ROW && PHASE == 2;
  if (off.final) ((F2)0x6e390)(menu, CONTRACTS_PAGE);
  else ((void (__attribute__((stdcall)) *)(U))0x24cd20)(menu);
}
// The offer he would sign, by the game's own function for its contract page (0x3235F0). It reads nothing but these words of an offer.
static U asks(U p) {
  U i = p / 84 & 31;
  if (price[i].man != p) {
    U years = 0, form[4] = {0}, o[4] = {p, 0, (off.mode == UNDRAFTED ? 3 : off.mode == RETIRING ? 2 : 1) << 26 | (V(p + 0x24) >> 13 & 7) << 8, 0};
    ((void (FAST *)(U, U *, U *, U *, U *))0x3235f0)((U)o, &years, form, form + 2, form + 1);
    price[i].man = p;
    price[i].asks = (form[0] & 0xfffffff) | years << 28;
  }
  return price[i].asks;
}
// What he was paid in the last season of a contract that is up (the game's own column says 0 then): salary and his part of the bonus.
static U last_salary(U p) {
  U c = V(p + 0x24), n = c >> 24 & 15, amount = *(volatile W *)(p + 10), bonus = c >> 20 & 15;
  if (!n) return 0;
  return ((U (FAST *)(U, U, U, U, U))0xe6040)(amount, c >> 16 & 15, bonus, n - 1, n) + ((U (FAST *)(U, U, U))0xe6020)(amount, bonus, n);
}
static Text status(U p, U team) {
  U mine = team == my_club();
  if (off.mode == RETIRED) return u"RETIRED";
  if (off.mode == EXPIRED) return YEARS_LEFT(p) ? u"RE-SIGNED" : u"CONTRACT UP";
  return !MARKED(p) ? u"STAYING" : mine && !(V(p + 0x24) >> 13 & 7) ? u"WANTS TO RETIRE" : u"RETIRING";
}
#define STEP off.mode
#define LISTED (STEP && STEP != UNDRAFTED)     // the undrafted have the free agents' columns
#else
#define STEP 0
#define LISTED 0
#endif
static U everybody(U filter) { return roster.all && (filter != ALL || STEP); }

static U club_of(U t) { return V(t + 0x68); }                  // a trade page has its own
static U with_contracts(U t) { return MODE == 2 && club_of(t) != FREE_AGENTS; }
static void view(View *v, U t) {
  U seen = 0, filter = filter_of(t), contracts = with_contracts(t) && !(STEP && !LISTED);
  v->n = 0;
#ifdef WITHOUT_DRAFT
  if (LISTED) {                                               // one page: what counts for this step
    v->id[v->n++] = EXP;
    if (STEP != RETIRED) { v->id[v->n++] = SALARY; v->id[v->n++] = ASKS; }
    v->id[v->n++] = STATUS;
    v->ratings = 0; v->per = 7; v->pages = 1;
    return;
  }
#endif
  if (prospects(t)) {
    for (U i = SCOUTED; i < LAST; i++) v->id[v->n++] = i;
    v->ratings = v->per = v->n;
    v->pages = 1;
    return;
  }
  if (filter < ALL)
    for (const unsigned char *p = first_ones[group[filter]]; *p; p++) { v->id[v->n++] = *p; seen |= 1u << (*p - SPD); }
  for (U i = 0; i < RATINGS; i++)
    if (!(seen >> (common[i] - SPD) & 1)) v->id[v->n++] = common[i];
  v->ratings = v->n;
  if (contracts) for (U i = CONTRACT; i < END; i++) v->id[v->n++] = i;
  v->per = page_w > 1500 ? 14 : 7;
  v->pages = (v->ratings + v->per - 1) / v->per + (contracts ? page_w > 1500 ? 1 : 2 : 0);
}
// First column and number of columns of a page. The contract has pages of its own, its texts are wider.
static U span(const View *v, U page, U *count) {
  U rated = (v->ratings + v->per - 1) / v->per, wide = page >= rated, per = !wide ? v->per : page_w > 1500 ? 7 : 4;
  U at = wide ? v->ratings + (page - rated) * per : page * per, end = wide ? v->n : v->ratings;
  *count = end - at < per ? end - at : per;
  return at;
}
static U page_with(const View *v, U i) {
  for (U p = 0; p < v->pages; p++) { U n, at = span(v, p, &n); if (i >= at && i < at + n) return p; }
  return 0;
}

// ---- values -------------------------------------------------------------------------------------------------------
static U birthday(U p) { return (V(p + 0x18) >> 12 & 15) * 32 + (V(p + 0x18) >> 16 & 31); }
static int seasons(U p) {                                     // current season less the two digit birth year
  int y = (int)((season_base + V(0xe576b8)) % 100) - (int)(V(p + 0x18) >> 21 & 127);
  return y + (y < 0 ? 100 : 0);
}
static int age(U p) { return seasons(p) - (birthday(p) > 9 * 32 + 1); }   // on September 1 of the current season
// The game's own function of a contract column: text back, the number it sorts by in the cell's word +0x28.
static Text contract(U p, U c, int *key) {
  static const U rec[] = {0, 0, 0x540e68, 0x540c58, 0x540d08, 0x540db8};
  U cell[11];
  // The club is only asked whether it is the free agents' stop. Whoever comes here is under contract, but the word CLUB keeps the last
  // list looked at: after the free agents every value on the depth chart and in a trade would read "-".
  Text s = (Text)((F3)V(rec[c - CONTRACT] + 8))(p, FREE_AGENTS ^ 1, (U)cell);
  if (key) *key = cell[10];
  return s;
}
// The numbers of the draft, from the game's own columns. A float comes back in hundredths.
__attribute__((unused)) static int measured(U p, U c) {
  static const U number[] = {0x31d0e0, 0x31d110, 0x31d180, 0x31d210, 0x31d240, 0x31d2d0};
  U at = number[c - FORTY];
  if (c == BENCH || c == HANDS) return ((F1)at)(p);
  return (int)(((float (FAST *)(U))at)(p) * 100 + .5f);
}
static int value(U p, U c) {
  if (c >= RATING && c < CONTRACT) return shown_rating(p, c - RATING);
  int k = 0;
#ifdef WITHOUT_DRAFT
  if (c == ASKS) return asks(p) & 0xfffffff;
  if (c == STATUS) return concerned(p, 0);
  if (c == SALARY && STEP && !YEARS_LEFT(p)) return last_salary(p);
#endif
  switch (c) {
    case AS_LISTED: return 0;
#ifndef WITHOUT_DRAFT
    case SCOUTED: return *(Text)((F1)0x325780)(p) == 'Y';
    case FORTY: case BENCH: case JUMP: case SHUTTLE: case HANDS: case GPA: return measured(p, c);
    case TALL: return B(p + 0x2b);
    case HEAVY: return B(p + 0x2a) + 150;
#endif
    case NO: return V(p + 0x20) >> 3 & 127;
    case NAME: {
      // Family name, five bits a letter: six letters of it fit the engine's number.
      Text s = (Text)V(p + 0x14);
      for (U i = 0; i < 6; i++) { U l = s && *s ? *s++ & 31 : 0; k = k << 5 | l; }
      return k;
    }
    case POS: return B(p + 0x35) < sizeof order ? order[B(p + 0x35)] : 99;
    case AGE: return seasons(p) * 512 - birthday(p);        // the oldest day first
    case OVR: return shown_overall(p);
    case EXP: return V(p + 0x24) >> 8 & 31;
    case YEARS: return B(p + 0x27) & 15;
    case HEALTH: return hurt(p) ? weeks_out(p) : 0;
    default: contract(p, c, &k); return k;
  }
}
// Names, numbers and positions start at the front, everything else with the largest.
static U upwards(U c) { return c < AGE || c == FORTY || c == SHUTTLE; }     // the fastest first

// ---- what the game's engine calls ---------------------------------------------------------------------------------
// The one column of our sheets: (player, club, cell) -> the number to sort by, always largest first.
U FAST sort_value(U p, U club, U cell) {
  V(cell + 0x28) = club;
  if (!p) return 0;
#ifdef WITHOUT_DRAFT
  if (STEP == RETIRED) {
    U from = ((F1)0xc4ca0)(retired_club(p));
    if (from < 32) V(cell + 0x28) = from;
  } else
#endif
  if (roster.all) {
    // Whose man is it? Kept in the cell, which moves with the row.
    for (U i = 0; i < 32; i++) {
      U t = CLUB_RECORD(i);
      for (U k = 0; k < B(t + 0x11c); k++) if (V(t + 4 * k) == p) V(cell + 0x28) = i;
    }
  }
  int k = value(p, roster.sort);
#ifdef WITHOUT_DRAFT
  if (STEP == RETIRING && roster.all && CLUB_RECORD(V(cell + 0x28)) == my_club()) return (roster.up ? -k : k) + (1 << 30);      // one's own men on top
#endif
  return roster.up ? -k : k;
}
#define COUNT(club, filter) ((F2)0x2b8d90)(club, filter)
#define MAN(club, row, filter) ((F3)0x2b8e20)(club, row, filter)
U FAST row_count(U club, U filter) {
#ifdef WITHOUT_DRAFT
  if (STEP) return only(roster.all ? ANYONE : club, filter, ~0u);
#endif
  if (!everybody(filter)) return COUNT(club, filter);
  U n = 0;
  for (U i = 0; i < 32; i++) n += COUNT(i, filter);
  return n;
}
U FAST row_man(U club, U row, U filter) {
#ifdef WITHOUT_DRAFT
  if (STEP) return only(roster.all ? ANYONE : club, filter, row);
#endif
  if (!everybody(filter)) return MAN(club, row, filter);
  for (U i = 0; i < 32; i++) {
    U n = COUNT(i, filter);
    if (row < n) return MAN(i, row, filter);
    row -= n;
  }
  return 0;
}
static void refresh(U t) { ((void (FAST *)(U))0x174c70)(t); }
// Y: sort by the column under the cursor, again to turn the order round.
void FAST sort_column(U t) {
  if (!ours(t)) { ((void (FAST *)(U))0x170380)(t); return; }
  View v;
  view(&v, t);
  U c = roster.cursor < FIXED ? roster.cursor : v.id[roster.cursor - FIXED];
  roster.up = c == roster.sort ? !roster.up : upwards(c);
  roster.sort = c;
  refresh(t);
}
#ifdef WITHOUT_DRAFT
static U row_club(U t, U row) { return roster.all ? V(V(V(t + 0x3c) + 4 * row) + 0x28) : CLUB; }
// Is there something to talk about with him: a man of one's own who wants to go, or whose contract is up. Or one nobody drafted.
static U to_talk(U p, U club) { return !LISTED || STEP && STEP != RETIRED && club < 32 && CLUB_RECORD(club) == my_club() && concerned(p, 0); }
// The contract talk as the game's own list of options begins it (0x2B8863, 0x2B8810): kind 1 a contract, 2 out of retirement.
static void talk(U menu, U p) {
  if (STEP == RETIRING && ((F1)0x13e3a0)(p)) { ((F2)0x14e520)(menu, 0xe99600); return; }      // the game's own "can't re-sign an injured player"
  U o = ((U (FAST *)(U, U, U, U, U, U, U))0x323140)(p, my_club(), 0, !LISTED ? 3 : STEP == RETIRING ? 2 : 1, 0, 0, 0);
  if (!o) return;
  if (!LISTED) ((F2)0x2425c0)(V(0xb72918) + 0x38, p);         // as the game's options do (0x2B8891); without an agreement he goes back by himself
  ((F1)0x347890)(o);
  if (LISTED) { ((F2)0xf33c0)(0xaced68, menu); V(0xaced94) = 1; }          // back to his row; a free agent's own isn't there any more
  ((F2)0x6e390)(menu, 0x557b2c);
}
#endif
// A on a man of another club: his club is the page's club while his options are open.
void FAST options(U menu, U t, U row) {
  U cells = V(t + 0x3c);
#ifdef WITHOUT_DRAFT
  if (STEP && ours(t)) {
    if (row >= V(t + 0xa4)) return;
    U man = V(V(t + 0x40) + 4 * row);
    if (!man) return;
    if (to_talk(man, row_club(t, row))) talk(menu, man); else ((F2)0x346730)(menu, man);
    return;
  }
#endif
  if (ours(t) && everybody(filter_of(t)) && row < V(t + 0xa4)) CLUB = V(V(cells + 4 * row) + 0x28);
  ((void (FAST *)(U, U, U))0x2b83f0)(menu, t, row);
}

// The game works an overall out anew at every question, a thousand instructions each. A picture asks for the men in sight, 30 on the
// depth chart: the answers stay until a page opens, comes back or gets a button. 6 to 9 are the messages of every picture.
#ifdef WITHOUT_DRAFT
static struct { U man; int n; } known[64];
static void news(U msg) { if (msg < 6 || msg > 9) for (U i = 0; i < 64; i++) known[i].man = 0; }
static int overall(U man) {
  U i = man / 84 & 63;
  if (known[i].man != man) { known[i].n = shown_overall(man); known[i].man = man; }
  return known[i].n;
}
#else
#define news(msg) (void)(msg)
#define overall shown_overall
#endif

// ---- drawing ------------------------------------------------------------------------------------------------------
static Text heading_of(U c, U whole) {
#ifdef WITHOUT_DRAFT
  if (c == ASKS) return whole ? u"WHAT HE ASKS FOR" : u"ASKS FOR";
  if (c == STATUS) return u"STATUS";
  if (STEP == 2 && c == SALARY) return whole ? u"SALARY LAST SEASON" : u"LAST SALARY";
#endif
  static const Text fixed[][2] = {{u"NO", u"JERSEY NUMBER"}, {u"PLAYER", u"NAME"}, {u"POS", u"POSITION"}, {u"AGE", u"AGE"},
                                  {u"OVR", u"OVERALL"}};
  static const Text late[][2] = {{u"EXP", u"YEARS PRO"}, {u"LENGTH", u"CONTRACT LENGTH, YEARS"}, {u"LEFT", u"CONTRACT YEARS LEFT"},
                                 {u"SALARY", u"SALARY THIS YEAR"}, {u"VALUE", u"CONTRACT VALUE"},
                                 {u"PENALTY", u"COST TO RELEASE"}, {u"HEALTH", u"WEEKS OUT"},
#ifndef WITHOUT_DRAFT
                                 {u"SCOUTED", u"SCOUTED"}, {u"40 YD", u"40 YARDS, SECONDS"}, {u"BENCH", u"BENCH PRESS"},
                                 {u"JUMP", u"JUMP, INCHES"}, {u"SHUTTLE", u"SHUTTLE, SECONDS"}, {u"HANDS", u"HANDS, 1 TO 5"},
                                 {u"GPA", u"GRADE AVERAGE"}, {u"HEIGHT", u"HEIGHT"}, {u"WEIGHT", u"WEIGHT, POUNDS"}
#endif
  };
  if (c < FIXED) return fixed[c][whole];
  if (c >= CONTRACT) return late[c - CONTRACT][whole];
  // The words of the player card and of Create Player, in the order of the game's list; its own are of 2004 (Run Coverage, Secure Ball).
  static const Text ratings[] = {u"SPEED", u"AGILITY", u"STRENGTH", u"JUMPING", u"ARM STRENGTH", u"STAMINA", u"AGGRESSIVENESS", u"CONSISTENCY",
    u"KICK POWER", u"KICKING STYLE", u"DURABILITY", u"COVERAGE", u"ROUTE RUNNING", u"TACKLE", u"BREAK TACKLE", u"ACCURACY", u"READ COVERAGE",
    u"CATCH", u"RUN BLOCK", u"PASS BLOCK", u"BALL SECURITY", u"PASS RUSH", u"RUN DEFENSE", u"KICK ACCURACY", u"LEADERSHIP", u"COMPOSURE", u"SCRAMBLE"};
  return whole ? ratings[c - SPD] : c == RCO ? u"RDF" : (Text)V(RECORD(c) + 0x70);
}
__attribute__((unused)) static void feet(W *b, U p) {
  W *e = put_number(b, B(p + 0x2b) / 12);
  *e++ = '-';
  put_number(e, B(p + 0x2b) % 12);
}
static void hundredths(W *b, U n, U one) {                    // 4.42, or 36.5 with one place
  if (one) n = (n + 5) / 10;
  W *e = put_number(b, n / (one ? 10 : 100));
  *e++ = '.';
  if (!one) *e++ = '0' + n / 10 % 10;
  *e++ = '0' + n % 10;
  *e = 0;
}
static Text health(U p, W *b) {
  if (!hurt(p)) return u"HEALTHY";
  U w = weeks_out(p);
  put(put_number(b, w), w == 1 ? u" WEEK" : u" WEEKS");
  return b;
}
static Text years(W *b, U n) { put(put_number(b, n), n == 1 ? u" YEAR" : u" YEARS"); return b; }
static void full_name(W *b, U p) {
  Text f = (Text)V(p + 0x10), l = (Text)V(p + 0x14);
  W *e = b;
  while (f && *f && e < b + 24) *e++ = *f++;
  if (e != b) *e++ = ' ';
  while (l && *l && e < b + 47) *e++ = *l++;
  *e = 0;
}

#define HEADS 129.f
#define TOP 153.f
#define SIGNS 36.f                          // under the rows: page, more above and below
#define BOX 178.f                           // the chosen man
#define GAP 12.f
#define ROW 38.f
#define LEFT_EDGE 96.f
#define RIGHT_EDGE (page_w - 96)
static const short fixed_x[] = {132, 166, 594, 664, 740};      // right edges, the name's is its left edge
static float column_x(U i, U n, U wide, U draft) {
  static const short tests[] = {795, 900, 1005, 1100, 1220, 1320, 1400, 1510};
  if (draft && page_w > 1500) return i < 8 ? tests[i] : RIGHT_EDGE;
  static const short late[] = {835, 940, 1065, 1195, 1330, 1465};
  if (LISTED) return i + 1 == n ? RIGHT_EDGE : n < 4 ? 860 : (page_w > 1500 ? 1 : .76f) * (i == 2 ? 1290 : 830 + 170 * i);
  if (wide && page_w > 1500) return i < 6 ? late[i] : RIGHT_EDGE;
  float from = wide ? 850 : 820;
  return n > 1 ? from + (RIGHT_EDGE - from) * i / (n - 1) : from;
}
static void head(U c, float x, U is_cursor) {
  Text s = heading_of(c, 0);
  float h = c < FIXED || c >= CONTRACT ? 16 : 15, w = text_width(s, h), l = c == NAME ? x : x - w;
  if (is_cursor) plate(l - 6, HEADS - 13, l + w + 6, HEADS + 13, 4, 0xff3a3e45);
  text(l, HEADS, s, h, 0, is_cursor || c == roster.sort ? NOW : OVER, LEFT);
  if (c == roster.sort) {
    float m = l + w / 2;
    for (int i = 0; i < 6; i++) { float y = HEADS + 13 + i, d = roster.up ? i + 1 : 6 - i; fill(m - d, y, m + d, y + 1, WHITE, WHITE); }
  }
}
static U offers(U p, float x, float m, U room);
static void row_plate(float y, float high) { row(72, page_w - 72, y - 1, y + high + 1, ROW_COMING, 1); }
static float fact(float x, float y, Text name, Text words, float room) {
  float a = text(x, y, name, 16, 0, OVER, LEFT), b = text(x, y + 32, words, 21, room, NORMAL, LEFT);
  return x + (a > b ? a : b) + 48;
}
static Text short_word(U c) { return c == FORTY ? u"40 YARDS" : heading_of(c, 1); }      // under a figure of the box
// The chosen man under the rows: the lit box, and in calm words what no column of the page in sight says.
static W *money(W *at, int v);
static void chosen(U p, U team, Text plate_words, U with_age, U contracts, U draft, float y, float end) {
  Area box = {72, y, page_w - 72, end}, f;
  W b[48], old[12], *e;
  U out = !draft && hurt(p);
  if (out && can_play_hurt(p)) put(put_number(b, overall_now(p)), u" TODAY"); else out = 0;
  Person who = {p, team, plate_words, out ? b : draft ? value(p, SCOUTED) ? u"SCOUTED" : u"NOT SCOUTED" : 0, draft ? -1 : overall(p), u"OVERALL", with_age ? old : 0};
  put_number(put(old, u"AGE "), age(p));
  person_box(&box, &who, &f);
  float x = f.x0, m = f.y0 + 12;
  U place = B(p + 0x35);
  static const unsigned char tests[] = {FORTY, BENCH, JUMP};
  float centre = f.x1 - 66, before = 0;
  for (U i = 3; place < sizeof group && i-- > 0;) {            // what counts most at his position; of a prospect his tests. From the right
    U c = draft ? tests[i] : first_ones[group[place]][i];
    float half = text_width(short_word(c), 13) / 2, at = centre - 146 * (2 - i), top = y + (end - y) * .2f;
    if (i == 2) {                                              // long words side by side: the last one goes to the edge, the others keep their distance
      if (half + text_width(short_word(draft ? tests[1] : first_ones[group[place]][1]), 13) / 2 + 14 > 146) at = f.x1 + 20 - half;
    } else if (at > before - 14 - half) at = before - 14 - half;
    before = at - half;
    if (draft && c != BENCH) hundredths(b, value(p, c), c == JUMP); else put_number(b, value(p, c));
    text(at, top, b, 30, 0, NOW, MIDDLE);
    text(at, top + 31, short_word(c), 13, 0, OVER, MIDDLE);
  }
  if (draft) {                                               // no club, no contract, and his injuries are the scouts' business
    U school = V(p);
    if (school && V(school)) x = fact(x, m, u"COLLEGE", (Text)V(school), 420);
    if (!HISTORIC) { put_number(b, age(p)); fact(x, m, u"AGE", b, 0); }
    return;
  }
  out = hurt(p);
  U bids = contracts == 2 ? offers(p, x, m + 16, out ? 2 : 3) : 0;
  if (bids) x += 300 * bids;
  else if (contracts == 2) x = fact(x, m, u"OFFERS", u"NONE YET", 0);
#ifdef WITHOUT_DRAFT
  else if (contracts == 3) {
    U a = asks(p);
    years(put(money(b, a & 0xfffffff), u", "), a >> 28);
    x = fact(x, m, u"ASKS FOR", b, 0);
  }
#endif
  else if (contracts) {
    years(b, B(p + 0x27) & 15);
    for (e = b; *e; e++) {}
    put(put(e, u", "), contract(p, VALUE, 0));
    x = fact(x, m, u"CONTRACT", b, 0);
    Text left = contract(p, LEFT_, 0);                         // "3 yrs", expiring, retiring, not signed
    if ((U)(*left - '0') < 10) left = years(b, V(p + 0x24) & 15);
    x = fact(x, m, u"LEFT", left, 0);
  }
  if (bids == 3) return;
  if (out) {
    hurt_cross(x + 7, m);
    text(x + 24, m, u"INJURY", 16, 0, OVER, LEFT);
    e = put(put(b, injury_name(p)), u", ");
    health(p, e);
    text(x, m + 32, b, 21, f.x1 - x, NORMAL, LEFT);
  } else fact(x, m, u"HEALTH", u"HEALTHY", 0);
}
// Under the rows: what the chosen column is called, how many men are above and below, which page of numbers this is.
static void signs(const View *v, float foot, U n, U rows) {
  U k, at = span(v, roster.page, &k);
  Body b = {{0, 0, 0, 0}, {0, 0, 0, 0}, {LEFT_EDGE, foot - 30, RIGHT_EDGE, foot}};
  if (v->id[0] < SCOUTED || roster.cursor >= FIXED)
    text(LEFT_EDGE, foot - 19, roster.cursor >= FIXED ? heading_of(v->id[roster.cursor - FIXED], 1) : heading_of(roster.cursor, 1), 16, 320, OVER, LEFT);
  (void)at;
  if (v->pages > 1) { more_columns(&b, roster.page, v->pages); b.strip.x1 -= 300; }
  more_rows(&b, roster.first, n > roster.first + rows ? n - roster.first - rows : 0);
}

static U ink_of(int n, U on) { return on ? n >= 90 ? INK : n >= 70 ? 0xff50555c : 0xff8d9299 : n >= 90 ? NOW : n >= 70 ? NORMAL : DONE; }
#ifdef WITHOUT_DRAFT
static void cell(U p, U c, float x, float m, U on, U team) {
#else
#define cell(p, c, x, m, on, team) (cell)(p, c, x, m, on)
static void (cell)(U p, U c, float x, float m, U on) {
#endif
  W b[24];
  Text s = b;
  U ink = on ? INK : NORMAL;
#ifdef WITHOUT_DRAFT
  if (c == STATUS) {
    s = status(p, team);
    if (!on && team == my_club()) ink = NOW;
  } else if (c == ASKS || (c == SALARY && STEP && !YEARS_LEFT(p))) {
    U a = c == ASKS ? asks(p) : last_salary(p);
    if (c == ASKS ? !concerned(p, 0) : !a) { s = u"-"; ink = ink_of(0, on); }
    else {
      W *end = money(b, a & 0xfffffff);
      if (c == ASKS) years(put(end, u", "), a >> 28);
    }
  } else
#endif
  if (c < CONTRACT) {
    int n = value(p, c);
    ink = ink_of(n, on);
    put_number(b, n);
  }
#ifndef WITHOUT_DRAFT
  else if (c == SCOUTED) { s = value(p, c) ? u"YES" : u"NO"; if (*s == 'N') ink = ink_of(0, on); }
  else if (c == BENCH || c == HANDS || c == HEAVY) put_number(b, value(p, c));
  else if (c == TALL) feet(b, p);
  else if (c > SCOUTED) hundredths(b, value(p, c), c == JUMP || c == GPA);
#endif
  else if (c == EXP || c == YEARS) put_number(b, value(p, c));
  else if (c == HEALTH) { s = health(p, b); if (!hurt(p)) ink = ink_of(0, on); }
  else if (*(s = contract(p, c, 0)) == '0') { s = u"0"; ink = ink_of(0, on); }
  text(x, m, s, 18, 0, ink, RIGHT);
}

// ALL CLUBS is one more stop, right before the club the page was opened with. Only with a position chosen.
// How many clubs the list goes through: table + 0xB0. The free agents and the trading block have none, there the game does nothing.
static U clubs_change(U t) { return !(STEP && !LISTED) && V(t + 0xb0) > 1 && CLUBS() > 1 && V(sheet_of(t) + 48) == (U)row_count; }  // trades keep their two
static U stop_before(U t) { return clubs_change(t) && !roster.all && (filter_of(t) != ALL || STEP) && CLUB == roster.home; }

static W *money(W *at, int v) {                              // the game's own writing, "49.37M"
  ((void (FAST *)(int, W *))0x31e580)(v, at);
  for (; *at; at++) if (*at >= 'a' && *at <= 'z') *at -= 32;
  return at;
}
// The club's money and men at the right end of the title line; the game had them in a box under its table.
static float fact_of(float x, Text name, Text words, U colour) {      // small name, large number under it; the next goes left of it
  text(x, 31, name, 14, 0, OVER, RIGHT);
  text(x, 60, words, 22, 0, colour, RIGHT);
  float a = text_width(name, 14), b = text_width(words, 22);
  return x - (a > b ? a : b) - 28;
}
static void club_line(U club, U days) {
  W b[32];
  int salary = V(club + 0x124), room = ((int (FAST *)(U, U, U))0x13eca0)(club, 1, 0) - salary;
  U n = days ? days : B(club + 0x11c), most = days ? n : ((U (*)(void))0x247af0)();      // the game's own limit: 65 before the season, then 53
  W *e = put_number(b, n);
  if (!days) put_number(put(e, u" OF "), most);
  float x = fact_of(RIGHT_EDGE, days ? u"DAYS LEFT" : u"PLAYERS", b, n > most ? 0xffff5a4d : NORMAL);
  money(b, salary);
  x = fact_of(x, u"SALARY", b, NORMAL);
  money(b, room);
  fact_of(x, u"CAP ROOM", b, room < 0 ? 0xffff5a4d : NOW);
}
// What clubs have on the table for a free agent: up to three, as the game lists them. 0 = none.
static U offers(U p, float x, float m, U room) {
  U o[3] = {0, 0, 0}, n = 0;
  W b[32];
  ((void (FAST *)(U, U *, U))0x323cd0)(p, o, 0);
  for (U i = 0; i < 3; i++) {
    if (!o[i] || n == room) continue;
    U club = V(o[i] + 4);
    logo(club, x + 18, m, 44);
    text(x + 50, m - 16, (Text)V(club + 0x104), 16, 0, OVER, LEFT);
    W *e = money(b, ((U (FAST *)(U))0xe5ff0)(*(volatile W *)(o[i] + 12)));
    years(put(e, u", "), B(o[i] + 10));
    text(x + 50, m + 16, b, 18, 0, NORMAL, LEFT);
    x += 300;
    n++;
  }
  return n;
}
// The trading block: the three places of the club, the one A fills next is bright.
static void on_the_block(const Area *a, U club) {
  W b[48];
  U n = 0, place = V(0xcb8c54);
  float step = (a->x1 - a->x0 - 230) / 3, m = (a->y0 + a->y1) / 2;
  glass(72, a->y0, page_w - 72, a->y1, wing_colour(club), 0);
  text(a->x0, m, u"ON THE BLOCK", 20, 0, NOW, LEFT);
  for (U r = 0xe3c2b8; r < 0xe3c600 && n < 3; r += 0x3c) {
    if (V(r) != 1 || V(r + 8) != club) continue;
    U man = V(r + 12), pick = V(r + 24) & 63;
    if (man) full_name(b, man);
    else put_number(put(b, u"PICK, ROUND "), pick);
    text(a->x0 + 230 + step * n, m, b, 20, step - 24, n == place ? NOW : NORMAL, LEFT);
    n++;
  }
  for (; n < 3; n++) text(a->x0 + 230 + step * n, m, u"PLAYER OR PICK", 18, step - 24, n == place ? NORMAL : 0xff4a5058, LEFT);
}

#ifdef WITHOUT_DRAFT                       // only in the player tables' own program: the MyNFL pages compile this file too and must not change with it
// The same on FRONT OFFICE > TRADING BLOCK, the box under the offers: the common menus call it where the page's own pass (0x3491A0)
// drew three small portraits. The chosen slot is white while A works on it, gray while VIEW OFFERS has the list above.
// An empty slot is only chosen on the person's own team: on another team's A does nothing (0x349520).
void FAST block_box(const Area *a) {
  U team = CLUB_RECORD(B(0xcb8c60)), own = team == ((U (*)(void))0x13ec80)(), lit = V(0xcb8c58), n = 0, counted = 0;
  float wide = (a->x1 - a->x0 - 80) / 3, x = a->x0 + 24, y0 = a->y0 + 48, y1 = a->y1 - 14;
  W b[52];
  glass(a->x0, a->y0, a->x1, a->y1, wing_colour(team), 0);
  text(x, a->y0 + 26, u"ON THE BLOCK", 20, 0, NOW, LEFT);
  int room = ((int (FAST *)(U, U, U))0x13eca0)(team, 1, 0) - (int)V(team + 0x124);
  money(b, room);
  text(a->x1 - 34 - text(a->x1 - 24, a->y0 + 26, b, 22, 0, room < 0 ? 0xffff5a4d : NOW, RIGHT), a->y0 + 26, u"CAP ROOM", 18, 0, OVER, RIGHT);
  for (U r = 0xe3c2b8; n < 3; r += 0x3c) {
    U ends = r >= 0xe3c600, man = 0;
    if (!ends && (V(r) != 1 || V(r + 8) != team)) continue;
    if (ends && !counted) { counted = 1; V(0xcb8c50) = n + own; }        // how far RIGHT goes: the old pass counted while it drew
    U on = n == V(0xcb8c54) && (own || !ends), now = on && lit, soft = now ? INK : NORMAL, pick = V(r + 24) & 0xffff;
    if (now) row(x, x + wide, y0, y1, ROW_COMING, 1); else plate(x, y0, x + wide, y1, 4, on ? 0xff4a5058 : 0xff1b1e22);
    if (ends) text(x + 20, (y0 + y1) / 2, u"EMPTY SLOT", 20, 0, now ? INK : OVER, LEFT);
    else if ((man = V(r + 12))) {
      full_name(b, man);
      text(x + 20, y0 + 32, b, 24, wide - 40, now ? INK : NOW, LEFT);
      put_number(put(put(b, position_long(B(man + 0x35))), u", OVERALL "), overall(man));
      text(x + 20, y0 + 68, b, 19, wide - 40, soft, LEFT);
    } else {
      put_number(put(b, u"DRAFT PICK, ROUND "), pick & 63);
      text(x + 20, y0 + 32, b, 24, wide - 40, now ? INK : NOW, LEFT);
      text(x + 20, y0 + 68, pick >> 12 ? u"NEXT YEAR" : u"THIS YEAR", 19, wide - 40, soft, LEFT);
    }
    x += wide + 16; n++;
  }
  if (!counted) V(0xcb8c50) = 3;
}
#endif

// Draft picks as a list of their own, on the trade page and the trading block: the last stop of L and R. The rows, the
// cursor and every button are the game's, and so are the four numbers of a row.
#define PICKS 0x3482e0
static U picks_list(U t) { return V(sheet_of(t) + 48) == PICKS; }
static void draw_picks(U menu, U trade) {
  static const Text heads[] = {u"ROUND", u"YEAR", u"PICK", u"OVERALL"};
  static const U words[] = {0, 0x348450, 0x348400, 0x348470};
  U t = table_of(menu), n = V(t + 0xa4), cursor = V(t + 0xbc), team = CLUB_RECORD(club_of(t));
  const U *list = (const U *)V(t + 0x40);
  W b[48], *e;
  if (!list) n = 0;
  float end = foot_area.y0 - 10, low = end - (trade ? 158 : BOX), more = trade ? 198 : 58;
  U rows = (U)((low - GAP - more - GAP - SIGNS - TOP) / ROW), first = cursor < rows ? 0 : cursor - rows + 1;
  float foot = TOP + ROW * rows + SIGNS;
  Page p = {(Text)V(page_of(menu)), team, u"                                                  ", 0, PAGE_TICKER, u"DRAFT PICKS", 0, foot};
  page((U *)menu, &p);
  if (MODE == 2) club_line(team, 0);
  prompt(B_A, trade ? u"ADD TO OFFER" : u"PUT ON BLOCK");
  if (trade && V(0xe3c27c + 0x3c * B(0xcb8c61) + 8) && V(0xe3c27c + 0x3c * B(0xcb8c61) + 0x20)) prompt(B_START, u"SEND OFFER");
  prompt(B_B, u"BACK");
  prompt(B_TRIGGERS, u"POSITION");
  if (V(t + 0xb0) > 1) prompt(B_WHITE_BLACK, u"TEAMS");
  heads_line(72, page_w - 72, 148);
  float step = (page_w - 192) / 4;
  for (U c = 0; c < 4; c++) text(LEFT_EDGE + step * c, HEADS, heads[c], 16, 0, OVER, LEFT);
  for (U i = 0; i < rows && first + i < n; i++) {
    U pick = list[first + i], on = first + i == cursor;
    float y = TOP + ROW * i, m = y + ROW / 2;
    if (on) row_plate(y, ROW);
    else if (i && i % 4 == 0 && first + i != cursor + 1) rule(80, page_w - 80, y);
    put_number(b, ((F1)0x348120)(pick));
    for (U c = 0; c < 4; c++) text(LEFT_EDGE + step * c, m, c ? (Text)((F1)words[c])(pick) : b, 20, step - 20, on ? INK : NORMAL, LEFT);
  }
  Body f = {{0, 0, 0, 0}, {0, 0, 0, 0}, {LEFT_EDGE, foot - 30, RIGHT_EDGE, foot}};
  more_rows(&f, first, n > first + rows ? n - first - rows : 0);
  Area area = {LEFT_EDGE, foot + GAP, RIGHT_EDGE, low - GAP};
  if (trade) trade_offer(&area, team); else on_the_block(&area, team);
  // The chosen pick in the lit box.
  float m = (low + end) / 2;
  glass(72, low, page_w - 72, end, wing_colour(team), wing_colour(team));
  logo(team, 182, m, (end - low) * .72f);
  if (cursor < n) {
    U pick = list[cursor];
    put_number(put(b, u"ROUND "), ((F1)0x348120)(pick));
    text(320, m - 24, b, 40, 0, WHITE, LEFT);
    e = put(put(b, (Text)((F1)0x348450)(pick)), u" DRAFT");
    if (*(Text)((F1)0x348400)(pick) != '-') {                   // the place is not known yet
      e = put(put(e, u", PICK "), (Text)((F1)0x348400)(pick));
      e = put(put(e, u", OVERALL "), (Text)((F1)0x348470)(pick));
    }
    text(320, m + 32, b, 22, 0, NORMAL, LEFT);
  } else text(320, m, u"NO PICKS LEFT", 30, 0, NORMAL, LEFT);
  page_end();
}

static void draw(U menu) {
  U t = table_of(menu), n = V(t + 0xa4), cursor = V(t + 0xbc), filter = filter_of(t), all = everybody(filter);
  const U *men = (const U *)V(t + 0x40);
  U draft = prospects(t), contracts = !draft && with_contracts(t), team = draft || club_of(t) == FREE_AGENTS ? 0 : CLUB_RECORD(all ? roster.home : club_of(t));
  View v;
  W facts[48], rows_text[24], b[48];
  view(&v, t);
  if (roster.cursor >= FIXED + v.n) roster.cursor = draft ? FIXED : OVR;
  if (roster.page >= v.pages) { roster.page = 0; }
  if (!men) n = 0;
  U own = page_of(menu), choose = own == CHOOSE_PAGE, needs = choose || NEEDS_PAGE(own);
  if (choose) { team = V(0xc8f7ec); contracts = 0; }
  U agents = own == AGENTS_PAGE, trade = own == TRADE_PAGE && MODE == 2 && trade_offer, block = own == BLOCK_PAGE;
  U purse = MODE != 2 || draft || all || choose ? 0 : agents ? ((U (*)(void))0x13ec80)() : team;       // whose money stands above
  W *e = facts;
  U free = !all && !draft && !choose && !agents && !block && club_of(t) == FREE_AGENTS;       // the last stop of the rosters
  if (all) e = put(e, u"ALL TEAMS, ");
#ifdef WITHOUT_DRAFT
  U me = STEP ? my_club() : 0, mine = 0, others = STEP && !all && team != me;
  if (STEP) for (U i = 0; i < 32; i++) if (CLUB_RECORD(i) == me) mine = only(i, ALL, ~0u);
  if (others || all) purse = 0;
  if (STEP) contracts = LISTED ? STEP != RETIRED : 3;
#endif
  if (free) e = put(e, u"FREE AGENTS, ");
  if ((purse || free) && filter == DT) e = put(e, u"DEF. TACKLES");        // beside the money the long one has no room
  else if (filter == HB || filter == FB) e = put(e, position_many(filter));                    // the game says RBS and FB / H-BACKS
  else if (V(sheet_of(t) + 8)) for (Text s = (Text)V(sheet_of(t) + 8); *s && e < facts + 46;) *e++ = *s++;
  *e = 0;
  e = n ? put(put_number(rows_text, cursor + 1), u" OF ") : rows_text;
  put(put_number(e, n), n == 1 ? u" PLAYER" : u" PLAYERS");

#ifdef WITHOUT_DRAFT
  W told[48];
  if (STEP) {                                                 // how many it is about: beside the club's money under the title, else at the right end
    static const Text many[] = {u"", u" WANT TO RETIRE", u" CONTRACTS UP", u" RETIRED", u" UNDRAFTED"};
    U total = purse ? mine : only(ANYONE, ALL, ~0u);
    if (me && !others && STEP != RETIRED) for (U k = 0; k < B(me + 0x11c); k++) total -= settled(V(me + 4 * k));      // agreed: still on the list, no longer in the count
    put(put_number(told, total), total != 1 ? many[STEP] : STEP == RETIRING ? u" WANTS TO RETIRE" : STEP == EXPIRED ? u" CONTRACT UP" : many[STEP]);
    if (!LISTED) *put(off.key ? put_number(told, off.key) : told, !off.key ? u"" : off.key == 1 ? u" PICK NEEDS A ROSTER SPOT" : u" PICKS NEED A ROSTER SPOT") = 0;      // the count stands in the head
  }
#endif
  static const Text blank = u"                                                  ";      // keeps the title off the club's money
  // From the foot up: the chosen man's box; on a trade or the block their own panel; the table gets the rest.
  float end = foot_area.y0 - 10, low = end - BOX, foot, more = 0;
  U offer = V(0xe3c27c + 0x3c * B(0xcb8c61) + 8) && V(0xe3c27c + 0x3c * B(0xcb8c61) + 0x20);
  if (trade) { low = end - 158; more = 198; }
  if (block) more = 58;
  if (needs) more = 116;
  U rows = (U)((low - GAP - (more ? more + GAP : 0) - SIGNS - TOP) / ROW);
  foot = TOP + ROW * rows + SIGNS;
  // the game heads this tab with the phase ("NFL Combine", "Free-Agent Wire") although it lists the person's own team
  Page p = {needs && !choose ? u"TEAM NEEDS" : (Text)V(own), team, purse || draft ? blank : rows_text, 0, PAGE_TICKER, facts, 0, foot};
#ifdef WITHOUT_DRAFT
  if (STEP) { p.title = !LISTED ? filter != ALL || off.key ? u"UNDRAFTED" : u"UNDRAFTED FREE AGENTS" : STEP == EXPIRED ? u"RE-SIGNINGS" : u"RETIREMENTS"; if (!purse) p.fact = told; else if (filter == ALL) p.sub = *told ? told : 0; }
#endif
  page((U *)menu, &p);
  if (purse) club_line(purse, agents ? B(0xe3c274) : 0);
  if (draft) {
    W round[32], clock[48], wait[24];
    if (draft_words) {                                         // who is on the clock, beside the shield's title
      U next = (draft_words(round, clock, wait), ((U (*)(void))0x3254d0)());
      logo(next, 1566, 49, 88);
      holder(1350, 0, 260, 40, next, round, 18);
      capsule(1350, 68, 340, 40, clock, 19);
      if (*wait) text(1160, 50, wait, 20, 0, NORMAL, RIGHT);
    } else text(RIGHT_EDGE, 50, rows_text, 24, 0, NOW, RIGHT);
    prompt(B_LEFT_CLICK, u"SORT");
    if (draft_buttons) draft_buttons();                          // X, Y and START: the same words on all five draft pages
    prompt(B_A, roster.mine ? u"DRAFT" : u"");
    prompt(B_RIGHT_STICK, u"TEXT SCOUTING");
  } else {
    prompt(B_Y, u"SORT");
    prompt(B_A, own == TRADE_PAGE && MODE == 2 ? u"ADD TO OFFER" : block ? u"PUT ON BLOCK" : choose ? cursor < n && marked(men[cursor]) ? u"REMOVE" : u"CHOOSE" : needs ? u"" : agents ? u"MAKE OFFER" : u"OPTIONS");
#ifdef WITHOUT_DRAFT
    if (STEP) {
      U own = cursor < n && men[cursor] && row_club(t, cursor) < 32 && CLUB_RECORD(row_club(t, cursor)) == me;
      if (!LISTED) prompt(B_A, cursor < n ? u"MAKE OFFER" : u""); else prompt(B_A, own && to_talk(men[cursor], row_club(t, cursor)) ? STEP == EXPIRED ? u"TALK CONTRACT" : u"TALK HIM OUT OF IT" : cursor < n ? u"PLAYER CARD" : u"");
      if (own && LISTED && STEP != RETIRED) prompt(B_X, u"OPTIONS");
    }
#endif
    if (trade && offer) prompt(B_START, u"SEND OFFER");
    if (agents || own == 0x583470) prompt(B_START, u"TARGETS");
    if (choose) prompt(B_START, V(0xc8f654) ? u"SIGN PLAYERS" : u"FINISH TEAM");
    if (own == 0x583040) prompt(B_START, u"SIMULATE DRAFT");
    if (own == 0x583230) prompt(B_START, u"SCOUTING");
  }
  if (*(U *)(own + 0x28) & 0x10) prompt(B_B, u"BACK");              // the game gives no way back out of its draft pages
  prompt(B_TRIGGERS, u"POSITION");
  U beside = V(live(menu) + 0xa80);                              // pages side by side
  if (choose) prompt(B_PREV_SUB, u"TEAM");                          // the made team's own roster: the white button
  if (needs) { if (beside && V(beside + 4) > 1) prompt(B_WHITE_BLACK, u"CHANGE PAGE"); }
  else if (V(t + 0xb0) > 1 && (!STEP || LISTED)) prompt(B_WHITE_BLACK, stop_before(t) ? u"ALL TEAMS" : u"TEAMS");
#ifdef WITHOUT_DRAFT
  if (!STEP || (cursor < n && men[cursor] && to_talk(men[cursor], row_club(t, cursor))))      // else A is the card
#endif
  prompt(B_RIGHT_CLICK, u"CARD");
  if (v.pages > 1) prompt(B_PAD, u"RATINGS");
  heads_line(72, page_w - 72, 148);
  if ((purse || draft || STEP) && n) {
    e = put(put_number(b, cursor + 1), u" OF ");
    put_number(e, n);
    text(fixed_x[NAME] + 110, HEADS, b, 16, 0, OVER, LEFT);
  }
  U count, at = span(&v, roster.page, &count), wide = !draft && v.id[at] >= CONTRACT;
  for (U c = draft ? 1 : 0; c < (draft ? OVR : FIXED); c++) if (c != AGE || !HISTORIC) head(c, fixed_x[c], roster.cursor == c);
  for (U i = 0; i < count; i++) head(v.id[at + i], column_x(i, count, wide, draft), roster.cursor == FIXED + at + i);
  if (cursor < roster.first) roster.first = cursor;
  if (cursor >= roster.first + rows) roster.first = cursor - rows + 1;
  if (roster.first + rows > n) roster.first = n > rows ? n - rows : 0;
  U shown = n - roster.first < rows ? n - roster.first : rows;
  for (U i = 0; i < shown; i++) {
    U row = roster.first + i, man = men[row], on = row == cursor;
    if (!man) continue;
    float y = TOP + ROW * i, m = y + ROW / 2, x = fixed_x[NAME];
    U ink = on ? INK : NORMAL;
    if (on) row_plate(y, ROW);
    else if (i && i % 4 == 0 && row != cursor + 1) rule(80, page_w - 80, y);
#ifdef WITHOUT_DRAFT
    U whose = STEP ? CLUB_RECORD(row_club(t, row)) : 0, mine_too = me && all && whose == me;
    if (mine_too) {                                            // one's own men stand out among the league's
      U light = wing_colour(me) & 0xffffff;
      if (!on) fill(72, y + 1, page_w - 72, y + ROW - 1, light | 0x70000000, light | 0x50000000);
      plate(74, y + 3, 82, y + ROW - 3, 2, light | 0xff000000);
      if (!on) ink = NOW;
    }
#endif
    if (!draft) number(fixed_x[NO], m, value(man, NO), 18, on ? 0xff50555c : OVER, RIGHT);
    if (all) {
      if (on) plate(x - 6, y + 4, x + 34, y + ROW - 4, 4, 0xff111316);
      logo(CLUB_RECORD(V(V(V(t + 0x3c) + 4 * row) + 0x28)), x + 14, m, 26);
      x += 46;
    }
    if (choose) {                                              // the game's check mark
      U is = marked(man);
      plate(x - 2, m - 12, x + 22, m + 12, 3, is ? ESPN_RED : on ? 0xff9298a0 : 0xff59616b);
      if (!is) plate(x, m - 10, x + 20, m + 10, 2, on ? 0xfff2f3f5 : 0xff17191c);
      else for (int i = 0; i < 12; i++) { float l = i < 4 ? x + 4 + i : x + 8 + (i - 4), q = i < 4 ? m - 1 + i : m + 3 - (i - 4); fill(l, q - 2, l + 1.5f, q + 2, NOW, NOW); }
      x += 34;
    }
    full_name(b, man);
    text(x, m, b, 18, fixed_x[POS] - 90 - x, ink, LEFT);
    if (hurt(man) && !draft) {
      hurt_cross(fixed_x[POS] - text_width(spot(B(man + 0x35)), 18) - 20, m);
    }
    text(fixed_x[POS], m, spot(B(man + 0x35)), 18, 0, ink, RIGHT);
    if (!HISTORIC) number(fixed_x[AGE], m, age(man), 18, ink, RIGHT);
    if (!draft) number(fixed_x[OVR], m, overall(man), 20, on ? INK : NOW, RIGHT);
    for (U k = 0; k < count; k++) cell(man, v.id[at + k], column_x(k, count, wide, draft), m, on, whose);
  }
  signs(&v, foot, n, rows);
#ifndef WITHOUT_DRAFT
  if (draft) {                                                 // the foot is full: the way to the picks made so far stands under the rows
    button(B_WHITE_BLACK, page_w / 2 - 130, foot - 17, 28);
    text(page_w / 2 - 62, foot - 17, u"DRAFT SUMMARY", 18, 0, NORMAL, LEFT);
  }
#endif
  if (more) {
    Area area = {LEFT_EDGE, foot + GAP, RIGHT_EDGE, low - GAP};
    if (needs) { area.x0 = 72; area.x1 = page_w - 72; needs_box(&area, choose ? team : ((U (*)(void))0x13ec80)(), choose); } else if (trade) trade_offer(&area, team); else on_the_block(&area, team);
  }
#ifdef WITHOUT_DRAFT
  if (LISTED && !mine && (all || !others) && !(STEP == EXPIRED && all)) {      // nobody of one's own: said once, the league's list stays
    Text word = STEP == RETIRED ? u"NOBODY FROM YOUR TEAM RETIRED" : STEP == EXPIRED ? u"NO CONTRACTS ARE UP ON YOUR TEAM" : u"NOBODY ON YOUR TEAM WANTS TO RETIRE";
    text(page_w / 2, n ? foot - 19 : TOP + 3 * ROW, word, n ? 18 : 26, 0, NOW, MIDDLE);
  } else if (STEP && !n) text(page_w / 2, TOP + 3 * ROW, filter != ALL ? u"NOBODY AT THIS POSITION" : !LISTED ? u"NOBODY FROM THIS DRAFT CLASS IS LEFT" : u"NOBODY ON THIS LIST", 26, 0, OVER, MIDDLE);
  else
#endif
  if (!n) text(page_w / 2, TOP + 3 * ROW, V(sheet_of(t) + 48) == TARGETS ? u"NO TARGETS YET" : u"NO PLAYERS", 26, 0, OVER, MIDDLE);
  if (cursor < n && men[cursor])
    chosen(men[cursor], all ? CLUB_RECORD(V(V(V(t + 0x3c) + 4 * cursor) + 0x28)) : choose ? 0 : team, 0, 0, agents ? 2 : contracts, draft, low, end);
  page_end();
}

// ---- input --------------------------------------------------------------------------------------------------------
static void sideways(U menu, U t) {
  View v;
  if (((U (*)(void))0x2498a0)()) return;                        // the menu is moving
  view(&v, t);
  U first = prospects(t), last_fixed = first ? AGE : OVR;
  for (U pad = 0; pad < 8; pad++) {
    if (!((F2)0x709b0)(pad, 0)) continue;
    U hit = ((F3)0xf3780)(menu, pad, 0), was = roster.cursor, n;
#ifdef WITHOUT_DRAFT
    if (LISTED && STEP != RETIRED && ((F3)0xf3750)(menu, pad, 0) & 0x400) {      // X: everything else the game offers for a man of one's own
      U row = V(t + 0xbc), man = row < V(t + 0xa4) ? V(V(t + 0x40) + 4 * row) : 0, club = man ? row_club(t, row) : 32;
      ((void (FAST *)(U, U, U))0x70a50)(pad, 0, 0x400);
      if (club < 32 && CLUB_RECORD(club) == my_club()) { CLUB = club; ((void (FAST *)(U, U, U))0x2b83f0)(menu, t, row); return; }
    }
#endif
    if (ON_DRAFT_PAGE(menu) && ((F3)0xf3750)(menu, pad, 0) & 0x40) {      // left click sorts: the draft clock has Y, and the game sends nothing for the click
      ((void (FAST *)(U, U, U))0x70a50)(pad, 0, 0x40);
      sort_column(t);
      SOUND(CURSOR_SOUND);
    }
    if (hit & 12 && !ON_DRAFT_PAGE(menu)) {                     // the pad: a whole page; the draft's one page goes on by columns
      roster.page = (roster.page + (hit & 8 ? 1 : v.pages - 1)) % v.pages;
      if (roster.cursor >= FIXED) roster.cursor = FIXED + span(&v, roster.page, &n);
      SOUND(CURSOR_SOUND);
    } else if (hit & (0xc000000 | (ON_DRAFT_PAGE(menu) ? 12 : 0))) {      // the stick: the next column
      if (hit & (0x8000000 | (ON_DRAFT_PAGE(menu) ? 8 : 0))) {
        if (was == last_fixed) roster.cursor = FIXED + span(&v, roster.page, &n);
        else if (was + 1 < FIXED + v.n) roster.cursor++;
      } else if (was > first) roster.cursor = was >= FIXED && was == FIXED + span(&v, 0, &n) ? last_fixed : was - 1;
      if (roster.cursor >= FIXED && page_with(&v, roster.cursor - FIXED) != roster.page) {
        roster.page = page_with(&v, roster.cursor - FIXED);
      }
      if (roster.cursor != was) SOUND(CURSOR_SOUND);
    }
  }
}
static U other_club(U t, U msg) {
  U next = msg == 0x10;
  if (!clubs_change(t)) return 0;
  if (roster.all) {
    U leave = everybody(filter_of(t));
    roster.all = 0;
    if (leave) CLUB = roster.home;
    if (!leave || !next) return 0;
  } else {
    if ((filter_of(t) == ALL && !STEP) || (next ? (CLUB + 1) % V(t + 0xb0) != roster.home : CLUB != roster.home)) return 0;
    roster.all = 1;
  }
  SOUND(CURSOR_SOUND);
  V(t + 0xbc) = 0;
  refresh(t);
  return 1;
}

static void back(U t, U sheet) {                               // the same list, and the cursor on the same man
  U man = roster.return_to;
  if (sheet && V(t + 0x5c) != sheet) V(t + 0x5c) = sheet;
  refresh(t);
  for (U i = 0; i < V(t + 0xa4); i++) if (V(V(t + 0x40) + 4 * i) == man) { V(t + 0xbc) = i; break; }
}
U FAST roster_page(U menu, U msg) {
  news(msg);
  Look *kept = &roster.kept[V(menu + 0x100) & 7];
#ifdef WITHOUT_DRAFT
  if (msg == 1 || msg == 3) opened(menu);                       // the pages opened from here use this program too
  // What the men ask for, kept from picture to picture in the depth chart's list of changes: only this page may empty it.
  if (STEP && (msg < 6 || msg > 9)) for (U i = 0; i < 32; i++) price[i].man = 0;
#endif
  if (msg == 1) roster.fresh = 1;                               // comes once, when the page opens; 3 also when it is back in front
  if (msg == 3) {
    if (!roster.fresh) {
      *(Look *)&roster = *kept;
      if (roster.all) CLUB = roster.home;
      roster.return_to = kept->man;
      U r = LIST(menu, msg);
      if (live(menu) && V(live(menu) + 0x658) && ours(table_of(menu))) back(table_of(menu), kept->sheet);
      return r;
    }
    if (!V(0xaced94)) {                                         // not back from a trade
      U draft = ON_DRAFT_PAGE(menu);
      roster.sort = draft ? AS_LISTED : OVR;
      roster.cursor = draft ? FIXED : OVR;
      roster.up = roster.page = roster.first = 0;
    }
    roster.fresh = 0;
    roster.all = STEP & 1;                                      // who retires and who retired: lists of the whole league
    U r = LIST(menu, msg);
    roster.home = CLUB;
    return r;
  }
  if (msg == 5 && live(menu) && V(live(menu) + 0x658) && ours(table_of(menu))) {
    U t = table_of(menu), row = V(t + 0xbc);
    *kept = *(Look *)&roster;
    kept->sheet = V(t + 0x5c);
    kept->man = V(t + 0x40) && row < V(t + 0xa4) ? V(V(t + 0x40) + 4 * row) : 0;
  }
  if (msg == 7 && live(menu) && V(live(menu) + 0x658) && picks_list(table_of(menu))) {
    ((F2)0x14d310)(menu, msg);
    draw_picks(menu, page_of(menu) != BLOCK_PAGE);
    return 1;
  }
  if (msg == 5 || !live(menu) || !V(live(menu) + 0x658) || !ours(table_of(menu))) return LIST(menu, msg);
  U t = table_of(menu);
  switch (msg) {
    case 6: sideways(menu, t); break;
    case 7: ((F2)0x14d310)(menu, msg); draw(menu); return 1;
    case 8: return 1;
    case 0x10: case 0x11: if ((STEP && !LISTED) || other_club(t, msg)) return 1;
  }
  return LIST(menu, msg);
}

#ifndef WITHOUT_DRAFT
// ---- draft room ---------------------------------------------------------------------------------------------------
// The room's own draw handler shows this page (tools/mynfl_pages); the list hangs in a scene there, so the ordinary
// page message doesn't reach the whole picture. menu: the room's list, view 0. my_pick: the person is on the clock.
// The room's list has a second page, the draft so far (0x560168, by white or black): not prospects but the picks, a round a
// sheet and all of them on the last. The rows' cursor is the game's; what stands in them comes from the league's list of moves,
// newest first, up to where last year's draft begins.
extern void draft_head(void), draft_buttons(void);
#define SUMMARY_PAGE 0x560168
#define ALL_ROUNDS 7
static U pick_before(U *i, U *before, U round) {               // the next older pick of this draft in the round, 0 = no more
  for (U n = V(0xe3f06c); *i < 600;) {
    U r = 0xe3f070 + 12 * ((n + 599 - (*i)++) % 600), at = (V(r) >> 5 & 0xffff) << 10 | (V(r) >> 21 & 0x3ff);
    if ((V(r) & 31) != 4) continue;
    if (at >= *before) break;
    *before = at;
    if (V(r + 4) && (round == ALL_ROUNDS || at >> 10 == round)) return r;
  }
  *i = 600;
  return 0;
}
// The sheets' own two functions, how many rows and who stands in one. The original's (0x3254F0, 0x325550) also count last year's
// picks and take every round for 32 long: with compensatory picks ALL ROUNDS asks for rows that aren't there, gets nobody and
// reads his position at address 0.
U FAST picks_count(U round) {
  U i = 0, at = V(0xe3c0a8) << 10 | V(0xe3c0a4), n = 0;
  while (pick_before(&i, &at, round)) n++;
  return n;
}
U FAST picks_man(U round, U row) {
  U i = 0, at = V(0xe3c0a8) << 10 | V(0xe3c0a4), r = 0;
  for (U n = picks_count(round); n > row && (r = pick_before(&i, &at, round)); n--) {}
  return r ? V(r + 4) : 0;
}
static void summary(U menu) {
  U t = table_of(menu), round = filter_of(t), cursor = V(t + 0xbc), n = picks_count(round), now = V(0xe3c0a8) << 10 | V(0xe3c0a4), i = 0, at = now, r, lit = 0;
  float end = foot_area.y0 - 10, low = end - BOX, k = (page_w - 192) / 1514;
  U rows = (U)((low - GAP - SIGNS - TOP) / ROW);
  float foot = TOP + ROW * rows + SIGNS;
  W b[48];
  if (n && cursor >= n) cursor = n - 1;
  U first = cursor < rows ? 0 : cursor - rows + 1;
  Page p = {u"NFL DRAFT SUMMARY", 0, u" ", 0, PAGE_TICKER, V(sheet_of(t) + 8) ? (Text)V(sheet_of(t) + 8) : 0, 0, foot};
  page((U *)menu, &p);
  draft_head();
  draft_buttons();
  prompt(B_A, u"");
  prompt(B_TRIGGERS, u"ROUND");
  prompt(B_WHITE_BLACK, u"PROSPECTS");
  heads_line(72, page_w - 72, 148);
  static const Text heads[] = {u"ROUND", u"PICK", u"TEAM", u"PLAYER", u"POS", u"COLLEGE"};
  static const short x[] = {0, 110, 200, 480, 900, 1010};
  for (U c = 0; c < 6; c++) text(LEFT_EDGE + x[c] * k, HEADS, heads[c], 16, 0, OVER, LEFT);
  text(RIGHT_EDGE, HEADS, u"OVR", 16, 0, OVER, RIGHT);
  for (U row = n; row-- > first && (r = pick_before(&i, &at, round));) {
    if (row >= first + rows) continue;
    U man = V(r + 4), team = V(r + 8), on = row == cursor, ink = on ? INK : team == V(0xe3c0a0) ? NOW : NORMAL, school = V(man);
    float y = TOP + ROW * (row - first), m = y + ROW / 2;
    if (on) { row_plate(y, ROW); lit = r; }
    else if (row > first && (row - first) % 4 == 0 && row != cursor + 1) rule(80, page_w - 80, y);
    number(LEFT_EDGE + 46 * k, m, (at >> 10) + 1, 18, ink, RIGHT);
    number(LEFT_EDGE + 146 * k, m, (at & 0x3ff) + 1, 18, ink, RIGHT);
    if (on) plate(LEFT_EDGE + 194 * k, y + 4, LEFT_EDGE + 194 * k + 40, y + ROW - 4, 4, 0xff111316);
    logo(team, LEFT_EDGE + 194 * k + 20, m, 26);
    text(LEFT_EDGE + 194 * k + 52, m, (Text)V(team + 0x104), 18, 280 * k - 60, ink, LEFT);
    full_name(b, man);
    text(LEFT_EDGE + 480 * k, m, b, 18, 400 * k, ink, LEFT);
    text(LEFT_EDGE + 900 * k, m, spot(B(man + 0x35)), 18, 0, ink, LEFT);
    if (school && V(school)) text(LEFT_EDGE + 1010 * k, m, (Text)V(school), 18, 420 * k, ink, LEFT);
    number(RIGHT_EDGE, m, overall(man), 20, on ? INK : NOW, RIGHT);
  }
  Body s = {{0, 0, 0, 0}, {0, 0, 0, 0}, {LEFT_EDGE, foot - 30, RIGHT_EDGE, foot}};
  more_rows(&s, first, n > first + rows ? n - first - rows : 0);
  if (lit) chosen(V(lit + 4), V(lit + 8), 0, 1, 0, 0, low, end);
  else text(page_w / 2, TOP + 3 * ROW, u"NO PICKS IN THIS ROUND YET", 26, 0, OVER, MIDDLE);
  page_end();
}
void draft_list(U *menu, U mine) {
  roster.mine = mine;
  if (page_of((U)menu) == SUMMARY_PAGE) summary((U)menu); else draw((U)menu);
}
void draft_open(U *menu) {                                       // when the room opens, before its list is built
  roster.sort = AS_LISTED;
  roster.cursor = FIXED;
  roster.up = roster.page = roster.first = roster.all = 0;
  (void)menu;
}
static void sideways(U menu, U t);
void draft_sideways(U *menu) { sideways((U)menu, table_of((U)menu)); }     // left / right, in the input message
void draft_sort(U *menu) { sort_column(table_of((U)menu)); }   // left stick click
#endif

// ---- depth chart --------------------------------------------------------------------------------------------------
// The overview of the depth chart: every place with its three men, their numbers beside them. The game keeps the rows, the
// cursor and all buttons; the men come from its own 0x242C00(column, row).
#define CHART V(0xc174b8)                   // 0 offence, 1 and 2 the two fronts, 3 special teams
// L and R go to the next chart. The game knows this only from the menu before; leaving a chart asks its own question
// first (0x243B50: a man who starts twice gets a notice and the page stays), and its own opening (0x2439B0) reads the new one.
static void other_chart(U menu, U t, U way) {
  U own = live(menu);
  if (CHART > 3) return;
  V(own + 0xa84) = 0;
  ((void (FAST *)(U))0x243b50)(menu);
  if (V(own + 0xa84)) { V(own + 0xa84) = 0; return; }
  CHART = (CHART + way) & 3;
  ((void (FAST *)(U))0x2439b0)(menu);
  V(t + 0xbc) = 0;
  refresh(t);
  SOUND(CURSOR_SOUND);
}
// The slot in words, for the plate of the box: where it says more than his position. 0 = his position says it all.
static Text place_plate(U chart, U i) {
  U position = V(SLOT_RECORD(chart, i) + 0x40);
  if (chart == 1 || chart == 2) return position == 11 ? slot_short(chart, i) : position == 5 || position == 6 ? 0 : slot_long(chart, i);   // SAM, MIKE, WILL
  if (chart == 3) return position == 1 || position == 2 ? 0 : slot_long(chart, i);
  return position == 3 || position == 13 || position == 14 ? slot_long(chart, i) : 0;      // X, Z, the guards and tackles
}

// AUTO REORDER: Y shows what would change, on this page and in all four charts at once; A does it, B leaves everything as it is.
// Then Y takes it back, until the page is left. Only for the team of the person who sits here, in MyNFL, not in MyCareer and
// not while a game is running.
#ifndef WITHOUT_DRAFT
#define SHOWN_CHANGES 48                     // 16 bytes each; a club has 7 to 20
static struct { U open, n, first, cursor, made; Change list[SHOWN_CHANGES]; } plan;
#endif
static U may_reorder(U team) {
  U at = career_state;
  if (!team || V(0xe576a0) != 2 || team != V(0xe3c0a0) || !((F1)0x13ec30)(team)) return 0;
  if (V(0xa83a10) || ((U (*)(void))0x64be0)()) return 0;
  return !(at && V(at) == 0x4251434d && V(at + 4) == 0x31303030 && V(at + 24) - 1 < 6);
}
static U may_undo(U team) { return plan.made && reorder_can_undo(team); }
static void one_man(U man, float x, float end, float m, U ink, U strong) {      // number, name, age, overall
  W b[48];
  if (!man) { text(x + 46, m, u"NOBODY", 18, 0, OVER, LEFT); return; }
  number(x + 34, m, value(man, NO), 16, OVER, RIGHT);
  full_name(b, man);
  text(x + 46, m, b, 19, end - x - 46 - 150, ink, LEFT);
  if (hurt(man)) hurt_cross(end - 124, m);
  number(end - 74, m, age(man), 18, ink, RIGHT);
  number(end, m, overall(man), 21, strong, RIGHT);
}
static void draw_plan(U menu, U team) {
  static const Text why[] = {u"HIGHER RATING", u"BETTER FIT", u"STARTER HURT", u"RESTS A STARTER", u"FILLS THE GAP"};
  static const Text ranks[] = {u"", u"2ND", u"3RD"};
  const float was = 356, was_end = 800, now = 880, now_end = 1324, step = 42;
  U kept = plan.n < SHOWN_CHANGES ? plan.n : SHOWN_CHANGES, rows = (U)((foot_area.y0 - 10 - SIGNS - TOP) / step);
  W b[24];
  Page p = {(Text)V(page_of(menu)), team, 0, 0, PAGE_TICKER, u"AUTO REORDER", 0, 0};
  if (plan.n) { put(put_number(b, plan.n), plan.n == 1 ? u" CHANGE" : u" CHANGES"); p.fact = b; }
  page((U *)menu, &p);
  if (plan.n) prompt(B_A, u"APPLY");
  prompt(B_B, plan.n ? u"KEEP MY ORDER" : u"BACK");
  if (!plan.n) {
    text(page_w / 2, 440, u"NO CHANGES NEEDED", 40, 0, NOW, MIDDLE);
    text(page_w / 2, 496, u"YOUR BEST PLAYERS ARE ALREADY IN PLACE", 20, 0, OVER, MIDDLE);
    page_end();
    return;
  }
  heads_line(72, page_w - 72, 148);
  text(LEFT_EDGE, HEADS, u"SLOT", 16, 0, OVER, LEFT);
  for (U k = 0; k < 2; k++) {
    float x = k ? now : was, end = k ? now_end : was_end;
    text(x + 46, HEADS, k ? u"NEW" : u"NOW", 16, 0, OVER, LEFT);
    text(end - 74, HEADS, u"AGE", 16, 0, OVER, RIGHT);
    text(end, HEADS, u"OVR", 16, 0, OVER, RIGHT);
  }
  text(RIGHT_EDGE, HEADS, u"WHY", 16, 0, OVER, RIGHT);
  if (plan.first + rows > kept) plan.first = kept > rows ? kept - rows : 0;
  for (U i = 0; i < rows && plan.first + i < kept; i++) {
    const Change *c = &plan.list[plan.first + i];
    float y = TOP + step * i, m = y + step / 2;
    Text slot = place_plate(c->chart, c->row);
    if (i) rule(80, page_w - 80, y);
    float w = text(LEFT_EDGE, m, slot ? slot : slot_long(c->chart, c->row), 18, c->rank ? 170 : 250, NORMAL, LEFT);
    if (c->rank && c->rank < 3) text(LEFT_EDGE + w + 12, m, ranks[c->rank], 15, 0, OVER, LEFT);
    one_man(c->was, was, was_end, m, NORMAL, NORMAL);
    arrow(836, m, 1, 0, ESPN_RED);
    one_man(c->now, now, now_end, m, NOW, NOW);
    // the numbers that decided it, where it is not the overall: how well each of the two fits this slot
    if (c->why == BETTER_FIT && c->fit && c->from && c->to) {
      put_number(put(put_number(put(b, u"BETTER FIT "), c->from), u" > "), c->to);
      text(RIGHT_EDGE, m, b, 18, 0, NORMAL, RIGHT);
    } else if (c->why < sizeof why / sizeof *why) {
      // the plan weighs what a hurt man can do today, the list shows him healthy: "higher" only where the shown number is higher
      U say = c->why == HIGHER_RATING && c->was && overall(c->was) >= overall(c->now) ? STARTER_HURT : c->why;
      text(RIGHT_EDGE, m, say == STARTER_HURT && c->rank ? u"PLAYER HURT" : why[say], 18, 0, NORMAL, RIGHT);
    }
  }
  U below = plan.n > plan.first + rows ? plan.n - plan.first - rows : 0;
  if (plan.n > rows) { Body s = {{0, 0, 0, 0}, {0, 0, 0, 0}, {LEFT_EDGE, foot_area.y0 - 40, RIGHT_EDGE, foot_area.y0 - 10}}; more_rows(&s, plan.first, below); }
  page_end();
}
// The buttons while the change list stands there. The table under it keeps its cursor: up and down move the list instead.
static U plan_step(U menu, U t, U msg, U team) {
  if (msg == 0xc && plan.n) {
    reorder_apply(team);
    plan.made = plan.n;
    refresh(t);
  } else if (msg == 0xa || msg == 0xc) {
    if (msg == 0xa) V(live(menu) + 0xa84) = 1;                    // B closes the list and not the page
  } else return msg != 7 && msg != 6;                             // nothing else does anything here
  V(t + 0xbc) = plan.cursor;
  plan.open = 0;
  SOUND(CURSOR_SOUND);
  return 1;
}
// The page's own list gives A (open the row) and B (the question about men who start twice) to these two of the game before the
// step function below sees the button: with the changes on the screen both keep still.
U FAST depth_go(U menu) { return plan.open ? 0 : ((F1)0x243a70)(menu); }
U FAST depth_ask(U menu) { return plan.open ? 0 : ((F1)0x243b50)(menu); }
U FAST depth_page(U menu, U msg) {
  news(msg);
  static const Text charts[] = {u"OFFENSE", u"4-3 DEFENSE", u"3-4 DEFENSE", u"SPECIAL TEAMS"};
  static const short at[] = {250, 716, 1182};
  static const Text heads[] = {u"STARTER", u"SECOND", u"THIRD"};
  if (msg == 1) plan.open = plan.made = 0;
  if (msg == 8 && live(menu)) return 1;
  if (!live(menu) || !V(live(menu) + 0x658)) return LIST(menu, msg);
  if (plan.open) {
    U t = table_of(menu), team = V(0xc1749c);
    if (msg == 5) { V(t + 0xbc) = plan.cursor; plan.open = 0; return LIST(menu, msg); }
    if (plan_step(menu, t, msg, team)) return 1;
    if (msg != 7) return LIST(menu, msg);
    plan.first += V(t + 0xbc) - 1;                               // the table's cursor rests on row 1; what moved it moves the list
    if ((int)plan.first < 0) plan.first = 0;
    V(t + 0xbc) = 1;
    ((F2)0x14d310)(menu, msg);
    draw_plan(menu, team);
    return 1;
  }
  if (msg == 0xd && may_reorder(V(0xc1749c))) {
    U t = table_of(menu), team = V(0xc1749c);
    SOUND(CURSOR_SOUND);
    if (may_undo(team)) { reorder_undo(team); plan.made = 0; refresh(t); return 1; }
    plan.n = reorder_plan(team, plan.list, SHOWN_CHANGES);
    plan.first = 0;
    plan.cursor = V(t + 0xbc);
    V(t + 0xbc) = 1;
    plan.open = 1;
    return 1;
  }
  if (msg == 0xe || msg == 0xf) { other_chart(menu, table_of(menu), msg == 0xe ? 1 : 3); return 1; }
  if (msg != 7) return LIST(menu, msg);
  U t = table_of(menu), n = V(t + 0xa4), cursor = V(t + 0xbc), team = V(0xc1749c), wide = page_w > 1500;
  W b[48], done[24];
  ((F2)0x14d310)(menu, msg);
  float end = foot_area.y0 - 10, low = end - BOX, room = low - GAP - 8 - TOP, high = n ? room / n : room;
  Page p = {(Text)V(page_of(menu)), team, may_undo(team) ? done : 0, 0, PAGE_TICKER, CHART < 4 ? charts[CHART] : 0, 0, low - GAP};
  if (plan.made) put(put_number(done, plan.made), plan.made == 1 ? u" CHANGE MADE" : u" CHANGES MADE");
  page((U *)menu, &p);
  if (may_reorder(team)) prompt(B_Y, may_undo(team) ? u"UNDO" : u"AUTO REORDER");
  if (high > 52) high = 52;
  float letter = high > 42 ? 20 : 18, step = wide ? 1 : .74f;
  prompt(B_A, u"CHANGE ORDER");
  prompt(B_TRIGGERS, u"OFFENSE / DEFENSE");
  prompt(B_B, u"BACK");
  heads_line(72, page_w - 72, 148);
  text(LEFT_EDGE, HEADS, u"POS", 16, 0, OVER, LEFT);
  for (U d = 0; d < 3; d++) text((at[d] + 46) * step, HEADS, heads[d], 16, 0, OVER, LEFT);
  for (U i = 0; i < n; i++) {
    float y = TOP + high * i, m = y + high / 2;
    U on = i == cursor;
    if (on) row_plate(y, high);
    else if (i && i % 4 == 0 && i != cursor + 1) rule(80, page_w - 80, y);
    text(LEFT_EDGE, m, slot_short(CHART, i), letter, 0, on ? INK : OVER, LEFT);
    for (U d = 0; d < 3; d++) {
      U man = ((F2)0x242c00)(2 + 2 * d, i);
      float x = at[d] * step, edge = d < 2 ? at[d + 1] * step - 34 : RIGHT_EDGE;
      if (!man) continue;
      number(x + 34, m, value(man, NO), 16, on ? d ? 0xff50555c : INK : d ? OVER : NOW, RIGHT);
      full_name(b, man);
      text(x + 46, m, b, letter, edge - x - 46 - 70, on ? INK : NORMAL, LEFT);
      if (hurt(man)) hurt_cross(edge - 52, m);
      number(edge, m, overall(man), letter + 1, on ? INK : d ? NORMAL : NOW, RIGHT);
    }
  }
  U man = cursor < n ? ((F2)0x242c00)(2, cursor) : 0;
  if (man) chosen(man, team, place_plate(CHART, cursor), 1, MODE == 2, 0, low, end);
  page_end();
  return 1;
}
