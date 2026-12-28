// Rookie Card: what the scouts know of one man of the draft class. Every number and note is asked of the game's own
// functions, by the same calls as the old page (0x35F7B0); three levels of scouting open the notes, words and numbers.
#include "rest.h"
#define MAN V(0xcc0f4c)
extern void picture_part(U, float, float, float, float, U, float, float, float, float, float);
#define FLOAT_OF(a) ((float (FAST *)(U))(a))
static void written(W *b, Text form, const void *v) { ((void (FAST *)(W *, U, Text, const void *))0x4a410)(b, 32, form, v); }
static int rating(U man, U skill) { return (int)((U (FAST *)(U, U, U))0x31cfb0)(man, skill, 0); }
static const U steps[] = {0xffd2453d, 0xffe08a2c, 0xffe2c341, 0xff43b35c};      // the old page's four colours, quieter
static U step_of(int n) { return n < 50 ? 0 : n < 70 ? 1 : n < 90 ? 2 : 3; }     // and its own limits
static void bar(float x0, float x1, float y, float h, int n) {
  fill(x0, y, x1, y + h, 0xff2b2f34, 0xff2b2f34);
  fill(x0, y, x0 + (x1 - x0) * (float)n / 100, y + h, steps[step_of(n)], steps[step_of(n)]);
}
static float fitted(float x, float y, Text s, float h, float least, float room, U c) {
  while (h > least && text_width(s, h) > room) h -= 1;
  return text(x, y, s, h, room, c, LEFT);
}
static void combine(U man, float x0, float x1, float y0, float y1) {
  static const struct { Text name, unit, form; U ask, whole; } test[] = {
    {u"40-YARD DASH", u"SECONDS", u"%.2f", 0x31d0e0, 0}, {u"VERTICAL JUMP", u"INCHES", u"%.1f", 0x31d180, 0}, {u"SHUTTLE", u"SECONDS", u"%.2f", 0x31d210, 0},
    {u"BENCH PRESS", u"REPS", u"%d", 0x31d110, 1}, {u"CATCH", u"OF 5", u"%d", 0x31d240, 1}, {u"GPA", u"OF 4.0", u"%.1f", 0x31d2d0, 0}};
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 28, x1 - 28, y0 + 34, u"COMBINE");
  float w = (x1 - x0 - 56) / 6;
  for (U i = 0; i < 6; i++) {
    W b[32];
    float f = 0, x = x0 + 28 + w * (float)i, room = w - 20;
    U n = 0;
    if (test[i].whole) n = GAME1(test[i].ask, man); else f = FLOAT_OF(test[i].ask)(man);
    written(b, test[i].form, test[i].whole ? (const void *)&n : &f);
    if (i) fill(x - 14, y0 + 66, x - 13, y1 - 18, 0x40969a9e, 0x40969a9e);
    text(x, y0 + 74, test[i].name, 18, room, NORMAL, LEFT);
    text(x, y0 + 114, b, 44, room, NOW, LEFT);
    text(x, y0 + 151, test[i].unit, 18, room, OVER, LEFT);
  }
}
static void skills(U man, U level, float x0, float x1, float y0, float y1) {
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 28, x1 - 28, y0 + 34, level > 2 ? u"ESTIMATED ATTRIBUTES" : u"KEY ATTRIBUTES");
  float top = y0 + 62, w = (x1 - x0 - 56) / 3;
  if (level < 2) { Area a = {x0, top, x1, y1}; empty(&a, u"MORE SCOUTING TIME REQUIRED"); return; }
  U n = level == 2 ? 3 : 12;
  float h = (y1 - top - 12) / (float)(n / 3);
  for (U i = 0; i < n; i++) {
    W name[32];
    U skill = ((U (FAST *)(U, U))0x31d0c0)(man, i);
    int v = rating(man, skill);
    float x = x0 + 28 + w * (float)(i % 3), r = x + w - 36, m = top + h * ((float)(i / 3) + .5f);
    upper(name, (Text)((U (FAST *)(U, U))0x31d0a0)(skill, 0), name + 30);
    if (level == 2) {
      static const Text word[] = {u"POOR", u"AVERAGE", u"GOOD", u"EXCELLENT"};
      U s = step_of(v);
      text(x, m - 74, name, 30, r - x, NORMAL, LEFT);
      text(x, m - 10, word[s], 58, r - x, NOW, LEFT);
      for (U k = 0; k < 4; k++) { float a = x + (r - x + 8) / 4 * (float)k, z = a + (r - x + 8) / 4 - 8; fill(a, m + 44, z, m + 60, k <= s ? steps[s] : 0xff2b2f34, k <= s ? steps[s] : 0xff2b2f34); }
    } else {
      number(r, m - 6, v, 30, NOW, RIGHT);
      text(x, m - 6, name, 21, r - x - 70, NORMAL, LEFT);
      bar(x, r, m + 15, 6, v);
    }
  }
}
static void notes(U man, U level, float x0, float x1, float y0, float y1) {
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 28, x1 - 28, y0 + 34, u"COACH'S NOTES");
  if (!level) { Area a = {x0, y0 + 60, x1, y1}; empty(&a, u"MORE SCOUTING TIME REQUIRED"); return; }
  Text line[3];
  for (U i = 0; i < 3; i++) line[i] = (Text)((U (FAST *)(U, U))0x31d900)(man, i);
  for (U i = 0; i < 2; i++) for (U k = i + 1; k < 3; k++)                    // in the old page's order: the longest first
    if (GAME1(0x30a60, (U)line[k]) > GAME1(0x30a60, (U)line[i])) { Text t = line[i]; line[i] = line[k]; line[k] = t; }
  float h = (y1 - y0 - 70) / 3;
  for (U i = 0; i < 3; i++) {
    float m = y0 + 60 + h * ((float)i + .5f);
    tick(x0 + 28, m - 12, m + 12);
    fitted(x0 + 50, m, line[i], 25, 18, x1 - x0 - 80, NORMAL);
  }
}
void rookie_card(U *menu) {
  U man = MAN, record = man ? GAME1(0x31ce40, man) : 0, level = record ? *(const volatile unsigned short *)(record + 4) : 0;
  Page p = {u"ROOKIE CARD", 0, 0, 0, PAGE_OWN_LIST, u"SCOUTING REPORT", 0, 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, y0 = b.list.y0, y1 = b.list.y1, c1 = x0 + 400, m = c1 + 14;
  prompt(B_B, u"BACK");
  if (!man) { glass(x0, y0, x1, y1, 0, 0); empty(&b.list, u"NO PLAYER"); page_end(); return; }
  W w[48];
  // who he is
  glass(x0, y0, c1, y1, 0, 0);
  float cut = y0 + 390, l = x0 + 24, r = c1 - 20;
  U face = GAME2(0xe7170, 0xe6a3a0, man);
  fill(x0 + 5, y0 + 5, c1 - 5, cut, 0xff14396f, 0xff0c1a30);
  if (face) picture_part(face, (x0 + 5) * 640 / page_w, (c1 - 5) * 640 / page_w, (y0 + 5) * .466667f, cut * .466667f, ~0u, .005f, .995f, .005f, .995f, 20);
  else shield((x0 + c1) / 2, (y0 + cut) / 2, 230);
  fill(x0 + 5, cut, c1 - 5, cut + 4, ESPN_RED, ESPN_RED);
  upper(w, (Text)V(man + 0x10), w + 46);
  fitted(l, cut + 36, w, 25, 18, r - l, NORMAL);
  upper(w, (Text)V(man + 0x14), w + 46);
  fitted(l, cut + 80, w, 44, 26, r - l, NOW);
  text(l, cut + 122, spelled((Text)GAME1(0xe5fc0, man)), 22, r - l, NORMAL, LEFT);
  fill(l, cut + 150, r, cut + 151, 0x50969a9e, 0x50969a9e);
  const volatile unsigned char *raw = (const volatile unsigned char *)man;
  W *e = put_number(w, raw[0x2b] / 12); *e++ = '\''; e = put_number(e, raw[0x2b] % 12); put(e, u"\"");
  text(l, cut + 178, u"HEIGHT", 18, 0, OVER, LEFT); text(l, cut + 212, w, 32, 0, NOW, LEFT);
  float half = (l + r) / 2 + 6;
  put(put_number(w, raw[0x2a] + 150), u" LBS");
  text(half, cut + 178, u"WEIGHT", 18, 0, OVER, LEFT); text(half, cut + 212, w, 32, r - half, NOW, LEFT);
  text(l, cut + 256, u"COLLEGE", 18, 0, OVER, LEFT);
  upper(w, (Text)V(V(man)), w + 46);
  fitted(l, cut + 290, w, 30, 19, r - l, NOW);
  // what the scouts have
  float a1 = y0 + 176, s1 = y1 - 214;
  combine(man, m, x1, y0, a1);
  skills(man, level, m, x1, a1 + 14, s1 - 14);
  notes(man, level, m, x1, s1, y1);
  float sx = x1 - 28 - 3 * 46;
  text(sx - 14, y0 + 34, u"SCOUTED", 18, 0, OVER, RIGHT);
  for (U i = 0; i < 3; i++) fill(sx + 46 * (float)i, y0 + 27, sx + 46 * (float)i + 38, y0 + 41, i < level ? NOW : 0xff2b2f34, i < level ? NOW : 0xff2b2f34);
  page_end();
}
