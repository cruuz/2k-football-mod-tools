// AUTO REORDER of the depth chart: the best order of the person's own club, first as a list of changes, then applied.
// Experimental, not seen in the running game.
//
// What a place wants. Every place has a score in hundredths of a point: a share of the game's own overall (0x246D80) and shares of
// single ratings. A man who is hurt but plays counts with the game's own reduced overall and his ratings shrink by the same share. A
// man listed as doubtful or out (+0x24 bits 28 to 30 above 2, the line-up's own limit in 0xE75E0) stands behind everybody who plays.
//   the best two      X and Z, LT and RT, LG and RG, both EDGE, both corners, two linemen, MIKE and WILL (they stay in nickel), by
//                     overall; the third linebacker is SAM, the third lineman comes in the 3-4
//   who stands where  LT, LG more by pass blocking, RT, RG by run blocking; NT by strength and weight; MIKE by tackle and run defence,
//                     WILL by coverage and speed
//   three receivers   the best three by overall are on the field, and of the three the best inside man (agility, routes, size) has the
//                     SLOT row; the same for corners and NICKEL (coverage, agility, size). Is he one of the best two, he stands at Z or
//                     RCB too: that is right, the field (0xE8790) never takes a man twice, it goes on to the next one, here the third man.
//                     Nickel fills the inside place first, always; with receivers it depends on the playbook's personnel group.
//   jobs              third down back by hands and speed, power back by strength and break tackle, never the first back;
//                     returners by speed, agility and ball security; gunners by speed and tackle; both only from the backups. Gadget man
//                     by speed, agility and break tackle, also a starter. Long snapper, kicker and punter keep their jobs.
// The present man stays when nobody is TWO points better (THREE to change places among starters, for backs' jobs and third strings, SIX
// for gunners and the gadget man), so near ties never move and a second press finds nothing. Backs: the best pair for the two jobs.
//
// Rows of the chart (0x242AE0): a position has a rank order (+0x28 bits 10 to 12) and a side order (bits 13 to 15), and a row only ever
// holds men of its own position. An open center is filled on the field by the game's own list (0xE8410, 0x4F5A38), not here.
// Writes: rank and side through the page's own swap 0x242CA0 (it sets the locks in +0x52), the three returner bytes of the club and their
// locks. Nothing else, and nothing at all in reorder_plan().
#include "../menu_look/menu.h"
#include "reorder.h"

typedef unsigned char B;
typedef signed char C;
#define BYTE(a) (*(volatile B *)(a))
#define HALF(a) (*(volatile W *)(a))
#define MEN 65
#define NONE 255
#define MARGIN 200                                       // two points
#define CLEAR  300
#define JOB    600
#define FAR    1500
enum { QB, K, P, WR, CB, FS, SS, HB, FB, TE, OLB, LB, CE, G, T, DT, DE, POSITIONS };
enum { SPEED = 0x36, AGILITY, ARM, STAMINA, KICK, DURABLE, STRENGTH, JUMP, COVERAGE, ROUTE, TACKLE, BREAK, ACCURACY, READ, CATCH, RUNBLOCK,
       PASSBLOCK, HOLD, RUSH, RUNDEF, WEIGHT = 0x2a };
// a score: the overall's share, then ratings with their shares, in percent
enum { BEST, LEFTLINE, RIGHTLINE, NOSE, MIKE, WILL, SLOT, COVER, THIRD, POWER, GUNNER, GADGET, RETURN };
static const B WANT[][12] = {
    {100},
    {80, PASSBLOCK, 20},
    {80, RUNBLOCK, 20},
    {85, STRENGTH, 10, WEIGHT, 5},
    {70, TACKLE, 15, RUNDEF, 15},
    {70, COVERAGE, 15, SPEED, 15},
    {0, AGILITY, 40, ROUTE, 40, WEIGHT | 128, 20},
    {0, COVERAGE, 45, AGILITY, 35, WEIGHT | 128, 20},
    {40, CATCH, 25, ROUTE, 10, SPEED, 15, AGILITY, 10},
    {40, STRENGTH, 30, BREAK, 30},
    {10, SPEED, 50, TACKLE, 40},
    {0, SPEED, 40, AGILITY, 30, HOLD, 20, BREAK, 10},
    {0, SPEED, 40, AGILITY, 30, HOLD, 20, BREAK, 10},
};

typedef struct {
    U team, n;
    U man[MEN];
    short best[MEN], share[MEN];                         // overall in hundredths, what is left of him when hurt (256 = all)
    B pos[MEN], out[MEN], row[2][MEN], to[2][MEN];       // to: the new rows
    B order[2][MEN];                                     // of the position at work: its men in the present order
    B taken[MEN];
    B count, kr[3], back[3], seated[MEN], inside[2];     // inside: the third receiver and the third corner
} Chart;

// How well he fits the place, without his overall: 0 to 10000.
static int fit(const Chart *c, U i, U want) {
    const B *w = WANT[want];
    int s = 0, k;
    for (k = 1; k < 11 && w[k]; k += 2) {
        int v = BYTE(c->man[i] + (w[k] & 127));
        if (w[k] == WEIGHT) v = v < 80 ? 0 : v > 210 ? 100 : (v - 80) * 100 / 130;        // 230 to 360 pounds
        if (w[k] == (WEIGHT | 128)) v = v < 20 ? 100 : v > 80 ? 0 : (80 - v) * 100 / 60;  // small and quick: 170 to 230 pounds
        s += v * w[k + 1] * c->share[i] >> 8;
    }
    return want ? s * 100 / (100 - w[0]) : c->best[i];
}

static int score(const Chart *c, U i, U want) {
    U whole = WANT[want][0];
    return (c->best[i] * (int)whole + fit(c, i, want) * (int)(100 - whole)) / 100 - 30000 * c->out[i];
}

// The best free man for a place; the first free one of the present order from row `from` keeps it unless somebody is `margin` better.
static U pick(Chart *c, U chain, U from, U want, int margin) {
    U k, now = NONE, top = NONE;
    int best = -1000000, s;
    for (k = 0; k < c->count; k++) {
        U i = c->order[chain][k];
        if (c->taken[i]) continue;
        s = score(c, i, want);
        if (now == NONE && (k >= from || from == 0) && !c->out[i]) now = i;
        if (s > best) best = s, top = i;
    }
    if (now != NONE && score(c, now, want) + margin > best) top = now;
    if (top != NONE) c->taken[top] = 1;
    return top;
}

// The best two men by overall. at[]: the first of the rank order and the first of the side order, first the present ones.
static void set(Chart *c, U *at) {
    enum { seats = 2 };
    U k, i, s;
    for (s = 0; s < seats; s++) {
        i = c->order[s][0];
        if (c->taken[i] || c->out[i]) i = NONE;
        if ((at[s] = i) != NONE) c->taken[i] = 1;
    }
    for (s = 0; s < seats; s++)                          // an open place: the next man of that order who plays, else anybody
        for (k = 0; k < 2 * c->count && at[s] == NONE; k++) {
            i = c->order[s][k % c->count];
            if (!c->taken[i] && (k >= c->count || !c->out[i])) c->taken[at[s] = i] = 1;
        }
    for (;;) {
        U top = NONE, low = NONE;
        for (k = 0; k < c->count; k++) {
            i = c->order[0][k];
            if (!c->taken[i] && (top == NONE || score(c, i, BEST) > score(c, top, BEST))) top = i;
        }
        for (s = 0; s < seats; s++)
            if (at[s] != NONE && (low == NONE || score(c, at[s], BEST) < score(c, at[low], BEST))) low = s;
        if (top == NONE || low == NONE || score(c, top, BEST) < score(c, at[low], BEST) + MARGIN) return;
        c->taken[at[low]] = 0;
        c->taken[top] = 1;
        at[low] = top;
    }
}

// Who of the best two stands where: they change places only for a clear gain, and only when each fits his new place better.
// The second place counts `weak` percent.
static void places(const Chart *c, U *at, U left, U right, int weak) {
    U a = at[0], b = at[1];
    if (a == NONE || b == NONE || fit(c, b, left) <= fit(c, a, left) || (right != BEST && fit(c, a, right) <= fit(c, b, right))) return;
    if (score(c, b, left) + score(c, a, right) * weak / 100 >= score(c, a, left) + score(c, b, right) * weak / 100 + CLEAR) at[0] = b, at[1] = a;
}

// The whole order of one chain: fixed[] rows first, then the free men by overall, then the men who start elsewhere, then the hurt.
// In the side order the first man of the rank order is always the very last: the page's tidying (0x243790) wants him there.
static void fill_rows(Chart *c, U chain, const U *fixed, U fixes, const U *late, U lates, U last) {
    B list[MEN];
    U n = 0, k, r;
    for (k = 0; k < c->count; k++) c->taken[c->order[0][k]] = c->out[c->order[0][k]];
    for (k = 0; k < fixes; k++) if (fixed[k] != NONE) c->taken[fixed[k]] = 1;
    for (k = 0; k < lates; k++) if (late[k] != NONE) c->taken[late[k]] = 1;
    if (last != NONE) c->taken[last] = 1;
    while ((r = pick(c, chain, 0, BEST, n ? CLEAR : MARGIN)) != NONE) list[n++] = r;
    for (k = 0; k < lates; k++) {                        // a man who already has a fixed row of this chain comes only once
        for (r = 0; r < fixes; r++) if (fixed[r] == late[k]) break;
        if (r == fixes && late[k] != NONE) list[n++] = late[k];
    }
    for (k = 0; k < c->count; k++) {
        U i = c->order[chain][k];
        if (!c->out[i] || i == last) continue;
        for (r = 0; r < fixes; r++) if (fixed[r] == i) break;
        if (r < fixes) continue;
        for (r = 0; r < n; r++) if (list[r] == i) break;
        if (r == n) list[n++] = i;
    }
    for (r = 0; r < fixes; r++) if (fixed[r] == last) last = NONE;
    if (last != NONE) list[n++] = last;
    for (r = k = 0; r < c->count; r++) {
        U i = r < fixes && fixed[r] != NONE ? fixed[r] : k < n ? list[k++] : NONE;
        if (i == NONE) {                                 // too few men: a fixed one from further back moves up
            for (i = r; i < fixes; i++) if (fixed[i] != NONE) break;
            i = i < fixes ? fixed[i] : NONE;
        }
        if (i != NONE) c->to[chain][i] = r < 7 ? r : 7;
    }
}

static int inner(const Chart *c, U i, U in) { return fit(c, i, in) - c->best[i]; }

// The gadget man: anybody, a starter too, but the two men `a` and `b`, who already have a row of this order. Nobody FAR worse
// (15 points) than the man he replaces, unless there is no other. Goes on until the man it finds would himself stay.
static U gadget(const Chart *c, U a, U b) {
    U k, now, top, far;
    if (c->count < 4) return NONE;
    for (now = c->order[1][3];; now = top) {
        U free = now != a && now != b && !c->out[now];
        for (top = NONE, far = 0; top == NONE && far < 2; far++)
            for (k = 0; k < c->count; k++) {
                U i = c->order[1][k];
                if (i == a || i == b || c->out[i] || (!far && !c->out[now] && c->best[i] <= c->best[now] - FAR)) continue;
                if (top == NONE || fit(c, i, GADGET) > fit(c, top, GADGET)) top = i;
            }
        if (top == NONE || (free && fit(c, now, GADGET) + JOB > fit(c, top, GADGET))) return free ? now : top;
    }
}

static void position(Chart *c, U pos) {
    U chain, i, k, r, at[4] = {NONE, NONE, NONE, NONE}, rank[4] = {NONE, NONE, NONE, NONE}, side[4] = {NONE, NONE, NONE, NONE}, late[3];
    c->count = 0;
    for (chain = 0; chain < 2; chain++)
        for (k = r = 0; r < 8; r++)
            for (i = 0; i < c->n; i++)
                if (c->pos[i] == pos && c->row[chain][i] == r) c->order[chain][k++] = i, c->count = k;
    if (!c->count) return;
    for (i = 0; i < c->n; i++) c->taken[i] = 0;
    switch (pos) {
    case CE:                                             // the snapper keeps his row, the others play for the first
        for (k = i = 0; k < c->count; k++) if (c->row[0][c->order[0][k]] == 1) i = c->order[0][k] + 1;
        if (BYTE(c->team + 0x198) < c->n && c->pos[BYTE(c->team + 0x198)] == CE) i = BYTE(c->team + 0x198) + 1;
        if (i-- && c->count > 1 && !c->out[i]) {
            U healthy = 0;
            for (k = 0; k < c->count; k++) healthy += !c->out[c->order[0][k]];
            if (healthy > 1) rank[1] = i, c->taken[i] = 1;
        }
        rank[0] = pick(c, 0, 0, BEST, MARGIN);
        fill_rows(c, 0, rank, 2, late, 0, NONE);
        break;
    case T: case G: case DE: case DT: case LB: case OLB:
        set(c, at);
        if (pos == T || pos == G) places(c, at, LEFTLINE, RIGHTLINE, pos == T ? 85 : 100);
        if (pos == DT) places(c, at, NOSE, BEST, 100);
        if (pos == LB || pos == OLB) places(c, at, MIKE, WILL, 100);
        if (pos == DT || pos == LB || pos == OLB) at[2] = pick(c, 1, 1, BEST, MARGIN);
        rank[0] = at[0], side[0] = at[1], side[1] = at[2];
        late[0] = at[2], late[1] = at[1];
        fill_rows(c, 0, rank, 1, late, 2, NONE);
        fill_rows(c, 1, side, 2, late, 0, at[0]);
        break;
    case WR: case CB: {
        U in = pos == WR ? SLOT : COVER, now = c->count > 1 ? c->order[0][1] : NONE, top = NONE;
        set(c, at);
        at[2] = pick(c, 0, 1, BEST, MARGIN);             // whom the field takes third now: the next of the rank order
        // The inside man is the one whose inside skills lie highest above his overall: so a star stays outside unless he is made for it.
        // The present man of the row first; else the third man, unless the second is clearly better inside.
        for (k = 1; k < 3; k++) if (at[k] != NONE && at[k] == now && !c->out[now]) top = k;
        if (top == NONE && at[1] != NONE) top = at[2] == NONE || inner(c, at[1], in) >= inner(c, at[2], in) + CLEAR ? 1 : 2;
        now = at[top == NONE ? 0 : top];
        for (k = 0; k < 3; k++)
            if (at[k] != NONE && !c->out[at[k]] && fit(c, at[k], in) >= fit(c, now, in) + CLEAR && inner(c, at[k], in) >= inner(c, now, in) + CLEAR
                && (top == NONE || at[top] == now || inner(c, at[k], in) > inner(c, at[top], in))) top = k;
        if (top == NONE) top = 0;
        if (!top && at[1] != NONE) i = at[0], at[0] = at[1], at[1] = i, top = 1;      // only the man of the side order can hold two rows
        rank[0] = at[0], side[0] = at[1];
        rank[1] = at[top], c->inside[pos == CB] = at[2];
        if (top == 1) rank[2] = side[1] = at[2];
        else if (pos == WR) {                            // the fourth man; the gadget man leaves his row for it only when he is far better
            U own = gadget(c, at[1], NONE);
            if (own != NONE) i = c->taken[own], c->taken[own] = 1;
            side[1] = pick(c, 1, 1, BEST, MARGIN);
            if (own != NONE && !i && (side[1] == NONE || score(c, own, BEST) >= score(c, side[1], BEST) + JOB)) side[1] = own;
        } else side[1] = pick(c, 1, 1, BEST, MARGIN);
        for (k = 0; k < c->count; k++) i = c->order[0][k], c->taken[i] = c->out[i] || i == at[0] || i == at[1] || i == at[2];
        rank[3] = pick(c, 0, 3, GUNNER, JOB);
        if (rank[3] == NONE && c->count > 3 && side[1] != rank[1] && side[1] != rank[2]) rank[3] = side[1];
        if (pos == WR) side[3] = gadget(c, side[0], side[1]);
        late[0] = at[1];
        fill_rows(c, 0, rank, 4, late, 1, NONE);
        late[0] = at[2];
        fill_rows(c, 1, side, 4, late, 1, at[0]);
        break; }
    case HB: {
        // The best pair for the two jobs. The first back can hold neither (0x243790 moves him behind them). The power back counts
        // more: he takes the field in short yardage, a third down back who catches worse than the first back stays out.
        int best = -10000000;
        U a = c->order[1][0], b = c->count > 1 ? c->order[1][1] : NONE, x, y;
        rank[0] = pick(c, 0, 0, BEST, MARGIN);
        for (k = c->count; k--;) if (i = c->order[1][k], i != rank[0] && !c->out[i]) side[0] = i;       // only one man left
        for (x = 0; x < c->count; x++)
            for (y = 0; y < c->count; y++) {
                U p = c->order[1][x], t = c->order[1][y];
                int s;
                if (p == t || p == rank[0] || t == rank[0] || c->out[p] || c->out[t]) continue;
                s = 3 * score(c, p, POWER) + 2 * score(c, t, THIRD);
                if (a != rank[0] && !c->out[a] && p != a) s -= 3 * CLEAR;
                if (b != NONE && b != rank[0] && !c->out[b] && t != b) s -= 2 * CLEAR;
                if (s > best) best = s, side[0] = p, side[1] = t;
            }
        fill_rows(c, 0, rank, 1, late, 0, NONE);
        fill_rows(c, 1, side, 2, late, 0, rank[0]);
        break; }
    default:
        rank[0] = pick(c, 0, 0, BEST, MARGIN);
        fill_rows(c, 0, rank, 1, late, 0, NONE);         // nobody reads the side order of these, it stays
    }
    for (k = 0; k < c->count; k++) {
        i = c->order[0][k];
        c->seated[i] = c->to[0][i] == 0 || ((1u << WR | 1u << CB) >> pos & 1 && (c->to[1][i] == 0 || c->to[0][i] == 1 || i == c->inside[pos == CB]));
    }
}

// Kick returners and punt returner. The ratings know nothing of a man's hands under a kick, the present one is the club's real returner:
// he goes only when he can't play, when he is a star of the first team (85 and more), or for somebody FIFTEEN points better. Nobody who
// starts, slot and nickel with them, is ever called to it while another man can do it.
static int returns(const Chart *c, U i, U punts) {
    return !((punts ? 0xf8 : 0x1f8) >> c->pos[i] & 1) || c->out[i] ? -1000000 : score(c, i, RETURN) - (c->seated[i] ? 50000 : 0);
}

static void returners(Chart *c) {
    U job, i;
    for (job = 0; job < 3; job++) {
        U was = c->kr[job], top = NONE;
        int best = -1000000, s;
        if (job == 1 && was == c->back[0]) was = c->kr[0];             // the old first man goes back to second
        for (i = 0; i < c->n; i++) {
            if (job == 1 && i == c->back[0]) continue;
            s = returns(c, i, job == 2);
            if (s > best) best = s, top = i;
        }
        if (was < c->n && !(job == 1 && was == c->back[0]) && !c->out[was] && !(c->seated[was] && c->best[was] >= 8500)
            && score(c, was, RETURN) + 15 * MARGIN / 2 > best) top = was;
        c->back[job] = top == NONE ? was : top;                        // nobody left: the displaced first man, never one man twice
    }
}

static void think(Chart *c, U team) {
    U i, pos;
    c->inside[0] = c->inside[1] = NONE;
    c->team = team;
    c->n = BYTE(team + 0x11c);
    if (c->n > MEN) c->n = MEN;
    for (i = 0; i < c->n; i++) {
        U p = V(team + 4 * i), state = V(p + 0x24) >> 28 & 7, rows = HALF(p + 0x28);
        float whole = ((float FAST (*)(U, U))0x246d80)(p, 0), now = ((float FAST (*)(U, U))0x246d80)(p, 1);
        c->man[i] = p;
        c->pos[i] = BYTE(p + 0x35);
        c->out[i] = state < 3 ? 0 : state == 3 ? 1 : 2;
        c->best[i] = (int)(now * 10000.f);
        c->share[i] = whole > now && whole > 0.f ? (int)(now * 256.f / whole) : 256;
        c->to[0][i] = c->row[0][i] = rows >> 10 & 7;
        c->to[1][i] = c->row[1][i] = rows >> 13 & 7;
        c->seated[i] = 0;
    }
    for (i = 0; i < 2; i++) c->kr[i] = BYTE(team + 0x195 + i);
    c->kr[2] = BYTE(team + 0x199);
    for (pos = 0; pos < POSITIONS; pos++) position(c, pos);
    returners(c);
}

// The places of the page in the order of their weight: position (128 = side order) and row, then chart and row of the page and its rank.
static const B SHOW[][6] = {                             // and for the starting places what they want
    {QB, 0, 0, 0, 0}, {T, 0, 0, 6, 0, LEFTLINE}, {T | 128, 0, 0, 10, 0, RIGHTLINE}, {HB, 0, 0, 1, 0}, {WR, 0, 0, 3, 0}, {WR | 128, 0, 0, 4, 0}, {TE, 0, 0, 5, 0}, {CE, 0, 0, 8, 0},
    {G, 0, 0, 7, 0, LEFTLINE}, {G | 128, 0, 0, 9, 0, RIGHTLINE}, {FB, 0, 0, 2, 0}, {DE, 0, 1, 0, 0}, {DE | 128, 0, 1, 3, 0}, {CB, 0, 1, 8, 0}, {CB | 128, 0, 1, 7, 0},
    {DT, 0, 1, 1, 0, NOSE}, {DT | 128, 0, 1, 2, 0}, {LB, 0, 1, 5, 0, MIKE}, {LB | 128, 0, 1, 6, 0, WILL}, {FS, 0, 1, 10, 0}, {SS, 0, 1, 9, 0}, {LB | 128, 1, 1, 4, 0}, {DT | 128, 1, 2, 2, 0},
    {WR, 1, 3, 9, 0, SLOT}, {WR | 128, 1, 0, 4, 1}, {CB, 1, 3, 7, 0, COVER}, {CB | 128, 1, 3, 8, 0}, {K, 0, 3, 2, 0}, {P, 0, 3, 3, 0}, {HB | 128, 1, 3, 11, 0}, {HB | 128, 0, 3, 12, 0},
    {NONE, 0, 3, 0, 0}, {NONE, 1, 3, 0, 1}, {NONE, 2, 3, 1, 0}, {CE, 1, 3, 4, 0}, {WR, 3, 3, 5, 0}, {CB, 3, 3, 6, 0}, {WR | 128, 3, 3, 10, 0},
    {QB, 1, 0, 0, 1}, {HB, 1, 0, 1, 1}, {T, 1, 0, 6, 1}, {T | 128, 1, 0, 10, 1}, {TE, 1, 0, 5, 1}, {G, 1, 0, 7, 1}, {G | 128, 1, 0, 9, 1},
    {DE, 1, 1, 0, 1}, {DE | 128, 1, 1, 3, 1}, {DT, 1, 1, 1, 1}, {LB, 1, 1, 5, 1}, {FS, 1, 1, 10, 1}, {SS, 1, 1, 9, 1}, {FB, 1, 0, 2, 1},
    {QB, 2, 0, 0, 2}, {HB, 2, 0, 1, 2}, {TE, 2, 0, 5, 2}, {FS, 2, 1, 10, 2}, {SS, 2, 1, 9, 2}, {CE, 2, 0, 8, 2},
};

static B points(const Chart *c, U i, U want) {
    int s = (fit(c, i, want) + 50) / 100;
    return s < 0 ? 0 : s > 99 ? 99 : s;
}

static U who(const Chart *c, const B *s, U after) {
    U i;
    if (s[0] == NONE) return (after ? c->back : c->kr)[s[1]];
    for (i = 0; i < c->n; i++)
        if (c->pos[i] == (s[0] & 127) && (after ? c->to : c->row)[s[0] >> 7][i] == s[1]) return i;
    return NONE;
}

#define STARTS 27                                       // the starting places, the slot receiver and nickel and dime with them
#define PLACES (sizeof SHOW / sizeof *SHOW)
static U place(const Chart *c, U i, U after) {          // the most important place a man has
    U k;
    for (k = 0; k < PLACES && who(c, SHOW[k], after) != i; k++) ;
    return k;
}

static U changes(const Chart *c, Change *out, U room) {
    U k, i, n = 0;
    for (k = 0; k < PLACES; k++) {
        const B *s = SHOW[k];
        U was = who(c, s, 0), now = who(c, s, 1), pos = s[0] & 127, job = s[0] == NONE, why, want;
        U role = k < STARTS && (k != 24 || now == c->inside[0]);                                   // Z's second row: the third receiver or a backup
        if (was == now || now >= c->n || c->out[now]) continue;                                      // a hurt man is nobody's news
        if (pos == HB && k >= STARTS && !s[4] && was < c->n && place(c, now, 1) < k) continue;     // two backs: the first keeps the job
        if (!role && s[4] && was < c->n && !job) {       // a backup: only what does not follow from a line above, and only when it is worth it
            if (place(c, was, 1) < k || place(c, was, 0) < k || place(c, now, 0) < k) continue;
            if (!c->out[was] && c->best[now] < c->best[was] + (s[4] == 2 ? CLEAR : MARGIN)) continue;
            for (i = STARTS; i < k; i++)                 // the same change on both sides of a pair is one change
                if ((SHOW[i][0] & 127) == pos && SHOW[i][4] && who(c, SHOW[i], 0) == was && who(c, SHOW[i], 1) == now) break;
            if (i < k) continue;
        }
        want = job ? RETURN : k < STARTS ? s[5] : pos == WR ? s[0] & 128 ? GADGET : GUNNER : pos == CB ? GUNNER : pos == HB && !s[4] ? s[1] ? THIRD : POWER : BEST;
        why = was >= c->n ? FILLS_GAP
            : c->out[was] && !c->out[now] ? STARTER_HURT
            : (job || want == GUNNER) && c->seated[was] ? RESTS_STARTER
            : want != BEST && fit(c, now, want) >= fit(c, was, want) + MARGIN && (want >= SLOT || c->best[now] < c->best[was] + MARGIN) ? BETTER_FIT
            : pos == CE && s[1] == 1 ? BETTER_FIT
            : c->best[now] >= c->best[was] + MARGIN ? HIGHER_RATING : FILLS_GAP;
        if (n < room) {
            Change *o = out + n;
            o->chart = s[2], o->row = s[3], o->rank = s[4], o->why = why;
            o->was = was < c->n ? c->man[was] : 0, o->now = c->man[now];
            if (why != BETTER_FIT) want = BEST;
            o->fit = want != BEST, o->pad = 0;
            o->from = was < c->n && !c->out[was] ? points(c, was, want) : 0, o->to = points(c, now, want);
            if (pos == CE && s[1] == 1) o->from = o->to = 0;                                       // the real snapper: no number says it
        }
        n++;
    }
    return n;
}

U reorder_plan(U team, Change *out, U room) {
    Chart c;
    think(&c, team);
    return changes(&c, out, room);
}

static U roll(U team) {                                  // changes with every move in the club's list
    U i, n = BYTE(team + 0x11c), h = n;
    for (i = 0; i < n; i++) h = (h << 5 | h >> 27) ^ V(team + 4 * i);
    return h;
}

static struct { U team, roll; W man[MEN]; B back[3]; } reorder_kept;       // 144 bytes of the program's state: the order before

U reorder_can_undo(U team) { return reorder_kept.team && reorder_kept.team == team && reorder_kept.roll == roll(team); }

static void compact(U team) { ((void FAST (*)(U))0x243790)(team); }

static void swap(U a, U b, U side) {                     // the page's own exchange of two men: EAX order, ECX and ESI the men, one word of stack
    U eax = side, ecx = a, edx;
    __asm__ volatile("pushl $0\n\tcall *%4" : "+a"(eax), "+c"(ecx), "=d"(edx) : "S"(b), "D"(0x242ca0) : "memory", "cc");
}

void reorder_apply(U team) {
    static const B LOCK[3] = {4, 8, 16}, AT[3] = {0x95, 0x96, 0x99};
    Chart c;
    U i, k, r, pos, side;
    think(&c, team);
    if (!changes(&c, 0, 0)) return;
    reorder_kept.team = team;
    reorder_kept.roll = roll(team);
    for (i = 0; i < c.n; i++) reorder_kept.man[i] = (HALF(c.man[i] + 0x28) >> 10) | (BYTE(c.man[i] + 0x52) & 31) << 6;
    for (k = 0; k < 3; k++) reorder_kept.back[k] = c.kr[k];
    for (side = 0; side < 2; side++)
        for (pos = 0; pos < POSITIONS; pos++)
            for (r = 0; r < 7; r++) {
                U new = NONE, old = NONE;
                for (i = 0; i < c.n; i++)
                    if (c.pos[i] == pos) {
                        if (c.to[side][i] == r) new = i;
                        if (c.row[side][i] == r && old == NONE) old = i;
                    }
                if (new == NONE || new == old) continue;
                if (old == NONE) {                       // a hole the page's own tidying has not closed yet
                    U word = HALF(c.man[new] + 0x28), low = side ? 13 : 10;
                    HALF(c.man[new] + 0x28) = (word & ~(7u << low)) | r << low;
                    BYTE(c.man[new] + 0x52) |= 1 << side;
                } else {
                    swap(c.man[new], c.man[old], side);
                    c.row[side][old] = c.row[side][new];
                }
                c.row[side][new] = r;
            }
    for (k = 0; k < 3; k++)
        if (c.back[k] != c.kr[k]) {
            for (i = 0; i < c.n; i++) BYTE(c.man[i] + 0x52) &= ~LOCK[k];
            if (c.back[k] < c.n) BYTE(c.man[c.back[k]] + 0x52) |= LOCK[k];      // the place can be empty
            BYTE(team + 0x100 + AT[k]) = c.back[k];
        }
    compact(team);
}

void reorder_undo(U team) {
    U i, n = BYTE(team + 0x11c);
    if (!reorder_can_undo(team)) return;
    for (i = 0; i < n; i++) {
        U p = V(team + 4 * i), k = reorder_kept.man[i];
        HALF(p + 0x28) = (HALF(p + 0x28) & 0x3ff) | (k & 63) << 10;
        BYTE(p + 0x52) = (BYTE(p + 0x52) & ~31) | k >> 6;
    }
    BYTE(team + 0x195) = reorder_kept.back[0];
    BYTE(team + 0x196) = reorder_kept.back[1];
    BYTE(team + 0x199) = reorder_kept.back[2];
    reorder_kept.team = 0;
}
