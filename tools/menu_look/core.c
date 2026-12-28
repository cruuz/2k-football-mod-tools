// The full screen menus' shared pieces. Interface and measures: menu.h.
#include "menu.h"
#include "../ui_look/band_colors.h"
#include "espn_mark.h"
#include "bar_colors.h"

typedef struct { float x, y, z; } Point;
typedef struct { float scale, max; U color, align, slot; float width; U keep_case; float center; } Style;
extern float game_label(const Point *, Text, const Style *);
extern float game_width(Text);
float write_label(const Point *, Text, const Style *), raw_width(Text);
extern void strip(U *);

// Our own writable words. The build gives them a data allocation; nothing of the game's memory is used.
typedef struct { U shown, frame, *menu, tint; Page page; Text own[19]; U front; } State;
State state;
#ifdef TWO_CLUBS                 // a page before a game: its left end in the visitor's light, its right end in the home club's (0 = as ever)
U two_clubs[2];
#define FAR_END(own) (two_clubs[1] ? two_clubs[1] : (own))
#else
#define FAR_END(own) (own)
#endif

const float page_w = 1706;
const Area title_area = {0, 0, 1706, 100}, foot_area = {0, 846, 1706, 900}, ticker_area = {0, 900, 1706, 960};
#define SAFE 96.f
#define BAR 846.f

#define SX (640.f / page_w)
#define SY (448.f / 960)      // the menus' camera shows 448 lines, not 480 (seen in the running game 12/24)
// The picture on the screen starts black at 19 and rises by 1.08 (measured in the running game 12/24 against known
// colours). Every colour of the look goes through here, so that the sheet's values are what one sees.
U lift(U c) {
  return (c & 0xff000000) | (((c & 0xff00ff) * 237 >> 8 & 0xff00ff) + ((c >> 8 & 0xff) * 237 & 0xff00) + 0x131313);
}
// Depth. The console tests it, so a surface never covers letters that are already there; what has to cover goes one level up.
// 0 = page, 1 = page over what the game has drawn of an old one, 2 = signs and windows over a finished page.
static const float surface_at[] = {30, 14, 6, 3}, letters_at[] = {20, 10, 4, 2};   // the menu camera sees 1 to 1000
static void vertex(float x, float y, U c) {
  float p[] = {x * SX, y * SY, surface_at[state.front & 3], 1};
  ((void (FAST *)(U))0x2cbe0)(lift(c));
  ((void (FAST *)(float *))0x2ca70)(p);
}
static void end(void) { ((void (*)(void))0x2ca00)(); }
#ifdef DRAFT_NAV                            // only the program that holds the draft pages (../mynfl_pages/phone.c)
extern U draft_nav;                         // 1 while one of the pages the right stick leads to is being drawn
extern void draft_row(float);
#endif

// ---- letters ---------------------------------------------------------------------------------------------------------
// The game draws every letter as a draw call of its own; a page of ours has six hundred of them, and that was what made the
// menus slow. Here a whole text is ONE call, corner for corner where the game puts it: the pen stands on whole points of the
// font's picture, a letter's place and its piece of the picture are the font's own records (0x46420). Texts with one of the
// game's signs in them ('|') or with a letter the font does not have take the game's way.
typedef struct { U step, unused[3]; float corner[4][4], u0, v0, u1, v1; } Glyph;
typedef struct { unsigned short first, last; const Glyph *glyph; } Glyphs;
typedef struct { unsigned short first, last; U ranges; const Glyphs *range; U space, line; } Font;
static const Glyph *glyph(const Font *f, U c) {
  for (U i = 0; i < f->ranges; i++) if (c >= f->range[i].first && c <= f->range[i].last) return &f->range[i].glyph[c - f->range[i].first];
  return 0;
}
// Letters are raised to capitals here, for every page of ours. The one exception (user, 12/24): the modes are spelled MyNFL,
// MyCareer and MyPlayer everywhere, however an area or the game's own words write them.
static const char *own_name(Text s) {      // the exact spelling if s begins with one of the three names, else 0
  static const char *const name[] = {"MyNFL", "MyCareer", "MyPlayer"};
  if ((s[0] | 32) != 'm' || (s[1] | 32) != 'y') return 0;
  for (U i = 0; i < 3; i++) {
    const char *n = name[i];
    Text c = s;
    while (*n && (*c | 32) == (*n | 32)) n++, c++;
    if (!*n) return name[i];
  }
  return 0;
}
float write_label(const Point *at, Text s, const Style *st) {
  const Font *f = (const Font *)V(0xa90ecc + 4 * st->slot);
  const Glyph *g[128];
  const char *exact = 0;
  int n = 0, wide = 0;
  if (!f || st->slot > 11) return game_label(at, s, st);
  for (; s[n]; n++) {
    U c = s[n];
    if (!st->keep_case) {
      if (!exact || !*exact) exact = own_name(s + n);
      if (exact) c = *exact++; else if (c - 'a' < 26) c -= 32;
    }
    if (n == 127 || c == '|') return game_label(at, s, st);
    if (c == ' ') { g[n] = 0; wide += f->space; continue; }
    if (!(g[n] = glyph(f, c))) return game_label(at, s, st);
    wide += g[n]->step;
  }
  float sy = st->scale, sx = sy * st->width, w = wide * sx;
  if (!n || !wide) return 0;
  if (w > st->max) { w = st->max; sx = w / wide; }
  int x = st->align == RIGHT ? -2 * wide : st->align == MIDDLE ? -wide : 0;   // in halves; the game cuts them off towards 0
  float top = at->y - sy * st->center, o[] = {0, 0, at->z, 1};
  ((void (FAST *)(U, U, U, U, U))0x2d2a0)(0, 0, 8, (U)f + 0x40, 0);
  ((void (FAST *)(U))0x2cbe0)(st->color);
  for (int i = 0; i < n; i++) {
    const Glyph *a = g[i];
    if (!a) { x += 2 * f->space; continue; }
    float left = at->x + (x / 2) * sx;
    x += 2 * a->step;
    const U *uv = (const U *)&a->u0;                                          // u0 v0 u1 v1, handed on as they are
#define CORNER(c, u, v) o[0] = left + a->corner[c][0] * sx; o[1] = top + a->corner[c][1] * sy; \
    ((void (FAST *)(U, U, U, U))0x2cb90)(0, 0, uv[u], uv[v]); ((void (FAST *)(float *))0x2ca70)(o)
    CORNER(0, 0, 1); CORNER(1, 2, 1); CORNER(3, 2, 3); CORNER(2, 0, 3);       // round the letter
  }
  end();
  return w;
}
float raw_width(Text s) {                          // at scale 1, font 7
  const Font *f = (const Font *)V(0xa90ecc + 28);
  int wide = 0;
  for (Text c = s; f && *c; c++) {
    const Glyph *g = *c == ' ' || *c == '|' ? 0 : glyph(f, *c);
    if (!g && *c != ' ') return game_width(s);
    wide += g ? g->step : f->space;
  }
  return wide;
}
extern void picture_part(U, float, float, float, float, U, float, float, float, float, float);   // ... tint, u0 u1 v0 v1 of the picture, depth
static void crest_part(U t, float x0, float x1, float y0, float y1, U tint, float u0, float u1, float v0, float v1) {
  picture_part(t, x0, x1, y0, y1, tint, u0, u1, v0, v1, letters_at[state.front & 3]);
}
void crest(U t, float x0, float x1, float y0, float y1, U tint) { crest_part(t, x0, x1, y0, y1, tint, 0, 1, 0, 1); }

static void quad(float x0, float y0, float x1, float y1, U tl, U tr, U bl, U br) {
  U mat[40];
  strip(mat);
  vertex(x0, y0, tl); vertex(x1, y0, tr); vertex(x0, y1, bl); vertex(x1, y1, br);
  end();
}
void fill(float x0, float y0, float x1, float y1, U top, U bottom) { quad(x0, y0, x1, y1, top, top, bottom, bottom); }
void rule(float x0, float x1, float y) { fill(x0, y, x1, y + 1, 0x12ffffff, 0x12ffffff); }
void slope(float x0, float x1, float y0, float y1, U tl, U tr, U bl, U br) {
  U mat[40];
  float up = .42f * (y1 - y0);
  strip(mat);
  vertex(x0 + up, y0, tl); vertex(x1 + up, y0, tr); vertex(x0, y1, bl); vertex(x1, y1, br);
  end();
}
void slant(float x0, float x1, float y0, float y1, U c) { slope(x0, x1, y0, y1, c, c, c, c); }
void tick(float x, float y0, float y1) { fill(x, y0, x + 5, y1, ESPN_RED, ESPN_RED); }
void heads_line(float x0, float x1, float y) { x0 += 8; x1 -= 8; fill(x0, y, x1, y + 2, ESPN_RED, ESPN_RED); }
void arrow(float x, float y, float dx, float dy, U c) {      // points to dx, dy
  U mat[40];
  strip(mat);
  vertex(x + dx * 8, y + dy * 7, c);
  vertex(x - dx * 6 - dy * 11, y - dy * 6 - dx * 11, c);
  vertex(x - dx * 6 + dy * 11, y - dy * 6 + dx * 11, c);
  end();
}
void mark(float x, float y, float h) {
  const short *p = mark_points[0];
  for (U r = 0; r < sizeof mark_runs; r++) {
    U mat[40];
    strip(mat);
    for (int i = 0; i < (unsigned char)mark_runs[r]; i++, p += 2) vertex(x + p[0] * h / 1000, y - p[1] * h / 1000, 0xfffafafa);
    end();
  }
}

#define NFL_BLUE 0xff2f7bf0
static U mix(U a, U b, U n) {           // n of 256 parts b, opacity too
  U m = 0xff00ff, k = 256 - n;            // two of the four parts at a time
  return (((a & m) * k + (b & m) * n) >> 8 & m) | (((a >> 8 & m) * k + (b >> 8 & m) * n) & ~m);
}
static U clear(U c, U opacity) { return (c & 0xffffff) | opacity << 24; }
static const signed char arc[] = {0, 38, 71, 92, 100};
static void body(float l, float t, float r, float b, float radius, U top, U bottom) {
  U mat[40];
  strip(mat);
  for (int i = 0; i < 10; i++) {
    int k = i < 5 ? i : 9 - i;
    float dx = radius * (1 - .01f * arc[k]), dy = radius * (1 - .01f * arc[4 - k]);
    float y = i < 5 ? t + dy : b - dy;
    U c = mix(top, bottom, (U)((y - t) / (b - t) * 256));
    vertex(l + dx, y, c);
    vertex(r - dx, y, c);
  }
  end();
}
void plate(float l, float t, float r, float b, float radius, U c) { body(l, t, r, b, radius, c, c); }

// Light edge all round: brighter on top, in the wing's own light colour near an end that glows.
static void rim(float x0, float y0, float x1, float y1, float radius, U left, U right, float reach) {
  U mat[40];
  strip(mat);
  for (int i = 0; i <= 20; i++) {
    int q = i / 5 & 3, k = i % 5;
    float a = .01f * arc[k], b = .01f * arc[4 - k];                 // sine and cosine of the corner
    float dx = q == 0 ? -b : q == 1 ? a : q == 2 ? b : -a, dy = q == 0 ? -a : q == 1 ? -b : q == 2 ? a : b;
    float cx = q == 0 || q == 3 ? x0 + radius : x1 - radius, cy = q < 2 ? y0 + radius : y1 - radius;
    U c = q < 2 ? 0x8cd8dce2 : 0x40b0b4ba, w = q == 0 || q == 3 ? left : right;
    if (w) c = clear(mix(w, ~0u, q < 2 ? 110 : 40), q < 2 ? 0xf0 : 0xa0);
    vertex(cx + dx * radius, cy + dy * radius, c);
    vertex(cx + dx * (radius - 2), cy + dy * (radius - 2), c);
  }
  end();
  (void)reach;
}
static void glow(float x0, float x1, float y0, float y1, U c) {      // full at x0, gone at x1; longer along the top edge
  float half = x0 + (x1 - x0) * .55f, low = y0 + (y1 - y0) * .45f;
  U dark = mix(c, 0xff000000, 110);
  if (x1 > x0) {
    quad(x0, y0, half, y1, clear(c, 0xe0), clear(c, 0), clear(dark, 0xd0), clear(dark, 0));
    quad(x0, y0, x1, low, clear(c, 0xa0), clear(c, 0), clear(c, 0), clear(c, 0));
  } else {
    quad(half, y0, x0, y1, clear(c, 0), clear(c, 0xe0), clear(dark, 0), clear(dark, 0xd0));
    quad(x1, y0, x0, low, clear(c, 0), clear(c, 0xa0), clear(c, 0), clear(c, 0));
  }
}
static void pane(float x0, float y0, float x1, float y1, U left, U right, U top, U bottom) {
  float w = x1 - x0, reach = (y1 - y0) * 2.2f;
  if (reach > w * .45f) reach = w * .45f;
  body(x0, y0, x1, y1, 8, top, bottom);
  if (left) glow(x0 + 2, x0 + reach, y0 + 2, y1 - 2, left);
  if (right) glow(x1 - 2, x1 - reach, y0 + 2, y1 - 2, right);
  rim(x0, y0, x1, y1, 8, left, right, reach);
}
void glass(float x0, float y0, float x1, float y1, U left, U right) { pane(x0, y0, x1, y1, left, right, 0xf4202123, 0xf40a0a0b); }

static float label(float x, float y, Text s, float h, float room, U colour, U align) {
  U icon = *s == '|';
  Point p = {x * SX, y * SY, letters_at[state.front & 3]};
  // Scale 1 is 20 units of capital height. Units are neither square nor the same in both builds, so the width is set
  // against the height.
  Style st = {h / 20 * SY, room ? room * SX : 4000, icon ? colour : lift(colour), align, icon ? 0 : 7,
              (icon ? 1 : .78f) * (SX / SY), 0, icon ? 12 : 17};
  return write_label(&p, s, &st) / SX;
}
float text(float x, float y, Text s, float h, float room, U colour, U align) {
  return s && *s ? label(x, y, s, h, room, colour, align) : 0;
}
W *put(W *at, Text s) { while (*s) *at++ = *s++; *at = 0; return at; }
W *put_number(W *at, int n) {
  if (n < 0) { *at++ = '-'; n = -n; }
  if (n >= 10) at = put_number(at, n / 10);
  *at++ = '0' + n % 10;
  *at = 0;
  return at;
}
float text_width(Text s, float h) {
  W up[64];
  int i = 0;
  for (; s[i] && i < 63; i++) up[i] = s[i];
  up[i] = 0;
  ((void (FAST *)(W *))0x30f20)(up);
  for (i = 0; up[i];) {
    const char *n = own_name(up + i);
    if (n) while (*n) up[i++] = *n++;
    else i++;
  }
  return raw_width(up) * (h / 40) * (.78f * SX * 2) / SX;
}
float number(float x, float y, int n, float h, U colour, U align) {
  W b[14];
  put_number(b, n);
  return text(x, y, b, h, 0, colour, align);
}

static U shade(U c, U n) {
  U v = 0xff000000;
  for (int i = 0; i < 24; i += 8) v |= ((c >> i & 255) * n >> 8) << i;
  return v;
}
U art_code(U team) {
  if (team && V(team + 0x10c)) {
    Text c = (Text)V(team + 0x10c);
    if ((U)(c[0] - '0') < 10 && (U)(c[1] - '0') < 10) return 10 * (c[0] - '0') + c[1] - '0';
  }
  return ~0u;
}
U club_colour(U team) {
  U n = art_code(team);
  return n < sizeof(band_colors) / sizeof(*band_colors) && band_colors[n] ? band_colors[n] : 0xff405777;
}
#define CLUBS (sizeof(bar_colors) / sizeof(*bar_colors))
U wing_colour(U team) {
  U n = art_code(team);
  return n < CLUBS && bar_colors[n].wing ? bar_colors[n].wing : 0xff5a6b80;
}
// On a whole wall the scorebar's light red reads as pink (Chiefs, Texans, Falcons, Cardinals, Buccaneers): there the club's
// own red, a little brighter.
U wall_colour(U team) {
  U c = wing_colour(team), g = c >> 8 & 255, b = c & 255, v = 0xff000000;
  if ((c >> 16 & 255) < 0xe0 || g > 0x80 || b < g + 16) return c;
  c = club_colour(team);
  for (int i = 0; i < 24; i += 8) { U k = (c >> i & 255) * 290 >> 8; v |= (k > 255 ? 255 : k) << i; }
  return v;
}
// Two clubs in one box. Colours that lie too close: the visitor takes his second (measured by pair_colors.py).
void sides(U away, U home, Sides *s) { sides_by_code(away ? art_code(away) : NOBODY, home ? art_code(home) : NOBODY, s); }
void sides_by_code(U away, U home, Sides *s) {
  U code[] = {away, home}, a = away == 37 ? 31 : away, h = home == 37 ? 31 : home;
  U other = a < 32 && h < 32 && bar_near[a] >> h & 1 ? 0 : 2;                                          // the visitor changes
  for (U i = 0; i < 2; i++) {
    U n = code[i], known = n < CLUBS && bar_colors[n].wing;
    s->wing[i] = n == NOBODY ? 0 : !known ? 0xff5a6b80 : i == other ? bar_colors[n].wing2 : bar_colors[n].wing;
    s->plate[i] = !known ? 0xff405777 : i == other ? bar_colors[n].plate2 : bar_colors[n].plate;
  }
}
void holder(float x, float y, float w, float h, U team, Text s, float letters) {
  U n = art_code(team);
  holder_in(x, y, w, h, n < CLUBS && bar_colors[n].plate ? bar_colors[n].plate : !team && state.page.flags & PAGE_RED ? 0xffb00d12 : 0xff405777, s, letters);
}
void holder_in(float x, float y, float w, float h, U c, Text s, float letters) {
  static const signed char shape[][2] = {{16, 0}, {5, 14}, {0, 30}, {0, 74}, {-3, 90}, {-11, 100}};
  for (int k = 0; k < 2; k++) {                          // light edge first, the holder two pixels smaller on it
    U mat[40];
    strip(mat);
    for (int i = 0; i < 6; i++) {
      float dx = w / 2 + shape[i][0] - 2 * k, at = y + h * .01f * shape[i][1] - (i == 5 ? 2 * k : 0);
      U v = k ? mix(mix(c, 0xff000000, 90), c, (U)(shape[i][1] * 256 / 100)) : clear(mix(c, ~0u, 120), i ? 0xc0 : 0x40);
      vertex(x - dx, at, v); vertex(x + dx, at, v);
    }
    end();
  }
  text(x, y + h / 2, s, letters, w - 20, NOW, MIDDLE);
}
void capsule(float x, float y, float w, float h, Text s, float letters) {
  body(x - w / 2 - 2, y - h / 2 - 2, x + w / 2 + 2, y + h / 2 + 2, h / 2 + 2, 0xff5d6066, 0xff2a2b2e);
  body(x - w / 2, y - h / 2, x + w / 2, y + h / 2, h / 2, 0xffffffff, 0xffe6e8ec);
  text(x, y, s, letters, w - 24, INK, MIDDLE);
}
// Both archives are on every disc, with the 2026 marks: FRMINI (64 points) is open in MyNFL only, LOGOS (256) everywhere else.
#ifndef loading_logos
U loading_logos;                          // 1 while a page between menu and game draws: only that archive is open then
#endif
static U emblem(Text code, float x, float y, float h, U tint) {
  W name[24];
  if (!code) return 0;
  U small = ((U (FAST *)(Text, U, Text))0x42ff0)(u"FRMINI", 0x52545854, u"logo_s31_0");
  put(put(put(name, small ? u"logo_s" : u"logo_"), code), u"_0");
  // Asks for the picture and returns 0 while it is on its way.
  U t = ((U (FAST *)(Text, U, Text))0x449e0)(small ? u"FRMINI" : loading_logos ? u"LOADINGLOGOS" : u"LOGOS", 0x52545854, name);
  if (t) crest(t, (x - h / 2) * SX, (x + h / 2) * SX, (y - h / 2) * SY, (y + h / 2) * SY, tint);
  return t;
}
// In a game neither archive is open. Both clubs' own files are (HOME, AWAY), each with its mark at 128 points, the one the
// game's own Play By Play showed (0x279690).
static void picture(U team, float x, float y, float h, U tint) {
  if (!team || emblem((Text)V(team + 0x10c), x, y, h, tint)) return;
  Text side = team == ((U (*)(void))0x279190)() || team == V(0xe5fe68) ? u"HOME" : team == ((U (*)(void))0x2791b0)() || team == V(0xe5fe6c) ? u"AWAY" : 0;
  U t = side ? ((U (FAST *)(Text, U, Text))0x449e0)(side, 0x52545854, u"logo") : 0;
  if (t) crest(t, (x - h / 2) * SX, (x + h / 2) * SX, (y - h / 2) * SY, (y + h / 2) * SY, tint);
}
void shield(float x, float y, float h) { emblem(u"31", x, y, h, ~0u); }
static U shield_open(void) {
  U (FAST *has)(Text, U, Text) = (void *)0x42ff0;
  return has(u"FRMINI", 0x52545854, u"logo_s31_0") || has(loading_logos ? u"LOADINGLOGOS" : u"LOGOS", 0x52545854, u"logo_31_0");
}
void logo(U team, float x, float y, float h) { picture(team, x, y, h, ~0u); }
void logo_faded(U team, float x, float y, float h) { picture(team, x, y, h, 0x70ffffff); }

U photo(const Area *f, U player, U team) {
  U c = club_colour(team), t = player ? ((U (FAST *)(U, U))0xe7170)(0xe6a3a0, player) : 0;
  fill(f->x0, f->y0, f->x1, f->y1, shade(c, 90), shade(c, 200));
  // The game's portraits are square. The field shows as much of one as fits it, never stretched; in a wide field the
  // cut lies a little above the middle, where the face is.
  float w = f->x1 - f->x0, h = f->y1 - f->y0, u = w < h ? w / h / 2 : .5f, v = h < w ? h / w / 2 : .5f, m = v > .42f ? v : .42f;
  if (m > 1 - v) m = 1 - v;
  if (t) crest_part(t, f->x0 * SX, f->x1 * SX, f->y0 * SY, f->y1 * SY, ~0u, .5f - u, .5f + u, m - v, m + v);
  return t != 0;
}
void follow(Follow *f, U key) {
  if (f->key != key) { f->key = key; f->rested = 0; } else f->rested++;
}

// The game's own icon words, by slot (0x4F65A0). Two icons for a pair of buttons.
void button(U slot, float x, float y, float size) {
  Text s = slot && slot < 18 ? (Text)V(0x4f65a0 + 4 * slot) : 0;
  while (s && *s) {
    W one[20];
    int n = 0;
    do one[n++] = *s++; while (*s && *s != '|' && n < 18);
    if (*s) one[n++] = *s++;
    one[n] = 0;
    text(x + size / 2, y, one, size * .85f, 0, WHITE, MIDDLE);
    x += size + 2;
  }
}
static float icon_room(U slot) { return slot == B_TRIGGERS || slot == B_WHITE_BLACK ? 70 : slot == B_START ? 50 : 38; }

static U *live(U *menu) { return menu ? (U *)V((U)menu + 0x10c) : 0; }
void prompt(U slot, Text words) { if (slot < 19) state.own[slot] = words; }
// One word list for all pages (notes/menus.md). The old line reads "Press A for ..."; the bar only names the thing.
typedef struct { unsigned char slot; const char *in; Text out; } Word;      // slot 0 = any button
static const Word list[] = {
  {B_B, "", u"BACK"}, {B_START, "advance", u"ADVANCE"}, {B_START, "offer", u"SEND OFFER"}, {B_START, "finalize", u"FINISH"},
  {B_START, "sign-in", u"SIGN IN"},
#ifdef COMBINE                              // NFL COMBINE: "Scout Targets" is TARGETS; only the menus' own program draws that page
  {B_START, "targets", u"TARGETS"}, {B_START, "scout", u"SCOUT"},
#else
  {B_START, "scout", u"SCOUT"}, {B_START, "targets", u"TARGETS"},
#endif
  {B_START, "regular season", u"START SEASON"}, {B_A, "add / edit", u"ADD / EDIT"}, {B_A, "edit", u"EDIT"}, {B_A, "modify", u"EDIT"},
  {B_A, "injured reserve", u"PLACE ON IR"}, {B_A, "ready", u"READY"}, {B_A, "decrease", u"LESS"}, {B_A, "select", u"SELECT"},
  {B_A, "continue", u"SELECT"}, {B_Y, "increase", u"MORE"}, {B_Y, "leave / delete", u"LEAVE / DELETE"}, {B_Y, "delete", u"DELETE"}, {B_Y, "option", u"OPTIONS"},
  {0, "player card", u"PLAYER CARD"}, {0, "help", u"HELP"},
};
static U holds(Text s, const char *part) {
  for (;; s++) {
    int i = 0;
    while (part[i] && (s[i] | 32) == (part[i] | 32)) i++;
    if (!part[i]) return 1;
    if (!*s) return 0;
  }
}
static Text words(U *menu, U slot) {
#ifdef DRAFT_NAV
  if (draft_nav && slot == B_RIGHT_STICK) return 0;         // the row in the head says where it leads
#endif
  U *st = live(menu);
  Text s = st ? (Text)st[0x5ac / 4 + slot] : 0;
  if (state.own[slot]) return *state.own[slot] ? state.own[slot] : 0;
  if (!s) return 0;
  while (*s == ' ') s++;
  if (!*s) return 0;
  for (U i = 0; i < sizeof list / sizeof *list; i++)
    if ((!list[i].slot || list[i].slot == slot) && holds(s, list[i].in)) return list[i].out;
  if (holds(s, "for ") && (s[0] | 32) == 'f') s += 4;
  else if ((s[0] | 32) == 't' && (s[1] | 32) == 'o' && s[2] == ' ') s += 3;
  while (*s == ' ') s++;
  return *s ? s : 0;
}
static void foot(U *menu) {
  static const unsigned char order[] = {B_A, B_X, B_Y, B_TRIGGERS, B_LT, B_RT, B_WHITE_BLACK, B_PREV_SUB, B_NEXT_SUB,
                                        B_LEFT_CLICK, B_RIGHT_CLICK, B_LINK, B_LEFT_STICK, B_RIGHT_STICK, B_PAD, B_START, B_B};
  static const unsigned char obvious[] = {0, B_PAD, B_LINK, B_LINK};
  U drop = 0;
  float h = 22, gap = 40, width = 0;
  for (int step = 0; step < 5; step++) {
    if (step == 1) { h = 18; gap = 26; }
    if (step >= 2) drop |= 1u << obvious[step - 1];
    width = 0;
    for (U i = 0; i < sizeof order; i++) {
      Text s = drop >> order[i] & 1 ? 0 : words(menu, order[i]);
      if (s) width += icon_room(order[i]) + text_width(s, h) + gap;
    }
    if (width - gap <= page_w - 2 * SAFE) break;
  }
  float x = SAFE, y = foot_area.y0 + 27;
  if (!(state.page.flags & PAGE_TICKER)) y += 42;
  for (U i = 0; i < sizeof order; i++) {
    Text s = drop >> order[i] & 1 ? 0 : words(menu, order[i]);
    if (!s) continue;
    button(order[i], x + (order[i] == B_START ? 4 : 0), y, 30);
    x += icon_room(order[i]);
    x += text(x, y, s, h, 0, NORMAL, LEFT) + gap;
  }
}

// The wide build cuts a flat camera at 4:3 unless the active copy carries this word (nfl2k5_widescreen).
void whole_picture(void) {
  char room[0x2c0];
  U *copy = (U *)(((U)room + 15) & ~15u);
  U *src = (U *)((U (*)(void))0x69180)();
  for (int i = 0; i < 0x2b0 / 4; i++) copy[i] = src[i];
  copy[0x24c / 4] = 0x454e4f4e;
  ((void (FAST *)(U *))0x2ac80)(copy);
}
U in_front(U level) { U was = state.front; state.front = level; return was; }
void usual_camera(void) { ((void (FAST *)(U))0x2ac80)(((U (*)(void))0x69180)()); }
static void edge_line(float y) {           // thin light line, in the club's light colour at both ends
  U c = clear(mix(state.tint, ~0u, 100), 0xf0), grey = 0x60c8ccd2;
  quad(0, y, 700, y + 2, c, grey, c, grey);
  fill(700, y, page_w - 420, y + 2, grey, grey);
#ifdef TWO_CLUBS
  c = clear(mix(FAR_END(state.tint), ~0u, 100), 0xf0);
#endif
  quad(page_w - 420, y, page_w, y + 2, grey, c, grey, c);
}
static U names_nfl(Text s) {               // the league's own name as a word of the title
  for (U i = 0; s && s[i]; i++)
    if ((s[i] | 32) == 'n' && (s[i + 1] | 32) == 'f' && (s[i + 2] | 32) == 'l' && (!i || s[i - 1] == ' ') && (!s[i + 3] || s[i + 3] == ' ')) return 1;
  return 0;
}
// The studio wall of the SportsCenter pages, quieter: slate panels on one slant, darker towards the floor, and the club's
// light from both ends as on the scorebar. Every point's colour is worked out here, so it is ONE solid layer, and a page only
// draws the pieces of it that no panel covers.
static const short edge[] = {-9999, 140, 390, 560, 860, 1080, 1270, 9999};
static const U slate[] = {0xff30373c, 0xff22272b, 0xff141719, 0xff101214, 0xff141719, 0xff282d32, 0xff181b1e};
typedef struct { U tint; float top, bottom; } Wall;
static float clamp(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static void wall_point(const Wall *w, float x, float y, U c) {
  float q = (y - w->top) / (w->bottom - w->top), l = 1 - x / 560, r = (x - page_w + 420) / 420;
  c = mix(c, 0xff000000, (U)(16 + 128 * q));
  if (l > 0) c = mix(c, w->tint | 0xff000000, (U)(l * (80 - 56 * q)));
  if (r > 0) c = mix(c, FAR_END(w->tint) | 0xff000000, (U)(r * (72 - 52 * q)));
  vertex(x, y, c);
}
static void wall_part(const Wall *w, float x0, float x1, float y0, float y1) {
  float cut[] = {0, 560, page_w - 420, page_w};                  // where the club's light ends
  for (int k = 0; k < 3; k++) {
    float l = x0 > cut[k] ? x0 : cut[k], r = x1 < cut[k + 1] ? x1 : cut[k + 1];
    if (l >= r) continue;
    for (int i = 0; i < 7; i++) {
      // Down the picture: every place where an edge of the slate comes in or goes out, and quarters for the light.
      float y = y0;
      while (y < y1) {
        float next = y + (w->bottom - w->top) * .25f;
        if (next > y1) next = y1;
        for (int e = 0; e < 4; e++) {
          float at = w->bottom - ((e & 1 ? r : l) - edge[i + (e >> 1)]) * (1 / .42f);
          if (at > y + .5f && at < next) next = at;
        }
        float a0 = .42f * (w->bottom - y), a1 = .42f * (w->bottom - next);
        float p = clamp(edge[i] + a0, l, r), q = clamp(edge[i + 1] + a0, l, r), s = clamp(edge[i] + a1, l, r), t = clamp(edge[i + 1] + a1, l, r);
        if (q > p || t > s) { wall_point(w, p, y, slate[i]); wall_point(w, q, y, slate[i]); wall_point(w, t, next, slate[i]); wall_point(w, s, next, slate[i]); }
        y = next;
      }
    }
  }
}
extern void quads(U *);
static void wall(U tint, float top, float bottom) {
  U mat[40];
  Wall w = {tint, top, bottom};
  quads(mat);
  wall_part(&w, 0, page_w, top, bottom);
  end();
}
// The whole picture as wall, for a window without a page behind it (LOADING): the game has a 2004 wallpaper there.
void backdrop(void) { whole_picture(); wall(state.tint ? state.tint : NFL_BLUE, 0, 960); }
// A page nobody has redrawn keeps its 4:3 art in the middle of the picture; what the pillars used to show black becomes
// the look's own wall, title band and foot band. Called before the page's first pass, so a new page simply covers it.
// from = who asked for the pass: not for the question window, which lies over a page, nor the loading loop (0xF5067).
// The loading flag 0xA91F80 is no use: it was 1 on the coach's desk of a running MyNFL (seen 12/24).
// The club whose MyNFL this is, 0 outside MyNFL (its small logos are open only there). 0xE576CC is another word: the club
// one is paging through on a schedule, often empty.
U club(void) { return ((U (FAST *)(Text, U, Text))0x42ff0)(u"FRMINI", 0x52545854, u"logo_s31_0") ? V(0xe3c0a0) : 0; }
void FAST side_fields(U from, U menu) {
  // No picture is open (0xA6AA6C, set by 0x28F70, cleared by 0x27CA0): whatever draws now stops the game at 0x2D2E6. The old Trophy
  // Room draws nothing in that moment, these fields did (mnf2b, 12/25, room opened by the tour).
  if (!V(0xa6aa6c)) return;
  // The weekly SportsCenter show in its new look (its camera call at 0x2CD83F is no longer the game's) fills the picture by itself.
  // These fields stand nearer than its scenes and would cover both ends of opening, studio and every card.
  if (V(menu + 8 * V(menu + 0x100)) == 0x4fa048 && V(0x2cd840) != (U)(0x2ac80 - 0x2cd844)) return;
  // Pages without one of the game's four engines draw their own full picture: the 2028 start screen (its camera call at 0xF5CA0
  // is no longer the game's), the film after it. The Jukebox and the start screen of 2004 are 4:3 and get the fields.
  U d = V(menu + 8 * V(menu + 0x100));
  // The Trophy Room and the list START opens over it, once the room's camera (call at 0x275BC6) is profile_pages' wide one.
  if ((d == 0x524fa0 || d == 0x524dd8) && V(0x275bc7) != (U)(0x2ac80 - 0x275bcb)) return;
  if (d && !V(d + 8) && d != 0x54330c && (d != 0x4f6870 || V(0xf5ca1) != 0xfff70c8b)) return;
  if (page_w < 1500 || (&hidden && hidden) || from == 0x16a579 || from == 0xf506c || V(0xe602b8) || V(0xa83a10)) return;
  float in = 170;
  U own = club(), tint = own ? wall_colour(own) : NFL_BLUE;
  whole_picture();
  for (int k = 0; k < 2; k++) {
    float a = k ? page_w : 0, b = k ? page_w - in : in, l = k ? b : a, r = k ? a : b;
    fill(l, 0, r, 960, 0xff23292e, 0xff0d0f11);
    quad(l, 98, r, 890, clear(tint, k ? 0 : 0x60), clear(tint, k ? 0x60 : 0), clear(tint, k ? 0 : 0x20), clear(tint, k ? 0x20 : 0));
    fill(l, 0, r, 96, 0xff242527, 0xff0a0a0b);
    glow(a, b, 0, 96, tint);
    fill(l, 890, r, 960, 0xff242527, 0xff0d0d0e);
    fill(l, 96, r, 98, 0xb0c8ccd2, 0xb0c8ccd2);
    fill(l, 890, r, 892, 0xb0c8ccd2, 0xb0c8ccd2);
  }
  usual_camera();
}
static U same_words(Text a, Text b) { while (a && b && *a && ((*a ^ *b) & ~32u) == 0) a++, b++; return a && b && *a == *b; }
#ifdef TICKER_ELSEWHERE                    // a program without the strip's code calls the menus' one; its address is 0 on a disc without it
extern const U ticker_place;
#define NO_TICKER (!ticker_place || V(0xe576a0) != 2 || V(0xa83a10) || ((U (*)(void))0x64be0)())      // scores_run() of pages.c: only in a MyNFL, never in a game
#define ticker_draw(area, frame) ((void (*)(const Area *, U))ticker_place)(area, frame)
#else
#define NO_TICKER !ticker_draw
#endif
Body page(U *menu, const Page *p) {
  state.menu = menu;
  state.page = *p;
  state.shown = 1;
  for (int i = 0; i < 19; i++) state.own[i] = 0;
  state.frame++;
  if (NO_TICKER) state.page.flags &= ~PAGE_TICKER;
  if (page_w < 1500) state.page.flags &= ~PAGE_SIDE;
  whole_picture();
  U tint = p->flags & PAGE_BARE ? NFL_BLUE : p->team && !(p->flags & PAGE_RED) ? wall_colour(p->team) : names_nfl(p->title) && !(p->flags & PAGE_RED) ? NFL_BLUE : ESPN_RED, side = state.page.flags & PAGE_SIDE;
  float bottom = state.page.flags & PAGE_TICKER ? BAR : 890, split = page_w * .55f;
#ifdef TWO_CLUBS
  if (two_clubs[0]) tint = two_clubs[0];
#endif
  state.tint = tint;
  if (!(p->flags & (PAGE_OPEN | PAGE_BARE))) {
    if (&covered) covered = V((U)menu + 8 * V((U)menu + 0x100));
    // The two panes are solid here; of the wall only what they leave free is drawn, and 8 more for their round corners.
    U list = !(p->flags & PAGE_OWN_LIST), beside = side && !(p->flags & PAGE_OWN_SIDE), mat[40];
    float cut = list ? side ? split - 16 : p->edge ? p->edge : page_w - 72 : 72, low = p->foot ? p->foot : bottom - 10;
    float far = beside ? split + 14 : page_w - 72;
    Wall w = {tint, 98, bottom};
    quads(mat);
    wall_part(&w, 0, page_w, 98, 118);
    wall_part(&w, 0, 80, 118, bottom);
    if (cut - 8 < far + 8) wall_part(&w, cut - 8 > 80 ? cut - 8 : 80, far + 8, 118, bottom);
    if (list) wall_part(&w, 80, cut - 8, low - 8, bottom);
    if (beside) wall_part(&w, far + 8, page_w - 80, bottom - 18, bottom);
    wall_part(&w, page_w - 80, page_w, 118, bottom);
    end();
    if (list) pane(72, 110, cut, low, 0, 0, 0xff1f2022, 0xff0a0a0b);
    if (beside) pane(far, 110, page_w - 72, bottom - 10, 0, 0, 0xff1f2022, 0xff0a0a0b);
  }
  if (p->flags & PAGE_BARE) goto areas;
#ifdef DRAFT_NAV
  float ty = draft_nav ? 32 : 50, th = draft_nav ? 30 : 36, sh = draft_nav ? 20 : 24, bar = draft_nav ? 17 : 24;
#else
  enum { ty = 50, th = 36, sh = 24, bar = 24 };
#endif
  fill(0, 0, page_w, 98, 0xff242527, 0xff0a0a0b);
  glow(0, 860, 0, 96, tint);
  glow(page_w, page_w - 420, 0, 96, mix(FAR_END(tint), 0xff101112, 96));
  edge_line(96);
  float x = SAFE, r = page_w - SAFE;
  if (p->team && !(p->flags & PAGE_RED)) { logo(p->team, 134, 49, 84); x = 200; }
  else if (names_nfl(p->title)) { shield(134, 49, 86); if (shield_open()) x = 190; }        // in a game there is no shield, nor a gap for it
  if (!(state.page.flags & PAGE_TICKER) && !p->fact) { mark(r - 46, 50, 24); r -= 130; }
  if (p->fact) r -= text(r, 50, p->fact, 24, 420, NOW, RIGHT) + 36;
  if (p->fact2) r -= text(r, 50, p->fact2, 22, 420, NORMAL, RIGHT) + 36;
#ifdef DRAFT_NAV
  if (draft_nav) draft_row(x);
#endif
  x += text(x, ty, p->title, th, r - x, NOW, LEFT);
  if (p->sub && !same_words(p->sub, p->title)) {      // Stadium Music's table has the page's own name once more
    slant(x + 16, x + 23, ty - bar, ty + bar, ESPN_RED);
    text(x + 58, ty + 1, p->sub, sh, r - x - 58, NOW, LEFT);
  }
areas:;
  // list and panel ARE the glass, edge to edge: row(list.x0, list.x1, ...) sits right, a side panel page draws glass() on panel.
  float right = side ? split - 16 : p->edge ? p->edge : page_w - 72, low = bottom - 10;
  Body b = {{72, 110, right, p->foot ? p->foot : low}, {side ? split + 14 : right, 110, side ? page_w - 72 : right, low}, {SAFE, low, 0, low}};
  b.strip.x1 = side ? split - 28 : p->edge ? p->edge - 24 : page_w - SAFE;
  if (p->flags & PAGE_STRIP) b.list.y1 = b.strip.y0 = b.list.y1 - 30;
  return b;
}
void page_end(void) {
  U strip_on = state.page.flags & PAGE_TICKER;
  float top = strip_on ? BAR : 890;
  fill(0, top, page_w, strip_on ? 900 : 960, 0xff242527, 0xff0d0d0e);
  edge_line(top);
  foot(state.menu);
  if (strip_on) {
    fill(0, 900, page_w, 960, 0xff060708, 0xff060708);
    fill(0, 900, page_w, 901, 0x30969a9e, 0x30969a9e);
    Area a = {206, 901, page_w, 960};
    ticker_draw(&a, state.frame);
    U was = in_front(2);                   // the running words pass below the mark
    mark(140, 928, 22);
    in_front(was);
  }
  usual_camera();
}

Row row(float x0, float x1, float y0, float y1, U kind, U selected) {
  Row r = {kind == ROW_NEXT ? NOW : kind == ROW_DONE ? DONE : NORMAL, kind == ROW_DONE ? DONE : OVER, kind == ROW_DONE && !selected};
  if (selected) { body(x0 + 8, y0 + 2, x1 - 8, y1 - 2, 10, 0xffffffff, 0xffe6e8ec); r.text = INK; r.soft = 0xff555a62; }
  if (kind == ROW_NEXT) tick(x0 + (selected ? 13 : 8), y0 + 9, y1 - 9);
  return r;
}
void heading(float x0, float x1, float y, Text s) {
  tick(x0, y - 11, y + 11);
  text(x0 + 18, y, s, 20, x1 - x0 - 18, NORMAL, LEFT);
}
void empty(const Area *a, Text s) { text((a->x0 + a->x1) / 2, (a->y0 + a->y1) / 2, s, 24, a->x1 - a->x0 - 60, OVER, MIDDLE); }
#define STRIP_Y (b->strip.y0 + 11)
void hint(const Body *b, Text s) { text(b->strip.x0, STRIP_Y, s, 20, b->strip.x1 - b->strip.x0 - 260, OVER, LEFT); }
void more_rows(const Body *b, U above, U below) {
  float x = b->strip.x1;
  for (int i = 0; i < 2; i++) {
    U n = i ? above : below;
    W s[24];
    if (!n) continue;
    arrow(x - 10, STRIP_Y, 0, i ? -1 : 1, OVER);
    put(put_number(s, n), i ? u" ABOVE" : u" BELOW");
    x -= 32;
    x -= text(x, STRIP_Y, s, 18, 0, OVER, RIGHT) + 32;
  }
}
void more_columns(const Body *b, U at, U pages) {
  float x = b->strip.x1;
  W s[32];
  if (pages < 2) return;
  arrow(x - 10, STRIP_Y, 1, 0, at + 1 < pages ? NORMAL : RULE);
  put_number(put(put_number(put(s, u"PAGE "), at + 1), u" OF "), pages);
  x -= 32;
  x -= text(x, STRIP_Y, s, 20, 0, NORMAL, RIGHT) + 22;
  arrow(x, STRIP_Y, -1, 0, at ? NORMAL : RULE);
}

// Stands in for the game's own prompt line (0xF26F0): silent in a frame one of our pages has drawn.
// It takes one word from the stack (ret 4): with that missing the game stops on the first picture (seen 12/24).
void FAST old_line(U a, U b, U menu) {
  if (state.shown) { state.shown = 0; return; }
  ((void (FAST *)(U, U, U))0xf26f0)(a, b, menu);
}
