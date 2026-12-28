// MyNFL schedule: the season of one club on the left, the chosen game on the right. Draw entry of the desk page 0xAE3750.
#include "positions.h"
#include "menu.h"
#include "week.h"
#include "playoffs.h"
typedef U (FAST *Pair)(U, U);
typedef U (FAST *One)(U);
// The first club of the game's record is the HOME club: 0x263EC0 prints "%s vs. %s" for it and "%s at %s" for the other.
#define HOME(w, g)  ((Pair)0xc4e00)(w, g)
#define AWAY(w, g)  ((Pair)0xc4e20)(w, g)
#define STATE(w, g) ((Pair)0xc4fd0)(w, g)          // 3 = played
#define SCORE_H(w, g) ((Pair)0xc5110)(w, g)
#define SCORE_A(w, g) ((Pair)0xc5150)(w, g)
#define FIND(team, w) ((Pair)0xc6920)(team, w)     // 0xffff = no game
#define KNOWN_H(w, g) ((Pair)0xc4f90)(w, g)
#define KNOWN_A(w, g) ((Pair)0xc4fb0)(w, g)
#define TABLE 0xc177f0
#define VIEW V(0xc177ec)
#define NICK(t) ((Text)V((t) + 0x104))

// What only changes with the chosen row or the week is kept here, not worked out in every picture.
typedef struct { Follow row; int value[2][3]; U man[2][3]; int grade[2][3]; W start[24]; } Kept;
_Static_assert(sizeof(Kept) <= 128, "room in build.py");
Kept schedule_state;
#define kept schedule_state
void look_again(void) { kept.row.key = 0; }     // another page was open: a trade or a cut may have changed the players to watch
// The season's length is the byte at 0x5151C4 (17, or 18 with the longer season); 0xE576B0 is only the row limit of the
// current part of the year (found by a6a51: a lost conference game stood as SUPER BOWL).
#define SEASON (*(volatile unsigned char *)0x5151c4)

// Wins, losses and ties of all clubs in one pass over the season's own table. The game's three functions (0xC7720,
// 0xC7750, 0xC7780) go through it anew for every club; 18 rows of that were 87 % of the page's cost.
typedef struct { unsigned char n[32][3]; } Records;
static void count(Records *r) {
  unsigned char *z = (unsigned char *)r;
  for (int i = 0; i < 96; i++) z[i] = 0;
  for (U w = 0; w < SEASON; w++) for (U g = 0; g < 17; g++) {     // playoff games are no part of a record
    const unsigned char *d = (const unsigned char *)(0xe57c40 + (w * 17 + g) * 8);
    if (d[0] != 3 || d[1] >= 32 || d[2] >= 32) continue;
    int a = SCORE_H(w, g), h = SCORE_A(w, g);        // a: club d[1], h: club d[2]
    r->n[d[1]][a > h ? 0 : a < h ? 1 : 2]++;
    r->n[d[2]][h > a ? 0 : h < a ? 1 : 2]++;
  }
}
static W *record(W *at, const Records *r, U team) {
  for (int i = 0; i < 32; i++) if (V(0xe5786c + 4 * i) == team) {
    const unsigned char *n = r->n[i];
    at = put_number(at, n[0]); *at++ = '-';
    at = put_number(at, n[1]);
    if (n[2]) { *at++ = '-'; at = put_number(at, n[2]); }
    return at;
  }
  *at = 0;
  return at;
}
static U club_index(U team) {
  U i = 0;
  while (i < 32 && V(0xe5786c + 4 * i) != team) i++;
  return i;
}
static W *date(W *at, U w, U g) {
  const unsigned char *d = (const unsigned char *)((Pair)0xc4f10)(w, g);
  if (d[3] - 1u >= 12 || d[4] - 1u >= 31) return put(at, u"TBD");       // no day of the calendar: never a wrong one
  at = put(at, (Text)V(0xac6084 + 4 * d[3]));
  *at++ = ' ';
  return put_number(at, d[4]);
}
// Offense, defense and overall as Team Select prints them on this disc; the build puts the addresses in.
extern const U rating_calls[3];
static int grade(U man) { return ((int (FAST *)(U))0x246d90)(man); }
// The best healthy starter among some positions. 0xC3D30 gives the n-th man of a position in the chart's order.
static U best(U team, const unsigned char *pos, int n, int *value) {
  U top = 0;
  *value = -1;
  for (int i = 0; i < n; i++) for (int k = 0; k < 12; k++) {
    U man = ((U (FAST *)(U, U, U))0xc3d30)(team, k, pos[i]);
    if (!man) break;
    if (V(man + 0x20) >> 31) continue;           // out injured
    int v = grade(man);
    if (v > *value) { *value = v; top = man; }
  }
  return top;
}
static void look_up(const U *team) {
  static const unsigned char qb[] = {0}, ball[] = {7, 3, 9}, def[] = {4, 5, 6, 11, 15, 16};
  static const unsigned char *const lists[] = {qb, ball, def};
  static const unsigned char sizes[] = {1, 3, 6};
  for (int i = 0; i < 2; i++) for (int k = 0; k < 3; k++) {
    kept.value[i][k] = (int)(((float (FAST *)(U))rating_calls[k])(team[i]) * 100);
    kept.man[i][k] = best(team[i], lists[k], sizes[k], &kept.grade[i][k]);
  }
}
static void scores_by_quarter(float l, float r, float y, U w, U g, const U *team, const int *score) {
  static const Text names[] = {u"1", u"2", u"3", u"4", u"OT"};
  const unsigned char *q = (const unsigned char *)(0xe587f0 + (w * 17 + g) * 10);      // five of the home club, five of the other
  U n = q[4] || q[9] ? 5 : 4;
  float step = 74, x0 = r - 90 - n * step;
  heading(l, x0, y, u"BY QUARTER");
  for (U k = 0; k < n; k++) text(x0 + step * k + 37, y, names[k], 20, 0, OVER, MIDDLE);
  text(r, y, u"TOTAL", 20, 0, OVER, RIGHT);
  for (int i = 0; i < 2; i++) {
    y += 50;
    U c = score[i] >= score[!i] ? NORMAL : DONE;
    text(l, y, NICK(team[i]), 24, x0 - l, c, LEFT);
    for (U k = 0; k < n; k++) number(x0 + step * k + 37, y, q[(i ? 0 : 5) + k], 24, OVER, MIDDLE);
    number(r, y, score[i], 24, c, RIGHT);
  }
}
// The plays that counted. The game keeps them for the running week only (0xE5968C, one place per quarter and overtime).
static float plays(float l, float r, float y, U w, U g, U draw) {      // returns where it ends
  U any = 0;
  if (w != league_week()) return y - 50;
  for (U k = 0; k < 5; k++) {
    if (!((Pair)0xc5c60)(g, k)) continue;
    const U *now = (const U *)(0xe5968c + (g * 5 + k) * 28);
    U same = 0, total = now[0] - 12 < 3;         // the game writes the best play so far again when a quarter had no better one
    for (U j = 0; j < k && !same && !total; j++) { same = 1; for (U i = 0; i < 7; i++) if (now[i] != now[i - 7 * (k - j)]) same = 0; }
    // Yards of a whole game so far (12 rushing, 13 passing, 14 receiving) grow with every quarter: only the man's last count stays.
    // A receiver stands in word 2, the others in word 1.
    U who = now[0] == 14 ? 2 : 1;
    for (U j = k + 1; j < 5 && !same; j++) same = total && now[0] == now[7 * (j - k)] && now[who] == now[7 * (j - k) + who];
    if (same) continue;
    if (!any && draw) heading(l, r, y, u"BIG PLAYS");
    any = 1;
    y += 44;
    if (!draw) continue;
    Text name = (Text)((Pair)0x134360)(g, k);
    text(l, y, name, 24, 300, NORMAL, LEFT);
    text(r, y, big_play(g, k), 20, 300, OVER, RIGHT);
  }
  return any ? y : y - 50;
}
static U late(U w) { return w >= SEASON && V(0xe576a4) != 7; }

// Is the game's archive of portraits open here, with this player in it? Its own question (0xE7240): a headshot's number may have five digits; 0 is nobody's.
static U has_photo(U man) { return *(volatile unsigned short *)(man + 6) && ((U (FAST *)(U, U))0xe7240)(0xe6a3a0, man); }
// A round of the playoffs whose teams are not known yet: the mark of this season's Super Bowl (the real one, our own design up to LXX,
// after that the league's without a number), for the other rounds the league's shield, until ratings and players take the place.
// LOGOS is open on every page of the menus and has them all. The first season stands in the program (0x3204AD, eleven more than it).
extern void crest(U picture, float x0, float x1, float y0, float y1, U tint);      // core.c, in the game's own units
static void to_come(const Area *p, U w) {
  if (!late(w)) return;
  float x = (p->x0 + p->x1) / 2, y = (356 + p->y1) / 2, h = (p->y1 - 356) * .78f;
  int k = (int)V(0x3204ad) - 11 + (int)V(0xe576b8) - 1965, n = k - 60;
  glass(p->x0, 356, p->x1, p->y1, 0, 0);
  if (h > 256) h = 256;                                        // a mark is never drawn larger than it is
  if (w == SEASON + 3) {
    W name[24], *e = put(name, u"logo_");
    if (n < 1 || n > 10) e = put(e, u"SB");
    else {
      e = put(e, n == 10 ? u"LXX" : u"LX");
      if (n < 10) e = put(e, n == 9 ? u"IX" : n == 4 ? u"IV" : n >= 5 ? u"V" : u"");
      for (int i = n == 10 || n == 9 || n == 4 ? 0 : n % 5; i > 0; i--) *e++ = 'I';
    }
    put(e, u"_0");
    U t = ((U (FAST *)(Text, U, Text))0x449e0)(u"LOGOS", 0x52545854, name);
    if (t) { crest(t, (x - h / 2) * (640 / page_w), (x + h / 2) * (640 / page_w), (y - h / 2) * (448.f / 960), (y + h / 2) * (448.f / 960), ~0u); return; }
  }
  shield(x, y, h);
}
// whole = with the players to watch, down to the end of the area; else it ends behind the ratings. 2 = only where the
// portraits are at hand.
static void preview(const Area *p, const Records *all, U w, U g, U whole) {
  U team[] = {AWAY(w, g), HOME(w, g)}, known[] = {KNOWN_A(w, g), KNOWN_H(w, g)};
  U played = STATE(w, g) == 3;
  int score[] = {SCORE_A(w, g), SCORE_H(w, g)};
  // The chosen game as our scorebar shows a game: away left, home right, glow at the ends, holder and capsule between.
  float l0 = p->x0, r0 = p->x1, l = l0 + 28, r = r0 - 28, mid = (l0 + r0) / 2, x[] = {l0 + 122, r0 - 122};
  U both = known[0] && known[1] && team[0] && team[1];
  W b[40];
  Sides c;
  sides(known[0] ? team[0] : 0, known[1] ? team[1] : 0, &c);
  glass(l0, 110, r0, 344, c.wing[0], c.wing[1]);
  // A long name of the week (PRESEASON WEEK 1, a round of the playoffs) makes the holder reach over both logos: then they stand under it.
  week_put(b, w);
  float hold = week_room(b, 20, 156), out = played ? 92 : 122, high = played ? 112 : 144, low = 190;
  if (hold / 2 > mid - l0 - out - high / 2 + 12) { high = 104; low = 213; }
  for (int i = 0; i < 2; i++) {
    if (!known[i] || !team[i]) {
      U lowest = late(w) && playoff_unknown(w, g, !i)[0] == 'L';
      float room = mid - 83 - l0, at = room < 244 ? l0 + room / 2 + 4 : x[0], size = room < 244 ? 23 : 28;      // left of the date; MyCareer's box is narrow
      text(lowest ? at : x[i], lowest ? 184 : 200, lowest ? u"LOWEST" : u"TBD", lowest ? size : 34, 0, OVER, MIDDLE);
      if (lowest) text(at, 184 + size + 7, u"SEED LEFT", size, 0, OVER, MIDDLE);
      continue;
    }
    logo(team[i], i ? r0 - out : l0 + out, low, high);
    text(x[i], 288, NICK(team[i]), 26, 220, played && score[i] < score[!i] ? NORMAL : NOW, MIDDLE);
    record(b, all, team[i]);
    text(x[i], 320, b, 20, 0, NORMAL, MIDDLE);
    if (played) number(mid + (i ? 126 : -126), 196, score[i], 48, score[i] >= score[!i] ? NOW : NORMAL, MIDDLE);
  }
  week_put(b, w);
  holder_in(mid, 111, hold, 44, c.plate[1], b, 20);
  date(b, w, g);
  capsule(mid, 196, 150, 46, played ? u"FINAL" : b, 24);
  text(mid, 288, week_between(w), 20, 0, NORMAL, MIDDLE);
  if (!both) { if (whole) to_come(p, w); return; }
  if (!played) { follow(&kept.row, team[0] ^ team[1] * 3 ^ w << 24); if (!kept.row.rested) look_up(team); }
  if (whole == 2 && !(kept.man[1][0] && has_photo(kept.man[1][0]))) whole = 0;
  glass(l0, 356, r0, played ? plays(l, r, 550, w, g, 0) + 34 : whole ? p->y1 : 540, 0, 0);
  if (played) { scores_by_quarter(l, r, 392, w, g, team, score); plays(l, r, 550, w, g, 1); return; }
  static const Text names[] = {u"OFFENSE", u"DEFENSE", u"OVERALL"};
  float y = 388;
  heading(l, r, y, u"TEAM RATINGS");
  for (int k = 0; k < 3; k++) {
    y += 40;
    for (int i = 0; i < 2; i++) number(x[i], y, kept.value[i][k], 26, kept.value[i][k] > kept.value[!i][k] ? NOW : DONE, MIDDLE);
    text(mid, y, names[k], 20, 0, OVER, MIDDLE);
  }
  if (!whole) return;
  y += 52;
  heading(l, r, y, u"PLAYERS TO WATCH");
  y += 24;
  float room = (p->y1 - 12 - y) / 3, face = room - 8;
  U ready = kept.row.rested >= 8;                 // text first, then one face after the other
  for (int k = 0; k < 3; k++, y += room) for (int i = 0; i < 2; i++) {
    U man = kept.man[i][k];
    float x0 = i ? mid + 14 : l, x1 = i ? r : mid - 14;
    if (!man) continue;
    Area f = {x0, y, x0 + face, y + face};
    ready = photo(&f, ready ? man : 0, team[i]) && ready;
    U pos = *(unsigned char *)(man + 0x35);
    text(x0 + face + 16, y + face * .25f, (Text)V(man + 0x14), 22, x1 - x0 - face - 16, NORMAL, LEFT);
    text(x0 + face + 16, y + face * .77f, position_short(pos), 20, 0, OVER, LEFT);
    number(x1, y + face * .77f, kept.grade[i][k], 22, NORMAL, RIGHT);
  }
}
// The game keeps for every game whether you play it yourself (1) or it is simulated. A turns that over; the old page
// showed it as a check mark.
static U open_game(U w, U g) { return g != 0xffff && STATE(w, g) != 3; }
static void mode(float x, float y, U w, U g, const Row *look) {
  if (!open_game(w, g)) return;
  U mine = STATE(w, g) == 1;
  text(x, y, mine ? u"PLAY" : u"SIM", 20, 0, mine ? look->text : look->soft, LEFT);
}
// Once the running stage has no game left, START begins the next one (the old page: "to start Playoffs", 0x24C2F0).
static Text next_stage(void) {
  U s = V(0xe576a4), last = s == 8 ? SEASON : SEASON + 4u;
  for (U w = s == 9 ? SEASON : 0; w < last; w++) if (!((One)0xc6e00)(w)) return 0;
  if (s == 9 && STATE(SEASON + 3, 0) != 3) return 0;            // a round without its games yet counts as over, too
  return s == 7 ? u"START SEASON" : s == 8 ? u"START PLAYOFFS" : s == 9 ? u"START OFFSEASON" : 0;
}
static void buttons(U w, U g, Text triggers, Text other) {
  prompt(B_A, open_game(w, g) ? STATE(w, g) == 1 ? u"SET TO SIM" : u"SET TO PLAY" : u"");
  // START's window by week: PLAY, GAMECAST and SIM GAME only when one of the player's own games is set to PLAY there
  // (0xC6DA0), SIM WEEK while the week isn't over (0xC6E00), then only the rest of the season.
  U own = ((One)0xc6da0)(w), s = V(0xe576a4);
  Text next = next_stage();
  if (next) prompt(B_START, next);
  else if (!own && ((One)0xc6e00)(w)) prompt(B_START, s == 7 ? u"SIM PRESEASON" : s == 9 ? u"SIM PLAYOFFS" : u"SIM SEASON");
  else { week_put(put(kept.start, own ? u"PLAY " : u"SIM "), w); prompt(B_START, kept.start); }
  prompt(B_TRIGGERS, triggers);
  prompt(B_WHITE_BLACK, other);
  if (((U (*)(void))0x1345e0)()) prompt(B_RIGHT_CLICK, u"SPORTSCENTER");      // the game's own test: this week's show is waiting
  prompt(B_B, u"BACK");
}
// What stands under DATE, RESULT or both: only what the rows in sight really hold.
static void when(float x, U dates, U results) {
  text(x, 130, !results ? u"DATE" : dates ? u"DATE / RESULT" : u"RESULT", 18, 0, OVER, RIGHT);
}
static float first_row(const Body *b, U n, U cursor, U *first, U *fit) {
  *fit = (U)((b->list.y1 - 154) / 48);
  *first = n <= *fit || cursor <= *fit / 2 ? 0 : cursor - *fit / 2;
  if (n > *fit && *first > n - *fit) *first = n - *fit;
  return 154;
}
// The club's next open game for any page of MyNFL; 0 = there is none (off-season, season over), nothing drawn.
U next_match(const Area *p, U team, U whole) {
  if (!team || V(0xe576a4) - 7 > 2) return 0;
  for (U w = 0; w < SEASON + 4u; w++) {
    U g = FIND(team, w);
    if (!open_game(w, g)) continue;
    Records all;
    count(&all);
    preview(p, &all, w, g, whole);
    return 1;
  }
  return 0;
}
// The box of one game for a page of its own (MyCareer).
void match_box(const Area *p, U w, U g, U whole) {
  Records all;
  count(&all);
  preview(p, &all, w, g, whole);
}
// A round of the playoffs in which the club of the page has no game: why, and what its conference plays then.
static void round_line(float x0, float x1, float y, const Records *all, U w, U g, U visitor, U played) {
  U home = !visitor, team = home ? HOME(w, g) : AWAY(w, g);
  int mine = home ? SCORE_H(w, g) : SCORE_A(w, g), his = home ? SCORE_A(w, g) : SCORE_H(w, g);
  if (!PLAYOFF_KNOWN(w, g, visitor)) { text(x0 + 100, y, playoff_unknown(w, g, visitor), 22, 0, OVER, LEFT); return; }
  U c = played && mine < his ? DONE : NOW;
  W s[16];
  number(x0 + 26, y, (int)playoff_seed(PLAYOFF_GAME(w, g, 1 + visitor)), 20, OVER, MIDDLE);
  (c == DONE ? logo_faded : logo)(team, x0 + 68, y, 54);
  text(x0 + 104, y, NICK(team), 26, 250, c, LEFT);
  record(s, all, team);
  text(x1 - 190, y, s, 20, 0, OVER, RIGHT);
  if (played) number(x1 - 30, y, mine, 36, c, RIGHT);
}
static void round_panel(const Area *p, const Records *all, U team, U w) {
  U i = club_index(team), nfc = i < 32 && PLAYOFF_NFC(i), r = w - SEASON, n = r ? 2 : playoff_firsts(), seed = i < 32 ? playoff_seed(i) : 0;
  if (r > 1) { preview(p, all, w, r == 2 ? nfc : 0, 1); return; }
  float x0 = p->x0, x1 = p->x1, y = p->y0 + 132, h = (p->y1 - y - 58) / 3;
  Text why = i < 32 ? playoff_row(i, w) : u"";
  W s[64], *e;
  glass(x0, p->y0, x1, y, wing_colour(team), 0);
  logo(team, x0 + 84, p->y0 + 66, 104);
  text(x0 + 160, p->y0 + 42, why[0] == 'N' || why[0] == 'T' ? week_playoffs(r) : why, 32, x1 - x0 - 184, NOW, LEFT);
  if (seed) e = put_number(put(put(s, nfc ? u"NFC" : u"AFC"), u" NUMBER "), (int)seed), put(e, u" SEED");
  else { e = put(s, NICK(team)); *e++ = ' '; *e++ = ' '; record(e, all, team); }
  text(x0 + 160, p->y0 + 80, s, 22, 0, NORMAL, LEFT);
  if (seed && !r) { date(put(s, u"DIVISIONAL GAME "), w + 1, 2 * nfc + seed - 1); text(x0 + 160, p->y0 + 108, s, 20, 0, OVER, LEFT); }
  else if (why[0] == 'T') text(x0 + 160, p->y0 + 108, why, 20, 0, OVER, LEFT);
  e = put(put(put(s, nfc ? u"NFC " : u"AFC "), week_playoffs(r)), u" GAMES");
  heading(x0 + 12, x1 - 12, y + 32, s);
  y += 58;
  for (U k = 0; k < n; k++, y += h) {
    U g = nfc * n + k, played = STATE(w, g) == 3;
    float end = y + h - 12, m = (y + end) / 2, q = (end - y) / 4;
    glass(x0, y, x1, end, 0, 0);
    round_line(x0, x1, m - q, all, w, g, 1, played);
    round_line(x0, x1, m + q, all, w, g, 0, played);
    if (!played) { date(s, w, g); capsule(x1 - 96, m, 144, 44, s, 24); }
  }
}
static void side(const Body *b, const Records *all, U w, U g, U team) {
  if (b->panel.x1 <= b->panel.x0) return;
  if (g != 0xffff) preview(&b->panel, all, w, g, 1);
  else if (team && late(w) && STATE(SEASON, 0) != 7) round_panel(&b->panel, all, team, w);
  else { glass(b->panel.x0, b->panel.y0, b->panel.x1, b->panel.y1, 0, 0); empty(&b->panel, week_number(w) ? u"BYE WEEK, NO GAME" : u"NO GAME THIS WEEK"); }
}
// View 0: all games of one week. Row = the game's own number in the week.
static U week(U *menu) {
  U w = V(0xe576c0), n = V(TABLE + 0xa4), cursor = V(TABLE + 0xbc), own = V(0xe3c0a0), first, fit;
  if (!V(0xc178f8) || !n || n > 17 || w > 21) return 0;
  W s[40], name[24], mine[48], *e;
  Records all;
  count(&all);
  week_put(name, w);
  mine[0] = 0;
  if (own) { e = put(mine, NICK(own)); *e++ = ' '; *e++ = ' '; record(week_record(e), &all, own); }
  Page p = {u"MyNFL SCHEDULE", own, own ? mine : 0, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER | PAGE_STRIP, name, 0, 0};
  Body b = page(menu, &p);
  float edge = b.list.x1 - 16, wide = b.list.x1, y = first_row(&b, n, cursor, &first, &fit);
  U dates = 0, results = 0;
  text(236, 130, u"AWAY", 18, 0, OVER, LEFT);
  text(538, 130, u"HOME", 18, 0, OVER, LEFT);
  for (U g = first; g < n && g < first + fit; g++, y += 48) {
    U on = g == cursor, played = STATE(w, g) == 3, team[] = {AWAY(w, g), HOME(w, g)}, known[] = {KNOWN_A(w, g), KNOWN_H(w, g)};
    int score[] = {SCORE_A(w, g), SCORE_H(w, g)};
    float m = y + 24;
    Row look = row(72, wide, y, y + 48, own && !played && ((known[0] && team[0] == own) || (known[1] && team[1] == own)) ? ROW_NEXT : played ? ROW_DONE : ROW_COMING, on);
    mode(96, m, w, g, &look);
    for (int i = 0; i < 2; i++) {
      float x = i ? 506 : 204;                                   // the longest name keeps its distance from AT
      if (!known[i] || !team[i]) { text(x + 2, m, late(w) ? playoff_unknown(w, g, !i) : u"TBD", 18, i ? 214 : 210, on ? INK : look.soft, LEFT); continue; }
      if (on) plate(x - 28, y + 5, x + 24, y + 43, 4, 0xff111316);
      (look.faded ? logo_faded : logo)(team[i], x - 2, m, 34);
      text(x + 32, m, NICK(team[i]), 24, i ? 214 : 190, played && score[i] < score[!i] ? look.soft : played && !on ? NORMAL : look.text, LEFT);
    }
    text(455, m, week_between(w), 18, 0, look.soft, MIDDLE);
    if (played) { e = put_number(s, score[0]); *e++ = '-'; put_number(e, score[1]); results = 1; }
    else { date(s, w, g); dates = 1; }
    text(edge, m, s, 24, 0, played && !on ? NORMAL : look.text, RIGHT);
  }
  when(edge, dates, results);
  if (dates) text(96, 130, u"MODE", 18, 0, OVER, LEFT);
  heads_line(72, wide, 148);
  buttons(w, cursor < n ? cursor : 0xffff, u"WEEK", u"TEAM SCHEDULE");
  more_rows(&b, first, n - first > fit ? n - first - fit : 0);
  side(&b, &all, w, cursor < n ? cursor : 0xffff, 0);
  page_end();
  return 1;
}
U FAST schedule(U *menu) {
  U team = V(0xe576cc), n = V(TABLE + 0xa4), cursor = V(TABLE + 0xbc), next, first, fit, dates = 0, results = 0;
  if (VIEW == 0) return week(menu);
  if (VIEW != 1 || !V(0xc178f8) || !team || !n || n > 22) return 0;
  W rec[48], fact[24], s[40], *e = put(rec, NICK(team));
  Records all;
  U me = club_index(team);
  count(&all);
  *e++ = ' '; *e++ = ' ';
  record(week_record(e), &all, team);
  // 0xE576C0 follows the row START was pressed on; the club's next open game does not.
  for (next = 0; next < n && !open_game(next, FIND(team, next)); next++) ;
  U now = league_week();                                         // the week that is played next, whoever plays in it: as the button line says
  if (now < n && !((One)0xc6e00)(now)) week_put(fact, now);
  else if (next < n) week_put(fact, next); else put(fact, week_preseason() ? u"PRESEASON OVER" : u"SEASON OVER");
  Page p = {u"MyNFL SCHEDULE", team, fact, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER | PAGE_STRIP, rec, 0, 0};
  Body b = page(menu, &p);
  float edge = b.list.x1 - 16, wide = b.list.x1, y = first_row(&b, n, cursor, &first, &fit);
  text(96, 130, u"WEEK", 18, 0, OVER, LEFT);
  text(194, 130, u"MODE", 18, 0, OVER, LEFT);
  text(286, 130, u"OPPONENT", 18, 0, OVER, LEFT);
  text(690, 130, u"RECORD", 18, 0, OVER, RIGHT);
  for (U w = first; w < n && w < first + fit; w++, y += 48) {
    U on = w == cursor, g = FIND(team, w), played = g != 0xffff && STATE(w, g) == 3;
    float m = y + 24;
    Row look = row(72, wide, y, y + 48, w == next ? ROW_NEXT : played || (g == 0xffff && w < next) ? ROW_DONE : ROW_COMING, on);
    if (late(w)) put(s, playoff_short(w)); else week_short(s, w);
    text(96, m, s, late(w) ? 21 : 24, 84, on ? INK : w == next ? NOW : look.soft, LEFT);
    if (g == 0xffff) { text(286, m, late(w) && me < 32 ? playoff_row(me, w) : week_off(w), 24, 0, on ? INK : look.soft, LEFT); continue; }
    U a = AWAY(w, g), h = HOME(w, g), away = h != team || !KNOWN_H(w, g), o = away ? h : a;      // at home first, as the game asks: an unknown visitor is number 0
    mode(194, m, w, g, &look);
    if (away ? !KNOWN_H(w, g) : !KNOWN_A(w, g)) {
      text(286, m, playoff_unknown(w, g, !away), 24, 340, on ? INK : look.text, LEFT);
      date(s, w, g); text(edge, m, s, 24, 0, look.text, RIGHT); dates = 1;
      continue;
    }
    if (on) plate(278, y + 5, 330, y + 43, 4, 0xff111316);
    (look.faded ? logo_faded : logo)(o, 304, m, 34);
    text(342, m, away ? week_between(w) : u"VS", 18, 0, look.soft, LEFT);
    text(392, m, NICK(o), 24, 212, look.text, LEFT);
    record(s, &all, o);
    text(690, m, s, 22, 80, look.soft, RIGHT);
    if (played) {
      int mine = away ? SCORE_A(w, g) : SCORE_H(w, g), his = away ? SCORE_H(w, g) : SCORE_A(w, g);
      e = put_number(s, mine); *e++ = '-'; put_number(e, his);
      text(edge, m, s, 24, 0, look.text, RIGHT);
      text(768, m, mine > his ? u"W" : mine < his ? u"L" : u"T", 24, 0, on ? INK : mine > his ? NORMAL : DONE, MIDDLE);
      results = 1;
    } else { date(s, w, g); text(edge, m, s, 24, 0, look.text, RIGHT); dates = 1; }
  }
  when(edge, dates, results);
  heads_line(72, wide, 148);
  U sel = FIND(team, cursor);
  buttons(cursor, sel, u"TEAM", u"WEEKLY SCHEDULE");
  more_rows(&b, first, n - first > fit ? n - first - fit : 0);
  side(&b, &all, cursor, sel, team);
  page_end();
  return 1;
}

// View 2, the offseason's six steps: ../mynfl_pages/offseason.c. The weak one is for viewers that draw the schedule without it.
__attribute__((weak)) U FAST offseason(U *menu) { (void)menu; return 0; }
// Stands in place of the desk's frame 0x327690 (pointers 0x522764, 0x5229A4). It has to be the whole frame: the frame
// draws its own title in front of everything before it calls the page. Whatever isn't drawn here goes on to the old one.
U FAST desk(U *menu) {
  U ours = V(V(0xc95e04) + V(0xc95dec) * 16 + 12) == 0x24c480;
  if (ours && VIEW == 2 && offseason(menu)) return 1;            // the days of the rookies' signing may end in view 0 or 1
  if (ours && VIEW < 2) {
    if (V(0xc178f8) && V(0xc177e8)) {
      // Weeks are being simulated: the old drawing moves week and cursor along, 0xC178FC = week, 0xC17900 = game.
      if (VIEW) ((U (FAST *)(U, U))0x1707c0)(TABLE, V(0xc178fc));
      else {
        ((U (FAST *)(U))0xc6a90)(V(0xc178fc));
        ((U (FAST *)(U, U))0x174df0)(TABLE, V(0xc178fc));
        ((U (FAST *)(U, U))0x1707c0)(TABLE, V(0xc17900));
      }
      if (V(0xc17904)) { ((U (FAST *)(U))0x174c70)(TABLE); V(0xc17904) = 1; }
    }
    if (schedule(menu)) return 1;
  }
  return ((U (FAST *)(U *))0x327690)(menu);
}
