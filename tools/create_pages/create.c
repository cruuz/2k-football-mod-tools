// One drawer for every page that makes or changes a player: list on the left, the live player on his own card on the right.
#include "create.h"
extern void crest(U, float, float, float, float, U);
extern void strip(U *);
#define EDGE 72.f                                        // the glass of the choices: 72 to 1000, his own card right of it
#define SPLIT 1000.f
#define RIGHT_X (SPLIT - 24)
const Area create_player = {1016, 110, 1634, 880};
#define SOFT  NORMAL
#define FAINT OVER                                       // small words one has to read

// ---- club, and the hero's side ------------------------------------------------------------------------------------
// The whole mark, 256 points wide, from logos.iff, which is open in all menus. It comes from the disc: nothing until then.
void big_mark(Text number, float x, float y, float size, U tint) {
  W name[16];
  put(put(put(name, u"logo_"), number), u"_0");
  U t = ((U (FAST *)(U, U, Text))0x449e0)(0xe6bfb8, 0x52545854, name);
  if (t) crest(t, (x - size / 2) * SX, (x + size / 2) * SX, (y - size / 2) * SY, (y + size / 2) * SY, tint);
}
static U shade(U c, U n, U opacity) {                    // n of 256 of a colour
  U v = opacity << 24;
  for (int i = 0; i < 24; i += 8) v |= ((c >> i & 255) * n >> 8) << i;
  return v;
}
// The hero's card: the scorebar's glass with the club's light at both ends, large. The whole mark stands behind him, the
// holder hangs from the top edge, the capsule stands in the lower corner, where nobody's legs are.
void hero_card(U team, float mark_size, Text held, Text white) {
  const Area *c = &create_player;
  U wing = team ? wall_colour(team) : ESPN_RED;
  float x = (c->x0 + c->x1) / 2, y = (c->y0 + c->y1) / 2;
  glass(c->x0, c->y0, c->x1, c->y1, wing, wing);
  fill(c->x0 + 3, c->y0 + 3, c->x1 - 3, c->y1 - 3, shade(wing, 150, 0x70), shade(wing, 70, 0x50));
  if (team && V(team + 0x10c)) big_mark((Text)V(team + 0x10c), x, y + 10, mark_size, mark_size < 520 ? ~0u : 0xffb4b4b4);
  U was = in_front(2);                                   // the mark behind him reaches down to the capsule
  if (held) holder(x, c->y0, text_width(held, 24) + 60, 46, team, held, 24);
  if (white) capsule(c->x0 + 40 + text_width(white, 26) / 2, c->y1 - 44, text_width(white, 26) + 44, 50, white, 26);
  in_front(was);
}
// Page with the choices on the left. A club's sign stands in the title bar as on every club page.
Body choices(U *menu, Text title, Text sub, U team) {
  Page p = {title, team, 0, 0, PAGE_STRIP | (team ? 0 : PAGE_RED), sub, SPLIT, 0};
  Body b = page(menu, &p);
  if (team && V(team + 0x10c)) big_mark((Text)V(team + 0x10c), 134, 49, 84, ~0u);   // logo() finds it only in MyNFL
  return b;
}
void tabs(const View *v) {
  float width = 0, x = 100, x1 = RIGHT_X, m = 138, h = v->triggers ? 19 : 22;
  fill(EDGE + 8, 164, (v->wide ? page_w - EDGE : SPLIT) - 8, 166, RULE, RULE);
  if (v->triggers) { button(B_LT, x - 6, m, 28); button(B_RT, x1 - 24, m, 28); x += 38; x1 -= 44; }
  for (U i = 0; i < v->tab_count; i++) width += text_width(v->tabs[i], h);
  float gap = v->triggers ? (x1 - x - width) / (v->tab_count - 1) : 48;
  for (U i = 0; i < v->tab_count; i++) {
    float w = text(x, m, v->tabs[i], h, 0, i == v->tab ? NOW : !v->triggers && i > v->tab ? OVER : NORMAL, LEFT);
    if (i == v->tab) fill(x, 162, x + w, 167, ESPN_RED, ESPN_RED);
    x += w + gap;
  }
}
// Who he is, as on his card: the family name large, the overall at the right end.
void who(const View *v, float y) {
  float r = RIGHT_X, big = 0;
  if (v->overall) {
    big = number(r, y + 46, v->overall, 88, NOW, RIGHT);
    text(r - big - 14, y + 74, u"OVERALL", 18, 0, FAINT, RIGHT);
    big += text_width(u"OVERALL", 18) + 44;
  }
  text(100, y + 5, v->first, 24, 420, SOFT, LEFT);
  text(100, y + 54, v->last, 56, r - big - 96, NOW, LEFT);
  if (v->facts) text(100, y + 103, v->facts, 21, r - big - 96, SOFT, LEFT);
}
static void lines(const View *v, float x0, float x1, float top, float bottom) {
  U notes = 0, per = v->columns > 1 ? (v->count + 1) / 2 : v->count;
  for (U i = 0; i < v->count; i++) notes |= v->lines[i].note != 0;
  U few = per < 11, big = per < 10 && bottom - top > 600;
  float high = notes ? 78 : v->columns > 1 ? 47 : big ? 74 : few ? 62 : 48, letters = notes ? 26 : v->columns > 1 ? 21 : big ? 30 : few ? 26 : 24;
  if (high * per > bottom - top) high = (bottom - top) / per;
  for (U i = 0; i < v->count; i++) {
    const Line *l = v->lines + i;
    U on = i == v->cursor && l->off != 1, soft = l->off == 2;
    float wide = v->columns > 1 ? (x1 - x0) / 2 : x1 - x0, a = x0 + (i / per) * wide, y = top + (i % per) * high, m = y + high / 2;
    Row r = row(a, a + wide - (v->columns > 1 ? 8 : 0), y, y + high, l->off == 1 ? ROW_DONE : ROW_COMING, on);
    if (on) tick(a + 13, y + 9, y + high - 9);
    float right = a + wide - 32, value = 0;
    if (l->value) {
      if (on && v->choose) { arrow(right + 4, m, 1, 0, INK); right -= 20; }
      value = text(right, m, l->value, letters, wide * .5f, on ? INK : l->off == 1 ? FAINT : soft ? SOFT : NOW, RIGHT);
      if (on && v->choose) arrow(right - value - 18, m, -1, 0, INK);
      value += 50;
    }
    text(a + 28, l->note ? m - 14 : m, l->name, letters, wide - 56 - value, on ? r.text : soft || l->off ? FAINT : SOFT, LEFT);
    if (l->note) text(a + 28, m + 17, l->note, 18, wide - 56 - value, on ? r.soft : FAINT, LEFT);
  }
}
// What the chosen type is good at: the number large, eight ratings with a thin bar, strengths bright, weak spots dim.
static void ratings(const View *v, float x0, float x1, float top) {
  text(x0, top + 14, u"OVERALL", 20, 0, FAINT, LEFT);
  number(x0, top + 74, v->overall, 74, NOW, LEFT);
  if (v->body) text(x1, top + 14, v->body, 20, 0, SOFT, RIGHT);
  float y = top + 156;
  for (U i = 0; i < v->rate_count; i++, y += 58) {
    const Rate *r = v->rates + i;
    U c = r->mark > 0 ? NOW : r->mark < 0 ? FAINT : SOFT;
    text(x0, y, r->name, 20, x1 - x0 - 60, c, LEFT);
    number(x1, y, r->value, 24, c, RIGHT);
    fill(x0, y + 20, x1, y + 24, RULE, RULE);
    fill(x0, y + 20, x0 + (x1 - x0) * r->value / 100, y + 24, r->mark > 0 ? ESPN_RED : c, r->mark > 0 ? ESPN_RED : c);
  }
}
static void others(const View *v, float x0, float x1, float top) {
  heading(x0, x1, top + 14, v->other_head);
  for (U i = 0; i < v->other_count; i++) {
    text(x0, top + 64 + 78 * i, v->others[i], 24, x1 - x0, SOFT, LEFT);
    if (v->other_notes) text(x0, top + 94 + 78 * i, v->other_notes[i], 18, x1 - x0, FAINT, LEFT);
  }
}
#define ACROSS 5                                         // as the creator's own cursor walks: down = five faces on
static void faces(const View *v, float x0, float x1, float top, float bottom) {
  float w = (x1 - x0 - 24) / v->filter_count;
  for (U i = 0; i < v->filter_count; i++) {
    float x = x0 + 12 + w * i;
    U on = i == v->filter_at;
    if (on) plate(x, top, x + w - 6, top + 66, 4, PAPER);
    text(x + 14, top + 18, v->filters[i].name, 18, 0, on ? 0xff555a62 : FAINT, LEFT);
    text(x + 14, top + 46, v->filters[i].value, 24, w - 34, on ? INK : SOFT, LEFT);
  }
  float y0 = top + 82, size = (x1 - x0 - 24) / ACROSS;
  U rows = (U)((bottom - y0) / size), first = v->face / ACROSS;
  first = first ? first - 1 : 0;
  if (first && (first + rows) * ACROSS >= v->faces + ACROSS) first--;
  for (U i = 0; i < rows * ACROSS && first * ACROSS + i < v->faces; i++) {
    U n = first * ACROSS + i, on = v->filter_at >= v->filter_count && n == v->face;
    float x = x0 + 12 + size * (i % ACROSS), y = y0 + size * (i / ACROSS);
    if (on) plate(x, y, x + size, y + size, 6, PAPER);
    fill(x + 6, y + 6, x + size - 6, y + size - 6, on ? 0xff9aa3ad : 0x70000000, on ? 0xff59636e : 0x40000000);
    U t = v->face_picture(n);
    if (t) crest(t, (x + 6) * SX, (x + size - 6) * SX, (y + 6) * SY, (y + size - 6) * SY, on ? ~0u : 0xffc8c8c8);
  }
}
void create_page(U *menu, const View *v) {
  U split = v->rate_count || v->other_count;
  Body b = choices(menu, v->title, v->sub, v->team);
  hero_card(v->team, 640, v->held, v->white);
  tabs(v);
  b.strip.x0 = 100;
  float top = 176, bottom = b.strip.y0 - 6;
  if (v->last) { who(v, top + 12); top += 146; }
  if (v->faces || v->filter_count) faces(v, EDGE, SPLIT, top, bottom);
  else lines(v, EDGE, split ? 590 : SPLIT, top, bottom);
  if (v->rate_count) ratings(v, 632, RIGHT_X, top + 6);
  if (v->other_count) others(v, 632, RIGHT_X, top + 6);
  if (v->hint) hint(&b, v->hint);
}
