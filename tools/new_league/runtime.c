/* New MyNFL settings: "Existing Injuries" and Auto Save On. EXPERIMENTAL.

   Freestanding i386 code of the owner nfl2k5_new_league, built by tools/nfl2k5_new_league_build.py into
   mod_editor/core/nfl2k5_new_league_code.py. No retail bytes live here. The page "MyNFL Options" (definition 0x500DC8) names
   its rows and its events through two pointers; the Studio points both at this owner's copies. No game code is changed.

   Existing Injuries On (the default, set every time the page opens): START runs the game's own handler and nothing else.
   Off: right before the game's league start 0x13EE10, for the 32 clubs, their practice squads and every other man:
   * the game's own heal 0xE6680 on every hurt man, so the injured reserve owner finds nobody to place;
   * the hurt men the roster lists behind the starters (those it keeps for injured reserve stand on the last depth place, 7)
     are seated: if such a man is at least 3 points better than the weakest starter of his position (0.03 at 0x4F0F48, the
     margin of the depth chart locks) he takes exactly that starter's place (rank and side, so left and right stay) and that
     starter becomes the first backup. Where three start (WR, CB) he then stands before every starter he beats by the same
     3 points, and those move down one place: the best receiver is never the third. Behind the starters comes a man better
     than the weakest of them by less than 3 points, then a starter who just lost his place, then he goes in by rating,
     where the roster's mark counts as 6.5 points. The second center is the long snapper: he keeps his place, the
     others stand behind him. A position without such a man keeps its order;
   * the roster's mark, bit 4 of byte +0x0F (below the helmet type, zero in every retail record): a hurt man who has it
     starts when he is healthy, or is the club's own kicker or punter. Nothing else uses that bit. (Not the depth side of
     a man on place 7 and not the top bits of +0x1B: the game reads the first and keeps part of an injury in the second.)
     A marked man needs no 3 points: he starts when he is at least level with the weakest starter. A marked kicker or
     punter gets his place back whatever the two numbers are;
   * with the practice squad owner in the build, a club over 53 moves men to its OWN practice squad until it has 53,
     a second kicker or punter (or a ninth man at a position: the chart has eight places) first, then the lowest value of
     the whole club. Never a starter, a man the roster's own chart had as a starter, the long snapper or a returning man
     with the roster's mark; and every position keeps the men the game's own cut wants there (0x2BD410), two of each
     safety and three halfbacks (12/28: a club with two soon had none, and a receiver ran). In a roster without any mark
     every returning man may be a starter: healthy backups go first, a returning man only when nobody else can (kickers and
     punters go by their numbers). If the holder went, the punter holds. Nobody is released: no club carries more
     than 65 men;
   * a club-mate wearing a returning man's number gets a new one, as on a return from injured reserve.
   The start changes the roster in memory, and going back from Team Select does not load it again. So both ways keep a copy
   of the roster (from the main heap) and put it back when the player starts again or leaves the page. With On the start puts
   the long injured on injured reserve: a second start would empty the reserve and find nobody to put there, and Play Now
   would be without them. After Off, On has its injuries again and Play Now the roster it had. The copy goes back only over
   exactly the roster the start left and only while no league runs, never over one that was played, loaded or reloaded.
   Without room for the copy a league with Off does not start: nothing is changed, the game says so and the page stays open.
   A league with On then starts without a copy.
   MyCareer calls 0x13EE10 from its own code and never comes here. */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define FC __attribute__((fastcall))
#define G(a) (*(volatile u32 *)(a))
#define W(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define H(p, o) (*(u16 *)((u8 *)(p) + (o)))
#define CALL0(a) ((void (*)(void))(a))()

#define ASK_START ((u32 (FC *)(u8 *))0x00148AB0)                  /* "start a new MyNFL?" */
#define PUSH ((void (FC *)(u8 *, u32))0x0006E390)                 /* manager, page definition */
#define CLUB_AT ((u8 *(FC *)(u32))0x000C09B0)                     /* roster order, as the league start walks the clubs */
#define HEAL ((void (FC *)(u8 *))0x000E6680)
#define VALUE ((float (FC *)(u8 *, u32))0x00246D80)               /* the auto depth's and the cut's rating, edx = 1 */
#define NEEDED ((u32 (FC *)(u32))0x002BD410)                      /* men the cut wants to keep at a position */
#define DEMOTE ((u32 (FC *)(u8 *, u8 *))0x003DCBE8)               /* practice squad owner: active list to squad */
#define RERANK ((void (FC *)(u8 *))0x00243790)                    /* closes gaps in the depth chart, finds the returners */
#define JERSEY ((void (FC *)(u8 *, u8 *, u32))0x002BD260)
#define MARGIN (*(volatile float *)0x004F0F48)                    /* 0.03 */
#define MAIN_HEAP ((u8 *(*)(void))0x00038FB0)
#define ALLOCATE ((u32 *(FC *)(u8 *, u32))0x00048700)            /* heap, bytes: 0 if there is no room */
#define FREE ((void (FC *)(u32 *))0x00048870)
#define NOTICE ((void (FC *)(u8 *, const u16 *))0x0014E520)       /* one button; comes back when it was pressed */
#define ARENA 0x00B72804u                                        /* the roster in memory and its size */
#define ARENA_BYTES 0x00B72808u
#define SEASON 0x00E576A0u                                       /* 2 while a league runs; B on Team Select makes it 0 */
#define CUSTOMIZE_LEAGUE 0x0052ABE0u
#define DEFAULTS_SLOT 0x00500A2Cu                                 /* the page's own callbacks, read when they are needed: */
#define LEAVE_SLOT 0x00500A74u                                    /* another owner may have changed them */
#define START_SLOT 0x005009DCu
#define ROSTER 0x00B72918u
#define DEPTH_PAGES 0x100u                                        /* manager: pages on the stack */
#define TEAM_COUNT 0x11Cu
#define HOLDER 0x194u                                              /* places in the club's list, 0xFF = nobody */
#define KICKING 0x197u
#define SNAPPER 0x198u
#define CLUBS 32u
#define SLOTS 65u
#define ACTIVE 53u
#define POSITIONS 17u
#define RESERVE_PLACE 7u
#define KICKERS 1u                                                 /* kicker, punter */
#define PUNTER 2u
#define SAFETIES 5u                                                /* free, strong */
#define CENTER 12u                                                /* the second one snaps on punts and kicks */

/* The practice squad owner sends the season rollover's return from injured reserve to its own routine. */
#define PS_SITE 0x00246FB6u
#define PS_RESTORE 0x002952B0u

struct state { u32 off, autosave_was, started, unused[2], *copy, bytes, sum; };
struct config { u32 magic, version; struct state *state; u32 *autosave; };
extern const struct config nl_config;
#define S (nl_config.state)
#define AUTO (nl_config.autosave)

static const u8 __attribute__((aligned(1))) starters[POSITIONS] = {1, 1, 1, 3, 3, 1, 1, 1, 1, 1, 2, 2, 1, 2, 2, 2, 2};

static u32 rank_of(const u8 *p) { return (H(p, 0x28) >> 10) & 7; }
/* listed behind the starters and the long snapper */
static u32 behind(const u8 *p) {
    return p[0x35] < POSITIONS && rank_of(p) >= starters[p[0x35]] + (p[0x35] == CENTER ? 1u : 0u);
}
static u32 count_of(const u8 *club) { return club[TEAM_COUNT] < SLOTS ? club[TEAM_COUNT] : SLOTS; }
#define MARK 0x10u                                                /* in byte +0x0F: the roster's mark */
static u32 marked(const u8 *p) { return p[0x0F] & MARK; }
static u32 number_of(const u8 *p) { return (W(p, 0x20) >> 3) & 0x7F; }
static u32 hurt(const u8 *p) { return W(p, 0x20) >> 31; }

static u32 squads(void) {
    return *(const u8 *)PS_SITE == 0xE8 && PS_SITE + 5 + *(const u32 *)(PS_SITE + 1) == PS_RESTORE;
}

/* one man of the club while it is put in order; v = his rating, row = the same for the order behind the starters, both as
   the bits of a float (never negative: they compare as whole numbers) */
struct man { u8 *p; int v, row; u32 is; };
#define KNOWN 0.065f                                              /* what the roster's mark is worth behind the starters */
#define FIRST 0x7F000000                                          /* a starter who just lost his place: the first backup */
/* BACK: he was hurt and waits for a place, SEATED: he has it. SAFE: never to the squad, KEPT: only while others can go.
   GONE: he went there */
enum { BACK = 1, SAFE = 2, SEATED = 4, GONE = 8, KEPT = 16 };

/* `top` is not 3 points better than `low`; as the depth chart locks compare */
static __attribute__((noinline, regparm(2))) u32 level(const struct man *low, const struct man *top) {
    return *(const float *)&low->v + MARGIN > *(const float *)&top->v;
}

/* ---- one position of one club ------------------------------------------------------------------------------- */

static void seat(struct man *all, struct man *end, u32 pos) {
    struct man *men[SLOTS], *m;
    u16 place[SLOTS];
    u32 k = 0, old, i, lock = 0;                                  /* lock = the depth chart locks of the position, if it has any */
    /* the men who hold a place, in depth order; the places themselves (rank, side) stay in this order */
    for (u32 rank = 0; rank < 8; rank++)
        for (m = all; m < end; m++) {
            if (m->p[0x35] != pos || rank_of(m->p) != rank || m->is & BACK) continue;
            place[k] = H(m->p, 0x28) >> 10;
            lock |= m->p[0x52] & 3;
            men[k++] = m;
        }
    old = k;
    u32 first = starters[pos], next = first + (pos == CENTER && k > first ? 1u : 0u);       /* behind the long snapper */
    for (;;) {
        struct man *best = 0;
        for (m = all; m < end; m++)
            if (m->p[0x35] == pos && (m->is & (BACK | SEATED)) == BACK && (!best || m->v > best->v)) best = m;
        if (!best) break;
        best->is |= SEATED;
        u32 at = k;
        if (k >= first) {
            u32 weak = 0;
            for (i = 1; i < first; i++) if (men[i]->v < men[weak]->v) weak = i;
            m = men[weak];
            if (!level(m, best) || (best->is & SAFE && (pos - KICKERS < 2 || best->v >= m->v))) {
                /* of three starters he stands before those he beats, the others move down */
                for (; first == 3 && weak && !level(men[weak - 1], best); weak--) men[weak] = men[weak - 1];
                men[weak] = best;
                best = m;
                m->row = FIRST;
                at = next;
            } else
                /* behind the starters by rating; better than the weakest of them by less than the 3 points: right behind them */
                for (at = next; at < k; at++)
                    if (men[at]->row < best->row || (best->v > m->v && !(men[at]->is & BACK))) break;
        }
        for (i = k; i > at; i--) men[i] = men[i - 1];
        men[at] = best;
        k++;
    }
    if (k == old) return;
    for (i = 0; i < k; i++) {
        u8 *p = men[i]->p;
        u32 row = i < RESERVE_PLACE ? i : RESERVE_PLACE;
        u32 fields = i < old ? place[i] : row | row << 3;
        H(p, 0x28) = (u16)((H(p, 0x28) & 0x3FF) | fields << 10);
        if (men[i]->is & BACK || row == RESERVE_PLACE)
            p[0x52] = (u8)((p[0x52] & ~3u) | (row < RESERVE_PLACE ? lock : 0));
    }
}

/* the man to move to the practice squad (the rule is in the heading), 0 if nobody can go */
static struct man *spare(struct man *all, struct man *end) {
    int over[POSITIONS], low = 0;
    struct man *pick = 0, *m;
    for (u32 i = 0; i < POSITIONS; i++) over[i] = -(int)(NEEDED(i) + (i - SAFETIES < 3));  /* one more of each safety and a third halfback */
    for (m = all; m < end; m++) if (!(m->is & GONE) && m->p[0x35] < POSITIONS) over[m->p[0x35]]++;
    for (m = all; m < end; m++) {
        u32 pos = m->p[0x35];
        if (m->is & GONE || !behind(m->p) || over[pos] <= 0 || (pos - KICKERS >= 2 && m->is & SAFE)) continue;
        int v = m->v;
        if (pos - KICKERS < 2 || over[pos] + (int)NEEDED(pos) > 8) v -= 0x40000000;        /* before all the others */
        if (!pick || v < low) { pick = m; low = v; }
    }
    return pick;
}

/* have: 1 = the build has practice squads, MARK = somebody in the roster has the mark */
static void club_fresh(u8 *club, u32 have) {
    u8 *const *list = (u8 *const *)club;
    struct man all[SLOTS], *end = all, *m;
    u32 n = count_of(club), backs = 0, i;
    for (i = 0; i < n; i++, end++) {
        u8 *p = list[i];
        u32 waits = behind(p), was = hurt(p);
        end->p = p;
        end->is = !waits || (was && marked(p)) ? SAFE : 0;
        if (was) {
            if (waits) { end->is |= BACK; backs++; }
            HEAL(p);
        }
        float v = VALUE(p, 1);
        *(float *)&end->v = v;
        if (was && marked(p)) v += KNOWN;
        *(float *)&end->row = v;
    }
    for (i = 0; i < POSITIONS; i++) seat(all, end, i);
    /* no marks at all: every man who comes back may be a starter, he goes only if nobody else can */
    u32 keep = have & MARK ? 0 : BACK;
    for (m = all; m < end; m++) if (m->is & keep && !(m->is & SAFE)) m->is |= SAFE | KEPT;
    while (have & 1 && count_of(club) > ACTIVE) {
        m = spare(all, end);
        if (m) {
            if (!DEMOTE(club, m->p)) break;
            m->is |= GONE;
        } else {
            if (!keep) break;
            keep = 0;
            for (m = all; m < end; m++) if (m->is & KEPT) m->is &= ~SAFE;
        }
    }
    /* the man who went was the holder, the listed kicker or long snapper: the one who stayed takes over */
    for (n = count_of(club), i = 0; i < n; i++) {
        if (club[HOLDER] == 0xFF && list[i][0x35] == PUNTER) club[HOLDER] = (u8)i;
        if (club[KICKING] == 0xFF && list[i][0x35] == KICKERS) club[KICKING] = (u8)i;
        if (club[SNAPPER] == 0xFF && list[i][0x35] == CENTER && rank_of(list[i]) == 1) club[SNAPPER] = (u8)i;
    }
    if (!backs) return;
    RERANK(club);
    for (m = all; m < end; m++) {
        if ((m->is & (BACK | GONE)) != BACK) continue;
        for (n = count_of(club), i = 0; i < n; i++)
            if (list[i] != m->p && number_of(list[i]) == number_of(m->p)) JERSEY(list[i], club, 1);
    }
}

static void fresh(void) {
    const u8 *r = (const u8 *)G(ROSTER);
    u8 *men = (u8 *)W(r, 4), *end = men + 84 * W(r, 0), *p;
    u32 have = squads();
    for (p = men; p < end; p += 84) have |= marked(p);
    for (u32 c = 0; c < CLUBS; c++) club_fresh(CLUB_AT(c), have);
    for (p = men; p < end; p += 84)                               /* practice squads, free agents, no empty records */
        if ((int)W(p, 0x20) < 0 && W(p, 0x20) != 0xEEEEEEEEu) HEAL(p);
}

/* ---- the copy of the roster -------------------------------------------------------------------------------------- */

static u32 sum_of(void) {
    const u32 *p = (const u32 *)G(ARENA);
    u32 sum = 0;
    for (u32 i = 0; i < S->bytes / 4; i++) sum = (sum << 5 | sum >> 27) ^ p[i];
    return sum;
}

static __attribute__((noinline, regparm(2))) void copy(u32 *to, const u32 *from) {
    for (u32 i = 0; i < S->bytes / 4; i++) to[i] = from[i];
}

/* 0 = the heap has no room */
static u32 keep(void) {
    S->bytes = G(ARENA_BYTES) & ~3u;
    S->copy = ALLOCATE(MAIN_HEAP(), S->bytes);
    if (!S->copy) return 0;
    copy(S->copy, (const u32 *)G(ARENA));
    return 1;
}

static void put_back(void) {
    if (!S->copy) return;
    if (!G(SEASON) && G(ARENA_BYTES) - S->bytes < 4 && sum_of() == S->sum) copy((u32 *)G(ARENA), S->copy);
    FREE(S->copy);
    S->copy = 0;
}

static const char __attribute__((aligned(1))) no_room_text[] = "There isn't enough memory to do this now. Restart the game and try again.";

static __attribute__((noinline, regparm(1))) void no_room(u8 *manager) {
    u16 line[sizeof no_room_text];                                /* the notice wants the game's 16 bit letters */
    for (u32 i = 0; i < sizeof line / 2; i++) line[i] = (u8)no_room_text[i];
    NOTICE(manager, line);
}

/* ---- the page ------------------------------------------------------------------------------------------------ */

FC void nl_enter(u8 *manager) {
    (void)manager;
    CALL0(G(DEFAULTS_SLOT));
    S->off = S->started = 0;
    if (AUTO) {
        S->autosave_was = AUTO[0];
        AUTO[0] = 1;                                              /* the start itself clears its slot and its pending save */
    }
}

FC void nl_leave(u8 *manager) {
    (void)manager;
    CALL0(G(LEAVE_SLOT));
    if (AUTO && !S->started) AUTO[0] = S->autosave_was;           /* backed out: no new league, nothing chosen */
    S->off = 0;
    put_back();
}

FC void nl_start(u8 *manager) {
    u32 pages = W(manager, DEPTH_PAGES);
    put_back();
    if (!S->off) {
        keep();                                                   /* without room the league starts all the same */
        ((void (FC *)(u8 *))G(START_SLOT))(manager);
        S->sum = sum_of();
    }
    else if (ASK_START(manager)) {
        if (!keep()) { no_room(manager); return; }                /* before the first change */
        CALL0(0x0010EA10);
        fresh();
        CALL0(0x0013EE10);
        S->sum = sum_of();
        PUSH(manager, CUSTOMIZE_LEAGUE);
    }
    if (W(manager, DEPTH_PAGES) > pages) S->started = 1;
}

/* ---- the row (type 5: Off | On) ------------------------------------------------------------------------------ */

u32 nl_toggle(void) { S->off ^= 1; return 1; }
u32 nl_get(void) { return !S->off; }
u32 nl_text(void) { return G(0x004ED994 + 4 * !S->off); }         /* the game's own words Off and On */
