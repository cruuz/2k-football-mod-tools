// The on-screen keyboard of all 17 places that ask for a name. Stands in for the game's drawing (0x249F20); keys, order,
// neighbours, shift, sounds and the real USB keyboard stay the game's own.
#include "create.h"
#define KEYS 0xac4e58u                        // 0x28 a key: left, right, up, down, x, y, seconds since it was hit, -, small, large
#define LONGEST V(0xac5938)
#define UP 246.f                              // upper edge of the sheet
// Widths in halves of a letter key; the rows fill the same width.
static const unsigned char wide[54] = {
  3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3,
  4, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4,
  6, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4,
  6, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 6};
static const unsigned char row_start[] = {0, 15, 29, 42, 54};
static float seconds(U key) { return *(volatile float *)(KEYS + 40 * key + 24); }
static Text special(U k) {
  switch (k) {
    case 0: return u"CANCEL"; case 14: return u"DELETE"; case 15: return u"CLEAR ALL"; case 29: return u"CAPS LOCK";
    case 28: return u"FINISH"; case 42: return u"SHIFT"; case 53: return u"SPACE";
  }
  return 0;
}
// The field's own list of letters (0xAC593C, none = everything): the game takes no other key. As the game does, a key whose
// large sign is not allowed gives its small one.
static U takes(Text s) {
  Text all = (Text)V(0xac593c);
  if (!all) return 1;
  while (*all && *all != *s) all++;
  return *s && *all == *s;
}
// Like text(), but capitals and small letters as they are typed: a name keeps them.
typedef struct { float x, y, z; } Point;
typedef struct { float scale, max; U color, align, slot; float width; U keep_case; float center; } Style;
extern float write_label(const Point *, Text, const Style *);
static float typed(float x, float y, Text s, float h, float room, U colour, U align) {
  Point p = {x * SX, y * SY, 20};
  Style st = {h / 20 * SY, room * SX, colour, align, 7, .78f * SX / SY, 1, 17};
  return s && *s ? write_label(&p, s, &st) / SX : 0;
}
static float say(float x, U slot, Text s) {
  button(slot, x, 915, 30);
  x += slot == B_TRIGGERS ? 70 : 38;
  return x + text(x, 915, s, 22, 0, NORMAL, LEFT) + 40;
}
// The live man of a creator page and that page's letters lie closer than any surface. The keyboard comes last, so the depth
// starts anew for it: the game's own clearing (0x280C0) with depth and stencil only, the picture stays.
static void on_top(void) {
  U target = V(0xa6aa6c) ? V(V(0xa6aa6c)) : 0;
  ((void (FAST *)(U, U, U, U, U, U, U, U, U))0x330b0)(target, 0, 0, V(0xa6aa50), V(0xa6aa54), 0, 0xffffff, 0, 3);
}
void keyboard(void) {
  on_top();
  room_state.typing = 1;                        // MyCareer's page behind reads the pad itself: it holds still until the next picture without a keyboard
  U at = V(0xac5720), n = V(0xac572c), caps = seconds(29) > 0, shift = caps != (seconds(42) > 0);
  float l = 100, r = page_w - 100;
  whole_picture();
  fill(0, 98, page_w, UP + 4, 0x60000000, 0x60000000);
  fill(0, UP + 4, page_w, 960, 0xff0b0c0e, 0xff08080a);      // a clean edge below the row that is being typed
  fill(0, UP + 4, page_w, UP + 6, 0x60c8ccd2, 0x60c8ccd2);
  glass(72, UP + 20, page_w - 72, UP + 154, 0, 0);
  // What is asked, what is written, how much room is left.
  Text s = V(0xac5944) == 1 ? (Text)0xac5738 : (Text)V(0xac5730);
  text(l, UP + 52, V(0xac5940) ? (Text)V(0xac5940) : u"NAME", 22, 700, OVER, LEFT);
  W left[40];
  put_number(put(put_number(left, n), u" OF "), LONGEST);
  text(r, UP + 52, left, 22, 0, n >= LONGEST ? NOW : OVER, RIGHT);
  float end = l + typed(l, UP + 107, s, 50, r - l - 20, NOW, LEFT) + 8;
  if (!((int)(*(volatile float *)0xac5724 * 2) & 1)) fill(end, UP + 79, end + 4, UP + 135, NOW, NOW);
  float y = UP + 166, high = 117;
  l = 72; r = page_w - 72;
  for (U line = 0; line < 4; line++, y += high) {
    U all = 0;
    for (U k = row_start[line]; k < row_start[line + 1]; k++) all += wide[k];
    float x = l, unit = (r - l) / all;
    for (U k = row_start[line]; k < row_start[line + 1]; k++) {
      float w = unit * wide[k];
      // Keys 28 and 41 are the two halves of one tall key, as on the old picture: both finish.
      float low = k == 28 ? y + 2 * high : y + high;
      U on = k == at || (k == 28 && at == 41), lit = (k == 29 && caps) || (k == 42 && seconds(42) > 0);
      Text name = special(k);
      if (k != 41) {
        U dead = 0;
        if (!name) {
          Text small = (Text)V(KEYS + 40 * k + 28);
          name = (Text)V(KEYS + 40 * k + (shift ? 32 : 28));
          if (!takes(name)) { if (takes(small)) name = small; else dead = 1; }
        } else if (k == 53) dead = !takes(u" ");
        if (on || seconds(k) > 0) plate(x + 3, y + 3, x + w - 3, low - 3, 6, on ? PAPER : 0xff59616b);
        else plate(x + 3, y + 3, x + w - 3, low - 3, 6, dead ? 0xff141619 : special(k) ? 0xff1b1e22 : 0xff2a2e34);
        U small = special(k) != 0;
        (small ? text : typed)(x + w / 2, (y + low) / 2, name, small ? 20 : 32, w - 16, dead ? on ? 0xff8a8f96 : 0xff4a4f56 : on ? INK : small ? NORMAL : NOW, MIDDLE);
        if (lit) fill(x + 14, y + high - 12, x + w - 14, y + high - 8, ESPN_RED, ESPN_RED);
      }
      x += w;
    }
  }
  float x = 100;
  fill(0, 890, page_w, 960, 0xff242527, 0xff0d0d0e);
  fill(0, 890, page_w, 892, 0x60c8ccd2, 0x60c8ccd2);
  x = say(x, B_A, u"TYPE"); x = say(x, B_Y, u"DELETE"); x = say(x, B_TRIGGERS, u"SHIFT"); x = say(x, B_START, u"FINISH");
  say(x, B_B, u"CANCEL");
  usual_camera();
}
