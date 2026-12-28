// Credits (0x583950). The game chooses which rows stand together, fades them in and out and leaves at the end (0x166E80); every
// row and every name is the disc's own.
#include "rest.h"
typedef struct { U kind; Text left, right; } Line;       // 1 title, 2 job and name, 3 line in the middle, 4 below a name, 5 space, 6 end of a sheet
#define ALL   (*(const volatile U *)V(0xbdb76c))
#define LINES ((const volatile Line *)(V(0xbdb76c) + 4))
#define FIRST V(0xbdb78c)
#define LAST  V(0xbdb790)
#define FADE  (*(volatile float *)0xbdb788)
static U clear(U c, U a) { return (c & 0xffffff) | a << 24; }
static U is(Text s) { return s && *s; }
static U same(Text a, Text b) { while (*a && *a == *b) a++, b++; return *a == *b; }
void credits(U *menu) {
  Page p = {u"CREDITS", 0, 0, 0, PAGE_OWN_LIST, u"ESPN NFL 2K5", 0, 0};
  Body o = page(menu, &p);
  Area *a = &o.list;
  float mid = (a->x0 + a->x1) / 2, high = 0, y, fade = FADE;
  U n = V(0xbdb76c) ? ALL : 0, first = FIRST, last = LAST;
  if (last > n) last = n;
  glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
  if (n) fill(a->x0 + 24, a->y1 - 26, a->x0 + 24 + (a->x1 - a->x0 - 48), a->y1 - 23, RULE, RULE), fill(a->x0 + 24, a->y1 - 26, a->x0 + 24 + (a->x1 - a->x0 - 48) * (float)last / (float)n, a->y1 - 23, ESPN_RED, ESPN_RED);
  while (first < last && LINES[first].kind > 4) first++;
  while (last > first && LINES[last - 1].kind > 4) last--;
  for (U i = first; i < last; i++) high += LINES[i].kind == 5 ? .5f : LINES[i].kind == 1 ? 1.7f : LINES[i].kind == 6 ? 0 : 1;
  float room = a->y1 - a->y0 - 70, pitch = high > 0 ? room / high : 0;
  if (pitch > 48) pitch = 48;
  float h = pitch * .56f;
  if (h > 25) h = 25;
  U alpha = fade <= 0 ? 0 : fade >= 1 ? 255 : (U)(fade * 255);
  y = a->y0 + 22 + (room - high * pitch) / 2;
  for (U i = first; i < last; i++) {
    const volatile Line *q = LINES + i;
    W s[80];
    float step = pitch, m = y + pitch / 2;
    if (q->kind == 1) { upper(s, q->left, s + 76); step = pitch * 1.7f; text(mid, y + step / 2, s, 40, a->x1 - a->x0 - 80, clear(NOW, alpha), MIDDLE); }
    else if (q->kind == 3) {
      upper(s, q->left, s + 76);
      U head = i == first || LINES[i - 1].kind == 5;       // the first line of a block: the song, the company
      text(mid, m, s, h, a->x1 - a->x0 - 80, clear(head ? NOW : NORMAL, alpha), MIDDLE);
    } else if (q->kind == 2 || q->kind == 4) {
      U sub = q->kind == 4;
      if (is(q->left) && (i == first || !same(q->left, LINES[i - 1].left))) { upper(s, q->left, s + 76); text(mid - 24, m, s, h * .84f, 700, clear(OVER, alpha), RIGHT); }
      if (is(q->right)) { upper(s, q->right, s + 76); text(mid + 24, sub ? m - pitch * .1f : m, s, sub ? h * .84f : h, 700, clear(sub ? OVER : NOW, alpha), LEFT); }
    } else step = q->kind == 5 ? pitch * .5f : 0;
    y += step;
  }
  prompt(B_B, u"BACK");
  page_end();
}
