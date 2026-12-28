// The scouting report's own pages: a unit of the next opponent, his four playmakers, both clubs unit by unit. And the coach's card.
// The game keeps the pages, their buttons and its choice of players; the shares are the numbers it works out when a page opens.
#include "scout.h"
typedef float (FAST *Rate2)(U, U);
typedef float (FAST *Stat)(U, U, U);
#define KIND V(0xc8b1f0)                           // 0 passing offense, 1 pass defense, 2 rushing offense, 3 run defense
#define SHARE(i) V(0xc8b20c + 4 * (i))
#define CARD(p) ((U (__attribute__((stdcall)) *)(U))0x2aff70)(p)      // the game's best healthy man of a unit, next opponent only
enum { MATCHUP = 0x51f4b0, PRIMETIME = 0x51fbb0, PASS_D = 0x51f880, PASS_O = 0x51f630, RUN_D = 0x51f9a8, RUN_O = 0x51f758, COACH = 0x52d9f8, RESULTS = 0x520088 };
static const Text unit_names[] = {u"PASSING OFFENSE", u"PASSING DEFENSE", u"RUSHING OFFENSE", u"RUSHING DEFENSE"};
static const unsigned char unit_of[] = {0, 2, 1, 3};                   // KIND to the order of units[] in hub.c
// Positions behind each group, as the game takes them (0x2B1340); the blocking is ours, it shows the whole passing offense there.
static const unsigned char groups[4][4][4] = {
  {{1, 0}, {2, 3, 9}, {2, 7, 8}, {3, 12, 13, 14}}, {{1, 4}, {2, 5, 6}, {2, 10, 11}, {2, 15, 16}},
  {{1, 7}, {1, 8}, {1, 9}, {3, 12, 13, 14}}, {{2, 10, 11}, {2, 5, 6}, {1, 4}, {2, 15, 16}}};
static const Text group_names[4][4] = {
  {u"QUARTERBACKS", u"RECEIVERS", u"RUNNING BACKS", u"OFFENSIVE LINE"}, {u"CORNERBACKS", u"SAFETIES", u"LINEBACKERS", u"DEFENSIVE LINE"},
  {u"RUNNING BACKS", u"FULLBACKS", u"TIGHT ENDS", u"OFFENSIVE LINE"}, {u"LINEBACKERS", u"SAFETIES", u"CORNERBACKS", u"DEFENSIVE LINE"}};
static const Text share_heads[] = {u"WHERE THE PASSING YARDS GO", u"WHO GETS THE SACKS", u"WHO RUNS THE BALL", u"WHO MAKES THE TACKLES"};
static const Text share_names[4][4] = {
  {u"WIDE RECEIVERS", u"TIGHT ENDS", u"RUNNING BACKS", u"FULLBACKS"}, {u"DEFENSIVE LINE", u"LINEBACKERS", u"DEFENSIVE BACKS", 0},
  {u"RUNNING BACKS", u"FULLBACKS", u"QUARTERBACK", 0}, {u"LINEBACKERS", u"DEFENSIVE LINE", u"SAFETIES", u"CORNERBACKS"}};

void group_rates(U club, U kind, short *to) {
  for (U g = 0; g < 4; g++) {
    const unsigned char *at = groups[kind & 3][g];
    float sum = 0;
    for (U i = 1; i <= at[0]; i++) sum += ((Rate2)0xc4690)(club, at[i]);
    to[g] = (short)(sum / at[0] * 1000);
  }
}
static U best_of(U club, const unsigned char *at) {            // who plays there, without the men who are out
  U best = 0;
  for (U i = 0; i < B(club + 0x11c); i++) {
    U p = V(club + 4 * i), in = 0;
    for (U k = 1; k <= at[0]; k++) in |= B(p + 0x35) == at[k];
    if (in && (!hurt(p) || can_play_hurt(p)) && (!best || shown_overall(p) > shown_overall(best))) best = p;
  }
  return best;
}
static U opponent(U me, U *w, U *g) { *w = next_game(me, g); return *w == NONE ? 0 : AWAY(*w, *g) == me ? HOME(*w, *g) : AWAY(*w, *g); }
static void place_text(U club, U u, float x, float y, float h, U c, U align) {
  W s[8];
  U n = unit_place(club, u);
  if (n) { place_word(s, n); text(x, y, s, h, 0, c, align); }
}
// His season as the old card counts it (0x2B07E0): yards and touchdowns, tackles and interceptions, tackles and sacks; a lineman's years.
// 0xD1 = passing, rushing and receiving yards, 0xD6 = all touchdowns (0xD4, which the game's own small card asks, leaves out the
// receiving ones). List of the fields: notes/menus.md, SEASON NUMBERS.
// single: "1 SACK" where the number stands before the word; a table keeps its heading.
static U season_of(U p, W out[2][12], Text *names, U single) {
  static const Text ball[] = {u"YARDS", u"TOUCHDOWNS"}, back[] = {u"TACKLES", u"INTERCEPTIONS"}, front[] = {u"TACKLES", u"SACKS"};
  U c = B(p + 0x35), id[2];
  if (!c || c == 3 || c - 7 < 3) { id[0] = 0xd1; id[1] = 0xd6; names[0] = ball[0]; names[1] = ball[1]; }
  else if (c - 4 < 3) { id[0] = 0x32; id[1] = 0x17; names[0] = back[0]; names[1] = back[1]; }
  else if (c - 10 < 2 || c - 15 < 2) { id[0] = 0x32; id[1] = 0xb8; names[0] = front[0]; names[1] = front[1]; }
  else return 0;
  ((void (*)(void))0x14f360)();
  for (U i = 0; i < 2; i++) {
    float v = ((Stat)0xcb240)(p, id[i], 11);
    int twice = (int)(v * 2 + (v < 0 ? -.5f : .5f));
    W *e = put_number(out[i], twice / 2);
    if (twice & 1) put(e, u".5");
    if (single && twice == 2) names[i] = names[i] == ball[1] ? u"TOUCHDOWN" : names[i] == back[1] ? u"INTERCEPTION" : names[i] == front[1] ? u"SACK" : names[i] == ball[0] ? u"YARD" : u"TACKLE";
  }
  ((void (*)(void))0x14ee10)();
  return 2;
}
static W *years(W *at, U p) {
  U n = V(p + 0x24) >> 8 & 31;
  return n == 1 ? put(at, u"ROOKIE") : put(put_number(at, n), u" YEARS IN THE LEAGUE");
}
static void who(const Area *face, U p, U club) {
  if (photographed(p)) photo(face, p, club); else logo(club, (face->x0 + face->x1) / 2, (face->y0 + face->y1) / 2, (face->y1 - face->y0) * .7f);
}
// The head is always the person's own club, logo and colour. A page about the opponent names him in its title.
static Page theirs(U me, U them, Text title, W *name, W *fact, W *rec, U flags) {
  where(fact);
  W *e = put(name, NICK(them)); *e++ = ' ';
  put(e, title);
  title_record(rec, index_of(them));
  return (Page){name, me, fact, 0, flags, rec};
}
static Page opened(U them, Text title, W *fact, W *rec, U flags) {
  W *e;
  where(fact);
  e = put(rec, NICK(them)); *e++ = ' '; *e++ = ' ';
  title_record(e, index_of(them));
  return (Page){title, them, fact, 0, flags, rec};
}

// ---- what the old page of a unit says beside that: the unit's totals, four duels and the staff's advice. All the game's own:
// 0x2AFBF0 writes a total (2..5) and its heading (6..9), 0x2AEEF0 a duel's man or line (table 0x520DF0, 16 a kind) and
// 0x2AF2C0 the three lines of advice about our weakest duel. Asked once when the page opens.
typedef void (__attribute__((fastcall)) *Cell)(U, U, W *, U, U);
typedef struct { U key, man[8]; short value[8]; W name[8][20], total[4][12], head[4][16], take[100], why[112]; } Duels;
Duels duels;
static int side_of(U code, U club, U *man, W *line) {
  int v = (int)(U)man;
  *man = 0;
  __asm__ volatile("push %3; call *%4" : "+a"(v), "+c"(line), "+d"(code) : "r"(club), "r"(0x2aeef0) : "memory", "cc");
  return v;
}
static void short_name(U p, W *to);
// What a duel measures is not the overall that stands beside it: one skill or a mix of them. The staff's advice goes by that.
static Text skill(U code) {
  switch (code) {
    case 7: case 11: return u" RECEIVING";
    case 9: case 13: return u" COVERAGE";
    case 23: return u" RUNNING";
    case 25: return u" TACKLE";
    case 27: return u" RUN BLOCKING";
    case 31: return u" RUN DEFENSE";
  }
  return 0;
}
static W *measured_side(W *e, U man, int v, Text what) {
  W name[24];
  short_name(man, name);
  return put(put_number(put(put(e, name), u" "), v), what);
}
static void spell(W *s) {                          // the old page's short headings; PD is passes defended (statistic 0x22)
  static const Text words[][2] = {{u"PD", u"PASSES DEFENDED"}, {u"SCK", u"SACKS"}, {u"TKL", u"TACKLES"}, {u"FUM", u"FUMBLES"}, {u"COM", u"COMP"}};
  for (U i = 0; i < 5; i++) {
    U k = 0;
    while (words[i][0][k] && s[k] == words[i][0][k]) k++;
    if (!words[i][0][k] && !s[k]) { put(s, words[i][1]); return; }
  }
}
static void ask_duels(U me, U them) {
  int v_of[8], worst = 0;
  U key = (KIND << 28 ^ them ^ me << 4) | 1;
  if (duels.key == key) return;
  duels.key = key;
  for (U i = 0; i < 4; i++) {
    duels.total[i][0] = duels.head[i][0] = 0;
    ((Cell)0x2afbf0)(0, 2 + i, duels.total[i], 0, 0);
    ((Cell)0x2afbf0)(0, 6 + i, duels.head[i], 0, 0);
    spell(duels.head[i]);
  }
  // Three totals the original adds up wrong: a passing offense's INT were the ones its own men caught (0x17, thrown is 0x16), and every
  // man's sacks lost their half before they were added. Half sacks are 0x2F.
  if ((KIND & 3) != 2) {
    U pass = !(KIND & 3), sum = 0;
    ((void (*)(void))0x14f360)();
    for (U i = 0; i < B(them + 0x11c); i++) sum += (U)(((Stat)0xcb240)(V(them + 4 * i), pass ? 0x16 : 0x2f, 11) + .5f);
    ((void (*)(void))0x14ee10)();
    W *e = put_number(duels.total[3], pass ? sum : sum / 2);
    if (!pass && sum & 1) put(e, u".5");
  } else {                                         // its AVG was the men's own averages cut to whole yards: 120 yards in 27 carries were 3
    int n[2] = {0, 0};
    for (U i = 0; i < 2; i++) for (W *w = duels.total[i]; *w; w++) if (*w >= '0' && *w <= '9') n[i] = n[i] * 10 + *w - '0';
    U below = duels.total[1][0] == '-', tenths = n[0] ? (n[1] * 10 + n[0] / 2) / n[0] : 0;
    if (n[0]) { W *e = put_number(put(duels.total[2], below && tenths ? u"-" : u""), tenths / 10); put_number(put(e, u"."), tenths % 10); }
  }
  for (U i = 0; i < 8; i++) {                      // the game's order: his man, his value, our man, our value
    U club = i & 1 ? me : them, man, other;
    W words[48];
    words[0] = 0; duels.name[i][0] = 0;
    side_of(V(0x520df0 + 4 * (16 * (KIND & 3) + 2 * i)), club, &man, words);
    int v = side_of(V(0x520df0 + 4 * (16 * (KIND & 3) + 2 * i + 1)), club, &other, words + 24);
    duels.man[i] = man; v_of[i] = v;
    duels.value[i] = (short)(man ? shown_overall(man) : v);
    if (!man) { U k = 0; for (; words[k] && k < 19; k++) duels.name[i][k] = words[k]; duels.name[i][k] = 0; }
  }
  for (int i = 1; i < 4; i++) if (v_of[2 * i] - v_of[2 * i + 1] >= v_of[2 * worst] - v_of[2 * worst + 1]) worst = i;      // the one the game's advice is about
  Text his = skill(V(0x520df0 + 4 * (16 * (KIND & 3) + 4 * worst + 1))), ours = skill(V(0x520df0 + 4 * (16 * (KIND & 3) + 4 * worst + 3)));
  duels.why[0] = 0;
  if (duels.man[2 * worst] && duels.man[2 * worst + 1] && his && ours && v_of[2 * worst] >= v_of[2 * worst + 1])
    measured_side(put(measured_side(duels.why, duels.man[2 * worst + 1], v_of[2 * worst + 1], ours), u" AGAINST "), duels.man[2 * worst], v_of[2 * worst], his);
  W *e = duels.take;
  for (U i = 0; i < 3; i++) {
    W words[64];
    words[0] = 0;
    ((Cell)0x2af2c0)(0, i, words, 0, 0);
    W *w = words;
    if (e > duels.take && e[-1] != ' ' && *w) *e++ = ' ';
    while (*w && e < duels.take + 98) *e++ = *w++;
  }
  while (e > duels.take && e[-1] == ' ') e--;
  *e = 0;
}
static void short_name(U p, W *to) {                // the initial and the last name
  Text a = (Text)V(p + 0x10);
  if (*a) { *to++ = *a; *to++ = '.'; *to++ = ' '; }
  put(to, (Text)V(p + 0x14));
}
static void duel_side(U i, float x, float m, float room, U c, U align) {
  W s[48];
  U p = duels.man[i];
  if (p) { W *e = put(s, spot(B(p + 0x35))); *e++ = ' '; short_name(p, e); }
  text(x, m, p ? s : duels.name[i], 24, room, c, align);
}

// ---- one unit ----------------------------------------------------------------------------------------------------------
static void unit(U *menu, U me, U them) {
  U k = KIND & 3, u = unit_of[k], p = CARD(k), top = 0;
  W fact[48], rec[48], name[48], s[64], n[2][12];
  Text names[2];
  Page pg = theirs(me, them, unit_names[k], name, fact, rec, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_OWN_LIST | PAGE_TICKER);
  Body b = page(menu, &pg);
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  ask_duels(me, them);
  float x0 = 72, x1 = b.list.x1, floor = b.panel.y1, end = floor - 78, l = x0 + 24, r = x1 - 24;
  glass(x0, 110, x1, 440, wing_colour(them), 0);
  if (p) {
    Area face = {x0 + 20, 134, x0 + 318, 432};
    who(&face, p, them);
    float x = face.x1 + 30;
    text(x, 160, u"PLAYER TO WATCH", 18, 0, OVER, LEFT);
    float wide = number(r, 200, shown_overall(p), 60, NOW, RIGHT);
    text(x, 206, name_of(p, s), 38, r - x - (wide > 110 ? wide : 110) - 20, NOW, LEFT);
    W *e = put(put(s, spot(B(p + 0x35))), u", ");
    years(e, p);
    text(x, 254, s, 20, r - x - 130, NORMAL, LEFT);
    text(r, 254, u"OVERALL", 18, 0, OVER, RIGHT);
    U cells = season_of(p, n, names, 1);
    rule(x, r, 296);
    for (U i = 0; !cells && i < 3; i++) {          // a lineman: the three ratings the game names first
      float at = x + i * (r - x) / 3;
      number(at, 348, (int)((Three)0xe6620)(p, B(p + 0x35), i), 48, NOW, LEFT);
      text(at, 398, (Text)((Three)0xe65f0)(B(p + 0x35), i, 0), 18, (r - x) / 3 - 14, OVER, LEFT);
    }
    for (U i = 0; i < cells; i++) {
      float at = x + i * (r - x) / 2;
      text(at, 348, n[i], 48, 0, NOW, LEFT);
      text(at, 398, names[i], 18, 0, OVER, LEFT);
    }
  } else logo(them, (x0 + x1) / 2, 275, 230);
  glass(x0, 452, x1, end, 0, 0);
  heading(l, r, 484, share_heads[k]);
  float used = 0, at = l;                          // the unit's totals, a line of their own from edge to edge
  for (U i = 0; i < 4; i++) used += text_width(duels.total[i], 28) + 10 + text_width(duels.head[i], 18);
  for (U i = 0; i < 4; i++, at += (r - l - used) / 3) {
    text(at, 524, duels.total[i], 28, 0, NOW, LEFT);
    at += text_width(duels.total[i], 28) + 10;
    text(at, 527, duels.head[i], 18, 0, OVER, LEFT);
    at += text_width(duels.head[i], 18);
  }
  rule(l, r, 548);
  U sum = 0;
  for (U i = 0; i < 4; i++) { sum += SHARE(i); if (SHARE(i) > SHARE(top)) top = i; }
  if (!sum) text(l, 580, u"NO GAMES PLAYED YET", 22, 0, NORMAL, LEFT);
  U rows = share_names[k][3] ? 4 : 3;
  float y = 550, step = (end - 550 - 6) / rows;
  for (U i = 0; sum && i < rows; i++, y += step) {
    float m = y + step / 2, bar = l + 290, wide = r - 118 - bar;
    if (i) rule(l, r, y);
    text(l, m, share_names[k][i], 22, 270, i == top ? NOW : NORMAL, LEFT);
    plate(bar, m - 7, bar + wide, m + 7, 7, 0xff2a2d33);
    if (SHARE(i) > 1) plate(bar, m - 7, bar + wide * SHARE(i) / 100, m + 7, 7, i == top ? wing_colour(them) : 0xff70757c);
    put(put_number(s, SHARE(i)), u"%");
    text(r, m, s, 28, 0, i == top ? NOW : NORMAL, RIGHT);
  }
  // Right: how good both units are, man against man, and how good each of his positions is.
  Sides pair;
  sides(them, me, &pair);
  pane(110, 266, pair.wing[0], pair.wing[1]);
  holder_in(PANE_MID, 111, 200, 36, pair.plate[1], u"NFL RANK", 18);
  for (U i = 0; i < 2; i++) {
    U club = i ? me : them;
    float edge = i ? PANE_X1 : PANE_X0, dir = i ? -1 : 1;
    logo(club, edge + dir * 70, 188, 96);
    place_text(club, i ? u ^ 2 : u, edge + dir * 222, 184, 44, NOW, MIDDLE);
    text(edge + dir * 222, 236, (i ? k ^ 1 : k) & 1 ? u"DEFENSE" : u"OFFENSE", 18, 0, NORMAL, MIDDLE);
  }
  text(PANE_MID, 184, u"VS", 20, 0, OVER, MIDDLE);
  l = PANE_X0 + 28; r = PANE_X1 - 28;
  float low = end - 160;
  pane(278, low - 12, 0, 0);
  heading(l, r, 308, u"HEAD TO HEAD");
  heads_line(l, r, 328);
  y = 332; step = (low - 12 - 332 - 6) / 4;
  for (U i = 0; i < 4; i++, y += step) {
    int a = duels.value[2 * i], b = duels.value[2 * i + 1];
    float m = y + step / 2;
    if (i) rule(l, r, y);
    float left = number(PANE_MID - 30, m, a, 36, a >= b ? NOW : OVER, RIGHT), right = number(PANE_MID + 30, m, b, 36, b >= a ? NOW : OVER, LEFT);
    duel_side(2 * i, l, m, PANE_MID - 44 - left - l, a >= b ? NOW : NORMAL, LEFT);
    duel_side(2 * i + 1, r, m, r - PANE_MID - 44 - right, b >= a ? NOW : NORMAL, RIGHT);
    text(PANE_MID, m, u"VS", 16, 0, OVER, MIDDLE);
  }
  pane(low, end, 0, 0);
  put(put(s, u"THE "), NICK(them));
  heading(l, r, low + 28, s);
  text(r, low + 28, u"NFL RANK", 18, 0, OVER, RIGHT);
  heads_line(l, r, low + 46);
  for (U i = 0; i < 4; i++) {                      // two by two
    float gx = i & 1 ? PANE_MID + 12 : l, gz = i & 1 ? r : PANE_MID - 12, m = low + 76 + (i >> 1) * 54;
    if (i == 2) rule(l, r, low + 103);
    text(gx, m, group_names[k][i], 16, gz - gx - 92, NORMAL, LEFT);
    place_text(them, 4 + i, gz, m, 25, NOW, RIGHT);
  }
  glass(x0, end + 12, PANE_X1, floor, 0, 0);
  float w = text_width(u"YOUR STAFF", 20);
  float mid = (end + 12 + floor) / 2, up = duels.why[0] ? 15 : 0, a = x0 + 24 + w + 28, room = PANE_X1 - x0 - 76 - w;
  text(x0 + 24, mid - up, u"YOUR STAFF", 20, 0, OVER, LEFT);
  text(a, mid - up, duels.take, up ? 22 : 24, room, NOW, LEFT);
  if (up) text(a, mid + 15, duels.why, 18, room, NORMAL, LEFT);
  page_end();
}

// ---- his four playmakers -----------------------------------------------------------------------------------------------
static void primetime(U *menu, U me, U them) {
  static const Text parts[] = {u"PASSING GAME", u"SECONDARY", u"GROUND GAME", u"FRONT SEVEN"};
  static const unsigned char order[] = {0, 2, 3, 1};           // offense, then defense
  W fact[48], rec[48], name[48], s[64], n[2][12];
  Text names[2];
  Page pg = theirs(me, them, u"PLAYMAKERS", name, fact, rec, PAGE_OWN_LIST | PAGE_TICKER);
  Body b = page(menu, &pg);
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  float gap = 12, wide = (page_w - 144 - 3 * gap) / 4, y0 = 110, y1 = b.list.y1, pic = y0 + 46 + 286;
  for (U i = 0; i < 4; i++) {
    U p = CARD(order[i]);
    float x0 = 72 + i * (wide + gap), x1 = x0 + wide, l = x0 + 22, r = x1 - 22;
    glass(x0, y0, x1, y1, wing_colour(them), 0);
    holder(x0 + wide / 2, y0 + 1, 236, 38, them, parts[order[i]], 18);
    if (!p) { logo(them, x0 + wide / 2, (y0 + y1) / 2, 180); continue; }
    Area face = {x0 + 14, y0 + 46, x1 - 14, pic};
    who(&face, p, them);
    text(l, pic + 32, (Text)V(p + 0x10), 20, r - l - 90, NORMAL, LEFT);
    text(l, pic + 70, (Text)V(p + 0x14), 34, r - l - 20 - number(r, pic + 50, shown_overall(p), 50, NOW, RIGHT), NOW, LEFT);
    W *e = put(put(s, spot(B(p + 0x35))), u", ");
    U pro = V(p + 0x24) >> 8 & 31;
    if (pro == 1) put(e, u"ROOKIE"); else put_number(put(e, u"YEAR "), pro);
    text(l, pic + 108, s, 18, r - l - 120, OVER, LEFT);
    text(r, pic + 108, u"OVERALL", 18, 0, OVER, RIGHT);
    heads_line(l, r, pic + 132);
    U cells = season_of(p, n, names, 0);
    float y = pic + 134, step = (y1 - y - 6) / 5;
    for (U k = 0; k < 5; k++, y += step) {
      float m = y + step / 2;
      if (k) rule(l, r, y);
      if (k < cells) {
        text(l, m, names[k], 20, 0, NORMAL, LEFT);
        text(r, m, n[k], 26, 0, NOW, RIGHT);
      } else {                                     // the ratings the game names first for his position; five for a lineman
        text(l, m, (Text)((Three)0xe65f0)(B(p + 0x35), k - cells, 0), 20, r - l - 70, NORMAL, LEFT);
        number(r, m, (int)((Three)0xe6620)(p, B(p + 0x35), k - cells), 26, NORMAL, RIGHT);
      }
    }
  }
  page_end();
}

// The day and the kickoff of a game as they stand in the game's own calendar (0xC4F10: month, day, year, hour, minute after
// the two clubs). The calendar has no morning or evening: 9:30 is a morning game, everything from 12 on is not. 0 = no day there.
static U when(U w, U g, W *day, W *hour) {
  static const Text names[] = {u"SUNDAY", u"MONDAY", u"TUESDAY", u"WEDNESDAY", u"THURSDAY", u"FRIDAY", u"SATURDAY"};
  static const unsigned char shift[] = {0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4};
  const unsigned char *d = (const unsigned char *)((Pair)0xc4f10)(w, g);
  U month = d[3], year = 2000 + d[5] - (month < 3);
  *day = *hour = 0;
  if (month - 1 > 11 || d[4] - 1u > 30) return 0;
  W *e = put(put(day, names[(year + year / 4 - year / 100 + year / 400 + shift[month - 1] + d[4]) % 7]), u", ");
  e = put(e, (Text)V(0xac6084 + 4 * month)); *e++ = ' ';
  put_number(e, d[4]);
  if (d[6] - 1u > 11 || d[7] > 59) return 1;
  e = put_number(hour, d[6]); *e++ = ':';
  *e++ = '0' + d[7] / 10; *e++ = '0' + d[7] % 10;
  put(e, d[6] - 9u < 3 ? u" AM" : u" PM");
  return 1;
}

// ---- both clubs, unit by unit ------------------------------------------------------------------------------------------
static void both(U *menu, U me, U them, U w, U g) {
  static const Text left[] = {u"PASSING OFFENSE", u"RUSHING OFFENSE", u"PASSING DEFENSE", u"RUSHING DEFENSE"};
  static const unsigned char key[4][6] = {{3, 0, 3, 9}, {1, 7}, {3, 4, 5, 6}, {4, 10, 11, 15, 16}};      // who stands for a unit
  U club[] = {AWAY(w, g), HOME(w, g)};
  W fact[48], rec[48], s[64], hour[16];
  Records all;
  Page pg = opened(me, u"MATCHUP", fact, rec, PAGE_OWN_LIST | PAGE_TICKER);
  put(put(rec, HOME(w, g) == me || week_neutral(w) ? u"VS " : u"AT "), NICK(them));                              // the records stand on the card
  Body b = page(menu, &pg);
  float x0 = 72, x1 = page_w - 72, mid = page_w / 2;
  Sides pair;
  count(&all);
  sides(club[0], club[1], &pair);
  glass(x0, 110, x1, 278, pair.wing[0], pair.wing[1]);
  if (!when(w, g, s, hour)) week_put(s, w);
  holder_in(mid, 111, 320, 40, pair.plate[1], s, 18);
  for (U i = 0; i < 2; i++) {
    float edge = i ? x1 : x0, dir = i ? -1 : 1;
    logo(club[i], edge + dir * 104, 194, 144);
    text(edge + dir * 208, 176, NICK(club[i]), 40, 400, NOW, i ? RIGHT : LEFT);
    record_now(s, &all, index_of(club[i]));
    text(edge + dir * 208, 228, s, 24, 0, NORMAL, i ? RIGHT : LEFT);
  }
  text(mid, *hour ? 190 : 208, week_between(w), 26, 0, NORMAL, MIDDLE);
  if (*hour) text(mid, 234, hour, 24, 0, NOW, MIDDLE);
  glass(x0, 290, x1, b.list.y1, 0, 0);
  float l = x0 + 24, r = x1 - 24, y = 334, step = (b.list.y1 - 334 - 6) / 4;
  text(l, 314, u"UNIT AND KEY PLAYER", 18, 0, OVER, LEFT);
  text(r, 314, u"UNIT AND KEY PLAYER", 18, 0, OVER, RIGHT);
  text(mid, 314, u"NFL RANK", 18, 0, OVER, MIDDLE);
  heads_line(l, r, 330);
  for (U i = 0; i < 4; i++, y += step) {
    float m = y + step / 2;
    U place[2] = {unit_place(club[0], i), unit_place(club[1], i ^ 2)};
    if (i) rule(l, r, y);
    for (U k = 0; k < 2; k++) {
      U u = k ? i ^ 2 : i, p = best_of(club[k], key[u]), better = place[k] <= place[!k];
      float edge = k ? r : l, dir = k ? -1 : 1;
      text(edge, m - 18, left[u], 28, 440, better ? NOW : NORMAL, k ? RIGHT : LEFT);
      if (p) {
        name_of(p, s);
        W *e = s;
        while (*e) e++;
        *e++ = ' '; *e++ = ' ';
        e = put(e, spot(B(p + 0x35))); *e++ = ' '; *e++ = ' ';
        put_number(e, shown_overall(p));
        text(edge, m + 22, s, 20, 440, NORMAL, k ? RIGHT : LEFT);
      }
      if (place[k]) { place_word(s, place[k]); text(mid - dir * 150, m, s, 48, 0, better ? NOW : DONE, MIDDLE); }
    }
    text(mid, m, u"VS", 18, 0, OVER, MIDDLE);
  }
  prompt(B_A, u"OPPOSITION STUDY");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- what the week's training brought ------------------------------------------------------------------------------------
// The game works the numbers out when the page opens (0x2B1050): every position before (0xC8B254) and after (0xC8B258), and
// the team's focus and morale, -1 to 1 as its four arrows stood, before (first two) and after.
#define BEFORE(i) F(0xc8b254 + 8 * (i))
#define AFTER(i) F(0xc8b258 + 8 * (i))
// Read from the program: the first pair (0xC8B2DC) always follows the last result (0x2A8E10) and rises with praise, the second
// can fall after a win and rises with criticism. So the first is morale, the second focus. Still to be seen on the old page.
#define FOCUS 1
static int tenths(float v) { return (int)(v * 1000 + .5f); }
static W *decimal(W *at, int t) { at = put_number(at, t / 10); *at++ = '.'; return put_number(at, t % 10); }
static void gains(float x0, float x1, float end, Text head, const unsigned char *at, U n, U me) {
  float l = x0 + 24, r = x1 - 24, y = 166, step = (end - y - 6) / 9;
  W s[16];
  glass(x0, 110, x1, end, 0, 0);
  heading(l, r, 142, head);
  text(r, 142, u"CHANGE", 18, 0, OVER, RIGHT);
  heads_line(l, r, 162);
  for (U i = 0, rows = 0; i < n; i++) {
    if (!((Pair)0xc3cb0)(me, at[i])) continue;                 // nobody plays there: the game's number is only its floor
    int was = tenths(BEFORE(at[i])), now = tenths(AFTER(at[i])), up = now - was;
    float m = y + step / 2, bar = l + 76, wide = r - 178 - bar;
    if (rows++) rule(l, r, y);
    y += step;
    text(l, m, spot(at[i]), 24, 66, up ? NOW : NORMAL, LEFT);
    plate(bar, m - 6, bar + wide, m + 6, 6, 0xff2a2d33);
    float to = now < 0 ? 0 : now > 1000 ? 1 : now / 1000.f;
    if (to > .03f) plate(bar, m - 6, bar + wide * to, m + 6, 6, up ? wing_colour(me) : 0xff70757c);
    decimal(s, now);
    text(r - 90, m, s, 24, 0, up ? NOW : NORMAL, RIGHT);
    if (up) { s[0] = up < 0 ? '-' : '+'; decimal(s + 1, up < 0 ? -up : up); text(r, m, s, 22, 0, up < 0 ? OVER : NOW, RIGHT); }
    else text(r, m, u"-", 22, 0, OVER, RIGHT);
  }
}
static void mood(float l, float r, float y, Text name, float was, float now, U me) {
  static const Text when[] = {u"BEFORE", u"AFTER"};
  heading(l, r, y, name);
  for (U i = 0; i < 2; i++) {
    float v = i ? now : was, m = y + 50 + i * 44, bar = l + 124, wide = r - bar;
    v = v < -1 ? -1 : v > 1 ? 1 : v;
    text(l, m, when[i], 20, 0, i ? NOW : NORMAL, LEFT);
    plate(bar, m - 6, bar + wide, m + 6, 6, 0xff2a2d33);
    float at = bar + 10 + (wide - 20) * (v + 1) / 2;
    plate(at - 9, m - 15, at + 9, m + 15, 6, i ? wing_colour(me) : 0xff9aa0a8);
  }
  text(l + 124, y + 126, u"POOR", 18, 0, OVER, LEFT);
  text(r, y + 126, u"GOOD", 18, 0, OVER, RIGHT);
}
static void results(U *menu, U me) {
  static const unsigned char offense[] = {0, 7, 8, 3, 9, 14, 13, 12}, defense[] = {16, 15, 10, 11, 4, 5, 6, 1, 2};
  W fact[48], rec[48], s[48];
  Page pg = opened(me, u"TRAINING RESULTS", fact, rec, PAGE_OWN_LIST | PAGE_TICKER);
  Body b = page(menu, &pg);
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  float wide = (page_w - 144 - 24) / 3, end = b.list.y1, x = 72 + 2 * (wide + 12), l = x + 24, r = x + wide - 24;
  gains(72, 72 + wide, end, u"OFFENSE", offense, 8, me);
  gains(84 + wide, 84 + 2 * wide, end, u"DEFENSE AND KICKING", defense, 9, me);
  int best = 0, up = 0, down = 0;
  U at = 0;
  for (U i = 0; i < 17; i++) {
    int d = tenths(AFTER(i)) - tenths(BEFORE(i));
    up += d > 0; down += d < 0;
    if (d > best) { best = d; at = i; }
  }
  glass(x, 110, x + wide, 344, wing_colour(me), 0);
  logo(me, x + 100, 227, 140);
  if (best) {
    s[0] = '+'; decimal(s + 1, best);
    text(l + 170, 176, s, 52, 0, NOW, LEFT);
    put(put(s, u"BEST GAIN, "), spot(at));
    text(l + 170, 230, s, 20, r - l - 170, NORMAL, LEFT);
    put(put_number(put(put_number(s, up), u" UP, "), down), u" DOWN");
    text(l + 170, 276, s, 20, r - l - 170, OVER, LEFT);
  } else text(l + 170, 227, down ? u"NO GAINS THIS WEEK" : u"NOTHING CHANGED YET", 26, r - l - 170, NOW, LEFT);
  glass(x, 356, x + wide, end, 0, 0);
  mood(l, r, 392, u"TEAM FOCUS", F(0xc8b2dc + 4 * FOCUS), F(0xc8b2e4 + 4 * FOCUS), me);
  mood(l, r, 604, u"TEAM MORALE", F(0xc8b2e0 - 4 * FOCUS), F(0xc8b2e8 - 4 * FOCUS), me);
  page_end();
}

// ---- the coach's card --------------------------------------------------------------------------------------------------
#define H(a) ((int)*(volatile short *)(a))
static float line(float l, float r, float y, float step, Text name, Text value) {
  text(l, y + step / 2, name, 22, 0, OVER, LEFT);
  text(r, y + step / 2, value, 26, 0, NORMAL, RIGHT);
  return y + step;
}
static W *tally(W *at, U a, U n) {                 // wins, losses, and ties only where there are any
  at = put_number(at, H(a)); *at++ = '-';
  at = put_number(at, H(a + 2));
  if (n > 2 && H(a + 4)) { *at++ = '-'; at = put_number(at, H(a + 4)); }
  return at;
}
static void coach(U *menu, U me, U c) {
  Records all;
  More more[32];
  U mine = index_of(me), rank = 1;
  W fact[48], s[80], *e;
  count(&all); look(more); where(fact);
  Page pg = {u"HEAD COACH", me, fact, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_OWN_LIST | PAGE_TICKER, NICK(me)};
  Body b = page(menu, &pg);
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  float x0 = 72, x1 = b.list.x1, end = b.panel.y1, l = x0 + 24, r = x1 - 24, y;
  glass(x0, 110, x1, 560, wall_colour(me), 0);
  Area face = {x0 + 20, 130, x0 + 440, 550};
  if (!photo(&face, c + 0x3a, me)) logo(me, x0 + 230, 340, 300);
  float x = face.x1 + 32;
  text(x, 196, (Text)V(c), 28, r - x, NORMAL, LEFT);
  text(x, 248, (Text)V(c + 4), 50, r - x, NOW, LEFT);
  U with = H(c + 0x1c) + 1, best = H(c + 0x3c);
  put(put_number(s, with), with == 1 ? u" YEAR WITH THE TEAM" : u" YEARS WITH THE TEAM");
  text(x, 304, s, 20, r - x, NORMAL, LEFT);
  heads_line(x, r, 336);
  tally(s, c + 0x20, 3);
  text(x, 392, s, 54, r - x, NOW, LEFT);
  text(x, 444, u"CAREER RECORD", 18, 0, OVER, LEFT);
  U rings = H(c + 0x38);
  if (rings) { put(put_number(s, rings), rings == 1 ? u" SUPER BOWL WON" : u" SUPER BOWLS WON"); text(x, 506, s, 24, r - x, NOW, LEFT); }
  glass(x0, 572, x1, end, 0, 0);
  heading(l, r, 604, u"CAREER");
  y = 626;
  float step = (end - y - 6) / (best ? 4 : 3);
  tally(s, c + 0x34, 2); y = line(l, r, y, step, u"PLAYOFFS", s); rule(l, r, y);
  tally(s, c + 0x38, 2); y = line(l, r, y, step, u"SUPER BOWLS", s); rule(l, r, y);
  put_number(s, H(c + 0x30)); y = line(l, r, y, step, u"WINNING SEASONS", s);
  if (best) { rule(l, r, y); put_number(s, best); line(l, r, y, step, u"LONGEST WINNING STREAK", s); }
  const More *m = more + mine;
  pane(110, 344, wing_colour(me), 0);
  logo(me, PANE_X0 + 122, 227, 176);
  l = PANE_X0 + 28; r = PANE_X1 - 28;
  record_and_place(l + 230, &all, me);
  pane(356, end, 0, 0);
  heading(l, r, 388, PHASE < 7 ? u"LAST SEASON" : u"THIS SEASON");
  for (U i = 0; i < 32; i++) rank += F(0xe41bdc + 4 * i) > F(0xe41bdc + 4 * mine);
  y = 410; step = (end - y - 6) / 7;
  for (U i = 0; i < 7; i++) {
    static const Text names[] = {u"WINNING PERCENTAGE", u"POWER RANKING", u"POINTS SCORED", u"POINTS ALLOWED", u"AT HOME", u"ON THE ROAD", u"STREAK"};
    if (i) rule(l, r, y);
    if (!i) percent(s, all.n[mine]);
    else if (i == 1) put_number(s, rank);
    else if (i == 2) put_number(s, m->points);
    else if (i == 3) put_number(s, m->against);
    else if (i == 4) three(s, m->home);
    else if (i == 5) three(s, m->road);
    else if (m->streak) { e = s; *e++ = m->streak > 0 ? 'W' : 'L'; put_number(e, m->streak > 0 ? m->streak : -m->streak); }
    else put(s, u"-");
    y = line(l, r, y, step, names[i], s);
  }
  page_end();
}

U FAST week_page(U *menu, U msg) {
  U def = V((U)menu + 8 * V((U)menu + 0x100)), me = CLUB, w, g, them;
  if (msg == 8 && me) return 1;
  if (msg == 1 || msg == 3) duels.key = 0;
  if (msg == 7 && me && index_of(me) != NONE) {
    ((Pair)0x14d310)((U)menu, msg);
    if (def == COACH) { U c = V(me + 0x14c); if (c) { coach(menu, me, c); return 1; } }
    else if (def == RESULTS) { results(menu, me); return 1; }
    else if ((them = opponent(me, &w, &g))) {
      scout_for(def == MATCHUP || def == PRIMETIME ? 0 : KIND + 1);
      look_at(them);
      if (def == MATCHUP) both(menu, me, them, w, g);
      else if (def == PRIMETIME) primetime(menu, me, them);
      else unit(menu, me, them);
      return 1;
    } else {                                       // the season is over or its games are not known yet
      W fact[48];
      where(fact);
      Page p = {def == MATCHUP ? u"MATCHUP" : def == PRIMETIME ? u"PLAYMAKERS" : unit_names[KIND & 3], me, fact, 0, PAGE_TICKER, NICK(me)};
      Body b = page(menu, &p);
      prompt(B_A, u"");
      prompt(B_B, u"BACK");
      empty(&b.list, u"NO GAME TO PREPARE FOR");
      page_end();
      return 1;
    }
  }
  return ((Pair)0xf3da0)((U)menu, msg);
}
