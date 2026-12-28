// Depth Chart, the page with the men of one place (0x533230): the original's three cards that turn over. Everything stands on one
// side now, so Y compares with the starter instead. Who stands where, moving and signing up stay the game's own.
#include "rest.h"
#include "../menu_look/shown.h"
#include "../menu_look/positions.h"
#define PLACE   SLOT_RECORD(V(0xc174b8), V(0xc17478))
#define CARD    V(0xc1747c)                    // which of the three cards
#define FIRST   V(0xc17480)                    // whose man is on the first card
#define MEN     V(0xc17484)
#define FRONT   V(0xc17488)
#define TEAM    V(0xc1749c)
#define MOVING  V(0xc174a0)                    // the man who is being moved, 0 = nobody
#define B(a)    (*(volatile unsigned char *)(a))
typedef U (FAST *Three)(U, U, U);
W *feet(W *b, U p);
static U man(U rank) { return rank < MEN ? ((U (FAST *)(U, U, U, U, U))0x242ae0)(0, TEAM, rank, V(PLACE + 0x40), V(PLACE + 0x44)) : 0; }
static U returns(void) { return V(PLACE + 0x40) >= 0xfd; }
static void name_of(W *b, W *end, U p, U first) {
  Text n = (Text)V(p + (first ? 0x10 : 0x14));
  upper(b, n ? n : u"", end);
}
static Text rank_name(U rank) {
  static const Text name[] = {u"STARTER", u"2ND", u"3RD", u"4TH", u"5TH", u"6TH", u"7TH", u"8TH"};
  if (returns()) return rank ? u"CAN RETURN" : u"RETURNER";
  return rank < 8 ? name[rank] : u"NOT ACTIVE";
}
// His age on September 1 of the season, as on the player card and in the tables; -1: no birth date.
static int age(U p) {
  U b = V(p + 0x18), m = b >> 12 & 15;
  int now = *(int *)0x3204ad - 11 + (int)((U (*)(void))0xc4eb0)(), y = (int)(b >> 21 & 127) + 1900;
  while (y + 100 <= now) y += 100;
  y = now - y - (m > 9 || (m == 9 && (b >> 16 & 31) > 1));
  return m && y > 0 ? y : -1;
}
// The place in the words of the one list: short name / long name. The special places say everything in the long one.
static void place_title(W *b) {
  U unit = V(0xc174b8), slot = V(0xc17478), k = 0;
  Text a = slot_short(unit, slot), s = slot_long(unit, slot);
  while (a[k] && a[k] == s[k]) k++;
  if ((a[k] || s[k] != ' ') && (unit < 3 || slot < 4)) b = put(put(b, a), u" / ");       // X RECEIVER says its short name itself
  put(b, s);
}
// His season as the game counts it, by position: 0xCB240, 11 = this season. 0xD1 = passing, rushing and receiving yards; 0xD6 = all
// touchdowns. The old card (0x2B07E0) asks 0xD4 for those, which leaves out the caught ones: a receiver stood at 0.
static U season_of(W *e, U p) {
  U some = 0;
  U c = B(p + 0x35), a, b;
  Text one = u" TACKLES", two = u" SACKS";
  if (!c || c == 3 || c - 7 < 3) { a = 0xd1; b = 0xd6; one = u" YARDS"; two = u" TOUCHDOWNS"; }
  else if (c - 4 < 3) { a = 0x32; b = 0x17; two = u" INTERCEPTIONS"; }
  else if (c - 10 < 2 || c - 15 < 2) { a = 0x32; b = 0xb8; }
  else return 0;
  ((void (*)(void))0x14f360)();
  for (U i = 0; i < 2; i++) {
    float v = ((float (FAST *)(U, U, U))0xcb240)(p, i ? b : a, 11);
    int twice = (int)(v * 2 + (v < 0 ? -.5f : .5f));
    some |= (U)twice;
    e = put_number(e, twice / 2);
    if (twice & 1) e = put(e, u".5");
    e = put(e, i ? two : one);
    if (twice == 2) *--e = 0;                  // 1 TOUCHDOWN
    if (!i) e = put(e, u"   ");
  }
  ((void (*)(void))0x14ee10)();
  return some;
}
// The ratings' names of the player card, by the function that gives the value (table 0x4F55B8, twelve a position). The game's own
// words (0xE65F0) stand one off for a punter: his agility was called ARM STRENGTH, his strength AGILITY, his jumping STRENGTH.
static Text rating_name(U pos, U i) {
  static const Text name[] = {u"SPEED", u"AGILITY", u"JUMPING", u"CATCH", u"STRENGTH", u"ACCURACY", u"ARM STRENGTH", u"KICK POWER",   // 0xE4E40 on
    u"KICK ACCURACY", 0, u"BALL SECURITY", 0, u"BREAK TACKLE", u"READ COVERAGE", u"ROUTE RUNNING", u"RUN BLOCK", u"PASS BLOCK", u"TACKLE",
    u"PASS RUSH", u"RUN DEFENSE", u"COVERAGE", u"COMPOSURE", u"CONSISTENCY", u"LEADERSHIP", 0, 0, u"AGGRESSIVENESS"};
  U at = (V(0x4f55b8 + 4 * (pos * 12 + i)) - 0xe4e20) / 0x60;
  return at < sizeof name / sizeof *name && name[at] ? name[at] : (Text)((Three)0xe65f0)(pos, i, 0);
}
static U card(U rank, U p, U best, float x0, float y0, float x1, float y1, U chosen, U ask) {
  W b[64], *e;
  U ready = 1, held = chosen && MOVING;
  if (chosen) plate(x0 - 5, y0 - 5, x1 + 5, y1 + 5, 14, held ? 0xffcc0000 : 0xfff4f5f7), plate(x0, y0, x1, y1, 10, 0xff101114);
  else glass(x0, y0, x1, y1, p ? wing_colour(TEAM) : 0, 0);
  if (!p) {                                    // behind the last man, or a rank nobody has (the original's empty card)
    Area a = {x0, y0, x1, y1};
    empty(&a, rank < MEN ? u"NOBODY IN THIS SPOT" : u"NOBODY ELSE HERE");
    return 1;
  }
  float side = 214, l = x0 + 22, r = x1 - 22, mid = (x0 + 5 + side + x1) / 2, y;
  Area f = {x0 + 5, y0 + 5, x0 + 5 + side, y0 + 5 + side};
  if (ask) ready = photo(&f, p, TEAM); else fill(f.x0, f.y0, f.x1, f.y1, wall_colour(TEAM), 0xff101114);
  text(mid, y0 + 34, held ? u"MOVING" : rank_name(rank), 24, x1 - f.x1 - 24, chosen ? NOW : NORMAL, MIDDLE);
  U pos = B(p + 0x35), beside = !FRONT && best && best != p, compare = beside && B(best + 0x35) == pos;
  float left = mid - 54, right = mid + 84;
  int years = age(p), than = beside ? age(best) : -1;
  U all = shown_overall(p);
  number(left, y0 + 112, all, all > 99 ? 56 : 74, NOW, MIDDLE);
  text(left, y0 + 168, u"OVERALL", 18, 0, OVER, MIDDLE);
  if (years >= 0) number(right, y0 + 124, years, 48, NORMAL, MIDDLE); else text(right, y0 + 124, u"-", 40, 0, OVER, MIDDLE);
  text(right, y0 + 168, u"AGE", 18, 0, OVER, MIDDLE);
  if (years >= 0 && than >= 0) {
    int d = years - than;
    if (d) put(put_number(b, d < 0 ? -d : d), d < 0 ? u" YOUNGER" : u" OLDER"); else put(b, u"SAME AGE");
    text(r, y0 + 194, b, 18, 130, NORMAL, RIGHT);
  }
  e = put(put_number(put(b, u"NO. "), (int)(V(p + 0x20) >> 3 & 127)), u"  ");
  name_of(e, b + 60, p, 1);
  text(l, y = f.y1 + 28, b, 20, r - l, NORMAL, LEFT);
  name_of(b, b + 60, p, 0);
  text(l, y += 38, b, 36, r - l, NOW, LEFT);
  e = put(feet(b, p), u"   ");
  e = put(put_number(e, B(p + 0x2a) + 150), u" LB   ");
  U year = V(p + 0x24) >> 8 & 31;
  if (year == 1) put(e, u"ROOKIE"); else put_number(put(e, u"YEAR "), (int)year);
  text(l, y += 38, b, 19, r - l, OVER, LEFT);
  y += 30;
  if (hurt(p)) {
    hurt_cross(l + 7, y);
    upper(b, injury_name(p), b + 40);
    for (e = b; *e; e++);
    U weeks = weeks_out(p);
    if (weeks) put(put_number(put(e, u", "), (int)weeks), weeks == 1 ? u" WEEK" : u" WEEKS");
    text(l + 24, y, b, 19, r - l - 24, NORMAL, LEFT);
  } else {                                     // a man of another position, or one without numbers: his own position
    U own = V(PLACE + 0x40) == pos, counted = pos != 1 && pos != 2 && pos - 12 > 2;
    if (returns() || !season_of(b, p)) put(b, own && counted ? u"NO STATS YET" : spelled((Text)((U (FAST *)(U))0xe5fc0)(p)));
    text(l, y, b, 19, r - l, NORMAL, LEFT);
  }
  y += 24;
  fill(l, y, r, y + 2, RULE, RULE);
  float step = (y1 - y - 14) / 7;
  for (U i = 0; i < 7; i++) {                  // the old card's seven ratings, words and numbers its own
    float m = y + 8 + step * ((float)i + .5f);
    int v = (int)((Three)0xe6620)(p, pos, i), d = v - (int)(compare ? ((Three)0xe6620)(best, pos, i) : 0);
    text(l, m, rating_name(pos, i), 20, r - l - 210, NORMAL, LEFT);
    fill(r - 196, m - 4, r - 60, m + 4, 0xff2a2d32, 0xff2a2d32);
    fill(r - 196, m - 4, r - 196 + 1.36f * (float)(v < 0 ? 0 : v > 100 ? 100 : v), m + 4, 0xffb9bfc7, 0xffb9bfc7);
    if (compare) {
      e = b;
      if (d >= 0) *e++ = d ? '+' : ' ';
      put_number(e, d);
      text(r, m, d ? b : u"=", 25, 56, d > 0 ? NOW : OVER, RIGHT);
    } else number(r, m, v, 25, NOW, RIGHT);
  }
  return ready;
}
void chart_card(U *menu) {
  U n = MEN, at = FIRST + CARD, best = man(0);
  W pos[64], b[48];
  place_title(pos);
  Page p = {u"DEPTH CHART", TEAM, 0, 0, PAGE_OWN_LIST, pos, 0, 0};
  Body o = page(menu, &p);
  float x0 = o.list.x0, x1 = o.list.x1, y0 = o.list.y0, y1 = o.list.y1 - 76, w = (x1 - x0 - 36) / 3;
  U ask = 1;
  for (U i = 0; i < 3; i++) {
    float x = x0 + (w + 18) * (float)i;
    ask = card(FIRST + i, i ? man(FIRST + i) : FIRST ? man(FIRST) : best, best, x, y0, x + w, y1, i == CARD, ask);
  }
  // everybody at this place in one line; the three on the cards are lighter
  U shown = n < 6 ? n : 6, from = at > 2 ? at - 2 : 0;
  if (from + shown > n) from = n - shown;
  float s0 = y1 + 18, s1 = o.list.y1, wide = (x1 - x0) / (float)(shown ? shown : 1);
  if (wide > 400) wide = 400;
  glass(x0, s0, x1, s1, 0, 0);
  for (U i = 0; i < shown; i++) {
    U rank = from + i, who = man(rank), white = rank == at;
    if (!who) continue;
    float l = x0 + wide * (float)i, m = (s0 + s1) / 2;
    if (white) plate(l + 5, s0 + 5, l + wide - 5, s1 - 5, 8, 0xfff4f5f7);
    U c = white ? INK : rank - FIRST < 3 ? NOW : OVER;
    number(l + 20, m, (int)rank + 1, 20, white ? INK : OVER, LEFT);
    name_of(b, b + 46, who, 0);
    text(l + 52, m, b, 22, wide - 122, c, LEFT);
    number(l + wide - 18, m, shown_overall(who), 23, c, RIGHT);
  }
  if (from) arrow(x0 - 12, (s0 + s1) / 2, -1, 0, NOW);
  if (from + shown < n) arrow(x1 + 12, (s0 + s1) / 2, 1, 0, NOW);
  prompt(B_A, !man(at) ? u"" : returns() ? at ? u"MAKE RETURNER" : u"" : n < 2 ? u"" : MOVING ? u"DROP HERE" : at < 8 ? u"MOVE" : u"MAKE ACTIVE");
  prompt(B_Y, n < 2 ? u"" : !FRONT ? u"RATINGS" : returns() ? u"COMPARE WITH RETURNER" : u"COMPARE WITH STARTER");
  prompt(B_PAD, n < 2 ? u"" : MOVING ? u"MOVE PLAYER" : u"CHOOSE PLAYER");
  prompt(B_B, u"BACK");
  page_end();
}
