/* Compensatory draft picks (WISH W1, s47comp_picks). EXPERIMENTAL.
 *
 * Freestanding i386 code compiled to fixed RX page 0x1546000 (s47comp_picks).
 * ALL mutable runtime state and scratch arrays live on the dedicated RW data
 * page 0x1547000 (s47comp_picks_state) via comp_config.state (strict W^X:
 * zero writes ever target the 4 KiB code page).
 *
 * Save persistence: packs a magic/version/flag/Adler-32 header + up to 36
 * (year, round, owner) comp picks + up to 256 in-flight departing UFA origins
 * into the unused upper 3 bytes (bytes 1..3) of the 448 u32 entries in
 * FRONT_OFFICE_BLOCK + F_ORDERS (0x0000..0x06FF). Byte 0 of every entry stays
 * the untouched retail owner byte (0..31). Zero save size change; saves without
 * W1 have bytes 1..3 == 0 and behave identically to retail; W1 saves load
 * cleanly on non-W1 builds with retail picks intact.
 */

typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef unsigned char u8;

#define FC __attribute__((fastcall))
#define G32(a) (*(volatile u32 *)(a))

/* ---- retail game routines & globals --------------------------------------- */
#define CLUB_AT     ((u8 *(FC *)(u32))0x000C4C50)
#define CLUB_COUNT  ((u32 (*)(void))0x000C4BE0)
#define MODE_GET    ((u32 (*)(void))0x000C4B80)
#define RATING_GET  ((float (FC *)(u8 *, u32))0x00246D80)

#define LEAGUE_ROOT 0x00B72918u
#define YEAR_INDEX  0x00E576B8u   /* u32 franchise year index (0 = base season) */
#define SALARY_CAP  0x00E3C278u   /* u32 salary cap in game $1,000 units */
#define DRAFT_PICK  0x00E3C0A4u   /* u32 current pick in round (0..31 regular, 32.. comp) */
#define DRAFT_ROUND 0x00E3C0A8u   /* u32 current round (0..6; >= 7 draft over) */
#define BANK0_VA    0x00E3C0B4u   /* 224-byte bank 0 (7 rounds x 32 clubs) */

#define TEAM_COUNT_OFF 0x11Cu
#define TEAM_SLOTS     65u
#define CLUBS          32u
#define ROUNDS         7u
#define COMP_MIN_ROUND 2u         /* 0-based round 2 = Round 3 (NFL cap: never Rd 1-2) */

/* ---- W1 constants & NFL compensatory pick caps ---------------------------- */
#define COMP_RT_MAGIC     0x534B5043u  /* "CPKS" in RAM */
#define COMP_SAVE_MAGIC   0x314B5043u  /* "CPK1" in save stream */
#define COMP_SAVE_VER     1u

#define COMP_FLAG_ENABLED     1u
#define COMP_FLAG_FA_TRACKING 2u
#define COMP_FLAG_AWARDED     4u

#define MAX_COMP_PICKS  36u       /* table capacity (league award cap = 32) */
#define MAX_AWARD_TOTAL 32u       /* real NFL CFA league-wide cap per draft */
#define MAX_PER_CLUB    4u        /* real NFL hard cap per club per draft */
#define MAX_PER_ROUND   10u       /* max comp picks in a single round (pick 32..41) */
#define MAX_UFAS        256u      /* tracked expiring UFAs across one offseason */
#define MAX_CLUB_MOVES  12u       /* max tracked qualifying losses/gains per club */
#define MAX_CANDS       128u      /* max surviving net losses before league-wide cap */
#define F_ORDERS_CELLS  448u      /* 14 x 32 dwords = 1,344 upper bytes */

/* APY thresholds in basis points of the league salary cap (100 bps = 1.00% of cap).
 * Scaling by [0xE3C278] keeps awards invariant across 6.5%/yr cap growth and across
 * both economy (1:4 dollars, 2026 cap = 75,300) and non-economy builds.
 * Calibrated on 2-root x 4-season (6-draft) Unicorn franchise panels so qualifying
 * UFAs stay strictly above the ~30-35 bps vet minimum while yielding realistic
 * multi-year NFL comp-pick volumes (~20-30/yr) across Rounds 3-7. */
#define COMP_MIN_BPS    42u       /* >= 0.42% of cap (~$1.26M/yr at $301.2M cap) -> Rd 7 */
#define COMP_R6_BPS     75u       /* >= 0.75% (~$2.26M/yr)  -> Rd 6 */
#define COMP_R5_BPS     140u      /* >= 1.40% (~$4.22M/yr)  -> Rd 5 */
#define COMP_R4_BPS     240u      /* >= 2.40% (~$7.23M/yr)  -> Rd 4 */
#define COMP_R3_BPS     420u      /* >= 4.20% (~$12.65M/yr) -> Rd 3 */

struct comp_pick {
    u16 year;
    u8  round;   /* 2..6 (display Rounds 3..7) */
    u8  owner;   /* 0..31 (non-tradable) */
};

struct ufa_origin {
    u16 player_idx;
    u8  former_club;
    u8  rating_q; /* quantized overall 0..255 for priority tiebreaking */
};

struct comp_cand {
    u16 score;   /* APY in bps of cap */
    u8  club;    /* 0..31 */
    u8  rating_q;
};

/* Lives ENTIRELY on dedicated RW data page 0x1547000 (s47comp_picks_state). */
struct comp_state {
    u32 magic;
    u8  flags;
    u8  pick_count;
    u16 award_year;
    u8  round_counts[ROUNDS];
    u8  pad0;
    u8  round_owners[ROUNDS][MAX_PER_ROUND];
    u8  pad1[2];
    struct comp_pick picks[MAX_COMP_PICKS];
    u16 ufa_count;
    u16 last_computed_year;
    u32 total_awarded_lifetime;
    u32 last_cfa_losses;
    u32 last_cfa_gains;
    u32 loads_extended;
    u32 loads_legacy;
    u32 saves;
    struct ufa_origin ufas[MAX_UFAS];
    /* Scratch buffers for FA computation (zeroed before use) */
    u16 loss_score[CLUBS][MAX_CLUB_MOVES];
    u8  loss_rating[CLUBS][MAX_CLUB_MOVES];
    u8  loss_cnt[CLUBS];
    u16 gain_score[CLUBS][MAX_CLUB_MOVES];
    u8  gain_cnt[CLUBS];
    struct comp_cand cands[MAX_CANDS];
};

/* Compile-time guard: entire runtime state must fit inside one 4 KiB data page. */
typedef char _assert_state_fits_page[(sizeof(struct comp_state) <= 4096u) ? 1 : -1];

struct comp_config_t {
    u32 magic;
    u32 version;
    struct comp_state *state;
    u32 flags;
};

extern const struct comp_config_t comp_config;
#define S (comp_config.state)

static void mem_zero(void *dst, u32 n) {
    u8 *p = (u8 *)dst;
    for (u32 i = 0; i < n; i++) p[i] = 0;
}

static void state_clear_resolved(struct comp_state *st) {
    for (u32 r = 0; r < ROUNDS; r++) {
        st->round_counts[r] = 0;
        for (u32 i = 0; i < MAX_PER_ROUND; i++) st->round_owners[r][i] = 0;
    }
}

static void state_reset(struct comp_state *st) {
    mem_zero(st, sizeof(*st));
    st->magic = COMP_RT_MAGIC;
    st->flags = COMP_FLAG_ENABLED;
}

static struct comp_state *state_ensure(void) {
    struct comp_state *st = S;
    if (!st) return 0;
    if (st->magic != COMP_RT_MAGIC) state_reset(st);
    return st;
}

static u16 current_year(void) {
    return (u16)(G32(YEAR_INDEX) & 0xFFFFu);
}

/* Resolve the canonical (year, round, owner) side table for ``year`` into
 * per-round draft-start slots (round_counts[2..6] and round_owners[2..6][..]).
 * Enforces NFL caps: rounds 3..7 only, <= 4 per club, <= MAX_PER_ROUND per round. */
static void resolve_draft_order(struct comp_state *st, u16 year) {
    u8 club_cnt[CLUBS];
    state_clear_resolved(st);
    if (!(st->flags & COMP_FLAG_ENABLED)) return;
    for (u32 c = 0; c < CLUBS; c++) club_cnt[c] = 0;
    u32 n = st->pick_count;
    if (n > MAX_COMP_PICKS) n = MAX_COMP_PICKS;
    for (u32 i = 0; i < n; i++) {
        const struct comp_pick *pk = &st->picks[i];
        if (pk->year != year) continue;
        if (pk->round < COMP_MIN_ROUND || pk->round >= ROUNDS) continue;
        if (pk->owner >= CLUBS) continue;
        if (club_cnt[pk->owner] >= MAX_PER_CLUB) continue;
        u32 r = pk->round;
        while (r < ROUNDS && st->round_counts[r] >= MAX_PER_ROUND) r++;
        if (r >= ROUNDS) continue;
        st->round_owners[r][st->round_counts[r]] = pk->owner;
        st->round_counts[r]++;
        club_cnt[pk->owner]++;
    }
}

/* ---- Draft execution queries (called from stubs.S) ------------------------ */

u32 FC comp_round_count(u32 round) {
    struct comp_state *st = S;
    if (!st || st->magic != COMP_RT_MAGIC) return 0;
    if (!(st->flags & COMP_FLAG_ENABLED)) return 0;
    if (round < COMP_MIN_ROUND || round >= ROUNDS) return 0;
    u32 c = st->round_counts[round];
    return c <= MAX_PER_ROUND ? c : MAX_PER_ROUND;
}

u32 FC comp_owner_for(u32 round, u32 pick) {
    struct comp_state *st = S;
    if (st && st->magic == COMP_RT_MAGIC && (st->flags & COMP_FLAG_ENABLED) &&
        round >= COMP_MIN_ROUND && round < ROUNDS && pick >= CLUBS) {
        u32 slot = pick - CLUBS;
        if (slot < st->round_counts[round] && slot < MAX_PER_ROUND) {
            u32 owner = st->round_owners[round][slot];
            if (owner < CLUBS) return owner;
        }
    }
    /* Safe fallback: retail BANK0 lookup */
    if (round < ROUNDS && pick < CLUBS) return *(const u8 *)(BANK0_VA + round * CLUBS + pick);
    return *(const u8 *)BANK0_VA;
}

/* ---- New franchise hook (0x13EF93) ---------------------------------------- */

void comp_on_new_franchise(void) {
    struct comp_state *st = S;
    if (!st) return;
    state_reset(st);
}

/* ---- Stage 2 Re-signings end hook (0x323720): capture expiring UFAs ------- */

static u32 player_index_of(const u8 *p, const u8 *table, u32 players) {
    u32 p_addr = (u32)p;
    u32 t_addr = (u32)table;
    if (p_addr < t_addr) return 0xFFFFu;
    u32 diff = p_addr - t_addr;
    if (diff % 0x54u) return 0xFFFFu;
    u32 idx = diff / 0x54u;
    return idx < players ? idx : 0xFFFFu;
}

static u8 rating_quantized(u8 *p) {
    i32 q = (i32)(RATING_GET(p, 0) * 255.0f);
    if (q < 0) return 0;
    return q > 255 ? 255u : (u8)q;
}

void comp_capture_ufas(void) {
    if (MODE_GET() != 2u) return;
    struct comp_state *st = state_ensure();
    if (!st || !(st->flags & COMP_FLAG_ENABLED)) return;

    u8 *root = (u8 *)G32(LEAGUE_ROOT);
    if (!root) return;
    u32 players = *(const u32 *)root;
    u8 *table = *(u8 *const *)(root + 4);
    if (!table || !players) return;

    st->ufa_count = 0;
    u32 n_clubs = CLUB_COUNT();
    if (n_clubs > CLUBS) n_clubs = CLUBS;

    for (u32 c = 0; c < n_clubs; c++) {
        u8 *club = CLUB_AT(c);
        if (!club) continue;
        u32 cnt = club[TEAM_COUNT_OFF];
        if (cnt > TEAM_SLOTS) cnt = TEAM_SLOTS;
        u8 *const *roster = (u8 *const *)club;
        for (u32 i = 0; i < cnt; i++) {
            u8 *p = roster[i];
            if (!p) continue;
            /* Only players whose contract EXPIRED (0 years remaining) qualify as CFAs.
             * Cut players still had years remaining before termination. */
            if ((p[0x24] & 0x0Fu) != 0u) continue;
            u32 idx = player_index_of(p, table, players);
            if (idx >= 0xFFFFu) continue;
            u8 rq = rating_quantized(p);
            if (st->ufa_count < MAX_UFAS) {
                st->ufas[st->ufa_count].player_idx = (u16)idx;
                st->ufas[st->ufa_count].former_club = (u8)c;
                st->ufas[st->ufa_count].rating_q = rq;
                st->ufa_count++;
            } else {
                /* Table full: replace the lowest-rated tracked UFA if this one is better. */
                u32 worst = 0;
                for (u32 k = 1; k < MAX_UFAS; k++) {
                    if (st->ufas[k].rating_q < st->ufas[worst].rating_q) worst = k;
                }
                if (rq > st->ufas[worst].rating_q) {
                    st->ufas[worst].player_idx = (u16)idx;
                    st->ufas[worst].former_club = (u8)c;
                    st->ufas[worst].rating_q = rq;
                }
            }
        }
    }
    st->flags |= COMP_FLAG_FA_TRACKING;
}

/* ---- Stage 4 -> Stage 5 Draft Start (0x2484E9): award & resolve comp picks - */

static u32 round_for_bps(u32 bps) {
    if (bps >= COMP_R3_BPS) return 2u; /* Round 3 */
    if (bps >= COMP_R4_BPS) return 3u; /* Round 4 */
    if (bps >= COMP_R5_BPS) return 4u; /* Round 5 */
    if (bps >= COMP_R6_BPS) return 5u; /* Round 6 */
    return 6u;                         /* Round 7 */
}

static void insert_move_desc(u16 *scores, u8 *ratings, u8 *cnt, u16 score, u8 rq) {
    u32 n = *cnt;
    u32 pos = n;
    for (u32 i = 0; i < n; i++) {
        if (score > scores[i] || (score == scores[i] && ratings && rq > ratings[i])) {
            pos = i;
            break;
        }
    }
    if (pos >= MAX_CLUB_MOVES) return;
    u32 limit = (n < MAX_CLUB_MOVES) ? n : (MAX_CLUB_MOVES - 1u);
    for (u32 j = limit; j > pos; j--) {
        scores[j] = scores[j - 1u];
        if (ratings) ratings[j] = ratings[j - 1u];
    }
    scores[pos] = score;
    if (ratings) ratings[pos] = rq;
    if (n < MAX_CLUB_MOVES) *cnt = (u8)(n + 1u);
}

static void compute_comp_awards(struct comp_state *st, u16 year) {
    u8 *root = (u8 *)G32(LEAGUE_ROOT);
    if (!root) return;
    u32 players = *(const u32 *)root;
    u8 *table = *(u8 *const *)(root + 4);
    if (!table || !players) return;

    u32 cap = G32(SALARY_CAP);
    if (cap < 10000u) cap = 75300u;

    for (u32 c = 0; c < CLUBS; c++) {
        st->loss_cnt[c] = 0;
        st->gain_cnt[c] = 0;
    }
    st->last_cfa_losses = 0;
    st->last_cfa_gains = 0;

    u32 n_ufas = st->ufa_count;
    if (n_ufas > MAX_UFAS) n_ufas = MAX_UFAS;
    u32 n_clubs = CLUB_COUNT();
    if (n_clubs > CLUBS) n_clubs = CLUBS;

    /* Scan every club's active roster at draft start; match against departing UFAs. */
    for (u32 c = 0; c < n_clubs; c++) {
        u8 *club = CLUB_AT(c);
        if (!club) continue;
        u32 cnt = club[TEAM_COUNT_OFF];
        if (cnt > TEAM_SLOTS) cnt = TEAM_SLOTS;
        u8 *const *roster = (u8 *const *)club;
        for (u32 i = 0; i < cnt; i++) {
            u8 *p = roster[i];
            if (!p) continue;
            u32 idx = player_index_of(p, table, players);
            if (idx >= 0xFFFFu) continue;

            /* Linear search over <= 256 departing UFAs (fast: ~200k ops once/year). */
            i32 former = -1;
            u8 rq = 0;
            for (u32 u = 0; u < n_ufas; u++) {
                if (st->ufas[u].player_idx == (u16)idx) {
                    former = (i32)st->ufas[u].former_club;
                    rq = st->ufas[u].rating_q;
                    break;
                }
            }
            if (former < 0 || (u32)former >= CLUBS || (u32)former == c) continue;

            u32 years = p[0x27] & 0x0Fu;
            if (!years) years = p[0x24] & 0x0Fu;
            if (!years) continue;
            u32 total_val = *(const u16 *)(p + 10); /* $10,000 game units */
            u32 apy_1k = (total_val * 10u) / years; /* $1,000 game units */
            if (apy_1k > 200000u) apy_1k = 200000u; /* prevent u32 overflow */
            u32 bps = (apy_1k * 10000u) / cap;
            if (bps > 65535u) bps = 65535u;
            if (bps < COMP_MIN_BPS) continue;

            insert_move_desc(st->loss_score[former], st->loss_rating[former], &st->loss_cnt[former], (u16)bps, rq);
            insert_move_desc(st->gain_score[c], 0, &st->gain_cnt[c], (u16)bps, 0);
            st->last_cfa_losses++;
            st->last_cfa_gains++;
        }
    }

    /* Per-club pairwise cancellation (real NFL rule):
     * - If gains >= losses: 0 comp picks.
     * - Each gain (highest to lowest) cancels the highest uncancelled loss <= gain;
     *   if none is <= gain, it cancels the lowest uncancelled loss.
     * - Remaining uncancelled losses (up to MAX_PER_CLUB = 4) enter the league pool. */
    u32 n_cands = 0;
    for (u32 c = 0; c < CLUBS; c++) {
        u32 nl = st->loss_cnt[c];
        u32 ng = st->gain_cnt[c];
        if (nl <= ng) continue;
        u8 used[MAX_CLUB_MOVES];
        for (u32 i = 0; i < nl; i++) used[i] = 0;

        for (u32 g = 0; g < ng; g++) {
            u16 gval = st->gain_score[c][g];
            i32 cancel = -1;
            /* loss_score is sorted descending: first uncancelled <= gval is the highest one <= gval. */
            for (u32 l = 0; l < nl; l++) {
                if (!used[l] && st->loss_score[c][l] <= gval) {
                    cancel = (i32)l;
                    break;
                }
            }
            if (cancel < 0) {
                /* No loss <= gain: cancel the lowest uncancelled loss (from the end). */
                for (i32 l = (i32)nl - 1; l >= 0; l--) {
                    if (!used[l]) { cancel = l; break; }
                }
            }
            if (cancel >= 0) used[cancel] = 1;
        }

        u32 kept = 0;
        for (u32 l = 0; l < nl && kept < MAX_PER_CLUB && n_cands < MAX_CANDS; l++) {
            if (used[l]) continue;
            st->cands[n_cands].score = st->loss_score[c][l];
            st->cands[n_cands].club = (u8)c;
            st->cands[n_cands].rating_q = st->loss_rating[c][l];
            n_cands++;
            kept++;
        }
    }

    /* Sort league-wide candidates descending by (score, rating_q, club). */
    for (u32 i = 1; i < n_cands; i++) {
        struct comp_cand key = st->cands[i];
        u32 j = i;
        while (j > 0) {
            struct comp_cand prev = st->cands[j - 1u];
            u32 better = (key.score > prev.score) ||
                         (key.score == prev.score && key.rating_q > prev.rating_q) ||
                         (key.score == prev.score && key.rating_q == prev.rating_q && key.club < prev.club);
            if (!better) break;
            st->cands[j] = prev;
            j--;
        }
        st->cands[j] = key;
    }

    /* Replace any old entries for ``year``, then append top <= MAX_AWARD_TOTAL picks. */
    u32 out = 0;
    for (u32 i = 0; i < st->pick_count && i < MAX_COMP_PICKS; i++) {
        if (st->picks[i].year != year) st->picks[out++] = st->picks[i];
    }

    u32 awarded = 0;
    u8 rcnt[ROUNDS];
    for (u32 r = 0; r < ROUNDS; r++) rcnt[r] = 0;
    for (u32 i = 0; i < n_cands && awarded < MAX_AWARD_TOTAL && out < MAX_COMP_PICKS; i++) {
        u32 r = round_for_bps(st->cands[i].score);
        while (r < ROUNDS && rcnt[r] >= MAX_PER_ROUND) r++;
        if (r >= ROUNDS) continue;
        st->picks[out].year = year;
        st->picks[out].round = (u8)r;
        st->picks[out].owner = st->cands[i].club;
        out++;
        rcnt[r]++;
        awarded++;
    }
    st->pick_count = (u8)out;
    st->award_year = year;
    st->last_computed_year = year;
    st->total_awarded_lifetime += awarded;
    st->ufa_count = 0;
    st->flags = (u8)((st->flags & ~COMP_FLAG_FA_TRACKING) | (awarded ? COMP_FLAG_AWARDED : 0u));
}

void comp_on_draft_start(void) {
    if (MODE_GET() != 2u) return;
    struct comp_state *st = state_ensure();
    if (!st || !(st->flags & COMP_FLAG_ENABLED)) return;
    u16 year = current_year();
    if (st->flags & COMP_FLAG_FA_TRACKING) {
        compute_comp_awards(st, year);
    }
    resolve_draft_order(st, year);
}

/* ---- Stage 5 -> Stage 6 Draft Rollover (0x248538) ------------------------- */

void comp_on_draft_rollover(void) {
    if (MODE_GET() != 2u) return;
    struct comp_state *st = state_ensure();
    if (!st) return;
    u16 year = current_year();
    u32 out = 0;
    for (u32 i = 0; i < st->pick_count && i < MAX_COMP_PICKS; i++) {
        if (st->picks[i].year != year) st->picks[out++] = st->picks[i];
    }
    st->pick_count = (u8)out;
    st->flags &= (u8)(~COMP_FLAG_AWARDED);
    state_clear_resolved(st);
}

/* ---- Save / Load inside F_ORDERS upper 3 bytes (0x2D08FC / 0x2D0E9E) ------ */

struct save_hdr {
    u32 magic;
    u8  ver;
    u8  flags;
    u16 award_year;
    u8  pick_count;
    u8  ufa_lo;
    u16 ufa_hi;
    u32 csum;
};

__attribute__((noinline))
static void pack_bytes(u8 *office, u32 idx, const u8 *src, u32 len) {
    for (u32 i = 0; i < len; i++, idx++) {
        u32 cell = idx / 3u;
        if (cell >= F_ORDERS_CELLS) return;
        office[cell * 4u + (idx % 3u) + 1u] = src[i];
    }
}

__attribute__((noinline))
static void unpack_bytes(const u8 *office, u32 idx, u8 *dst, u32 len) {
    for (u32 i = 0; i < len; i++, idx++) {
        u32 cell = idx / 3u;
        dst[i] = cell < F_ORDERS_CELLS ? office[cell * 4u + (idx % 3u) + 1u] : 0u;
    }
}

__attribute__((noinline))
static u32 adler32_stream(const u8 *office, u32 payload_len) {
    u32 a = 1u, b = 0u;
    u32 total = 16u + payload_len;
    for (u32 i = 0; i < total; i++) {
        if (i >= 12u && i < 16u) continue;
        u32 cell = i / 3u;
        u8 v = cell < F_ORDERS_CELLS ? office[cell * 4u + (i % 3u) + 1u] : 0u;
        a = (a + v) % 65521u;
        b = (b + a) % 65521u;
    }
    return (b << 16) | a;
}

void FC comp_save_to_f_orders(u8 *office) {
    if (!office) return;
    struct comp_state *st = state_ensure();
    if (!st) return;

    u32 pc = st->pick_count;
    if (pc > MAX_COMP_PICKS) pc = MAX_COMP_PICKS;
    u32 uc = st->ufa_count;
    if (uc > MAX_UFAS) uc = MAX_UFAS;

    struct save_hdr h;
    h.magic = COMP_SAVE_MAGIC;
    h.ver = COMP_SAVE_VER;
    h.flags = st->flags;
    h.award_year = st->award_year;
    h.pick_count = (u8)pc;
    h.ufa_lo = (u8)(uc & 0xFFu);
    h.ufa_hi = (u16)(uc >> 8);
    h.csum = 0u;

    pack_bytes(office, 0u, (const u8 *)&h, 16u);
    pack_bytes(office, 16u, (const u8 *)st->picks, pc * 4u);
    pack_bytes(office, 16u + pc * 4u, (const u8 *)st->ufas, uc * 4u);
    h.csum = adler32_stream(office, (pc + uc) * 4u);
    pack_bytes(office, 12u, (const u8 *)&h.csum, 4u);
    st->saves++;
}

void FC comp_load_from_f_orders(const u8 *office) {
    struct comp_state *st = S;
    if (!st) return;
    u32 prev_ext = (st->magic == COMP_RT_MAGIC) ? st->loads_extended : 0u;
    u32 prev_leg = (st->magic == COMP_RT_MAGIC) ? st->loads_legacy : 0u;
    u32 prev_sav = (st->magic == COMP_RT_MAGIC) ? st->saves : 0u;
    state_reset(st);
    st->loads_extended = prev_ext;
    st->loads_legacy = prev_leg;
    st->saves = prev_sav;

    if (!office) {
        st->loads_legacy++;
        return;
    }
    struct save_hdr h;
    unpack_bytes(office, 0u, (u8 *)&h, 16u);
    u32 pc = h.pick_count;
    u32 uc = (u32)h.ufa_lo | ((u32)h.ufa_hi << 8);
    u32 payload_len = (pc + uc) * 4u;

    if (h.magic != COMP_SAVE_MAGIC || h.ver != COMP_SAVE_VER || !(h.flags & COMP_FLAG_ENABLED) ||
        pc > MAX_COMP_PICKS || uc > MAX_UFAS || 16u + payload_len > F_ORDERS_CELLS * 3u ||
        adler32_stream(office, payload_len) != h.csum) {
        st->loads_legacy++;
        return;
    }

    st->flags = h.flags;
    st->award_year = h.award_year;
    st->pick_count = (u8)pc;
    st->ufa_count = (u16)uc;
    unpack_bytes(office, 16u, (u8 *)st->picks, pc * 4u);
    unpack_bytes(office, 16u + pc * 4u, (u8 *)st->ufas, uc * 4u);
    resolve_draft_order(st, current_year());
    st->loads_extended++;
}

/* ---- Read-only UTF-16 UI format strings (in .rodata on code page) --------- */
const u16 comp_str_ticker_item[] = u"%d Comp) %s %s %s / %s    ";
const u16 comp_str_ticker_round[] = u"Round %d (Comp)";
const u16 comp_str_summary_pick[] = u"Rnd %d, Comp %d (%s)";
const u16 comp_str_announce_pick[] = u"Round %u Comp: %s chose %s (%s)";
