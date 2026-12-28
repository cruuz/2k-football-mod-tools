// One drawing for every tournament tree: Game Modes > Tournament (4, 8 or 16 teams), and the two trees behind Xbox Live,
// which have the same boxes. The whole tree in one picture instead of a strip that scrolls. The boxes, their neighbours, the
// cursor and every name are the game's own; the page that everybody can open also gets logos, scores and the next step.
#include "rest.h"
#define FORM V(0xcc1e30)                       // 0: 32 teams, 1: 16, 2: 8, 3: 4
#define HALVES V(0xcc1e34)                     // 1 = the cursor stands on one of the two names (Generate Schedule)
#define CHOSEN V(0xcc1e38)
#define HALF V(0xcc1e3c)
#define TAKEN V(0xcc2300)                      // box and half that wait to change places, -1 = none
#define TAKEN_HALF V(0xcc2304)
#define SHORT(t) ((Text)V((t) + 0x108))
#define DARK 0xff15171a
#define LOW 0xff555a62                         // second words on the white plate

typedef struct { U round, slot, known; Text name[2], user[2]; U team[2]; int score[2], played; } Match;    // 0 = upper, at home
static U nodes(void) { return ((U (*)(void))0x363c10)(); }
static U count(void) { return ((U (*)(void))0x363c20)(); }
static float at_x(U n) { return *(volatile float *)(nodes() + n * 0x70); }
static float at_y(U n) { return *(volatile float *)(nodes() + n * 0x70 + 4); }
static __attribute__((noinline)) U is(Text s) { return s && *s; }
static Match match(U n, U offline) {
  Match m;
  U box = nodes() + n * 0x70, t = 0xcc1e40 + V(box + 0x10) * 28;
  m.round = V(box + 0x18); m.slot = V(box + 0x1c); m.played = 0;
  for (U k = 0; k < 2; k++) { m.name[k] = (Text)V(t + 12 * k); m.user[k] = (Text)V(t + 12 * k + 4); m.score[k] = (int)V(t + 12 * k + 8); m.team[k] = 0; }
  if (offline) {
    m.played = GAME2(0xc4fd0, m.round, m.slot) == 3;
    if (GAME2(0xc4f90, m.round, m.slot)) m.team[0] = GAME2(0xc4e00, m.round, m.slot);
    if (GAME2(0xc4fb0, m.round, m.slot)) m.team[1] = GAME2(0xc4e20, m.round, m.slot);
    m.score[0] = (int)GAME2(0xc5110, m.round, m.slot); m.score[1] = (int)GAME2(0xc5150, m.round, m.slot);
  } else m.played = m.score[0] >= 0 && m.score[1] >= 0 && m.score[0] != m.score[1];
  m.known = is(m.name[0]) && is(m.name[1]);
  return m;
}
static __attribute__((noinline)) void line(float a, float b, float c, float d) {
  float t;
  if (c < a) { t = a; a = c; c = t; }
  if (d < b) { t = b; b = d; d = t; }
  if (a == c) { a -= 1; c += 1; } else { b -= 1; d += 1; }
  fill(a, b, c, d, 0x70a8adb4, 0x70a8adb4);
}
// a second line under a name, and a word in capitals: written in many places
static __attribute__((noinline)) void below(float x, float y, Text s, float room, U color) { text(x, y, s, 18, room, color, LEFT); }
static __attribute__((noinline)) void capitals(float x, float y, Text words, float size, float room, U color, U side) {
  W s[48];

  upper(s, words, (const W *)((U)s + 92));
  text(x, y, s, size, room, color, side);
}
static Text rounds(U left) {                     // named by how many rounds are still to come
  static const Text name[] = {u"CHAMPIONSHIP", u"SEMIFINALS", u"QUARTERFINALS", u"FIRST ROUND", u"SECOND ROUND"};
  return name[left == 4 ? 3 : left == 3 && FORM == 0 ? 4 : left];
}
static void box(const Match *g, float x, float y, float w, float h, U chosen, U n) {
  float top = y - h - 1;
  U whole = chosen && !HALVES;
  if (whole) plate(x - 4, top - 4, x + w + 4, y + h + 5, 10, 0xfff4f5f7); else glass(x, top, x + w, y + h + 1, 0, 0);
  for (U k = 0; k < 2; k++) {
    float r = top + h / 2 + 1 + (float)k * h, big = h > 40 ? 23 : 18, room = h > 40 ? 42 : 24, from = x + 14;
    U half = chosen && HALVES && HALF == k, white = whole || half, lost = g->played && g->score[k] < g->score[!k];
    U letters = white ? lost ? LOW : INK : lost ? OVER : g->played ? NOW : NORMAL;
    if (half) plate(x + 2, r - h / 2 + 2, x + w - 2, r + h / 2 - 1, 8, 0xfff4f5f7);
    if (TAKEN == n && TAKEN_HALF == k) fill(x, r - h / 2 + 2, x + 6, r + h / 2 - 1, 0xffe0262c, 0xffe0262c);
    if (!is(g->name[k])) { text(from + 6, r, u"TO BE DECIDED", 18, w - 34, white ? LOW : OVER, LEFT); continue; }
    U you = is(g->user[k]);
    if (you) fill(x + 1, r - h / 2 + 5, x + 6, r + h / 2 - 5, 0xffe0262c, 0xffe0262c);      // a player's team
    if (g->team[k]) {
      float c = from + room / 2;
      if (white && h > 40) plate(c - 24, r - 24, c + 24, r + 24, 6, DARK);
      if (lost && !white) logo_faded(g->team[k], c, r, room); else logo(g->team[k], c, r, room);
      from += room + 10;
    }
    U tight = w < 260 && g->team[k];             // 16 teams: CHI beside the logo, the whole name stands below
    Text name = tight ? SHORT(g->team[k]) : g->name[k];
    if (tight) big += 3;
    float width = x + w - from - (g->played ? 66 : 10);
    if (you && h > 50) {
      capitals(from, r - 9, name, big, width, letters, LEFT);
      capitals(from, r + 16, g->user[k], 18, width, white ? LOW : OVER, LEFT);
    } else capitals(from, r, name, big, width, letters, LEFT);
    if (g->played) number(x + w - 9, r, g->score[k], big + 2, letters, RIGHT);
  }
}
static void detail(const Match *g, const Area *a, U left) {
  float mid = (a->x0 + a->x1) / 2, y = (a->y0 + a->y1) / 2 + 6;
  Sides c = {0};
  if (g->team[0] || g->team[1]) deep_sides(g->team[0], g->team[1], &c);
  glass(a->x0, a->y0, a->x1, a->y1, c.wing[0], c.wing[1]);
  holder_in(mid, a->y0 + 1, 236, 38, 0xffb00d12, rounds(left), 19);
  if (g->played) capsule(mid, y + 17, 150, 44, u"FINAL", 24); else if (g->known) text(mid, y + 14, u"VS", 34, 90, OVER, MIDDLE);
  for (U k = 0; k < 2; k++) {
    float side = k ? -1 : 1, x = k ? a->x1 : a->x0;
    U t = g->team[k], from = k ? RIGHT : LEFT, lost = g->played && g->score[k] < g->score[!k];
    if (!is(g->name[k])) { text(x + side * 44, y, u"WINNER TO COME", 24, 480, OVER, from); continue; }
    if (t) big_logo(t, x + side * 90, y, 104);
    float in = x + side * (t ? 164 : 44);
    capitals(in, y - 18, g->name[k], 38, 330, lost ? NORMAL : NOW, from);
    capitals(in, y + 24, is(g->user[k]) ? g->user[k] : t ? u"COMPUTER" : u"", 20, 330, OVER, from);
    if (g->played) number(mid - side * 205, y, g->score[k], 62, lost ? OVER : NOW, MIDDLE);
  }
}
static U later(U n, U round) {                   // rounds still to come after this one
  U left = 0;
  for (U j = 0; j < n; j++) { U r = V(nodes() + j * 0x70 + 0x18); if (r > round && r - round > left) left = r - round; }
  return left;
}
// Beside a small tree: the players' teams and what is next for each, below them the next games, at the end the champion's way.
static void beside(const Area *a, U offline, U n, U champion) {
  U at = 0;
  float y = a->y0 + 40, wide = a->x1 - a->x0, in = a->x0 + 106;
  W s[64], *e;
  glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
  for (U i = 0; i < n; i++) {                    // the first round holds every team once
    Match f = match(i, offline);
    if (f.round) continue;
    for (U k = 0; k < 2 && at < 6; k++) {
      if (!is(f.user[k])) continue;
      if (!at++) { heading(a->x0 + 28, a->x1 - 28, y, u"YOUR TEAMS"); y += 58; }
      U t = f.team[k], side = k;
      Match last = f;
      for (U j = 0; j < n; j++) {                // its latest game
        Match g = match(j, offline);
        for (U q = 0; q < 2; q++) if (t && g.team[q] == t && g.round >= last.round) { last = g; side = q; }
      }
      U out = last.played && last.score[side] < last.score[!side], left = later(n, last.round);
      if (last.played && !out && !left) put(s, u"CHAMPION");
      else if (out) put(put(s, u"OUT: "), rounds(left));
      else if (!last.played && is(last.name[!side])) { e = put(s, u"NEXT: "); upper(e, last.name[!side], s + 62); }
      else put(s, u"NEXT: WINNER TO COME");
      logo(t, a->x0 + 62, y + 14, 56);
      capitals(in, y, f.name[k], 26, wide - 130, out ? NORMAL : NOW, LEFT);
      below(in, y + 30, s, wide - 130, OVER);
      y += 76;
    }
  }
  if (at) y += 16;
  U said = 0;
  for (U i = 0; i < 4 * n && y < a->y1 - 30; i++) {
    U round = i / n;                             // in the order they are played
    Match g = match(i % n, offline);
    if (g.round != round) continue;
    if (champion ? g.team[0] != champion && g.team[1] != champion : g.played || !g.known) continue;
    if (!said++) { heading(a->x0 + 28, a->x1 - 28, y, champion ? u"ROAD TO THE TITLE" : u"NEXT GAMES"); y += 54; if (y > a->y1 - 40) break; }
    U down = champion && g.team[1] == champion;
    if (champion) {
      logo(g.team[!down], a->x0 + 62, y + 12, 50);
      capitals(in, y, g.name[!down], 24, wide - 240, NOW, LEFT);
      below(in, y + 28, rounds(later(n, round)), wide - 240, OVER);
      e = put_number(s, g.score[down]); *e++ = '-'; put_number(e, g.score[!down]);
      text(a->x1 - 24, y + 12, s, 28, 110, NOW, RIGHT);
    } else {
      float half = wide / 2 - 62, mid = a->x0 + wide / 2;
      logo(g.team[0], a->x0 + 52, y + 8, 40);
      logo(g.team[1], a->x1 - 52, y + 8, 40);
      text(a->x0 + 84, y + 8, SHORT(g.team[0]), 26, half - 60, NORMAL, LEFT);
      text(a->x1 - 84, y + 8, SHORT(g.team[1]), 26, half - 60, NORMAL, RIGHT);
      text(mid, y + 8, u"VS", 20, 60, OVER, MIDDLE);
    }
    y += champion ? 72 : 56;
  }
}
void bracket(U *menu) {
  U here = menu[2 * menu[64]], offline = here == 0x52a5b0, n = count(), chosen = CHOSEN < n ? CHOSEN : 0, form = FORM, last_round = 0, done = 0, end = 0;
  static const unsigned char columns[] = {9, 7, 3, 2};
  if (form > 3) return;
  U cols = columns[form];
  W sub[24];
  put(put_number(sub, form == 0 ? 32 : 16 >> (form - 1)), u" TEAMS");
  Page p = {here == 0x57cea8 ? u"GENERATE SCHEDULE" : u"TOURNAMENT", 0, 0, 0, PAGE_OWN_LIST, sub, 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, top = b.list.y0, low = b.list.y1 - 136, gap = form == 0 ? 10 : form == 1 ? 18 : 48;
  float right = form == 2 ? x0 + 1086 : form == 3 ? x0 + 900 : x1;
  float w = (right - x0 - 28 - gap * (float)(cols - 1)) / (float)cols, h = form == 0 ? 28 : form == 3 ? 66 : 57;
  Area foot = {x0, low + 14, x1, b.list.y1}, side = {right + 14, top, x1, low};
  float lx = at_x(0), hx = lx, ly = at_y(0), hy = ly;
  for (U i = 0; i < n; i++) {
    float x = at_x(i), y = at_y(i);
    U r = V(nodes() + i * 0x70 + 0x18);
    if (x < lx) lx = x;
    if (x > hx) hx = x;
    if (y < ly) ly = y;
    if (y > hy) hy = y;
    if (r >= last_round) { last_round = r; end = i; }
  }
  // the boxes keep their places to each other, so the cursor goes where the eye expects it
  float first = top + 58 + h + (form == 3 ? 40 : 0), last = low - 12 - h - (form == 3 ? 40 : 0);
  float px[31], py[31], step = (float)(cols - 1) / (hx - lx), high = (last - first) / (hy - ly);
  for (U i = 0; i < n; i++) {
    px[i] = x0 + 14 + (float)(U)((at_x(i) - lx) * step + .5f) * (w + gap);
    py[i] = first + (at_y(i) - ly) * high;
  }
  glass(x0, top, right, low, 0, 0);
  for (U k = 0; k < cols; k++) {
    U left = form < 2 ? k > cols / 2 ? k - cols / 2 : cols / 2 - k : cols - 1 - k;
    text(x0 + 14 + (float)k * (w + gap) + w / 2, top + 30, rounds(left), 19, w, NORMAL, MIDDLE);
  }
  for (U i = 0; i < n; i++) {                    // from every box to the one its winner goes to
    U box_at = nodes() + i * 0x70;
    if (i == end) continue;
    U to = end;
    for (U j = 0; j < n; j++) if (V(nodes() + j * 0x70 + 0x18) == V(box_at + 0x18) + 1 && V(nodes() + j * 0x70 + 0x1c) == V(box_at + 0x1c) / 2) to = j;
    float a = px[i], c = px[to], y = py[i], z = py[to], m = c > a ? c - gap / 2 : c + w + gap / 2;
    line(c > a ? a + w : a, y, m, y);
    line(m, y, m, z);
    line(m, z, c > a ? c : c + w, z);
  }
  for (U i = 0; i < n; i++) {
    Match g = match(i, offline);
    done += (U)g.played;
    box(&g, px[i], py[i], w, h, i == chosen, i);
  }
  Match final = match(end, offline), g = match(chosen, offline);
  U champion = final.played ? final.team[final.score[1] > final.score[0]] : 0;
  float cx = px[end] + w / 2, up = py[end] - h - 24, down = py[end] + h + 24;
  W s[40], *e = s;
  if (form >= 2) beside(&side, offline, n, champion);
  if (champion && form) {
    big_logo(champion, cx, up - (form == 1 ? 84 : 74), form == 1 ? 130 : 118);
    text(cx, down + 6, u"CHAMPION", 24, w, NOW, MIDDLE);
  } else if (offline) {
    e = put_number(e, (int)done); e = put(e, u" OF "); put_number(e, (int)n);
    text(cx, down + 6, s, 26, w, NOW, MIDDLE);
    text(cx, down + 34, u"GAMES PLAYED", 18, w, OVER, MIDDLE);
  }
  U left = last_round - g.round;
  detail(&g, &foot, left);
  if (offline) {
    U ready = !g.played && g.team[0] && g.team[1];
    prompt(B_A, ready ? GAME2(0xc6d10, g.round, g.slot) ? u"PLAY GAME" : u"SIMULATE GAME" : u"");
  } else if (here == 0x57cea8) { prompt(B_A, TAKEN == ~0u ? u"TAKE TEAM" : u"SWAP"); prompt(B_START, u"SEND"); }
  prompt(B_PAD, u"CHOOSE GAME");
  prompt(B_B, u"BACK");
  page_end();
}
