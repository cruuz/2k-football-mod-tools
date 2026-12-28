/* Pass rush stats (job b779 st1): pressures, QB hits, pressures / QB hits / sacks allowed. EXPERIMENTAL.

   Freestanding i386 code for the late allocator owner nfl2k5_pass_rush_stats. Built by
   tools/nfl2k5_pass_rush_stats_build.py into mod_editor/core/nfl2k5_pass_rush_stats_code.py. Every game routine is
   called through its fixed retail address; the only relocations are this blob's own labels and prs_state.

   Played games (the hooks in stubs.S):
     shed   0x23477A  the engaged-block tick 0x233040 returned 2 (a pass rusher beat his blocker): remember, per
                      rusher, the blocker he beat on this play (the play is the play-log count [0xE53804]).
     throw  0x2DB2CA  the release 0x2DAF10 is about to run for the passer (ESI): every defender within the hurry
                      radius gets a pressure, within the hit radius also a QB hit; the blocker each one beat on
                      this play gets a pressure allowed (and a QB hit allowed).
     sack   0xCE32A / 0xCE2A4  the play logger writes a sack entry: the sacker gets a pressure and a QB hit, the
                      blocker he beat gets a pressure, a QB hit and a sack allowed.
     reset  0xA78EF / 0x10B427  the play log is cleared for a new played or simulated game: counters cleared.
   Commit (played and simulated games): 0x134E1F, after FUN_00134DD0 merged one club's game into the career
   stream, adds this game's counts to the current season of every player who played. A game without any played
   event (a simulated or Game Cast game) draws the counts instead, from NFL per-game rates driven by the players'
   Pass Rush / Pass Blocking ratings and the game's own sacks.

   History words (player+0x2C stream): fields 106 pressures, 107 QB hits, 108 pressures allowed,
   109 QB hits allowed, 110 sacks allowed, value in the current season slot, the native class (regular/postseason).
   Values are written with read + set (0x14EE40 / 0x14F430), never through 0x14F450 (its sum/max rule table
   0xAA26C0 is unrelated data past field 86). */

typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef unsigned char u8;

#define FC __attribute__((fastcall))
#define G(a) (*(volatile u32 *)(a))
#define GB(a) (*(volatile u8 *)(a))
#define GF(a) (*(volatile float *)(a))

#define FIELD0 106
#define NSTAT 5
#define NCODE 136
enum { S_PRS, S_QBH, S_PA, S_HA, S_SA };

/* game routines */
#define LIVE_CODE  ((u32 (FC *)(u32))0x000BBAA0)          /* live 0x54 record -> play-log player code (al) */
#define LIVE_FIRST0 ((u32 (*)(void))0x00061B60)            /* side 0 live records (0xB30C4C) */
#define LIVE_FIRST1 ((u32 (*)(void))0x00061B70)            /* side 1 live records (0xB321A0) */
#define LIVE_NEXT  ((u32 (FC *)(u32))0x00061B90)
#define STAGE      ((u32 (*)(void))0x000C4BB0)
#define CLASS_SET  ((void (FC *)(u32))0x0014EDB0)
#define HIST_GET   ((i32 (FC *)(u32, u32))0x0014EE40)      /* current season slot value */
#define HIST_FIND  ((const volatile u32 *(FC *)(u32, u32, u32))0x0014EE20) /* first live word of (field, slot) */
#define HIST_SET   ((void (FC *)(u32, u32, u32))0x0014F430)
#define HIST_AGO   ((i32 (FC *)(u32, u32, u32))0x0014EF20) /* value N seasons ago */
#define CLASS 0x00BD7F98u                                   /* history class: 0 regular season, 1 postseason */

#define PLAY_COUNT 0x00E53804u
#define OFFENSE 0x00E60280u
#define DEFENSE 0x00E60284u
#define CARD_PLAYER 0x00C90248u
#define CARD_BANKS 0x00C90254u
#define WEEK 0x00E576B4u
#define CELL 0x00E576BCu
#define SEASONS 0x00E576B8u

/* tunables, patched by the Python owner (labels) */
extern volatile float prs_hurry_mm2, prs_hit_mm2;

typedef struct {
    u32 live;          /* a played-game event happened since the last play-log reset */
    u32 throws, sacks, sheds, credits;   /* diagnostics (played events seen) */
    u32 last_defenders;                  /* defenders scanned at the last throw */
    u32 last_min_mm;                     /* nearest defender at the last throw, game units (cm: 91.44 a yard) */
    u32 commits;                         /* players committed (diagnostic) */
    u32 rng;                             /* draw state while committing a simulated game */
    u8 cnt[NCODE][NSTAT];
    u8 beaten[NCODE];
    u16 tag[NCODE];
    u16 text[8];                         /* b780 b5-sim: the Player Card cell text (one cell, drawn before the next) */
    u32 view_key;                        /* qualifying linemen: view, completed games and club lists of the cached count */
    u32 view_games;                      /* the busiest lineman's games there */
    u32 ol_desc;                         /* League Leaders OL shortlist direction: 0 lowest 40, 1 highest 40 */
} State;

extern volatile State prs_state;

/* b81 integration (stream-career + stream-history merged past the 4,096-byte page): a diagnostics counter is bumped
   with one read-modify-write "inc dword [abs]" (6 bytes) instead of the volatile load / inc / store (11 bytes). */
#define INC(x) __asm__ volatile("incl %0" : "+m"(x))

static __attribute__((noinline)) void FC bump(u32 code, u32 stat) {
    if (code < NCODE && prs_state.cnt[code][stat] < 255)
        prs_state.cnt[code][stat]++;
}

static u32 FC actor_code(u32 actor) {
    if (!actor)
        return 0;
    u32 rec = G(actor + 0x3C);
    if (!rec)
        return 0;
    u32 code = LIVE_CODE(rec) & 0xFF;
    return code < NCODE ? code : 0;
}

/* the blocker this rusher beat on the current play, or 0 */
static __attribute__((noinline)) u32 FC beaten_by(u32 rusher) {
    if (!rusher || rusher >= NCODE)
        return 0;
    u32 b = prs_state.beaten[rusher];
    if (!b || prs_state.tag[rusher] != (u16)G(PLAY_COUNT))
        return 0;
    return b;
}

/* 0x23477A: the block between ebx and esi was shed (0x233040 returned 2). The blocker is the one on offense. */
void FC prs_on_shed(u32 a, u32 b) {
    u32 offense = G(OFFENSE);
    u32 blocker = a, rusher = b;
    if (b && G(b + 0x38) == offense) {
        blocker = b;
        rusher = a;
    }
    if (!blocker || !rusher || G(blocker + 0x38) != offense)
        return;
    u32 rc = actor_code(rusher), bc = actor_code(blocker);
    if (!rc || !bc)
        return;
    prs_state.beaten[rc] = (u8)bc;
    prs_state.tag[rc] = (u16)G(PLAY_COUNT);
    INC(prs_state.sheds);
    prs_state.live = 1;
}

/* 0x2DB2CA: the passer (actor) releases the ball. */
void FC prs_on_throw(u32 passer) {
    prs_state.live = 1;
    INC(prs_state.throws);
    if (!passer)
        return;
    u32 t = G(passer + 0x18);
    u32 team = G(DEFENSE);
    if (!t || !team || G(passer + 0x38) == team)
        return;
    float qx = GF(t + 0x30), qz = GF(t + 0x38);
    /* the defense team object's on-field list: first actor at +4, next at +0x34 (team +0 is the OTHER team's
       object; xemu RAM, b779 st1 run prsA2) */
    u32 d = G(team + 4);
    u32 seen = 0;
    float best = 1.0e12f;
    for (u32 n = 0; d && n < 16; n++, d = G(d + 0x34)) {
        if (G(d + 0x48))
            continue;
        u32 dt = G(d + 0x18);
        if (!dt)
            continue;
        seen++;
        float dx = GF(dt + 0x30) - qx, dz = GF(dt + 0x38) - qz;
        float r2 = dx * dx + dz * dz;
        if (r2 < best)
            best = r2;
        if (r2 > prs_hurry_mm2)
            continue;
        u32 rc = actor_code(d);
        if (!rc)
            continue;
        u32 hit = r2 <= prs_hit_mm2;
        u32 bc = beaten_by(rc);
        bump(rc, S_PRS);
        if (hit)
            bump(rc, S_QBH);
        if (bc) {
            bump(bc, S_PA);
            if (hit)
                bump(bc, S_HA);
        }
        INC(prs_state.credits);
    }
    prs_state.last_defenders = seen;
    /* integer square root of the nearest squared distance, for the diagnostics */
    u32 v = best > 4.0e9f ? 0xFFFFFFFFu : (u32)best, root = 0, bit = 1u << 30;
    while (bit) {             /* while bit > v this step leaves root 0 (no pre-scan needed) */
        if (v >= root + bit) {
            v -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
        bit >>= 2;
    }
    prs_state.last_min_mm = root;
}

/* 0xCE32A / 0xCE2A4: a sack entry; rec = the sacker's live record. */
void FC prs_on_sack(u32 rec) {
    prs_state.live = 1;
    INC(prs_state.sacks);
    if (!rec)
        return;
    u32 rc = LIVE_CODE(rec) & 0xFF;
    if (!rc || rc >= NCODE)
        return;
    u32 bc = beaten_by(rc);
    bump(rc, S_PRS);
    bump(rc, S_QBH);
    if (bc) {
        bump(bc, S_PA);
        bump(bc, S_HA);
        bump(bc, S_SA);
    }
}

/* 0xA78EF / 0x10B427: a new game (played or simulated) clears the play log. */
void prs_on_reset(void) {
    volatile u8 *p = (volatile u8 *)&prs_state;
    for (u32 i = 0; i < sizeof(State); i++)
        p[i] = 0;
}

/* ---- simulated games: per-game draws ---------------------------------------------------------------- */

static u32 next(void) {
    u32 x = prs_state.rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    prs_state.rng = x;
    return x;
}
static __attribute__((noinline)) u32 FC chance(const volatile float *pp) {   /* true with probability *pp (0..1) */
    float p = *pp;
    if (p <= 0.0f)
        return 0;
    if (p >= 1.0f)
        return 1;
    return (next() >> 8) < (u32)(p * 16777216.0f);
}
static __attribute__((noinline)) u32 FC binomial(u32 n, float mean) {
    volatile float p = mean / (float)n;
    u32 k = 0;
    for (u32 i = 0; i < n; i++)
        k += chance(&p);
    return k;
}

/* Expected pressures a game for a defender, as a curve of Pass Rush: base + scale * x^1.5 with x = (rating - 50) / 45
   clamped to 0..1; backups (depth rank 2 and deeper) play part of the snaps. b779 st1 tuned the shape on PFR advanced
   defense 2021-2025 per game (starters with 8+ starts: DE 1.54, OLB 1.42, DT 0.79, LB 0.56, S 0.18, CB 0.06). b780 b5-sim
   moved the level to PFF's pressure counts (the numbers players quote: 2023 Hutchinson 101 with Parsons and Bosa over
   100, 2024 Garrett and Hendrickson 83, Greenard 80, Verse 77, tenth about 63) through prs_rush_share, and raised the
   interior line (PFF's best interior rushers reach 60-70 a season) from 0.15 + 1.80 to 0.20 + 2.40. Index by position
   code 0..16. */
static const u8 rush_base_100[17] = {0, 0, 0, 0, 2, 5, 6, 0, 0, 0, 25, 10, 0, 0, 0, 20, 25};
static const u8 rush_scale_20[17] = {0, 0, 0, 0, 3, 7, 9, 0, 0, 0, 56, 22, 0, 0, 0, 48, 56};
extern volatile float prs_rush_share, prs_hit_share, prs_ol_per_game, prs_ol_hit_share, prs_ol_sack_share;

static float rush_curve(u32 rating) {
    float x = ((float)rating - 50.0f) / 45.0f;
    if (x < 0.0f)
        x = 0.0f;
    if (x > 1.0f)
        x = 1.0f;
    /* x^1.5 without libm: x * sqrt(x), Newton steps */
    float s = x > 0.0f ? (x + 1.0f) * 0.5f : 0.0f;
    for (u32 i = 0; i < 6 && s > 0.0f; i++)
        s = 0.5f * (s + x / s);
    return x * s;
}

static u32 depth_rank(u32 player) {
    return (G(player + 0x28) >> 10) & 7;
}

/* the stats object of a live record ([[live+0x30]], the one FUN_001334B0 merges), or 0 */
static __attribute__((noinline)) u32 FC stats_of(u32 live) {
    u32 p = live ? G(live + 0x30) : 0;
    return p ? G(p) : 0;
}
static u32 played(u32 live) {
    u32 s = stats_of(live);
    return s && G(s);
}
/* this game's sacks for a defender (half sacks, selector 47) and times sacked for a passer (selector 48) */
static u32 game_half_sacks(u32 live) {
    u32 s = stats_of(live);
    if (!s || GF(s + 0x24) == 0.0f || !G(s + 0x28))
        return 0;
    return GB(G(s + 0x28) + 4);
}
static u32 game_sacked(u32 live) {
    u32 s = stats_of(live);
    if (!s || GF(s + 4) == 0.0f || !G(s + 8))
        return 0;
    return GB(G(s + 8) + 0x23);
}

static void FC add(u32 player, u32 stat, u32 value) {
    if (!value)
        return;
    i32 cur = HIST_GET(player, FIELD0 + stat);
    i32 v = cur + (i32)value;
    if (v > 32767)
        v = 32767;
    HIST_SET(player, FIELD0 + stat, (u32)v);
}

#define MAXOL 16

/* 0x134E1F: FUN_00134DD0 merged club (club records, persistent) / team (in-game, +0x11C players) / side. */
void FC prs_on_commit(u32 team, u32 club, u32 side) {
    u32 n = GB(team + 0x11C);
    u32 first = side ? LIVE_FIRST1() : LIVE_FIRST0();
    u32 stage = STAGE();
    if (stage == 9 || stage == 7)
        CLASS_SET(1);
    u32 seed = 0x9E3779B9u ^ (G(WEEK) * 0x85EBCA6Bu) ^ (G(CELL) * 0xC2B2AE35u) ^ (G(SEASONS) << 20) ^ (side * 0x27D4EB2Fu)
          ^ club;
    prs_state.rng = seed ? seed : 1;
    u32 live = prs_state.live;
    u32 team_sacked = 0;
    u32 ol_player[MAXOL], ol_weight[MAXOL];
    u32 ol_n = 0, ol_total = 0, ol_pbk = 0, ol_starters = 0;
    u32 rec = first;
    for (u32 i = 0; i < n && rec; i++, rec = LIVE_NEXT(rec)) {
        u32 player = G(club + 4 * i);
        if (!player)
            continue;
        if (live) {
            u32 code = LIVE_CODE(rec) & 0xFF;
            if (code && code < NCODE) {
                for (u32 s = 0; s < NSTAT; s++) {
                    add(player, s, prs_state.cnt[code][s]);
                    prs_state.cnt[code][s] = 0;
                }
                INC(prs_state.commits);
            }
            continue;
        }
        if (!played(rec))
            continue;
        u32 pos = GB(player + 0x35);
        if (pos > 16)
            continue;
        team_sacked += game_sacked(rec);
        if (pos >= 12 && pos <= 14) {           /* C, G, T: share the line's charge below */
            if (ol_n < MAXOL) {
                u32 pbk = GB(player + 0x46);
                u32 w = pbk >= 125 ? 1 : 125 - pbk;
                w = w * (pos == 14 ? 27u : pos == 13 ? 19u : 16u) / 20;   /* tackles face the edges (PFF: T > G > C) */
                u32 starter = depth_rank(player) < (pos == 12 ? 1u : 2u);
                if (!starter)
                    w = w / 5 + 1;
                else {
                    ol_pbk += pbk;
                    ol_starters++;
                }
                ol_player[ol_n] = player;
                ol_weight[ol_n] = w;
                ol_total += w;
                ol_n++;
            }
            continue;
        }
        if (!rush_scale_20[pos])
            continue;
        float e = (float)rush_base_100[pos] * 0.01f + (float)rush_scale_20[pos] * 0.05f * rush_curve(GB(player + 0x48));
        if (depth_rank(player) >= 2)
            e *= 0.45f;
        u32 sacks = (game_half_sacks(rec) + 1) / 2;   /* whole sacks credited by the engine this game */
        u32 extra = binomial(12, e * prs_rush_share);
        u32 hits = 0;
        for (u32 k = 0; k < extra; k++)
            hits += chance(&prs_hit_share);
        add(player, S_PRS, sacks + extra);
        add(player, S_QBH, sacks + hits);
        INC(prs_state.commits);
    }
    if (!live && ol_n && ol_total) {
        /* the line's charged pressures this game, scaled by the starters' average Pass Blocking */
        float f = 1.0f;
        if (ol_starters) {
            f = 1.0f + (73.0f - (float)(ol_pbk / ol_starters)) / 35.0f;
            if (f < 0.65f)
                f = 0.65f;
            if (f > 1.45f)
                f = 1.45f;
        }
        u8 ol_cnt[MAXOL][3];
        for (u32 i = 0; i < ol_n * 3; i++)
            ((u8 *)ol_cnt)[i] = 0;
        u32 charged = binomial(24, prs_ol_per_game * f);
        u32 sacks_charged = 0;
        for (u32 k = 0; k < team_sacked && k < 16; k++)
            sacks_charged += chance(&prs_ol_sack_share);
        for (u32 k = 0; k < charged + sacks_charged; k++) {
            u32 r = next() % ol_total, i = 0;
            while (i + 1 < ol_n && r >= ol_weight[i]) {
                r -= ol_weight[i];
                i++;
            }
            ol_cnt[i][0]++;
            if (k >= charged) {
                ol_cnt[i][1]++;
                ol_cnt[i][2]++;
            } else if (chance(&prs_ol_hit_share)) {
                ol_cnt[i][1]++;
            }
        }
        for (u32 i = 0; i < ol_n; i++)
            for (u32 s = 0; s < 3; s++)
                add(ol_player[i], S_PA + s, ol_cnt[i][s]);
    }
    CLASS_SET(0);
    if (side)
        prs_on_reset();
}

/* ---- read a field for a native stat bank: 8/9 career, 10/11 the current season, 12..26 that many seasons ago (the
   native bank numbering of 0xCB240; live-game banks 0..7 read 0, the counters are committed after the game) -------- */
static __attribute__((noinline)) i32 FC bank_int(u32 player, u32 field, u32 bank) {
    i32 v = 0;
    if (!player)
        return 0;
    if (bank == 8 || bank == 9) {
        /* career: every live word of this field in the current class (the native search 0x14E800's filter).
           Special pseudo-field 0xFE: returns 1 iff player has any live field-0 word before first_slot or FOLDED. */
        const volatile u32 *w = (const volatile u32 *)G(player + 0x2C);
        u32 cls = G(CLASS), years_pro = (G(player + 0x24) >> 8) & 31;
        u32 elapsed = G(SEASONS);
        u32 pre_check = field == 0xFE;
        u32 want_field = pre_check ? 0 : field;
        /* Games played qualifies zero-allowed linemen only in seasons tracked by this franchise. */
        u32 first_slot = want_field == 0 && years_pro > elapsed ? years_pro - elapsed : 0;
        for (u32 n = 0; w && n < 50000; n++, w++) {
            u32 word = *w;
            if (((word >> 16) & 0x7F) == want_field && ((word >> 29) & 1) == cls && !(word & 0x10000000)) {
                u32 slot = (word >> 23) & 31;
                if (pre_check) {
                    if (slot < first_slot || (word & 0x40000000))
                        return 1;
                } else if (slot >= first_slot) {
                    v += (i32)(short)(word & 0xFFFF);
                }
            }
            if (word & 0x80000000)
                break;
        }
    }
    else if (bank == 10 || bank == 11)
        v = HIST_GET(player, field);
    else if (bank >= 12 && bank <= 26)
        v = HIST_AGO(player, field, bank - 11);
    return v;
}

static float bank_value(u32 player, u32 field, u32 bank) {
    if (field < FIELD0 || field >= FIELD0 + NSTAT)
        return 0.0f;
    return (float)bank_int(player, field, bank);
}

/* the Player Card: column getter, as text (b780 b5-sim; b779 st1's float getter prs_card_value is gone: descriptor
   type 8, cookie 0x200B3: the spreadsheet's argument resolver 0x172680
   gives ecx = the row index, code 3, and edx = the column's stat id, code B; the string invoker 0x1728A0 reads eax).
   A season from before the franchise began (more seasons ago than the franchise has played, [0xE576B8]) has no record
   of these stats: an imported nflverse or retail row stays blank instead of showing 0. TGT is the retail selector 56,
   history field 50. The number is printed by the game's own swprintf (0x4A400: ecx = buffer, edx = format, [esp+4] =
   argument list, callee pops) with the retail format L"%d" the stats sheets use (0xE83A84). */
#define SWPRINTF ((void (FC *)(volatile u16 *, u32, const i32 *))0x0004A400)
#define FORMAT_D 0x00E83A84u
static const u16 empty_text[1] = {0};
const u16 *FC prs_card_text(u32 row, u32 field) {
    u32 player = G(CARD_PLAYER);
    u32 bank = G(CARD_BANKS + 4 * row);
    u32 f = field == 0x38 ? 50 : field;
    i32 v = (f == 50 || (f >= FIELD0 && f < FIELD0 + NSTAT)) ? bank_int(player, f, bank) : 0;
    u32 elapsed = G(SEASONS);
    u32 yp = player ? ((G(player + 0x24) >> 8) & 31) : 0;
    u32 veteran = yp > elapsed + 1;
    if (bank >= 12 && bank <= 26) {
        u32 depth = bank - 11;
        if (!v && depth > elapsed)
            return empty_text;
        if (veteran && yp >= depth) {
            const volatile u32 *g = HIST_FIND(player, 0, yp - depth);
            if (g && (*g & 0x40000000))
                return empty_text;
        }
    } else if (bank == 9 && veteran && bank_int(player, 0xFE, 9)) {
        return empty_text;
    }
    if (f == 50 && v < bank_int(player, 12, bank))
        return empty_text;
    SWPRINTF(prs_state.text, FORMAT_D, &v);
    return (const u16 *)prs_state.text;
}

/* League Leaders / stats sheets: column getter in place of 0x3216C0 (cookie 0x307BA: ecx = player record,
   edx = stat id = history field, [esp+4] = bank; callee pops it like 0xCB240). b780 b5-sim: the stats sheets' own
   row pickers (0x3216A0 "has this stat", 0x3216C0 the sort value) enter here too for ids 106..110 (stubs.S
   prs_leader_a / prs_leader_c), so League Leaders ranks and filters by these fields instead of the native selectors
   106..110, which have no history field and read 0. */
float FC prs_leader_value(u32 player, u32 field, u32 bank) {
    return bank_value(player, field, bank);
}

/* The League Leaders builder keeps the largest 40 keys before the spreadsheet can sort its rows.
   For allowed stats a smaller number is better. The actual column getter still returns the number shown. */
#define SHEET_HAS_STAT ((float (FC *)(u32, u32, u32))0x003216A0)
#define SHEET_SORT_KEY ((float (FC *)(u32, u32, u32))0x003216C0)
float FC prs_shortlist_value(u32 player, u32 field, u32 bank) {
    if (field >= FIELD0 + S_PA && field <= FIELD0 + S_SA) {
        i32 v = bank_int(player, field, bank);
        return prs_state.ol_desc ? (float)v : -(float)v;
    }
    return SHEET_SORT_KEY(player, field, bank);
}

/* Qualifying linemen. The save keeps one opportunity count for a lineman: games played (history field 0); there
   are no snaps. A lineman qualifies with at least half of the games he could have played in the view, at least one:
   * this season (banks 10, 11): his club's completed games in the shown class, counted on the schedule grid
     (regular-season rows for the season, the later rows for the playoffs);
   * a past season or the career (banks 8, 9, 12..26), or a lineman with no club: the most games any lineman has
     in that view (the grid of that season is gone). Computed once per view and kept while no game completes and no
     club's list changes: the key holds every club's number of men and its last man. A man who leaves shortens a list,
     one who joins goes to its end, so a release, signing or trade counts the games again, once. */
#define MIX 0x01000193u
#define TEAM_AT    ((u32 (FC *)(u32))0x000C4C50)
#define LEAGUE_TEAMS ((u32 (*)(void))0x000C7D40)       /* the count the League Leaders builder walks */
#define GRID 0x00E57C40u                           /* 22 rows x 17 cells x 8 bytes: state, home, away, ... */
#define WEEKS_BYTE 0x005151C4u                     /* regular-season weeks (rows) of this image */
#define GRID_PLAYED 3u

static u32 is_lineman(u32 player) {
    return player && GB(player + 0x35) >= 12 && GB(player + 0x35) <= 14;
}

/* the league index of the club whose list holds this player (the native membership test 0xC4060), or 0xFF */
static u32 clubs(void) {
    u32 n = LEAGUE_TEAMS();
    return n < 32 ? n : 32;
}

static __attribute__((noinline)) u32 FC club_of(u32 player) {
    for (u32 i = 0, n = clubs(); i < n; i++) {
        u32 team = TEAM_AT(i);
        for (u32 j = 0; team && j < GB(team + 0x11C); j++)
            if (G(team + 4 * j) == player)
                return i;
    }
    return 0xFF;
}

/* completed games of a club (any club with club == 0xFF) in the class's rows */
static __attribute__((noinline)) u32 FC grid_games(u32 club, u32 playoffs) {
    const volatile u8 *cell = (const volatile u8 *)GRID;
    u32 weeks = GB(WEEKS_BYTE), n = 0;
    for (u32 row = 0; row < 22; row++)
        for (u32 k = 0; k < 17; k++, cell += 8)
            if (cell[0] == GRID_PLAYED && (club == 0xFF || cell[1] == club || cell[2] == club)
                && (row >= weeks) == playoffs)
                n++;
    return n;
}

static u32 most_lineman_games(u32 bank) {
    u32 cls = G(CLASS) & 1;
    u32 key = (bank & 31) | cls << 5 | (STAGE() & 255) << 8 | (G(SEASONS) & 0xFFFF) << 16;
    u32 done = grid_games(0xFF, 0) + grid_games(0xFF, 1), n = clubs();
    key = key * MIX + done;
    for (u32 i = 0; i < n; i++) {
        u32 team = TEAM_AT(i), men = GB(team + 0x11C);
        key = (key + men) * MIX + G(team + 4 * men - 4);
    }
    if (prs_state.view_key == key)
        return prs_state.view_games;
    u32 most = 0;
    for (u32 i = 0; i < n; i++) {
        u32 team = TEAM_AT(i);
        for (u32 j = 0; team && j < GB(team + 0x11C); j++) {
            u32 p = G(team + 4 * j);
            if (is_lineman(p)) {
                i32 g = bank_int(p, 0, bank);
                if (g > (i32)most)
                    most = (u32)g;
            }
        }
    }
    prs_state.view_key = key;
    prs_state.view_games = most;
    return most;
}

static u32 games_floor(u32 player, u32 bank) {
    u32 possible;
    if (bank == 10 || bank == 11) {
        u32 club = club_of(player);
        possible = club < 32 ? grid_games(club, G(CLASS) & 1) : most_lineman_games(bank);
    } else {
        possible = most_lineman_games(bank);
    }
    return possible > 1 ? (possible * 4 + 4) / 5 : 1;
}

float FC prs_shortlist_eligible(u32 player, u32 field, u32 bank) {
    if (field < FIELD0 + S_PA || field > FIELD0 + S_SA)
        return SHEET_HAS_STAT(player, field, bank);
    if (!is_lineman(player))
        return 0;
    /* A lineman can play without allowing a pressure, hit or sack. Field 0 is games played.
       Imported seasons before the franchise began do not contain the tracked blocking stats. */
    if (bank >= 12 && bank <= 26 && bank - 11 > G(SEASONS))
        return 0;
    i32 games = bank_int(player, 0, bank);
    return games > 0 && (u32)games >= games_floor(player, bank);
}

/* The retail button toggles an already-selected sort, but defaults each new column to descending.
   A new allowed-stat selection starts with the lowest displayed counts; on League Leaders (tab+0x30 == 0x322250),
   rebuild the 40-player shortlist in the requested direction before sorting so descending shows the 40 highest. */
#define SORT_COLUMN ((void (FC *)(u32, u32, u32))0x00170320)
#define REFRESH_SHEET ((void (FC *)(u32))0x00174C70)
void FC prs_sort_allowed(u32 sheet) {
    u32 selected = G(sheet + 0xC0);
    u32 dir = selected == G(sheet + 0xD4) ? (G(sheet + 0xD8) == 0u ? 1u : 0u) : 0u;
    u32 tab_slot = G(sheet + 0x5C);
    if (tab_slot && G(tab_slot) && G(G(tab_slot) + 0x30) == 0x00322250u) {
        prs_state.ol_desc = dir;
        REFRESH_SHEET(sheet);
        prs_state.ol_desc = 0;
    }
    SORT_COLUMN(sheet, selected, dir);
}
