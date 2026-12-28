// Coach Matchup (0x585474) before a Play Now game and its two lists, VIP Coaches (0x585048) and NFL Coaches (0x5852D8). Left the
// game's own rows and what is set for this game, right the two coaches: visitors, then home. Shares are the page's own
// (0xCC24A4 + side * 0x58, worked out by the game when the page opens: run, then run and pass to the left, middle, right).
#include "rest.h"
#define KIND   V(0xcc2448)                              // 0 = the page's rows, 1 = VIPs, 2 = head coaches
#define FIRST  V(0xcc2458)
#define CHOSEN V(0xcc245c)
#define SIDE(s, o) V(0xcc2468 + (s) * 0x58 + (o))        // 0 = team, 8 = VIP, 16 = head coach, 24 = a friend's profile
typedef struct { U unused, source, hidden, disabled, data[6]; Text text; } Entry;
extern void strip(U *);
extern void crest(U, float, float, float, float, U);
static void corner(float x, float y, U c) {
  float p[4] = {x * 640 / page_w, y * 448 / 960, 30, 1};
  ((void (FAST *)(U))0x2cbe0)(lift(c));
  ((void (FAST *)(float *))0x2ca70)(p);
}
// The arrow of a direction, 54 high, its foot at (x, y): leans to the left, stands, leans to the right.
static void lane(float x, float y, int way, U c) {
  U a[40], b[40];
  float dx = way * .62f, k = way ? .85f : 1, ex = x + dx * 26, ey = y - 26, wide = 24 * k, tilt = dx * 24 * k;
  strip(a);
  corner(ex - 10, ey - 6, c); corner(ex + 10, ey - 6, c); corner(x - 10, y, c); corner(x + 10, y, c);
  ((void (*)(void))0x2ca00)();
  strip(b);
  corner(ex + dx * 28, ey - 28, c); corner(ex - wide, ey - tilt, c); corner(ex + wide, ey + tilt, c);
  ((void (*)(void))0x2ca00)();
}
static int share(U side, U i) {                         // cut like the game's own labels (0x3665B0)
  float v = *(const volatile float *)(0xcc24a4 + side * 0x58 + 4 * i);
  return (int)(i ? v : v * 100 + .001f);
}
static void three(float x0, float x1, float y, Text words, Text nothing_yet, U side, U first, U colour) {
  static const Text way[] = {u"LEFT", u"MIDDLE", u"RIGHT"};
  float w = (x1 - x0 - 20) / 3;
  int v[3], best = 0;
  glass(x0, y, x1, y + 180, 0, 0);
  heading(x0 + 22, x1 - 22, y + 27, words);
  for (U i = 0; i < 3; i++) if ((v[i] = share(side, first + i)) > v[best]) best = i;
  if (!(v[0] | v[1] | v[2])) {                          // a user's profile without a play of this kind: the game has 0, 0, 0 there
    Area a = {x0, y + 30, x1, y + 180};
    empty(&a, nothing_yet);
    return;
  }
  for (U i = 0; i < 3; i++) {
    U strong = v[i] == v[best];
    float l = x0 + 10 + w * i + 14, r = l + w - 28, part = (r - l) * (v[i] > 100 ? 100 : v[i]) / 100;
    W n[8];
    lane(l + (i == 2 ? 12 : i ? 20 : 38), y + 107, (int)i - 1, strong ? colour : 0xff555b64);
    put(put_number(n, v[i]), u"%");
    text(r - 5, y + 83, n, 31, 0, strong ? NOW : NORMAL, RIGHT);
    fill(l, y + 121, r, y + 131, 0xff2a2d33, 0xff2a2d33);
    if (v[i] > 0) fill(l, y + 121, l + part, y + 131, strong ? colour : 0xff63686f, strong ? colour : 0xff63686f);
    text(l, y + 154, way[i], 18, 0, strong ? NORMAL : OVER, LEFT);
  }
}
static void calls(float x0, float x1, float y, U side, U colour) {
  int run = share(side, 0), none = 1;
  for (U i = 1; i < 7; i++) if (share(side, i)) none = 0;
  if (none) {                                             // the game writes 50 to 50 for nobody's plays: not shown as if it were his
    glass(x0, y, x1, y + 490, 0, 0);
    heading(x0 + 22, x1 - 22, y + 27, u"PLAY CALLING");
    Area b = {x0, y, x1, y + 490};
    empty(&b, u"NO PLAYS CALLED YET");
    return;
  }
  W n[8];
  glass(x0, y, x1, y + 106, 0, 0);
  float l = x0 + 22, r = x1 - 22, cut = l + (r - l) * run / 100;
  put(put_number(n, run), u"%");
  float at = l + text(l, y + 37, n, 42, 0, NOW, LEFT);
  text(at + 20, y + 43, u"RUN", 24, 0, NORMAL, LEFT);
  put(put_number(n, 100 - run), u"%");
  at = r - 6 - text(r - 6, y + 37, n, 42, 0, NOW, RIGHT);
  text(at - 20, y + 43, u"PASS", 24, 0, NORMAL, RIGHT);
  if (run > 0) fill(l, y + 72, run < 100 ? cut - 3 : r, y + 92, colour, colour);
  if (run < 100) fill(run > 0 ? cut + 3 : l, y + 72, r, y + 92, 0xff63686f, 0xff4b4f56);
  three(x0, x1, y + 118, u"RUN DIRECTION", u"NO RUNS CALLED YET", side, 1, colour);
  three(x0, x1, y + 310, u"PASS DIRECTION", u"NO PASSES CALLED YET", side, 4, colour);
}
static float shrink(float x, float y, Text s, float h, float least, float room, U c) {
  while (h > least && text_width(s, h) > room) h -= 1;
  return text(x, y, s, h, room, c, LEFT);
}
// The old page's own cells: 0x3678C0 name, 0x367980 record, 0x367BD0 picture. Each takes the side and where to write.
typedef void __attribute__((fastcall)) (*Cell)(U, U, void *, U, U);
typedef void __attribute__((fastcall)) (*Picture)(U, U, void *, U);
#include "../team_select/old_mark.h"
// A team's mark: a historic team's own, else today's.
static void team_mark(U team, float x, float y, float h) {
  U t;
  if (!own_mark(u"LOGOS", team, &t)) logo(team, x, y, h);
  else if (t) crest(t, (x - h / 2) * 640 / page_w, (x + h / 2) * 640 / page_w, (y - h / 2) * 448 / 960, (y + h / 2) * 448 / 960, ~0u);
}
static void who(float x0, float x1, float y, U side, U colour, U plate_colour) {
  U team = SIDE(side, 0), coach = SIDE(side, 16), guest = V(0xe601fc), vip = !coach && (SIDE(side, 8) || SIDE(side, 24));
  // Two people, one of them without a VIP: the game takes the coach off his side, as for every person's (0x366E91), and has nobody
  // to put there. The page then names the coach it started with, the club's own.
  if (!coach && !vip && !guest && team) coach = V(team + 0x14c);
  float end = y + 266, cut = x0 + 5 + 226, l = cut + 24, r = x1 - 20;
  W b[128], up[128];
  glass(x0, y, x1, end, 0, 0);
  if (team) fill(cut, y + 5, x1 - 5, end - 5, (colour >> 1 & 0x7f7f7f) | 0xff000000, 0xff101114);
  fill(x0 + 5, y + 5, cut, end - 5, team ? colour : 0xff24272c, 0xff15171a);
  U cell[16] = {0};
  if (coach && guest) ((Picture)0x367bd0)(0, side, cell, 0);
  else if (coach) cell[12] = ((U (FAST *)(U, U))0xe71e0)(0xeb958c, coach);      // what 0x367BD0 does for the coach of a side
  if (cell[12]) crest(cell[12], (x0 + 5) * 640 / page_w, cut * 640 / page_w, (end - 231) * 448 / 960, (end - 5) * 448 / 960, ~0u);
  else if (team) team_mark(team, (x0 + 5 + cut) / 2, y + 133, 190);
  if (cell[12] && team) team_mark(team, r - 32, y + 43, 58);
  float room = r - l;
  if (coach && !guest) {
    upper(up, (Text)V(coach), up + 40);
    shrink(l, y + 58, up, 22, 18, room - 84, NORMAL);
    upper(up, (Text)V(coach + 4), up + 40);
  } else {
    ((Cell)0x3678c0)(0, side, b, 0, 0);
    upper(up, coach || vip || !team ? b : u"NO HEAD COACH", up + 40);
  }
  shrink(l, y + 95, up, 38, 26, room, NOW);
  W *e = upper(up, team ? (Text)V(team + 0x104) : 0, up + 60);
  put(e, side ? u", HOME" : u", AWAY");
  text(l, y + 130, up, 18, room, OVER, LEFT);
  holder_in(l + 74, y, 180, 30, plate_colour, coach && !guest ? u"HEAD COACH" : vip ? u"VIP" : guest ? u"CELEBRITY" : u"COACH", 18);
  if (guest && coach) return;                             // the old page has neither a record nor years for a celebrity
  int win = 0, loss = 0, tie = 0, years = 0;
  if (coach) {
    const volatile short *c = (const volatile short *)(coach + 0x1e);
    years = c[0]; win = c[1]; loss = c[2]; tie = c[3];
  } else if (SIDE(side, 8)) {
    U v = SIDE(side, 8);
    win = (int)GAME1(0x196c20, v); loss = (int)GAME1(0x196c40, v); tie = (int)GAME1(0x196c60, v);
  } else {
    if (SIDE(side, 24)) text(l, y + 194, u"ONLINE", 26, 0, NORMAL, LEFT);
    return;
  }
  if (!(win | loss | tie)) {
    text(l, y + 194, !coach ? u"NO GAMES PLAYED YET" : years ? u"NO RECORD YET" : u"FIRST YEAR AS HEAD COACH", 20, r - l, NORMAL, LEFT);
    return;
  }
  e = put_number(up, win); *e++ = '-'; e = put_number(e, loss);
  if (tie) { *e++ = '-'; put_number(e, tie); }
  text(l, y + 163, u"RECORD", 18, 0, NORMAL, LEFT);
  shrink(l, y + 205, up, 38, 30, room, NOW);
  if (coach) {
    put(put_number(up, years), years == 1 ? u" YEAR AS HEAD COACH" : u" YEARS AS HEAD COACH");
    text(l, y + 244, up, 18, room, OVER, LEFT);
  }
}
// A historic team plays from today's book of its club. While it does, the book has the team's own name (OILERS, not TITANS), without
// the year; a book the player took from another club keeps its name.
static void own_book(U team, W *name) {
  U clubs = V(0xb72918), row = clubs ? V(clubs + 0x1c) : 0;
  if (!team || V(team + 0x128) != 4 || !row) return;
  for (U i = 0; i < V(clubs + 0x18); i++, row += 0x1f4) {
    W today[40];
    U k = 0;
    if (V(row + 0x128) || art_code(row) != art_code(team)) continue;
    upper(today, (Text)V(row + 0x104), today + 38);
    while (today[k] && today[k] == name[k]) k++;
    if (today[k] != name[k]) return;
    upper(name, (Text)V(team + 0x104), name + 38);
    while (*name && !(name[0] == ' ' && name[1] == '\'')) name++;
    *name = 0;
    return;
  }
}
// What is set for this game: the seven rows of the page behind OPTIONS (0x526C10), each with the value function of its own row.
static void this_game(float x0, float x1, float y0, float y1) {
  // BOOK, not PLAYBOOK: COMMANDERS and BUCCANEERS have to fit beside it in full letters
  static const Text name[] = {u"AWAY BOOK", u"HOME BOOK", u"DIFFICULTY", u"QUARTERS", u"TIME OF DAY", u"WEATHER"};
  W b[64];
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 24, x1 - 24, y0 + 30, u"THIS GAME");
  float y = y0 + 56, step = (y1 - 12 - y) / 7;
  for (U i = 0; i < 7; i++, y += step) {
    const volatile U *row = (const volatile U *)(0x526a70 + 0x34 * i);
    Text t = row[0] == 7 && row[8] && (i > 2 || V(i == 1 ? 0xe5fe7c : i ? 0xe5fe78 : 0xe5fe64)) ? ((Text (*)(void))row[8])() : 0;
    U place = V(0xe5fe64);
    if (i == 6 && place && V(place + 0x18)) t = u"INDOORS";              // a dome: the weather that was set does not come in
    upper(b, t, b + 60);
    if (i == 1 || i == 2) own_book(V(i == 1 ? 0xe5fe6c : 0xe5fe68), b);
    if (!i) { shrink(x0 + 26, y + step / 2, b, 24, 18, x1 - x0 - 52, NOW); continue; }
    rule(x0 + 24, x1 - 24, y);
    float used = text(x0 + 26, y + step / 2, name[i - 1], 18, 0, OVER, LEFT), room = x1 - x0 - 72 - used;
    text(x1 - 26, y + step / 2, b, 20, room, NORMAL, RIGHT);
  }
}
static void rows_of(U *menu, float x0, float x1, float *foot) {
  static const Text about[] = {u"KICK OFF WITH THESE TWO COACHES", u"A VIP CALLS THE PLAYS OF THE CPU", u"A HEAD COACH CALLS THE PLAYS OF THE CPU",
                               u"THE STARTERS OF BOTH TEAMS", u"STADIUM, WEATHER, PLAYBOOKS, TIME", u"YOUR VIP PROFILES"};
  U live = V((U)menu + 0x10c), kind = KIND, n = 0, first = 0, on = 0, fit = 9;
  Entry *e = (Entry *)(live + 0x10);
  if (kind) { n = ((U (*)(void))0x366f80)(); first = FIRST; on = CHOSEN; }
  else if (live) { for (U i = 0; i < V(live + 8); i++) n += !e[i].hidden; on = V(((U (FAST *)(U))0x6e630)((U)menu) + 4); }
  U shown = n - first < fit ? n - first : fit, small = n < 7;
  float step = kind ? small ? 60 : 78 : 60, y = 122, low = small ? 122 + 6 * 60 + 46 : 878;
  glass(x0, 110, x1, low, 0, 0);
  Text under = kind ? u"HIS PLAY CALLING, ON THE CPU'S SIDE" : 0;
  if (!n) { Area a = {x0, 110, x1, low}; empty(&a, kind == 1 ? u"NO VIP PROFILES YET" : u"NOBODY TO CHOOSE"); under = 0; }
  for (U i = 0; i < shown; i++, y += step) {
    U at = first + i, chosen = at == on, team = 0, gray = 0;
    W b[64];
    Text t = 0;
    if (kind) {
      __asm__ volatile("call *%1" : "=a"(t) : "r"(0x367060), "a"(at) : "ecx", "edx", "memory", "cc");    // the old list's own name of a row
      if (kind == 2) team = at < ((U (*)(void))0xc0960)() ? GAME1(0xc09b0, at) : 0;
      U coach = team ? V(team + 0x14c) : 0;
      W *z = b;
      if (coach) { z = upper(b, (Text)V(coach), b + 24); *z++ = ' '; t = (Text)V(coach + 4); }
      upper(z, t, b + 60);
    } else {
      while (e->hidden) e++;
      upper(b, e->text, b + 60);
      gray = e->disabled;
      U id = (e->source - 0x585308) / 0x34;
      if (chosen && id < 6) under = about[id];
      e++;
    }
    Row look = row(x0, x1, y, y + step, gray ? ROW_DONE : ROW_COMING, chosen);
    if (kind == 2 && team) logo(team, x0 + 56, y + step / 2, 50);
    text(x0 + (kind == 2 ? 96 : 32), y + step / 2, b, kind == 2 ? 24 : 28, x1 - x0 - (kind == 2 ? 122 : 60), look.text, LEFT);
  }
  if (small && under) text(x0 + 32, low - 24, under, 18, x1 - x0 - 56, OVER, LEFT);
  if (n > fit) {
    Body b = {.strip = {x0 + 24, low - 40, x1 - 24, low}};
    more_rows(&b, first, n - first - shown);
  }
  *foot = low;
}
void coach_matchup(U *menu) {
  static const Text title[] = {u"COACH MATCHUP", u"VIP COACHES", u"NFL COACHES"};
  U team[] = {SIDE(0, 0), SIDE(1, 0)}, cpu = team[V(0xcc2464) & 1];
  W sub[80] = {0}, *e = sub;
  if (KIND) upper(put(e, u"WHO COACHES THE "), cpu ? (Text)V(cpu + 0x104) : u"CPU", sub + 60);
  else if (team[0] && team[1]) { e = put(upper(e, (Text)V(team[0] + 0x104), sub + 36), u" AT "); upper(e, (Text)V(team[1] + 0x104), sub + 78); }
  Sides c;
  versus_colours(team, &c);                               // two clubs of nearly the same colour: the visitor takes his second one
  for (U s = 0; s < 2; s++) { if (!team[s]) c.wing[s] = 0xff5a6b80; if (c.wing[s] == 0xffc3cad2) c.wing[s] = 0xff77818d; two_clubs[s] = c.wing[s] | 0xff000000; }
  Page p = {title[KIND < 3 ? KIND : 0], 0, 0, 0, PAGE_OWN_LIST, *sub ? sub : 0, 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, foot, mid = x0 + 440, w = (x1 - mid - 12) / 2;
  rows_of(menu, x0, mid - 12, &foot);
  if (foot < 860) this_game(x0, mid - 12, foot + 12, b.list.y1);
  for (U s = 0; s < 2; s++) {
    float l = mid + (w + 12) * (float)s;
    who(l, l + w, 110, s, c.wing[s], c.plate[s]);
    calls(l, l + w, 388, s, c.wing[s]);
  }
  prompt(B_A, KIND ? u"CHOOSE" : u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
  two_clubs[0] = two_clubs[1] = 0;
}
// Stands in the page's definition for 0xF3E90, the handler of pages with rows.
U FAST coach_page(U *menu, U message) {
  if (message == 7) return 1;
  if (message == 8) { coach_matchup(menu); return 1; }
  return ((U (FAST *)(U *, U))0xf3e90)(menu, message);
}
