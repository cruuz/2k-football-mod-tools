/* Franchise history capture (b780 J3, job j23-footer). EXPERIMENTAL.

   Freestanding i386 code for the late allocator owner nfl2k5_history, built by tools/nfl2k5_history_build.py into
   mod_editor/core/nfl2k5_history_code.py. No retail bytes live here. It writes the blocks of the franchise extension
   footer (mod_editor/core/nfl2k5_franchise_extension.py, the published format; keep the two in step). The body comes
   from the footer host (nfl2k5_franchise_footer: xt_body, allocated on first franchise use); this owner has no body
   of its own. Every address beyond its labels is in the CONFIG table (hst_config) the Studio fills.

   Three moments (stubs.S):
   * a finished game (the tails of FUN_001356C0, played, 0x1356C8, and FUN_001356D0, simulated, 0x1356FF, both right
     after the commit FUN_00135310 and before the game summary 0x73770): single-game records for every player of both
     clubs, and the box score of a game the user's club played. Preseason and the Pro Bowl are not recorded.
   * the season close (stage 9, 0x248601, after the Super Bowl notice and the retirement pass, before the contract
     ring shift 0x13ED70 and the rollover): the season line of every club (regular-season W-L-T, PF, PA, division
     place, playoff result, head coach), the season's awards, franchise totals, single-season records, all-time leaders
     and Hall of Fame candidates (retirees) and the class.
   * a new preseason (the jump 0x2BF8A0 to its generator 0x2BEC20): from the second season on the two clubs of the Hall of
     Fame Game are drawn from the clubs of the newest class (hall_game).
   The Hall of Fame rule is job j6-hof's, compiled in unchanged: tools/nfl2k5_history_build.py writes
   nfl2k5_hof_rules.c_reference() (its constants header and C body, fuzzed against the Python rule in j6's tests) into
   hof_rules.inc, included below. The class is named for the year after the season closed (j6: "Class of 2027" after
   the 2026 season). Two counters the game itself never keeps feed it, per player in block 8: Super Bowls lost (every
   player of the losing club, at the close) and playoff wins (the player with the most pass attempts on the winning
   club of each postseason game, at the game's commit).
   It reads the game's state only (getters, the grid, the stat readers), allocates nothing and writes only inside the
   body. The one exception is hall_game: it draws from the game's random numbers, as the original preseason did at the
   same moment, and writes the two club bytes of one schedule entry. Every loop is bounded; every pointer it follows is checked first;
   a part that finds anything unexpected is skipped (its code goes to the host info area) and the retail call runs. */

typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef short i16;
typedef unsigned char u8;

#define PPR_COUNT_ONLY
#include "../fantasy_leaders/points.h"   /* the one place of the full PPR scoring */

#define FC __attribute__((fastcall))
#define G(a) (*(volatile u32 *)(a))
#define B(a) (*(volatile u8 *)(a))

/* game routines (all getters) */
#define TEAM_READ  ((float (FC *)(u32, u32, u32))0x000CB2D0)   /* live club object, club stat id, bank 0 */
#define PLAYER_READ ((float (FC *)(u32, u32, u32))0x000CB240)  /* live player node, player stat id, bank 0 */
#define TACKLE_COUNT ((void (FC *)(u32, u8 *, u32, u32, u32, u32))0x001EBDB0)  /* node, 8 bytes: +4 tackles */
#define PLAYS 0x00E53804u          /* play records of the game */
#define GAME_MODE 0x00E5FF80u      /* 4: a simulated game */
#define ROSTER_OF  ((u32 (FC *)(u32))0x000CA810)              /* live player node -> roster player record */
#define STAT       ((i32 (FC *)(u32, u32))0x0014EE40)         /* current season value of a history field */
#define CLASS_SET  ((void (FC *)(u32))0x0014EDB0)
#define TEAM_FIRST ((u32 (FC *)(u32))0x000C3E70)
#define TEAM_NEXT  ((u32 (FC *)(u32, u32))0x000C3E80)
#define TEAM_COUNT ((u32 (*)(void))0x000C6430)
#define TEAM_AT    ((u32 (FC *)(u32))0x000C4C50)
#define COACHED    ((u32 (*)(void))0x000C4D70)                /* the user's (controller's) team record */

#define LEAGUE_MODE 0x00E576A0u
#define STAGE 0x00E576A4u
#define WEEK 0x00E576B4u
#define CELL 0x00E576BCu
#define SEASONS 0x00E576B8u
#define GRID 0x00E57C40u           /* 22 rows x 17 slots x 8 B: type (3 played), home, away, ... */
#define RANDOM ((u32 (FC *)(u32))0x00048B50)(0x00E5FCA0u)     /* the league's own random numbers */
#define SCORES 0x00E587F0u         /* 10 B per cell: home Q1..OT, away Q1..OT */
#define DIVISIONS 0x00E576D4u      /* the division of each club (u32) */
#define AWARDS 0x00E5A2F0u         /* season object; award slots {player*, team*} at +0x5800.. */
#define CLASS 0x00BD7F98u
#define CARD_YEAR_IMM 0x003204ADu  /* the season year base: mov ecx, base_year + 11 */
#define WEEKS_VA 0x005151C4u       /* stage table, Season row +4: regular-season weeks (17, or 18) */
#define SB_ROW_IMM 0x00133A41u     /* the Super Bowl row (0x14, 0x15 with 18 weeks) */
#define CLUB0 0x00B30864u          /* live clubs of the game just finished: home, away */
#define CLUB1 0x00B30A58u
#define NODES0 0x00B30BF8u         /* live player nodes: base + k * 0x54, k = 1..count (club +0x11C) */
#define NODES1 0x00B3214Cu

/* format (nfl2k5_franchise_extension, envelope v1) */
#define INFO_AT 0x140u
#define SEASONS_AT 0x0200u
#define TOTALS_AT 0x4C10u
#define RECORDS_AT 0x4E20u
#define LEADERS_AT 0x7350u
#define HALL_AT 0xB280u
#define BOX_AT 0xC490u
#define SEASON_RECORD 592u
#define RING 32u
#define LEAGUE_RECORDS 9232u
#define LEAGUE_LEADERS 15376u
#define CANDIDATES_AT 3088u
#define BOX_ENTRY 512u
#define BOX_GAMES 24u
#define BOX_LINES 23u
#define PLAYOFFS_AT 0xF4A0u
#define PLAYOFF_SLOTS 4096u        /* the player record index (CAPACITY_PRIMARY_LIMIT) */
/* block 9 (names): +0 u16 season a full table gave nothing back, +16 224 x 14 B: person (7), 9 more letters (45 bits) */
#define NAMES_AT 0x114B0u
#define NAME_TAILS 224u
#define NAME_TAIL 14u
/* block 10 (live): +0 u16 the season the leaders are counted up to, game by game, +2 u8 flags (1 = the seasons before
   this block existed were read from the players' lines), +16 playoff single-game records and +4768 the second best
   regular season, both 32 clubs x 12 then the league's 12, +9520 u8 club + 1 per player index (this season), +13616
   64 x 28 B players who changed clubs this season: u16 index + 1, u8 club + 1, u8 identity, 12 x u16 earlier totals */
#define LIVE_AT 0x12100u
#define L_PLAYOFF 16u
#define L_SECOND 4768u
#define L_CLUBS 9520u
#define L_MOVERS 13616u
#define MOVERS 64u
#define MOVER 28u
#define L_LEAGUE 4608u             /* the league rows of a 32 x 12 + 12 table of 12 B entries */

#include "hof_rules.inc"           /* job j6-hof's rule: nfl2k5_hof_rules.c_reference(), generated at build time */

struct config {
    u32 magic;          /* "HSTC" */
    u32 version;        /* 1 */
    u32 body_fn;        /* the footer host's xt_body (fastcall, ecx = allocate) */
    u32 chain_close;    /* the displaced season-close call target (0x13ED70 on retail bytes) */
    u32 hall_bar;       /* Hall of Fame (informational: the compiled rule's HOF_BAR, HOF_WAIT, HOF_WINDOW, */
    u32 hall_wait;      /* HOF_MAX_CLASS from nfl2k5_hof_rules; the code uses the compiled constants) */
    u32 hall_window;
    u32 hall_class;
    u32 flags;          /* bit 0 records, 1 box scores, 2 leaders, 3 hall of fame */
    u32 seeds;          /* the build's real retirees (j6-hof's seeds): 24-byte candidate entries, or 0 */
    u32 seed_count;
    u32 seed_year;      /* the first season close that admits them (2026) */
    u32 career;         /* the installed MyCareer's own words (nfl2k5_my_career's data), 0 on a disc without it */
    u32 reserved[3];
};
extern const struct config hst_config;

static u8 *body(u32 allow) {
    if (!hst_config.body_fn)
        return 0;
    return ((u8 *(FC *)(u32))hst_config.body_fn)(allow);
}

/* ---- small helpers ---------------------------------------------------------------------------------------- */
static u32 rd16(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
static void wr16(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); }
static u32 rd32(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }
static void wr32(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }
static void zero(u8 *p, u32 n) { while (n--) *p++ = 0; }
static void copy(u8 *to, const u8 *from, u32 n) { while (n--) *to++ = *from++; }

static void info_add(u8 *b, u32 at) { wr32(b + INFO_AT + at, rd32(b + INFO_AT + at) + 1); }
static void info_error(u8 *b, u32 code) { wr32(b + INFO_AT + 0x24, code); }

static u32 season_year(void) { return (u32)((i32)G(CARD_YEAR_IMM) - 11) + G(SEASONS); }

static u32 team_index(u32 team) {
    u32 base = TEAM_AT(0);
    return team >= base && (team - base) % 500 == 0 && (team - base) / 500 < 32 ? (team - base) / 500 : 0xFF;
}

static i32 to_int(float f) { return (i32)f; }

/* ---- the 7-byte person (nfl2k5_champions_history packing: initial, nine letters, position code) -------------- */
static u32 sym5(u32 c) {
    if (c >= 'a' && c <= 'z')
        c -= 32;
    if (c >= 'A' && c <= 'Z')
        return c - 'A' + 1;
    return c == '-' ? 27 : c == '.' ? 28 : c == '\'' ? 29 : c == ' ' ? 30 : 31;
}

static void put_bits(u8 *out, u32 at, u32 value, u32 count) {
    for (u32 b = 0; b < count; b++)
        if (value >> b & 1)
            out[(at + b) >> 3] |= (u8)(1u << ((at + b) & 7));
}

static u32 good_text(const u16 *s) { return (u32)s >= 0x10000 && (u32)s < 0x08000000; }

/* last name length without a generational suffix ("Walker III" -> 6) */
static u32 name_length(const u16 *last) {
    u32 n = 0, space = 0;
    if (!good_text(last))
        return 0;
    while (last[n] && n < 40) {
        if (last[n] == ' ')
            space = n;
        n++;
    }
    if (space) {
        static const char *const suffix[8] = {"Jr", "Jr.", "Sr", "Sr.", "II", "III", "IV", "V"};
        for (u32 k = 0; k < 8; k++) {
            u32 j = 0;
            while (suffix[k][j] && last[space + 1 + j] == (u16)(u8)suffix[k][j])
                j++;
            if (!suffix[k][j] && !last[space + 1 + j])
                return space;
        }
    }
    return n;
}

static void pack_name(u8 *out, const u16 *first, const u16 *last, u32 position) {
    u32 at = 5, length = name_length(last);
    zero(out, 7);
    put_bits(out, 0, good_text(first) && first[0] ? sym5(first[0]) : 0, 5);
    for (u32 i = 0; i < 9; i++, at += 5)
        put_bits(out, at, i < length ? sym5(last[i]) : 0, 5);
    put_bits(out, at, position & 31, 5);
}

/* the letters after the ninth of a stored name ("SMITH-NJIGBA"): one entry per packed person, found by the 7 bytes */
static u32 same7(const u8 *a, const u8 *b) {
    for (u32 j = 0; j < 7; j++)
        if (a[j] != b[j])
            return 0;
    return 1;
}

/* marks the kept names some stored entry still uses. Every entry of every block starts on a 4-byte boundary. */
static u32 name_hash(u32 v) { return (v ^ v >> 11 ^ v >> 22) & 2047; }

static void names_used(const u8 *b, u8 *used) {
    const u8 *t = b + NAMES_AT + 16;
    u32 seen[64];
    zero((u8 *)seen, sizeof(seen));
    for (u32 k = 0; k < NAME_TAILS; k++) {
        u32 h = name_hash(rd32(t + k * NAME_TAIL));
        used[k] = 0;
        seen[h >> 5] |= 1u << (h & 31);
    }
    for (const u8 *q = b + SEASONS_AT; q < b + LIVE_AT + L_CLUBS; q += 4) {
        if (q == b + NAMES_AT)
            q = b + LIVE_AT;
        u32 v = rd32(q), h = name_hash(v);
        if (v && (seen[h >> 5] & (1u << (h & 31))))
            for (u32 k = 0; k < NAME_TAILS; k++)
                if (rd32(t + k * NAME_TAIL) == v && same7(t + k * NAME_TAIL, q))
                    used[k] = 1;
    }
}

static void keep_name(u8 *b, const u8 *person, const u16 *last) {
    static const u8 none[7];
    u32 length = name_length(last);
    u8 *t = b + NAMES_AT + 16, *room = 0;
    if (length < 10)
        return;
    for (u32 k = 0; k < NAME_TAILS; k++) {
        u8 *e = t + k * NAME_TAIL;
        if (same7(e, person))
            return;
        if (!room && same7(e, none))
            room = e;
    }
    if (!room) {                                               /* full: names no entry uses any more leave */
        u32 season = G(SEASONS) + 1, freed = 0;
        u8 used[NAME_TAILS];
        if (rd16(b + NAMES_AT) == season)
            return;
        names_used(b, used);
        for (u32 k = 0; k < NAME_TAILS; k++) {
            u8 *e = t + k * NAME_TAIL;
            if (!used[k]) {
                zero(e, NAME_TAIL);
                room = e;
                freed++;
            }
        }
        if (freed < 8)
            wr16(b + NAMES_AT, season);
        if (!room)
            return;
    }
    copy(room, person, 7);
    for (u32 i = 9; i < 18 && i < length; i++)
        put_bits(room + 7, (i - 9) * 5, sym5(last[i]), 5);
}

static u32 good_player(u32 p) { return p >= 0x10000 && p < 0x08000000 && !(p & 3); }

static void pack_player(u8 *out, u32 p) {
    if (!good_player(p)) {
        zero(out, 7);
        return;
    }
    pack_name(out, (const u16 *)G(p + 0x10), (const u16 *)G(p + 0x14), B(p + 0x35));
}

static void keep_player(u8 *b, const u8 *person, u32 p) {
    if (good_player(p))
        keep_name(b, person, (const u16 *)G(p + 0x14));
}

/* a team record's head coach (team +0x14C -> coach record: +0 first name, +4 last name) */
static void pack_coach(u8 *b, u8 *out, u32 team) {
    u32 coach = team ? G(team + 0x14C) : 0;
    if (!good_player(coach)) {
        zero(out, 7);
        return;
    }
    pack_name(out, (const u16 *)G(coach), (const u16 *)G(coach + 4), 31);
    keep_name(b, out, (const u16 *)G(coach + 4));
}

/* ---- records (block 3) ------------------------------------------------------------------------------------ */
/* player stat selectors (game lines, bank 0) and history field ids (season lines, STAT) of the 12 categories:
   passing yards, passing TD, completions, rushing yards, rushing TD, receptions, receiving yards, receiving TD,
   sacks (half sacks), interceptions, tackles, forced fumbles */
#define TACKLES 10u
static const u8 game_sel[12] = {76, 64, 4, 80, 63, 46, 79, 62, 47, 23, 50, 17};
static const u8 season_field[12] = {8, 9, 7, 2, 3, 12, 13, 14, 19, 20, 18, 21};

static void record_entry(u8 *e, u32 p, u32 club, u32 value, u32 year, u32 row) {
    pack_player(e, p);
    e[7] = (u8)(club + 1);
    wr16(e + 8, value > 0xFFFF ? 0xFFFF : value);
    e[10] = (u8)(year - 1900);
    e[11] = (u8)row;
}

/* one single-game table entry: a better game takes it; an equal one is counted beside the first (bits 5-7 of the week
   byte, up to seven), the holder stays */
static void consider_game(u8 *b, u8 *e, u32 p, u32 club, u32 value, u32 year, u32 row) {
    if (!e[10] || value > rd16(e + 8)) {
        record_entry(e, p, club, value, year, row);
        keep_player(b, e, p);
    } else if (value == rd16(e + 8) && e[11] < 0xE0)
        e[11] = (u8)(e[11] + 0x20);
}

static void consider_record(u8 *b, u32 club, u32 cat, i32 value, u32 p, u32 year, u32 row, u32 playoff) {
    if (value <= 0 || club >= 32)
        return;
    u8 *e = b + RECORDS_AT + 16 + (club * 12 + cat) * 24, *l = b + RECORDS_AT + LEAGUE_RECORDS + cat * 24;
    if (playoff) {
        e = b + LIVE_AT + L_PLAYOFF + (club * 12 + cat) * 12;
        l = b + LIVE_AT + L_PLAYOFF + L_LEAGUE + cat * 12;
    }
    consider_game(b, e, p, club, (u32)value, year, row);
    consider_game(b, l, p, club, (u32)value, year, row);
}

/* The two best seasons of one table (first and second), while the season is played: a man already in it for this year
   grows (or loses a yard) in place, anyone else enters where he belongs, and the former first stays as second. The
   earlier of two equal seasons stays first. */
static u32 same_season(const u8 *e, const u8 *n) {
    /* a much lower number under the same packed name and year is a namesake */
    return e[10] == n[10] && e[10] && same7(e, n) && rd16(n + 8) + 60 >= rd16(e + 8);
}

static void season_mark(u8 *b, u8 *first, u8 *second, u32 p, u32 club, i32 value, u32 year) {
    u8 n[12];
    if (value <= 0 || (second[10] && (u32)value + 60 < rd16(second + 8)))
        return;                                                /* far from both (most players): nothing to do */
    record_entry(n, p, club, (u32)value, year, 0);
    if (same_season(first, n)) {
        copy(first, n, 12);
    } else if (same_season(second, n)) {
        copy(second, n, 12);
    } else if (!first[10] || (u32)value > rd16(first + 8)) {
        copy(second, first, 12);
        copy(first, n, 12);
        keep_player(b, n, p);
        return;
    } else if (!second[10] || (u32)value > rd16(second + 8)) {
        copy(second, n, 12);
        keep_player(b, n, p);
        return;
    }
    if (second[10] && rd16(second + 8) > rd16(first + 8)) {
        copy(n, first, 12);
        copy(first, second, 12);
        copy(second, n, 12);
    }
}

/* a season line: the club's part of it, and the whole of it for the league (as the NFL counts a traded player) */
static void season_marks(u8 *b, u32 p, u32 club, u32 cat, i32 with_club, i32 whole, u32 year) {
    u8 *r = b + RECORDS_AT, *s = b + LIVE_AT + L_SECOND;
    if (club < 32)
        season_mark(b, r + 16 + (club * 12 + cat) * 24 + 12, s + (club * 12 + cat) * 12, p, club, with_club, year);
    season_mark(b, r + LEAGUE_RECORDS + cat * 24 + 12, s + L_LEAGUE + cat * 12, p, club, whole, year);
}

/* ---- a finished game -------------------------------------------------------------------------------------- */
/* club stat ids of the box score (nfl2k5_franchise_extension.TEAM_STATS, in order) */
static const u8 team_stat[16] = {91, 14, 208, 76, 80, 35, 4, 3, 66, 22, 16, 48, 36, 98, 83, 39};

static i32 clamp16(i32 v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : v; }

/* His tackles. The game has 40 places for tackle counts, both clubs together. Statistic 50 reads a man's place (context
   +0x30); a man who played (+0x2C) and got no place is counted as first tackler only. In a simulated game the second
   man counts too, so for such a man the game's own counter is asked, as the season merge does: then the box score, the
   records and the season hold the same number for every man. */
static i32 tackles_of(u32 node) {
    u32 line = G(node + 0x30), context = line ? G(line) : 0;
    if (G(GAME_MODE) != 4 || !context || !G(context + 0x2C) || G(context + 0x30))
        return to_int(PLAYER_READ(node, 50, 0));
    u8 c[8];
    TACKLE_COUNT(node, c, 2, 0, 0, G(PLAYS));                  /* it clears the 8 bytes first */
    return c[4];
}

/* one box score line (kind 1 passing, 2 rushing, 3 receiving, 4 defense, 5 kicking) from a live node, or 0 */
static u32 line_kind(u32 node, i32 *v) {
    i32 att = to_int(PLAYER_READ(node, 35, 0)), rush = to_int(PLAYER_READ(node, 3, 0));
    i32 rec = to_int(PLAYER_READ(node, 46, 0)), tackles = tackles_of(node);
    i32 sacks = to_int(PLAYER_READ(node, 47, 0)), ints = to_int(PLAYER_READ(node, 23, 0));
    i32 ff = to_int(PLAYER_READ(node, 17, 0));
    if (att > 0) {
        v[0] = to_int(PLAYER_READ(node, 4, 0));
        v[1] = att;
        v[2] = to_int(PLAYER_READ(node, 76, 0));
        v[3] = to_int(PLAYER_READ(node, 64, 0));
        v[4] = to_int(PLAYER_READ(node, 22, 0));
        v[5] = to_int(PLAYER_READ(node, 80, 0));
        return 1;
    }
    if (rush > 0 && rush >= rec) {
        v[0] = rush;
        v[1] = to_int(PLAYER_READ(node, 80, 0));
        v[2] = to_int(PLAYER_READ(node, 63, 0));
        v[3] = rec;
        v[4] = to_int(PLAYER_READ(node, 79, 0));
        v[5] = to_int(PLAYER_READ(node, 62, 0));
        return 2;
    }
    if (rec > 0) {
        v[0] = rec;
        v[1] = to_int(PLAYER_READ(node, 79, 0));
        v[2] = to_int(PLAYER_READ(node, 62, 0));
        v[3] = rush;
        v[4] = to_int(PLAYER_READ(node, 80, 0));
        v[5] = to_int(PLAYER_READ(node, 63, 0));
        return 3;
    }
    if (tackles > 0 || sacks > 0 || ints > 0 || ff > 0) {
        v[0] = tackles;
        v[1] = sacks;
        v[2] = ints;
        v[3] = ff;
        v[4] = 0;
        v[5] = 0;
        return 4;
    }
    return 0;
}

static u32 player_index(u32 p) {
    /* the roster record's index in the primary pool (roster object +4 relative pointer is relocated at load) */
    u32 root = G(0x00B72918);
    if (!root || !good_player(p))
        return 0xFFFF;
    u32 pool = G(root + 4);
    if (pool < 0x10000 || p < pool || (p - pool) % 0x54 || (p - pool) / 0x54 >= 8192)
        return 0xFFFF;
    return (p - pool) / 0x54;
}

static u32 my_index(void) {                                    /* MyPlayer's record index, or none under contract */
    u32 at = hst_config.career;
    if (!at || G(at) != 0x4251434D || G(at + 4) != 0x31303030 || G(at + 24) != 3)      /* "MCQB0001", 3 = under contract */
        return 0x10000;
    return G(at + 28);
}

/* MyPlayer's fantasy points of this game, for MyCareer's box LAST GAME: a box score line lacks fumbles lost, two-point tries
   and a passer's rushing touchdowns, so they are counted here from the game's own numbers, as FANTASY LEADERS counts the
   season's. Entry +9 u8 1 = kept (he took part), +10 u16 his record index, +12 i16 fiftieths of a point. The caller
   has cleared the entry; without a career, or when he did not play, nothing is written. */
static const u8 point_sel[17] = {76, 64, 22, 80, 63, 46, 79, 62, 60, 65, 82, 16, 173, 174, 175, 176, 88};
static const u8 point_field[17] = {8, 9, 10, 2, 3, 12, 13, 14, 39, 42, 72, 5, 61, 63, 65, 67, 25};
static __attribute__((noinline)) void my_points(u8 *g, u32 user_side) {
    u32 me = my_index(), obj = user_side ? CLUB1 : CLUB0, base = user_side ? NODES1 : NODES0, count = B(obj + 0x11C);
    for (u32 k = 1; k <= count && k <= 70; k++) {
        u32 node = base + k * 0x54, p = ROSTER_OF(node);
        i32 sum = 0;
        u32 took_part = 0, live;
        if (!good_player(p) || player_index(p) != me)
            continue;
        /* as his season counts the game: the game's mark, or for a man sent in later in a simulated game any of the twelve kinds
           of plays kept behind it (nfl2k5_sim_stats) */
        live = G(node + 0x30) ? G(G(node + 0x30)) : 0;
        for (u32 i = 0; live && i <= 12; i++)
            took_part |= G(live + (i ? 8 * i - 4 : 0));
        for (u32 i = 0; i < sizeof point_sel; i++)
            sum += ppr_points(point_field[i], to_int(PLAYER_READ(node, point_sel[i], 0)), B(p + 0x35) == 1);
        if (!took_part)
            return;
        g[9] = 1;
        wr16(g + 10, me);
        wr16(g + 12, (u32)clamp16(sum));
        return;
    }
}

/* what a line is worth when more men have one than there is room for: a man with tackles alone is worth those, any other
   line and MyPlayer's own always stay */
static __attribute__((noinline)) u32 line_worth(const u8 *l, u32 me) {
    return l[3] != 4 || rd16(l + 6) || rd16(l + 8) || rd16(l + 10) || rd16(l) == me ? 0xFFFF : rd16(l + 4);
}

static void box_capture(u8 *b, u32 played, u32 row, u32 slot, u32 home, u32 away, u32 user_side, u32 year) {
    u8 *h = b + BOX_AT;
    if (rd16(h) != year) {                                     /* a new season: last season's games go */
        zero(h, 16 + BOX_GAMES * BOX_ENTRY);
        wr16(h, year);
    }
    u32 n = h[2];
    for (u32 i = 0; i < n && i < BOX_GAMES; i++) {             /* the same game again (a replay): rewrite it */
        u8 *g = h + 16 + i * BOX_ENTRY;
        if (g[0] == row && g[1] == slot) {
            n = i;
            break;
        }
    }
    if (n >= BOX_GAMES)
        return;
    u8 *g = h + 16 + n * BOX_ENTRY;
    zero(g, BOX_ENTRY);
    const u8 *score = (const u8 *)(SCORES + (row * 17 + slot) * 10);
    u32 hp = 0, ap = 0;
    for (u32 q = 0; q < 5; q++) {
        hp += score[q];
        ap += score[5 + q];
    }
    g[0] = (u8)row;
    g[1] = (u8)slot;
    g[2] = (u8)home;
    g[3] = (u8)away;
    g[4] = (u8)(hp > 255 ? 255 : hp);
    g[5] = (u8)(ap > 255 ? 255 : ap);
    g[6] = (u8)user_side;
    g[7] = (u8)(1 | (played ? 2 : 4));
    for (u32 side = 0; side < 2; side++)
        for (u32 s = 0; s < 16; s++)
            wr16(g + 16 + side * 32 + s * 2, (u32)clamp16(to_int(TEAM_READ(side ? CLUB1 : CLUB0, team_stat[s], 0))));
    /* the opponent's leaders and the user club's lines */
    u32 lines = 0, me = my_index();
    i32 best[4] = {0, 0, 0, 0};
    for (u32 side = 0; side < 2; side++) {
        u32 obj = side ? CLUB1 : CLUB0, base = side ? NODES1 : NODES0, count = B(obj + 0x11C);
        for (u32 k = 1; k <= count && k <= 70; k++) {
            u32 node = base + k * 0x54, p = ROSTER_OF(node);
            if (!good_player(p))
                continue;
            i32 v[6];
            u32 kind = line_kind(node, v);
            if (!kind)
                continue;
            if (side == user_side) {
                u8 l[16], *rows = g + 144;
                wr16(l, player_index(p));
                l[2] = B(p + 0x35);
                l[3] = (u8)kind;
                for (u32 j = 0; j < 6; j++)
                    wr16(l + 4 + j * 2, (u32)clamp16(v[j]));
                if (lines == BOX_LINES) {                      /* full: the least line goes, the others keep their order */
                    u32 out = lines, least = line_worth(l, me);
                    for (u32 i = 0; i < lines; i++) {
                        u32 worth = line_worth(rows + i * 16, me);
                        if (worth < least) {
                            least = worth;
                            out = i;
                        }
                    }
                    if (out == lines)
                        continue;
                    lines--;
                    copy(rows + out * 16, rows + out * 16 + 16, (lines - out) * 16);
                }
                copy(rows + lines++ * 16, l, 16);
                continue;
            }
            /* opponent leaders: passing (yards), rushing (yards), receiving (yards), defense (tackles) */
            i32 key = kind == 1 ? v[2] : kind == 2 ? v[1] : kind == 3 ? v[1] : v[0] * 2 + v[1];
            u32 slotk = kind - 1;
            if (slotk < 4 && key > best[slotk]) {
                best[slotk] = key;
                u8 *l = g + 80 + slotk * 16;
                zero(l, 16);
                pack_player(l, p);
                keep_player(b, l, p);
                l[7] = (u8)kind;
                for (u32 j = 0; j < 4; j++)
                    wr16(l + 8 + j * 2, (u32)clamp16(v[j]));
            }
        }
    }
    g[8] = (u8)lines;
    my_points(g, user_side);
    if (n == h[2])
        h[2] = (u8)(n + 1);
    h[3] = (u8)((user_side ? away : home) + 1);
}

/* ---- per-player playoff counters (block 8) ------------------------------------------------------------------ */
/* +0 u16 season of the counted-games mask, +2 u16 season whose Super Bowl loss was counted, +8 8 B counted postseason
   games (bit (round - 1) * 16 + slot), +16 4,096 x 2 B by player record index: u8 identity (1..255 from the packed
   name, position left out; 0 empty), u8 bits 0-3 Super Bowls lost, bits 4-7 playoff wins (both stop at 15). */
static u32 identity(u32 p) {
    u8 person[7];
    pack_player(person, p);
    u32 sum = person[6] & 3;
    for (u32 j = 0; j < 6; j++)
        sum += person[j];
    return 1 + sum % 255;
}

/* the counters byte of a player (claim: take over a slot another name holds), or 0 */
static u8 *counters(u8 *b, u32 p, u32 claim) {
    u32 index = player_index(p);
    if (index >= PLAYOFF_SLOTS)
        return 0;
    u8 *e = b + PLAYOFFS_AT + 16 + index * 2;
    u32 id = identity(p);
    if (e[0] != id) {
        if (!claim)
            return 0;
        e[0] = (u8)id;
        e[1] = 0;
    }
    return e + 1;
}

static void count_up(u8 *b, u32 p, u32 shift) {                /* shift 0: a Super Bowl lost, 4: a playoff win */
    u8 *c = counters(b, p, 1);
    if (c && ((*c >> shift) & 15) < 15)
        *c = (u8)(*c + (1u << shift));
}

/* a postseason game: the winning club's player with the most pass attempts gets a playoff win (once per game) */
static void count_playoff_win(u8 *b, u32 row, u32 slot, u32 sb, u32 year) {
    u32 round = row + 4 - sb;
    if (round < 1 || round > 4 || slot >= 16)
        return;
    const u8 *score = (const u8 *)(SCORES + (row * 17 + slot) * 10);
    u32 hp = 0, ap = 0;
    for (u32 q = 0; q < 5; q++) {
        hp += score[q];
        ap += score[5 + q];
    }
    if (hp == ap)
        return;
    u8 *h = b + PLAYOFFS_AT;
    if (rd16(h) != year) {
        wr16(h, year);
        zero(h + 8, 8);
    }
    u32 bit = (round - 1) * 16 + slot;
    if (h[8 + (bit >> 3)] & (1u << (bit & 7)))
        return;                                                /* this game was counted already */
    h[8 + (bit >> 3)] |= (u8)(1u << (bit & 7));
    u32 side = ap > hp, obj = side ? CLUB1 : CLUB0, base = side ? NODES1 : NODES0, count = B(obj + 0x11C), best = 0;
    i32 most = 0;
    for (u32 k = 1; k <= count && k <= 70; k++) {
        u32 node = base + k * 0x54, p = ROSTER_OF(node);
        i32 att = to_int(PLAYER_READ(node, 35, 0));
        if (good_player(p) && att > most) {
            most = att;
            best = p;
        }
    }
    if (best)
        count_up(b, best, 4);
}

/* ---- the season close ------------------------------------------------------------------------------------- */
typedef struct {
    u32 w, l, t, pf, pa, dw, dl, dt, result, bye, played_wc, games, seeded;
} Line;

static void tally_season(Line *lines, u32 weeks, u32 sb) {
    zero((u8 *)lines, sizeof(Line) * 32);
    u32 wild_cards = 0;
    for (u32 row = 0; row <= sb && row < 22; row++)
        for (u32 slot = 0; slot < 17; slot++) {
            const u8 *cell = (const u8 *)(GRID + (row * 17 + slot) * 8);
            u32 home = cell[1], away = cell[2];
            if (cell[0] != 3 || home >= 32 || away >= 32 || home == away)
                continue;
            const u8 *score = (const u8 *)(SCORES + (row * 17 + slot) * 10);
            u32 hp = 0, ap = 0;
            for (u32 q = 0; q < 5; q++) {
                hp += score[q];
                ap += score[5 + q];
            }
            if (row < weeks) {
                Line *H = &lines[home], *A = &lines[away];
                u32 same = (G(DIVISIONS + 4 * home) & 7) == (G(DIVISIONS + 4 * away) & 7);
                H->pf += hp; H->pa += ap; A->pf += ap; A->pa += hp;
                H->games++; A->games++;
                if (hp > ap) {
                    H->w++; A->l++;
                    if (same) { H->dw++; A->dl++; }
                } else if (ap > hp) {
                    A->w++; H->l++;
                    if (same) { A->dw++; H->dl++; }
                } else {
                    H->t++; A->t++;
                    if (same) { H->dt++; A->dt++; }
                }
                continue;
            }
            /* postseason: the round is the row (wild card = sb - 3 .. Super Bowl = sb) */
            u32 round = row + 4 - sb;                          /* 1 wild card, 2 divisional, 3 conference, 4 SB */
            if (round < 1 || round > 4)
                continue;
            u32 winner = hp > ap ? home : away, loser = hp > ap ? away : home;
            if (hp == ap)
                continue;
            /* b780-season1: the division winners are the clubs the game seeded 1-4: every wild card host (seeds 2-4; 3-4 in
               the retail twelve-team bracket) and the divisional hosts the bracket fixed at its start (the #1 seeds in
               slots 0 and 2 of the fourteen-team bracket; every slot of the retail one, seeds 1 and 2). A tied division
               then shows the club the game made champion, whatever the History's own order says. */
            if (round == 1) {
                lines[home].played_wc = lines[away].played_wc = 1;
                lines[home].seeded = 1;
                wild_cards++;
            }
            if (round == 2) {                                  /* a divisional team that skipped the wild card */
                if (!lines[home].played_wc) lines[home].bye = 1;
                if (!lines[away].played_wc) lines[away].bye = 1;
                if (wild_cards <= 4 || !(slot & 1))
                    lines[home].seeded = 1;
            }
            if (lines[loser].result < round)
                lines[loser].result = round;                   /* lost in this round */
            if (round == 4 && lines[winner].result < 5)
                lines[winner].result = 5;                      /* won the Super Bowl */
            else if (lines[winner].result < round)
                lines[winner].result = round;                  /* reached the next round (raised if it loses there) */
        }
}

/* win percentage x 1000 (a tie counts half) */
static u32 pct(const Line *a) {
    u32 g = a->w + a->l + a->t;
    return g ? (2 * a->w + a->t) * 500 / g : 0;
}

static u32 ahead(const Line *a, u32 ia, const Line *b, u32 ib) {
    if (pct(a) != pct(b))
        return pct(a) > pct(b);
    u32 da = a->dw + a->dl + a->dt, db = b->dw + b->dl + b->dt;
    u32 pa = da ? (2 * a->dw + a->dt) * 500 / da : 0, pb = db ? (2 * b->dw + b->dt) * 500 / db : 0;
    if (pa != pb)
        return pa > pb;
    i32 na = (i32)a->pf - (i32)a->pa, nb = (i32)b->pf - (i32)b->pa;
    if (na != nb)
        return na > nb;
    return ia < ib;
}

/* the division place: the club the game seeded as division winner first, then the History's own order */
static u32 place_of(const Line *lines, u32 club) {
    u32 division = G(DIVISIONS + 4 * club) & 7, place = 1;
    for (u32 o = 0; o < 32; o++)
        if (o != club && (G(DIVISIONS + 4 * o) & 7) == division
            && (lines[o].seeded != lines[club].seeded ? lines[o].seeded > lines[club].seeded
                                                       : ahead(&lines[o], o, &lines[club], club)))
            place++;
    return place > 4 ? 4 : place;
}

static void award(u8 *b, u8 *out, u32 at) {
    u32 p = G(AWARDS + at), team = G(AWARDS + at + 4);
    if (!good_player(p))
        return;
    pack_player(out, p);
    keep_player(b, out, p);
    u32 club = team_index(team);
    out[7] = (u8)(club < 32 ? club + 1 : 0);
}

static void close_seasons(u8 *b, Line *lines, u32 year, u32 weeks, u32 sb) {
    u8 *s = b + SEASONS_AT;
    u32 count = s[0] > RING ? RING : s[0], head = s[1] % RING;
    if (count && rd16(s + 16 + ((head + RING - 1) % RING) * SEASON_RECORD) == year) {
        head = (head + RING - 1) % RING;                       /* this season was already closed: rewrite it */
        count--;
    }
    u8 *r = s + 16 + head * SEASON_RECORD;
    zero(r, SEASON_RECORD);
    wr16(r, year);
    r[3] = (u8)weeks;
    u32 champion = 0xFF, runner = 0xFF, games = 0;
    for (u32 c = 0; c < 32; c++) {
        Line *L = &lines[c];
        u8 *e = r + 80 + c * 16;
        u32 place = place_of(lines, c);
        e[0] = (u8)L->w;
        e[1] = (u8)L->l;
        e[2] = (u8)L->t;
        e[3] = (u8)(L->result | (place == 1 ? 8 : 0) | (L->bye ? 16 : 0) | (place - 1) << 5 | 0x80);
        wr16(e + 4, L->pf > 0xFFFF ? 0xFFFF : L->pf);
        wr16(e + 6, L->pa > 0xFFFF ? 0xFFFF : L->pa);
        pack_coach(b, e + 8, TEAM_AT(c));
        if (L->result == 5)
            champion = c;
        if (L->result == 4)
            runner = c;
        if (L->result)
            games++;
    }
    u32 flags = 1;
    if (champion < 32 && runner < 32) {
        const u8 *cell = (const u8 *)(GRID + sb * 17 * 8);
        const u8 *score = (const u8 *)(SCORES + sb * 17 * 10);
        u32 hp = 0, ap = 0;
        for (u32 q = 0; q < 5; q++) {
            hp += score[q];
            ap += score[5 + q];
        }
        r[4] = (u8)(champion + 1);
        r[5] = (u8)(runner + 1);
        r[6] = (u8)(cell[1] == champion ? hp : ap);
        r[7] = (u8)(cell[1] == champion ? ap : hp);
        flags |= 2;
    }
    u32 user = team_index(COACHED());
    if (user < 32) {
        r[8] = (u8)(user + 1);
        flags |= 4;
    }
    r[2] = (u8)flags;
    r[9] = (u8)games;
    /* awards: MVP, OPOY, DPOY, OROY, DROY, comeback, coach of the year, Super Bowl MVP */
    award(b, r + 16 + 0 * 8, 0x5800);
    award(b, r + 16 + 1 * 8, 0x5810);
    award(b, r + 16 + 2 * 8, 0x5818);
    award(b, r + 16 + 3 * 8, 0x5820);
    award(b, r + 16 + 4 * 8, 0x5828);
    award(b, r + 16 + 5 * 8, 0x57F8);
    {   /* coach of the year: the slot holds {coach record, team} */
        u32 team = G(AWARDS + 0x580C), club = team_index(team);
        if (club < 32) {
            pack_coach(b, r + 16 + 6 * 8, TEAM_AT(club));
            r[16 + 6 * 8 + 7] = (u8)(club + 1);
        }
    }
    award(b, r + 16 + 7 * 8, 0x5888);
    s[0] = (u8)(count + 1 > RING ? RING : count + 1);
    s[1] = (u8)((head + 1) % RING);
    wr16(s + 2, year);
    u32 oldest = rd16(s + 16 + ((head + RING + 1 - s[0]) % RING) * SEASON_RECORD);
    wr16(s + 4, oldest ? oldest : year);
    s[6] = RING;
}

static void close_totals(u8 *b, const Line *lines, u32 year) {
    u8 *t = b + TOTALS_AT;
    if (!rd16(t))
        wr16(t, year);
    wr16(t + 2, rd16(t + 2) + 1);
    for (u32 c = 0; c < 32; c++) {
        const Line *L = &lines[c];
        u8 *e = t + 16 + c * 16;
        wr16(e, rd16(e) + L->w);
        wr16(e + 2, rd16(e + 2) + L->l);
        wr16(e + 4, rd16(e + 4) + L->t);
        if (L->result) e[6]++;
        if (place_of(lines, c) == 1) e[7]++;
        if (L->result >= 4) e[8]++;
        if (L->result == 5) e[9]++;
        e[10]++;
        if (L->w > L->l) e[11]++;
        /* playoff games: a team that lost in round r won r - 1 (minus the bye), a champion won every round */
        u32 played = L->result == 5 ? 4 - L->bye : L->result ? L->result - L->bye : 0;
        u32 lost = L->result && L->result < 5 ? 1 : 0;
        wr16(e + 12, rd16(e + 12) + (played > lost ? played - lost : 0));
        wr16(e + 14, rd16(e + 14) + lost);
    }
}

/* ---- leaders and the Hall of Fame: one pass over a player's history stream -------------------------------- */
/* history fields of the 10 leader categories: passing yards, TD, rushing yards, TD, receptions, receiving yards,
   TD, sacks (half), interceptions, tackles */
static const u8 leader_field[10] = {8, 9, 2, 3, 12, 13, 14, 19, 20, 18};
#define FIELD_GAMES 0u
#define FIELD_CLUB 87u

typedef struct {
    i32 club_total[10];      /* seasons with this club (field 87 = club + 1, and the current season) */
    i32 career[10];          /* every live regular-season word, folded rows included */
    u32 seasons, honors, sb, main_club;
} Career;

static void read_career(u32 p, u32 club, Career *c) {
    zero((u8 *)c, sizeof(Career));
    const volatile u32 *w = (const volatile u32 *)G(p + 0x2C);
    if ((u32)w < 0x10000 || (u32)w >= 0x08000000)
        return;
    u32 current = (G(p + 0x24) >> 8) & 31, club_of[32], weight_of[32], seen = 0;
    for (u32 s = 0; s < 32; s++) {
        club_of[s] = 0;
        weight_of[s] = 0;
    }
    for (u32 n = 0; n < 4096; n++) {                           /* first: which club each season slot belongs to */
        u32 word = w[n];
        if (!(word & 0x30000000) && ((word >> 16) & 0x7F) == FIELD_CLUB) {
            u32 slot = (word >> 23) & 31, val = word & 0xFFFF;
            if ((word & 0x40000000) && (val & 0x8000)) {       /* HP1b: folded row packs season count beside club */
                club_of[slot] = val & 0xFF;
                weight_of[slot] = (val >> 8) & 0x7F;
            } else {
                club_of[slot] = val;
                weight_of[slot] = 1;
            }
        }
        if (word & 0x80000000)
            break;
    }
    club_of[current] = club + 1;
    weight_of[current] = 1;
    for (u32 n = 0; n < 4096; n++) {
        u32 word = w[n], field = (word >> 16) & 0x7F, slot = (word >> 23) & 31;
        i32 value = (i32)(i16)(word & 0xFFFF);
        if (!(word & 0x30000000)) {
            for (u32 k = 0; k < 10; k++)
                if (field == leader_field[k]) {
                    c->career[k] += value;
                    if (!(word & 0x40000000) && club_of[slot] == club + 1)
                        c->club_total[k] += value;
                }
            if (field == FIELD_GAMES && value > 0 && !(word & 0x40000000) && !(seen & (1u << slot))) {
                seen |= 1u << slot;
                c->seasons++;
            }
            if (field >= 96 && field <= 104 && field != 101 && value > 0)
                c->honors += (u32)value;                       /* MVP, POY, ROY, SB MVP, Pro Bowl, All-Pro */
            if (field == 101 && value > 0)
                c->sb += (u32)value;
        }
        if (word & 0x80000000)
            break;
    }
    u32 most = 0;                                              /* the club of the most recorded seasons */
    c->main_club = club;
    for (u32 k = 0; k < 32; k++) {
        u32 n = 0;
        for (u32 s = 0; s < 32; s++)
            if (club_of[s] == k + 1)
                n += weight_of[s];
        if (n > most) {
            most = n;
            c->main_club = k;
        }
    }
}

/* insert (or update) a player in one top-N table, highest value first */
static void leader_insert(u8 *b, u8 *table, u32 depth, u32 p, u32 value, u32 index, u32 check, u32 new_flag) {
    if (!value)
        return;
    u32 at = depth;
    for (u32 r = 0; r < depth; r++) {                          /* already there (linked): drop the old entry */
        u8 *e = table + r * 16;
        if ((e[7] & 1) && rd16(e + 12) == index && rd16(e + 14) == check && index != 0xFFFF) {
            for (u32 j = r; j + 1 < depth; j++)
                copy(table + j * 16, table + (j + 1) * 16, 16);
            zero(table + (depth - 1) * 16, 16);
            break;
        }
    }
    for (u32 r = 0; r < depth; r++) {
        u8 *e = table + r * 16;
        if (!(e[7] & 1) || value > rd32(e + 8)) {
            at = r;
            break;
        }
    }
    if (at >= depth)
        return;
    for (u32 j = depth - 1; j > at; j--)
        copy(table + j * 16, table + (j - 1) * 16, 16);
    u8 *e = table + at * 16;
    zero(e, 16);
    pack_player(e, p);
    keep_player(b, e, p);
    e[7] = (u8)(1 | 4 | new_flag);
    wr32(e + 8, value);
    wr16(e + 12, index);
    wr16(e + 14, check);
}

/* the entry this player is linked to (flags out: its real-history bit), or 0 */
static const u8 *linked(const u8 *table, u32 depth, u32 index, u32 check) {
    for (u32 r = 0; r < depth; r++) {
        const u8 *e = table + r * 16;
        if ((e[7] & 1) && rd16(e + 12) == index && rd16(e + 14) == check && index != 0xFFFF)
            return e;
    }
    return 0;
}

/* a linked entry with a real career total adds what is new (a game, or a season) to it; anyone else takes the stream's
   total. A game's own line can be a tackle short of what the game writes into the season (seen in simulated games,
   12/22), so the sum of game lines is only used where it is higher: folded seasons no longer name their club.
   SPLIT marks a club's entry of a man who changed clubs in mid-season: his lines name one club for that whole season,
   so from then on his club totals only ever add. */
#define SPLIT 16u
static void leader_update(u8 *b, u8 *table, u32 depth, u32 p, i32 computed, i32 added, u32 index, u32 check, u32 split) {
    const u8 *e = linked(table, depth, index, check);
    i32 value = e ? (i32)rd32(e + 8) + added : computed;
    split |= e ? e[7] & SPLIT : 0;
    if (e && !(e[7] & (2 | SPLIT)) && computed > value)
        value = computed;
    if (value > 0)
        leader_insert(b, table, depth, p, (u32)value, index, check, (e && (e[7] & 2) ? 2 : 8) | split);
}

/* ---- records and leaders while a season is played (block 10) --------------------------------------------------- */
static const u8 leader_cat[10] = {0, 1, 3, 4, 5, 6, 7, 8, 9, 10};      /* leader category -> record category */

/* the entry of a player who changed clubs this season, or 0 */
static u8 *moved(u8 *b, u32 p, u32 index) {
    u8 *m = b + LIVE_AT + L_MOVERS;
    for (u32 k = 0; k < MOVERS; k++, m += MOVER)
        if (index < PLAYOFF_SLOTS && rd16(m) == index + 1 && m[3] == identity(p))
            return m;
    return 0;
}

/* the part of a season total made with the club he plays for now */
static i32 with_club(const u8 *before, u32 cat, i32 total) {
    return before ? total - (i32)rd16(before + 4 + cat * 2) : total;
}

/* He played this game for `club`: after a change of clubs, what he had before this game belongs to the others. */
static const u8 *follow_club(u8 *b, u32 p, u32 index, u32 club, const i32 *total, const i32 *game) {
    if (index >= PLAYOFF_SLOTS)
        return 0;
    u8 *at = b + LIVE_AT + L_CLUBS + index, *m = moved(b, p, index);
    if (*at == club + 1)
        return m;
    u32 known = *at;
    *at = (u8)(club + 1);
    if (!known && !m)
        return 0;                                              /* new in the league this season */
    for (u32 k = 0; known && known <= 32 && k < 10 && (hst_config.flags & 4); k++) {
        u8 *e = (u8 *)linked(b + LEADERS_AT + 16 + ((known - 1) * 10 + k) * 3 * 16, 3, index, rd16((const u8 *)(p + 6)));
        if (e)
            e[7] |= SPLIT;
    }
    for (u32 k = 0; !m && k < MOVERS; k++)
        if (!rd16(b + LIVE_AT + L_MOVERS + k * MOVER))
            m = b + LIVE_AT + L_MOVERS + k * MOVER;
    if (!m)
        return 0;
    wr16(m, index + 1);
    m[2] = (u8)(club + 1);
    m[3] = (u8)identity(p);
    for (u32 c = 0; c < 12; c++) {
        i32 had = total[c] - game[c];
        wr16(m + 4 + c * 2, had > 0 ? (u32)had : 0);
    }
    return m;
}

/* one player after a regular-season game: season to date and career, for his club and for the league */
static void live_player(u8 *b, u32 p, u32 club, const i32 *game, u32 year) {
    u32 index = player_index(p), check = rd16((const u8 *)(p + 6)), read = 0;
    i32 total[12];
    /* his first game for this club (signed, traded, back from the injured list): he enters with everything he has */
    u32 fresh = index < PLAYOFF_SLOTS && b[LIVE_AT + L_CLUBS + index] != club + 1;
    /* tackles are always read: a cornerback gets some straight into the season (nfl2k5_sim_cb_tackles), also in a game
       whose own line shows him none */
    for (u32 c = 0; c < 12; c++)
        total[c] = game[c] || fresh || c == TACKLES
                 ? STAT(p, season_field[c]) : 0;
    const u8 *before = follow_club(b, p, index, club, total, game);
    Career career;
    for (u32 c = 0; c < 12; c++)
        if ((game[c] || (c == TACKLES && total[c])) && (hst_config.flags & 1))
            season_marks(b, p, club, c, with_club(before, c, total[c]), total[c], year);
    for (u32 k = 0; k < 10 && (hst_config.flags & 4); k++) {
        u32 c = leader_cat[k];
        if (!game[c] && !fresh && !(c == TACKLES && total[c]))
            continue;
        if (!read) {
            read_career(p, club, &career);
            read = 1;
        }
        leader_update(b, b + LEADERS_AT + 16 + (club * 10 + k) * 3 * 16, 3, p,
                      career.club_total[k] - (total[c] - with_club(before, c, total[c])), game[c], index, check,
                      before ? SPLIT : 0);
        leader_update(b, b + LEADERS_AT + LEAGUE_LEADERS + k * 5 * 16, 5, p, career.career[k], game[c], index, check, 0);
    }
}

/* A franchise begun before this history: the finished seasons since its first year that the players' own lines still
   show one by one (folded career rows say nothing about a single season). A line without a club counts for the league. */
static void earlier_seasons(u8 *b, u32 p, u32 year) {
    const volatile u32 *w = (const volatile u32 *)G(p + 0x2C);
    if ((u32)w < 0x10000 || (u32)w >= 0x08000000)
        return;
    u32 current = (G(p + 0x24) >> 8) & 31, elapsed = G(SEASONS), club_of[32];
    for (u32 s = 0; s < 32; s++)
        club_of[s] = 0;
    for (u32 pass = 0; pass < 2; pass++)
        for (u32 n = 0; n < 4096; n++) {
            u32 word = w[n], field = (word >> 16) & 0x7F, slot = (word >> 23) & 31;
            if (!(word & 0x70000000) && slot < current && current - slot <= elapsed) {
                if (!pass && field == FIELD_CLUB)
                    club_of[slot] = word & 0xFFFF;
                for (u32 c = 0; pass && c < 12; c++)
                    if (field == season_field[c]) {
                        i32 value = (i32)(i16)(word & 0xFFFF);
                        season_marks(b, p, club_of[slot] - 1, c, value, value, year - (current - slot));
                    }
            }
            if (word & 0x80000000)
                break;
        }
}

/* the first look at a season: nobody has changed clubs yet; once per franchise the past is put in order */
static void new_season(u8 *b, u32 year, u32 weeks) {
    u8 *x = b + LIVE_AT;
    wr16(x, year);
    zero(x + L_CLUBS, L_MOVERS - L_CLUBS + MOVERS * MOVER);
    if (x[2] & 1)
        return;
    x[2] |= 1;
    if (!(hst_config.flags & 1))
        return;
    for (u32 k = 0; k < 33 * 12; k++) {                        /* playoff games an earlier build mixed in */
        u8 *e = b + RECORDS_AT + 16 + k * 24;
        if (e[10] && (e[11] & 31) > weeks) {
            copy(x + L_PLAYOFF + k * 12, e, 12);
            zero(e, 12);
        }
    }
    if (!G(SEASONS))
        return;
    for (u32 i = 0; i < 32 && i < TEAM_COUNT(); i++) {
        u32 team = TEAM_AT(i), guard = 0;
        for (u32 p = team ? TEAM_FIRST(team) : 0; p && guard < 128; p = TEAM_NEXT(team, p), guard++)
            if (good_player(p))
                earlier_seasons(b, p, year);
    }
}

/* ---- the Hall of Fame (job j6-hof's rule, hof_rules.inc) ------------------------------------------------------ */
/* history field -> HofCareer member (as int index: 0 is the group); field 103 (Pro Bowl) only feeds the honors byte */
static const u8 hof_field[24][2] = {
    {0, 1}, {96, 2}, {97, 3}, {98, 4}, {99, 5}, {100, 6}, {101, 7}, {102, 8}, {104, 9}, {105, 10}, {9, 11}, {3, 12},
    {2, 13}, {12, 14}, {13, 15}, {14, 16}, {19, 17}, {20, 18}, {61, 19}, {63, 19}, {65, 19}, {67, 19}, {120, 20},
    {121, 21}};
typedef char hof_career_is_22_ints[sizeof(HofCareer) == 22 * sizeof(int) ? 1 : -1];

/* j6's career_from_words over the player's stream: live regular-season words (folded rows included, deleted and
   postseason words skipped); fields 2 and 13 are signed. Returns the Pro Bowl sum. */
static i32 hof_fill(u32 p, HofCareer *h) {
    i32 *v = (i32 *)h, pro_bowl = 0;
    zero((u8 *)h, sizeof(HofCareer));
    h->group = hof_group_of(B(p + 0x35));
    const volatile u32 *w = (const volatile u32 *)G(p + 0x2C);
    if ((u32)w < 0x10000 || (u32)w >= 0x08000000)
        return 0;
    for (u32 n = 0; n < 4096; n++) {
        u32 word = w[n], field = (word >> 16) & 0x7F;
        if (!(word & 0x30000000)) {
            i32 value = field == 2 || field == 13 ? (i32)(i16)(word & 0xFFFF) : (i32)(word & 0xFFFF);
            if (field == 103)
                pro_bowl += value;
            for (u32 k = 0; k < 24; k++)
                if (hof_field[k][0] == field)
                    v[hof_field[k][1]] += value;
        }
        if (word & 0x80000000)
            break;
    }
    return pro_bowl;
}

static u32 positive(i32 v) { return v > 0 ? (u32)v : 0; }

static u8 *candidate(u8 *hall, u32 k) { return hall + CANDIDATES_AT + k * 24; }

/* the footer's 64 candidate slots as j6's table (slots at or past the high-water mark hall[1] are empty) */
static void hall_slots(u8 *hall, HofSlot *t) {
    u32 used = hall[1] > 64 ? 64 : hall[1];
    for (u32 k = 0; k < 64; k++) {
        const u8 *e = candidate(hall, k);
        t[k].valid = k < used && (e[13] & 1);
        t[k].score = rd16(e + 10);
        t[k].honors = e[20];
        t[k].seasons = e[12];
        t[k].retired = rd16(e + 8);
    }
}

static void hall_top(u8 *hall, const HofSlot *t) {             /* the high-water mark; empty slots past it zeroed */
    u32 top = 0;
    for (u32 k = 0; k < 64; k++)
        if (t[k].valid)
            top = k + 1;
    for (u32 k = top; k < 64; k++)
        zero(candidate(hall, k), 24);
    hall[1] = (u8)top;
}

/* a retiree of this season: scored once (j6's hof_score, plus the playoff counters) and put on the table (hof_admit) */
static void admit_retiree(u8 *b, u32 p, const Career *career, u32 year) {
    HofCareer h;
    i32 pro_bowl = hof_fill(p, &h);
    if (h.group > 9)
        return;
    const u8 *c = counters(b, p, 0);
    if (c) {
        h.super_bowl_loss += *c & 15;
        h.playoff_wins += *c >> 4;
    }
    u32 score = hof_score(&h), honors = positive(h.mvp) + positive(h.opoy) + positive(h.dpoy) + positive(h.all_pro) +
                                        positive(pro_bowl);
    if (score < HOF_FLOOR)
        return;
    u8 *hall = b + HALL_AT, person[7];
    HofSlot t[64], s;
    hall_slots(hall, t);
    pack_player(person, p);
    for (u32 k = 0; k < 64; k++) {                             /* the same man, flagged at this or the last close */
        const u8 *e = candidate(hall, k);
        u32 same = t[k].valid && t[k].retired + 1 >= year;
        for (u32 j = 0; j < 7; j++)
            same &= e[j] == person[j];
        if (same)
            return;
    }
    s.valid = 1;
    s.score = score;
    s.honors = honors > 255 ? 255 : honors;
    s.seasons = career->seasons > 255 ? 255 : career->seasons;
    s.retired = year;
    if (!hof_admit(t, &s))
        return;
    for (u32 k = 0; k < 64; k++)
        if (t[k].valid && t[k].score == s.score && t[k].honors == s.honors && t[k].seasons == s.seasons &&
            t[k].retired == s.retired) {                       /* hof_admit refuses a second slot with these numbers */
            u8 *e = candidate(hall, k);
            zero(e, 24);
            pack_player(e, p);
            keep_player(b, e, p);
            e[7] = (u8)(career->main_club + 1);
            wr16(e + 8, year);
            wr16(e + 10, score);
            e[12] = (u8)s.seasons;
            e[13] = 1;
            u32 pos = B(p + 0x35), k1, k2, k3 = 0;
            if (pos == 0) { k1 = (u32)career->career[1]; k2 = (u32)career->career[0] / 1000; }
            else if (pos == 7 || pos == 8) { k1 = (u32)career->career[2]; k2 = (u32)career->career[3]; k3 = (u32)career->career[4]; }
            else if (pos == 3 || pos == 9) { k1 = (u32)career->career[4]; k2 = (u32)career->career[5]; k3 = (u32)career->career[6]; }
            else { k1 = (u32)career->career[9]; k2 = (u32)career->career[7]; k3 = (u32)career->career[8]; }
            wr16(e + 14, k1 > 0xFFFF ? 0xFFFF : k1);
            wr16(e + 16, k2 > 0xFFFF ? 0xFFFF : k2);
            wr16(e + 18, k3 > 0xFFFF ? 0xFFFF : k3);
            e[20] = (u8)s.honors;
            e[21] = (u8)(positive(h.super_bowl) > 255 ? 255 : positive(h.super_bowl));
            if (k + 1 > hall[1])
                hall[1] = (u8)(k + 1);
            return;
        }
}

/* One pass over every club's players. add: the leaders take the whole season so far (a season's first game, or a close
   no game was seen of); closing: retirees become Hall of Fame candidates. The season records are always checked. */
static void all_players(u8 *b, u32 year, u32 add, u32 closing) {
    u32 teams = TEAM_COUNT();
    if (teams > 32)
        teams = 32;
    for (u32 i = 0; i < teams; i++) {
        u32 team = TEAM_AT(i), guard = 0;
        if (!team)
            continue;
        for (u32 p = TEAM_FIRST(team); p && guard < 128; p = TEAM_NEXT(team, p), guard++) {
            if (!good_player(p))
                continue;
            u32 index = player_index(p), check = rd16((const u8 *)(p + 6));
            i32 season[12], none[12];
            for (u32 c = 0; c < 12; c++) {
                season[c] = STAT(p, season_field[c]);
                none[c] = 0;
            }
            /* at the close: a man who came after the last game brings nothing of this season to his new club */
            const u8 *before = follow_club(b, p, index, i, season, none);
            for (u32 c = 0; c < 12; c++) {
                if ((hst_config.flags & 1) && season[c] > 0)
                    season_marks(b, p, i, c, with_club(before, c, season[c]), season[c], year);
            }
            u32 hall = closing && (hst_config.flags & 8) && (B(p + 8) & 8);
            add = hst_config.flags & 4 ? add : 0;
            if (!add && !hall)
                continue;
            Career career;
            read_career(p, i, &career);
            for (u32 k = 0; add && k < 10; k++) {
                u32 c = leader_cat[k];
                i32 club = with_club(before, c, season[c]);
                leader_update(b, b + LEADERS_AT + 16 + (i * 10 + k) * 3 * 16, 3, p,
                              career.club_total[k] - (season[c] - club), club, index, check, before ? SPLIT : 0);
                leader_update(b, b + LEADERS_AT + LEAGUE_LEADERS + k * 5 * 16, 5, p, career.career[k], season[c],
                              index, check, 0);
            }
            /* a retiree becomes a Hall of Fame candidate (after this season's class: j6's order) */
            if (hall)
                admit_retiree(b, p, &career, year);
        }
    }
}

/* the real retirees (nfl2k5_hof_candidates_2026.json) whose last names are longer than an entry's nine letters */
static const struct { u16 first[2], last[16]; u8 position; } long_seed[] = {{u"R", u"GRONKOWSKI", 9}, {u"B", u"ROETHLISBERGER", 0}};
/* the class of season `year` (named year + 1): j6's hof_select, inducted in its order; then the candidates past their
   window leave. This season's retirees join after it (close_players). */
static void close_hall(u8 *b, u32 year) {
    u8 *hall = b + HALL_AT;
    u32 klass = year + 1;
    if (rd16(hall + 2) == klass)
        return;                                                /* this season's class is already in */
    HofSlot t[64];
    int chosen[HOF_MAX_CLASS > HOF_MIN_CLASS ? HOF_MAX_CLASS : HOF_MIN_CLASS];
    hall_slots(hall, t);
    if (!(hall[4] & 1) && hst_config.seeds && hst_config.seed_count && year >= hst_config.seed_year) {
        /* the first close of a seeded build: the real retirees join the table (hof_admit), then this class */
        const u8 *seed = (const u8 *)hst_config.seeds;
        for (u32 i = 0; i < hst_config.seed_count && i < 64; i++, seed += 24) {
            HofSlot s;
            s.valid = seed[13] & 1;
            s.score = rd16(seed + 10);
            s.honors = seed[20];
            s.seasons = seed[12];
            s.retired = rd16(seed + 8);
            if (!s.valid || !hof_admit(t, &s))
                continue;
            for (u32 k = 0; k < sizeof long_seed / sizeof *long_seed; k++) {      /* an entry holds nine letters */
                u8 person[7];
                pack_name(person, long_seed[k].first, long_seed[k].last, long_seed[k].position);
                if (same7(person, seed))
                    keep_name(b, seed, long_seed[k].last);
            }
            for (u32 k = 0; k < 64; k++)
                if (t[k].valid && t[k].score == s.score && t[k].honors == s.honors && t[k].seasons == s.seasons &&
                    t[k].retired == s.retired)
                    copy(candidate(hall, k), seed, 24);
        }
        hall[4] |= 1;
    }
    int n = hof_select(t, year, chosen);
    for (int i = 0; i < n; i++) {
        u8 *e = candidate(hall, (u32)chosen[i]);
        if (hall[0] < 192) {
            u8 *in = hall + 16 + hall[0] * 16;
            zero(in, 16);
            copy(in, e, 8);                                    /* person + main club */
            wr16(in + 8, klass);
            wr16(in + 10, rd16(e + 8));
            in[12] = (u8)(1 | (e[13] & 2) | 4);
            in[13] = e[12];
            wr16(in + 14, rd16(e + 10));
            hall[0]++;
        }
        zero(e, 24);
        t[chosen[i]].valid = 0;
    }
    for (u32 k = 0; k < 64; k++)
        if (t[k].valid && year >= t[k].retired + HOF_WAIT + HOF_WINDOW) {
            zero(candidate(hall, k), 24);
            t[k].valid = 0;
        }
    hall_top(hall, t);
    wr16(hall + 2, klass);
}

/* every player of the club that lost the Super Bowl: one more Super Bowl lost (once per season) */
static void count_super_bowl_loss(u8 *b, const Line *lines, u32 year) {
    u8 *h = b + PLAYOFFS_AT;
    if (rd16(h + 2) == year)
        return;
    for (u32 c = 0; c < 32; c++) {
        u32 team = lines[c].result == 4 ? TEAM_AT(c) : 0, guard = 0;
        for (u32 p = team ? TEAM_FIRST(team) : 0; p && guard < 128; p = TEAM_NEXT(team, p), guard++)
            if (good_player(p))
                count_up(b, p, 0);
    }
    wr16(h + 2, year);
}

void FC history_season_close(void) {
    if (G(LEAGUE_MODE) != 2)
        return;
    u32 weeks = B(WEEKS_VA), sb = B(SB_ROW_IMM);
    if (weeks < 1 || weeks > 18 || sb < weeks || sb > 21)
        return;
    u8 *b = body(1);
    if (!b)
        return;
    u32 year = season_year();
    if (year < 1901 || year > 2155) {
        info_error(b, 1);
        return;
    }
    Line lines[32];
    tally_season(lines, weeks, sb);
    close_seasons(b, lines, year, weeks, sb);
    close_totals(b, lines, year);
    if (hst_config.flags & 8) {
        count_super_bowl_loss(b, lines, year);
        close_hall(b, year);
    }
    u32 saved = G(CLASS), add = rd16(b + LIVE_AT) != year;
    CLASS_SET(0);
    if (add)
        new_season(b, year, weeks);
    all_players(b, year, add, 1);
    CLASS_SET(saved);
    info_add(b, 0x20);
}

/* ---- the Hall of Fame Game ---------------------------------------------------------------------------------- */
/* The game copies the same preseason table every year, so week 0, its only week with a single game, always had the real
   2026 pair. After the first season that game goes to two clubs of the class just elected (each man's main club, a club
   counts once): any two of them, the only one and any other club, or, without a class, any two clubs. Not last year's pair
   and nobody a club meets again in weeks 1 to 3, as far as there is a choice. The rest of the table stays, so no club
   plays twice in a week and only these two have a fourth game. Nobody is at home there; the club with fewer home games
   takes the home side. Hall block +8 u32: this year's pair as two bits, club 0 is bit 0 (0: no draw yet, last year's is
   the table's own). */
static u32 pair_of(const u8 *cell) { return 1u << (cell[1] & 31) | 1u << (cell[2] & 31); }

void FC hall_game(void) {
    u8 *cell = (u8 *)GRID, *b;
    if (G(LEAGUE_MODE) != 2 || !G(SEASONS) || cell[0] == 7 || cell[8] != 7 || !(b = body(1)))
        return;
    u8 *hall = b + HALL_AT;
    volatile u32 *drawn = (volatile u32 *)(hall + 8);
    u32 last = *drawn, clubs = 0, least = 4, n = 0;
    if (!last)
        last = pair_of(cell);
    for (u32 i = 0; i < hall[0]; i++) {
        const u8 *e = hall + 16 + i * 16;
        if (e[7] && rd16(e + 8) == season_year())
            clubs |= 1u << ((e[7] - 1) & 31);
    }
    for (u32 i = 0; i < 32 * 32; i++) {
        u32 one = i >> 5, two = i & 31, pair = 1u << one | 1u << two, in = pair & clubs, fault = pair == last ? 2 : 0;
        i32 more = 0;                                          /* home games of the one, less those of the other */
        if (one >= two || (in != pair && in != clubs))         /* both of the class, or all the clubs it has (one, none) */
            continue;
        for (const u8 *q = cell + 17 * 8; q < cell + 4 * 17 * 8; q += 8)
            if (q[0] != 7) {
                more += (q[1] == one) - (q[1] == two);
                if (pair_of(q) == pair)
                    fault |= 1;
            }
        if (fault > least)
            continue;
        if (fault < least)
            n = 0;
        least = fault;
        if (RANDOM % ++n)                                      /* the n-th of equals takes the place in one of n draws */
            continue;
        cell[1] = (u8)(more > 0 ? two : one);
        cell[2] = (u8)(more > 0 ? one : two);
    }
    *drawn = pair_of(cell);
}

/* nonzero when this is the first game seen of a season: every player's season so far was read, this game included */
static u32 live_season(u8 *b, u32 year, u32 weeks) {
    if (rd16(b + LIVE_AT) == year)
        return 0;
    new_season(b, year, weeks);
    all_players(b, year, 1, 0);
    return 1;
}

/* kind: 2 played by a user, 4 simulated */
void FC history_game(u32 kind) {
    if (G(LEAGUE_MODE) != 2)
        return;
    u32 stage = G(STAGE), row = G(WEEK), slot = G(CELL);
    if ((stage != 8 && stage != 9) || row >= 22 || slot >= 17)
        return;
    u32 sb = B(SB_ROW_IMM);
    if (row > sb)                                              /* the Pro Bowl is not recorded */
        return;
    const u8 *cell = (const u8 *)(GRID + (row * 17 + slot) * 8);
    u32 home = cell[1], away = cell[2];
    /* the schedule entry's type byte says nothing here: a played game is marked 3 (over) just before FUN_001356C0, but a
       simulated one only after FUN_001356D0 has returned (seen in the running game, 12/22). So a simulated game that
       is already marked was counted before and is not counted again */
    if (home >= 32 || away >= 32 || home == away || (kind == 4 && cell[0] == 3))
        return;
    u8 *b = body(1);
    if (!b)
        return;
    u32 year = season_year(), weeks = B(WEEKS_VA), counted = 1, saved = G(CLASS);
    CLASS_SET(0);
    if (hst_config.flags & 5)
        counted = live_season(b, year, weeks);                 /* a season's first game: everyone was just read */
    for (u32 side = 0; side < 2; side++) {
        u32 obj = side ? CLUB1 : CLUB0, base = side ? NODES1 : NODES0, count = B(obj + 0x11C);
        u32 club = side ? away : home;
        for (u32 k = 1; k <= count && k <= 70; k++) {
            u32 node = base + k * 0x54, p = ROSTER_OF(node);
            i32 v[12];
            if (!good_player(p))
                continue;
            for (u32 c = 0; c < 12; c++) {
                v[c] = c == 10 ? tackles_of(node) : to_int(PLAYER_READ(node, game_sel[c], 0));
                if (hst_config.flags & 1)
                    consider_record(b, club, c, v[c], p, year, row + 1, row >= weeks);
            }
            /* everyone, also without a number: a man new to the club counts from his first game there, and the season may
               have given him tackles the game's line does not show */
            if (!counted && row < weeks)
                live_player(b, p, club, v, year);
        }
    }
    CLASS_SET(saved);
    if (hst_config.flags & 2) {
        u32 user = team_index(COACHED());
        if (user == home || user == away)
            box_capture(b, kind == 2, row, slot, home, away, user == away, year);
    }
    if (hst_config.flags & 8)
        count_playoff_win(b, row, slot, sb, year);
    info_add(b, 0x1C);
}
