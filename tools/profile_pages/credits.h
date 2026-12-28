// CREDITS, the row under GET THE MOD in Extras: who made this version. Part of profile.c. The words: credits.txt.
// A page of our own: its definition stands here, the game's menu opens it, turns nothing in it and takes B. The triggers and the
// pad turn its sheets, X opens the credits of the original game (0x583950), and B there leads back here.
#include "credits_text.h"
#define OLD_CREDITS 0x583950
#define PER_SHEET 39                               // three columns of thirteen names
#define THANKS_SHEETS ((N_THANKS + PER_SHEET - 1) / PER_SHEET)
#define SHEETS (THANKS_SHEETS + 4)
typedef struct { float scale, max; U color, align, slot; float width; U keep_case; float center; } Style;
extern float write_label(const float *, Text, const Style *);
typedef struct { U kind; void (FAST *call)(U *); U rest[7]; } Action;
typedef struct { U message; const Action *what; } Message;
static U sheet;

U FAST profile_page(U *menu, U msg);
static void turn(int by) { sheet = (sheet + SHEETS + by) % SHEETS; ((void (FAST *)(U))0x14d390)(0xe6bb80); }       // with the menus' own click
static void FAST credits_open(U *menu) { (void)menu; sheet = 0; }
static void FAST credits_step(U *menu) {
  for (U pad = 0; pad < 8; pad++) {
    if (!((One)0x709b0)(pad)) continue;
    U hit = ((U (FAST *)(U *, U, U))0xf3780)(menu, pad, 0);                    // what this controller has just pressed
    if (hit & 0x400) { ((void (FAST *)(U *, U))0x6e390)(menu, OLD_CREDITS); return; }
    if (hit & 0x8008000) turn(1); else if (hit & 0x4004000) turn(-1);
  }
}
static const Action opens[] = {{1, credits_open, {0}}, {0, 0, {0}}}, steps[] = {{1, credits_step, {0}}, {0, 0, {0}}};
static const Message credits_messages[] = {{1, opens}, {6, steps}, {0, 0}};
// As the game's own pages: title, messages, page function, no rows, no layout, its two colours, B leads back.
const U credits_def[] = {0xeb8920, (U)credits_messages, (U)profile_page, 0, 0, 0, 0, 0, 0x2400044, 0x18d0052, 0x10, 0, 0, 0, 0, 0};

// A name, letter for letter as its owner writes it.
static float name(float x, float y, Text s, float h, float room, U colour, U align) {
  float sx = 640.f / page_w, sy = 448.f / 960, at[] = {x * sx, y * sy, 20, 1};
  Style st = {h / 20 * sy, room * sx, lift(colour), align, 7, .78f * (sx / sy), 1, 17};
  return write_label(at, s, &st) / sx;
}

static void who_made_it(void) {
  float x = X0 + 40, room = X1 - X0 - 80;
  glass(X0, TOP, X1, 290, ESPN_RED, 0);
  name(x, 180, creator[0], 72, room, NOW, LEFT);
  text(x, 250, creator[1], 28, room, NORMAL, LEFT);
  glass(X0, 304, X1, 608, 0, 0);
  section(X0 + 28, X1 - 28, 334, u"PAVING THE WAY");
  name(x, 388, paving[0], 46, room, NOW, LEFT);
  text(x, 441, paving[1], 23, room, NORMAL, LEFT);
  text(x, 471, paving[2], 23, room, NORMAL, LEFT);
  name(x, 515, paving[3], 25, room, NOW, LEFT);
  for (U i = 4; i < N_PAVING; i++) name(x, 550 + 31 * (i - 4), paving[i], 22, room, NORMAL, LEFT);
  glass(X0, 622, X1, LOW, 0, 0);
  section(X0 + 28, X1 - 28, 652, u"SPECIAL THANKS");
  name(x, 748, special[0], 72, 380, NOW, LEFT);
  for (U i = 1; i < N_SPECIAL; i++) {
    float y = 748 + 46 * (i - 1 - (N_SPECIAL - 2) / 2.f);
    fill(X0 + 470, y - 13, X0 + 476, y + 13, ESPN_RED, ESPN_RED);
    text(X0 + 496, y, special[i], 30, X1 - X0 - 540, NORMAL, LEFT);
  }
}
static void stands_on(void) {
  glass(X0, TOP, X1, LOW, 0, 0);
  section(X0 + 28, X1 - 28, 142, u"WHOSE WORK HELPED THIS MOD");
  for (U i = 0; i < N_TOOLS; i++) {
    float y = 232 + 132 * i;
    if (i) rule(X0 + 28, X1 - 28, y - 66);
    name(X0 + 40, y, tools[i].who, 34, 480, NOW, LEFT);
    fill(X0 + 548, y - 32, X0 + 554, y + 32, ESPN_RED, ESPN_RED);
    text(X0 + 578, y - 18, tools[i].work, 27, X1 - X0 - 618, NOW, LEFT);
    text(X0 + 578, y + 19, tools[i].gave, 22, X1 - X0 - 618, NORMAL, LEFT);
  }
}
static const char *plain(W *b, const char *s) { while (*s > 1) *b++ = *s++; *b = 0; return s; }
static void helpers(U part) {
  // The names go evenly over as many sheets as they need, and there column by column.
  U each = (N_THANKS + THANKS_SHEETS - 1) / THANKS_SHEETS, from = part * each, n = N_THANKS - from;
  if (n > each) n = each;
  U rows = (n + 2) / 3;
  float wide = (X1 - X0 - 56) / 3, step = rows > 10 ? 588.f / (rows - 1) : 60;
  glass(X0, TOP, X1, LOW, 0, 0);
  section(X0 + 28, X1 - 28, 142, u"IDEAS, REPORTS AND HELP ON DISCORD");
  const char *c = thanks;
  while (from) from -= !*c++;
  for (U i = 0; i < n; i++, c++) {
    W b[40];
    c = plain(b, c);
    float x = X0 + 40 + wide * (i / rows), y = 204 + step * (i % rows), w = name(x, y, b, 28, wide - 20, NOW, LEFT);
    if (*c) c = plain(b, c + 1), text(x + w + 14, y + 2, b, 18, wide - 34 - w, NORMAL, LEFT);
  }
}
static void models(void) {
  const Text *line_ = model_lines;
  float half = (X0 + X1) / 2;
  for (U i = 0; i < N_MAKERS; i++) {
    U big = i < 2;
    float x0 = big ? X0 : half + 7, x1 = big ? half - 7 : X1, high = big ? (LOW - TOP - 14) / 2 : (LOW - TOP - 14 * (N_MAKERS - 3)) / (N_MAKERS - 2);
    float y0 = TOP + (big ? i : i - 2) * (high + 14), y = y0 + 32, step = big ? 42 : 34, room = x1 - x0 - 56;
    glass(x0, y0, x1, y0 + high, 0, 0);
    section(x0 + 28, x1 - 28, y, makers[i].maker);
    y = big ? y0 + 66 + (high - 144 - step * (makers[i].n - 1)) / 2 : y0 + (makers[i].n > 1 ? 58 : 70);
    for (U k = 0; k < makers[i].n; k++) text(x0 + 28, y + step * k, *line_++, big || makers[i].n > 1 ? 27 : 30, room, NOW, LEFT);
    y = y0 + high - (big ? 32 : 24);
    if (makers[i].more) { text(x0 + 28, y, makers[i].more, 20, room, NORMAL, LEFT); y -= 28; }
    text(x0 + 28, y, makers[i].what, 20, room, NORMAL, LEFT);
  }
}
static void first_game(void) {
  float mid = (X0 + X1) / 2;
  glass(X0, TOP, X1, LOW, 0, 0);
  static const Text all = u"ALL WHO MADE IT IN 2004";
  text(mid, 330, original[0], 84, X1 - X0 - 80, NOW, MIDDLE);
  fill(mid - 60, 404, mid + 60, 408, ESPN_RED, ESPN_RED);
  text(mid, 470, original[1], 40, X1 - X0 - 80, NOW, MIDDLE);
  text(mid, 532, original[2], 26, X1 - X0 - 80, NORMAL, MIDDLE);
  float w = text_width(all, 28), l = mid - (w + 54) / 2;
  button(B_X, l + 17, 700, 34);
  text(l + 54, 700, all, 28, 0, NORMAL, LEFT);
}
static void credits_page(U *menu) {
  static const Text part[] = {u"WHO MADE IT", u"TOOLS AND RESEARCH", u"THANKS TO", u"AI MODELS", u"ORIGINAL GAME"};
  U at = sheet < 2 ? sheet : sheet < 2 + THANKS_SHEETS ? 2 : sheet - THANKS_SHEETS + 1;
  W fact[24];
  put_number(put(put_number(put(fact, u"PAGE "), sheet + 1), u" OF "), SHEETS);
  Page p = {u"CREDITS", 0, fact, 0, PAGE_TICKER | PAGE_OWN_LIST, part[at], 0, 0};
  page(menu, &p);
  if (at == 0) who_made_it(); else if (at == 1) stands_on(); else if (at == 2) helpers(sheet - 2); else if (at == 3) models(); else first_game();
  float mid = (S0 + S1) / 2;
  glass(S0, TOP, S1, 480, 0, 0);
  shield(mid, 256, 190);
  text(mid, 396, u"SOFTDRINK 2K28", 40, S1 - S0 - 48, NOW, MIDDLE);
  text(mid, 440, u"THE FREE MOD FOR ESPN NFL 2K5", 20, S1 - S0 - 48, NORMAL, MIDDLE);
  glass(S0, 494, S1, LOW, 0, 0);
  section(S0 + 28, S1 - 28, 526, u"ON THESE PAGES");
  for (U i = 0; i < 5; i++) {
    float y = 554 + 54 * i;
    Row r = row(S0, S1, y, y + 54, ROW_COMING, i == at);
    text(S0 + 46, y + 27, part[i], 24, S1 - S0 - 92, r.text, LEFT);
  }
  prompt(B_TRIGGERS, u"CHANGE PAGE");
  prompt(B_A, u""); prompt(B_Y, u"");
  prompt(B_X, u"ORIGINAL CREDITS");
  prompt(B_B, u"BACK");
  page_end();
}
