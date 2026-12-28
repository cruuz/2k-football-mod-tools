// Cap Manager: the coming six years, each with its cap, what the contracts already cost and what is left, and on the right
// who costs the most in the year the person stands on. The game's own sums (0x13ECA0 cap, 0x347CA0 payroll of a year).
// The old page wrote a payroll over this year's cap as the cap itself; here the true sum stands there.
#include "league.h"
extern const unsigned season_base;
enum { YEARS = 6, BEST = 9 };
#define OFFERED 0xffffb81c                        // the offer in the bars and beside its name, the same on dark and on the lit row
typedef struct { U key, club, year, man[BEST], men, away, ending; Follow face; } Cap;
Cap cap_kept;
static void dollars(W *s, int v) { s[0] = '$'; if (v) MONEY(v, s + 1); else put(s + 1, u"0"); }
static int payroll(U club, U year, U without) { return ((int (FAST *)(U, U, U, U *))0x347ca0)(year, club, without, 0); }
// What one year of a man's contract costs (0 = its first), salary and his part of the bonus; -1 = its last year.
int year_costs(U man, int at) {
  U c = V(man + 0x24), years = c >> 24 & 15, amount = *(volatile W *)(man + 10), bonus = c >> 20 & 15;
  if (!years) return 0;
  return (int)((U (FAST *)(U, U, U, U, U))0xe6040)(amount, c >> 16 & 15, bonus, at < 0 ? years - 1 : (U)at, years) + (int)((Three)0xe6020)(amount, bonus, years);
}
// The same counted from now: 0 when his contract has ended by then.
int costs(U man, U year) {
  U c = V(man + 0x24), left = c & 15;
  return left <= year ? 0 : year_costs(man, (int)((c >> 24 & 15) - left + year));
}
// Men on injured reserve stand outside the club's list and still cost: the game's own two calls (0x246E50, 0x246EC0), which our
// discs' longer reserve answers as well. The payroll of a year counts them on those discs.
#define RESERVE(club) ((One)0x246e50)(club)
static void look_up(U club, U year) {
  int most[BEST];
  U n = 0;
  U here = B(club + 0x11c), away = RESERVE(club);
  cap_kept.men = cap_kept.away = cap_kept.ending = 0;
  for (U i = 0; i < here + away; i++) {
    U p = i < here ? V(club + 4 * i) : ((Pair)0x246ec0)(club, i - here), k;
    if (!p || (V(p + 0x24) & 15) <= year) continue;
    int v = costs(p, year);
    if (i < here) cap_kept.men++; else cap_kept.away++;
    cap_kept.ending += (V(p + 0x24) & 15) == year + 1;
    if (n < BEST) k = n++; else if (v > most[BEST - 1]) k = BEST - 1; else continue;
    for (; k && v > most[k - 1]; k--) { most[k] = most[k - 1]; cap_kept.man[k] = cap_kept.man[k - 1]; }
    most[k] = v; cap_kept.man[k] = p;
  }
  while (n < BEST) cap_kept.man[n++] = 0;
}
int room_after(U offer, int room);                             // contract.c
Text cap_warning(U offer, int room);
// The offer the person is working on, when this page was opened from it: the game's record 0xCB8C34.
static U offer_below(U menu) {
  U depth = V(menu + 0x100), below = depth ? V(menu + 8 * (depth - 1)) : 0;
  return below == 0x557b2c || below == 0x557dbc ? V(0xcb8c34) : 0;
}
static int room_with(U offer, U club, U year, int cap, int pay) {
  U word = V(offer + 8), years = B(offer + 10), amount = *(volatile W *)(offer + 12), part;
  if (!year) return room_after(offer, cap - pay);
  int with = payroll(club, year, V(offer));                    // the game puts the offer in for the man; the bonus part also after its last year
  if (year >= years) { part = ((Three)0xe6020)(amount, word & 255, years ? years : 1); with -= (int)part; }
  return cap - with;
}
#define LAST_YEAR(p) (int)(season_base + V(0xe576b8) + (V((p) + 0x24) & 15) - 1)
static void manager(U *menu) {
  U me = CLUB, lists = menu[0x10c / 4], offer = offer_below((U)menu);
  U year = lists && V(lists + 0x658) ? V(lists + 0x65c + 0xbc) : 0;       // the row of the game's table: this page has no menu list
  if (!me || index_of(me) == NONE) return;
  if (year >= YEARS) year = 0;
  if (offer && (!V(offer) || V(offer + 4) != me)) offer = 0;
  U key = me ^ year << 24 ^ (B(me + 0x11c) << 5 ^ RESERVE(me)) << 12 ^ V(me + 0x124);
  if (cap_kept.key != key) { cap_kept.key = key; look_up(me, year); }
  W fact[48], s[64], *e;
  where(fact);
  Page p = {u"CAP MANAGEMENT", me, fact, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER, NICK(me)};
  Body b = page(menu, &p);
  int cap[YEARS], pay[YEARS], room[YEARS], most = 1;
  for (U i = 0; i < YEARS; i++) {
    cap[i] = ((int (FAST *)(U, U, U))0x13eca0)(me, 1, i);
    pay[i] = payroll(me, i, 0);
    room[i] = offer ? room_with(offer, me, i, cap[i], pay[i]) : cap[i] - pay[i];
    if (cap[i] > most) most = cap[i];
    if (cap[i] - room[i] > most) most = cap[i] - room[i];
    if (pay[i] > most) most = pay[i];
  }
  float x0 = b.list.x0, x1 = b.list.x1, l = x0 + 30, r = x1 - 30, y = b.list.y0 + 44, step = (b.list.y1 - 6 - y) / YEARS;
  float at_pay = r - 384, at_cap = r - 202;
  text(l, y - 22, u"SEASON", 18, 0, OVER, LEFT);
  text(at_pay, y - 22, u"PAYROLL", 18, 0, OVER, RIGHT);
  text(at_cap, y - 22, u"CAP", 18, 0, OVER, RIGHT);
  text(r, y - 22, offer ? u"ROOM AFTER" : u"ROOM", 18, 0, OVER, RIGHT);
  heads_line(l, r, y - 4);
  for (U i = 0; i < YEARS; i++, y += step) {
    U on = i == year;
    Row look = row(x0 + 6, x1 - 6, y, y + step, ROW_COMING, on);
    if (i && !on && i != year + 1) rule(l, r, y);
    float m = y + step * .36f, h = y + step * .72f, wide = r - l, z = l + wide * cap[i] / most;
    number(l, m, season_base + V(0xe576b8) + i, 32, look.text, LEFT);
    dollars(s, pay[i]); text(at_pay, m, s, 23, 0, look.text, RIGHT);
    dollars(s, cap[i]); text(at_cap, m, s, 21, 0, look.soft, RIGHT);
    U red = on ? 0xffc3160e : 0xffff5a4d;
    if (room[i] < 0) s[0] = '-', dollars(s + 1, -room[i]); else dollars(s, room[i]);
    text(r, m, s, 28, 172, room[i] < 0 ? red : look.text, RIGHT);
    // One scale for all six: the dark bar ends at the cap, the club's colour is the payroll, red what goes over.
    int own = pay[i], sum = cap[i] - room[i];
    float a = l + wide * own / most, c = l + wide * sum / most, q = a < z ? a : z;
    plate(l, h - 7, z, h + 7, 7, on ? 0xffc9ccd1 : 0xff2a2d33);
    if (own > 0) plate(l, h - 7, q, h + 7, 7, wing_colour(me));
    if (offer && sum > own) { float w = c < z ? c : z; if (w > q) plate(q, h - 7, w, h + 7, 3, OFFERED); }
    if ((sum > own ? c : a) > z) plate(z, h - 7, sum > own ? c : a, h + 7, 3, red);
  }
  if (b.panel.x1 > b.panel.x0) {
    float a = PANE_X0 + 28, z = PANE_X1 - 28, end = b.list.y1, foot = offer ? end - 132 : end;
    Text warn = offer ? cap_warning(offer, cap[0] - pay[0]) : 0;
    if (warn) foot -= 34;
    U star = cap_kept.man[0];
    if (star) {
      pane(110, 344, wing_colour(me), 0);
      Area face = {PANE_X0 + 20, 122, PANE_X0 + 230, 332};
      face_or_logo(&face, star, me);
      put_number(put(s, u"HIGHEST PAID IN "), season_base + V(0xe576b8) + year);
      text(PANE_X0 + 256, 152, s, 18, 0, OVER, LEFT);
      text(PANE_X0 + 256, 196, (Text)((One)0x145be0)(star), 32, z - PANE_X0 - 256, NOW, LEFT);
      dollars(s, costs(star, year)); text(PANE_X0 + 256, 252, s, 36, 0, NOW, LEFT);
      put_number(put(put(s, spot(B(star + 0x35))), u", SIGNED THROUGH "), LAST_YEAR(star));
      text(PANE_X0 + 256, 304, s, 20, z - PANE_X0 - 256, NORMAL, LEFT);
      pane(356, foot, 0, 0);
      y = 388;
      if (cap_kept.man[1]) {
        heading(a, z, y, u"NEXT HIGHEST");
        text(z - 164, y, u"THROUGH", 18, 0, OVER, RIGHT);
        text(z, y, u"COST", 18, 0, OVER, RIGHT);
        heads_line(a, z, y + 20);
      } else {
        put_number(put(s, u"NOBODY ELSE IS SIGNED FOR "), season_base + V(0xe576b8) + year);
        text((a + z) / 2, (356 + foot - 58) / 2, s, 24, z - a, NORMAL, MIDDLE);
      }
      y += 24;
      float last = foot - 58;
      for (U i = 1; i < BEST && cap_kept.man[i] && y + 44 <= last; i++, y += 44) {
        U m = cap_kept.man[i];
        if (i > 1) rule(a, z, y);
        text(a, y + 22, spot(B(m + 0x35)), 20, 66, OVER, LEFT);
        text(a + 76, y + 22, (Text)((One)0x145be0)(m), 21, 296, NORMAL, LEFT);
        number(z - 164, y + 22, LAST_YEAR(m), 20, OVER, RIGHT);
        dollars(s, costs(m, year)); text(z, y + 22, s, 21, 0, NORMAL, RIGHT);
      }
      heads_line(a, z, last + 4);
      e = put(put_number(s, cap_kept.men), cap_kept.men == 1 ? u" PLAYER" : u" PLAYERS");
      if (cap_kept.away) put(put_number(put(e, u" + "), cap_kept.away), u" ON IR");
      text(a, last + 32, s, 20, 0, NORMAL, LEFT);
      if (cap_kept.ending) {
        put_number(put(put_number(s, cap_kept.ending), u" EXPIRING IN "), season_base + V(0xe576b8) + year);
        text(z, last + 32, s, 20, 0, OVER, RIGHT);
      }
    } else {
      pane(110, foot, wing_colour(me), 0);
      logo(me, (a + z) / 2, 110 + (foot - 110) * .4f, 240);
      put_number(put(s, u"NOBODY IS SIGNED FOR "), season_base + V(0xe576b8) + year);
      text((a + z) / 2, 110 + (foot - 110) * .4f + 190, s, 26, z - a, NORMAL, MIDDLE);
    }
    if (offer) {
      U man = V(offer), years = B(offer + 10), word = V(offer + 8), amount = *(volatile W *)(offer + 12);
      pane(foot + 12, end, wing_colour(me), 0);
      put(put(s, u"YOUR OFFER TO "), (Text)V(man + 0x14));
      plate(a, foot + 38, a + 34, foot + 54, 3, OFFERED);
      text(a + 48, foot + 46, s, 20, z - a - 238, NORMAL, LEFT);
      put(put_number(s, years), years == 1 ? u" YEAR" : u" YEARS"); text(z, foot + 46, s, 20, 0, NORMAL, RIGHT);
      int c = year < years ? (int)((U (FAST *)(U, U, U, U, U))0xe6040)(amount, word >> 29, word & 255, year, years) + (int)((Three)0xe6020)(amount, word & 255, years) : 0;
      e = put(s, u"COSTS "); dollars(e, c); for (; *e; e++) ; put_number(put(e, u" IN "), season_base + V(0xe576b8) + year);
      text(a, foot + 94, s, 28, z - a, NOW, LEFT);
      if (warn) text(a, foot + 134, warn, 18, z - a, 0xffff5a4d, LEFT);
    }
  }
  prompt(B_A, u""); prompt(B_X, u""); prompt(B_Y, u""); prompt(B_START, u"");
  prompt(B_PAD, u"YEAR");
  prompt(B_B, u"BACK");
  page_end();
}
U FAST cap_page(U *menu, U msg) {
  if (msg == 1 || msg == 3) cap_kept.key = 0;                  // a trade or a new contract shows in the first picture
  if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); manager(menu); return 1; }
  if (msg == 8) return 1;
  return ((Pair)0xf40f0)((U)menu, msg);
}
