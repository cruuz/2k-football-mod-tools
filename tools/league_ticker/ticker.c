// The league ticker: ESPN mark, category name, then the league's news running from right to left. One category at a time;
// when its last entry has left the picture the next one that has something to say comes on. Full names, one letter size.
// Drawn with the menu core's functions (tools/menu_look/menu.h) in the pixels of its measure sheet, 60 high.
// The place it has reached is kept outside of any page, so it runs on while the person goes from page to page.
#include "menu.h"
#include "../menu_look/positions.h"
#include "../menu_look/week.h"
typedef U (FAST *Pair)(U, U);
typedef U (FAST *One)(U);
typedef int (__attribute__((stdcall)) *Quarters)(U, U);
#define NICK(t) ((Text)V((t) + 0x104))
#define WEEK league_week()
#define DRAFTING (V(0xe576a4) == 5)                // the league is in its draft: the picks and nothing else
#define ROWS 600
#define ROW(i) (0xe3f070 + 12 * (i))               // the game's own list of the league's moves, saved with the league
#define SPEED (MENUS ? 130.f : 160.f)              // pixels a second; in a game the strip only shows while the teams stand and play
#define ATATIME 12                                 // entries of one category before the next one has its turn

enum { SCORES, STANDINGS, SIGNINGS, TRADES, PLAYOFFS, RELEASES, INJURIES, COMING, LEADERS, DRAFT, KINDS };
static const Text names[] = {u"SCORES", 0, u"SIGNINGS", u"TRADES", 0, u"RELEASES", u"INJURIES", u"NEXT GAME", u"LEAGUE LEADERS", u"DRAFT PICKS"};
static const unsigned short wanted[] = {0, 0, 1 << 1 | 1 << 3 | 1 << 5 | 1 << 6, 1 << 7, 0, 1 << 8 | 1 << 9 | 1 << 2, 1 << 10 | 1 << 12, 0, 0, 1 << 4};
static const struct { unsigned char field, half; Text name; } stats[] = {
  {8, 0, u"PASSING YARDS"}, {2, 0, u"RUSHING YARDS"}, {13, 0, u"RECEIVING YARDS"}, {19, 1, u"SACKS"}, {20, 0, u"INTERCEPTIONS"}};
#define STATS 5

typedef struct { U man; int value; } Best;
typedef struct {
  float pen, line_y, end;                          // while drawing
  U key, clock, kind, club, shown;
  U at;                                            // the entry at the left, in its category's own counting
  U next[KINDS];                                   // where each category goes on when its turn comes again
  float x;                                         // left end of entry `at`
  Best best[STATS][3];
  U tick, seen, league;                            // pictures so far; the results and the league the order below is made of
  unsigned char ready, list, base, size;           // clubs in `order`; the list being sorted in `build`, where it begins, how long it is
  signed char near[17];                            // how close each game of the week is to the person's club, 0 to 4
  unsigned char rec[32][3], order[16], build[16];  // won, lost, tied; the person's conference as the playoffs would see it: the division winners, then the rest
  unsigned char mine[4];                           // the own division from first to last
  signed char gap, turn, here;                     // where the sorting is
  U total;                                         // the season's results when the leaders were collected
} Ticker_state;
_Static_assert(sizeof(Ticker_state) <= 384, "TICKER_BYTES");
extern Ticker_state ticker_state;
#define T ticker_state
#define NONE 0xffffu
#define NO_CLUB 255
#ifndef TODAY
#define TODAY WEEK
#define NEXT_FROM WEEK
#define MENUS 1                                    // 0: the strip of a game has no moves, leaders and picks
#define SCORES_OF scores_week()
#define MARKS 0xe89dd0                             // the file with the small club marks: "FRMINI", 34 in memory
#endif

// ---- what there is to say --------------------------------------------------------------------------------------------
// Entries are counted twice over: first the ones of the person's own clubs (0 to n - 1), then all others (from n on).
#define CLUB(i) V(0xe5786c + 4 * (i))
#define HUMAN(i) V(0xe5775c + 4 * (i))             // set for a club that a person runs
#define OWN 4096                                   // injuries: 128 places for each club, 65 on the roster (preseason) and 63 injured reserve
#define ROSTER 65
static U own(U team) {
  for (U i = 0; i < 32; i++) if (CLUB(i) == team) return HUMAN(i) != 0;
  return 0;
}
static U own_man(U i) {
  U team = CLUB(i >> 7), k = i & 127;
  if (!team) return 0;
  if (k >= ROSTER) return ((Pair)0x246ec0)(team, k - ROSTER);
  return k < *(unsigned char *)(team + 0x11c) ? V(team + 4 * k) : 0;
}
#define GAME(w, g) ((const unsigned char *)(0xe57c40 + ((w) * 17 + (g)) * 8))   // +1 the home club's number, +2 the other's
#define LAST (*(const unsigned char *)0x5151c4)    // weeks of the regular season
#define STAGE V(0xe576a4)                          // 7 preseason, 8 the season, 9 playoffs
#define DIVISION(i) V(0xe576d4 + 4 * (i))          // 0 to 3 NFC, 4 to 7 AFC
static U played(U w, U g) { return ((Pair)0xc4fd0)(w, g) == 3; }
static U me(void) { for (U i = 0; i < 32; i++) if (CLUB(i) && HUMAN(i)) return i; return NONE; }
#ifdef GAME_ON                                     // during a game nothing may tell more than the strip has shown
static U known(U w, U g) {                         // 0 not yet, 1 to 5 = after that quarter, 6 = final
  if (!played(w, g)) return 0;
  if (w != TODAY) return 6;
  if (g == V(0xe576bc)) return 0;
  const unsigned char *d = GAME(w, g), *own_game = GAME(w, V(0xe576bc));
  if (d[6] >= 9 && d[6] < 12 && own_game[6] < 9 && d[4] == own_game[4]) return 6;      // 9:30 in the morning: the program takes it for the evening
  return ((U (__attribute__((stdcall)) *)(U))0x100580)(g);
}
#else
#define known(w, g) (played(w, g) ? 6u : 0u)
#endif
// ---- records and places ----------------------------------------------------------------------------------------------
static void forget(void) {                         // the leaders are looked up again
  T.club = 0;
  for (U i = 0; i < STATS; i++) for (U k = 0; k < 3; k++) T.best[i][k].value = 0;
}
static int number_of(U p, U s) {                   // regular season numbers, as the League Leaders page reads them
  U kept = V(0xbd7f98);
  V(0xbd7f98) = 0;
  int n = ((int (FAST *)(U, U))0x14ee40)(p, stats[s].field);
  V(0xbd7f98) = kept;
  return n;
}
static void count(void) {
  U total = 0;
  for (U i = 0; i < 32; i++) for (U k = 0; k < 3; k++) T.rec[i][k] = 0;
  for (U w = 0; w < LAST; w++) for (U g = 0; g < 17; g++) {
    const unsigned char *d = GAME(w, g);
    if (d[1] >= 32 || d[2] >= 32 || known(w, g) != 6) continue;
    int a = ((Pair)0xc5110)(w, g), b = ((Pair)0xc5150)(w, g);
    total = total * 31 + 64 * a + b + 1;           // not only how many: another league has other results in the same week
    T.rec[d[1]][a > b ? 0 : a < b ? 1 : 2]++;
    T.rec[d[2]][b > a ? 0 : b < a ? 1 : 2]++;
  }
  if (!MENUS || total == T.total) return;
  T.total = total;                                 // somebody has played
  forget();
}
static int games(U i) { const unsigned char *n = T.rec[i]; return n[0] + n[1] + n[2]; }
static int points(U i) { return 2 * T.rec[i][0] + T.rec[i][2]; }
static U open_today(U i) {                         // its game of today isn't told to the end yet
  for (U g = 0; g < 17; g++) { const unsigned char *d = GAME(TODAY, g); if ((d[1] == i || d[2] == i) && d[0] != 7) return known(TODAY, g) != 6; }
  return 0;
}
static U better(U a, U b) {                        // more won; if level, the game's own rules for its playoff places
  int x = points(a) * (games(b) + !games(b)), y = points(b) * (games(a) + !games(a));
  if (x != y) return x > y;
  U weeks = LAST;
  if (TODAY < LAST) weeks = TODAY + !(open_today(a) || open_today(b));
  return ((U (FAST *)(U, U, U))0x2a7a40)(CLUB(a), CLUB(b), weeks);
}
// Clubs with the same record can beat each other in a circle, so the places hang on the way of sorting. This is the game's
// (0x2A7D60, its Playoff Picture page): every division by itself, the four winners, then the other twelve; each list begins in
// the order of the club numbers and is sorted with halving gaps (0x2A7C40).
static void next_list(U own_club) {
  U l = T.list++, conference = DIVISION(own_club) & 4, all = T.base + T.size, n = 0, in = 0;
  if (l && l < 5 && T.size && DIVISION(T.build[T.base]) == DIVISION(own_club)) for (U k = 0; k < 4; k++) T.mine[k] = k < T.size ? T.build[T.base + k] : NO_CLUB;
  if (l < 4) {
    U division = ((l + 3) & 3) | conference;
    T.base = all;
    for (U i = 0; i < 32; i++) if (CLUB(i) && DIVISION(i) == division && all + n < 16) T.build[all + n++] = i;
    T.size = n;
  } else if (l == 4) {
    unsigned char first[4];
    for (U k = 0; k < all; k++) if (!k || DIVISION(T.build[k]) != DIVISION(T.build[k - 1])) { first[n++] = T.build[k]; in |= 1u << T.build[k]; }
    for (U k = 0; k < n; k++) T.build[k] = first[k];
    T.base = 0; T.size = n;
    for (U i = 0; i < 32; i++) if (CLUB(i) && (DIVISION(i) & 4) == conference && !(in >> i & 1) && n < 16) T.build[n++] = i;
    for (; n < 16; n++) T.build[n] = NO_CLUB;
  } else if (l == 5) {
    T.base = all;
    while (all + n < 16 && T.build[all + n] != NO_CLUB) n++;
    T.size = n;
  } else {
    for (U k = 0; k < 16; k++) T.order[k] = T.build[k];
    T.ready = all;
    return;
  }
  T.gap = T.size >> 1; T.turn = T.here = 0;
}
// One comparison of the game walks through the schedule several times, 15 of them in one picture were 1.7 million
// instructions: a stutter every ten seconds, in games too. So the order is made anew only when a result, the week or the league
// changes, with one comparison a picture; until it is done the old order stands.
// What it reads (found by a6a51, running it over every pair of clubs): the league's head, divisions, which clubs a person runs;
// the clubs; the games; their points. And 0xC8AF5C, a pair it has decided itself: not in the key.
static const struct { U from, to; } order_reads[] = {{0xe576a0, 0xe577dc}, {0xe5786c, 0xe578ec}, {0xe57c40, 0xe57c40 + 22 * 17 * 8}, {0xe587f0, 0xe587f0 + 22 * 17 * 10}};
static void places(void) {
  U own_club = me();
  if (!(T.tick++ & 31)) {
    U league = CLUB(0) ^ own_club << 24, seen = TODAY + LAST * 64 + STAGE * 4096;
    for (U i = 0; i < 4; i++) for (const U *p = (const U *)order_reads[i].from; p < (const U *)order_reads[i].to; p++) seen = (seen ^ *p) * 0x01000193;
    for (U g = 0; g < 17; g++) seen = (seen << 5 | seen >> 27) + known(TODAY, g);
    if (league != T.league) T.ready = 0;
    if (league != T.league || seen != T.seen) { T.league = league; T.seen = seen; count(); T.list = T.base = T.size = T.gap = 0; }
  }
  if (own_club == NONE || STAGE == 7) return;
  if (T.list > 6) return;
  if (!T.gap) { next_list(own_club); return; }
  unsigned char *a = T.build + T.base + T.here, *b = a + T.gap;
  if (!better(*a, *b)) {
    U c = *a; *a = *b; *b = c;
    T.here -= T.gap;
    if (T.here >= 0) return;
  }
  if (++T.turn >= T.size - T.gap) { T.turn = 0; T.gap >>= 1; }
  T.here = T.turn;
}
static U ranked(void) { return STAGE == 8 && T.ready > 3 && T.order[0] != T.order[1]; }
static void nearness(U w) {                        // own games, own division, level in the race, own conference, the rest
  for (U g = 0; g < 17; g++) {
    const unsigned char *d = GAME(w, g);
    int near = 4;
    for (U h = 0; h < 32; h++) if (HUMAN(h) && CLUB(h)) for (int s = 1; s < 3; s++) {
      U c = d[s];
      if (c >= 32) continue;
      int away = points(c) - games(c) - points(h) + games(h);     // twice the games between them
      int n = c == h ? 0 : DIVISION(c) == DIVISION(h) ? 1 : (DIVISION(c) ^ DIVISION(h)) & 4 ? 4 : away <= 2 && away >= -2 ? 2 : 3;
      if (n < near) near = n;
    }
    T.near[g] = near;
  }
}
static U coming(void) {                            // the week of the person's next game
  U i = me();
  if (i == NONE) return NONE;
  for (U w = NEXT_FROM; w < LAST; w++) { U g = ((Pair)0xc6920)(CLUB(i), w); if (g < 17 && !played(w, g)) return w; }
  return NONE;
}
static U scores_week(void) {                       // this week as soon as somebody has played, else the week before
  for (U w = STAGE < 7 ? LAST + 3u : WEEK, tries = 0; tries < 2 && w < 22; w--, tries++)     // after the season the game counts from 0 again: the Super Bowl
    for (U g = 0; g < 17; g++) if (played(w, g)) return w;
  return NONE;
}
static U person(U p) { return p > 0x10000 && V(p + 0x14) > 0x10000; }
static U hurt(U p) { return V(p + 0x20) >> 31; }
static U trade_club(U first, U i) {                // the clubs of a trade: the first row's, then the other one
  U a = V(ROW(first % ROWS) + 8);
  for (U n = 0; n < 30; n++) {
    U r = ROW((first + n) % ROWS);
    if (V(r + 8) != a) return i ? V(r + 8) : a;
    if (V(r) >> 31) break;
  }
  return i ? 0 : a;
}
// The next entry from `i` on, or NONE. Moves are counted from the first of last week, so at most 600.
static U big(U p) {                                // another club's hurt man worth a line: a good one, for three weeks or more
  return (V(p + 0x20) >> 22 & 255) > 2 && ((int (FAST *)(U))0x246d90)(p) >= 80;
}
static U find(U kind, U i) {
  if (MENUS && kind == LEADERS) {
    if (T.club == 32) for (; i < STATS; i++) if (T.best[i][0].value > 0) return i;
    return NONE;
  }
  if (kind == SCORES) {
    U w = SCORES_OF;
    if (w == NONE) return NONE;
    if (!i) nearness(w);                           // the order stays as it is until all of them were on
    for (; i < 5 * 17; i++) if (T.near[i % 17] == (int)(i / 17) && known(w, i % 17)) return i;
    return NONE;
  }
  if (kind == STANDINGS) return i || !ranked() ? NONE : 0;
  if (kind == PLAYOFFS) return i || !ranked() || TODAY < 9 ? NONE : 0;      // from the tenth week on
  if (kind == COMING) return i || STAGE != 8 || coming() == NONE ? NONE : 0;
  U n = ROWS;
  if (kind == INJURIES) {                          // every hurt man of the own clubs, whenever it happened
    for (; i < OWN; i++) {
      if (!HUMAN(i >> 7)) { i |= 127; continue; }
      U p = own_man(i);
      if (person(p) && hurt(p)) return i;
    }
    n = OWN;
  }
  U from = V(0xe3f068), end = V(0xe3f06c);
  if (from >= ROWS || end > ROWS) return NONE;
  U all = (end + ROWS - from) % ROWS;
  if (MENUS && kind == DRAFT) {                             // the newest pick first; a new one doesn't move the others' numbers
    for (; i < ROWS; i++) {
      U k = ROWS - 1 - i, r = ROW((from + k) % ROWS);
      if (k < all && (V(r) & 31) == 4 && person(V(r + 4)) && V(r + 8)) return i;
    }
    return NONE;
  }
  for (; i < n + all; i++) {
    U k = i % n;
    if (k >= all) { i += n - k - 1; continue; }
    U r = ROW((from + k) % ROWS), p = V(r + 4), what = V(r) & 31, mine = own(V(r + 8));
    if (what > 15 || !(wanted[kind] >> what & 1) || !V(r + 8)) continue;
    if (MENUS && kind == TRADES) {                          // only the first row of a trade counts as an entry
      U b = V(ROW((from + k + ROWS - 1) % ROWS));
      if (k && (b & 31) == 7 && !(b >> 31)) continue;
      mine |= own(trade_club(from + k, 1));
    } else if (!person(p) || (kind == INJURIES && (!hurt(p) || !(mine || big(p))))) continue;
    if (kind == INJURIES) {                        // hurt, then put on injured reserve: two rows for one man, the later one counts
      U later = k + 1;
      for (; later < all; later++) { U q = ROW((from + later) % ROWS); if (V(q + 4) == p && wanted[kind] >> (V(q) & 31) & 1) break; }
      if (later < all) continue;
    }
    if (mine == (i < n)) return i;
  }
  return NONE;
}

// ---- drawing ---------------------------------------------------------------------------------------------------------
#define pen T.pen
#define line_y T.line_y
#define picture_end T.end
static void say(Text s, U colour, float gap) {     // what lies outside of the picture only moves the pen
  if (!s || !*s) return;
  if (pen < picture_end) pen += text(pen, line_y, s, 22, 0, colour, LEFT) + gap; else pen += 1;
}
static void say_number(int n, U half, U colour, float gap) {
  W b[16], *e = b;
  if (half) { e = put_number(b, n >> 1); if (n & 1) put(e, u".5"); }
  else {
    if (n >= 1000) { e = put_number(b, n / 1000); *e++ = ','; n %= 1000; *e++ = '0' + n / 100; *e++ = '0' + n / 10 % 10; *e++ = '0' + n % 10; *e = 0; }
    else put_number(b, n);
  }
  say(b, colour, gap);
}
static Text spot(U p) { U k = *(unsigned char *)(p + 0x35); return k < POSITIONS ? position_short(k) : 0; }
static U club_mark(U t) {                          // asks for the club's mark; 0 while it is on its way
  W name[24];
  if (!t || !V(t + 0x10c)) return 0;
  put(put(put(name, u"logo_s"), (Text)V(t + 0x10c)), u"_0");
  return ((U (FAST *)(U, U, Text))0x449e0)(MARKS, 0x52545854, name);
}
// A club as it stands in every line of the strip: mark, name, record small and dim behind it.
static void say_team(U i, U colour, float gap) {
  U t = CLUB(i);
  const unsigned char *n = T.rec[i];
  W b[12], *e = b;
  if (!t) return;
  if (pen < picture_end && pen > -300) logo(t, pen + 21, line_y, 42);
  pen += 50;
  say(NICK(t), HUMAN(i) ? NOW : colour, 10);
  e = put_number(e, n[0]); *e++ = '-'; e = put_number(e, n[1]);
  if (n[2]) { *e++ = '-'; put_number(e, n[2]); }
  if (pen < picture_end) pen += text(pen, line_y + 1, b, 18, 0, OVER, LEFT);
  pen += gap;
}
static void say_man(U p, U with_spot) {
  if (!person(p)) return;
  say((Text)V(p + 0x10), NORMAL, 9);
  say((Text)V(p + 0x14), NORMAL, with_spot ? 11 : 14);
  if (with_spot) say(spot(p), OVER, 18);
}
static void say_club(U t, float gap) {             // mark and name, without the record
  if (!t) return;
  if (pen < picture_end && pen > -300) logo(t, pen + 21, line_y, 42);
  pen += 50;
  say(NICK(t), own(t) ? NOW : NORMAL, gap);
}
static void say_play(Text s) {                     // the game's "212 pass yds", with the word in full
  W b[48], *e = b;
  while (*s && e < b + 40) {
    if (s[0] == 'y' && s[1] == 'd') { e = put(e, u"yards"); s += s[2] == 's' ? 3 : 2; } else *e++ = *s++;
  }
  while (e > b && e[-1] == ' ') e--;
  *e = 0;
  say(b, OVER, 0);
}

static U same(Text a, Text b) { while (*b && *a == *b) a++, b++; return !*b && (!*a || *a == ' '); }   // a may end in a space
// 6 = final, 1 to 5 = as it stood after that quarter: the same stored points, so a final always follows from what was
// shown before. The record is the one after a final and the one before a game that still runs.
static void score_line(U w, U g) {
  const unsigned char *d = GAME(w, g);
  U upto = known(w, g);
  int s[] = {((Pair)0xc5150)(w, g), ((Pair)0xc5110)(w, g)};
  if (!upto || d[1] >= 32 || d[2] >= 32) return;
  if (upto < 6) { s[0] = ((Quarters)0x100720)(g, upto - 1); s[1] = ((Quarters)0x1006e0)(g, upto - 1); }
  for (int i = 0; i < 2; i++) {
    U c = s[i] >= s[!i] ? NORMAL : DONE;
    say_team(d[2 - i], c, 16);
    say_number(s[i], 0, HUMAN(d[2 - i]) ? NOW : c, i ? 22 : 30);
  }
  static const Text when[] = {u"1ST", u"2ND", u"3RD", u"4TH", u"OT", u"FINAL"};
  say(when[upto - 1], OVER, 30);
  if (w != TODAY) return;                          // the game keeps the players of a game for the running week only
  for (int k = upto < 6 ? upto : 5; k--;) if (((Pair)0xc5c60)(g, k)) {
    Text name = (Text)((Pair)0x134360)(g, k), last = name;
    for (Text q = name; *q; q++) if (q[0] == '.' && q[1] == ' ') last = q + 2;
    U full = 0;
    for (U i = 1; i < 3; i++) {
      U p = V(0xe5968c + (g * 5 + k) * 28 + 4 * i);
      if (!full && person(p) && same(last, (Text)V(p + 0x14))) full = p;
    }
    if (full) say_man(full, 0); else say(name, NORMAL, 14);
    say_play(big_play(g, k));
    return;
  }
}
static void given(U first, U club) {                // what this club gives away
  U some = 0;
  for (U k = 0; k < 30; k++) {
    U r = ROW((first + k) % ROWS), p = V(r + 4);
    if (V(r + 8) == club) {
      if (some++) say(u"AND", OVER, 12);
      if (person(p)) say_man(p, 1);
      else {
        U round = V(r) >> 5 & 0xffff;
        say(round < 8 ? (Text)V(0xaf08f4 + 4 * round) : u"", NORMAL, 9);   // counted from 1
        say(u"ROUND PICK", NORMAL, 18);
      }
    }
    if (V(r) >> 31) break;
  }
}
// One sentence a deal: JETS GET ISAIAH MCGUIRE EDGE FROM BROWNS FOR 1ST ROUND PICK. A man is named before a pick.
static void trade(U first) {
  first += V(0xe3f068);
  U giver = trade_club(first, 0), taker = trade_club(first, 1);
  if (!taker) return;
  for (U k = 0; k < 30; k++) {
    U r = ROW((first + k) % ROWS);
    if (person(V(r + 4))) { if (V(r + 8) != giver) { taker = giver; giver = V(r + 8); } break; }
    if (V(r) >> 31) break;
  }
  say_club(taker, 12);
  say(u"GET", OVER, 12);
  given(first, giver);
  say(u"FROM", OVER, 12);
  say_club(giver, 12);
  say(u"FOR", OVER, 12);
  given(first, taker);
}
static void injury(U p, U team, U reserve) {
  if (!person(p)) return;
  say_man(p, 1);
  say_club(team, 14);
  Text what = (Text)((One)0xe66f0)(p);
  if ((U)what != 0xe6a2f8) say(what, OVER, 14);    // "Being looked at by the training staff": nothing to report yet
  if (reserve) { say(u"INJURED RESERVE", OVER, 12); return; }
  U weeks = V(p + 0x20) >> 22 & 255;
  if (!weeks) return;
  if ((V(p + 0x24) >> 28 & 7) != 4) { say(u"CAN PLAY HURT", OVER, 12); return; }   // not listed as out: the desk's own words
  say(u"OUT", OVER, 9);
  say_number(weeks, 0, OVER, 9);
  say(weeks == 1 ? u"WEEK" : u"WEEKS", OVER, 12);
}
static void move(U i) {
  U r = ROW((V(0xe3f068) + i) % ROWS), p = V(r + 4), k = V(r) & 31;
  if (k == 10 || k == 12) { injury(p, V(r + 8), ((Pair)0x247110)(p, 0)); return; }
  if (!MENUS) return;
  say_man(p, 1);
  say(k == 5 ? u"RE-SIGNED BY" : k == 8 ? u"RELEASED BY" : k == 9 ? u"CONTRACT ENDED BY" : k == 2 ? u"RETIRES FROM" : u"SIGNED BY", OVER, 12);
  say_club(V(r + 8), 0);
}
static void pick(U i) {                            // ROUND 1 PICK 5 GIANTS PHILIP COPELAND WR
  U r = ROW((V(0xe3f068) + ROWS - 1 - i) % ROWS);
  say(u"ROUND", OVER, 9);
  say_number((V(r) >> 5 & 0xffff) + 1, 0, OVER, 12);
  say(u"PICK", OVER, 9);
  say_number((V(r) >> 21 & 0x3ff) + 1, 0, OVER, 18);
  say_club(V(r + 8), 18);
  say_man(V(r + 4), 1);
}
static void leaders(U s) {
  say(stats[s].name, OVER, 26);
  for (int i = 0; i < 3 && T.best[s][i].value > 0; i++) {
    // Another league can have the very same results: his number tells.
    if (!person(T.best[s][i].man) || number_of(T.best[s][i].man, s) != T.best[s][i].value) { forget(); return; }
    say_man(T.best[s][i].man, 0);
    say_number(T.best[s][i].value, stats[s].half, NORMAL, 30);
  }
}
static void place(U n, U i) { say_number(n, 0, OVER, 12); say_team(i, NORMAL, 40); }
static void standings(void) {
  U n = 0;
  for (U k = 0; k < 4; k++) if (T.mine[k] != NO_CLUB) place(++n, T.mine[k]);
}
static void playoffs(void) {                       // the four division winners, the next three, then who is close
  for (U k = 0; k < 9 && k < T.ready; k++) {
    if (k == 7) say(u"IN THE HUNT", OVER, 18);
    place(k + 1, T.order[k]);
  }
}
static void next_game(void) {
  U w = coming(), i = me();
  if (w == NONE) return;
  U g = ((Pair)0xc6920)(CLUB(i), w);
  const unsigned char *d = GAME(w, g);
  if (d[1] >= 32 || d[2] >= 32) return;
  if (w > NEXT_FROM && week_number(NEXT_FROM) && ((Pair)0xc6920)(CLUB(i), NEXT_FROM) > 16) say(u"BYE WEEK", OVER, 26);
  W name[24];
  week_put(name, w);
  say(name, OVER, 18);
  if (d[3] - 1u < 12) { say((Text)V(0xac6084 + 4 * d[3]), OVER, 9); say_number(d[4], 0, OVER, 22); }
  say(d[1] == i ? u"VS" : week_between(w), OVER, 12);
  say_team(d[1] == i ? d[2] : d[1], NORMAL, 0);
}
static Text title(U kind) {
  static const Text divisions[] = {u"NFC WEST", u"NFC NORTH", u"NFC SOUTH", u"NFC EAST", u"AFC WEST", u"AFC NORTH", u"AFC SOUTH", u"AFC EAST"};
  U i = me();
  if (kind == STANDINGS) return divisions[DIVISION(i) & 7];
  if (kind == PLAYOFFS) return DIVISION(i) & 4 ? u"AFC PLAYOFF PICTURE" : u"NFC PLAYOFF PICTURE";
  return names[kind];
}
static void ahead(U kind, U i) {                   // the marks of a score that comes in next are asked for in time
  if (kind == SCORES && SCORES_OF != NONE) { const unsigned char *d = GAME(SCORES_OF, i % 17); if (d[1] < 32) club_mark(CLUB(d[1])); if (d[2] < 32) club_mark(CLUB(d[2])); }
}
static void entry(U kind, U i) {
  if (kind == SCORES) { if (SCORES_OF != NONE) score_line(SCORES_OF, i % 17); }       // NONE: a new season while the strip shows the old one
  else if (kind == STANDINGS) standings();
  else if (kind == PLAYOFFS) playoffs();
  else if (kind == COMING) next_game();
  else if (MENUS && kind == LEADERS) leaders(i);
  else if (MENUS && kind == DRAFT) pick(i);
  else if (MENUS && kind == TRADES) trade(i % ROWS);
  else if (MENUS && kind != INJURIES) move(i % ROWS);
  else if (i >= OWN) move(i - OWN);
  else injury(own_man(i), CLUB(i >> 7), (i & 127) >= ROSTER);
}

#if MENUS
// ---- the week's leaders: one club a picture, once a week -------------------------------------------------------------
static void collect(void) {
  if (T.club >= 32) return;
  U team = V(0xe5786c + 4 * T.club++);
  if (!team) return;
  U n = *(unsigned char *)(team + 0x11c);
  for (U k = 0; k < n; k++) {
    U p = V(team + 4 * k);
    if (!person(p)) continue;
    for (U s = 0; s < STATS; s++) {
      Best b = {p, number_of(p, s)};
      for (U i = 0; i < 3; i++) if (b.value > T.best[s][i].value) { Best old = T.best[s][i]; T.best[s][i] = b; b = old; }
    }
  }
}

static U turn(U kind) {                            // the next category that has something, `kind` itself last
  if (DRAFTING && find(DRAFT, 0) != NONE) { T.at = find(DRAFT, 0); T.shown = 0; return DRAFT; }
  for (U k = 1; k <= KINDS; k++) {
    U c = (kind + k) % KINDS, i = c == DRAFT ? NONE : find(c, T.next[c]);
    if (c == DRAFT) continue;                      // only while the league drafts
    if (i == NONE) i = find(c, 0);
    if (i != NONE) { T.at = i; T.shown = 0; return c; }
  }
  return NONE;
}
static float seconds(void) {                       // since the last picture; a pause counts as one picture
  unsigned lo, hi;
  __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
  U now = hi << 12 | lo >> 20, gone = now - T.clock;
  T.clock = now;
  return (gone > 50 ? 23 : gone) * (1048576 / 733333333.f);
}

#endif
// The strip remembers a place in a list and not a man. Before the next picture he may be traded, released or healthy, or another
// league may stand there: then the place is empty or somebody else's, and the console stopped on it (12/25). So every picture
// asks whether the place still has something to say.
static U still(U kind, U i) {
  if (kind == SCORES) return SCORES_OF != NONE && known(SCORES_OF, i % 17);       // find() would sort them anew
  if (MENUS && kind == LEADERS && T.club < 32) return 1;                          // being looked up again
  return find(kind, i) == i;
}
// One category running through the picture. The place it has reached is the caller's; at NONE = the last one has gone.
typedef struct { U kind, at, shown; float x; U most; } Run;       // most = entries of one turn
static void run(const Area *a, Run *r) {
  Text name = title(r->kind);
  float label = a->x0 + 30, left = label + text_width(name, 22) + 34;
  picture_end = a->x1;
  line_y = (a->y0 + a->y1) / 2 - 1;
  glass(-12, a->y0 - 1, page_w + 12, a->y1 + 14, 0, 0);     // the whole width: only the light top edge of the rim shows
  if (r->at != NONE && !still(r->kind, r->at)) {   // the next one takes over where it was, but never begins behind the label
    r->at = find(r->kind, r->at);
    if (r->x < left) r->x = left;
  }
  U i = r->at, count = r->shown;
  pen = r->x;
  while (i != NONE && count < r->most && pen < a->x1) {
    entry(r->kind, i);
    if (pen < left) { r->at = find(r->kind, i + 1); r->shown++; r->x = pen + 80; }     // gone: the next one is the first now
    pen += 80;
    count++;
    i = find(r->kind, i + 1);
  }
  if (i != NONE && count < r->most) ahead(r->kind, i);
  // The fixed end lies over the running words. It is the button bar's glass.
  U was = in_front(2);
  slope(-40, left - 14, a->y0, a->y1, 0xff2b2d30, 0xff2b2d30, 0xff131415, 0xff131415);
  slope(left - 12, left + 34, a->y0, a->y1, 0xff1c1d1f, 0x001c1d1f, 0xff0b0b0c, 0x000b0b0c);      // the words come and go softly beside it
  slant(left - 14, left - 12, a->y0, a->y1, 0xff74787e);
  slant(a->x0, a->x0 + 5, a->y0 + 13, a->y1 - 14, ESPN_RED);
  text(label, line_y, name, 22, 0, NORMAL, LEFT);
  in_front(was);
}

#ifndef GAME_ON
void ticker_draw(const Area *a, U frame) {
  (void)frame;
  U key = 1 + WEEK + (V(0xe3f064) << 5) + (V(0xe576a4) << 16);
  float gone = seconds();
  if (T.key != key) {                              // a new week or another league: from the top
    unsigned char *z = (unsigned char *)&T;
    U clock = T.clock;
    for (U i = 0; i < sizeof T; i++) z[i] = 0;
    T.key = key; T.clock = clock;
    places();                                      // the first round is ordered by the records too, so they are counted before it
    T.kind = turn(KINDS - 1);
    T.x = a->x1;
  }
  collect();
  places();
  if (T.kind == NONE || (DRAFTING && T.kind != DRAFT && find(DRAFT, 0) != NONE)) { T.kind = turn(KINDS - 1); T.x = a->x1; }
  if (T.kind == NONE) return;
  Run r = {T.kind, T.at, T.shown, T.x - gone * SPEED, ATATIME};
  run(a, &r);
  T.at = r.at; T.shown = r.shown; T.x = r.x;
  if (T.at == NONE || T.shown >= ATATIME) {
    T.next[T.kind] = T.at == NONE ? 0 : T.at;
    T.kind = turn(T.kind);
    T.x = a->x1;
  }
}
#endif
