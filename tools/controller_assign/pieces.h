// What Controller Assign and Team Select share: letters, one colour a club, the pad.
#ifndef PIECES_H
#define PIECES_H
#include "../rest_pages/rest.h"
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
static struct { U team, style; } last[2][2];                  // what was on the screen: side, helmet or uniform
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
// Both clubs' colours for the page and the light at the wall's two ends.
static void two_colours(const U *team, Sides *out) {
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
  *out = c;
}
static float fit(float x, float y, Text s, float h, float least, float room, U c, U align) {
  while (h > least && text_width(s, h) > room) h -= 1;
  return text(x, y, s, h, room, c, align);
}
#endif
