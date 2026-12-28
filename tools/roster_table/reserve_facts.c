// What the pages INJURED RESERVE and PRACTICE SQUAD know about their men. The rules, lists and numbers are those of the
// module that owns these pages (tools/nfl2k5_injured_reserve_screen), the same text compiled a second time; its own words are read
// where the build has put them. Nothing here writes, and every button stays with that module.
#define put wide_put
#define put_text wide_put_text
#define put_uint wide_put_uint
#define put_count wide_put_count
#define minimum wide_minimum
#define irs_squad wide_squad
extern const unsigned reserve_state, reserve_store;
#define IRS_STATE reserve_state
#define IRS_STORE reserve_store
#include "../nfl2k5_injured_reserve_screen/runtime.h"
#include "../nfl2k5_injured_reserve_screen/text.h"
#include "../nfl2k5_injured_reserve_screen/facts.h"
#include "../nfl2k5_injured_reserve_screen/minimum.h"
#include "../nfl2k5_injured_reserve_screen/squad_list.h"
#include "reserve.h"
extern u32 can_play_hurt(u32 player);                                   // menu_look/shown.c, as MyNFL's desk asks it
// Hurt, but he plays on Sunday: OUT is not true of him. Who is on injured reserve is out whatever his injury says.
static u32 plays_hurt(const struct line *l) { return !l->e && !CAREER(l->p) && can_play_hurt((u32)l->p); }

// 0 injured reserve, 1 injured on the roster, 2 practice squad
u32 reserve_men(u32 page, u32 *men) {
    struct line list[SLOTS];
    u32 n = lines(page, ST_CLUB, list);
    for (u32 i = 0; i < n; i++)
        men[i] = (u32)list[i].p;
    return n;
}

void reserve_now(ReserveNow *now) {
    u32 user = (u32)USER_CLUB();
    now->page = ST_PAGE;
    now->club = ST_CLUB < CLUBS ? (u32)CLUB_AT(ST_CLUB) : 0;
    now->user = user;
    now->pick = ST_PICK;
    now->top = ST_TOP;
    if (!now->club)
        return;
    // the practice squad's question is always about the person's own 53, whichever club is looked at
    now->men = count_of((u8 *)(now->page == SQUAD_PAGE ? user : now->club));
    now->most = now->page == SQUAD_PAGE ? ACTIVE : roster_limit();
    now->returns = now->page == SQUAD_PAGE ? 0 : S->c[ST_CLUB].returns;
    now->returns_most = most_returns();
    now->squad_most = now->page == SQUAD_PAGE ? limit(ST_CLUB) : 0;
}

void reserve_row(u32 page, u32 i, ReserveRow *row) {
    struct line list[SLOTS], *l = &list[i];
    u32 c = ST_CLUB, why = STILL_HURT, games = 0;
    lines(page, c, list);
    u8 *p = l->p;
    row->weeks = weeks_out(p);
    row->missed = -1;
    row->can = 0;
    row->plays = plays_hurt(l);
    row->salary = minimum(p);
    if (page == SQUAD_PAGE)
        return;
    if (l->e) {
        u32 missed = games_missed(c, l->e);
        games = missed < MIN_GAMES ? MIN_GAMES - missed : 0;
        why = why_not(c, l->e);
        row->missed = (i32)(MIN_GAMES - games);
    } else if (CAREER(p))
        why = FOR_SEASON;
    else if (row->plays)
        why = CAN_RETURN;                                                 // NOW, not the week in which he is healed
    row->can = put_back(row->back, c, why, row->weeks, games);
}

// The old page's line about the chosen man, with both sentences: here is room for them.
void reserve_line(u32 page, u32 i, u16 *text) {
    struct line list[SLOTS], *l = &list[i];
    u32 c = ST_CLUB, own = mine(CLUB_AT(c));
    lines(page, c, list);
    u8 *p = l->p;
    u32 weeks = weeks_out(p);
    if (page == SQUAD_PAGE) {
        put(text, count_of(USER_CLUB()) >= ACTIVE ? "YOUR ROSTER IS FULL. RELEASE A PLAYER FIRST." : "");
    } else if (CAREER(p)) {
        put(text, "CAREER-ENDING INJURY.");
    } else if (!l->e) {
        text = put_count(put(text, plays_hurt(l) ? "CAN PLAY HURT, " : "OUT "), weeks, " MORE WEEK.", " MORE WEEKS.");
        if (own)
            put(text, " INJURED RESERVE: AT LEAST 4 GAMES.");
    } else {
        u32 missed = games_missed(c, l->e), why = why_not(c, l->e);
        if (why == FOR_SEASON) {
            put(text, "NO RETURNS LEFT, OUT FOR THE SEASON.");
        } else if (why == CAN_RETURN) {
            put(text, own && count_of(CLUB_AT(c)) >= roster_limit() ? "CAN RETURN, BUT THE ROSTER IS FULL." : "CAN RETURN NOW.");
        } else {
            if (games_hold(c, weeks, missed)) {
                text = put_count(put(text, "MUST MISS "), MIN_GAMES - missed, " MORE GAME.", " MORE GAMES.");
                if (weeks)
                    text = put(text, " ");
            }
            if (weeks)
                put_count(put(text, "INJURED "), weeks, " MORE WEEK.", " MORE WEEKS.");
        }
    }
}
