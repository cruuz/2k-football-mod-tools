/* Season award vote and a 24-man All-Pro team (job b81-awards). EXPERIMENTAL /
   UNWITNESSED.

   Freestanding i386 code for the fixed-page owner nfl2k5_awards, built by tools/nfl2k5_awards_build.py into
   mod_editor/core/nfl2k5_awards_code.py; no retail bytes live here and the owner keeps no writable memory. Game routines
   are called through their fixed retail addresses; the only relocations are this blob's own labels. The plain-Python
   twin of every rule is mod_editor/core/nfl2k5_awards.py (choose_awards, all_pro).

   THE VOTE (site 0x116E5A, after the retail award pass and the champions owner's vote, before the honors owner records
   the slots). Replaces the five player awards and the best-at-position slots:
     MVP   quarterbacks: offence points x team factor x fatigue. Backs, receivers and tight ends only with a historic season
           (2,000 rushing yards, 2,400 scrimmage yards, 26 touchdowns or 1,950 receiving yards); defenders only past a
           record (24 sacks or 14 interceptions), worth 280 offence points x the larger fraction of the record. Team factor
           40% at .500 or worse to 100% at .750, +10 for one of the league's two best records. Fatigue: -15% for last
           season's MVP and -8% for each other MVP in the four seasons before (cap -30%), from the man's own MVP honors
           (history field 96). The backs' and defenders' exception never beats a quarterback with an MVP-calibre season
           (36,000 offence points) on a club at .500 or better.
     OPOY / OROY  offence points against each position's award season (tables), x 80-100% for the club's record.
     DPOY / DROY  10 a sack, 2 a QB hit (field 107), 20 an interception, 6 a forced fumble, 0.3 a tackle, scored relative to
           that season's position-group peer mean (defenders on clubs 0..31 with >= 12 games and > 0 points, shrunk with
           weight 4 toward peer_prior[5]) times a position weight (revision 6: invariant to gradual stat drift across
           franchise seasons). The MVP is barred from OPOY and DPOY.
     ALL-PRO  QB 1, HB 1, FB 1, WR 3, TE 1, T 2, G 2, C 1, DE 2, DT 2, LB 2, CB 2, S 2, K 1, P 1 (24). Defensive All-Pro
           categories compare raw defense_points directly. The first of each retail category goes into the ten
           best-at-position slots (+0x5830..; the return-man slot is cleared) so the honors owner records them; the other
           fifteen get history field 104 here (Franchise only, regular class).

   THE DEFENSIVE CREDIT (job b81-defcredit; site 0x1356F4, the simulator's commit FUN_001356D0 calling the game merge
   0x135310, reached only from the scheduled quick sim 0x10B9E0 and Game Cast 0xEC65A; played games commit elsewhere).
   A simulated game's per-player defensive lines are counted from its play log (0xE53800: [+4] records, 20-byte records
   at +0x74; byte 0 & 15 the type; +5 the tackler, +6 the assisting tackler or the sack's second man, +0xD the
   interceptor on an interception (type 4) and the sacker on a sack (type 6); a player byte i >= 2 names live row
   (i - 2) / 2 of side i & 1, 0xB30C4C / 0xB321A0, 84 bytes each). The stat walkers 0x1EBB20 (interceptions),
   0x1EBCA0 (sacks) and 0x1EBDB0 (tackles) read exactly these bytes when the merge, the box score and the season line
   are built, so a credit rewritten here before the commit is the same in all three. The retail lotteries that chose
   these men (coverage 0x1035E0, pass rush 0x103760, tackler 0x1036A0) favour linebackers; the play itself (who covered,
   who rushed, the result) is left alone. Before the commit every interception, sack (and its second man) and tackle (and
   assist) by a defender is drawn again among the defending club's men in its fourteen defensive lineup slots (15-28)
   who are credited with this game, by the real share of each role (nflverse 2021-2025 under the release roster's
   positions, five roles by the lineup slot: corner, safety, linebacker, end, tackle) and within a role by the game's own
   derived ratings (0x246A80 categories 9 coverage, 4 pass rush, 11 tackling) raised to a power per role and stat plus a
   strictly within-role top-man bonus (revision 6b: CB 20% INT, S 20% INT, LB 20% tackles; LB tackle power lowered 8 -> 2
   so widening generated LB rating spreads do not produce 200+ tackle outliers, and within-role INT bonuses keep CB/S
   interception shares invariant across franchise years). With the cornerback tackle owner installed (it adds a
   season-only corner bonus at 0x1334C3) corners take a smaller share of the drawn tackles so the season total stays
   real. Every count, yard and flag in a record stays; only who is named changes. The draw uses its own generator seeded
   from the game, never the game's 0x48B90 stream, so every later game is the same. */

typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef unsigned char u8;

#define FC __attribute__((fastcall))
#define G(a) (*(volatile u32 *)(a))
#define GB(a) (*(volatile u8 *)(a))

/* game routines */
#define STAT       ((i32 (FC *)(u32, u32))0x0014EE40)        /* current season value of a history field */
#define HIST_AGO   ((i32 (FC *)(u32, u32, u32))0x0014EF20)   /* value N seasons ago */
#define HIST_SET   ((void (FC *)(u32, u32, u32))0x0014F430)
#define CLASS_SET  ((void (FC *)(u32))0x0014EDB0)
#define TEAM_FIRST ((u32 (FC *)(u32))0x000C3E70)
#define TEAM_NEXT  ((u32 (FC *)(u32, u32))0x000C3E80)
#define TEAM_COUNT ((u32 (*)(void))0x000C6430)
#define TEAM_AT    ((u32 (FC *)(u32))0x000C4C50)
#define CLUB_INDEX ((u32 (FC *)(u32))0x000C4CA0)
#define IR_COUNT   ((u32 (FC *)(u32))0x00246E50)
#define IR_GET     ((u32 (FC *)(u32, u32))0x00246EC0)
#define WINS       ((u32 (FC *)(u32))0x000C7720)
#define LOSSES     ((u32 (FC *)(u32))0x000C7750)
#define TIES       ((u32 (FC *)(u32))0x000C7780)
#define OVERALL    ((float (FC *)(u32, u32))0x00246D80)       /* the position overall, 0..1 */

#define AWARDS 0x00E5A2F0u          /* season object; slots {player*, team*} */
#define CLASS 0x00BD7F98u
#define LEAGUE_MODE 0x00E576A0u

enum { P_QB, P_K, P_P, P_WR, P_CB, P_FS, P_SS, P_HB, P_FB, P_TE, P_OLB, P_ILB, P_C, P_G, P_T, P_DT, P_DE };

typedef struct {
    i32 pass_yds, pass_td, pass_int, rush_yds, rush_td, rec, rec_yds, rec_td, tackles, sacks2, def_int, ff, qbh,
        punts, punt_yds, sacks_allowed, games, fgm, fga;
} Line;

static void read_line(u32 p, Line *s) {
    static const u8 fields[] = {8, 9, 10, 2, 3, 12, 13, 14, 18, 19, 20, 21, 107, 32, 33, 110, 0};
    i32 *out = &s->pass_yds;
    for (u32 i = 0; i < sizeof(fields); i++)
        out[i] = STAT(p, fields[i]);
    i32 m = 0, a = 0;
    for (u32 f = 61; f <= 68; f += 2) {
        m += STAT(p, f);
        a += STAT(p, f + 1);
    }
    s->fgm = m;
    s->fga = a;
}

static u32 pos0(i32 v) {
    return v > 0 ? (u32)v : 0;
}

static u32 offense_points(const Line *s) {
    i32 v = s->pass_yds * 4 + s->pass_td * 400 - s->pass_int * 200 + s->rush_yds * 10 + s->rush_td * 600 +
            s->rec_yds * 10 + s->rec * 50 + s->rec_td * 600;
    return pos0(v);
}

static u32 defense_points(const Line *s) {
    return pos0(s->sacks2 * 50 + s->qbh * 20 + s->def_int * 200 + s->ff * 60 + s->tackles * 3);
}

static u32 is_offense(u32 pos) {
    return (0x0389u >> pos) & 1u;                             /* QB, WR, HB, FB, TE */
}

static u32 is_defense(u32 pos) {
    return (0x18C70u >> pos) & 1u;                            /* CB, FS, SS, OLB, ILB, DT, DE */
}

static u32 win_pct1000(u32 team) {
    u32 w = WINS(team), l = LOSSES(team), t = TIES(team), g = w + l + t;
    return g ? (2 * w + t) * 500 / g : 0;
}

/* tables by position code (QB K P WR CB FS SS HB FB TE OLB ILB C G T DT DE) */
static const u16 opoy_ref[17] = {460, 0, 0, 315, 0, 0, 0, 355, 0, 310, 0, 0, 0, 0, 0, 0, 0};   /* points */
static const u16 oroy_ref[17] = {250, 0, 0, 300, 0, 0, 0, 355, 0, 300, 0, 0, 0, 0, 0, 0, 0};
/* DPOY / DROY within-season peer-ratio weights (revision 8: DE 172, DT 140, LB 80, CB 96, S 96; rebalances rev 7's
   DE-heavy 84.8% DPOY rate to DE ~53%, DT ~18%, DB ~28% with zero stat-credit change): score = defense_points *
   role_weight * 10 / peer_ref[g], where peer_ref[g] is the shrunk season mean of defense_points among defenders on
   clubs 0..31 with games >= 12 and defense_points > 0 (prior weight 4 toward peer_prior[5], order DE DT LB CB S).
   All-Pro defense compares raw defense_points directly without multiplying by role_weight. */
static const u8 role_weight[17] = {0, 0, 0, 0, 96, 96, 96, 0, 0, 0, 80, 80, 0, 0, 0, 140, 172};
static const u16 peer_prior[5] = {1842, 1096, 599, 565, 660}; /* DE, DT, LB, CB, S */
#define PEER_PRIOR_WEIGHT 4u
#define PEER_MIN_GAMES 12

/* All-Pro: category of each position and how many men it names */
enum { A_QB, A_HB, A_FB, A_WR, A_TE, A_T, A_G, A_C, A_DE, A_DT, A_LB, A_CB, A_S, A_K, A_P, A_N };
static const u8 ap_cat[17] = {A_QB, A_K, A_P, A_WR, A_CB, A_S, A_S, A_HB, A_FB, A_TE, A_LB, A_LB, A_C, A_G, A_T, A_DT, A_DE};
static const u8 ap_size[A_N] = {1, 1, 1, 3, 1, 2, 2, 1, 2, 2, 2, 2, 2, 1, 1};
/* the retail best-at-position slots (+0x5830 + 8 * i): QB, RB/FB, WR, TE, OL, DL, LB, DB, K -> our category */
static const u8 slot_cat[9] = {A_QB, A_HB, A_WR, A_TE, A_T, A_DE, A_LB, A_CB, A_K};

typedef struct { u32 score, player, team; } Pick;
typedef struct {
    Pick aw[5];               /* 0 mvp, 1 opoy, 2 dpoy, 3 oroy, 4 droy */
    Pick ap[A_N][3];
    u32 second, qb_guard;
    Pick mvp_qb, mvp_other;
    u32 dsum[5], dcnt[5];
} Vote;

/* An MVP-calibre quarterback season (offence points, hundredths): no non-quarterback has won the MVP in a season with one
   since 1999 (the best quarterbacks of the non-QB MVP seasons 2000, 2005, 2006 and 2012 scored 26,784 to 35,010; real QB
   MVPs 25,218 to 42,198, median 35,614; nflverse). With such a quarterback on a club at .500 or better, the backs' and the
   defenders' exception cannot take the award. */
#define MVP_CALIBRE 36000u

static void consider(Pick *pick, u32 score, u32 player, u32 team) {
    if (score > pick->score) {
        pick->score = score;
        pick->player = player;
        pick->team = team;
    }
}

static void ap_insert(Pick *row, u32 n, u32 score, u32 player, u32 team) {
    for (u32 i = 0; i < n; i++) {
        if (row[i].player == player)
            return;
        if (score > row[i].score) {
            for (u32 j = n - 1; j > i; j--)
                row[j] = row[j - 1];
            row[i].score = score;
            row[i].player = player;
            row[i].team = team;
            return;
        }
    }
}

static u32 historic_offense(const Line *s) {
    return s->rush_yds >= 2000 || s->rush_yds + s->rec_yds >= 2400 || s->rush_td + s->rec_td >= 26 || s->rec_yds >= 1950;
}

static u32 mvp_base(u32 pos, const Line *s) {
    if (pos == P_QB)
        return offense_points(s);
    if (is_offense(pos))
        return historic_offense(s) ? offense_points(s) : 0;
    if (s->sacks2 < 48 && s->def_int < 14)
        return 0;
    u32 a = pos0(s->sacks2) * 1000 / 46, b = pos0(s->def_int) * 1000 / 14;
    return 28000 * (a > b ? a : b) / 1000;
}

static u32 fatigue(u32 p) {
    u32 cut = HIST_AGO(p, 96, 1) > 0 ? 15 : 0;
    for (u32 n = 2; n <= 5; n++)
        if (HIST_AGO(p, 96, n) > 0)
            cut += 8;
    return 100 - (cut > 30 ? 30 : cut);
}

static u32 offense_award(const Line *s, u32 ref, u32 pct) {
    u32 tf = pct >= 750 ? 100 : pct <= 500 ? 80 : 80 + (pct - 500) * 20 / 250;
    return ref ? offense_points(s) * 10 / ref * tf / 100 : 0;
}

/* OROY (revision 9): a rookie quarterback who threw more interceptions than touchdown passes is no candidate. A 1-16
   rookie quarterback with 2,691 yards, 16 touchdowns and 19 interceptions won the vote over a 1,164-yard, 7-touchdown
   rookie back (the offence points already subtract 200 an interception, but 16 touchdowns still cleared the 250-point
   quarterback reference). Every OROY quarterback since 1999 threw at least as many touchdown passes as interceptions
   (Manning 1998, 26/28, is the last exception). */
static u32 oroy_award(const Line *s, u32 pos, u32 pct) {
    if (pos == P_QB && s->pass_int > s->pass_td)
        return 0;
    return offense_award(s, oroy_ref[pos], pct);
}

/* the All-Pro score of a man at his category */
static u32 all_pro_score(u32 p, u32 pos, const Line *s, u32 pct) {
    u32 c = ap_cat[pos];
    if (c == A_QB)
        return offense_points(s);
    if (opoy_ref[pos])
        return offense_award(s, opoy_ref[pos], pct);
    if (c == A_FB)
        return offense_points(s) + 1;
    if (c >= A_T && c <= A_C)
        return s->games < 12 ? 0 : pos0((i32)(OVERALL(p, 1) * 1000.0f) - 10 * s->sacks_allowed);
    if (c == A_K)
        return s->fga >= 10 ? pos0(s->fgm) * 1000 / (u32)s->fga * (u32)s->fgm : 0;
    if (c == A_P)
        return s->punts >= 40 ? pos0(s->punt_yds) * 100 / (u32)s->punts : 0;
    return defense_points(s);
}

static void set_slot(u32 off, const Pick *p) {
    G(AWARDS + off) = p->player;
    G(AWARDS + off + 4) = p->team;
}

/* Visit every man of every club (active list, then injured reserve) for pass 0 or 1. */
static void walk(Vote *v, u32 pass, u32 mvp) {
    u32 teams = TEAM_COUNT();
    for (u32 i = 0; i < teams; i++) {
        u32 team = TEAM_AT(i);
        if (!team)
            continue;
        u32 pct = win_pct1000(team);
        u32 ir_count = i < 32 && CLUB_INDEX(team) < 32 ? IR_COUNT(team) : 0;
        for (u32 active = TEAM_FIRST(team), j = 0; active || j < ir_count;
             active ? (active = TEAM_NEXT(team, active)) : j++) {
            u32 p = active ? active : IR_GET(team, j);
            if (!p)
                continue;
            u32 pos = GB(p + 0x35);
            if (pos > P_DE)
                continue;
            if (pass == 0 && ((0x7006u >> pos) & 1u))         /* skip K, P, C, G, T in pass 0 */
                continue;
            Line s;
            read_line(p, &s);
            if (pass == 0) {
                if (i < 32 && is_defense(pos)) {
                    u32 dp = defense_points(&s);
                    if (dp && s.games >= PEER_MIN_GAMES) {
                        u32 g = ap_cat[pos] - A_DE;
                        v->dsum[g] += dp;
                        v->dcnt[g]++;
                    }
                }
                u32 base = mvp_base(pos, &s);
                if (!base)
                    continue;
                u32 tf = pct <= 500 ? 40 : pct >= 750 ? 100 : 40 + (pct - 500) * 60 / 250;
                if (pct >= v->second)
                    tf += 10;
                u32 score = base * tf * fatigue(p) / 10000;
                if (pos == P_QB) {
                    consider(&v->mvp_qb, score, p, team);
                    if (base >= MVP_CALIBRE && pct >= 500)
                        v->qb_guard = 1;
                } else
                    consider(&v->mvp_other, score, p, team);
                continue;
            }
            if (i < 32)
                ap_insert(v->ap[ap_cat[pos]], ap_size[ap_cat[pos]], all_pro_score(p, pos, &s, pct), p, team);
            u32 def = is_defense(pos);
            if (def || is_offense(pos)) {
                u32 rookie = ((G(p + 0x24) >> 8) & 31) == 1;
                u32 sc = def ? defense_points(&s) * role_weight[pos] * 10u / v->dsum[ap_cat[pos] - A_DE]
                             : offense_award(&s, opoy_ref[pos], pct);
                if (p != mvp)
                    consider(&v->aw[1 + def], sc, p, team);
                if (rookie)
                    consider(&v->aw[3 + def], def ? sc : oroy_award(&s, pos, pct), p, team);
            }
        }
    }
}

void awards_vote(void) {
    Vote v;
    u32 *z = (u32 *)&v;
    for (u32 i = 0; i < sizeof(v) / 4; i++)
        z[i] = 0;
    u32 saved = G(CLASS), teams = TEAM_COUNT(), best = 0, second = 0;
    CLASS_SET(0);
    for (u32 i = 0; i < teams && i < 32; i++) {               /* the second-best record: the two #1 seeds' stand-in */
        u32 team = TEAM_AT(i);
        if (!team)
            continue;
        u32 pct = win_pct1000(team);
        if (pct > best) {
            second = best;
            best = pct;
        } else if (pct > second)
            second = pct;
    }
    v.second = second ? second : 1;
    walk(&v, 0, 0);
    for (u32 g = 0; g < 5; g++) {
        u32 r = (PEER_PRIOR_WEIGHT * peer_prior[g] + v.dsum[g]) / (PEER_PRIOR_WEIGHT + v.dcnt[g]);
        v.dsum[g] = r ? r : 1;
    }
    /* the exception wins only on a higher score and only without an MVP-calibre quarterback on a .500 club */
    v.aw[0] = v.mvp_other.player && v.mvp_other.score > v.mvp_qb.score && !v.qb_guard ? v.mvp_other
            : v.mvp_qb.player ? v.mvp_qb : v.mvp_other;
    walk(&v, 1, v.aw[0].player);
    CLASS_SET(saved);
    for (u32 i = 0; i < 5; i++)
        if (v.aw[i].player)
            set_slot(0x5800 + (i ? 8 * i + 8 : 0), &v.aw[i]);
    for (u32 i = 0; i < 9; i++)
        set_slot(0x5830 + 8 * i, &v.ap[slot_cat[i]][0]);
    G(AWARDS + 0x5878) = 0;                                   /* the return man is not on this team */
    G(AWARDS + 0x587C) = 0;
    if (G(LEAGUE_MODE) != 2)
        return;
    CLASS_SET(0);
    for (u32 c = 0; c < A_N; c++)
        for (u32 k = 0; k < ap_size[c]; k++)
            if (v.ap[c][k].player && !(k == 0 && ((0x2D3Bu >> c) & 1u)))
                HIST_SET(v.ap[c][k].player, 104, 1);
    CLASS_SET(saved);
}

/* ---- the defensive credit (b81-defcredit) -------------------------------------------------------------------- */
#define GAME_MODE 0x00E5FF80u
#define WEEK 0x00E576B4u
#define SEASONS 0x00E576B8u
#define CELL 0x00E576BCu
#define PLAY_LOG 0x00E53800u
#define LOG_RING 0x300u
#define LIVE0 0x00B30C4Cu           /* side 0 live rows (play-log bytes 2, 4, 6, ...) */
#define LIVE1 0x00B321A0u           /* side 1 live rows (3, 5, 7, ...) */
#define LIVE_ROWS 65u
#define SIDE_OBJ0 0x00A9719Cu       /* the simulator's two side objects; lineup of 33 live rows at +8 */
#define SIDE_OBJ1 0x00A971A0u
#define CB_SITE 0x001334C3u         /* the cornerback tackle owner's hook: retail 8B 45 30 */
#define GAME_STAT  ((float (FC *)(u32, u32, u32))0x000CB240)  /* ecx live row, edx game stat, [esp] bank (0 = this game) */
#define CATEGORY   ((float (FC *)(u32, u32, u32))0x00246A80)  /* derived rating: ecx live row, edx 1, [esp] category */
#define GAMES_PLAYED 99u

enum { R_CB, R_S, R_LB, R_DE, R_DT, R_N };
enum { K_INT, K_SACK, K_TKL, K_N };
#define MAXD 14

typedef struct { u8 idx, role; float w[K_N]; } Man;
typedef struct { u32 n; Man m[MAXD]; } Pool;

/* real role shares in thousandths (corner, safety, linebacker, end, tackle; nflverse 2021-2025 under the release
   roster's positions; tackles = solo + assists): interceptions, sacks, tackles, tackles beside the corner owner's bonus.
   Revision 6 sets the interception row directly to the release-roster reference (402/382/157/39/20) because the
   interception top-man bonus is now strictly within-role (so CB and S shares never shift across franchise years). */
static const u16 share[4][R_N] = {
    {402, 382, 157, 39, 20},
    {30, 41, 140, 521, 268},
    {210, 225, 286, 136, 143},
    {115, 260, 328, 139, 158},
};
static const u8 category[K_N] = {9, 4, 11};
/* within a role, weight = rating^power[role][stat] (interceptions, sacks, tackles), then mixed with top_bonus[role][stat]
   (hundredths of that role's share given to the club's highest-rated man in that role). Revision 6 lowers LB tackle power
   from 8 to 2 so widening generated LB rating spreads do not produce 200+ tackle outliers. Revision 6b retunes the
   within-role bonuses: LB tackle 18 -> 20 (the 2026 top-LB club share landed 0.382, under the 0.39 floor; 20 lands ~0.42
   with the tackle leader mean ~146, far below the rev 5 207.8), and CB/S INT 25 -> 20. The INT bonus is the only defensive
   back stat revision 6 changed (the tackle role share and CB/S power are identical to rev 5); interceptions feed the
   weekly good-week rule (CB/S tackles + INT) and the top back is a seat starter, so a 25% bonus bent the DB seat-starter
   progression drift (2027 +0.911 vs the 0.5 limit). 20% keeps the top CB/S INT share in the 0.55-0.66 band with a gentler
   concentration. */
static const u8 power[R_N][K_N] = {
    {2, 2, 2},      /* corner */
    {2, 2, 2},      /* safety */
    {2, 8, 2},      /* linebacker */
    {2, 1, 1},      /* end */
    {2, 2, 1},      /* tackle */
};
static const u8 top_bonus[R_N][K_N] = {
    {20, 0, 0},     /* corner: 20% of CB INT share to top coverage CB */
    {20, 0, 0},     /* safety: 20% of S INT share to top coverage S */
    {0, 0, 20},     /* linebacker: 20% of LB tackle share to top tackling LB */
    {0, 0, 0},      /* end */
    {0, 0, 0},      /* tackle */
};
/* lineup slots 15..28: DE DE DT DT LB LB LB LB FS CB CB CB SS FS (the simulator's seat; retail tables 0x4F6AA4..) */
static const u8 slot_role[14] = {R_DE, R_DE, R_DT, R_DT, R_LB, R_LB, R_LB, R_LB, R_S, R_CB, R_CB, R_CB, R_S, R_S};

static u32 credit_rng(u32 *x) {
    u32 v = *x;
    v ^= v << 13;
    v ^= v >> 17;
    v ^= v << 5;
    return *x = v;
}

/* the defending club's men: its fourteen defensive lineup slots, each credited with this game (game stat 99, the
   merge's own games-played read); weight = role share / (shares of the roles present) x within-role weight (rating^power
   normalized within the role, mixed with top_bonus[role][stat] for that role's top-rated man). */
static void build_pool(u32 side, Pool *pool, u32 cb_bonus) {
    u32 lo = side ? LIVE1 : LIVE0, obj = 0;
    pool->n = 0;
    for (u32 k = 0; k < 2 && !obj; k++) {
        u32 o = G(k ? SIDE_OBJ1 : SIDE_OBJ0), p = o ? G(o + 8 + 4 * 19) : 0;
        if (p && p - lo < LIVE_ROWS * 84)                 /* unsigned range test: no signed pointer compare */
            obj = o;
    }
    if (!obj)
        return;
    float sum[K_N][R_N] = {{0}}, best[K_N][R_N] = {{0}};
    u8 top[K_N][R_N] = {{0}};
    u32 present = 0;
    for (u32 s = 15; s <= 28; s++) {
        u32 p = G(obj + 8 + 4 * s), off = p - lo;
        if (!p || off >= LIVE_ROWS * 84 || GAME_STAT(p, GAMES_PLAYED, 0) < 0.5f)
            continue;
        Man *m = &pool->m[pool->n];
        u32 r = slot_role[s - 15];
        m->idx = (u8)(2 + 2 * (off / 84) + side);
        m->role = (u8)r;
        present |= 1u << r;
        for (u32 k = 0; k < K_N; k++) {
            float g = CATEGORY(p, 1, category[k]), x = g > 0.05f ? g : 0.05f, y = 1.0f;
            for (u32 e = 0; e < power[r][k]; e++)
                y *= x;
            m->w[k] = y;
            sum[k][r] += y;
            if (y > best[k][r]) {
                best[k][r] = y;
                top[k][r] = (u8)pool->n;
            }
        }
        pool->n++;
    }
    for (u32 k = 0; k < K_N; k++) {
        const u16 *sh = share[k == K_TKL && cb_bonus ? 3 : k];
        float shares = 0.0f;
        for (u32 r = 0; r < R_N; r++)
            if (present & (1u << r))
                shares += (float)sh[r];
        for (u32 i = 0; i < pool->n; i++) {
            Man *m = &pool->m[i];
            u32 r = m->role;
            float w = m->w[k] / sum[k][r];
            u32 tb = top_bonus[r][k];
            if (tb) {
                float b = (float)tb * 0.01f;
                w = w * (1.0f - b) + (i == top[k][r] ? b : 0.0f);
            }
            m->w[k] = (float)sh[r] / shares * w;
        }
    }
}

/* one draw among the pool, leaving out the man named `not` (0 = nobody): returns his play-log byte (0 = no one left) */
static u8 draw(const Pool *pool, u32 k, u8 not, u32 *seed) {
    float total = 0.0f;
    for (u32 i = 0; i < pool->n; i++)
        if (pool->m[i].idx != not)
            total += pool->m[i].w[k];
    float r = (float)(credit_rng(seed) >> 8) * (1.0f / 16777216.0f) * total;
    u8 pick = 0;
    for (u32 i = 0; i < pool->n; i++) {
        if (pool->m[i].idx == not || pool->m[i].w[k] <= 0.0f)
            continue;
        pick = pool->m[i].idx;
        r -= pool->m[i].w[k];
        if (r < 0.0f)
            break;
    }
    return pick;
}

/* draw the man named at *b again if he is a defender of `side`; returns the name now there. A simulated game marks a
   man's four defensive stat kinds present (1.0 at +0x1C, +0x24, +0x2C, +0x34 of his live stats object; the merge and
   the box score walk the play log only for men so marked) when he is first named; a man named here is marked the same
   way, or his new credit would not be counted. */
static u8 again(volatile u8 *b, const Pool *pool, u32 side, u32 k, u8 not, u32 *seed) {
    if (b[0] >= 2 && (b[0] & 1) == side) {
        u8 to = draw(pool, k, not, seed);
        if (to) {
            u32 h = G((side ? LIVE1 : LIVE0) + 84 * ((to - 2) >> 1) + 0x30), st = h ? G(h) : 0;
            if (st)
                G(st + 0x1C) = G(st + 0x24) = G(st + 0x2C) = G(st + 0x34) = 0x3F800000u;
            b[0] = to;
        }
    }
    return b[0];
}

void FC awards_credit(void) {
    u32 n = G(PLAY_LOG + 4);
    if (G(GAME_MODE) != 4 || !n || n > LOG_RING)
        return;
    u32 cb_bonus = GB(CB_SITE) != 0x8B;
    Pool pool[2];
    build_pool(0, &pool[0], cb_bonus);
    build_pool(1, &pool[1], cb_bonus);
    u32 seed = 0x2545F491u ^ (G(WEEK) * 0x9E3779B1u) ^ (G(CELL) * 0x85EBCA77u) ^ (G(SEASONS) << 16) ^ (n * 0xC2B2AE35u)
               ^ G(PLAY_LOG + 0x74);
    seed ^= seed >> 16;                                   /* murmur3's finaliser: nearby games get unrelated streams */
    seed *= 0x85EBCA6Bu;
    seed ^= seed >> 13;
    seed *= 0xC2B2AE35u;
    seed ^= seed >> 16;
    seed |= 1;
    for (u32 i = 0; i < n; i++) {
        volatile u8 *r = (volatile u8 *)(PLAY_LOG + 0x74 + 20 * i);
        u32 type = r[0] & 15, side;
        if (type == 4) {                                  /* interception: the interceptor */
            side = r[13] & 1;
            again(&r[13], &pool[side], side, K_INT, 0, &seed);
        } else if (type == 6) {                           /* sack: the sacker (also the tackler) and the second man */
            side = r[13] & 1;
            u8 old = r[13], to = again(&r[13], &pool[side], side, K_SACK, 0, &seed);
            if (r[5] == old)
                r[5] = to;
            again(&r[6], &pool[side], side, K_SACK, to, &seed);
        } else if ((type == 1 || type == 2) && r[13] >= 2) {   /* run or catch: the tackler and the assist */
            side = (r[13] & 1) ^ 1;
            u8 solo = again(&r[5], &pool[side], side, K_TKL, 0, &seed);
            again(&r[6], &pool[side], side, K_TKL, solo, &seed);
        }
    }
}
