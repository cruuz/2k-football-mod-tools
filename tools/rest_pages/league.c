// Customize League: both conferences at once, every club in its division. A club is taken and changes places with any other.
// Cursor, order and exchange are the game's (0x3551A0); its old page showed one conference at a time.
#include "rest.h"
#define STEP V(0xae9ecc)                    // 1 a club is looked for, 2 it is changing places
#define AT V(0xae9ec8)                      // place in the conference, 0 to 15
#define SIDE V(0xae9ee4)                    // 0 NFC, 1 AFC
#define TAKEN V(0xae9ed0)                   // the club that stood there
#define OTHER V(0xae9ed8)                   // the club that would come
#define PLACE(side, n) (0xae93c0 + (side) * 0x600 + (n) * 0x50)      // +0 number of its division, +4 place in it
#define DIVISION(side, k) (0xae92c0 + (side) * 0x600 + (k) * 0x40)   // +0 name
#define NICK(t) ((Text)V((t) + 0x104))

typedef struct { U team[32], division[32]; } League;               // read once a picture: the game walks through its league for each question
static void whole_league(League *g) {
  for (U i = 0; i < 32; i++) { U t = g->team[i] = GAME1(0xc4c50, i); g->division[i] = t ? GAME1(0xc6480, t) : ~0u; }
}
static U club_at(const League *g, U side, U n) {   // the game's own order (0x355020): the clubs of a division as the league lists them
  U want = V(PLACE(side, n)), left = V(PLACE(side, n) + 4);
  for (U i = 0; i < 32; i++) if (g->team[i] && g->division[i] == want && !left--) return g->team[i];
  return 0;
}
static W *home_of(const League *g, W *at, U team, const W *end) {     // "AFC WEST"
  U of = ~0u;
  for (U i = 0; i < 32; i++) if (g->team[i] == team) of = g->division[i];
  for (U side = 0; side < 2; side++) for (U k = 0; k < 4; k++)
    if (V(PLACE(side, 4 * k)) == of) return upper(put(at, side ? u"AFC " : u"NFC "), (Text)V(DIVISION(side, k)), end);
  *at = 0;
  return at;
}
static void slot(float x0, float x1, float y, float h, U team, U here, U goal, U live) {
  W n[40];
  float m = y + h / 2;
  if (here) { plate(x0 + 6, y + 2, x1 - 6, y + h - 2, 10, 0xfff4f5f7); plate(x0 + 14, m - 28, x0 + 78, m + 28, 7, 0xff15171a); }
  else if (goal) { plate(x0 + 6, y + 2, x1 - 6, y + h - 2, 10, 0xffb00d12); plate(x0 + 8, y + 4, x1 - 8, y + h - 4, 9, 0xff17191c); }
  if (!team) return;
  if (live || goal || here) logo(team, x0 + 46, m, 50); else logo_faded(team, x0 + 46, m, 50);
  upper(n, NICK(team), n + 38);
  text(x0 + 92, m, n, 27, x1 - x0 - (here && STEP == 2 ? 164 : 112), here ? INK : goal ? NOW : live ? NORMAL : OVER, LEFT);
  if (here && STEP == 2) { arrow(x1 - 50, m, -1, 0, 0xffb00d12); arrow(x1 - 26, m, 1, 0, 0xffb00d12); }
}
void customize_league(U *menu) {
  U moving = STEP == 2, side = SIDE & 1, at = AT & 15;
  Page p = {u"CUSTOMIZE LEAGUE", 0, 0, 0, PAGE_OWN_LIST, moving ? u"SWAP TEAMS" : u"CHOOSE A TEAM", 0, 0};
  Body b = page(menu, &p);
  League g;
  whole_league(&g);
  float x0 = b.list.x0, y0 = 110, low = b.list.y1 - 112, wide = (b.list.x1 - x0 - 14) / 2;
  for (U half = 0; half < 2; half++) {
    U s = !half, live = s == side;                                      // AFC left, as on the tree and the standings
    float l = x0 + half * (wide + 14), r = l + wide, column = (wide - 36) / 2, row_h = (low - y0 - 84) / 2, h = (row_h - 46) / 4;
    U light = live ? s ? 0xffe0262c : 0xff2468d6 : 0;
    glass(l, y0, r, low, half ? 0 : light, half ? light : 0);
    big_mark(s ? u"34" : u"35", l + 58, y0 + 38, 62);
    text(l + 104, y0 + 38, s ? u"AMERICAN FOOTBALL CONFERENCE" : u"NATIONAL FOOTBALL CONFERENCE", 24, wide - 130, live ? NOW : OVER, LEFT);
    for (U k = 0; k < 4; k++) {
      W name[20];
      float dx = l + 12 + (k >> 1) * (column + 12), dy = y0 + 76 + (k & 1) * row_h;
      upper(name, (Text)V(DIVISION(s, k)), name + 18);
      fill(dx + 8, dy + 36, dx + column - 8, dy + 37, 0x60a8adb4, 0x60a8adb4);
      text(dx + 14, dy + 18, name, 20, column - 28, live ? NORMAL : OVER, LEFT);
      for (U i = 0; i < 4; i++) {
        U n = 4 * k + i, t = club_at(&g, s, n), here = live && n == at, goal = 0;
        if (moving && here) t = OTHER;
        else if (moving && t == OTHER && OTHER != TAKEN) { t = TAKEN; goal = 1; }
        slot(dx, dx + column, dy + 40 + h * (float)i, h, t, here, goal, live);
      }
    }
  }
  // below: who it is, or who goes where when the change is made
  float top = low + 14, y = (top + b.list.y1) / 2, mid = (x0 + b.list.x1) / 2;
  W w[48];
  U first = moving ? TAKEN : club_at(&g, side, at), second = moving ? OTHER : 0;
  Sides c;
  deep_sides(first, second, &c);
  glass(x0, top, b.list.x1, b.list.y1, first ? c.wing[0] : 0, second && second != first ? c.wing[1] : 0);
  if (first) {
    big_logo(first, x0 + 80, y, 84);
    upper(w, NICK(first), w + 46);
    text(x0 + 146, y - 15, w, 32, 380, NOW, LEFT);
    home_of(&g, w, first, w + 46);
    text(x0 + 146, y + 22, w, 18, 380, NORMAL, LEFT);
  }
  if (!moving) text(mid + 40, y, u"PICK A TEAM AND SWAP IT WITH ANY OTHER TEAM IN THE LEAGUE", 21, 860, OVER, MIDDLE);
  else if (first == second) text(mid + 40, y, u"LEFT AND RIGHT: CHOOSE THE TEAM THAT COMES HERE", 21, 860, OVER, MIDDLE);
  else if (second) {
    capsule(mid, y, 240, 46, u"CHANGE PLACES", 20);
    big_logo(second, b.list.x1 - 80, y, 84);
    upper(w, NICK(second), w + 46);
    text(b.list.x1 - 146, y - 15, w, 32, 380, NOW, RIGHT);
    home_of(&g, w, second, w + 46);
    text(b.list.x1 - 146, y + 22, w, 18, 380, NORMAL, RIGHT);
  }
  prompt(B_A, moving ? u"SWAP" : u"TAKE TEAM");
  prompt(B_PAD, moving ? u"OTHER TEAM" : u"CHOOSE TEAM");
  if (!moving) prompt(B_TRIGGERS, side ? u"NFC" : u"AFC");
  prompt(B_START, moving ? u"" : u"ADVANCE");
  prompt(B_B, u"BACK");
  page_end();
}
