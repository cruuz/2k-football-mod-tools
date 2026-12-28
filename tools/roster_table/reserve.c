// INJURED RESERVE and PRACTICE SQUAD (Front Office), at the end of the player tables' program (wide.c). Their module keeps lists,
// rules, buttons and questions (tools/nfl2k5_injured_reserve_screen); its page gets this step function and its old drawing is taken
// out of the page's list. Table on the left, the chosen man lit on the right.
#include "reserve.h"
#define SPLIT 1150.f                         // right end of the table
#define TABS 134.f                           // the two lists of the injured reserve page
static void tab(float *x, Text name, U n, U on) {
  W b[40];
  put(put_number(put(put(b, name), u" ("), n), u")");
  float w = text(*x, TABS, b, 20, 0, on ? NOW : OVER, LEFT);
  if (on) fill(*x, TABS + 16, *x + w, TABS + 20, ESPN_RED, ESPN_RED);
  *x += w + 56;
}
// The words of the page before ("Undisclosed"), not those of the injury list (0xE66F0: "Being looked at by the training staff").
static Text named(U man) { return (Text)((F1)0xe66d0)(man); }
static void counted(W *b, U n, U most) { put_number(put(put_number(b, n), u" OF "), most); }
static U has_photo(U man) { return *(volatile W *)(man + 6) && ((U (FAST *)(U, U))0xe7240)(0xe6a3a0, man); }      // as in player_box.c: is his picture in the open archive?
#define P0 (SPLIT + 40)                      // inner edges of the lit panel
#define P1 (page_w - 96)
static void the_man(U man, const ReserveNow *now, const ReserveRow *r, W *line, float end) {
  float middle = P1 - 80, y = 534;
  U glow = wing_colour(now->club), squad = now->page == 2;
  W b[96], *e;
  glass(SPLIT + 16, 110, page_w - 72, end, glow, glow);
  Area face = {P0, 134, P0 + 262, 396};
  if (has_photo(man)) photo(&face, man, now->club); else logo(now->club, (face.x0 + face.x1) / 2, 265, 210);
  holder(page_w - 72 - 98 - 16, 111, 196, 40, now->club, position_spelled((Text)((F1)0xe5fc0)(man)), 17);
  int whole = overall(man), today = can_play_hurt(man) ? overall_now(man) : -1;
  if (RING_THERE) {                                             // as in the box of the other pages: menu.h 6a
    rating_ring(middle, today < 0 ? 264 : 242, 61, whole, today);
    if (today >= 0) { put(put_number(b, today), u" TODAY"); capsule(middle, 344, 146, 38, b, 17); }
  } else {
    number(middle, 254, whole, whole > 99 ? 54 : 66, NOW, MIDDLE);
    text(middle, 318, u"OVERALL", 18, 0, NORMAL, MIDDLE);
  }
  full_name(b, man);
  float h = 30;
  while (h > 20 && text_width(b, h) > P1 - P0) h -= 1;
  text(P0, 434, b, h, P1 - P0, NOW, LEFT);
  e = put_number(put(b, u"NO. "), value(man, NO));
  feet(e = put(e, u"   "), man);
  for (; *e; e++) {}
  e = put(put_number(put(e, u"   "), B(man + 0x2a) + 150), u" LB");
  put_number(put(e, u"   AGE "), age(man));
  text(P0, 476, b, 17, P1 - P0, NORMAL, LEFT);
  rule(P0, P1, 502);
  U out = hurt(man);
  fact(P0, y, out ? u"INJURY" : u"HEALTH", out ? named(man) : u"HEALTHY", P1 - P0);
  if (out || r->missed >= 0) {                                   // a man on the list who is healthy again still owes games
    y += 72;
    put_number(b, r->weeks);
    fact(P0, y, r->plays ? u"WEEKS HURT" : u"WEEKS OUT", r->weeks ? b : u"-", 0);
    if (!squad) {
      if (r->missed >= 0) { counted(b, r->missed, 4); fact(P0 + 172, y, u"GAMES", b, 0); }
      fact(P1 - 78, y, u"BACK", r->back, 0);
    }
  }
  y += 72;
  if (squad) money(put(b, u"1 YEAR, "), r->salary);             // what the module's question offers him
  else {
    years(b, B(man + 0x27) & 15);
    for (e = b; *e; e++) {}
    put(put(e, u", "), contract(man, VALUE, 0));
  }
  fact(P0, y, squad ? now->club == now->user ? u"CONTRACT IF ELEVATED" : u"CONTRACT IF SIGNED" : u"CONTRACT", b, P1 - P0);
  y += 72;
  U place = B(man + 0x35);
  if (squad && !out && place < sizeof group)                   // whom to elevate or sign: what counts most at his position, as on the depth chart
    for (U i = 0; i < 3; i++) {
      U c = first_ones[group[place]][i];
      float at = P0 + (P1 - P0) * (2 * i + 1) / 6;
      number(at, 780, value(man, c), 30, NOW, MIDDLE);
      text(at, 811, short_word(c), 13, 134, OVER, MIDDLE);
    }
  if (!*line) return;
  // the module's line: a sentence a line
  text(P0, y, u"STATUS", 16, 0, OVER, LEFT);
  for (Text s = line; *s;) {
    W *to = b;
    while (*s && (to == b || to[-1] != (squad ? ':' : '.'))) *to++ = *s++;
    while (*s == ' ') s++;
    *to = 0;
    text(P0, y += 31, b, 18, P1 - P0, NORMAL, LEFT);
  }
}
U FAST reserve_page(U menu, U msg) {
  news(msg);
  if (msg != 7) return ((F2)0xf3da0)(menu, msg);
  static const Text heads[2][7] = {{u"POS", u"PLAYER", u"OVR", u"INJURY", u"WEEKS", u"GAMES", u"BACK"},
                                   {u"POS", u"PLAYER", u"OVR", u"HEALTH", u"YEARS", u"", u"SALARY"}};
  static const short at[] = {96, 186, 560, 592, 918, 1018, 1126};
  U men[65], n;
  W b[96], sub[48], *e;
  ReserveNow now;
  ReserveRow r;
  ((F2)0x14d310)(menu, msg);
  reserve_now(&now);
  if (!now.club || !now.user) return 1;
  U squad = now.page == 2, own = now.club == now.user, room = now.men < now.most;
  n = reserve_men(now.page, men);
  if (now.pick >= n) now.pick = n ? n - 1 : 0;

  e = sub;                                   // "SAN FRANCISCO 49ERS"
  for (Text s = (Text)V(now.club + 0x138); s && *s && e < sub + 22;) *e++ = *s++;
  *e++ = ' ';
  for (Text s = (Text)V(now.club + 0x104); s && *s && e < sub + 46;) *e++ = *s++;
  *e = 0;
  float end = foot_area.y0 - 10, top = squad ? TOP : TOP + 54, heads_y = top - 24, right = n ? SPLIT : page_w - 72;
  U rows = (U)((end - 6 - top) / ROW);
  if (n > rows) rows = (U)((end - SIGNS - top) / ROW);
  Page p = {(Text)V(page_of(menu)), now.club, u"                                                  ", 0, PAGE_TICKER, sub, n ? SPLIT : 0, end};
  page((U *)menu, &p);
  counted(b, now.men, now.most);
  float x = fact_of(RIGHT_EDGE, !squad ? u"PLAYERS" : own ? u"ROSTER" : u"YOUR ROSTER", b, room ? NOW : NORMAL);
  if (squad) {
    int left = ((int (FAST *)(U, U, U))0x13eca0)(now.user, 1, 0) - (int)V(now.user + 0x124);
    money(b, left);
    fact_of(x, own ? u"CAP ROOM" : u"YOUR CAP ROOM", b, left < 0 ? 0xffff5a4d : NOW);
    counted(b, n, now.squad_most);
    text(at[1] + 110, heads_y, b, 16, 0, OVER, LEFT);           // how many the squad has and may have
  } else {
    counted(b, now.returns, now.returns_most);
    fact_of(x, u"RETURNS USED", b, NORMAL);
    U others[65], other = reserve_men(!now.page, others);
    x = LEFT_EDGE;
    tab(&x, u"INJURED RESERVE", now.page ? other : n, !now.page);
    tab(&x, u"INJURED ON ROSTER", now.page ? n : other, now.page);
  }
  if (!n)
    text(page_w / 2, top + 6 * ROW, squad ? u"NOBODY IS ON THE PRACTICE SQUAD" : now.page ? u"NOBODY ON THE ROSTER IS INJURED" : u"NOBODY IS ON INJURED RESERVE", 26, 0, OVER, MIDDLE);
  else {
    heads_line(72, right, top - 5);
    for (U i = 0; i < 7; i++)
      if (i != 5 || !now.page)                                 // games missed: injured reserve only
        text(at[i], heads_y, heads[squad][i], 16, 0, OVER, i < 2 || i == 3 ? LEFT : RIGHT);
  }
  // the module keeps seven rows in sight; the window here is larger and holds them all
  U first = n <= rows ? 0 : now.top + rows > n ? n - rows : now.top;
  for (U i = 0; i < rows && first + i < n; i++) {
    U k = first + i, man = men[k], on = k == now.pick;
    float y = top + ROW * i, m = y + ROW / 2;
    U ink = on ? INK : NORMAL;
    if (on) row(72, right, y - 1, y + ROW + 1, ROW_COMING, 1);
    else if (i && i % 4 == 0 && k != now.pick + 1) rule(80, right - 8, y);
    reserve_row(now.page, k, &r);
    text(at[0], m, spot(B(man + 0x35)), 18, 0, on ? INK : OVER, LEFT);
    full_name(b, man);
    text(at[1], m, b, 18, at[2] - 60 - at[1], ink, LEFT);
    number(at[2], m, overall(man), 20, on ? INK : NOW, RIGHT);
    text(at[3], m, hurt(man) ? named(man) : u"HEALTHY", 18, at[4] - 50 - at[3], hurt(man) ? ink : ink_of(0, on), LEFT);
    if (squad) {
      number(at[4], m, V(man + 0x24) >> 8 & 31, 18, ink, RIGHT);
      money(b, r.salary);
      text(at[6], m, b, 18, 0, ink, RIGHT);
      continue;
    }
    if (r.weeks) number(at[4], m, r.weeks, 18, ink, RIGHT); else text(at[4], m, u"-", 18, 0, ink, RIGHT);
    if (r.missed >= 0) { put(put_number(b, r.missed), u"/4"); text(at[5], m, b, 18, 0, ink, RIGHT); }
    text(at[6], m, r.back, 18, 0, on ? INK : r.can ? NOW : NORMAL, RIGHT);
  }
  if (n > rows) {
    Body s = {{0, 0, 0, 0}, {0, 0, 0, 0}, {LEFT_EDGE, end - 32, right - 24, end - 2}};
    more_rows(&s, first, n > first + rows ? n - first - rows : 0);
  }
  if (n) {
    reserve_row(now.page, now.pick, &r);
    reserve_line(now.page, now.pick, b);
    the_man(men[now.pick], &now, &r, b, end);
    if (squad) prompt(B_A, own ? u"ELEVATE" : u"SIGN");
    else if (own) prompt(B_A, now.page ? u"PLACE ON INJURED RESERVE" : r.can ? u"BRING BACK" : u"WHY NOT YET");
    prompt(B_X, u"CARD");
  }
  if (!squad) prompt(B_WHITE_BLACK, now.page ? u"INJURED RESERVE" : u"INJURED ON ROSTER");
  prompt(B_TRIGGERS, u"TEAMS");
  prompt(B_B, u"BACK");
  page_end();
  return 1;
}
