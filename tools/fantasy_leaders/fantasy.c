// ESPN.com > FANTASY LEADERS: the season's leaders in full PPR points, this league's running season out of the players' own
// lines, and the real seasons 1999 to 2025 out of a fixed table (years.py). All lists are made once on the way in; a picture
// reads only the lines it shows. Points are counted in fiftieths, the smallest step the scoring knows (a passing yard is two).
// The option's own block (mod_editor/core/nfl2k5_fantasy_leaders.py) holds the page's eleven words, the address of ESPN.com's rows
// before ours, then the table {W years, newest, others; the rows; the others; the names}.
#include "menu.h"
#include "week.h"
#include "../fantasy_leaders/points.h"
_Alignas(16) char ticker_state[512];          // of ../league_ticker/ticker.c, the strip of scores below the page
#define B(a) (*(volatile unsigned char *)(a))
#define H(p) ((U)(p)[0] | (U)(p)[1] << 8)
#define ROWS 10
#define ROW_BYTES 10
enum { ALL, QB, RB, WR, TE, K, TABS };
static const unsigned char deep[TABS] = {40, 40, 40, 40, 40, 20}, from[TABS] = {0, 0, 40, 80, 120, 160};
#define YEAR_ROWS 180
static const Text tab_name[TABS] = {u"ALL", u"QB", u"RB", u"WR", u"TE", u"K"};

typedef struct { W man, points; } Entry;     // points + 4000: a man can stand below zero
// What stands in a line: games, then passing yards, TD, INT, rushing yards, TD, receptions, receiving yards, TD; a kicker's
// after the games: field goals, tries, from 40 to 49, from 50, extra points, tries. Behind them passes and carries tried.
enum { PASSES = 1, RUNS = 2, CATCHES = 4 };  // what he did at all; a dash stands for the rest
typedef struct { Text name, letters; U man, team, tab, did, rank; int points, n[11]; } Line;
typedef struct { U tab, year, first, at, n, did; unsigned char size[TABS]; W all[40]; Entry best[YEAR_ROWS]; Line line[ROWS]; W name[ROWS][64]; } State;
static State fan;
static const unsigned char *fantasy_years;
const volatile U career_state = 0;           // the installed MyCareer's own words, 0 on a disc without it; the build writes it
static U career(void) {                      // is this league a career
  U at = career_state;
  return at && V(at) == 0x4251434d && V(at + 4) == 0x31303030 && V(at + 24) - 2 < 5;
}
static U own_team(void) { return !career() ? club() : V(career_state + 56) < 32 ? V(0xe5786c + 4 * V(career_state + 56)) : 0; }
static U group(U man) {                      // his list by the position in his record, 0 = none
  static const unsigned char list[] = {QB, K, 0, WR, 0, 0, 0, RB, RB, TE};
  U p = B(man + 0x35);
  return p < sizeof list ? list[p] : 0;
}
// The numbers turn over right after the Super Bowl. Until the preseason the page stays with the season just played.
static U season_over(void) { return V(0xe576a4) < 7 && V(0xe576b8); }
// This season's words of a man, regular season only: folded, deleted and playoff words and other years' stay out.
static int season_line(U man, U tab, int *n) {
  static const unsigned char place[] = {/* field, column of the line, column of a kicker's */
    0, 1, 1, 8, 2, 0, 9, 3, 0, 10, 4, 0, 2, 5, 0, 3, 6, 0, 12, 7, 0, 13, 8, 0, 14, 9, 0, 6, 10, 0, 1, 11, 0,
    61, 0, 2, 63, 0, 2, 65, 0, 2, 67, 0, 2, 62, 0, 3, 64, 0, 3, 66, 0, 3, 68, 0, 3, 65, 0, 4, 67, 0, 5, 25, 0, 6, 26, 0, 7};
  int sum = 0;
  U pro = (B(man + 0x25) & 31) - season_over(), root = V(0xb72918), end = V(root + 0x44) + 4 * V(root + 0x40);
  for (U at = V(man + 0x2c); at && at < end; at += 4) {
    U w = V(at), field = w >> 16 & 127;
    int v = (short)w;
    if (!(w & 0x70000000) && (w >> 23 & 31) == pro) {
      sum += ppr_points(field, v, tab == K);
      if (n) for (U i = 0; i < sizeof place; i += 3) if (place[i] == field && place[i + (tab == K ? 2 : 1)]) n[place[i + (tab == K ? 2 : 1)] - 1] += v;
    }
    if (w >> 31) break;                      // his last word
  }
  return sum;
}
static const unsigned char *real_row(U i) { return fantasy_years + 6 + ((fan.year - 1) * YEAR_ROWS + i) * ROW_BYTES; }
static int points_of(U i) { return fan.year ? (int)H(real_row(i) + 2) : fan.best[i].points - 4000; }
static U years(void) { return H(fantasy_years); }
static U this_year(void) { return V(0x3204ad) - 11 + V(0xe576b8) - season_over(); }

static void collect(void) {                  // every man of the league once: the forty (twenty) best of each list
  U root = V(0xb72918), man = V(root + 4);
  for (U t = 0; t < TABS; t++) fan.size[t] = 0;
  for (U i = 0; i < V(root) && i < 8192; i++, man += 0x54) {
    U t = V(man + 0x2c) ? group(man) : 0;
    if (!t) continue;
    int p = season_line(man, t, 0) + 4000;
    if (p <= 4000 || p > 65535) continue;
    Entry *e = fan.best + from[t];
    U k = fan.size[t];
    if (k == deep[t]) { if (p <= e[k - 1].points) continue; k--; } else fan.size[t]++;
    for (; k && p > e[k - 1].points; k--) e[k] = e[k - 1];
    e[k] = (Entry){(W)i, (W)p};
  }
}
static void choose(void) {                   // the list on the page; ALL is woven from the five
  U at[TABS] = {0};
  fan.first = fan.at = 0;
  fan.n = fan.year ? deep[fan.tab] : fan.size[fan.tab];
  if (!fan.tab) for (fan.n = 0; fan.n < deep[ALL]; fan.n++) {
    U best = 0;
    for (U t = QB; t < TABS; t++) {
      if (at[t] >= (fan.year ? deep[t] : fan.size[t])) continue;
      if (!best || points_of(from[t] + at[t]) > points_of(from[best] + at[best])) best = t;
    }
    if (!best) break;
    fan.all[fan.n] = (W)(from[best] + at[best]++);
  }
}
static U bits(const unsigned char **p, U *used, U n) {
  U v = 0;
  for (U i = 0; i < n; i++, ++*used) v |= (U)((*p)[*used >> 3] >> (*used & 7) & 1) << i;
  return v;
}
static Text real_letters(U code, U year) {   // the letters of that season
  static const Text now[] = {u"ARI", u"ATL", u"BAL", u"BUF", u"CAR", u"CHI", u"CIN", u"CLE", u"DAL", u"DEN", u"DET", u"GB", u"HOU", u"IND", u"JAX", u"KC",
                             u"LAR", u"LAC", u"LV", u"MIA", u"MIN", u"NE", u"NO", u"NYG", u"NYJ", u"PHI", u"PIT", u"SEA", u"SF", u"TB", u"TEN", u"WAS"};
  return code == 16 && year < 2016 ? u"STL" : code == 17 && year < 2017 ? u"SD" : code == 18 && year < 2020 ? u"OAK" : now[code & 31];
}
static U team_by_letters(U code) {           // today's club of the league, for its mark
  Text s = real_letters(code, 9999), other = code == 16 ? u"LA" : code == 14 ? u"JAC" : code == 31 ? u"WSH" : code == 18 ? u"OAK" : code == 17 ? u"SD" : s;
  for (U i = 0; i < 32; i++) {
    U t = V(0xe5786c + 4 * i);
    if (!t) continue;
    for (U k = 0; k < 2; k++) {
      Text a = (Text)V(t + 0x108), b = k ? other : s;
      while (a && *a && *a == *b) a++, b++;
      if (a && !*a && !*b) return t;
    }
  }
  return 0;
}
static U team_of(U man) {
  for (U i = 0; i < 32; i++) {
    U t = V(0xe5786c + 4 * i);
    if (t) for (U k = 0; k < B(t + 0x11c); k++) if (V(t + 4 * k) == man) return t;
  }
  return 0;
}
static U entry(U i) { return fan.tab ? from[fan.tab] + i : fan.all[i]; }
static void read_line(U i, Line *l, W *buffer) {
  U e = entry(i);
  for (l->tab = K; from[l->tab] > e; l->tab--);
  for (U k = 0; k < 11; k++) l->n[k] = 0;
  l->points = points_of(e);
  for (l->rank = i; l->rank && points_of(entry(l->rank - 1)) == l->points; l->rank--);     // equal points, equal place
  if (!fan.year) {
    l->man = V(V(0xb72918) + 4) + 0x54 * fan.best[e].man;
    season_line(l->man, l->tab, l->n);
    put(put(put(buffer, (Text)V(l->man + 0x10)), u" "), (Text)V(l->man + 0x14));
    l->team = team_of(l->man);
    l->letters = l->team ? (Text)V(l->team + 0x108) : u"FA";
    l->did = (l->n[9] ? PASSES : 0) | (l->n[10] || l->n[4] ? RUNS : 0) | (l->n[6] || l->n[7] ? CATCHES : 0);
  } else {
    static const unsigned char qb[] = {5, 13, 6, 5, 13 | 32, 5}, flex[] = {5, 0, 0, 0, 13 | 32, 5, 8, 12 | 32, 5}, kick[] = {5, 6, 6, 5, 5, 7, 7};
    const unsigned char *r = real_row(e), *way = l->tab == QB ? qb : l->tab == K ? kick : flex, *s = fantasy_years + 6 + years() * YEAR_ROWS * ROW_BYTES;
    U mine = (fan.year - 1) * YEAR_ROWS + e;
    U used = 32, a = H(r), count = l->tab == QB ? 6 : l->tab == K ? 7 : 9;
    for (U k = 0; k < count; k++) {
      U w = way[k] & 31;
      l->n[k] = (int)bits(&r, &used, w);
      if (way[k] & 32 && l->n[k] >> (w - 1)) l->n[k] -= 1 << w;
    }
    l->did = (l->tab == QB ? PASSES : 0) | (l->n[4] > -4096 ? RUNS : 0) | (l->n[6] ? CATCHES : 0);
    for (U k = H(fantasy_years + 4); k; k--, s += 6)
      if (H(s) == mine) {                    // what a man of his position seldom does
        U to = l->tab == QB ? 7 : 1;
        l->did |= l->tab == QB ? CATCHES : PASSES;
        l->n[to] = (short)H(s + 2);
        l->n[to + 1] = s[4];
        l->n[l->tab == QB ? 6 : 3] = s[5];
      }
    for (U k = a & 2047; k; s++) if (!*s) k--;
    W *to = buffer;
    while (*s) *to++ = *s++;
    *to = 0;
    l->man = 0;
    l->team = team_by_letters(a >> 11);
    l->letters = real_letters(a >> 11, H(fantasy_years + 2) + 1 - fan.year);
  }
  l->name = buffer;
}
static void lines(void) {                    // the lines on the page, read when they change
  for (U i = 0; i < ROWS && fan.first + i < fan.n; i++) read_line(fan.first + i, fan.line + i, fan.name[i]);
}
static void show(void) {                     // another list: also whether anybody in it did what his position seldom does
  choose();
  fan.did = 0;
  if (fan.tab && fan.tab != K) for (U i = 0; i < fan.n; i++) { read_line(i, fan.line, fan.name[0]); fan.did |= fan.line[0].did; }
  lines();
}

// ---- the picture -------------------------------------------------------------------------------------------------------
static void tenths(float x, float y, int v, float h, U colour) {       // of a value in fiftieths, one decimal
  W s[16];
  ppr_text(s, v);
  text(x, y, s, h, 0, colour, RIGHT);
}
typedef struct { Text above, head; signed char n; unsigned char wide; } Col;      // n = place in the line, -1 = points a game
#define G {0, u"G", 0, 56}, {0, u"AVG", -1, 82}
#define PASSED {u"PASSING", u"YDS", 1, 96}, {0, u"TD", 2, 66}, {0, u"INT", 3, 66}
#define RAN {u"RUSHING", u"YDS", 4, 96}, {0, u"TD", 5, 66}
#define CAUGHT {u"RECEIVING", u"REC", 6, 86}, {0, u"YDS", 7, 92}, {0, u"TD", 8, 66}
static const Col of_all[] = {G, PASSED, RAN, CAUGHT}, of_rb[] = {G, RAN, CAUGHT, PASSED}, of_wr[] = {G, CAUGHT, RAN, PASSED},
  of_k[] = {G, {u"FIELD GOALS", u"MADE", 1, 80}, {0, u"ATT", 2, 80}, {0, u"40-49", 3, 80}, {0, u"50+", 4, 80}, {u"EXTRA POINTS", u"MADE", 5, 80}, {0, u"ATT", 6, 80}};
static const struct { const Col *c; unsigned n; } columns[TABS] = {{of_all, 10}, {of_all, 7}, {of_rb, 7}, {of_wr, 7}, {of_wr, 7}, {of_k, 8}};

static void draw(U *menu) {
  U year = fan.year ? H(fantasy_years + 2) + 1 - fan.year : this_year(), stage = V(0xe576a4), me = own_team();
  W s[64], fact[32];                         // "MYCAREER, REGULAR SEASON" and "2026 TO 2027 ARE NOT KEPT" are 24 and 25 letters
  Page p = {u"FANTASY LEADERS", 0, 0, 0, PAGE_OWN_LIST | PAGE_TICKER, u"FULL PPR SCORING", 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, low = b.list.y1, cell = (x1 - x0) / TABS, foot = low - 56;
  glass(x0, 110, x1, 164, 0, 0);
  for (U t = 0; t < TABS; t++) {
    float x = x0 + cell * (float)t;
    Row look = row(x, x + cell, 110, 164, ROW_COMING, t == fan.tab);
    text(x + cell / 2, 137, tab_name[t], 23, cell - 34, look.text, MIDDLE);
  }
  glass(x0, 176, x1, foot, 0, 0);
  // The season. The weeks get the free end of this line.
  float x = x0 + 24, y = 206;
  if (fan.year < years()) arrow(x + 6, y, -1, 0, NORMAL);
  x += 28;
  put_number(s, (int)year);
  x += text(x, y, s, 32, 0, NOW, LEFT) + 16;
  if (fan.year) { arrow(x + 4, y, 1, 0, NORMAL); x += 26; }
  if (fan.year == 1 && this_year() > year + 1) {   // the seasons played since then
    W *e = put_number(fact, (int)year + 1);
    if (this_year() > year + 2) put(put_number(put(e, u" TO "), (int)this_year() - 1), u" ARE NOT KEPT"); else put(e, u" IS NOT KEPT");
    text(x1 - 24, y, fact, 20, 0, QUIET, RIGHT);
  }
  if (!fan.year) {
    Text league = career() ? u"MYCAREER" : u"MYNFL";
    if (stage == 8) week_put(put(put(fact, league), u", "), league_week());
    else put(put(fact, league), stage < 7 ? u", OFFSEASON" : stage == 7 ? u", PRESEASON" : u", REGULAR SEASON");
    text(x + 4, y, fact, 22, 0, NORMAL, LEFT);
  } else {                                   // a red line and the word REAL: nobody takes it for a played one
    tick(x + 4, y - 14, y + 14);
    text(x + 26, y, u"REAL NFL REGULAR SEASON", 22, 0, NORMAL, LEFT);
  }
  // Heads
  const Col *c = columns[fan.tab].c;
  U n = columns[fan.tab].n;
  if (n == 7 && fan.did & (fan.tab == QB ? CATCHES : PASSES)) n = 10;
  float score = x0 + (fan.tab ? 690 : 668), at[10], more = x1 - 30 - score, r = score;
  for (U i = 0; i < n; i++) more -= (float)c[i].wide;
  for (U i = 0; i < n; i++) at[i] = r += (float)c[i].wide + more / (float)n;
  y = 268;
  text(x0 + 138, y, u"PLAYER", 18, 0, OVER, LEFT);
  text(score, y, u"POINTS", 18, 0, OVER, RIGHT);
  for (U i = 0; i < n; i++) {
    text(at[i], y, c[i].head, 18, 0, OVER, RIGHT);
    U last = i;                              // the group's name stands over the middle of its columns
    while (last + 1 < n && !c[last + 1].above) last++;
    if (c[i].above) text((at[i] - text_width(c[i].head, 18) + at[last]) / 2, y - 28, c[i].above, 16, 0, OVER, MIDDLE);
  }
  heads_line(x0, x1, y + 18);
  y += 22;
  float step = (foot - 6 - y) / ROWS;
  if (!fan.n) text((x0 + x1) / 2, (y + foot) / 2, u"NO GAMES PLAYED YET THIS SEASON", 28, 0, NORMAL, MIDDLE);
  for (U r = 0; r < ROWS && fan.first + r < fan.n; r++, y += step) {
    U i = fan.first + r, lit = i == fan.at;
    Line l = fan.line[r];
    U mine = !fan.year && me && l.team == me;
    Row look = row(x0, x1, y, y + step, mine ? ROW_NEXT : ROW_COMING, lit);
    float m = y + step / 2;
    if (!lit && r) rule(x0 + 24, x1 - 24, y);
    U name = lit || !mine ? look.text : NOW;
    number(x0 + 66, m, (int)l.rank + 1, 22, look.soft, RIGHT);
    if (l.team) {
      if (lit) plate(x0 + 81, m - 21, x0 + 127, m + 21, 5, 0xff1b1c1f);
      logo(l.team, x0 + 104, m, 38);
    }
    float stop = score - 124;
    text(stop, m, l.letters, 20, 0, look.soft, RIGHT);
    if (!fan.tab) text(stop - 74, m, tab_name[l.tab], 20, 0, look.soft, RIGHT);
    text(x0 + 138, m, l.name, 25, stop - x0 - 138 - (fan.tab ? 72 : 128), name, LEFT);
    tenths(score, m, l.points, 27, lit ? look.text : NOW);
    for (U k = 0; k < n; k++) {
      U at_n = (U)c[k].n;
      if (c[k].n < 0) {                      // points a game, rounded once: fiftieths * 10 / 50 / games
        if (l.n[0]) tenths(at[k], m, (2 * l.points + 5 * l.n[0]) / (10 * l.n[0]) * 5, 22, look.text);
      } else if (l.tab == K && !fan.tab && k > 1) {
        W *e = put_number(s, l.n[1]);
        e = put(e, u" FIELD GOALS, ");
        put(put_number(e, l.n[5]), u" EXTRA POINTS");
        text(at[1] + 40, m, s, 20, 0, look.soft, LEFT);
        break;
      } else if (k && fan.tab != K && !(l.did & (at_n < 4 ? PASSES : at_n < 6 ? RUNS : CATCHES))) text(at[k], m, u"-", 22, 0, look.soft, RIGHT);
      else number(at[k], m, l.n[at_n], 22, look.text, RIGHT);
    }
  }
  glass(x0, foot + 10, x1, low, 0, 0);
  text(x0 + 24, (foot + 10 + low) / 2, fan.tab == K ? u"FIELD GOAL 3, FROM 40 YARDS 4, FROM 50 YARDS 5, EXTRA POINT 1"
       : u"RECEPTION 1     10 RUSHING OR RECEIVING YARDS 1     25 PASSING YARDS 1     PASSING TD 4     OTHER TD 6     TWO POINTS 2     INT -2     FUMBLE LOST -2", 18, x1 - x0 - 300, NORMAL, LEFT);
  if (fan.n > ROWS) {                         // "4-13 OF 40" with the ways that go on
    U last = fan.first + ROWS < fan.n ? fan.first + ROWS : fan.n;
    W *e = put_number(s, (int)fan.first + 1);
    *e++ = '-';
    put_number(put(put_number(e, (int)last), u" OF "), (int)fan.n);
    y = (foot + 10 + low) / 2;
    if (fan.first) arrow(x1 - 58, y, 0, -1, NORMAL);
    if (last < fan.n) arrow(x1 - 32, y, 0, 1, NORMAL);
    text(x1 - 78, y, s, 20, 0, NORMAL, RIGHT);
  }
  prompt(B_WHITE_BLACK, u"POSITION");
  prompt(B_TRIGGERS, u"SEASON");
  if (fan.n) prompt(B_PAD, u"SCROLL");
  if (!fan.year && fan.n) prompt(B_RIGHT_CLICK, u"PLAYER CARD");
  prompt(B_B, u"BACK");
  page_end();
}

static U buttons(U pressed, U repeat) {
  U tab = fan.tab, year = fan.year, at = fan.at;
  if (pressed & 0x1000) fan.tab = (fan.tab + 1) % TABS;
  else if (pressed & 0x2000) fan.tab = (fan.tab + TABS - 1) % TABS;
  else if (pressed & 0x4000 && fan.year < years()) fan.year++;         // L: a year back
  else if (pressed & 0x8000 && fan.year) fan.year--;
  if (fan.tab != tab || fan.year != year) { show(); return 1; }
  if (repeat & 0x1000000 && at) fan.at--;
  if (repeat & 0x2000000 && at + 1 < fan.n) fan.at++;
  if (fan.at < fan.first) fan.first = fan.at;
  if (fan.at >= fan.first + ROWS) fan.first = fan.at - ROWS + 1;
  if (fan.at != at) lines();
  return fan.at != at;
}
static void input(U *menu) {
  U lists = menu[0x10c / 4], sound = 0;
  for (U port = 0; port < 8; port++) {
    U asks = lists ? V(lists + 0x590) : 0;
    if (asks && !((U (FAST *)(U *, U, U))asks)(menu, 0, port)) continue;
    if (!((U (FAST *)(U, U))0x709b0)(port, 0)) continue;
    sound |= buttons(((U (FAST *)(U, U))0x70a10)(port, 0), ((U (FAST *)(U, U))0x70a30)(port, 0));
  }
  if (sound) ((void (FAST *)(U))0x14d390)(0xeb3c54);
}
U FAST fantasy_page(U *menu, U message) {
  fantasy_years = (const unsigned char *)(menu[2 * menu[64]] + 48);
  if (message == 1) { fan.tab = fan.year = 0; collect(); show(); }
  if (message == 3) lines();                 // back from the player card
  if (message == 7 || message == 9) return 1;
  if (message == 8) { draw(menu); return 1; }
  if (message == 6) input(menu);
  if (message == 18 && !fan.year && fan.n) {
    const Line *l = fan.line + (fan.at - fan.first);
    ((void (FAST *)(U *, U, U))0x320e90)(menu, l->man, l->team);
    return 1;
  }
  return ((U (FAST *)(U *, U))0xf3da0)(menu, message);
}
