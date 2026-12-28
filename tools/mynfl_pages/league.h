// What the MyNFL pages have in common: the league's own data. Everything is static, a page takes what it needs.
#pragma once
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#include "../menu_look/shown.h"
#include "../menu_look/week.h"
typedef U (FAST *One)(U);
typedef U (FAST *Pair)(U, U);
typedef U (FAST *Three)(U, U, U);
#define B(a) (*(volatile unsigned char *)(a))
#define F(a) (*(volatile float *)(a))
#define CLUB V(0xe3c0a0)                          // whose menus are open; 0xE576CC is only the schedule page's own choice
// The week as the old pages count it (0x2C0290): 0xE576B4, first week 0, in the regular season never past the last one.
// NOT 0xE576C0: that is the week the schedule is turned to (0xC6AA0 next, 0xC6AD0 the one before, round the end).
#define WEEK league_week()
#define PHASE V(0xe576a4)                          // 1 to 6 off-season, 7 preseason, 8 season, 9 playoffs
#define TEAM(i) V(0xe5786c + 4 * (i))
#define DIVISION(i) V(0xe576d4 + 4 * (i))
#define NICK(t) ((Text)V((t) + 0x104))
#define HOME(w, g)  ((Pair)0xc4e00)(w, g)
#define AWAY(w, g)  ((Pair)0xc4e20)(w, g)
#define PLAYED(w, g) (((Pair)0xc4fd0)(w, g) == 3)
#define SCORE_H(w, g) ((Pair)0xc5110)(w, g)
#define SCORE_A(w, g) ((Pair)0xc5150)(w, g)
#define KNOWN(w, g) (((Pair)0xc4f90)(w, g) && ((Pair)0xc4fb0)(w, g))
#define FIND(team, w) ((Pair)0xc6920)(team, w)     // 0xffff = no game
#define MONEY(v, to) ((Pair)0x31e580)(v, (U)(to))  // the game's own way to write money, in the disc's dollars
#define NONE 0xffffu


#include "spot.h"

// ---- the season --------------------------------------------------------------------------------------------------------
typedef struct { unsigned char n[32][3]; } Records;
// Regular season games only, as in the NFL's standings. The game's own three functions (0xC7720 and so on) add the playoffs.
#define SEASON_WEEKS (B(0x5151c4) ? (U)B(0x5151c4) : 17u)
static void no_games(Records *r) {
  unsigned char *z = (unsigned char *)r;
  for (int i = 0; i < 96; i++) z[i] = 0;
}
static void count_played(Records *r) {               // in the preseason: its games
  no_games(r);
  for (U w = 0; w < SEASON_WEEKS; w++) for (U g = 0; g < 17; g++) {
    const unsigned char *d = (const unsigned char *)(0xe57c40 + (w * 17 + g) * 8);
    if (d[0] != 3 || d[1] >= 32 || d[2] >= 32) continue;
    int h = SCORE_H(w, g), a = SCORE_A(w, g);
    r->n[d[1]][h > a ? 0 : h < a ? 1 : 2]++;
    r->n[d[2]][a > h ? 0 : a < h ? 1 : 2]++;
  }
}
static void count(Records *r) {
  if (PHASE == 7) no_games(r); else count_played(r);       // the first rows hold preseason games then: every season's record is 0-0
}
static U index_of(U team) { for (U i = 0; i < 32; i++) if (TEAM(i) == team) return i; return NONE; }
static W *record(W *at, const Records *r, U i) {
  *at = 0;
  if (i >= 32) return at;
  at = put_number(at, r->n[i][0]); *at++ = '-';
  at = put_number(at, r->n[i][1]);
  if (r->n[i][2]) { *at++ = '-'; at = put_number(at, r->n[i][2]); }
  return at;
}
// Of a team by itself, on the page's own count: until week 1 the preseason's, as on MyNFL SCHEDULE. In a title the word stands before it.
static W *record_now(W *at, const Records *all, U i) {
  Records r;
  if (PHASE == 7) { count_played(&r); all = &r; }
  return record(at, all, i);
}
static W *title_record(W *at, U i) {
  Records r;
  count_played(&r);
  return record(week_record(at), &r, i);
}
// "@IND W34-9", in the game's own buffer. It looks back from the running week. In the offseason that is week 1 again while the table
// still holds the finished season: the result of last September stood there. So it is asked from the season's last week then.
static Text last_result(U team) {
  U phase = PHASE, end = V(0xe576b0), week = V(0xe576b4);
  if (phase < 7) { PHASE = 9; V(0xe576b0) = 22; V(0xe576b4) = 21; }
  Text s = (Text)((One)0x341eb0)(team);
  PHASE = phase; V(0xe576b0) = end; V(0xe576b4) = week;
  return s;
}
static U total(const unsigned char *n) { return n[0] + n[1] + n[2]; }
static U share(const unsigned char *n) { U t = total(n); return t ? (n[0] * 2000 + n[2] * 1000) / t : 0; }   // in 2000ths
static W *percent(W *at, const unsigned char *n) {     // .786, 1.000
  U p = (share(n) + 1) / 2;
  *at++ = p == 1000 ? '1' : 0;
  if (p != 1000) at--;
  *at++ = '.';
  p %= 1000;
  *at++ = '0' + p / 100; *at++ = '0' + p / 10 % 10; *at++ = '0' + p % 10;
  *at = 0;
  return at;
}

// How many a club has and should have at a position, as the old Team Needs page writes it (0x36FCA0): the middle between the
// game's most (0x2BD400) and fewest (0x2BD410); while the draft runs the men it has picked count too (0x323090).
static U held(U club, U c) { return ((Pair)0xc3cb0)(club, c) + (PHASE == 5 ? ((Pair)0x323090)(c, club) : 0); }
static U needed(U c) { return (((One)0x2bd400)(c) + ((One)0x2bd410)(c)) / 2; }
#define ONE_KIND_OF_LB (!((One)0x2bd400)(10))      // our discs keep all linebackers at 11

static void club_name(U t, float x, float y, float room, U c) { logo(t, x + 18, y, 32); text(x + 46, y, NICK(t), 22, room, c, LEFT); }
// The game's own order of the standings with its tie breaks (0x2A7A40), best first. The game counts the playoffs too; ours
// ends with the season, like the records beside it.
// One comparison walks through the whole schedule several times: 14 of the 15 million instructions of a standings picture
// were this (12/24), and short presses got lost. So the order is kept until something changes that the comparison reads.
// These are all the places it reads, found by running it over every pair of clubs: any loaded league, week, trade of
// clubs or new season changes one of them. A test runs it again and holds this list against what it finds.
static const struct { U from, to; } order_reads[] = {{0xe576a0, 0xe577dc}, {0xe5786c, 0xe578ec},   // the league's head, divisions, which clubs a person runs; the clubs
  {0xe57c40, 0xe57c40 + 22 * 17 * 8}, {0xe587f0, 0xe587f0 + 22 * 17 * 10}, {0xc8af5c, 0xc8af64}};      // games, their points; a pair already decided
typedef struct { U key, known; unsigned char club[8][4]; } Places;
extern Places places_kept;
static U division_in_order(U d, U *clubs) {           // d 0 to 7; gives the number of clubs
  U n = 0, key = 1;
  for (U i = 0; i < 5; i++) for (const U *p = (const U *)order_reads[i].from; p < (const U *)order_reads[i].to; p++) key = (key ^ *p) * 0x01000193;
  if (places_kept.key != key) { places_kept.key = key; places_kept.known = 0; }
  if (places_kept.known >> d & 1) {
    for (; n < 4 && places_kept.club[d][n] < 32; n++) clubs[n] = TEAM(places_kept.club[d][n]);
    return n;
  }
  for (U i = 0; i < 32; i++) if (DIVISION(i) == d && n < 4) clubs[n++] = TEAM(i);
  U weeks = PHASE == 7 ? V(0xe576b0) : SEASON_WEEKS;     // rows to look at; games not played yet do not count
  for (U gap = n / 2; gap; gap /= 2)                      // in the game's own steps (0x2A7C40): three clubs that beat each other in a circle come out alike
    for (U i = gap; i < n; i++) for (U k = i; k >= gap && !((Three)0x2a7a40)(clubs[k - gap], clubs[k], weeks); k -= gap) {
      U t = clubs[k]; clubs[k] = clubs[k - gap]; clubs[k - gap] = t;
    }
  for (U i = 0; i < 4; i++) places_kept.club[d][i] = i < n ? index_of(clubs[i]) : NONE;
  places_kept.known |= 1u << d;
  return n;
}
// Beside the club's logo: its record in large figures, below it the place in the division. Before week 1 nobody has a place yet.
static __attribute__((unused)) void record_and_place(float x, const Records *all, U me) {
  static const Text places[] = {u"1ST", u"2ND", u"3RD", u"4TH"};
  U i = index_of(me), d = DIVISION(i), club[4], k = 0;
  W s[48];
  record_now(s, all, i);
  text(x, 204, s, 60, 380, NOW, LEFT);
  if (d < 8) division_in_order(d, club);
  while (k < 3 && club[k] != me) k++;
  if (PHASE == 7) put(s, u"IN THE PRESEASON"); else put(put(put(s, places[k]), u" IN THE "), (Text)V(0x4f0fc0 + 4 * (d & 7)));
  text(x, 272, s, 24, 390, NORMAL, LEFT);
}
// Glass on the right side of a page, as wide as on the schedule. Colours: club light at the ends, 0 = none.
#define PANE_X0 (page_w * .55f + 14)
#define PANE_X1 (page_w - 72)
#define PANE_MID ((PANE_X0 + PANE_X1) / 2)
static void pane(float y0, float y1, U left, U right) { glass(PANE_X0, y0, PANE_X1, y1, left, right); }
// A game as the scorebar shows it: away left, home right, club light at the ends, holder and capsule between.
static void game_card(const Records *all, U w, U g, Text label) {
  U team[] = {AWAY(w, g), HOME(w, g)}, over = PLAYED(w, g);
  int score[] = {SCORE_A(w, g), SCORE_H(w, g)};
  float mid = PANE_MID, x[] = {PANE_X0 + 122, PANE_X1 - 122};
  W s[48];
  Sides pair;
  sides(team[0], team[1], &pair);
  pane(110, 344, pair.wing[0], pair.wing[1]);
  for (int i = 0; i < 2; i++) {
    logo(team[i], over ? i ? PANE_X1 - 92 : PANE_X0 + 92 : x[i], 190, over ? 112 : 144);
    text(x[i], 288, NICK(team[i]), 26, 204, over && score[i] < score[!i] ? NORMAL : NOW, MIDDLE);
    record_now(s, all, index_of(team[i]));
    text(x[i], 320, s, 20, 0, NORMAL, MIDDLE);
    if (over) number(mid + (i ? 126 : -126), 196, score[i], 48, score[i] >= score[!i] ? NOW : NORMAL, MIDDLE);
  }
  holder_in(mid, 111, 176, 44, pair.plate[1], label, 20);
  const unsigned char *d = (const unsigned char *)((Pair)0xc4f10)(w, g);
  if (over) put(s, u"FINAL");
  else if (d[3] - 1u < 12) put_number(put(put(s, (Text)V(0xac6084 + 4 * d[3])), u" "), d[4]);
  else put(s, u"NEXT");
  capsule(mid, 196, 150, 46, s, 24);
  text(mid, 288, week_between(w), 20, 0, NORMAL, MIDDLE);
  week_put(s, w);
  text(mid, 320, s, 18, 190, NORMAL, MIDDLE);
}
// Pages of ESPN.com carry ESPN's own mark: the title is blank as far as the mark goes, then the words.
static void espn_title(W *to, Text words) {
  U n = 0;
  do { to[n++] = ' '; to[n] = 0; } while (n < 40 && text_width(to, 36) < 172);
  put(to + n, words);
}
static void espn_mark(void) { mark(96 + 84, 50, 40); }
// Everything else a standings table shows, in one pass.
typedef struct { short points, against; unsigned char home[3], road[3], division[3], conference[3]; signed char streak; } More;
static void add(unsigned char *to, int mine, int his) { to[mine > his ? 0 : mine < his ? 1 : 2]++; }
static void look(More *m) {
  unsigned char *z = (unsigned char *)m;
  for (U i = 0; i < 32 * sizeof *m; i++) z[i] = 0;
  if (PHASE == 7) return;
  for (U w = 0; w < SEASON_WEEKS; w++) for (U g = 0; g < 17; g++) {
    const unsigned char *d = (const unsigned char *)(0xe57c40 + (w * 17 + g) * 8);
    if (d[0] != 3 || d[1] >= 32 || d[2] >= 32) continue;
    int score[] = {SCORE_H(w, g), SCORE_A(w, g)};
    for (int k = 0; k < 2; k++) {
      U me = d[1 + k], other = d[2 - k];
      int a = score[k], b = score[!k];
      More *r = m + me;
      r->points += a; r->against += b;
      add(k ? r->road : r->home, a, b);
      if (DIVISION(me) == DIVISION(other)) add(r->division, a, b);
      if (DIVISION(me) / 4 == DIVISION(other) / 4) add(r->conference, a, b);
      r->streak = a == b ? 0 : a > b ? (r->streak > 0 ? r->streak + 1 : 1) : r->streak < 0 ? r->streak - 1 : -1;
    }
  }
}
static W *three(W *at, const unsigned char *n) {
  at = put_number(at, n[0]); *at++ = '-';
  at = put_number(at, n[1]);
  if (n[2]) { *at++ = '-'; at = put_number(at, n[2]); }
  return at;
}
static void where(W *fact) { if (PHASE - 1 < 6) put(fact, (Text)V(0xac6044 + 12 * (PHASE - 1) + 4)); else week_put(fact, WEEK); }

// Does the game's archive of photos hold this man? Its own question (0xE7240), so that every number counts: the real headshots begin
// at 30000. Number 0 is nobody's (the disc's "0000" is some man of 2004). 0 also while it is not open. If he is only on his way from the disc the answer is yes, and photo() shows the club's field
// until he is there; without a photo the club's logo stands there.
static inline U photographed(U man) { return man && *(volatile W *)(man + 6) ? ((U (FAST *)(U, U))0xe7240)(0xe6a3a0, man) : 0; }
static inline void face_or_logo(const Area *f, U man, U team) {
  float w = f->x1 - f->x0, h = f->y1 - f->y0;
  if (photographed(man)) photo(f, man, team); else logo(team, (f->x0 + f->x1) / 2, (f->y0 + f->y1) / 2, (w < h ? w : h) * .8f);
}
