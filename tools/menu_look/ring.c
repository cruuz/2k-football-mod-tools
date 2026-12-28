// The rating as a ring (menu.h, rating_ring). Clockwise from 12 o'clock as far as the rating: 63 = 63 % of the circle, 99 closed.
// Colour by rating, brighter where it starts, white where it ends. What an injury takes from him today stands faint behind that.
// No picture, no state, five draw calls. The soft edge is one point of the console's picture: the colour runs out there, no steps.
#include "menu.h"
extern void strip(U *);
typedef struct { float x, y; } Turn;                         // sine and cosine, 0 = 12 o'clock
#define SOFT  1.1f                                           // half of the soft edge
static void turn(float part, Turn *t) { __asm__("fsincos" : "=t"(t->y), "=u"(t->x) : "0"(part * 6.2831853f)); }     // three a ring
static void onward(Turn *t, const Turn *d) { float x = t->x * d->y + t->y * d->x; t->y = t->y * d->y - t->x * d->x; t->x = x; }
static void corner(const float *middle, float x, float y, U colour) {
  float p[] = {(middle[0] + x) * (640.f / page_w), (middle[1] - y) * (448.f / 960), middle[2], 1};
  ((void (FAST *)(U))0x2cbe0)(colour);
  ((void (FAST *)(float *))0x2ca70)(p);
}
static void end(void) { ((void (*)(void))0x2ca00)(); }
static U between(U a, U b, float t) {
  int n = t <= 0 ? 0 : t >= 1 ? 256 : (int)(t * 256);
  return (((a & 0xff00ff) * (256 - n) + (b & 0xff00ff) * n) >> 8 & 0xff00ff) | (((a & 0xff00) * (256 - n) + (b & 0xff00) * n) >> 8 & 0xff00);
}
static void disc(const float *middle, float r, int n, U colour) {       // one strip from left to right, 2 * n corners
  U mat[40];
  Turn t = {-1, 0}, d;
  turn(.5f / n, &d);
  strip(mat);
  for (int i = 0; i <= n; i++, onward(&t, &d)) {
    corner(middle, t.x * r, t.y * r, colour);
    if (i && i < n) corner(middle, t.x * r, -t.y * r, colour);
  }
  end();
}
void dot(float x, float y, float radius, U colour) {          // a round spot (eleven.c), in the level of in_front()
  static const float depth[] = {30, 14, 6, 6};
  U level = in_front(0);
  in_front(level);
  float at[] = {x, y, depth[level & 3]};
  disc(at, radius, 14, lift(colour));
}
void rating_ring(float x, float y, float radius, int rating, int second) {
  static const struct { int from; U colour; } s[] = {{0, 0xff7a1a}, {40, 0xff941c}, {58, 0xffcf1a}, {79, 0xffe516}, {82, 0xe4f616}, {88, 0xc4f41a}, {99, 0x6fee22}};
  static const float cap[] = {0, .38268f, .70711f, .92388f, 1}, depth[] = {30, 14, 6, 6};     // depth: surface_at of core.c, as fill()
  U level = in_front(0), mat[40];
  in_front(level);
  W b[8];
  float at[] = {x, y, depth[level & 3]}, half = radius * .098f, middle = radius - half;
  int worth = rating < 0 ? 0 : rating > 99 ? 99 : rating, less = second >= 0 && second < worth, i = 5, n = 20 + (int)(radius * .22f);
  float until = worth == 99 ? less ? .97f : 1 : worth * .01f, today = less ? second * .01f : until;
  while (i && worth < s[i].from) i--;
  U colour = between(s[i].colour, s[i + 1].colour, (float)(worth - s[i].from) / (s[i + 1].from - s[i].from));
  disc(at, radius + 2, n / 2, lift(0xff25272b));
  disc(at, radius - 2 * half + .5f, n / 2, lift(0xff0c0c0e));
  if (worth) {
    int k = (int)(until * n) + 1;
    struct { float x, y, half; U colour; } way[50], *w = way;       // the ring's middle line, from the end back to 12 o'clock:
    Turn t, d;                                               // so the start lies over the end at 99
    turn(until, &t);
    turn(until / k, &d);
    d.x = -d.x;
    for (i = k + 4; i >= -4; i--, w++) {                     // four steps more at each end: round, straight on in the ring's way
      int past = i < 0 ? -i : i > k ? i - k : 0;
      float p = until * (i < 0 ? 0 : i > k ? k : i) / k, out = cap[past] * half * (i < 0 ? -1 : 1) / middle;
      U c = p > today + .001f ? colour | 0x58000000
                              : between(between(colour, 0xfff20c, .6f - 1.5f * p), 0xfcfcfc, 3.6f * (p / (today + .001f) - .72f)) | 0xff000000;
      w->x = t.x; w->y = t.y;
      w->half = cap[4 - past] * half;
      w->colour = lift(past == 4 ? c & 0xffffff : c);
      if (past && (i < 0 || until < 1)) w->x += t.y * out, w->y -= t.x * out;
      if (i > 0 && i <= k) onward(&t, &d);
    }
    for (int band = 0; band < 3; band++) {                   // soft inside, full, soft outside
      strip(mat);
      for (i = 0; i < k + 9; i++) {
        const float h = way[i].half, soft = h < SOFT ? h : SOFT;
        float in = band == 0 ? -h - SOFT : band == 1 ? soft - h : h - soft, far = band == 0 ? soft - h : band == 1 ? h - soft : h + SOFT;
        U c = way[i].colour;
        in += middle; far += middle;
        corner(at, way[i].x * in, way[i].y * in, band ? c : c & 0xffffff);
        corner(at, way[i].x * far, way[i].y * far, band == 2 ? c & 0xffffff : c);
      }
      end();
    }
  }
  text(x, y - radius * .49f, u"OVR", radius * .23f, 0, NORMAL, MIDDLE);
  put_number(b, rating);
  text(x, y + radius * .07f, b, radius * .66f, radius * 1.34f, NOW, MIDDLE);
}
// The same for another program: the menus' one draws, from its own words. level = the caller's in_front().
void ring_for(float x, float y, float radius, int rating, int second, U level) {
  level = in_front(level);
  rating_ring(x, y, radius, rating, second);
  in_front(level);
}
