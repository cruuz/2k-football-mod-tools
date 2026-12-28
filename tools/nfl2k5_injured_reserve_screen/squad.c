/* b81: the Practice Squad screen of MyNFL (Coach's Desk > Front Office), in its own page at 0x154E000. EXPERIMENTAL.
 *
 * A page of its own for every club's practice squad: look through the clubs, pick a man and elevate him; with a full roster it
 * says that somebody has to be released first.
 *
 * It shares the list, the drawing and the buttons with the Injured Reserve screen (runtime.c). A player elevated from the own
 * squad moves with the squad owner's promotion; a player of another club leaves that club's squad and joins the user's 53. Both
 * sign for one year at the league minimum for their years, as the economy's own promotions do (kp_deal). Every condition is
 * asked before the first write, and a refused append puts the player back: never 54 men, never over the cap, no half move. */
#include "runtime.h"

#define PS_PROMOTE ((u32 (FC *)(u8 *, u8 *))0x003D1E20)
#define PS_APPEND  ((u32 (FC *)(u8 *, u8 *))0x000C3EE0)
#define RECORD 84u                /* a player's record */

#include "squad_list.h"

/* ---- the screen ------------------------------------------------------------------------------------------------------------- */
void FC irs_squad_enter(u32 manager) {
    irs_enter(manager);
    ST_PAGE = SQUAD_PAGE;
}

static const struct { const char *text; short x; u8 side; } columns[] = {
    {"POS", X_POS, LEFT}, {"NAME", X_NAME, LEFT}, {"OVR", X_OVR, RIGHT}, {"HEALTH", X_INJURY, LEFT},
    {"YEARS", X_GAMES, RIGHT}, {"SALARY", X_BACK, RIGHT}};

void FC irs_squad_draw(u32 manager) {
    (void)manager;
    struct line list[SQUAD_CAP + 1];
    u16 text[96], *out;
    u32 c = ST_CLUB, n;
    u8 *club = c < CLUBS ? CLUB_AT(c) : 0, *user = USER_CLUB();
    if (!club || !user)
        return;
    n = irs_squad(c, list);
    irs_frame(club, n);
    out = put_uint(put(text, "PRACTICE SQUAD "), n);
    put_uint(put(out, " OF "), limit(c));
    text_at(text, X_POS, TEXT_Y(0), LEFT, YELLOW);
    if (club == user) {
        put_money(put(text, "CAP ROOM "), room(club));
        text_at(text, X_RETURNS + 20, TEXT_Y(0), CENTRE, YELLOW);
    }
    for (u32 i = 0; i < sizeof columns / sizeof *columns; i++)
        say(columns[i].text, columns[i].x, TEXT_Y(1), columns[i].side, GREY);
    for (u32 i = 0; i < LIST_ROWS && ST_TOP + i < n; i++) {
        u8 *p = list[ST_TOP + i].p;
        u32 y = TEXT_Y(FIRST_ROW + i);
        draw_man(p, y, GREY);
        put_uint(text, p[0x25] & 31);
        text_at(text, X_GAMES, y, RIGHT, GREY);
        put_money(text, (i32)minimum(p));
        text_at(text, X_BACK, y, RIGHT, GREY);
    }
    if (!n)
        put(text, "NOBODY IS ON THE PRACTICE SQUAD.");
    else if (count_of(user) >= ACTIVE)
        put(text, "YOUR ROSTER IS FULL. RELEASE A PLAYER FIRST.");
    else
        out = put(text, club == user ? "ELEVATE HIM WITH A." : "SIGN HIM WITH A. YOUR CAP ROOM: ");
    if (n && club != user && count_of(user) < ACTIVE)
        put_money(out, room(user));
    text_at(text, X_POS, TEXT_Y(DETAIL_ROW), LEFT, YELLOW);
    if (n > LIST_ROWS) {
        out = put_uint(put(text, "PLAYERS "), ST_TOP + 1);
        out = put_uint(put(out, "-"), ST_TOP + LIST_ROWS);
        put_uint(put(out, " OF "), n);
        text_at(text, 320, TABS_Y, CENTRE, DIM);
    }
    out = text;
    if (n)
        out = put(put(out, club == user ? "A: ELEVATE" : "A: SIGN"), "   X: CARD   ");
    put(out, "L/R: TEAM   B: BACK");
    text_at(text, 320, LEGEND_Y, CENTRE, GREY);
}

static void copy(void *to, const void *from, u32 words) {
    __asm__ volatile("rep movsl" : "+D"(to), "+S"(from), "+c"(words) : : "memory");
}

/* the squads' checksum, after every change of one */
static void seal(void) {
    u8 *b = block();
    if (b)
        *(u32 *)(b + 20) = squad_crc(b);
}

/* ---- the move ------------------------------------------------------------------------------------------------------------------ */
/* off the other club's squad and onto the user's roster; a refusal puts everything back */
static u32 sign(u32 c, u8 *club, u8 *user, u8 *p) {
    u8 *b = block();
    u32 a = count_of(club), n = size(club), i = 0;
    if (!sound(b))
        return 0;
    while (i < n && slot(c, a + i) != p)
        i++;
    if (i == n)
        return 0;
    for (u32 j = i; j + 1 < n; j++)
        put_slot(b, c, a + j, slot(c, a + j + 1));
    put_slot(b, c, a + n - 1, 0);
    club[SQUAD_COUNT]--;
    seal();
    if (PS_APPEND(user, p))
        return 1;
    for (u32 j = n - 1; j > i; j--)
        put_slot(b, c, a + j, slot(c, a + j - 1));
    put_slot(b, c, a + i, p);
    club[SQUAD_COUNT]++;
    seal();
    return 0;
}

void FC irs_squad_act(u32 manager, u8 *club, u8 *p) {
    u8 *user = USER_CLUB();
    u32 cost = minimum(p), own = club == user, keep[RECORD / 4];
    u16 text[256], *out;
    if (!user)
        return;
    if (count_of(user) >= ACTIVE) {
        tell(manager, "Your roster is full. Release a player first to make room.");
        return;
    }
    if (room(user) < (i32)cost) {
        tell(manager, "Your team has no cap room for his salary.");
        return;
    }
    if (own) {
        out = put(text, "Elevate this player to your main roster?");
    } else {
        out = put(text, "Sign this player from the ");
        for (const u16 *t = *(const u16 *const *)(club + 0x104); t && *t && out < text + 60; t++)
            *out++ = *t;
        out = put(out, " practice squad?");
    }
    out = put(out, " One year at ");
    put(put_money(out, (i32)cost), ", the league minimum.");
    if (!ASK(manager, text))
        return;
    copy(keep, p, RECORD / 4);
    JERSEY(p, user, 1);                                                   /* a number nobody on the roster wears */
    if (!(own ? PS_PROMOTE(user, p) : sign(ST_CLUB, club, user, p))) {
        copy(p, keep, RECORD / 4);
        tell(manager, "He cannot be moved now.");
        return;
    }
    *(u16 *)(p + 10) = (u16)(cost / 10);                                  /* kp_deal: one year at his minimum */
    *(u32 *)(p + 0x24) = (*(u32 *)(p + 0x24) & 0xF000FFF0u) | 0x01020001u;
    RECOUNT(user);
    RECOUNT(club);
}

/* the card's big number: see irs_rating in runtime.c, whose page is full */
u32 irs_overall(void);
__asm__(".globl irs_overall\nirs_overall:\n call irs_rating\n mov $0x246D90, %eax\n jmp *%eax\n");

#include "trade.c"
