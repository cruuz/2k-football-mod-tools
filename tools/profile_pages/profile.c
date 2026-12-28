// VIP Profile (11 pages) and Coach Profile (4) in the look of the full screen menus. The game opens the pages, works out
// their numbers (0x34E7B0) and turns them with its own list; we only draw. What each number means: notes/profile_pages.md.
#include "shapes.h"
typedef U (FAST *One)(U);
#define B(a) (*(volatile unsigned char *)(a))
#define SB(a) (*(volatile signed char *)(a))
#define H(a) (*(volatile unsigned short *)(a))
#define F(a) (*(volatile float *)(a))
#define SLOT V(0xcb9208)                         // whose profile: 0 to 3 a VIP, -1 the guest or a coach of the NFL
#define COACH V(0xcb920c)
#define RATE(i) F(0xcb9210 + 4 * (i))            // what 0x34E7B0 worked out when the page opened
#define PAGES 11
#define NOTHING u"-"
#define LIGHT 0xffd9dee4
#define FIELD 0xff17351f

static const float X0 = 72, X1 = 1194, S0 = 1210, S1 = 1634, TOP = 110, LOW = 836;
static U history(void) { return SLOT == ~0u ? ((One)0xf7270)(0) : ((One)0x142370)(SLOT); }
static U record(void) { return SLOT == ~0u ? 0 : ((One)0x191d00)(SLOT); }
static int stat(U r, U at) { return r ? (int)V(r + at) : 0; }
static int games(U r) { return stat(r, 0x1228) + stat(r, 0x122c) + stat(r, 0x1230); }

// ---- words and numbers -------------------------------------------------------------------------------------------------
static W *percent(W *to, float v) { return put(put_number(to, (int)(v * 100)), u"%"); }      // cut off, as the game does
static W *won(W *to, int w, int n) {               // our own number, so rounded; 100 only for a VIP who won every game
  int v = (200 * w + n) / (2 * n);
  return put(put_number(to, v > 99 && w < n ? 99 : v), u"%  WON");
}
static W *tenths(W *to, float v) {                             // by the game's own printer, which rounds in a way of its own
  ((void (FAST *)(W *, Text, const float *))0x4a400)(to, u"%.1f", &v);
  while (*to) to++;
  return to;
}
static W *of(W *to, int part, int whole) { return put_number(put(put_number(to, part), u" OF "), whole); }
static W *thousands(W *to, int n) {
  if (n < 1000) return put_number(to, n);
  to = put(thousands(to, n / 1000), u",");
  *to++ = '0' + n / 100 % 10; *to++ = '0' + n / 10 % 10; *to++ = '0' + n % 10; *to = 0;
  return to;
}

static float part_of(int a, int b) { return b > 0 ? (float)a / b : 0; }

// ---- the frame of every page -------------------------------------------------------------------------------------------
static const Text vip_names[] = {u"PLAY CALLING", u"BALL CARRIER MOVES", u"D-LINE AND TACKLING", u"PASS RUSH AND BLITZ", u"DEFENSIVE SHIFTS",
  u"YARDS PER GAME", u"OFFENSIVE RECAP", u"RUSHING", u"PASSING CHART", u"NFL COMPARISON", u"RED ZONE"};
static const Text coach_names[] = {u"OVERALL RATING", u"RATING BY POSITION", u"INTANGIBLES", u"BACKFIELD SETS"};

static void side(const Text *names, U n, U now) {
  glass(S0, 344, S1, LOW, 0, 0);
  section(S0 + 28, S1 - 28, 370, u"PAGES OF THIS PROFILE");
  float step = n > 5 ? 40 : 52, y = 392;
  for (U i = 0; i < n; i++, y += step) {
    Row r = row(S0, S1, y, y + step, ROW_COMING, i == now);
    text(S0 + 46, y + step / 2, names[i], 21, S1 - S0 - 80, r.text, LEFT);
  }
}
static void tally(W *s, int w, int l, int t) {
  s = put_number(put(put_number(s, w), u"-"), l);
  if (t) put_number(put(s, u"-"), t);
}
static void card(U light, Text name, Text what, int w, int l, int t) {
  float mid = (S0 + S1) / 2;
  W s[48];
  glass(S0, TOP, S1, 334, light, 0);
  holder_in(mid, 111, 170, 42, ESPN_RED, what, 20);
  text(mid, 204, name, 44, S1 - S0 - 60, NOW, MIDDLE);
  int n = w + l + t;
  if (!n) { text(mid, 274, u"NO GAMES PLAYED YET", 20, 0, NORMAL, MIDDLE); return; }
  tally(s, w, l, t);
  capsule(mid, 262, 170, 44, s, 24);
  W *e = put(put_number(s, n), n == 1 ? u" GAME, " : u" GAMES, ");
  won(e, w, n);
  text(mid, 309, s, 18, 0, NORMAL, MIDDLE);
}
static void box(float y0, float y1, U light) { glass(X0, y0, X1, y1, light, 0); }

// ---- parts of the pages ------------------------------------------------------------------------------------------------
// One big number with its name: the thing to look at first.
static void big(float y0, float y1, Text number_, Text name, Text why, float right) {
  float m = (y0 + y1) / 2;
  box(y0, y1, ESPN_RED);
  float w = text(X0 + 40, m, number_, 92, 420, NOW, LEFT);
  slant(X0 + 62 + w, X0 + 70 + w, m - 46, m + 46, ESPN_RED);
  text(X0 + 128 + w, m - 24, name, 42, right - X0 - 128 - w, NOW, LEFT);
  text(X0 + 128 + w, m + 32, why, 21, right - X0 - 128 - w, NORMAL, LEFT);
}
static void share_row(float y, Text name, Text why, float part, Text value, U most) {
  text(X0 + 28, why ? y - 13 : y, name, 25, 500, most ? NOW : NORMAL, LEFT);
  if (why) text(X0 + 28, y + 17, why, 18, 520, NORMAL, LEFT);
  meter(640, 1040, y, 18, part, most ? ESPN_RED : 0xff8d949d);
  text(X1 - 28, y, value, 32, 130, most ? NOW : NORMAL, RIGHT);
}
// Five directions as on the old page: 0 on top, then clockwise. The longest spoke is the largest count.
static const At spoke[] = {{0, -1}, {.951f, -.309f}, {.588f, .809f}, {-.588f, .809f}, {-.951f, -.309f}};
static void radar(float x, float y, float size, float half, const float *count, const Text *names) {
  float most = 0, all = 0;
  At p[5], c = {x, y};
  for (int i = 0; i < 5; i++) { all += count[i]; if (count[i] > most) most = count[i]; }
  for (int ring = 4; ring; ring--) for (int i = 0; i < 5; i++) {
    float q = size * ring / 4;
    At a = {x + spoke[i].x * q, y + spoke[i].y * q}, b = {x + spoke[(i + 1) % 5].x * q, y + spoke[(i + 1) % 5].y * q};
    if (ring == 4) four(c, a, b, b, 0x38000000, 0x38000000, 0x38000000, 0x38000000);
    line(a, b, ring == 4 ? 2.5f : 1.5f, ring == 4 ? 0x90c8ccd2 : 0x30c8ccd2);
    if (ring == 4) line(c, a, 1.5f, 0x30c8ccd2);
  }
  for (int i = 0; i < 5; i++) {
    float q = most > 0 ? size * count[i] / most : 0;       // nothing = the middle (the old page began at a fifth)
    p[i] = (At){x + spoke[i].x * q, y + spoke[i].y * q};
  }
  for (int i = 0; i < 5; i++) four(c, p[i], p[(i + 1) % 5], p[(i + 1) % 5], 0xb0c81010, 0xb0c81010, 0xb0c81010, 0xb0c81010);
  for (int i = 0; i < 5; i++) if (count[i] > 0) line(c, p[i], 9, 0xffe01818);         // the spoke itself, so one lonely habit is seen too
  for (int i = 0; i < 5; i++) if (count[i] > 0 || count[(i + 1) % 5] > 0) line(p[i], p[(i + 1) % 5], 4, 0xffff5a4e);
  for (int i = 0; i < 5; i++) {
    W s[12];
    U out = i == 1 || i == 4, k = !i ? MIDDLE : i < 3 ? LEFT : RIGHT, top = most > 0 && count[i] == most;     // out: beside, their words stand above the corner
    float in = out ? -10 : 14, lx = x + spoke[i].x * size + (!i ? 0 : i < 3 ? in : -in), ly = y + spoke[i].y * size - (out ? 64 : i ? -26 : 60);
    if (all > 0) percent(s, count[i] / all); else put(s, NOTHING);
    text(lx, ly, names[i], 21, i ? half - 20 - (i < 3 ? lx - x : x - lx) : 0, top ? NOW : NORMAL, k);
    text(lx, ly + 28, s, 26, 0, top ? NOW : NORMAL, k);
  }
}
// Two things that make up a whole.
static void split(float x0, float x1, float y, Text a, Text b, float left, Text ca, Text cb, U none) {
  W s[12];
  U first = left >= .5f;
  text(x0, y - 42, a, 22, 0, first && !none ? NOW : NORMAL, LEFT);
  text(x1, y - 42, b, 22, 0, !first && !none ? NOW : NORMAL, RIGHT);
  if (none) { meter(x0, x1, y, 28, 0, 0); text((x0 + x1) / 2, y, u"NONE YET", 18, 0, OVER, MIDDLE); return; }
  float m = x0 + (x1 - x0) * left;
  fill(x0, y - 14, m, y + 14, first ? ESPN_RED : 0xff5d646d, first ? 0xffa80000 : 0xff4b5159);
  fill(m, y - 14, x1, y + 14, first ? 0xff5d646d : ESPN_RED, first ? 0xff4b5159 : 0xffa80000);
  slant(m - 5, m + 1, y - 18, y + 18, 0xff101113);
  percent(s, left);
  float w = text(x0, y + 52, s, 42, 0, first ? NOW : NORMAL, LEFT);
  if (ca) text(x0 + w + 16, y + 58, ca, 20, (x1 - x0) / 2 - w - 26, NORMAL, LEFT);
  put(put_number(s, 100 - (int)(left * 100)), u"%");
  w = text(x1, y + 52, s, 42, 0, !first ? NOW : NORMAL, RIGHT);
  if (cb) text(x1 - w - 16, y + 58, cb, 20, (x1 - x0) / 2 - w - 26, NORMAL, RIGHT);
}
static void turf(float x0, float y0, float x1, float y1) {
  fill(x0, y0, x1, y1, FIELD, 0xff10261a);
  for (int i = 1; i < 8; i++) {
    float y = y0 + (y1 - y0) * i / 8;
    fill(x0, y, x1, y + 2, 0x24ffffff, 0x24ffffff);
    for (int k = 1; k < 3; k++) { float x = x0 + (x1 - x0) * k / 3; fill(x - 9, y - 4, x + 9, y - 1, 0x40ffffff, 0x40ffffff); }
  }
}

// ---- VIP Profile -------------------------------------------------------------------------------------------------------
// The lit strip over a field: a share or a number, what it is, and two more facts at the right.
static void strip_box(float v, U plain, Text name, Text why, Text a, Text a_name, Text b, Text b_name) {
  W s[16];
  if (plain) tenths(s, v); else percent(s, v);
  box(TOP, 226, ESPN_RED);
  float w = text(X0 + 40, 168, s, 64, 0, NOW, LEFT);
  slant(X0 + 58 + w, X0 + 65 + w, 138, 198, ESPN_RED);
  text(X0 + 108 + w, 152, name, 28, 320, NOW, LEFT);
  text(X0 + 108 + w, 191, why, 20, 320, NORMAL, LEFT);
  text(910, 156, a, 34, 0, NORMAL, RIGHT); text(910, 193, a_name, 18, 0, NORMAL, RIGHT);
  text(X1 - 40, 156, b, 34, 0, NORMAL, RIGHT); text(X1 - 40, 193, b_name, 18, 0, NORMAL, RIGHT);
}
static const float CUT = 700;                    // two boxes side by side, the left one a little wider
static void share_box(float x0, float x1, float y0, float y1, Text head, float v, U none, Text why, Text count) {
  W s[16];
  float m = (y0 + y1) / 2 + 14;
  glass(x0, y0, x1, y1, 0, 0);
  section(x0 + 28, x1 - 28, y0 + 32, head);
  if (none) { text((x0 + x1) / 2, m, u"NONE YET", 22, 0, OVER, MIDDLE); return; }
  percent(s, v);
  float w = text(x0 + 28, m - 22, s, 60, 0, NOW, LEFT);
  text(x0 + 52 + w, m - 34, why, 20, x1 - x0 - 80 - w, NORMAL, LEFT);
  if (count) text(x0 + 52 + w, m - 4, count, 20, x1 - x0 - 80 - w, NORMAL, LEFT);
  meter(x0 + 28, x1 - 28, m + 50, 18, v, ESPN_RED);
}
static void split_box(float x0, float x1, float y0, float y1, Text head, Text a, Text b, float left, Text ca, Text cb, U none) {
  glass(x0, y0, x1, y1, 0, 0);
  section(x0 + 28, x1 - 28, y0 + 32, head);
  split(x0 + 28, x1 - 28, (y0 + y1) / 2 + 18, a, b, left, ca, cb, none);
}
static void radar_box(float x0, float x1, float size, Text head, const float *v, const Text *names, Text none) {
  float all = 0;
  glass(x0, TOP, x1, LOW, 0, 0);
  section(x0 + 28, x1 - 28, 142, head);
  for (int i = 0; i < 5; i++) all += v[i];
  radar((x0 + x1) / 2, 484, size, (x1 - x0) / 2, v, names);
  text((x0 + x1) / 2, LOW - 34, all > 0 ? u"SHARE OF ALL, LONGEST SPOKE = MOST" : none, 18, x1 - x0 - 56, NORMAL, MIDDLE);
}

static const Text no_plays = u"NO PLAYS CALLED YET", no_games = u"NO GAMES PLAYED YET";
static void nothing_yet(Text why, Text what) {                 // the page keeps its shape: a dash where the number will stand
  float mid = (X0 + X1) / 2;
  big(TOP, 306, NOTHING, what, why, X1 - 40);
  box(318, LOW, 0);
  section(X0 + 28, X1 - 28, 346, u"NOTHING TO SHOW YET");
  text(mid, 560, u"PLAY A GAME WITH THIS VIP LOADED", 30, 0, NORMAL, MIDDLE);
  text(mid, 608, u"THIS PAGE FILLS UP WITH EVERY GAME", 22, 0, NORMAL, MIDDLE);
}
static void calling(U h) {
  static const Text name[] = {u"COACH'S PICK", u"HURRY TO LINE", u"AUDIBLE", u"PLAY FLIP", u"MOTION", u"HOT ROUTES"};
  static const Text why[] = {u"TAKES THE PLAY THE COACH SUGGESTS", u"SENDS THE TEAM STRAIGHT TO THE LINE", u"CHANGES THE PLAY AT THE LINE",
                             u"RUNS THE PLAY TO THE OTHER SIDE", u"SENDS A PLAYER IN MOTION", u"GIVES A RECEIVER A NEW ROUTE"};
  U most = 0;
  W s[12];
  if (!h || !(H(h + 0xdfa) + H(h + 0xdf6))) { nothing_yet(no_plays, u"PLAY CALLING"); return; }
  for (U i = 1; i < 6; i++) if (RATE(19 + i) > RATE(19 + most)) most = i;
  percent(s, RATE(19 + most));
  big(TOP, 306, s, name[most], u"STRONGEST HABIT", X1 - 40);
  box(318, LOW, 0);
  section(X0 + 28, X1 - 28, 346, u"HOW OFTEN, OF ALL PLAYS CALLED");
  for (U i = 0; i < 6; i++) {
    float y = 406 + 76 * i;
    percent(s, RATE(19 + i));
    if (i) rule(X0 + 28, X1 - 28, y - 38);
    share_row(y, name[i], why[i], RATE(19 + i), s, i == most);
  }
}
static void passing(U r) {
  static const Text depth[] = {u"LONG", u"MEDIUM", u"SHORT"}, way[] = {u"LEFT", u"MIDDLE", u"RIGHT"};
  static const unsigned short tried[] = {0x1008, 0xffc, 0xff0}, caught[] = {0x1038, 0x102c, 0x1020};
  int all = stat(r, 0xf3c), best = -1;
  W s[40];
  if (!all) { nothing_yet(u"NO PASSES THROWN YET", u"COMPLETED"); return; }
  put(of(put(s, u""), stat(r, 0xf40), all), u" PASSES");
  W y[16], d[16];
  thousands(y, stat(r, 0xf1c)); thousands(d, stat(r, 0xf4c));
  strip_box(F(r + 0xf44), 0, u"COMPLETED", s, y, u"YARDS", d, u"TOUCHDOWNS");
  float l = X0 + 156, t = 274, wide = (X1 - 14 - l) / 3, high = (786 - t) / 3, top = -1;
  box(238, LOW, 0);
  turf(l, t, X1 - 14, 786);
  for (int i = 0; i < 9; i++) {
    int n = stat(r, tried[i / 3] + 4 * (i % 3));
    float q = part_of(stat(r, caught[i / 3] + 4 * (i % 3)), n);
    if (n && q > top) { top = q; best = i; }
  }
  for (int i = 0; i < 3; i++) {
    text(l + wide * (i + .5f), 256, way[i], 20, 0, NORMAL, MIDDLE);
    text(X0 + 28, t + high * (i + .5f), depth[i], 20, 0, NORMAL, LEFT);
    if (i) { fill(l, t + high * i - 1, X1 - 14, t + high * i + 2, 0x80ffffff, 0x80ffffff); fill(l + wide * i - 1, t, l + wide * i + 1, 786, 0x30ffffff, 0x30ffffff); }
  }
  for (int i = 0; i < 9; i++) {
    int n = stat(r, tried[i / 3] + 4 * (i % 3)), c = stat(r, caught[i / 3] + 4 * (i % 3));
    float x = l + wide * (i % 3 + .5f), y = t + high * (i / 3 + .5f);
    U on = i == best;
    if (on) { glass(x - wide / 2 + 12, y - high / 2 + 12, x + wide / 2 - 12, y + high / 2 - 12, 0, 0); tick(x - wide / 2 + 26, y - 40, y + 40); }
    if (!n) { text(x, y, u"NONE", 20, 0, OVER, MIDDLE); continue; }
    percent(s, part_of(c, n));
    text(x, y - 16, s, 44, 0, on ? NOW : NORMAL, MIDDLE);
    of(s, c, n);
    text(x, y + 32, s, 21, 0, NORMAL, MIDDLE);
  }
  fill(l, 786, X1 - 14, 790, 0xff2f6fd0, 0xff2f6fd0);
  text(l, 812, u"LINE OF SCRIMMAGE", 18, 0, NORMAL, LEFT);
  text(X1 - 20, 812, u"RED MARK: BEST SHARE OF CATCHES", 18, 0, NORMAL, RIGHT);
}
// A hot route as the old page draws it, from its own arrows: points in its units, y up; the last one carries the arrow.
typedef struct { signed char hot, n, p[8]; Text name, how; } Way;
static const Way ways[] = {
  {1, 2, {0, -40, 0, 34}, u"STRAIGHT", u"UP THE FIELD"}, {8, 3, {-7, -41, -7, 8, 24, 36}, u"DEEP RIGHT", u"UP, THEN ACROSS"},
  {7, 3, {-7, -41, -7, 8, 30, 8}, u"CUT RIGHT", u"UP, THEN A SHARP TURN"}, {6, 3, {-38, -34, -18, -6, 37, -6}, u"SHORT RIGHT", u"QUICKLY ACROSS"},
  {10, 2, {0, 20, 0, -32}, u"BLOCK", u"STAYS WITH THE LINE"}, {2, 3, {7, -41, 7, 8, -24, 36}, u"DEEP LEFT", u"UP, THEN ACROSS"},
  {3, 3, {7, -41, 7, 8, -30, 8}, u"CUT LEFT", u"UP, THEN A SHARP TURN"}, {4, 3, {38, -34, 18, -6, -37, -6}, u"SHORT LEFT", u"QUICKLY ACROSS"},
  {5, 4, {15, -41, 15, 18, 6, 6, -8, -11}, u"COMEBACK", u"UP, THEN BACK TO THE BALL"}};
static void favourite(float x0, float x1, float y0, float y1, U h) {
  int hot = (int)RATE(5);
  const Way *w = 0;
  float x = x0 + 122, y = (y0 + y1) / 2 + 18, k = 2.5f;
  glass(x0, y0, x1, y1, 0, 0);
  section(x0 + 28, x1 - 28, y0 + 32, u"FAVORITE HOT ROUTE");
  int n = hot < 0 ? 0 : H(h + 0xe3a + 2 * hot);
  if (!n) { text((x0 + x1) / 2, y, u"NO HOT ROUTES CALLED YET", 22, x1 - x0 - 56, OVER, MIDDLE); return; }
  for (int i = 0; i < 9; i++) if (ways[i].hot == hot) w = &ways[i];
  fill(x0 + 24, y - 118, x0 + 220, y + 118, FIELD, 0xff10261a);
  for (int i = 1; i < 4; i++) fill(x0 + 24, y - 118 + 59 * i, x0 + 220, y - 116 + 59 * i, 0x24ffffff, 0x24ffffff);
  At a = {0, 0}, b = {0, 0};
  if (w) for (int i = 0; i < w->n; i++) {
    b = (At){x + w->p[2 * i] * k, y - w->p[2 * i + 1] * k};
    if (i) line(a, b, 11, 0xffffd21e);
    if (i + 1 < w->n) a = b;
  }
  if (w && hot == 10) line((At){b.x - 66, b.y}, (At){b.x + 66, b.y}, 11, 0xffffd21e);
  else if (w) {                                  // the head: a chevron as on the field
    float dx = b.x - a.x, dy = b.y - a.y, q = 26 / root(dx * dx + dy * dy);
    dx *= q; dy *= q;
    At tip = {b.x + dx * .8f, b.y + dy * .8f}, l = {b.x - dx * .5f - dy, b.y - dy * .5f + dx}, r = {b.x - dx * .5f + dy, b.y - dy * .5f - dx};
    four(tip, l, r, r, 0xffffd21e, 0xffffd21e, 0xffffd21e, 0xffffd21e);
  }
  W s[24];
  text(x0 + 246, y - 46, w ? w->name : u"ANOTHER ROUTE", 32, x1 - x0 - 274, NOW, LEFT);
  if (w) text(x0 + 246, y - 4, w->how, 20, x1 - x0 - 274, NORMAL, LEFT);
  put(put_number(s, n), n == 1 ? u" TIME" : u" TIMES");
  text(x0 + 246, y + 48, s, 24, 0, NORMAL, LEFT);
}
static void moves(U h) {
  static const Text name[] = {u"STIFF ARM", u"SHOULDER", u"SPIN", u"SHIMMY", u"JUKE"};
  float v[5];
  // Without a single move the game leaves the shares of the VIP it looked at before: count them ourselves first.
  U any = 0;
  for (U m = h + 0x10c2; h && !any && m < h + 0x20c2; m += 32)            // 20 bytes a row, without the third and the eighth
    any = (V(m) & 0xff00ffff) | (V(m + 4) & 0xffffff) | V(m + 8) | V(m + 12) | V(m + 16);
  for (int i = 0; i < 5; i++) v[i] = any ? RATE(i) : 0;
  radar_box(X0, CUT - 7, 184, u"MOVES WITH THE BALL", v, name, u"NO MOVES MADE YET");
  if (h) favourite(CUT + 7, X1, TOP, 466, h); else { glass(CUT + 7, TOP, X1, 466, 0, 0); }
  int plays = h ? H(h + 0xdf6) : 0, held = h ? H(h + 0xe22) : 0;
  // The game counts every play without a charge as a tap: 100% before the first move. Only a move makes it true.
  split_box(CUT + 7, X1, 480, LOW, u"TAP OR CHARGE", u"TAP", u"CHARGE", 1 - part_of(held, plays), 0, 0, !plays || !(any | held));
  text((CUT + 7 + X1) / 2, LOW - 34, u"CHARGE = BUTTON HELD FOR A BIGGER MOVE", 18, X1 - CUT - 63, NORMAL, MIDDLE);
}
static void counts(float *v, U h, const unsigned short *from) { for (int i = 0; i < 5; i++) v[i] = h ? H(h + from[i]) : 0; }
static const Text line_names[] = {u"EVEN", u"RIGHT", u"PINCH", u"SPREAD", u"LEFT"}, back_names[] = {u"EVEN", u"INSIDE", u"OFF", u"PRESS", u"OUTSIDE"};
static const unsigned short line_at[] = {0xe6a, 0xe6c, 0xe72, 0xe70, 0xe6e}, lb_at[] = {0xe74, 0xe76, 0xe7c, 0xe7a, 0xe78}, db_at[] = {0xe7e, 0xe84, 0xe80, 0xe88, 0xe8c};
static const Text no_shifts = u"NO SHIFTS CALLED YET";
static void front(U h) {
  W a[24], b[24];
  float v[5];
  counts(v, h, line_at);
  radar_box(X0, CUT - 7, 184, u"D-LINE SHIFTS", v, line_names, no_shifts);
  int dive = h ? H(h + 0xe1c) : 0, wrap = h ? H(h + 0xe1a) : 0, plays = h ? H(h + 0xdfa) : 0;
  put_number(a, dive); put_number(b, wrap);
  split_box(CUT + 7, X1, TOP, 466, u"TACKLING", u"DIVE", u"WRAP UP", part_of(dive, dive + wrap), a, b, !(dive + wrap));
  U held = h ? H(h + 0xe20) : 0, any = held | dive | wrap;                // as with the ball: tackles, and the 16 pass rush moves
  for (U m = 0xe0a; h && m < 0xe1a; m++) any |= B(h + m);
  split_box(CUT + 7, X1, 480, LOW, u"TAP OR CHARGE", u"TAP", u"CHARGE", 1 - part_of(held, plays), 0, 0, !plays || !any);
  text((CUT + 7 + X1) / 2, LOW - 34, u"CHARGE = BUTTON HELD FOR A BIGGER MOVE", 18, X1 - CUT - 63, NORMAL, MIDDLE);
}
static float bytes(U h, U a, U n) { float v = 0; while (h && n--) v += B(h + a++); return v; }
static void rush(U h) {
  static const Text name[] = {u"CLUB", u"SWIM", u"RIP", u"SPIN", u"RUSH"};
  float v[] = {bytes(h, 0xe10, 2) + bytes(h, 0xe17, 1), bytes(h, 0xe0e, 2) + bytes(h, 0xe16, 1), bytes(h, 0xe14, 2) + bytes(h, 0xe19, 1),
               bytes(h, 0xe12, 2) + bytes(h, 0xe18, 1), bytes(h, 0xe0a, 4)};
  W a[24], b[24];
  radar_box(X0, CUT - 7, 184, u"PASS RUSH MOVES", v, name, u"NO MOVES MADE YET");
  int block = h ? H(h + 0xe26) : 0, pick = h ? H(h + 0xe28) : 0;
  put_number(a, pick); put_number(b, block);
  split_box(CUT + 7, X1, TOP, 466, u"AGAINST THE PASS", u"INTERCEPT", u"SWAT", part_of(pick, pick + block), a, b, !(pick + block));
  share_box(CUT + 7, X1, 480, LOW, u"HOT BLITZ", (16384 - RATE(13)) / 32768, !h || !(H(h + 0xdfa)), u"OF THE DEFENSES CALLED", u"HAVE A HOT BLITZ");
}
static void shifts(U h) {
  float v[5], m = (X0 + X1) / 2;
  counts(v, h, lb_at);
  radar_box(X0, m - 7, 148, u"LINEBACKERS", v, line_names, no_shifts);
  counts(v, h, db_at);
  radar_box(m + 7, X1, 148, u"SECONDARY", v, back_names, no_shifts);
}
static void group(float y, float high, Text name, Text a, Text b, float x, float z, U shield_) {      // two bars on one scale, the better one bright
  float most = x > z ? x : z, m = y + high / 2;
  W s[16];
  section(X0 + 28, 330, m, name);
  for (int i = 0; i < 2; i++) {
    float v = i ? z : x, at = m + (i ? 27 : -27);
    U on = !i;
    text(346, at, i ? b : a, 21, 200, on ? NOW : OVER, LEFT);
    meter(560, 1010, at, 24, most > 0 ? v / most : 0, on ? ESPN_RED : 0xff5d646d);
    tenths(s, v);
    text(X1 - 28, at, s, 32, 150, on ? NOW : NORMAL, RIGHT);
  }
  (void)shield_;
}
static void gap(float v, Text why, float right) {
  W s[16];
  put(s, v > 0 ? u"+" : u"");
  tenths(s + (v > 0), v);
  big(TOP, 306, s, u"YARDS A GAME", why, right);
}
static void yards(U r) {
  int n = games(r);
  if (!n) { nothing_yet(no_games, u"YARDS A GAME"); return; }
  float g = 1.f / n, f[] = {stat(r, 0xf18) * g, stat(r, 0xf1c) * g, stat(r, 0xf10) * g}, a[] = {stat(r, 0xf28) * g, stat(r, 0xf2c) * g, stat(r, 0xf20) * g};
  static const Text name[] = {u"RUSHING YARDS", u"PASSING YARDS", u"POINTS"};
  float more = f[0] + f[1] - a[0] - a[1];
  W s[16];
  tenths(s, more < 0 ? -more : more);                        // the words say which way it goes, so no sign
  big(TOP, 306, s, u"YARDS A GAME", more < 0 ? u"FEWER THAN ALLOWED, RUN AND PASS" : u"MORE THAN ALLOWED, RUN AND PASS", X1 - 40);
  box(318, LOW, 0);
  for (int i = 0; i < 3; i++) { if (i) rule(X0 + 28, X1 - 28, 322 + 170 * i); group(322 + 170 * i, 170, name[i], i == 2 ? u"SCORED" : u"GAINED", u"ALLOWED", f[i], a[i], 0); }
}
// The league's own numbers a game, regular season 2025, 272 games (nflverse play by play): rushing, passing less sacks, points.
static const float league[] = {116.9f, 209.7f, 23.0f};
static void comparison(U r, Text who) {
  int n = games(r);
  if (!n) { nothing_yet(no_games, u"YARDS A GAME"); return; }
  float g = 1.f / n, f[] = {stat(r, 0xf18) * g, stat(r, 0xf1c) * g, stat(r, 0xf10) * g};
  static const Text name[] = {u"RUSHING YARDS", u"PASSING YARDS", u"POINTS"};
  gap(f[0] + f[1] - league[0] - league[1], u"NEXT TO THE NFL 2025 AVERAGE", X1 - 190);
  shield(X1 - 100, 208, 150);
  box(318, LOW, 0);
  for (int i = 0; i < 3; i++) { if (i) rule(X0 + 28, X1 - 28, 322 + 170 * i); group(322 + 170 * i, 170, name[i], who, u"2025 AVERAGE", f[i], league[i], 1); }
}
static void recap(U r) {
  float m = (X0 + X1) / 2, h = (TOP + LOW) / 2;
  int run = stat(r, 0xfbc), pass = stat(r, 0xfc0), tr = stat(r, 0xf48), tp = stat(r, 0xf4c);
  W a[24], b[24];
  if (!(run + pass)) { nothing_yet(no_plays, u"RUN AND PASS"); return; }
  put_number(a, run); put_number(b, pass);
  split_box(X0, m - 7, TOP, h - 7, u"PLAYS", u"RUN", u"PASS", part_of(run, run + pass), a, b, 0);
  put_number(a, tr); put_number(b, tp);
  split_box(m + 7, X1, TOP, h - 7, u"TOUCHDOWNS", u"RUSHING", u"PASSING", part_of(tr, tr + tp), a, b, !(tr + tp));
  for (int i = 0; i < 2; i++) {
    int tries = stat(r, 0xf70 + 12 * i), made = stat(r, 0xf74 + 12 * i);
    of(a, made, tries);
    share_box(i ? m + 7 : X0, i ? X1 : m - 7, h + 7, LOW, i ? u"FOURTH DOWN" : u"THIRD DOWN", part_of(made, tries), !tries, u"CONVERTED", a);
  }
}
static void rushing(U r) {
  static const Text way[] = {u"OUTSIDE LEFT", u"MIDDLE", u"OUTSIDE RIGHT"};
  int carries = stat(r, 0xf34), n = games(r), c[] = {stat(r, 0xfc4), stat(r, 0xfc8) + stat(r, 0xfcc), stat(r, 0xfd0)},
      y[] = {stat(r, 0xfd4), stat(r, 0xfd8) + stat(r, 0xfdc), stat(r, 0xfe0)}, best = 0;
  W s[40], a[16], b[16];
  if (!carries) { nothing_yet(u"NO CARRIES YET", u"YARDS A CARRY"); return; }
  if (!n) n = 1;
  put(thousands(s, carries), u" CARRIES");
  thousands(a, stat(r, 0xf18)); thousands(b, stat(r, 0xf48));
  strip_box(F(r + 0xf38), 1, u"YARDS A CARRY", s, a, u"YARDS", b, u"TOUCHDOWNS");
  box(238, LOW, 0);
  float l = X0 + 14, wide = (X1 - 14 - l) / 3, low = 786, top = 252;
  turf(l, top, X1 - 14, low);
  for (int i = 1; i < 3; i++) if (y[i] > y[best]) best = i;
  for (int i = 0; i < 3; i++) {
    float x = l + wide * (i + .5f), k = y[best] > 0 ? inside((float)y[i] / y[best], .12f, 1) : .12f, up = low - 24 - 210 * k;
    U on = i == best, col = on ? 0xffe01818 : 0xffaeb5bd, end = on ? 0x30e01818 : 0x20aeb5bd;
    four((At){x - 44, up + 40}, (At){x + 44, up + 40}, (At){x - 44, low - 10}, (At){x + 44, low - 10}, col, col, end, end);
    four((At){x, up}, (At){x - 74, up + 54}, (At){x + 74, up + 54}, (At){x + 74, up + 54}, col, col, col, col);
    if (i) fill(l + wide * i - 1, top, l + wide * i + 1, low, 0x50ffffff, 0x50ffffff);
    text(x, top + 34, way[i], 20, 0, on ? NOW : NORMAL, MIDDLE);
    tenths(s, (float)y[i] / n);
    text(x, top + 90, s, 52, 0, on ? NOW : NORMAL, MIDDLE);
    text(x, top + 136, u"YARDS A GAME", 18, 0, NORMAL, MIDDLE);
    put(tenths(s, (float)c[i] / n), u" CARRIES A GAME");
    text(x, top + 172, s, 20, wide - 30, NORMAL, MIDDLE);
    put(tenths(s, part_of(y[i], c[i])), u" YARDS EACH");
    text(x, top + 204, s, 20, wide - 30, NORMAL, MIDDLE);
  }
  fill(l, low, X1 - 14, low + 4, 0xff2f6fd0, 0xff2f6fd0);
  text(l + 14, 812, u"LINE OF SCRIMMAGE", 18, 0, NORMAL, LEFT);
  text(X1 - 28, 812, u"RED: MOST YARDS", 18, 0, NORMAL, RIGHT);
}
static void red_zone(U r) {
  float m = (X0 + X1) / 2;
  if (!games(r)) { nothing_yet(no_games, u"TRIPS WITH POINTS"); return; }
  for (int k = 0; k < 2; k++) {
    U a = r + (k ? 0xf98 : 0xf88);
    int trips = (int)V(a), n[] = {(int)V(a + 8), (int)V(a + 4), trips};
    static const Text name[] = {u"TOUCHDOWNS", u"FIELD GOALS", u"TRIPS INSIDE THE 20"};
    float x0 = k ? m + 7 : X0, x1 = k ? X1 : m - 7, v = F(a + 12);
    W s[16];
    glass(x0, TOP, x1, 420, k ? 0 : ESPN_RED, 0);
    glass(x0, 432, x1, LOW, 0, 0);
    holder_in((x0 + x1) / 2, 111, 210, 42, k ? 0xff4b5159 : ESPN_RED, k ? u"ON DEFENSE" : u"ON OFFENSE", 20);
    if (trips > 0) percent(s, v); else put(s, NOTHING);
    text((x0 + x1) / 2, 240, s, 104, 0, k ? NORMAL : NOW, MIDDLE);
    text((x0 + x1) / 2, 326, k ? u"OF OPPONENT TRIPS END WITH POINTS" : u"OF TRIPS END WITH POINTS", 21, x1 - x0 - 56, NORMAL, MIDDLE);
    meter(x0 + 28, x1 - 28, 376, 18, v, k ? 0xff8d949d : ESPN_RED);
    for (int i = 0; i < 3; i++) {
      float y = 502 + 132 * i;
      if (i) rule(x0 + 28, x1 - 28, y - 66);
      text(x0 + 28, y, name[i], 23, 0, NORMAL, LEFT);
      number(x1 - 28, y, n[i], 40, i ? NORMAL : NOW, RIGHT);
    }
  }
}
static const U vip_pages[] = {0x572a38, 0x572bb0, 0x572d28, 0x572ea0, 0x573018, 0x573190, 0x573308, 0x573480, 0x5735f8, 0x573770, 0x5738e8};
static const U coach_pages[] = {0x573ab0, 0x573bd8, 0x573d00, 0x573e28};
static U place(const U *in, U n, U def) { U i = 0; while (i < n && in[i] != def) i++; return i; }
static void ends(void) {
  prompt(B_TRIGGERS, u"CHANGE PAGE");
  prompt(B_A, u""); prompt(B_X, u""); prompt(B_Y, u"");
  prompt(B_B, u"BACK");
  page_end();
}
static void vip(U *menu, U now) {
  U h = history(), r = record(), n = SLOT == ~0u ? 5 : PAGES;
  W fact[24];
  put_number(put(put_number(put(fact, u"PAGE "), now + 1), u" OF "), n);
  Page p = {u"VIP PROFILE", 0, fact, 0, PAGE_TICKER | PAGE_OWN_LIST, vip_names[now], 0, 0};
  page(menu, &p);
  Text who = r ? (Text)(r + 4) : (Text)0xba0680;
  if (now == 0) calling(h);
  else if (now == 1) moves(h);
  else if (now == 2) front(h);
  else if (now == 3) rush(h);
  else if (now == 4) shifts(h);
  else if (now == 5) yards(r);
  else if (now == 6) recap(r);
  else if (now == 7) rushing(r);
  else if (now == 8) passing(r);
  else if (now == 9) comparison(r, who);
  else red_zone(r);
  card(now - 1 < 4 || now == 6 ? ESPN_RED : 0, who, SLOT == ~0u ? u"GUEST" : u"VIP", stat(r, 0x1228), stat(r, 0x122c), stat(r, 0x1230));
  side(vip_names, n, now);
  ends();
}

// ---- Coach Profile -----------------------------------------------------------------------------------------------------
static U club_of(U coach) {                                     // the league itself: the table at 0xe5786c is filled in a franchise only
  U league = V(0xb72918);
  for (U i = 0; league && i < V(league + 0x18) && i < 32; i++) { U t = V(league + 0x1c) + 500 * i; if (V(t + 0x14c) == coach) return t; }
  return 0;
}
extern void crest(U, float, float, float, float, U);
typedef struct { unsigned char at; Text name; } Mark;                 // a byte of the coach's record
// One box with its rows; the best of them is bright.
static void marks(float x0, float x1, Text head, const Mark *m, U n, U c, U share) {
  float y = 466, step = (LOW - 8 - y) / (n < 4 ? 3.5f : n), l = x0 + 28, r = x1 - 28;
  int best = 0;
  glass(x0, 412, x1, LOW, 0, 0);
  section(l, r, 442, head);
  for (U i = 0; i < n; i++) if (SB(c + m[i].at) > best) best = SB(c + m[i].at);
  for (U i = 0; i < n; i++, y += step) {
    int v = SB(c + m[i].at);
    U on = v == best && v;
    W s[12];
    if (i) rule(l, r, y);
    text(l, y + step / 2, m[i].name, 23, 210, on ? NOW : NORMAL, LEFT);
    meter(l + 226, r - 88, y + step / 2, 18, v / 100.f, on ? ESPN_RED : 0xff8d949d);
    put(put_number(s, v), share ? u"%" : u"");
    text(r, y + step / 2, s, 32, 80, on ? NOW : NORMAL, RIGHT);
  }
}
static void past(float y, Text name, Text value) {
  text(S0 + 28, y, name, 20, 230, NORMAL, LEFT);
  text(S1 - 28, y, value, 26, 130, NORMAL, RIGHT);
}
static void coach(U *menu, U now) {
  static const Mark offense[] = {{0x43, u"OVERALL"}, {0x44, u"RUSHING"}, {0x45, u"PASSING"}}, defense[] = {{0x46, u"OVERALL"}, {0x47, u"PASS RUSH"}, {0x48, u"COVERAGE"}},
    ball[] = {{0x49, u"QUARTERBACK"}, {0x4a, u"RUNNING BACK"}, {0x4b, u"TIGHT END"}, {0x4c, u"RECEIVER"}, {0x4d, u"O-LINE"}},
    other[] = {{0x4e, u"D-LINE"}, {0x4f, u"LINEBACKER"}, {0x50, u"SECONDARY"}, {0x51, u"SPECIAL TEAMS"}},
    work[] = {{0x53, u"PREPARATION"}, {0x54, u"CONDITIONING"}, {0x57, u"DISCIPLINE"}, {0x52, u"PROFESSIONAL"}}, man[] = {{0x55, u"MOTIVATION"}, {0x56, u"LEADERSHIP"}, {0x58, u"RESPECT"}},
    runs[] = {{0x83, u"SHOTGUN"}, {0x84, u"SPLIT BACKS"}, {0x85, u"I FORMATION"}, {0x86, u"LONE BACK"}, {0x87, u"EMPTY"}},
    passes[] = {{0x88, u"SHOTGUN"}, {0x89, u"SPLIT BACKS"}, {0x8a, u"I FORMATION"}, {0x8b, u"LONE BACK"}, {0x8c, u"EMPTY"}};
  static const struct { Text head[2]; const Mark *m[2]; unsigned char n[2]; } sheet[] = {
    {{u"OFFENSE", u"DEFENSE"}, {offense, defense}, {3, 3}}, {{u"OFFENSE", u"DEFENSE AND KICKING"}, {ball, other}, {5, 4}},
    {{u"HOW HE WORKS", u"HOW HE LEADS"}, {work, man}, {4, 3}}, {{u"ON RUNNING PLAYS", u"ON PASSING PLAYS"}, {runs, passes}, {5, 5}}};
  U c = COACH, team = club_of(c);
  W fact[24], s[32];
  put_number(put(put_number(put(fact, u"PAGE "), now + 1), u" OF "), 4);
  Page p = {u"COACH PROFILE", team, fact, 0, PAGE_TICKER | PAGE_OWN_LIST, coach_names[now], 0, 0};
  page(menu, &p);
  // The man: his picture as the old page asks for it, his name, his record, his grade.
  glass(X0, TOP, X1, 400, wing_colour(team), 0);
  U face = ((U (FAST *)(U, U))0xe71e0)(0xeafb64, c);
  float x = X0 + 40, a = X0 + 24, b = X0 + 286;
  if (face) {
    fill(a, 124, b, 386, club_colour(team), 0xff101113);
    crest(face, a * (640 / page_w), b * (640 / page_w), 124 * (448.f / 960), 386 * (448.f / 960), ~0u);
    x = b + 34;
  }
  float grade = number(X1 - 44, 226, SB(c + 0x42), 120, NOW, RIGHT);
  text(X1 - 44, 318, u"OVERALL", 22, 0, NORMAL, RIGHT);
  text(x, 178, (Text)V(c), 28, 560, NORMAL, LEFT);
  text(x, 232, (Text)V(c + 4), 52, X1 - 44 - grade - 32 - x, NOW, LEFT);
  slant(x, x + 7, 278, 330, ESPN_RED);
  tally(s, (short)H(c + 0x20), (short)H(c + 0x22), (short)H(c + 0x24));
  float w = text(x + 44, 305, s, 32, 0, NORMAL, LEFT);
  text(x + 60 + w, 308, u"CAREER RECORD", 20, 0, NORMAL, LEFT);
  float m = (X0 + X1) / 2;
  for (int k = 0; k < 2; k++) marks(k ? m + 7 : X0, k ? X1 : m - 7, sheet[now].head[k], sheet[now].m[k], sheet[now].n[k], c, now == 3);
  glass(S0, TOP, S1, 334, wing_colour(team), 0);
  if (team) logo(team, (S0 + S1) / 2, 222, 184); else shield((S0 + S1) / 2, 222, 176);     // a coach without a team
  glass(S0, 344, S1, 612, 0, 0);
  section(S0 + 28, S1 - 28, 370, u"PAGES OF THIS PROFILE");
  for (U i = 0; i < 4; i++) {
    Row r = row(S0, S1, 392 + 52 * i, 444 + 52 * i, ROW_COMING, i == now);
    text(S0 + 46, 418 + 52 * i, coach_names[i], 21, S1 - S0 - 80, r.text, LEFT);
  }
  glass(S0, 624, S1, LOW, 0, 0);
  section(S0 + 28, S1 - 28, 654, u"CAREER");
  tally(s, (short)H(c + 0x34), (short)H(c + 0x36), 0); past(700, u"PLAYOFFS", s); rule(S0 + 28, S1 - 28, 726);
  tally(s, (short)H(c + 0x38), (short)H(c + 0x3a), 0); past(752, u"SUPER BOWLS", s); rule(S0 + 28, S1 - 28, 778);
  put_number(s, (short)H(c + 0x30)); past(804, u"WINNING SEASONS", s);
  ends();
}

#include "extras.h"
#include "vip.h"
#include "online.h"
#include "credits.h"
#include "manual.h"

U FAST profile_page(U *menu, U msg) {
  U def = V((U)menu + 8 * V((U)menu + 0x100)), k = place(vip_pages, PAGES, def), c = place(coach_pages, 4, def);
  if (msg == 7 && (k < PAGES || (c < 4 && COACH))) {
    if (k < PAGES) vip(menu, k); else coach(menu, c);
    return 1;
  }
  if (msg == 8 && (def == SOUND_TEST || def == ONLINE || def == REGISTRATION || def == TROPHY_ROOM || def == MANUAL || def == (U)credits_def)) return 1;      // the old button line
  if (msg == 7 && (def == SOUND_TEST || def == ONLINE || def == REGISTRATION || def == MANUAL || def == (U)credits_def)) {
    ((void (FAST *)(U))0x14d310)(msg);
    if (def == SOUND_TEST) sound_page(menu); else if (def == ONLINE) online_page(menu); else if (def == REGISTRATION) registration_page(menu); else if (def == MANUAL) manual_page(menu); else credits_page(menu);
    return 1;
  }
  return ((U (FAST *)(U *, U))0xf3da0)(menu, msg);
}
