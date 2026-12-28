// ESPN.com's team standings and power rankings. Every column of the old standings and of our records module at once, so
// nothing has to be turned; the triggers change the conference as before.
#include "league.h"
Places places_kept;
#define CONFERENCE V(0xae9ee4)                     // the page's own word: 0 or 1
static void standings(U *menu) {
  static const struct { Text name; short x; } heads[] = {{u"W", 600}, {u"L", 658}, {u"T", 712}, {u"PCT", 820}, {u"PF", 900}, {u"PA", 976},
    {u"DIFF", 1064}, {u"HOME", 1174}, {u"ROAD", 1278}, {u"DIV", 1374}, {u"CONF", 1490}, {u"STREAK", 1610}};
  Records all;
  More more[32];
  W title[48], fact[48], s[16];
  U conference = CONFERENCE & 1, rows = 0xae92e0 + conference * 0x600;
  count(&all);
  look(more);
  where(fact);
  // The page's own blocks say which divisions this side shows and in which order.
  U first = V(0xae93c0 + conference * 0x600 + V(rows + 0x10) * 0x50);
  espn_title(title, u" STANDINGS");
  Page p = {title, 0, fact, 0, PAGE_RED | PAGE_OWN_LIST | PAGE_TICKER, first < 4 ? u"NFC" : u"AFC"};
  Body b = page(menu, &p);
  espn_mark();
  prompt(B_TRIGGERS, first < 4 ? u"AFC" : u"NFC");
  prompt(B_WHITE_BLACK, u"");
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  static const Text clinched[] = {u"X", u"Y", u"Z", u"*"};      // the marks of the old page, set by the game: 0x1EA to 0x1ED
  U marks = 0;
  float y = 110, step = 35, high = (b.list.y1 - 110 - 24) / 4;
  for (U k = 0; k < 4; k++, y = 110 + k * (high + 8)) {
    U d = V(0xae93c0 + conference * 0x600 + V(rows + k * 0x40 + 0x10) * 0x50), club[4], n;
    if (d > 7) continue;
    n = division_in_order(d, club);
    // The own division is the lit one.
    U own = CLUB && DIVISION(index_of(CLUB) & 31) == d ? wing_colour(CLUB) : 0;
    glass(72, y, page_w - 72, y + high, own, own);
    text(96, y + 17, (Text)V(0x4f0fc0 + 4 * d), 21, 0, NOW, LEFT);
    for (U i = 0; i < sizeof heads / sizeof *heads; i++) text(heads[i].x, y + 17, heads[i].name, 17, 0, own ? NORMAL : OVER, RIGHT);
    heads_line(72, page_w - 72, y + 31);
    y += 33;
    for (U j = 0; j < n; j++, y += step) {
      U i = index_of(club[j]), c = club[j] == CLUB ? NOW : NORMAL, soft = club[j] == CLUB ? NOW : own ? NORMAL : OVER;
      const More *m = more + i;
      const unsigned char *v = all.n[i];
      float t = y + step / 2;
      if (club[j] == CLUB) tick(82, y + 3, y + step - 3);
      if (j) rule(96, page_w - 96, y);
      logo(club[j], 138, t, 30);
      for (U q = 4; q--;) if (B(club[j] + 0x1ea + q)) { text(106, t, clinched[q], 20, 0, NOW, MIDDLE); marks = 1; break; }
      text(164, t, (Text)V(club[j] + 0x138), 22, 204, soft, LEFT);
      text(380, t, NICK(club[j]), 22, 162, c, LEFT);              // ends 16 before a two-digit W
      for (U q = 0; q < 3; q++) number(heads[q].x, t, v[q], 22, c, RIGHT);
      percent(s, v); text(heads[3].x, t, s, 22, 0, c, RIGHT);
      number(heads[4].x, t, m->points, 20, soft, RIGHT);
      number(heads[5].x, t, m->against, 20, soft, RIGHT);
      int diff = m->points - m->against;
      s[0] = '+'; put_number(s + (diff > 0), diff); text(heads[6].x, t, s, 20, 0, c, RIGHT);
      three(s, m->home); text(heads[7].x, t, s, 20, 0, soft, RIGHT);
      three(s, m->road); text(heads[8].x, t, s, 20, 0, soft, RIGHT);
      three(s, m->division); text(heads[9].x, t, s, 20, 0, soft, RIGHT);
      three(s, m->conference); text(heads[10].x, t, s, 20, 0, soft, RIGHT);
      if (m->streak) { s[0] = m->streak > 0 ? 'W' : 'L'; put_number(s + 1, m->streak > 0 ? m->streak : -m->streak); } else put(s, u"-");
      text(heads[11].x, t, s, 20, 0, own ? NOW : c, RIGHT);
    }
  }
  page_end();
  if (marks) {
    whole_picture();
    in_front(2);
    text(page_w - 96, 873, u"X PLAYOFFS     Y DIVISION TITLE     Z FIRST ROUND BYE     * HOME FIELD", 18, 0, OVER, RIGHT);
    in_front(0);
    usual_camera();
  }
}

static void ranking(U *menu) {
  unsigned char rank[32];
  Records all;
  W title[48], fact[48], s[16];
  count(&all);
  where(fact);
  for (U i = 0; i < 32; i++) {
    U k = i;
    for (; k && F(0xe41bdc + 4 * i) > F(0xe41bdc + 4 * rank[k - 1]); k--) rank[k] = rank[k - 1];
    rank[k] = i;
  }
  espn_title(title, u" POWER RANKINGS");
  Page p = {title, 0, fact, 0, PAGE_RED | PAGE_OWN_LIST | PAGE_TICKER, 0};
  Body b = page(menu, &p);
  espn_mark();
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  // Number one against the own club, as the scorebar shows a game.
  U top = TEAM(rank[0]), me = CLUB, at = 0;
  while (at < 31 && TEAM(rank[at]) != me) at++;
  if (!at) { at = 1; me = TEAM(rank[1]); }
  Sides pair;
  sides(top, me, &pair);
  glass(72, 110, page_w - 72, 214, pair.wing[0], pair.wing[1]);
  holder_in(page_w / 2, 111, 210, 38, pair.plate[1], PHASE < 7 ? u"FINAL" : u"THIS WEEK", 19);
  for (U i = 0; i < 2; i++) {
    U n = i ? at : 0, club = i ? me : top;
    float dir = i ? -1 : 1, x = i ? page_w - 72 : 72;
    logo(club, x + dir * 76, 162, 96);
    put_number(put(s, u"NO. "), n + 1);
    text(x + dir * 146, 146, NICK(club), 32, 256, NOW, i ? RIGHT : LEFT);
    record(s + 8, &all, rank[n]);
    text(x + dir * 146, 186, s + 8, 20, 0, NORMAL, i ? RIGHT : LEFT);
    text(page_w / 2 - dir * 150, 162, s, 44, 0, NOW, i ? LEFT : RIGHT);
  }
  glass(72, 226, page_w / 2 - 7, b.list.y1, 0, 0);
  glass(page_w / 2 + 7, 226, page_w - 72, b.list.y1, 0, 0);
  float width = page_w / 2 - 96 - 31, step = (b.list.y1 - 266 - 4) / 16;
  for (U side = 0; side < 2; side++) {
    float x = side ? page_w / 2 + 31 : 96, r = x + width, y = 266;
    text(x + 104, 243, u"TEAM", 18, 0, OVER, LEFT);
    text(r - 308, 243, u"RECORD", 18, 0, OVER, RIGHT);
    text(r - 286, 243, u"RESULT", 18, 0, OVER, LEFT);
    text(r, 243, u"LAST WEEK", 18, 0, OVER, RIGHT);
    heads_line(x - 24, r + 24, 259);
    for (U j = 0; j < 16; j++, y += step) {
      U n = side * 16 + j, i = rank[n], mine = TEAM(i) == CLUB, c = mine ? NOW : NORMAL, was = V(0xe41c5c + 4 * i);
      float t = y + step / 2;
      if (mine) tick(x - 14, y + 3, y + step - 3);
      if (j) rule(x, r, y);
      number(x + 44, t, n + 1, 22, c, RIGHT);
      logo(TEAM(i), x + 76, t, 32);
      text(x + 104, t, NICK(TEAM(i)), 22, 226, c, LEFT);
      record(s, &all, i);
      text(r - 308, t, s, 22, 0, c, RIGHT);
      Text last = last_result(TEAM(i));
      text(r - 286, t, last[0] == 'N' && last[1] == 'o' ? u"-" : last, 18, 166, mine ? NOW : OVER, LEFT);
      if (!was) { text(r, t, u"-", 22, 0, OVER, RIGHT); continue; }
      number(r, t, was, 22, mine ? NOW : OVER, RIGHT);
      int up = (int)was - (int)(n + 1);
      if (up) { put_number(s, up > 0 ? up : -up); text(r - 50, t, s, 18, 0, up > 0 ? NORMAL : OVER, RIGHT); arrow(r - 94, t, 0, up > 0 ? -1 : 1, up > 0 ? 0xff30c050 : 0xffff5a4d); }
    }
  }
  page_end();
}

U FAST standings_page(U *menu, U msg) {
  if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); standings(menu); return 1; }
  if (msg == 8) return 1;
  return ((Pair)0xf3da0)((U)menu, msg);
}
U FAST ranking_page(U *menu, U msg) {
  if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); ranking(menu); return 1; }
  if (msg == 8) return 1;
  return ((Pair)0xf40f0)((U)menu, msg);
}
