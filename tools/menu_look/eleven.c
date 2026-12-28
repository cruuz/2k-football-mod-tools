// The eleven of a formation, from above: Substitution and Select Replacement Player (pages.c). The look of the call screen
// (tools/playcall_look): dark field, blue line of scrimmage, round spots with the jersey numbers. The old page did it with its 3D
// play drawing (0x26B5C0, 0x144BA0), which lies behind a page of ours. Places are the book's own, in the order it lines them up;
// the wide splits are drawn in and nobody stands on somebody else. Reads only, keeps nothing.
#include "menu.h"
void dot(float x, float y, float radius, U colour);          // ring.c
#define SPOT 27.f                                            // radius
#define STEP 82.f                                            // two men of the line, middle to middle
typedef struct { float x, y; } Place;
static float absolute(float v) { return v < 0 ? -v : v; }
static float within(float low, float v, float high) { return v < low ? low : v > high ? high : v; }
// A formation: kind in the low six bits of +5 (0 to 3 offense, 4 to 7 defense, then the kicks), eleven records of 14 bytes with
// the column at +28 and the depth at +34 (yards * 91.4; ahead of the ball is positive). A package: the position in each byte at +5.
static int half_word(U at) { return *(volatile short *)at; }
static U role(U package, U i) { return *(volatile unsigned char *)(package + 5 + i) & 31; }
// k = size of the drawing: 1 on the wide field of these two pages, less beside a list (play_panel.c).
void places(U package, U formation, const Area *a, Place *p, float k) {
  U kind = *(volatile unsigned char *)(formation + 5) & 63, offense = kind < 4, defense = kind - 4 < 4u, line = 0;
  float mid = (a->x0 + a->x1) / 2, half = (a->x1 - a->x0) / 2 - 2 * SPOT * k, most = 458, deep = 1, front = -1;
  int x[11], z[11];
  for (U i = 0; i < 11; i++) {
    U is = role(package, i);
    x[i] = half_word(formation + 14 * i + 28);
    z[i] = half_word(formation + 14 * i + 34);
    if (absolute(x[i]) > most) most = absolute(x[i]);
    if (z[i] > deep) deep = z[i];
    if (-z[i] > front) front = -z[i];
    if (offense ? is == 12 || is == 13 || (i && i < 6) : defense && z[i] < 100) line |= 1u << i;
  }
  float ball = offense ? a->y0 + 64 * k : a->y1 - 74 * k, high = offense || defense ? 0 : a->y1 - a->y0 - 140 * k;
  for (U i = 0; i < 11; i++) {
    float c = absolute(x[i]), near = c < 457 ? c : 457, far = c - near, wide = STEP * k * 3 / 457, y;
    float out = near * wide + (far > 0 ? far * within(0, (half - STEP * k * 3) / (most - 457), .5f * k) : 0);
    if (line >> i & 1 && (offense || defense)) {               // shoulder to shoulder, in their order
      int rank = 0;
      for (U j = 0; j < 11; j++) if (line >> j & 1) rank += (x[j] < x[i]) - (x[j] > x[i]);
      out = rank * STEP * k / 2;
    } else if (x[i] < 0) out = -out;
    if (offense) {
      y = ball + (34 + within(0, -z[i] * .3f, 214)) * k;
      if (!i && y < ball + (34 + 2 * SPOT + 12) * k) y = ball + (34 + 2 * SPOT + 12) * k;              // under the ball: behind the snapper
      if (c < 100) for (U j = 0; j < 11; j++)                  // in the ball's column: each behind the one before him
        if (j < i && absolute(x[j]) < 100 && z[j] > z[i] && y < p[j].y + (2 * SPOT + 12) * k) y = p[j].y + (2 * SPOT + 12) * k;
    } else if (defense) y = ball - (z[i] < 100 ? 34 : 84 + within(0, z[i] * .1f, 150)) * k;
    else y = a->y0 + 60 * k + high * (deep - z[i]) / (deep + front);                         // kicks: the whole field, front men above
    // the nearest free place, along the line first; nobody changes his side of the ball
    float low = a->y0 + (SPOT + 8) * k, end = a->y1 - (SPOT + 32) * k, best = 1e9f, gap = (2 * SPOT + 12) * k, side = 14 * k;
    Place at = {out, within(low, y, end)};
    for (int row = -3; row < 4; row++) for (int step = -24; step < 25; step++) {
      Place t = {out + step * side, at.y + row * gap};
      float cost = absolute(step * side) + absolute(row * gap) * 1.6f;
      U free = cost < best && absolute(t.x) <= half && t.y >= low && t.y <= end && (absolute(out) < 20 || t.x * out > 0);
      for (U j = 0; free && j < i; j++) { float dx = t.x - p[j].x, dy = t.y - p[j].y; free = dx * dx + dy * dy >= gap * gap - 1; }
      if (free) best = cost, p[i] = t;
    }
    if (best > 1e8f) p[i] = at;
  }
  // The game's camera looks from behind the offense and its columns run to the left (0x17FE60, 0x180120).
  for (U i = 0; i < 11; i++) p[i].x = mid - p[i].x;
}
// The picture's words are the page's own: book, package, formation, club, lineup (0xC39EF4 on). chosen = the player of the lit
// row; slot = a place instead of him, 11 = nobody.
void eleven(const Area *a, U chosen, U slot) {
  U book = V(0xc39ef4), package = V(0xc39ef8), formation = V(0xc39efc), team = V(0xc39ef0), men[11], late = 11;
  plate(a->x0, a->y0, a->x1, a->y1, 8, 0xff16201c);
  if (!book || !package) return;
  U shown = formation ? formation : ((U (FAST *)(U, U))0xe10d0)(book, package);      // by package: the one it is usually lined up in, as on the old page
  if (!shown) return;
  U kind = *(volatile unsigned char *)(shown + 5) & 63;
  float ball = kind < 4 ? a->y0 + 64 : a->y1 - 74;
  for (int i = -7; i < 8; i++) {                               // five yards from line to line
    float y = ball + i * 76.f;
    if (y > a->y0 + 8 && y < a->y1 - 8 && (i || kind > 7)) fill(a->x0, y, a->x1, y + 1, 0x24ffffff, 0x24ffffff);
  }
  if (kind < 8) fill(a->x0, ball - 1, a->x1, ball + 2, 0xff4a8fe0, 0xff4a8fe0);
  ((void (FAST *)(U, U, U, U, U *, U))0xe89f0)(V(0xc39f04), book, package, formation, men, 0);
  Place p[11];
  places(package, shown, a, p, 1);
  for (U n = 0; n < 12; n++) {                                 // the marked one last, his name over the others
    U i = n < 11 ? n : late;
    if (i > 10 || !men[i]) continue;
    U marked = slot < 11 ? i == slot : men[i] == chosen, k = role(package, i), skill = kind > 3 || k - 8 < 4u;
    if (n < 11 && marked && late > 10) { late = i; continue; }
    W b[8];
    marked = i == late;
    float r = marked ? SPOT + 5 : SPOT;
    dot(p[i].x, p[i].y, r + 3, marked ? ESPN_RED : skill ? 0xfff4f4f4 : 0xff969fa8);
    dot(p[i].x, p[i].y, r, marked ? 0xfff4f4f4 : skill && team ? wing_colour(team) : 0xff22262a);
    put_number(b, V(men[i] + 0x20) >> 3 & 127);
    text(p[i].x, p[i].y + 1, b, marked ? 30 : 25, 2 * r - 8, marked ? INK : NOW, MIDDLE);
    if (marked) {
      Text name = (Text)V(men[i] + 0x14);
      float w = text_width(name, 22) / 2 + 12, x = 0, y = 0;
      for (U way = 0; way < 9; way++) {                        // where nobody stands: under him, over him, both pushed to a side, beside him; else under him
        U side = way % 8, free = 1;
        float push = side < 2 ? 0 : side < 6 ? w - r : w + r + 6;
        x = within(a->x0 + w + 6, p[i].x + (side == 2 || side == 3 || side == 6 ? push : -push), a->x1 - w - 6);
        y = p[i].y + (side > 5 ? 0 : side == 1 || side == 4 || side == 3 ? -r - 20 : r + 19);
        for (U k = 0; k < 11; k++) if (k != i && men[k] && absolute(p[k].x - x) < w + SPOT + 3 && absolute(p[k].y - y) < SPOT + 17) free = 0;
        if (free && y > a->y0 + 16 && y < a->y1 - 16 && (side < 6 || absolute(x - p[i].x) >= w + r)) break;
      }
      plate(x - w, y - 13, x + w, y + 14, 5, 0xff111316);
      text(x, y, name, 22, 0, NOW, MIDDLE);
    }
  }
}
