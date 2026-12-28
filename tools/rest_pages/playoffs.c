// Playoff Tree: the whole bracket in one picture, AFC from the left, NFC from the right, the Super Bowl between them, and
// the chosen game large below. Games, clubs, scores and dates from the season's own table, the cursor is the game's.
#include "rest.h"
#define WEEK1 (*(volatile unsigned char *)0x5151c4)          // row of the first round = weeks of the season
#define NODES V(0xaef9b8)                                    // the tree's boxes (nfl2k5_playoff_picture), 0x70 bytes each: +0x18 round, +0x1c slot
#define CHOSEN V(0xcc1e38)
#define NICK(t) ((Text)V((t) + 0x104))
#define SHORT(t) ((Text)V((t) + 0x108))
#define DARK 0xff15171a

typedef struct { U week, slot, round, played, team[2], known[2]; int score[2]; } Game;      // 0 = visitor, 1 = home
static Game game(U n) {
  Game g;
  U at = NODES + n * 0x70, w;
  g.round = V(at + 0x18); g.slot = V(at + 0x1c); g.week = w = WEEK1 + g.round;
  g.played = GAME2(0xc4fd0, w, g.slot) == 3;
  g.known[0] = GAME2(0xc4fb0, w, g.slot); g.known[1] = GAME2(0xc4f90, w, g.slot);
  g.team[0] = g.known[0] ? GAME2(0xc4e20, w, g.slot) : 0; g.team[1] = g.known[1] ? GAME2(0xc4e00, w, g.slot) : 0;
  g.score[0] = (int)GAME2(0xc5150, w, g.slot); g.score[1] = (int)GAME2(0xc5110, w, g.slot);
  return g;
}
// Seeds stand in the first round itself: at home 2, 3, 4, their visitors 7, 6, 5; number 1 rests until the second round.
static U seed(U team) {
  for (U s = 0; team && s < 6; s++) for (U k = 0; k < 2; k++)
    if (GAME2(k ? 0xc4f90 : 0xc4fb0, WEEK1, s) && GAME2(k ? 0xc4e00 : 0xc4e20, WEEK1, s) == team) return k ? s % 3 + 2 : 7 - s % 3;
  for (U s = 0; team && s < 4; s += 2) if (GAME2(0xc4f90, WEEK1 + 1, s) && GAME2(0xc4e00, WEEK1 + 1, s) == team) return 1;
  return 0;
}
static void conference_mark(U nfc, float x, float y, float h) { big_mark(nfc ? u"35" : u"34", x, y, h); }     // the league's own A and N
static void box(const Game *g, float x, float y, float w, U chosen) {
  float h = 60, top = y - h - 1;
  if (chosen) plate(x - 4, top - 4, x + w + 4, y + h + 5, 10, 0xfff4f5f7);
  else glass(x, top, x + w, y + h + 1, 0, 0);
  for (U k = 0; k < 2; k++) {
    U t = g->team[k], won = g->played && g->score[k] > g->score[!k], out = g->played && !won;
    float m = top + 31 + k * h;
    U letters = chosen ? out ? 0xff555a62 : INK : out ? OVER : won ? NOW : NORMAL;
    if (!t) { text(x + 20, m, g->round == 1 && !k && !(g->slot & 1) ? u"LOWEST SEED" : u"TO BE DECIDED", 18, w - 40, chosen ? 0xff555a62 : OVER, LEFT); continue; }
    U n = seed(t);
    if (n) number(x + 14, m, (int)n, 18, chosen ? 0xff555a62 : OVER, MIDDLE);
    if (chosen) plate(x + 25, m - 24, x + 71, m + 24, 6, DARK);
    if (out && !chosen) logo_faded(t, x + 48, m, 42); else logo(t, x + 48, m, 42);
    text(x + 77, m, SHORT(t), 23, g->played ? w - 137 : w - 87, letters, LEFT);
    if (g->played) number(x + w - 9, m, g->score[k], 25, letters, RIGHT);
  }
}
static void line_h(float x0, float x1, float y) { fill(x0, y - 1, x1, y + 1, 0x70a8adb4, 0x70a8adb4); }
static void line_v(float x, float y0, float y1) { fill(x - 1, y0, x + 1, y1, 0x70a8adb4, 0x70a8adb4); }

static W *day(W *at, const Game *g) {
  const unsigned char *d = (const unsigned char *)GAME2(0xc4f10, g->week, g->slot);
  *at = 0;
  if (d[3] - 1u >= 12) return at;
  at = put(at, (Text)V(0xac6084 + 4 * d[3])); *at++ = ' ';
  return put_number(at, d[4]);
}
static Text weekday(const Game *g) {
  static const Text name[] = {u"SUNDAY", u"MONDAY", u"TUESDAY", u"WEDNESDAY", u"THURSDAY", u"FRIDAY", u"SATURDAY"};
  static const unsigned char shift[] = {0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4};
  const unsigned char *d = (const unsigned char *)GAME2(0xc4f10, g->week, g->slot);
  U m = d[3] - 1u, y = 2000u + d[5];
  if (m >= 12) return 0;
  if (m < 2) y--;
  return name[(y + y / 4 - y / 100 + y / 400 + shift[m] + d[4]) % 7];
}
static void detail(const Game *g, const Area *a) {
  float mid = (a->x0 + a->x1) / 2, y = (a->y0 + a->y1) / 2;
  W s[40];
  Sides c;
  deep_sides(g->team[0], g->team[1], &c);
  glass(a->x0, a->y0, a->x1, a->y1, c.wing[0], c.wing[1]);
  holder_in(mid, a->y0 + 1, 236, 38, 0xffb00d12, g->round == 2 ? g->slot ? u"NFC CHAMPIONSHIP" : u"AFC CHAMPIONSHIP" : week_playoffs(g->round), 19);
  *s = 0;
  if (g->played) put(s, u"FINAL"); else day(s, g);
  if (*s) capsule(mid, y + 23, 150, 44, s, 24);
  for (U k = 0; k < 2; k++) {
    float side = k ? -1 : 1, x = k ? a->x1 : a->x0;
    U t = g->team[k], from = k ? RIGHT : LEFT, over = g->played && g->score[k] < g->score[!k];
    if (!t) {
      text(x + side * 44, y, g->round == 1 && !k && !(g->slot & 1) ? u"THE LOWEST SEED STILL IN" : g->round ? u"WINNER TO COME" : u"NOT SET YET", 24, 480, OVER, from);
      continue;
    }
    big_logo(t, x + side * 90, y, 104);
    text(x + side * 164, y - 18, NICK(t), 38, 330, over ? NORMAL : NOW, from);
    U n = seed(t);
    W *e = s;
    if (n) { e = put(e, u"NO. "); e = put_number(e, (int)n); e = put(e, u" SEED"); }
    if (!g->round || g->round < 3) put(e, k ? n ? u", AT HOME" : u"AT HOME" : u"");
    text(x + side * 164, y + 24, s, 20, 330, OVER, from);
    if (g->played) number(mid - side * 205, y + 4, g->score[k], 62, over ? OVER : NOW, MIDDLE);
  }
}
void playoff_tree(U *menu) {
  U count = V(0x584168), chosen = CHOSEN < count ? CHOSEN : 0, set = 0;
  Page p = {u"NFL PLAYOFFS", 0, 0, 0, PAGE_OWN_LIST, u"THE ROAD TO THE SUPER BOWL", 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, low = b.list.y1 - 136, w = 196, gap = 16;
  Area foot = {x0, low + 14, x1, b.list.y1};
  float mid = (x0 + x1) / 2, inner = mid - 132, top = 110, ys[3], first = top + 60;
  float step = (low - first - 6) / 3;
  for (U i = 0; i < 3; i++) ys[i] = first + step * ((float)i + .5f);
  glass(x0, top, inner - 8, low, 0xffe0262c, 0);
  glass(x1 - (inner - 8 - x0), top, x1, low, 0, 0xff2468d6);
  glass(inner + 8, top, mid + 124, low, 0, 0);
  for (U k = 0; k < 2; k++) {
    float side = k ? -1 : 1, x = k ? x1 : x0;
    conference_mark(k, x + side * (14 + (w + gap) * 2 + w / 2), ys[1] - 142, 128);
    for (U r = 0; r < 3; r++) text(x + side * (14 + (w + gap) * (float)r + w / 2), top + 32, week_playoffs(r), 19, w, NORMAL, MIDDLE);
    // what leads where: from the second round on; the first one is seeded anew
    float d = x + side * (14 + (w + gap) * 2 - gap / 2), y1 = (ys[0] + ys[1]) / 2, y2 = (ys[1] + ys[2]) / 2;
    line_v(d, y1, y2);
    line_h(d < d - side * gap / 2 ? d : d - side * gap / 2, d < d - side * gap / 2 ? d - side * gap / 2 : d, y1);
    line_h(d < d - side * gap / 2 ? d : d - side * gap / 2, d < d - side * gap / 2 ? d - side * gap / 2 : d, y2);
    line_h(side > 0 ? d : d - gap / 2, side > 0 ? d + gap / 2 : d, ys[1]);
    float e = x + side * (14 + (w + gap) * 2 + w);
    line_h(side > 0 ? e : mid + 105, side > 0 ? mid - 105 : e, ys[1]);
  }
  for (U n = 0; n < count; n++) {
    Game g = game(n);
    set |= g.team[0] || g.team[1];
    if (g.round == 3) { box(&g, mid - 105, ys[1], 210, n == chosen); continue; }
    U half = 3 - g.round, nfc = g.slot >= half, at = nfc ? g.slot - half : g.slot;
    float y = g.round == 0 ? ys[at] : g.round == 1 ? (ys[at] + ys[at + 1]) / 2 : ys[1];
    float x = 14 + (w + gap) * (float)g.round;
    box(&g, nfc ? x1 - x - w : x0 + x, y, w, n == chosen);
  }
  Game last = game(count - 1), g = game(chosen);
  // the season's own mark, below it when and where: the game's calendar and the stadium it has chosen itself (0x1332B0)
  W day_of[24];
  bowl_mark(mid, top + 138, 226);
  if (last.played) {
    U t = last.team[last.score[1] > last.score[0]];
    big_logo(t, mid, low - 92, 124);
    text(mid, low - 20, u"CHAMPIONS", 20, 230, NOW, MIDDLE);
  } else {
    U place = ((U (*)(void))0x1332b0)();
    Text when = weekday(&last);
    if (when) {
      text(mid, ys[1] + 92, when, 20, 220, OVER, MIDDLE);
      day(day_of, &last);
      text(mid, ys[1] + 126, day_of, 34, 220, NOW, MIDDLE);
    }
    if (place) {
      W name[48];
      upper(name, (Text)V(place + 0x10), name + 46);
      text(mid, ys[1] + 172, name, 18, 224, NORMAL, MIDDLE);
      upper(name, (Text)V(place + 8), name + 46);
      text(mid, ys[1] + 200, name, 18, 224, OVER, MIDDLE);
    }
  }
  if (set) detail(&g, &foot);
  else { glass(foot.x0, foot.y0, foot.x1, foot.y1, 0, 0); empty(&foot, u"THE FIELD IS SET WHEN THE REGULAR SEASON ENDS"); }
  prompt(B_PAD, u"CHOOSE GAME");
  prompt(B_B, u"BACK");
  page_end();
}
