/* The Injured Reserve screen of MyNFL (job b81 ir-screen, beta 81). EXPERIMENTAL / UNWITNESSED.

   Freestanding i386 code for the late allocator owner nfl2k5_injured_reserve_screen, built by
   tools/nfl2k5_injured_reserve_screen_build.py into mod_editor/core/nfl2k5_injured_reserve_screen_code.py; no retail
   bytes live here. Game routines are called through their fixed retail addresses. Two link symbols: irs_state (the
   owner's 16 RW words) and irs_store (the store of the rules owner nfl2k5_injured_reserve, struct store below; keep it
   in step with tools/injured_reserve/runtime.c).

   The rules stay in the rules owner. This screen only shows its lists and does the user's two moves on them:
     * placing goes through the game's own entry 0x246FF0, which the rules owner has taken over;
     * bringing back repeats the rules owner's activate() on its store, step by step (that function has no entry of its
       own and the rules owner's allocation is full). tests/mod_editor/test_b81_injured_reserve_screen.py runs both and
       compares the league byte for byte.
   No save field is added or changed.

   MyNFL gets a visible injured reserve that can be opened and managed.

   irs_start: a new franchise starts with today's real injuries, stored as weeks from Week 1. The game takes a week off
   every injury at each weekly advance, in the preseason too, so with "Preseason Games" on the preseason weeks are added
   here, once, for the players the franchise start has just put on injured reserve, and never so many that the game would
   call the injury career-ending. */

#include "runtime.h"

/* ---- text ---------------------------------------------------------------------------------------------------------- */
/* the text colours, by number */
static const u32 colours[] = {0xFFC0C0C0u, 0xFFC0C000u, 0xFF60D060u, 0xFF909090u};

#include "text.h"

static i32 width(const u16 *text) {
    u32 ctx[32];
    TEXT_INIT(ctx);
    TEXT_FONT(ctx, FONT_GET(FONT));
    return TEXT_WIDTH(ctx, text);
}

SHARED void FC draw_text(const u16 *text, u32 row, i32 at, u32 style) {
    u32 ctx[32], side = style & 15;
    float x = (float)at;
    if (!*text)
        return;
    if (side != LEFT) {
        i32 w = width(text);
        x -= (float)(side == CENTRE ? w / 2 : w);
    }
    TEXT_INIT(ctx);
    TEXT_FONT(ctx, FONT_GET(FONT));
    TEXT_COLOR(ctx, colours[style >> 4]);
    TEXT_ALIGN(ctx, 1);
    TEXT_STYLE(ctx, 1);
    TEXT_POS(ctx, x, row == TABS_Y ? TABS_AT : row == LEGEND_Y ? LEGEND_AT : ROW_Y(row) + 3.0f, 21.0f);
    TEXT_DRAW(ctx, text);
}

SHARED void FC say(const char *line, i32 x, u32 y, u32 side, u32 colour) {
    u16 text[96];
    put(text, line);
    text_at(text, x, y, side, colour);
}

/* "T. PERSON"; the last name alone when both do not fit (a name is never cut) */
SHARED u16 *FC put_name(u16 *out, const u8 *p, i32 room) {
    const u16 *first = *(const u16 *const *)(p + 0x10), *last = *(const u16 *const *)(p + 0x14);
    u16 *start = out;
    if (first && *first) {
        out = put_text(out, first, 1);
        out = put(out, ". ");
    }
    out = put_text(out, last, 24);
    return room && width(start) > room ? put_text(start, last, 24) : out;
}

#include "facts.h"

static void settle(u32 n) {                                               /* keep the selection inside the list */
    if (ST_PICK >= n)
        ST_PICK = n ? n - 1 : 0;
    if (ST_TOP > ST_PICK)
        ST_TOP = ST_PICK;
    if (ST_TOP + LIST_ROWS <= ST_PICK)
        ST_TOP = ST_PICK - LIST_ROWS + 1;
    if (n <= LIST_ROWS)
        ST_TOP = 0;
    else if (ST_TOP > n - LIST_ROWS)
        ST_TOP = n - LIST_ROWS;
}

/* ---- drawing ------------------------------------------------------------------------------------------------------------ */
SHARED void FC draw_man(const u8 *p, u32 y, u32 colour) {
    u16 text[64];
    u32 pos = p[0x35];
    if (pos < 17) {
        put_text(text, (const u16 *)G(POS_NAMES + 4 * pos), 5);
        text_at(text, X_POS, y, LEFT, colour);
    }
    put_name(text, p, NAME_ROOM);
    text_at(text, X_NAME, y, LEFT, colour);
    put_uint(text, OVERALL((u8 *)p));
    text_at(text, X_OVR, y, RIGHT, colour);
    if (hurt(p)) {
        put_text(text, INJURY_NAME((u8 *)p), 24);        /* no stored injury: irs_undisclosed, see below */
    } else
        put(text, "HEALTHY");
    text_at(text, X_INJURY, y, LEFT, colour);
}

static void draw_player(u32 row, u32 c, const struct line *l) {
    u16 text[64];
    u8 *p = l->p;
    u32 weeks = weeks_out(p), games = 0, why = STILL_HURT, green;
    u16 back[16];
    if (l->e) {
        u32 missed = games_missed(c, l->e);
        games = missed < MIN_GAMES ? MIN_GAMES - missed : 0;
        why = why_not(c, l->e);
    } else if (CAREER(p)) {
        why = FOR_SEASON;
    }
    green = put_back(back, c, why, weeks, games);
    u32 colour = green ? GREEN : GREY;
    u32 y = TEXT_Y(row);
    draw_man(p, y, colour);
    if (weeks)
        put_uint(text, weeks);
    else
        put(text, "-");
    text_at(text, X_WEEKS, y, RIGHT, colour);
    if (l->e) {
        put(put_uint(text, MIN_GAMES - games), "/4");
        text_at(text, X_GAMES, y, CENTRE, colour);
    }
    text_at(back, X_BACK, y, RIGHT, colour);
}

/* the selected player's line: his name when it fits, then why he can or cannot return */
static void draw_detail(u32 c, const struct line *l) {
    u16 text[128], *out;
    u8 *p = l->p, *club = CLUB_AT(c);
    u32 weeks = weeks_out(p), own = mine(club);
    out = put(put_name(text, p, 0), ": ");
    u16 *more = 0;                                                        /* the second sentence: left out when it is too wide */
    if (CAREER(p)) {
        put(out, "CAREER-ENDING INJURY.");
    } else if (!l->e) {
        out = put(out, "OUT ");
        more = put_count(out, weeks, " MORE WEEK.", " MORE WEEKS.");
        if (own)
            put(more, " INJURED RESERVE: AT LEAST 4 GAMES.");
    } else {
        u32 missed = games_missed(c, l->e), why = why_not(c, l->e);
        if (why == FOR_SEASON) {
            put(out, "NO RETURNS LEFT, OUT FOR THE SEASON.");
        } else if (why == CAN_RETURN) {
            if (own && count_of(club) >= roster_limit())
                put(out, "CAN RETURN, BUT THE ROSTER IS FULL.");
            else
                put(out, "CAN RETURN NOW.");
        } else {
            if (games_hold(c, weeks, missed)) {
                out = put(out, "MUST MISS ");
                out = put_count(out, MIN_GAMES - missed, " MORE GAME.", " MORE GAMES.");
                more = out;
                out = put(out, " ");
            }
            if (weeks) {
                out = put(out, "INJURED ");
                put_count(out, weeks, " MORE WEEK.", " MORE WEEKS.");
            }
        }
    }
    if (more && width(text) > LINE_ROOM)
        *more = 0;
    text_at(text, X_POS, TEXT_Y(DETAIL_ROW), LEFT, YELLOW);
}

static void draw_tab(const char *name, u32 n, i32 x, u32 on) {
    u16 text[48], *out = put(text, name);
    out = put(out, " (");
    put(put_uint(out, n), ")");
    text_at(text, x, TABS_Y, CENTRE, on ? YELLOW : DIM);
}

static const struct { const char *text; short x; u8 side; } heading[] __attribute__((aligned(4))) = {
    {"POS", X_POS, LEFT}, {"NAME", X_NAME, LEFT}, {"OVR", X_OVR, RIGHT}, {"INJURY", X_INJURY, LEFT},
    {"WEEKS", X_WEEKS, RIGHT}, {"GAMES", X_GAMES, CENTRE}, {"BACK", X_BACK, RIGHT}};

/* the bars, the club's name and its roster count */
SHARED void FC irs_frame(u8 *club, u32 n) {
    u16 text[96], *out;
    settle(n);
    for (u32 r = 0; r < ROWS; r++) {
        u32 line = ST_TOP + r - FIRST_ROW;
        u32 picked = r >= FIRST_ROW && r < DETAIL_ROW && line < n && line == ST_PICK;
        RECT(picked ? PICK_BAR : r < FIRST_ROW || r == DETAIL_ROW ? HEAD_BAR : BAR, 0, BAR_X, ROW_Y(r), BAR_Z, BAR_W,
             BAR_H);
    }
    /* the club bar */
    out = put_text(text, *(const u16 *const *)(club + 0x138), 20);
    out = put(out, " ");
    put_text(out, *(const u16 *const *)(club + 0x104), 20);
    SUBBAR_DRAW(text, 1, 320.0f, 73.0f, 1.0f, 224.0f, 1, 0, FONT_GET(FONT), BLACK);
    /* the practice squad's question is always about the user's own 53, whichever club is looked at */
    u8 *men = club;
    u32 most = roster_limit();
    if (ST_PAGE == SQUAD_PAGE) {
        men = USER_CLUB();
        most = ACTIVE;                    /* the squad's code asks for a spot under 53 in the preseason too */
    }
    out = put(text, men == club ? "ROSTER " : "YOUR ROSTER ");
    out = put_uint(out, count_of(men));
    put_uint(put(out, " OF "), most);
    text_at(text, X_BACK, TEXT_Y(0), RIGHT, YELLOW);
}

void FC irs_draw(u32 manager) {
    (void)manager;
    struct line list[SLOTS];
    u16 text[96], *out;
    u32 c = ST_CLUB, page = ST_PAGE;
    u8 *club = c < CLUBS ? CLUB_AT(c) : 0;
    if (!club)
        return;
    u32 other = lines(!page, c, list), n = lines(page, c, list), own = mine(club);
    irs_frame(club, n);
    /* the summary */
    if (n > LIST_ROWS) {
        out = put_uint(text, ST_TOP + 1);
        out = put(out, "-");
        out = put_uint(out, ST_TOP + LIST_ROWS);
        out = put(out, " OF ");
    } else {
        out = text;
    }
    put_count(out, n, " PLAYER", " PLAYERS");
    text_at(text, X_POS, TEXT_Y(0), LEFT, YELLOW);
    out = put(text, "RETURNS USED ");
    out = put_uint(out, S->c[c].returns);
    put_uint(put(out, " OF "), most_returns());
    text_at(text, X_RETURNS, TEXT_Y(0), CENTRE, YELLOW);
    /* the headings */
    for (u32 i = 0; i < sizeof heading / sizeof *heading; i++)
        if (i != 5 || !page)                                              /* games missed: injured reserve only */
            say(heading[i].text, heading[i].x, TEXT_Y(1), heading[i].side, GREY);
    for (u32 i = 0; i < LIST_ROWS && ST_TOP + i < n; i++)
        draw_player(FIRST_ROW + i, c, &list[ST_TOP + i]);
    if (n)
        draw_detail(c, &list[ST_PICK]);
    else
        say(page ? "NOBODY ON THE ROSTER IS INJURED." : "NOBODY IS ON INJURED RESERVE.", X_POS, TEXT_Y(DETAIL_ROW),
            LEFT, YELLOW);
    draw_tab("INJURED RESERVE", page ? other : n, X_TAB_IR, !page);
    draw_tab("INJURED ON ROSTER", page ? n : other, X_TAB_HURT, page);
    /* the buttons, only those that do something here; A says what it does for the selected player */
    out = text;
    if (n && own)
        out = put(out, page ? "A: PLACE ON IR   "
                            : why_not(c, list[ST_PICK].e) == CAN_RETURN ? "A: BRING BACK   " : "A: WHY NOT YET   ");
    if (n)
        out = put(out, "X: CARD   ");
    put(out, "BLACK/WHITE: LIST   L/R: TEAM   B: BACK");
    text_at(text, 320.0f, LEGEND_Y, CENTRE, GREY);
}

/* ---- the user's two moves -------------------------------------------------------------------------------------------------- */
#define PS_RESTORE_SITE 0x00246FB6u
#define PS_RESTORE 0x002952B0u
static u32 ps_on(void) {
    const u8 *s = (const u8 *)PS_RESTORE_SITE;
    return s[0] == 0xE8 && PS_RESTORE_SITE + 5 + *(const u32 *)(s + 1) == PS_RESTORE;
}

static u32 append(u8 *club, u8 *p) {
    if (ps_on())
        return ((u32 (FC *)(u8 *, u8 *))0x003EE0D0)(club, p);
    ((void (FC *)(u8 *, u8 *))0x000C3EE0)(club, p);
    return 1;
}

static void mirror(u32 c) {
    u8 **slot = (u8 **)(LEGACY_TABLE + 20 * c);
    for (u32 i = 0; i < LEGACY; i++)
        slot[i] = i < S->c[c].n ? S->c[c].e[i].p : 0;
}

/* the rules owner's activate(), step by step: 1 = he is on the roster */
static u32 bring_back(u32 c, u32 i, u8 *club) {
    struct club *k = &S->c[c];
    u8 *p = k->e[i].p;
    if (count_of(club) >= roster_limit() || (!ps_on() && count_of(club) >= SLOTS))
        return 0;
    struct entry keep = k->e[i];
    for (u32 j = i; j + 1 < k->n; j++)
        k->e[j] = k->e[j + 1];
    k->n--;
    k->e[k->n].p = 0;
    mirror(c);
    if (!append(club, p)) {
        for (u32 j = k->n; j > i; j--)
            k->e[j] = k->e[j - 1];
        k->e[i] = keep;
        k->n++;
        mirror(c);
        return 0;
    }
    for (u32 j = 0; j < count_of(club) && j < SLOTS; j++) {               /* he wears his own number again */
        u8 *q = ((u8 **)club)[j];
        if (q && q != p && !((*(const u32 *)(q + 0x20) ^ *(const u32 *)(p + 0x20)) & 0x3F8))
            JERSEY(q, club, 1);
    }
    k->returns++;
    RECOUNT(club);
    S->back_user++;
    return 1;
}

SHARED void FC tell(u32 manager, const char *line) {
    u16 text[256];
    put(text, line);
    TELL(manager, text);
}

static void act_return(u32 manager, u32 c, u8 *club, struct entry *e) {
    u16 text[256], *out;
    u32 why = why_not(c, e), missed = games_missed(c, e), weeks = weeks_out(e->p), left = most_returns() - S->c[c].returns;
    if (why == FOR_SEASON) {
        tell(manager, CAREER(e->p) ? "This injury is career-ending. He cannot return."
                                   : "Your team has no returns from injured reserve left this season.");
        return;
    }
    if (why != CAN_RETURN) {
        out = put(text, "He cannot return yet.");
        if (weeks) {
            out = put(out, " He is still injured for ");
            out = put_count(out, weeks, " more week.", " more weeks.");
        }
        if (games_hold(c, weeks, missed)) {
            out = put(out, " He must miss at least 4 games: ");
            put_count(out, MIN_GAMES - missed, " more game to go.", " more games to go.");
        }
        TELL(manager, text);
        return;
    }
    if (count_of(club) >= roster_limit()) {
        tell(manager, "Your roster is full. Release a player first to make room.");
        return;
    }
    out = put(text, "Bring this player back from injured reserve? Uses 1 of ");
    put_count(out, left, " return left this season.", " returns left this season.");
    if (!ASK(manager, text))
        return;
    if (!bring_back(c, (u32)(e - S->c[c].e), club))
        tell(manager, "Your roster is full. Release a player first to make room.");
}

static void act_place(u32 manager, u32 c, u8 *club, u8 *p) {
    if (!IR_PLACE(0, club)) {                                             /* asks only: is there a slot for one more? */
        tell(manager, S->c[c].n >= CAP ? "Your injured reserve list is full."
                                       : "The league has no free injured reserve slot this week.");
        return;
    }
    u16 text[256];
    put(text, "Place this player on injured reserve? He must miss at least 4 games, and your team can bring back 8 "
              "players a season.");
    if (!ASK(manager, text))
        return;
    if (!IR_PLACE(p, club))
        return;
    if (S->c[c].n && S->c[c].e[S->c[c].n - 1].p == p)
        S->c[c].e[S->c[c].n - 1].how = HOW_USER;                          /* as the Injuries screen marks it */
}

/* ---- enter and input --------------------------------------------------------------------------------------------------------- */
void FC irs_enter(u32 manager) {
    (void)manager;
    u8 *user = USER_CLUB();
    ST_CARD = ST_PAGE = ST_CLUB = ST_PICK = ST_TOP = 0;
    for (u32 c = 0; c < CLUBS; c++)
        if (user && CLUB_AT(c) == user)
            ST_CLUB = c;
}

/* The end of the game's search for a man's club on the active rosters (0x241D61, nobody has him): the player card then dresses
 * him in the user's kit. A man of these pages wears the kit of the club his card was opened from. */
u8 *irs_card_club(void);
__asm__(".globl irs_card_club\nirs_card_club:\n pop %esi\n pop %ebp\n pop %edi\n pop %ebx\n xor %eax, %eax\n"
        " cmpl %eax, irs_state+16\n je 1f\n mov irs_state+4, %ecx\n mov $0xC4C50, %eax\n jmp *%eax\n1: ret\n");

/* EDX for the menus' skills (at 0xE6647, in place of "mov edx, 1", as the injury lowers them): 0, healthy, while a card of these
 * pages is up. irs_overall: the same for the card's big number (its call at 0x3206AE). So the card shows the overall of the list
 * it was opened from. irs_rating keeps EAX and ECX. */
u32 irs_rating(void);
__asm__(".globl irs_rating\nirs_rating:\n xor %edx, %edx\n cmpl %edx, irs_state+16\n sete %dl\n ret\n");

/* A hurt man without a stored injury (leagues begun on v0.9) reads "Undisclosed" on every page. The game's name function
 * 0xE66D0 (rewritten in place, nfl2k5_injured_reserve_screen.py) returns this word for him. irs_injury stands at 0xE66FA, where
 * the Injuries page would say "Being looked at by the training staff": a hurt man on injured reserve gets his injury's name
 * (0xE6713) instead; everybody else goes on as before. EAX: the man's word +0x20, ECX: the man. */
__asm__(".globl irs_undisclosed\nirs_undisclosed:\n .short 'U','n','d','i','s','c','l','o','s','e','d',0\n"
        ".globl irs_injury\nirs_injury:\n push %eax\n push %ecx\n xor %edx, %edx\n mov $0x247110, %eax\n call *%eax\n"
        " test %eax, %eax\n pop %ecx\n pop %eax\n je 1f\n test %eax, %eax\n jns 1f\n pop %edx\n push $0xE6713\n ret\n"
        "1: shr $22, %eax\n movzbl %al, %eax\n ret\n");

static u32 buttons(u32 manager, u32 port) {
    struct line list[SLOTS];
    u32 pressed = PAD_PRESSED(port, 0), repeat = PAD_REPEAT(port, 0), moved = 0;
    if ((pressed & 0x3000) && ST_PAGE != SQUAD_PAGE) {                                               /* Black, White: the other list */
        ST_PAGE = !ST_PAGE;
        moved = 1;
    }
    if (pressed & 0xC000) {                                               /* R next club, L the one before */
        ST_CLUB = (ST_CLUB + (pressed & 0x8000 ? 1 : CLUBS - 1)) % CLUBS;
        SET_COLOURS(CLUB_AT(ST_CLUB));                                    /* logo and background; event 2 sets them back */
        moved = 1;
    }
    if (moved)                                                            /* another list: from its top */
        ST_PICK = ST_TOP = 0;
    u32 c = ST_CLUB, n = lines(ST_PAGE, c, list);
    if ((repeat & 0x1000000) && ST_PICK) {
        ST_PICK--;
        moved = 1;
    }
    if ((repeat & 0x2000000) && ST_PICK + 1 < n) {
        ST_PICK++;
        moved = 1;
    }
    settle(n);
    if (pressed & 0x500)
        PAD_CONSUME(port, 0, pressed & 0x500);                            /* A and X mean nothing else here */
    if (!n)
        return moved;
    u8 *club = CLUB_AT(c);
    struct line *l = &list[ST_PICK];
    if (pressed & 0x400) {
        ST_CARD = 1;
        G(CARD_PLAYER) = (u32)l->p;
        G(CARD_BACK) = manager;
        G(CARD_BACK + 4) = (u32)COLOURS();
        CARD_PUSH(manager);
        SET_COLOURS(club);
        return 1;
    }
    if ((pressed & 0x100) && ST_PAGE == SQUAD_PAGE) {
        irs_squad_act(manager, club, l->p);
    } else if ((pressed & 0x100) && mine(club)) {
        if (l->e)
            act_return(manager, c, club, l->e);
        else
            act_place(manager, c, club, l->p);
    }
    return moved;
}

void FC irs_input(u32 manager) {
    u32 ctx = G(manager + 0x10C), sound = 0;
    ST_CARD = 0;                                 /* the page has the buttons again: the card is closed (the game sends no second enter) */
    if (G(LEAGUE_MODE) != 2 || ST_CLUB >= CLUBS)
        return;
    for (u32 port = 0; port < 8; port++) {
        u32 filter = ctx ? G(ctx + 0x590) : 0;
        if (filter && !((u32 (FC *)(u32, u32, u32))filter)(manager, 0, port))
            continue;
        if (PAD_ON(port, 0))
            sound |= buttons(manager, port);
    }
    if (sound)
        PLAY_SOUND(MENU_MOVE);
}

/* ---- the Coach's Desk (0x14301A, the last call of its entry that takes the manager) -------------------------------------------- */
/* One message for the players of the user's club who can return now and were not named before. Remembered in RAM only: a
   loaded save names them once more. */
void FC irs_desk(u32 manager) {
    DESK_ENTRY(manager);
    if (G(LEAGUE_MODE) != 2 || stage() < 8 || stage() > 9)
        return;
    u8 *user = USER_CLUB();
    u32 c = 0;
    while (c < CLUBS && CLUB_AT(c) != user)
        c++;
    if (!user || c == CLUBS)
        return;
    u32 now = c << 24 | G(LEAGUE_SEASONS) << 16 | stage() << 8 | G(LEAGUE_WEEK), fresh = 0;
    u32 known = ST_TIME >> 24 != c || ST_TIME > now ? 0 : SLOTS_TOLD;     /* another club, or an earlier save was loaded */
    ST_TIME = now;
    u16 text[256], *out = text;
    u32 told[SLOTS_TOLD];
    const u8 *one = 0;
    struct club *k = &S->c[c];
    u32 n = 0;
    for (u32 i = k->n; i-- && n < SLOTS_TOLD;) {                          /* all 20 places; 18 who are ready at once are remembered */
        u8 *p = k->e[i].p;
        if (!p || why_not(c, &k->e[i]) != CAN_RETURN)
            continue;
        u32 name = told[n++] = (u16)((u32)p >> 2), j = known;
        while (j && ST_TOLD[j - 1] != name)
            j--;
        if (!j) {
            fresh++;
            one = p;
        }
    }
    for (u32 i = SLOTS_TOLD; i--;)
        ST_TOLD[i] = i < n ? told[i] : 0;
    if (!fresh)
        return;
    if (fresh == 1)
        out = put(put_name(out, one, 0), " can");
    else
        out = put(put_uint(out, fresh), " players can");
    put(out, " return from injured reserve now. Go to Front Office, then Injured Reserve.");
    TELL(manager, text);
}

/* ---- the franchise start (0x13EEDF: "mov eax, [0xE60120]", right after the rules owner filled its lists) ---------------------- */
u32 irs_start(void) {
    u32 on = G(PRESEASON_ON), extra = on ? B(PRESEASON_WEEKS) : 0;
    for (u32 c = 0; extra && c < CLUBS; c++)
        for (u32 i = 0; i < S->c[c].n && i < CAP; i++) {
            u8 *p = S->c[c].e[i].p;
            if (!p || !hurt(p) || CAREER(p))
                continue;
            u32 *word = (u32 *)(p + 0x20), was = *word, weeks = weeks_out(p);
            for (u32 add = extra; add; add--) {
                if (weeks + add > 255)
                    continue;
                *word = (was & ~(0xFFu << 22)) | (weeks + add) << 22;
                if (!CAREER(p))
                    break;
                *word = was;
            }
        }
    return on;
}

#define CAP_OF     ((i32 (FC *)(u8 *, u32, u32))0x0013ECA0)
#define PAYROLL 0x124u
/* ---- money: the game counts in units of $4,000 and writes them times 4 (0x31E5B8) --------------------------------------------------------------------------------------------------- */
#include "minimum.h"

SHARED i32 FC room(u8 *club) { return CAP_OF(club, 1, 0) - *(i32 *)(club + PAYROLL); }

SHARED u16 *FC put_money(u16 *out, i32 units) {
    i32 thousands = units * 4;
    if (thousands < 0) {
        out = put(out, "-");
        thousands = -thousands;
    }
    u32 part = (u32)thousands / 10 % 100;
    out = put(put_uint(out, (u32)thousands / 1000), ".");
    if (part < 10)
        out = put(out, "0");
    return put(put_uint(out, part), "M");
}
