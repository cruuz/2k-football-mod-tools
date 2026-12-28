/* Modern franchise injured reserve (b780 IR1). EXPERIMENTAL / UNWITNESSED in game.

   Freestanding i386 code for the late allocator owner nfl2k5_injured_reserve, built by
   tools/nfl2k5_injured_reserve_build.py into mod_editor/core/nfl2k5_injured_reserve_code.py. No retail bytes live here.
   Every address beyond the game's fixed routines and globals is in ir_config (stubs.S), filled by the Studio when it
   installs the owner: the owner's writable store and the club append routine this build uses.

   Rules (Noah, 2026-11-03: "Do the full modern IR now"):
   * a player on injured reserve stays with his club, off the 53, so the club can fill the spot; up to 20 per club;
   * he must miss at least 4 of his club's games (played cells of the schedule grid, so a bye is not a game);
   * each club brings back at most 8 players in the regular season, and 2 more in the postseason (the 2026 rule for playoff
     clubs, 12/22); past that a player stays on injured reserve;
   * CPU clubs (and the user's when "CPU manages my depth chart" is on, as retail) put a player with 4 or more weeks
     out on injured reserve and bring back a healthy one who served the minimum; at 53 the game's own cut-down
     (0x2BF9A0, surplus position first, lowest value) makes the room. The best come first, starters before backups, and up
     to 2 returns wait for clearly better players who are due later this season (12/22: stars must
     not stay out because backups used the returns); with 2 or fewer left only a starter or a player at least as
     good as the club's average comes back;
   * IR salaries stay in the cap: the retail payroll 0xC3F00 adds 0x246F20, which reads this store;
   * the season rollover brings every IR player back to his club (as retail) and resets the returns;
   * league slots 32 and 33 (the Pro Bowl teams) never touch the store (Q66).

   Store: the owner's writable data (struct store). The retail table 0xE421E0 (32 x 5 player pointers) is kept as a
   mirror of each club's first five entries, so every other reader of it (the practice squad and arena owners'
   "listed" checks, the native franchise save writer) keeps working unchanged.

   Save: the retail IR block of the franchise front office (+0x4FD0, 32 x 5 x {u16 index, u16}). The native writer
   puts the mirror's indices in the low halves and zero in the high halves; ir_save_ext then fills the high halves with
   the extension (layout in mod_editor/core/nfl2k5_injured_reserve_save.py; keep the two in step). The native loader
   reads only the low halves, so an older build loads the first five per club as its own season-ending IR. */

typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef short i16;
typedef unsigned char u8;

#define FC __attribute__((fastcall))
#define G(a) (*(volatile u32 *)(a))
#define B(a) (*(volatile u8 *)(a))

/* ---- game routines (retail addresses; callers' conventions read from the retail code) ------------------------- */
#define CLUB_AT ((u8 *(FC *)(u32))0x000C4C50)                    /* league index -> club */
#define CLUB_INDEX ((u32 (FC *)(u8 *))0x000C4CA0)                 /* club -> league index */
#define CLUB_COUNT ((u32 (*)(void))0x000C4BE0)                    /* league clubs (34 in the postseason) */
#define MODE_GET ((u32 (*)(void))0x000C4B80)                      /* 2 = franchise */
#define STAGE_GET ((u32 (*)(void))0x000C4BB0)                     /* [0xE576A4] */
#define HUMAN ((u32 (FC *)(u8 *))0x0013EC30)                      /* the club's human flag */
#define REMOVE ((void (FC *)(u8 *, u8 *, u32, u32))0x002BD900)    /* club, player, 0, 0: off the club, not to FA */
#define LOG_TXN ((void (FC *)(u32, u8 *, u8 *, u32, u32, u32))0x002BFDF0)   /* kind 0xC: placed on injured reserve */
#define RECOUNT ((void (FC *)(u8 *))0x000C3F00)                   /* club count and payroll (+0x124) */
#define VALUE ((float (FC *)(u8 *, u32))0x00246D80)               /* the cut-down's player value (kind 1) */
#define CUT_DOWN ((void (FC *)(u8 *, u32))0x002BF9A0)             /* club, limit: the CPU cut-down */
#define SALARY_A ((u32 (FC *)(u8 *))0x000E6380)
#define SALARY_B ((u32 (FC *)(u32, u32, u32))0x000E6020)
#define ASK ((u32 (FC *)(u8 *, const u16 *))0x0014E540)           /* yes/no dialog: 1 = yes */
#define TELL ((void (FC *)(u8 *, const u16 *))0x0014E520)         /* information dialog */
#define SELECTED ((u8 *(FC *)(u8 *))0x000F3250)                   /* the screen's selected player */
#define SCREEN ((u8 *(FC *)(u8 *))0x000F31B0)
#define REFRESH ((void (FC *)(u8 *))0x00174C70)
#define PLAYER_CLUB ((u8 *(FC *)(u8 *))0x00321530)                /* the club a player is on */
#define USER_CLUB ((u8 *(*)(void))0x0013EC80)                     /* [0xE3C0A0] */
#define STAGE_UI ((u32 (*)(void))0x00247AA0)
#define START_NEXT ((void (FC *)(u32))0x000C4EA0)                 /* displaced by the franchise-start site */

#define LEAGUE_ROOT 0x00B72918u
#define CPU_DEPTH 0x00E60140u                                     /* "CPU manages my depth chart" */
#define LEGACY_TABLE 0x00E421E0u
#define GRID 0x00E57C40u
#define GRID_CELLS 374u
#define WEEK 0x00E576B4u
#define LAST_WEEK 0x00E576B0u                                     /* the stage's end: 18 in the season */
#define CAREER ((u32 (FC *)(u8 *))0x0013E3A0)                     /* the injury is career-ending */
#define PLAYED 3u

#define CLUBS 32u
#define CAP 20u
#define LEGACY 5u
#define EXT_CAP 102u
#define MIN_GAMES 4
#define RETURNS 8u
#define LONG_WEEKS 4u
#define SPARE_RETURNS 2u
#define POST_RETURNS 2u
#define BETTER 0.05f                     /* "clearly better": 5 rating points */
#define STARTER 0.10f                    /* a starter goes before a backup up to 10 points better */
#define ACTIVE 53u
#define SLOTS 65u
#define TEAM_COUNT 0x11Cu
#define INJURED 0x80000000u
#define DIAGNOSED 0x40000000u

#define F_SEASON 1u                                               /* stays on injured reserve for the season */
#define CARRY (-100)                                              /* rollover leftover: eligible at once */

struct entry { u8 *p; i16 base; u8 flags; u8 how; };
struct club { u8 n; u8 returns; u8 pad[2]; struct entry e[CAP]; };
struct store {
    u32 magic, version;
    u32 placed_cpu, placed_user, placed_start, back_cpu, back_user, season_ending, refused, rollover_back,
        rollover_kept, loads_extended, loads_legacy, saves, weeks, dropped;
    struct club c[CLUBS];
};

struct config { u32 magic, version; struct store *store; u32 flags, career; };
extern const struct config ir_config;
#define S (ir_config.store)

/* The club append: the practice squad owner's (0x3EE0D0, it checks the club's room and the reserves) when its rollover
   site 0x246FB6 calls its IR restore 0x2952B0, else the retail append 0xC3EE0. Read at run time, so the order the two
   owners are installed in does not matter. */
#define PS_RESTORE_SITE 0x00246FB6u
#define PS_RESTORE 0x002952B0u
static u32 ps_on(void) {
    const u8 *s = (const u8 *)PS_RESTORE_SITE;
    return s[0] == 0xE8 && PS_RESTORE_SITE + 5 + *(const u32 *)(s + 1) == PS_RESTORE;
}
static u32 APPEND(u8 *club, u8 *p) {
    if (ps_on()) return ((u32 (FC *)(u8 *, u8 *))0x003EE0D0)(club, p);
    ((void (FC *)(u8 *, u8 *))0x000C3EE0)(club, p);
    return 1;
}

enum { HOW_GAME = 0, HOW_CPU = 1, HOW_USER = 2, HOW_START = 3, HOW_LOAD = 4 };

static u8 *root(void) { return (u8 *)G(LEAGUE_ROOT); }
static __attribute__((noinline)) void zero(void *at, u32 n) { __asm__ volatile("rep stosb" : "+D"(at), "+c"(n) : "a"(0) : "memory"); }

/* MyCareer's own man while a career is open, else 0. Its state block (tools/nfl2k5_my_career.S): "MCQB" at +0, his record at
   +2560. He is never put on injured reserve: MyCareer looks for him on the 53s and the practice squads, so away from both he
   had no club, could play no game and sign nowhere, and his career was over (12/26). */
static u8 *my_player(void) {
    const u8 *career = (const u8 *)ir_config.career;
    return career && *(const u32 *)career == 0x4251434Du ? *(u8 *const *)(career + 2560) : 0;
}

static u32 injured(const u8 *p) { return *(const u32 *)(p + 0x20) & INJURED; }
static u32 weeks_out(const u8 *p) { return (*(const u32 *)(p + 0x20) >> 22) & 0xFF; }
static u32 count_of(const u8 *club) { return club[TEAM_COUNT]; }

/* b81 stream-franchise I06: the Injuries screen (0xE66F0) reads +0x20 bit 30 (diagnosed) and +0x28 bits 0..9 (the
   2K5 injury type). nflverse's opening-day IR rows carry a body part, not a full 2K5 diagnosis, so a man placed on IR
   with no diagnosis gets bit 30 and the generic always-Out hamstring type here, at placement, instead of "Being looked
   at by the training staff", a blank duration and "Healthy". A real diagnosis is kept. A save is never rewritten at
   load (review D3: a signed franchise round trip keeps every player byte); an older save's undiagnosed IR man is read
   with that same type by the Front Office owner's Injuries screen readers instead (nfl2k5_front_office_delegation). */
static void diagnose(u8 *p) {
    u32 w = *(u32 *)(p + 0x20);
    if (!(w & DIAGNOSED)) *(u32 *)(p + 0x20) = w | DIAGNOSED;
    u16 *t = (u16 *)(p + 0x28);
    if (!(*t & 0x3FF)) *t = (u16)((*t & 0xFC00) | 18u | (20u << 5));
}

static i32 played(u32 c) {
    /* Stage 7 uses a separate preseason grid, replaced on opening day. */
    if (STAGE_GET() < 8) return 0;
    const u8 *cell = (const u8 *)GRID;
    i32 n = 0;
    for (u32 i = 0; i < GRID_CELLS; i++, cell += 8)
        if (cell[0] == PLAYED && (cell[1] == c || cell[2] == c)) n++;
    return n;
}

static i32 games(const struct entry *e, i32 now) {
    i32 g = now - e->base;
    return g < 0 ? 0 : g;
}

static void mirror(u32 c) {
    u8 **slot = (u8 **)(LEGACY_TABLE + 20 * c);
    for (u32 i = 0; i < LEGACY; i++) slot[i] = i < S->c[c].n ? S->c[c].e[i].p : 0;
}

static i32 locate(const u8 *p, u32 *slot) {
    for (u32 c = 0; c < CLUBS; c++)
        for (u32 i = 0; i < S->c[c].n; i++)
            if (S->c[c].e[i].p == p) { if (slot) *slot = i; return (i32)c; }
    return -1;
}

static u32 on_list(const u8 *club, const u8 *p) {
    u8 *const *list = (u8 *const *)club;
    u32 n = count_of(club);
    for (u32 i = 0; i < n && i < SLOTS; i++) if (list[i] == p) return 1;
    return 0;
}

static void drop(u32 c, u32 i) {
    struct club *k = &S->c[c];
    for (u32 j = i; j + 1 < k->n; j++) k->e[j] = k->e[j + 1];
    k->n--;
    k->e[k->n].p = 0;
    mirror(c);
}

/* ---- the retail entry points, retargeted ------------------------------------------------------------------- */

FC u32 ir_count(u8 *club) {
    u32 c = CLUB_INDEX(club);
    return c < CLUBS ? S->c[c].n : 0;
}

FC u8 *ir_get(u8 *club, u32 i) {
    u32 c = CLUB_INDEX(club);
    return c < CLUBS && i < S->c[c].n ? S->c[c].e[i].p : 0;
}

static __attribute__((noinline)) void fresh(void) {
    zero(S->c, sizeof(S->c));
    S->magic = 0x52493236u;  /* "62IR" */
    S->version = 1;
}

void ir_clear(void) {
    fresh();
    zero((void *)LEGACY_TABLE, CLUBS * LEGACY * 4);
}

FC u32 ir_payroll(u8 *club) {
    if (MODE_GET() != 2) return 0;
    u32 c = CLUB_INDEX(club), total = 0;
    if (c >= CLUBS) return 0;
    for (u32 i = 0; i < S->c[c].n; i++) {
        u8 *p = S->c[c].e[i].p;
        u32 w = *(u32 *)(p + 0x24);
        total += SALARY_A(p);
        total += SALARY_B(*(u16 *)(p + 0x0A), (w >> 20) & 0xF, (w >> 24) & 0xF);
    }
    return total;
}

/* Cap Manager forecasts and its three highest-paid rows share the retail loop at
   0x347CA0. Feed its existing salary calculation the same active + IR membership as RECOUNT. */
FC u32 ir_display_count(u8 *club) {
    return count_of(club) + (MODE_GET() == 2 ? ir_count(club) : 0);
}

FC u8 *ir_display_player(u8 *club, u32 slot) {
    u32 n = count_of(club);
    return slot < n ? ((u8 **)club)[slot] : ir_get(club, slot - n);
}

/* b82: beyond five a club the whole league shares EXT_CAP slots, all the save has room for. With 2026 rosters the franchise
   start used every one of them, so a person's club could place nobody. Each club a person runs now keeps the slots it needs
   to fill its own 20; the computer clubs stop at that line. At the franchise start nobody may be known as a person yet: one
   club's share is kept then. */
static u32 person(u32 c) { u8 *club = CLUB_AT(c); return club && HUMAN(club); }

static i32 shared_left(u32 c) {
    i32 left = EXT_CAP, kept = 0;
    for (u32 d = 0; d < CLUBS; d++) {
        i32 n = S->c[d].n > LEGACY ? S->c[d].n : LEGACY;
        left -= n - (i32)LEGACY;
        if (person(d)) kept += (i32)CAP - n;
    }
    return person(c) ? left : left - (kept ? kept : (i32)(CAP - LEGACY));
}

static u32 activate(u32 c, u32 i, u8 *club, u32 how);
static u32 roster_full(u8 *club);

/* The league is full and a person asks: the computer player with the fewest weeks left goes back to his club's roster, if
   that club has a spot. No return is spent. act = 0 only tells whether there is one. */
static u32 make_room(u32 act) {
    u32 best = 256, bc = 0, bi = 0;
    for (u32 c = 0; c < CLUBS; c++) {
        if (S->c[c].n <= LEGACY || person(c) || roster_full(CLUB_AT(c))) continue;
        for (u32 i = 0; i < S->c[c].n; i++) {
            u32 w = injured(S->c[c].e[i].p) ? weeks_out(S->c[c].e[i].p) : 0;
            if (w < best) { best = w; bc = c; bi = i; }
        }
    }
    if (best > 255 || !act) return best < 256;
    if (activate(bc, bi, CLUB_AT(bc), HOW_CPU)) return 0;
    S->c[bc].returns--;
    return 1;
}

/* p = 0 asks whether the club could place one more man; nothing changes then. */
static u32 place(u8 *p, u8 *club, u32 how) {
    u32 c = CLUB_INDEX(club);
    if (c >= CLUBS) return 0;                                         /* Q66: no Pro Bowl club, no write past */
    struct club *k = &S->c[c];
    if (p) {
        if (p == my_player()) return 0;
        diagnose(p);
        if (!on_list(club, p) || locate(p, 0) >= 0) return 0;
    }
    if (k->n >= CAP || (k->n >= LEGACY && shared_left(c) <= 0
                        && (how == HOW_CPU || how == HOW_START || !person(c) || !make_room(p != 0)))) { S->refused++; return 0; }
    if (!p) return 1;
    k->e[k->n].p = p;
    k->e[k->n].base = (i16)played(c);
    k->e[k->n].flags = 0;
    k->e[k->n].how = (u8)how;
    k->n++;
    mirror(c);
    REMOVE(club, p, 0, 0);
    /* b81 I12: 162 opening-day IR places burned 27% of the fixed 600-row transaction ring before Week 1.
       Keep the roster edit; skip the log entry when this is the Day-1 IR snapshot. */
    if (how != HOW_START) LOG_TXN(0xC, p, club, 0, 0, 1);
    RECOUNT(club);
    if (how == HOW_CPU) S->placed_cpu++;
    else if (how == HOW_START) S->placed_start++;
    else S->placed_user++;
    return 1;
}

FC u32 ir_place(u8 *p, u8 *club) { return place(p, club, HOW_GAME); }

/* Everybody who is out for LONG_WEEKS or more, the longest first and one man a club in turn, so that the shared slots go to
   the men who are out for the season. A person's club takes part at the franchise start, and in the season only while the
   computer manages his depth chart. */
static void place_longest(u32 how) {
    for (u32 w = 256, next; w >= LONG_WEEKS; w = next) {
        next = 0;
        for (u32 c = 0; c < CLUBS; c++) {
            u8 **club = (u8 **)CLUB_AT(c);
            if (!club || (how == HOW_CPU && !G(CPU_DEPTH) && person(c))) continue;
            for (u32 i = 0; i < count_of((u8 *)club) && i < SLOTS; i++) {
                u32 out = club[i] && injured(club[i]) ? weeks_out(club[i]) : 0;
                if (out == w && place(club[i], (u8 *)club, how)) { next = w; break; }      /* once more with this length */
                if (out < w && out > next) next = out;
            }
        }
    }
}

/* b81 modern numbers: a player on injured reserve keeps the rights to his
   number. With the modern numbers owner nobody on his club can be given it while he is out; a club-mate who wears it
   anyway (a save or roster made before, or a 2004 build) is renumbered when he comes back, after the append, through
   the game's jersey routine 0x2BD260 (keep = 1: the returner, now on the active list, holds the number, so the routine
   gives the club-mate a free one). The returner's own number is never changed. Retail gave an IR man's number away
   (its routine reads only the active list) and his return made a duplicate. */
#define JERSEY ((void (FC *)(u8 *, u8 *, u32))0x002BD260)
static __attribute__((noinline)) void restore_number(u8 *club, u8 *p) {
    u8 *const *list = (u8 *const *)club;
    for (u32 i = 0; i < count_of(club) && i < SLOTS; i++) {
        u8 *q = list[i];
        if (q && q != p && !((*(const u32 *)(q + 0x20) ^ *(const u32 *)(p + 0x20)) & 0x3F8)) JERSEY(q, club, 1);
    }
}

static u32 append_room(u8 *club) {
    return ps_on() ? 1 : count_of(club) < SLOTS;                  /* the practice squad's append checks itself */
}

void ir_rollover(void) {
    for (u32 c = 0; c < CLUBS; c++) {
        u8 *club = CLUB_AT(c);
        struct club *k = &S->c[c];
        struct entry was[CAP];
        u8 *back[CAP];
        u32 n = k->n, kept = 0, b = 0;
        for (u32 i = 0; i < n; i++) was[i] = k->e[i];
        zero(k, sizeof *k);            /* off the store (and the mirror) first: the append's own "owned" checks; no return used */
        mirror(c);
        for (u32 i = 0; i < n; i++) {
            struct entry e = was[i];
            if (club && append_room(club) && APPEND(club, e.p)) {
                back[b++] = e.p;
                S->rollover_back++;
                continue;
            }
            e.base = CARRY;                                           /* no room: stays, eligible at once */
            e.flags = 0;
            k->e[kept++] = e;
            S->rollover_kept++;
        }
        k->n = (u8)kept;
        mirror(c);
        if (club) RECOUNT(club);
        /* b81: each returner wears his own number again. Only now, with the store rebuilt: a club-mate the jersey routine
           renumbers must see the men who stay on IR (review S2), and every returner is on the active list. */
        for (u32 i = 0; i < b; i++) restore_number(club, back[i]);
    }
}

/* ---- returns ------------------------------------------------------------------------------------------------ */

enum { OK = 0, NOT_ON_IR, TOO_SOON, STILL_HURT, SEASON_OUT, NO_RETURNS, ROSTER_FULL, NOT_ADDED };

static u32 returns_left(u32 c) {
    u32 most = STAGE_GET() == 9 ? RETURNS + POST_RETURNS : RETURNS, used = S->c[c].returns;
    return used < most ? most - used : 0;
}

static u32 why_not(u32 c, u32 i, i32 now) {
    const struct entry *e = &S->c[c].e[i];
    if (e->flags & F_SEASON) return SEASON_OUT;
    if (games(e, now) < MIN_GAMES) return TOO_SOON;
    if (injured(e->p)) return STILL_HURT;
    if (!returns_left(c)) return NO_RETURNS;
    return OK;
}

static u32 roster_full(u8 *club) { return count_of(club) >= (STAGE_GET() >= 8 ? ACTIVE : SLOTS) || !append_room(club); }

static u32 activate(u32 c, u32 i, u8 *club, u32 how) {
    struct club *k = &S->c[c];
    u8 *p = k->e[i].p;
    if (roster_full(club)) return ROSTER_FULL;
    struct entry keep = k->e[i];
    drop(c, i);
    if (!APPEND(club, p)) {                                           /* refused: he stays where he was */
        for (u32 j = k->n; j > i; j--) k->e[j] = k->e[j - 1];
        k->e[i] = keep;
        k->n++;
        mirror(c);
        return NOT_ADDED;
    }
    restore_number(club, p);                                          /* b81: he wears his own number again */
    k->returns++;
    RECOUNT(club);
    if (how == HOW_CPU) S->back_cpu++; else S->back_user++;
    return OK;
}

/* 1: he is on injured reserve. MyCareer's own man never stays there (a career saved while he was, or the 2004 pass): the first
   question brings him back to his club, no return is spent, and the answer is 2. MyCareer asks when it misses him. */
FC u32 ir_find(u8 *p, u8 **club_out) {
    u32 i;
    i32 c = locate(p, &i);
    if (c < 0) return 0;
    u8 *club = CLUB_AT((u32)c);
    if (club_out) *club_out = club;
    if (p != my_player()) return 1;
    if (roster_full(club)) CUT_DOWN(club, count_of(club) - 1);
    if (activate((u32)c, i, club, HOW_CPU)) return 1;
    S->c[c].returns--;
    return 2;
}

static float average_value(u8 *club) {
    u8 **list = (u8 **)club;
    u32 n = count_of(club);
    float sum = 0;
    for (u32 i = 0; i < n; i++) sum += VALUE(list[i], 0);
    return n ? sum / (float)n : 0;
}

/* the men who start at each position, in the game's position order */
static const u8 starters[17] = {1, 1, 1, 3, 3, 1, 1, 1, 1, 1, 2, 2, 1, 2, 2, 2, 2};

static u32 starts(u8 *club, u8 *p) {
    u8 **list = (u8 **)club;
    u32 better = 0, pos = p[0x35];
    float v = VALUE(p, 0);
    for (u32 i = 0; i < count_of(club); i++)
        if (list[i][0x35] == pos && !injured(list[i]) && VALUE(list[i], 0) > v) better++;
    return pos < 17 && better < starters[pos];
}

static float worth(u8 *club, u8 *p) { return VALUE(p, 0) + (starts(club, p) ? STARTER : 0); }

/* May the CPU spend a return on him now? Not while the ones left are needed for clearly better players of the club who are
   due before the regular season ends (in the postseason nobody is waited for). */
static u32 spend(u32 c, u8 *club, u8 *p) {
    const struct club *k = &S->c[c];
    u32 left = returns_left(c), later = 0;
    float v = worth(club, p);
    if (left > SPARE_RETURNS) return 1;
    if (STAGE_GET() == 8)
        for (u32 i = 0; i < k->n; i++) {
            u8 *q = k->e[i].p;
            if (injured(q) && !CAREER(q) && G(WEEK) + weeks_out(q) < G(LAST_WEEK) && worth(club, q) > v + BETTER) later++;
        }
    return left > later && (starts(club, p) || v >= average_value(club));
}

/* human: the user's club when "CPU manages my depth chart" is on. Its injured players go on IR as retail's pass did,
   but nobody of his is released to make room: a return then waits for an open roster spot. */
static void cpu_week(u32 c, u8 *club, u32 human) {
    i32 now = played(c);
    struct club *k = &S->c[c];
    for (;;) {
        u32 best = CAP;
        float top = 0;
        for (u32 i = 0; i < k->n; i++) {
            if (why_not(c, i, now) != OK) continue;
            float v = worth(club, k->e[i].p);
            if (best == CAP || v > top) { best = i; top = v; }
        }
        if (best == CAP || !spend(c, club, k->e[best].p)) return;
        if (count_of(club) >= ACTIVE && !human) CUT_DOWN(club, ACTIVE - 1);
        if (activate(c, best, club, HOW_CPU) != OK) return;
    }
}

void ir_weekly(void) {
    u32 stage = STAGE_GET();
    if (stage != 8 && stage != 9) return;
    S->weeks++;
    place_longest(HOW_CPU);
    u32 n = CLUB_COUNT();
    if (n > CLUBS) n = CLUBS;                                          /* Q66: the Pro Bowl clubs are not walked */
    for (u32 c = 0; c < n; c++) {
        u8 *club = CLUB_AT(c);
        u32 human = person(c);
        if (club && (!human || G(CPU_DEPTH))) cpu_week(c, club, human);
    }
    place_longest(HOW_CPU);                                            /* the slots the returns have opened */
}

/* The franchise start (after the club loop of 0x13EE10): a roster's real IR players (injured, 4 or more weeks out)
   start on injured reserve, every club. */
void ir_start(void) { place_longest(HOW_START); }

FC void ir_start_hook(u32 ecx) {
    START_NEXT(ecx);
    ir_start();
}

/* ---- the user's IR action (both retail screens' button 1, the retail 0x247070) ----------------------------------- */

#define PACKED __attribute__((aligned(1)))
static const char T_PLACE[] PACKED = "Injured reserve takes him off your 53-man roster. He must miss at least 4 games. Your team can "
                             "bring back up to 8 players a season. Continue?";
static const char T_PLACE2[] PACKED = "Place this player on the Injured Reserve list?";
static const char T_FULL[] PACKED = "Your injured reserve list is full.";
static const char T_LEAGUE[] PACKED = "The league has no free injured reserve slot this week.";
static const char T_HEALTHY[] PACKED = "Only an injured player can go on injured reserve.";
static const char T_BACK[] PACKED = "Bring this player back from injured reserve? This uses one of your team's returns "
                            "for the season.";
static const char T_SOON[] PACKED = "This player must miss at least 4 games on injured reserve before he can return.";
static const char T_HURT[] PACKED = "This player is still injured. He can return once he is healthy.";
static const char T_SEASON[] PACKED = "Your team has no returns from injured reserve left. This player stays on injured "
                              "reserve.";
static const char T_ROOM[] PACKED = "Your roster is full. Release a player before bringing this player back from injured "
                            "reserve.";

/* The texts are kept as single bytes and widened here: the dialogs copy what they show. */
static __attribute__((noinline)) u32 dialog(u8 *ctx, const char *text, u32 ask) {
    u16 wide[256];
    u32 i = 0;
    do wide[i] = (u8)text[i]; while (text[i++]);
    if (ask) return ASK(ctx, wide);
    TELL(ctx, wide);
    return 0;
}
#define tell(ctx, text) dialog(ctx, text, 0)
#define ask(ctx, text) dialog(ctx, text, 1)

FC void ir_user_action(u8 *ctx) {
    if (MODE_GET() != 2) return;
    u8 *p = SELECTED(ctx);
    if (!p) return;
    u32 stage = STAGE_UI();
    if (stage != 7 && stage != 8 && stage != 9) return;
    u8 *user = USER_CLUB();
    u32 slot;
    i32 c = locate(p, &slot);
    if (c >= 0) {
        u8 *club = CLUB_AT((u32)c);
        if (club != user) return;
        u32 why = why_not((u32)c, slot, played((u32)c));
        const char *text = why == TOO_SOON ? T_SOON : why == STILL_HURT ? T_HURT : why != OK ? T_SEASON : T_ROOM;
        if (why == OK && !roster_full(club)) {
            if (!ask(ctx, T_BACK)) return;
            if (activate((u32)c, slot, club, HOW_USER) == OK) { REFRESH(SCREEN(ctx)); return; }
        }
        tell(ctx, text);
        return;
    }
    u8 *club = PLAYER_CLUB(p);
    if (!club || club != user) return;
    if (!injured(p)) { tell(ctx, T_HEALTHY); return; }
    if (place(0, club, HOW_USER)) {
        if (!ask(ctx, T_PLACE) || !ask(ctx, T_PLACE2)) return;
        if (place(p, club, HOW_USER)) { REFRESH(SCREEN(ctx)); return; }
    }
    tell(ctx, ir_count(club) >= CAP ? T_FULL : T_LEAGUE);
}

/* ---- the save extension (front office +0x4FD0) ------------------------------------------------------------------ */

#define OFF_IR 0x4FD0u
#define CELLS 160u
#define W_MAGIC 0u
#define W_SUM 1u
#define W_RETURNS 2u
#define W_COUNTS 10u
#define W_STATES 18u
#define W_EXT 58u
#define MAGIC 0x5249u

static u16 *lo(u8 *office, u32 k) { return (u16 *)(office + OFF_IR + 4 * k); }
static u16 *hi(u8 *office, u32 k) { return (u16 *)(office + OFF_IR + 4 * k + 2); }
static u32 nib(u8 *office, u32 w, u32 i) { return (*hi(office, w + i / 4) >> (4 * (i % 4))) & 15; }
static void set_nib(u8 *office, u32 w, u32 i, u32 v) {
    u16 *h = hi(office, w + i / 4);
    *h = (u16)((*h & ~(15u << (4 * (i % 4)))) | ((v & 15) << (4 * (i % 4))));
}

static u16 checksum(u8 *office) {
    u32 a = 1, b = 0;
    for (u32 h = 0; h < 2; h++)                                        /* the low halves, then the high ones from W_RETURNS */
        for (u32 k = h * W_RETURNS; k < CELLS; k++) { a = (a + lo(office, k)[h]) % 65521u; b = (b + a) % 65521u; }
    return (u16)(a ^ (b << 1) ^ (b >> 15));
}

static u32 state_of(const struct entry *e, i32 now) {
    i32 g = games(e, now);
    return (u32)(g > 7 ? 7 : g) | ((e->flags & F_SEASON) ? 8u : 0u);
}

/* After the native writer filled the 160 cells (low = mirror index or 0xFFFF, high = 0). */
void ir_save_ext(u8 *office) {
    u8 *r = root();
    u8 *table = *(u8 **)(r + 4);
    u32 w = W_EXT;
    for (u32 k = W_RETURNS; k < CELLS; k++) *hi(office, k) = 0;
    for (u32 c = 0; c < CLUBS; c++) {
        struct club *k = &S->c[c];
        i32 now = played(c);
        set_nib(office, W_RETURNS, c, k->returns);
        u32 extra = k->n > LEGACY ? k->n - LEGACY : 0;
        set_nib(office, W_COUNTS, c, extra);
        for (u32 i = 0; i < k->n && i < LEGACY; i++) set_nib(office, W_STATES, c * LEGACY + i, state_of(&k->e[i], now));
        for (u32 i = LEGACY; i < k->n && w < CELLS; i++, w++) {
            u32 index = (u32)(k->e[i].p - table) / 0x54;
            *hi(office, w) = (u16)((index & 0xFFF) | (state_of(&k->e[i], now) << 12));
        }
    }
    *hi(office, W_MAGIC) = MAGIC;
    *hi(office, W_SUM) = checksum(office);
    S->saves++;
}

static u32 listed_anywhere(const u8 *p) {
    for (u32 c = 0; c < CLUBS; c++) { u8 *club = CLUB_AT(c); if (club && on_list(club, p)) return 1; }
    return 0;
}

static __attribute__((noinline)) void put_back(struct club *k, u8 *p, u32 st, i32 now) {
    struct entry *e = &k->e[k->n++];
    e->p = p;
    *(u16 *)&e->flags = (u16)(st >> 3 | HOW_LOAD << 8);          /* flags (F_SEASON or 0) and how */
    /* b82: in the preseason only 7 counts: a man kept over the rollover (CARRY), eligible at once. Less than 7 is beta 80's
       count of preseason games. */
    st &= 7;
    if (st == 7 || STAGE_GET() >= 8) now -= st;
    e->base = (i16)now;
}

/* After the native loader put each low half's player into the retail table (mirror). */
void ir_load_ext(u8 *office) {
    u8 *r = root();
    u8 *table = *(u8 **)(r + 4);
    u32 players = *(u32 *)r;
    u32 ext = *hi(office, W_MAGIC) == MAGIC && *hi(office, W_SUM) == checksum(office);
    u8 **legacy = (u8 **)LEGACY_TABLE;
    fresh();
    u32 w = W_EXT;
    for (u32 c = 0; c < CLUBS; c++) {
        struct club *k = &S->c[c];
        i32 now = played(c);
        for (u32 i = 0; i < LEGACY; i++) {
            u8 *p = legacy[c * LEGACY + i];
            if (!p || locate(p, 0) >= 0) continue;
            u32 st = ext ? nib(office, W_STATES, c * LEGACY + i) : 0;
            put_back(k, p, st, now);
        }
        if (ext) {
            k->returns = (u8)nib(office, W_RETURNS, c);
            for (u32 j = nib(office, W_COUNTS, c); j && w < CELLS; j--, w++) {
                u32 v = *hi(office, w), index = v & 0xFFF, st = v >> 12;
                u8 *p = table + 0x54 * index;
                if (index >= players || k->n >= CAP || locate(p, 0) >= 0 || listed_anywhere(p)) { S->dropped++; continue; }
                put_back(k, p, st, now);
            }
        }
        mirror(c);
    }
    if (ext) S->loads_extended++; else S->loads_legacy++;
    if (MODE_GET() == 2) {
        if (ir_config.flags) ((void (FC *)(u8 *, struct store *))ir_config.flags)(r, S);
        for (u32 c = 0; c < CLUBS; c++) {
            u8 *club = CLUB_AT(c);
            if (club) RECOUNT(club);
        }
    }
}
