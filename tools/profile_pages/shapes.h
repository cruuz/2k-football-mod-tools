// Shapes the profile pages add to the look: triangles, lines on any slant, bars that say a share. Colours go through lift().
#pragma once
#include "../menu_look/menu.h"
typedef struct { float x, y; } At;
// A section's heading like the core's, in the ordinary light gray: the dim one was hard to read on the black glass.
__attribute__((unused)) static void section(float x0, float x1, float y, Text s) { tick(x0, y - 11, y + 11); text(x0 + 18, y, s, 20, x1 - x0 - 18, NORMAL, LEFT); }
extern void strip(U *);
static void at(At p, U c) {
  float v[] = {p.x * (640.f / page_w), p.y * (448.f / 960), 30, 1};
  ((void (FAST *)(U))0x2cbe0)(lift(c));
  ((void (FAST *)(float *))0x2ca70)(v);
}
static void four(At a, At b, At c, At d, U ca, U cb, U cc, U cd) {      // a strip: a b c, b c d
  U mat[40];
  strip(mat);
  at(a, ca); at(b, cb); at(c, cc); at(d, cd);
  ((void (*)(void))0x2ca00)();
}
static float root(float v) { __asm__("fsqrt" : "+t"(v)); return v; }
__attribute__((unused)) static void line(At a, At b, float wide, U c) {
  float dx = b.x - a.x, dy = b.y - a.y, k = root(dx * dx + dy * dy);
  if (k < 1) return;
  k = wide / 2 / k;
  At n = {-dy * k, dx * k};
  four((At){a.x + n.x, a.y + n.y}, (At){a.x - n.x, a.y - n.y}, (At){b.x + n.x, b.y + n.y}, (At){b.x - n.x, b.y - n.y}, c, c, c, c);
}
static float inside(float v, float low, float high) { return v < low ? low : v > high ? high : v; }
// A bar that says a share of the whole: dark channel, light part.
__attribute__((unused)) static void meter(float x0, float x1, float y, float h, float part, U c) {
  fill(x0, y - h / 2, x1, y + h / 2, 0x40000000, 0x40000000);
  fill(x0, y + h / 2 - 1, x1, y + h / 2, 0x20ffffff, 0x20ffffff);
  part = inside(part, 0, 1);
  if (part > 0) fill(x0, y - h / 2, x0 + (x1 - x0) * part, y + h / 2, c, c);
}
// The words in lines no wider than `room`; returns how many. The last line takes what is left and gets narrower.
__attribute__((unused)) static int lines(float x, float y, float step, Text s, int end, float h, float room, U colour, int most) {
  W line[128];
  int n = 0, i = 0;
  while (i < end && n < most) {
    int from, k = 0, good = 0;
    while (i < end && (s[i] == ' ' || s[i] == '\n')) i++;
    from = i;
    while (from + k < end && k < 127 && s[from + k] != '\n') {
      line[k] = s[from + k];
      line[++k] = 0;
      if (n + 1 < most && text_width(line, h) > room) break;
      if (from + k == end || s[from + k] == ' ' || s[from + k] == '\n') good = k;
    }
    if (!good) good = k;                         // a single word longer than the line
    if (!good) break;
    line[good] = 0;
    if (colour) text(x, y + step * n, line, h, room, colour, LEFT);      // 0 = only count them
    i = from + good;
    n++;
  }
  return n;
}
