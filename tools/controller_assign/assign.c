// Controller Assign: who plays for which team. Three records with one drawing: 0x51BB70 (pause menu, "Choose Side"),
// 0x51BDD8 and 0x51B908 (before a game). The game keeps the buttons, the pads' ways, uniforms, VIPs and every loading of its own;
// only the drawing is ours. In a game nothing is asked for that is not there already: the marks come from the clubs' open files.
#include "../rest_pages/rest.h"
#define IN_GAME V(0xa83a1c)
#define DESCRIPTOR(m) V((U)(m) + 8 * V((U)(m) + 0x100))
#define PAD(i, k) V(0xe5fe88 + 0x1c * (i) + (k))              // 0 = side (1 home, 2 away), 0x18 = Maximum Passing
#define PAD_X(i) (*(const volatile float *)(0xb9c330 + 0x30 * (i)))      // 280 visitors, 320 nobody, 360 home; the game moves it
extern const U rating_calls[3];
extern void strip(U *);
extern void crest(U, float, float, float, float, U);
extern void picture_part(U, float, float, float, float, U, float, float, float, float, float);
typedef float (FAST *Rating)(U);
#define CALL0(a) (((U (*)(void))(a))())
#define PICTURE(name) (((U (FAST *)(Text, U, Text))0x449e0)(u"LOGOS", 0x52545854, name))
#define THERE(name) (((U (FAST *)(Text, U, Text))0x42ff0)(u"LOGOS", 0x52545854, name))
static struct { U team, style; } last[2][2];                  // what was on the screen: side, helmet or uniform

static W *big(W *at, Text s, const W *end) {
  while (s && *s && at < end) { W c = *s++; *at++ = c >= 'a' && c <= 'z' ? c - 32 : c; }
  *at = 0;
  return at;
}
static void corner(float x, float y, U c) {
  float p[4] = {x * 640 / page_w, y * 448 / 960, 30, 1};
  ((void (FAST *)(U))0x2cbe0)(lift(c));
  ((void (FAST *)(float *))0x2ca70)(p);
}
static U part(U c, U n) {                                      // n / 256 of a colour
  U v = 0xff000000;
  for (int i = 0; i < 24; i += 8) v |= ((c >> i & 255) * n >> 8) << i;
  return v;
}
// One colour a club for the whole page: its light at the wall, panel, bars. The scorebar's light red reads as pink on a large
// surface, and a very dark one would not show as a bar. Orange is no light red (the rule of surface(), rest_pages/versus.c): it stays.
static U clean(U c) {
  int r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255, most = r > g ? r : g;
  if (b > most) most = b;
  if (5 * r > 8 * g && 5 * r > 8 * b && r > 0xc0 && g <= b + 24) { r = r * 7 / 8; g = g * 7 / 16; b = b * 7 / 16; }
  else if (most && most < 0xa0) { r = r * 0xa0 / most; g = g * 0xa0 / most; b = b * 0xa0 / most; }
  return 0xff000000 | (U)r << 16 | (U)g << 8 | (U)b;
}
// The pad: half its outline from the middle to the right end, upper and lower edge, in 540ths of half its width.
static void pad_shape(float x, float y, float wide, U body, U signs) {
  static const short line[][3] = {{0, -252, 280}, {118, -259, 285}, {188, -282, 296}, {238, -272, 312}, {278, -255, 345}, {308, -242, 411},
                                  {358, -209, 478}, {403, -172, 508}, {443, -87, 511}, {488, 33, 496}, {523, 163, 438}, {540, 283, 293}};
  // left stick, cross, right stick, the four buttons: place and half size
  static const short round[][3] = {{-306, -47, 84}, {150, 128, 78}, {302, -128, 40}, {384, -45, 40}, {222, -45, 40}, {302, 40, 40}};
  float k = wide / 1080;
  y -= 115 * k;
  for (int s = -1; s < 2; s += 2) {
    U m[40];
    strip(m);
    for (U i = 0; i < sizeof line / sizeof *line; i++) {
      float at = x + s * line[i][0] * k;
      corner(at, y + line[i][1] * k, body);
      corner(at, y + line[i][2] * k, body);
    }
    ((void (*)(void))0x2ca00)();
  }
  for (U i = 0; i < sizeof round / sizeof *round; i++) {
    float cx = x + round[i][0] * k, cy = y + round[i][1] * k, h = round[i][2] * k;
    plate(cx - h, cy - h, cx + h, cy + h, h, signs);
  }
  fill(x - 236 * k, y + 104 * k, x - 84 * k, y + 156 * k, signs, signs);
  fill(x - 186 * k, y + 54 * k, x - 134 * k, y + 206 * k, signs, signs);
}
static W *card_name(W *at, Text kind, U side, U team, U style) {
  at = put(put(put(at, kind), side ? u"h" : u"a"), (Text)V(team + 0x10c));
  *at++ = '_';
  return put_number(at, (int)style);
}
// The picture of this uniform; while it is still on its way, the one before. 0 = there is none.
static U card(U kind, U side, U team, U style, U *none) {
  static const Text word[] = {u"helm_", u"unif_"};
  W name[24];
  card_name(name, word[kind], side, team, style);
  *none = !V(team + 0x10c) || !THERE(name);
  if (*none) return 0;
  U t = PICTURE(name);
  if (t) { last[side][kind].team = team; last[side][kind].style = style; return t; }
  if (last[side][kind].team != team) return 0;
  card_name(name, word[kind], side, team, last[side][kind].style);
  return PICTURE(name);
}
static void ask_next(U side, U team, U style) {               // as the old page did: the uniforms beside this one
  W name[24];
  for (int d = -1; d < 2; d += 2) {
    if ((int)style + d < 0) continue;
    card_name(name, u"helm_", side, team, style + d);
    if (THERE(name)) PICTURE(name);
    card_name(name, u"unif_", side, team, style + d);
    if (THERE(name)) PICTURE(name);
  }
}
static float fit(float x, float y, Text s, float h, float least, float room, U c, U align) {
  while (h > least && text_width(s, h) > room) h -= 1;
  return text(x, y, s, h, room, c, align);
}
// Before an NFL moment (its page 0x529D48 lies below) both teams and their uniforms carry the season of the game. The years in the
// record are the roster template's and often another season's (CHARGERS '80 for January 1982), a slot's name can even be
// "2026 Alternate 2". The season comes from the date: "January 10, 1982" is the season of 1981. 0 = no moment.
#define CHOSEN 0xbf185c                                         // the moment that was chosen: date +0xC, uniforms +0x58 away, +0x5C home
static U season_of(const U *menu) {
  U depth = menu[64], year = 0;
  Text d = (Text)V(CHOSEN + 0xc);
  if (!depth || depth > 31 || menu[2 * (depth - 1)] != 0x529d48 || !d) return 0;
  U early = d[0] == 'F' || (d[0] == 'J' && d[1] == 'a');
  for (; *d; d++) year = *d >= '0' && *d <= '9' ? year * 10 + *d - '0' : 0;
  return year > 1900 && year < 2100 ? year - early : 0;
}
static void of_season(W *name, U season) {                      // CHARGERS '80 -> CHARGERS '81; a name without a year stays
  for (; *name; name++) if (name[0] == '\'' && name[1] >= '0' && name[1] <= '9' && name[2] >= '0' && name[2] <= '9' && !name[3]) {
    name[1] = '0' + season / 10 % 10;
    name[2] = '0' + season % 10;
  }
}
static void club_panel(const U *menu, float x0, float x1, U side, U team, U rated, U colour, U awake) {
  float mid = (x0 + x1) / 2, w = x1 - x0, hero = 524, change = hero + 142;
  W b[64];
  U none = 1, game = IN_GAME;
  glass(x0, 110, x1, 878, 0, 0);
  fill(x0 + 5, 115, x1 - 5, hero, part(colour, 150), part(colour, 44));
  if (!team) return;
  big(b, (Text)V(team + 0x138), b + 60);
  fit(mid, 172, b, 22, 18, w - 60, NOW, MIDDLE);
  big(b, (Text)V(team + 0x104), b + 60);
  U season = game ? 0 : season_of(menu);
  if (season) of_season(b, season);
  fit(mid, 212, b, 44, 28, w - 60, NOW, MIDDLE);
  holder_in(mid, 111, 170, 34, part(colour, 190), side ? u"HOME" : u"AWAY", 20);
  U style = game ? 0 : CALL0(side ? 0xe3010 : 0xe30f0), t = 0;
  if (!game) {
    t = card(0, side, team, style, &none);
    if (t) {
      float h = hero - 244, half = h * 128 / 157;
      picture_part(t, (mid - half) * 640 / page_w, (mid + half) * 640 / page_w, 244 * 448 / 960.f, hero * 448 / 960.f, ~0u, 0, 1, 0, 157 / 256.f, 20);
    }
  }
  if (none) logo(team, mid, 382, 264);
  if (game) {
    int points = (int)(((float (FAST *)(U, U, U))0xcb2d0)(team, 0x5b, 0) + .5f);
    text(x0 + 30, hero + 71, u"SCORE", 22, 0, NORMAL, LEFT);
    number(x1 - 30, hero + 71, points, 76, NOW, RIGHT);
  } else {
    U no_card, u = card(1, side, team, style, &no_card);
    if (u) fill(x0 + 24, hero + 8, x0 + 154, hero + 138, part(colour, 110), part(colour, 44));
    if (u) crest(u, (x0 + 24) * 640 / page_w, (x0 + 154) * 640 / page_w, (hero + 8) * 448 / 960, (hero + 138) * 448 / 960, ~0u);
    float l = no_card ? x0 + 30 : x0 + 176;
    text(l, hero + 32, u"UNIFORM", 18, 0, OVER, LEFT);
    if (season && V(CHOSEN + 0x58 + 4 * side) == style) put(put_number(b, (int)season), u" UNIFORM");
    else big(b, (Text)CALL0(side ? 0xe3700 : 0xe3720), b + 60);
    fit(l, hero + 66, b, 28, 20, x1 - 24 - l, NOW, LEFT);
    // white and black button; they do nothing until somebody plays for this team
    U c = awake ? NOW : 0xff555b64;
    arrow(l + 8, hero + 108, -1, 0, c);
    if (awake) { button(B_PREV_SUB, l + 26, hero + 108, 34); button(B_NEXT_SUB, l + 64, hero + 108, 34); }
    arrow(l + (awake ? 116 : 40), hero + 108, 1, 0, c);
    if (t && u) ask_next(side, team, style);
  }
  static const Text words[] = {u"OFFENSE", u"DEFENSE", u"OVERALL"};
  U kind = V(rated + 0x128);
  for (U i = 0; i < 3; i++) {
    float y = change + 38 + 66 * (float)i, l = x0 + 192, r = x1 - 122;
    rule(x0 + 24, x1 - 24, y - 33);
    text(x0 + 30, y, words[i], 22, 0, NORMAL, LEFT);
    if (kind == 2 || kind == 4) { text(x1 - 30, y, u"NOT RATED", 20, 0, OVER, RIGHT); continue; }      // the old page wrote ??
    int v = (int)(((Rating)rating_calls[i])(rated) * 100);
    v = v > 100 ? 100 : v < 0 ? 0 : v;
    fill(l, y - 7, r, y + 7, 0xff24272c, 0xff24272c);
    fill(l, y - 7, l + (r - l) * v / 100, y + 7, colour, colour);
    number(x1 - 30, y, v, 38, NOW, RIGHT);
  }
}
static void pad_row(float x0, float x1, float y0, float y1, U i, U number_of, const U *light) {
  U here = number_of < 8, at = here ? PAD(i, 0) : 0, vips = CALL0(0x13f980);
  float mid = (x0 + x1) / 2, y = (y0 + y1) / 2, wide = y1 - y0 > 150 ? 140 : 96, reach = (x1 - x0) / 2 - wide / 2 - 26;
  glass(x0, y0, x1, y1, at == 2 ? light[0] : 0, at == 1 ? light[1] : 0);
  float x = here ? mid + (PAD_X(i) - 320) / 40 * reach : mid;
  W b[64];
  Text name;
  put_number(put(b, u"PLAYER "), (int)number_of % 8 + 1);
  pad_shape(x, y - 18, wide, !here ? 0xff2d3035 : at ? 0xfffcfcfc : 0xffaab0b8, !here ? 0xff17181b : 0xff2a2c30);
  U most = here && PAD(i, 0x18) == 1;
  if (most && !at) put(b + 8, u", MAX PASSING");
  text(x, y + wide * .42f, here ? b : u"NOT CONNECTED", here ? 22 : 18, 0, !here ? DONE : at ? NOW : NORMAL, MIDDLE);
  if (!here) return;
  if (!at) {
    if (V(0xb9c4a4) == 1) arrow(x - wide / 2 - 34, y - 18, -1, 0, NOW);
    if (V(0xb9c4a0) == 1) arrow(x + wide / 2 + 34, y - 18, 1, 0, NOW);
    return;
  }
  // beside the pad: his VIP with the two ways of the right stick, Maximum Passing
  __asm__ volatile("call *%1" : "=a"(name) : "r"(0xed380), "a"(i) : "ecx", "edx", "memory", "cc");
  U home = at == 1, align = home ? RIGHT : LEFT;
  float l = home ? x1 - wide - 60 : x0 + wide + 60, room = x1 - x0 - wide - 90, d = home ? -1 : 1, high = y - (name && most ? 26 : 0);
  if (name) {
    U nobody = name[0] == '<';
    big(b, nobody ? u"NO VIP" : name, b + 60);
    if (vips) {
      arrow(l + d * 8, high - 11, 0, -1, NOW);
      arrow(l + d * 8, high + 11, 0, 1, NOW);
    }
    fit(l + (vips ? d * 32 : 0), high, b, 28, 20, room - 32, nobody ? NORMAL : NOW, align);
  }
  if (most) text(l, high + (name ? 50 : 0), u"MAX PASSING", 20, room, NORMAL, align);
}
static void controller_assign(U *menu) {
  U game = IN_GAME;
  U rated[2] = {CALL0(game ? 0x61c60 : 0x77b40), CALL0(game ? 0x61c50 : 0x77b00)};
  U team[2] = {game ? V(0xe5fe6c) : rated[0], game ? V(0xe5fe68) : rated[1]}, awake[2] = {0, 0}, on[8], n = 0;
  Sides c;
  versus_colours(team, &c);
  for (U s = 0; s < 2; s++) {
    if (!team[s]) c.wing[s] = 0xff5a6b80;
    c.wing[s] = clean(c.wing[s]);
  }
  int far = 0;                                               // two teals: the visitor's side in silver
  for (int i = 0; i < 24; i += 8) { int k = (int)(c.wing[0] >> i & 255) - (int)(c.wing[1] >> i & 255); far += k < 0 ? -k : k; }
  if (far < 96 && team[0] && team[1]) c.wing[0] = 0xffa4acb5;
  two_clubs[0] = c.wing[0];
  two_clubs[1] = c.wing[1];
  for (U i = 0; i < 8; i++) {
    if (!((U (FAST *)(U, U))0x709b0)(i, 0)) continue;
    on[n++] = i;
    if (PAD(i, 0) == 1) awake[1] = 1;
    if (PAD(i, 0) == 2) awake[0] = 1;
  }
  Page p = {u"CONTROLLER ASSIGN", 0, 0, 0, PAGE_OWN_LIST, 0, 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, w = 520;
  club_panel(menu, x0, x0 + w, 0, team[0], rated[0], c.wing[0], awake[0]);
  club_panel(menu, x1 - w, x1, 1, team[1], rated[1], c.wing[1], awake[1]);
  // the pads in their own order: number 1 is the first socket
  U rows = 4, k = 0;
  for (U i = 0; i < n; i++) if (on[i] >= rows) rows = on[i] + 1;
  float l = x0 + w + 12, r = x1 - w - 12, step = (768 + 12) / (float)rows;
  for (U i = 0; i < rows; i++) {
    U here = k < n && on[k] == i;
    if (here) k++;
    pad_row(l, r, 110 + step * (float)i, 110 + step * (float)i + step - 12, i, here ? i : 8 + i, c.wing);
  }
  prompt(B_A, game ? u"DONE" : u"CONTINUE");
  prompt(B_LEFT_STICK, u"SIDE");
  prompt(B_LEFT_CLICK, u"MAX PASSING");
  if (!game && (awake[0] | awake[1])) prompt(B_WHITE_BLACK, u"UNIFORM");
  // before a game the VIP of whoever has a side; in a game only the one he came with, off and on again
  U vips = 0;
  for (U i = 0; i < n; i++) if (PAD(on[i], 0) && (!game || (PAD(on[i], 4) == PAD(on[i], 0) && PAD(on[i], 0x14)))) vips = 1;
  vips = vips && CALL0(0x13f980);
  prompt(B_RIGHT_STICK, vips ? u"VIP" : u"");
  prompt(B_RIGHT_CLICK, !game && V(0xb9c4ac) && CALL0(0x13f980) ? u"VIP RECORDS" : u"");
  if (DESCRIPTOR(menu) == 0x51b908) prompt(B_Y, u"OPTIONS");
  prompt(B_B, u"BACK");
  page_end();
  two_clubs[0] = two_clubs[1] = 0;
}
// Stands in the three records for 0xF3DA0, the handler of pages without rows.
U FAST assign_page(U *menu, U message) {
  if (message == 7 || message == 9) return 1;            // the old scene, the old title bar and foot
  if (message == 8) { controller_assign(menu); return 1; }
  return ((U (FAST *)(U *, U))0xf3da0)(menu, message);
}
// In the records' own actions for the messages 7 (the page below) and 8 (the old drawing).
U FAST nothing(U a, U b) { (void)a; (void)b; return 1; }
