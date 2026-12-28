/* Shared, word for word, with the wide pages of tools/roster_table/reserve_facts.c, which show the same men and numbers. Who can return and when, and the two lists. */
/* ---- facts ----------------------------------------------------------------------------------------------------------- */
static u32 hurt(const u8 *p) { return *(const u32 *)(p + 0x20) >> 31; }
static u32 weeks_out(const u8 *p) { return hurt(p) ? (*(const u32 *)(p + 0x20) >> 22) & 0xFF : 0; }
static u32 roster_limit(void) { return stage() >= 8 ? ACTIVE : SLOTS; }
static u32 most_returns(void) { return stage() == 9 ? RETURNS + POST_RETURNS : RETURNS; }
static u32 mine(const u8 *club) { return club && club == USER_CLUB(); }

static i32 played(u32 c) {                                                /* as the rules owner counts them */
    i32 n = 0;
    if (stage() < 8)
        return 0;
    for (u32 i = 0; i < GRID_ROWS * GRID_COLS; i++) {
        const u8 *cell = (const u8 *)GRID + 8 * i;
        if (cell[0] == PLAYED && (cell[1] == c || cell[2] == c))
            n++;
    }
    return n;
}

static u32 games_missed(u32 c, const struct entry *e) {
    i32 g = played(c) - e->base;
    return g < 0 ? 0 : (u32)g;
}

enum { CAN_RETURN, TOO_SOON, STILL_HURT, FOR_SEASON };

static u32 why_not(u32 c, const struct entry *e) {
    if ((e->flags & F_SEASON) || S->c[c].returns >= most_returns())
        return FOR_SEASON;
    if (CAREER(e->p))
        return FOR_SEASON;
    if (games_missed(c, e) < MIN_GAMES)
        return TOO_SOON;
    return hurt(e->p) ? STILL_HURT : CAN_RETURN;
}

/* The week (from 0) in which a man can play again: healthy after `weeks` more advances, and after `games` more games of
   his club. In the preseason the season's schedule does not exist yet: Week 1 is `ahead` weeks away and every week
   counts as a game. */
static u32 week_back(u32 c, u32 weeks, u32 games) {
    u32 now = G(LEAGUE_WEEK), at;
    if (stage() < 8) {
        u32 total = B(PRESEASON_WEEKS), ahead = total > now ? total - now : 0;
        at = weeks > ahead ? weeks - ahead : 0;
        return at > games ? at : games;
    }
    at = now;
    for (u32 row = now; games && row < GRID_ROWS; row++) {
        const u8 *cell = (const u8 *)GRID + 8 * GRID_COLS * row;
        at = row + 1;
        for (u32 i = 0; i < GRID_COLS; i++, cell += 8)
            if (cell[0] != PLAYED && cell[1] != cell[2] && (cell[1] == c || cell[2] == c)) {
                games--;
                break;
            }
    }
    if (games)
        return 255;
    return at > now + weeks ? at : now + weeks;
}

/* The minimum of 4 games, not the injury, decides when he can be back: only then is it worth a word. */
static u32 games_hold(u32 c, u32 weeks, u32 missed) {
    return missed < MIN_GAMES && week_back(c, 0, MIN_GAMES - missed) > week_back(c, weeks, 0);
}

/* NOW, WK 9 or OUT; in the postseason, whose later rounds have no week number, IN 2 WK */
static u32 put_back(u16 *out, u32 c, u32 why, u32 weeks, u32 games) {
    if (why == CAN_RETURN) {
        put(out, "NOW");
        return 1;
    }
    if (why != FOR_SEASON && stage() == 9 && !games && weeks && weeks < 4) {
        out = put(out, "IN ");
        out = put_uint(out, weeks);
        put(out, " WK");
        return 0;
    }
    u32 week = why == FOR_SEASON || stage() == 9 ? 255 : week_back(c, weeks, games);
    if (week >= B(SEASON_WEEKS)) {
        put(out, "OUT");
        return 0;
    }
    out = put(out, "WK ");
    put_uint(out, week + 1);
    return 0;
}

/* ---- the two lists ---------------------------------------------------------------------------------------------------- */
static u32 lines(u32 page, u32 c, struct line *out) {
    u32 n = 0;
    u8 *club = CLUB_AT(c);
    if (!club || c >= CLUBS)
        return 0;
    if (page == SQUAD_PAGE)
        return irs_squad(c, out);
    if (!page) {
        struct club *k = &S->c[c];
        for (u32 i = 0; i < k->n && i < CAP; i++)
            if (k->e[i].p) {
                out[n].p = k->e[i].p;
                out[n++].e = &k->e[i];
            }
        return n;
    }
    for (u32 i = 0; i < count_of(club) && i < SLOTS; i++) {
        u8 *p = ((u8 **)club)[i];
        if (p && hurt(p)) {
            out[n].p = p;
            out[n++].e = 0;
        }
    }
    return n;
}
