// NFL MOMENTS: the page to go through the moments, and the page before the game. Draws only; the game's own table keeps
// the cursor and the input. Measures: notes/menus.md, sheet 2. Data of a moment: the game's own SITU record.
#include "../menu_look/menu.h"
typedef struct { float x, y, z; } Point;
typedef struct { float scale, max; U color, align, slot; float width; U keep_case; float center; } Style;
extern float write_label(const Point *, Text, const Style *);
extern float raw_width(Text);
extern void crest(U, float, float, float, float, U);
extern void strip(U *);

#define SX (640.f / 1706)
#define SY (448.f / 960)
#define DARK 0xff0c0e11
#define FOOT 846.f
#define TOP 566.f                  // the lower third begins here
#define EDGE 620.f                 // the photo sinks into the dark ground on its left side and at its foot
#define END 611.f
#define GROUND 0xff0d0f12
#define FLAGS (PAGE_RED | PAGE_OPEN | PAGE_BARE | PAGE_TICKER)
#define RED 0xffcc0000
#define SHIELD 54

typedef struct {               // SITU, 0x6C bytes; texts are pointers once the file is in memory
  Text title, story, task, date; U stadium; Text away_name, home_name; U away_year, home_year, human, ball;
  int away_score, away_final, home_score, home_final; U quarter; float yard, to_go; U down; float clock; int away_to, home_to;
} Moment;
typedef struct { unsigned char away_logo, home_logo, event; } Extra;      // event: Super Bowl logo or 0
extern const Extra extras[];                 // by physical row, made by the build
extern const unsigned char clubs[];          // art code of the club, by logo
extern const unsigned char venue_of[], venues[];   // moment -> place; the places one after another, zero between
extern const unsigned char order[];          // display row -> physical row
extern U won(U row);                         // by the place in the list: with 51 moments the game's own function turns it into the record itself
typedef struct { U open, shown, photos[9], logos[9], over; int points[2]; U key, rested, held, laid; float size, step; } Archives;      // shown: the moment of this picture; over: a moment
                                            // was played to its end, points: away, home
Archives archives;                          // our own writable words, behind the core's in the state

static void vertex(float x, float y, U c) {
  float p[] = {x * SX, y * SY, 30, 1};
  ((void (FAST *)(U))0x2cbe0)(lift(c));
  ((void (FAST *)(float *))0x2ca70)(p);
}
static void shape(const float *p, int n, U top, U bottom, float split) {
  U mat[40];
  strip(mat);
  for (int i = 0; i < n; i++) vertex(p[2 * i], p[2 * i + 1], p[2 * i + 1] < split ? top : bottom);
  ((void (*)(void))0x2ca00)();
}
// The running text, capitals and small letters, broken between words. Returns the number of lines; colour 0 = only count them.
// Two things the font can't do at this size (seen in the running game 12/24):
// - The crossbar of t and f reaches two points of the font's picture beyond the heavy stem, here about 0.6 of a screen point:
//   it came and went with the place of the letter ("beal", "lhe"). Every t and f gets a bar of whole screen points, one beyond
//   the stem on each side; all bars of a text are one strip, joined by triangles without area.
// - Where two narrow letters meet (title, playoff) they ran together: one screen point more between them, so a line is drawn
//   in pieces that end there.
#define CUT .82f
#define POINT (1706 / 640.f)
static int thin(U c) { return (c -= 'f') < 15 && 0x5049 >> c & 1; }      // f i l r t
static int close(Text s, int i) { return i && thin(s[i - 1]) && thin(s[i]); }
static int wrap(float x, float y, Text s, float h, float room, float step, U colour) {
  struct { float a, y; } bars[64];
  U font = ((U (FAST *)(U))0xef850)(7), n = 0, count = 0;
  float k = h / 20 * CUT, wide = (int)(7 * k * SX + 2);
  Style st = {h / 20 * SY, 4000, lift(colour), LEFT, 7, CUT * (SX / SY), 1, 17};
  while (*s) {
    W part[128];
    int end = 0, i = 0, from = 0;
    float at = x, start = x;
    for (;; i++) {                                     // how far the line goes
      if (!s[i] || s[i] == ' ') {
        if (end && at - x > room) break;
        end = i;
        if (!s[i]) break;
      }
      if (close(s, i)) at += POINT;
      at += ((int (FAST *)(U, U))0x493e0)(font, s[i]) * k;
    }
    at = x;
    for (i = 0; colour && i <= end; i++) {
      if (i == end || close(s, i)) {
        Point p = {start * SX, y * SY, 20};
        part[i - from] = 0;
        write_label(&p, part, &st);
        if (i == end) break;
        from = i;
        start = at += POINT;
      }
      U letter = part[i - from] = s[i];
      if ((letter == 't' || letter == 'f') && count < 64) {
        bars[count].a = (int)((at + 3 * k) * SX - .22f);      // two samples a point, 0.22 their middle
        bars[count++].y = y;
      }
      at += ((int (FAST *)(U, U))0x493e0)(font, letter) * k;
    }
    n++; y += step;
    s += end;
    while (*s == ' ') s++;
  }
  if (count) {
    U mat[40];
    strip(mat);
    for (U i = 0; i < count * 6; i++) {                // each corner of a bar, the first and the last twice
      float p[] = {bars[i / 6].a - .25f + (0x34 >> i % 6 & 1 ? wide : 0), (bars[i / 6].y - (i % 6 < 3 ? .2f * h : 0)) * SY, 19, 1};
      ((void (FAST *)(U))0x2cbe0)(lift(colour & 0xd8ffffff));
      ((void (FAST *)(float *))0x2ca70)(p);
    }
    ((void (*)(void))0x2ca00)();
  }
  return n;
}
// Two archives of our own, read piece by piece while the pages are open; a picture that is not there yet is simply not drawn.
static const W PHOTOS[] = u"MOMENTS", LOGOS[] = u"MOMLOGOS";
#define KEPT_PHOTOS 3                        // the chosen moment and its neighbours, 264,192 bytes each
#define KEPT_LOGOS 24                        // 18,432 bytes each
static U card(Text group, const W *name) { return archives.open ? ((U (FAST *)(U, U, Text))0x449e0)((U)group, 0x52545854, name) : 0; }
static U named(Text group, Text head, U n) {
  W name[12], *e = put(name, head);
  *e++ = '0' + n / 10; *e++ = '0' + n % 10; *e = 0;
  return card(group, name);
}
static void show(U tex, float x0, float y0, float x1, float y1) { if (tex) crest(tex, x0 * SX, x1 * SX, y0 * SY, y1 * SY, ~0u); }
// Fast through the list: a new photo is asked for only when the cursor has rested a moment, and the one before stays until the
// new one is there. So nothing is read for rows that only fly by, and the picture never turns black in between.
// After 16 pictures or more on one row (8 of them count as done after such a press) the next press asks at once. A held stick
// moves every 0.1 s, 6 pictures: it reads its first two rows at the most, then nothing in passing.
// A photo that does not come (LATE pictures) leaves an empty ground: never the photo of another game beside a moment.
#define REST 8
#define LATE 25                              // about half a second
static U hero(U physical) {
  Archives *a = &archives;
  if (a->key != physical + 1) { a->key = physical + 1; a->rested = a->rested >> 1 & REST; } else if (a->rested < LATE) a->rested++;
  if (!a->held || a->rested >= REST) {
    U t = named(PHOTOS, u"photo_", a->key);
    if (t) { a->held = a->key; return t; }
    if (a->rested >= LATE) a->held = 0;
  }
  return a->held ? named(PHOTOS, u"photo_", a->held) : 0;
}
// The photo, 16:9 from EDGE to the right end of the picture, down to END. At the depth of the surfaces (30): the game tests
// depth, and at 20, where the logos stand, it covered the fades and the list (seen in the running game 12/24).
extern void picture_part(U, float, float, float, float, U, float, float, float, float, float);
static void photo_card(U tex) {
  if (tex) picture_part(tex, EDGE * SX, 1706 * SX, 0, END * SY, ~0u, 0, 1, 0, END / ((1706 - EDGE) * 9 / 16), 30);
}
// One ramp from left to right.
static void across(float x0, float x1, float y0, float y1, U left, U right) {
  U bar[40];
  strip(bar);
  vertex(x0, y0, left); vertex(x1, y0, right); vertex(x0, y1, left); vertex(x1, y1, right);
  ((void (*)(void))0x2ca00)();
}
// From the ground's colour to nothing in four steps on a soft curve: one straight ramp would show where it begins and ends.
static void sink(int down, float from, float to) {
  static const unsigned char part[] = {255, 215, 128, 40, 0};
  for (int i = 0; i < 4; i++) {
    float a = from + (to - from) * i / 4, b = from + (to - from) * (i + 1) / 4;
    U c = (GROUND & 0xffffff) | (U)part[i] << 24, d = (GROUND & 0xffffff) | (U)part[i + 1] << 24;
    if (down) fill(EDGE, b, 1706, a, d, c);
    else across(a, b, 0, END, c, d);
  }
}
static void badge(U n, float x, float y, float h) { show(named(LOGOS, u"logo_", n), x - h / 2, y - h / 2, x + h / 2, y + h / 2); }

static const Moment *moment(U physical) { return ((const Moment *(FAST *)(U))0x2cfd40)(physical); }
static W *venue(W *at, U n) {
  const unsigned char *p = venues;
  n = venue_of[n];
  while (n--) while (*p++);
  while (*p) *at++ = *p++;
  *at = 0;
  return at;
}
static void check(float x, float y, float s, U c) {
  float p[] = {x - s, y - .1f * s, x - .7f * s, y - .4f * s, x - .3f * s, y + .7f * s, x - .3f * s, y + .1f * s, x + s, y - .6f * s, x + .7f * s, y - .9f * s};
  shape(p, 6, c, c, 0);
}
static Text levels[] = {u"ROOKIE", u"PRO", u"ALL-PRO", u"LEGEND", u"CUSTOM"};      // 0xE5FF84
static Text downs[] = {u"KICKOFF", u"1ST & ", u"2ND & ", u"3RD & ", u"4TH & "};
static int near(float v) { return (int)(v + (v < 0 ? -.5f : .5f)); }

static void clock_words(W *w, const Moment *m) {
  static Text short_quarters[] = {u"1ST", u"2ND", u"3RD", u"4TH", u"OT"};
  int c = near(m->clock);
  w = put(put(w, short_quarters[m->quarter < 4 ? m->quarter : 4]), u"   ");
  w = put_number(w, c / 60); *w++ = ':'; *w++ = '0' + c % 60 / 10; *w++ = '0' + c % 10; *w = 0;
}
static void down_words(W *w, const Moment *m) {
  w = put(w, downs[m->down < 5 ? m->down : 0]);
  if (!m->down) return;
  int go = near(m->to_go < 0 ? -m->to_go : m->to_go), yard = near(m->yard < 0 ? -m->yard : m->yard);
  if ((m->ball ? m->yard > 0 : m->yard < 0) && go >= 50 - yard) put(w, u"GOAL");
  else put_number(w, go);
}
static void spot_words(W *w, const Moment *m) {
  int yard = near(m->yard < 0 ? -m->yard : m->yard);
  *w = 0;
  if (!m->down) return;
  w = put(w, u"ON THE ");
  if (yard) { w = put(w, m->yard > 0 ? m->away_name : m->home_name); *w++ = ' '; }
  put_number(w, 50 - yard);
}
// The board: our scorebar with this moment on it. Tall: names under the logos and the spot of the ball too.
static void board(const Moment *m, const Extra *e, float y0, float y1, U tall) {
  float x0 = 716, x1 = 1610, mid = (x0 + x1) / 2, h = tall ? 128 : 92, line = tall ? y0 + 78 : y0 + 43;
  U over = archives.over;
  W b[40];
  Sides light;
  sides_by_code(clubs[e->away_logo], clubs[e->home_logo], &light);
  glass(x0, y0, x1, y1, light.wing[0], light.wing[1]);
  for (int i = 0; i < 2; i++) {
    float side = i ? -1 : 1, edge = i ? x1 : x0, x = edge + side * (tall ? 262 : 236);
    int left = i ? m->home_to : m->away_to, points = over ? archives.points[i] : i ? m->home_score : m->away_score;
    badge(i ? e->home_logo : e->away_logo, edge + side * 112, tall ? y0 + 76 : (y0 + y1) / 2, h);
    if (tall) text(edge + side * 112, y1 - 28, i ? m->home_name : m->away_name, 24, 200, NOW, MIDDLE);
    number(x, line, points, tall ? 64 : 52, over && points < archives.points[!i] ? OVER : NOW, MIDDLE);
    if (over) continue;
    for (int k = 0; k < 3; k++) fill(x - 42 + k * 30, y1 - (tall ? 62 : 14), x - 18 + k * 30, y1 - (tall ? 57 : 9), k < left ? NOW : RULE, k < left ? NOW : RULE);
    if (m->ball == (U)i) { float p[] = {x - 20, y0, x + 20, y0, x, y0 + 9}; shape(p, 3, NOW, NOW, 0); }
  }
  if (over) put(b, u"YOUR GAME"); else down_words(b, m);
  holder_in(mid, y0, 232, tall ? 48 : 40, light.plate[m->ball != 0], b, tall ? 26 : 24);
  if (over) put(b, u"FINAL"); else clock_words(b, m);
  capsule(mid, tall ? y0 + 90 : y0 + 65, 232, tall ? 50 : 42, b, tall ? 28 : 24);
  if (!tall || over) return;
  spot_words(b, m);
  text(mid, y1 - 28, b, 18, 330, NORMAL, MIDDLE);
}

// The studio wall of the ESPN pages behind list and texts, the photo let into it.
static void ground(U physical) {
  static const struct { short x, w; U c; } wall[] = {{-380, 420, 0xff30373c}, {40, 230, 0xff22272b}, {270, 260, 0xff14171a}, {530, 210, 0xff282d32}};
  for (int i = 0; i < 4; i++) slant(wall[i].x, wall[i].x + wall[i].w, 0, FOOT, wall[i].c);
  fill(0, 0, EDGE, FOOT, 0x30000000, 0x90000000);
  across(200, EDGE, 0, FOOT, GROUND & 0xffffff, GROUND);
  U photo = hero(physical);
  fill(EDGE, photo ? END - 2 : 0, 1706, FOOT, GROUND, GROUND);      // nothing is painted under the photo: every layer costs time
  photo_card(photo);
  sink(0, EDGE, EDGE + 140);
  sink(1, END, END - 90);
  U bar[40];
  strip(bar);                                        // the title bar, in the league's blue, runs out into the photo
  vertex(0, 0, 0xff0d4796); vertex(780, 0, 0x000b3a78); vertex(0, 96, 0xff06264f); vertex(780, 96, 0x0006264f);
  ((void (*)(void))0x2ca00)();
  across(0, 640, 96, 98, 0xf08db4ee, 0x00c8ccd2);
  glass(72, 110, 668, 836, 0, 0);                    // list and story, the look of every page
}
static void head(float x, float y, Text s, U colour) {
  slant(x, x + 6, y - 11, y + 11, RED);
  text(x + 28, y, s, 20, 0, colour, LEFT);
}
static void buttons(Text a, Text b) { prompt(B_A, a); prompt(B_B, b); }      // nothing else does anything on these pages
static void title(void) {
  badge(SHIELD, 128, 50, 66);
  text(184, 52, u"NFL MOMENTS", 34, 0, WHITE, LEFT);
}
static void count(float y) {                        // 3 OF 51 WON
  W b[40], *w;
  U n = ((U (*)(void))0x20c340)(), done = 0;
  for (U i = 0; i < n; i++) done += won(i) != 0;
  w = put_number(b, done); w = put(w, u" OF "); w = put_number(w, n); put(w, u" WON");
  text(648, y, b, 18, 0, OVER, RIGHT);
}
// The strip at the foot: how the real game ended, as the ESPN line shows a score. Loser gray, winner bright.
void ticker_draw(const Area *a, U frame) {
  const Moment *m = moment(archives.shown);
  float x = a->x0, y = (a->y0 + a->y1) / 2 - 2;
  (void)frame;
  slant(x, x + 6, a->y0 + 14, a->y1 - 15, RED);
  x += 30 + text(x + 30, y, archives.over ? u"THE REAL GAME" : u"FINAL SCORE", 20, 0, NORMAL, LEFT) + 72;
  for (int i = 0; i < 2; i++) {
    int me = i ? m->home_final : m->away_final, other = i ? m->away_final : m->home_final;
    U c = me > other ? WHITE : OVER;
    x += text(x, y, i ? m->home_name : m->away_name, 20, 0, c, LEFT) + 12;
    x += number(x, y, me, 20, c, LEFT) + 48;
  }
}

static void upward(float x, float y, float d, U c) { float p[] = {x - 8, y - 4 * d, x + 8, y - 4 * d, x, y + 5 * d}; shape(p, 3, c, c, 0); }
#define ROWS 13
#define ROW 48.f
static void story(U *menu, U physical);
void FAST moments_list(U *menu) {
  archives.over = 0;
  U list = ((U (FAST *)(U *))0xf31b0)(menu);
  int n = list ? V(list + 0xa4) : 0, at = list ? V(list + 0xbc) : 0, first = at - ROWS / 2;
  if (!n) return;
  if (first > n - ROWS) first = n - ROWS;
  if (first < 0) first = 0;
  U me = archives.shown = order[at];
  const Moment *m = moment(me);
  const Extra *e = extras + me;
  W b[64], *w;
  Page p = {u"", 0, 0, 0, FLAGS, 0, 0, 0};
  page(menu, &p);
  ground(me);
  title();
  buttons(u"SELECT", u"BACK");
  text(96, 131, u"YEAR", 18, 0, OVER, LEFT);
  text(184, 131, u"MOMENT", 18, 0, OVER, LEFT);
  count(131);
  heads_line(72, 668, 148);
  float y = 177;
  for (int i = first; i < first + ROWS && i < n; i++, y += ROW) {
    const Moment *r = moment(order[i]);
    U on = i == at, beaten = won(i), c = on ? INK : beaten ? OVER : NORMAL;
    if (on) { row(72, 668, y - 24, y + 24, ROW_NEXT, 1); }
    Text d = r->date;
    int k = 0;
    while (d[k]) k++;
    text(96, y, d + (k > 4 ? k - 4 : 0), 18, 0, on ? 0xff50555c : OVER, LEFT);
    text(184, y, r->title, text_width(r->title, 21) > 426 ? 19 : 21, 426, c, LEFT);
    if (beaten) check(632, y, 9, on ? INK : OVER);
  }
  float right = 648;
  for (int i = 1; i >= 0; i--) {
    int more = i ? n - first - ROWS : first;
    if (more <= 0) continue;
    put(put_number(b, more), i ? u" BELOW" : u" ABOVE");
    upward(right - 10, 817, i ? 1 : -1, OVER);
    right -= 30;
    right -= text(right, 817, b, 18, 0, OVER, RIGHT) + 30;
  }

  // Lower third: the photo is the large thing, then the name, then what waits for you.
  float x = 716;
  text(x, 608, m->title, e->event && text_width(m->title, 40) > 770 ? 36 : 40, e->event ? 790 : 894, WHITE, LEFT);
  w = put(b, m->date); w = put(w, u"   "); venue(w, me);
  text(x, 652, b, 18, 894, NORMAL, LEFT);
  if (e->event) badge(e->event, 1566, 630, 84);
  board(m, e, 682, 776, 0);
  float h = 24;                                        // 22, or 20 when that is too long for one line
  int lines;
  do lines = wrap(x, 0, m->task, h -= 2, 894, 0, 0); while (lines > 1 && h > 20);
  wrap(x, lines > 1 ? 797 : 814, m->task, h, 894, 27, WHITE);
  page_end();
}

// The story of the day in the place of the list. The page before the game and the page after it are one drawing:
// before, the scoreboard shows the score you take over; after, your own final score, the winner bright.
static void story(U *menu, U me) {
  const Moment *m = moment(me);
  const Extra *e = extras + me;
  U over = archives.over;
  int mine = archives.points[m->human != 0], theirs = archives.points[!m->human];
  W b[80];
  Page p = {u"", 0, 0, 0, FLAGS, 0, 0, 0};
  archives.shown = me;
  page(menu, &p);
  ground(me);
  title();
  buttons(!over ? u"PLAY" : mine > theirs ? u"CONTINUE" : u"TRY AGAIN", over && mine > theirs ? u"" : u"BACK");
  float y = 144;
  if (over) {
    float end = 96 + text(96, y, mine > theirs ? u"MOMENT WON" : mine < theirs ? u"MOMENT LOST" : u"MOMENT TIED", 36, 420, WHITE, LEFT);
    if (mine > theirs) check(end + 30, y, 14, WHITE);
    y += 46;
    text(96, y, m->title, 22, 550, NORMAL, LEFT);
    y += 32;
  } else
    y += 44 * wrap(96, y, m->title, 36, 550, 44, WHITE);
  text(96, y, m->date, 18, 550, NORMAL, LEFT);
  venue(b, me);
  text(96, y + 27, b, 18, 550, NORMAL, LEFT);
  if (e->event) badge(e->event, 602, y + 21, 84);
  y += 72;
  put(put(b, over ? u"YOU WERE THE " : u"YOU ARE THE "), m->human ? m->home_name : m->away_name);
  head(96, y, b, OVER);
  y += 36;
  y += 31 * wrap(96, y, m->task, 22, 550, 31, over ? NORMAL : WHITE) + 16;
  head(96, y, u"WHAT HAPPENED", OVER);
  y += 34;
  Archives *k = &archives;
  if (k->laid != me * 2 + over + 1) {                 // chosen once for a moment, not for every picture
    k->laid = me * 2 + over + 1;
    k->size = 20;
    for (;; k->size -= 1) {                            // the lines move a little closer before the letters get smaller
      k->step = (806 - y) / wrap(96, y, m->story, k->size, 550, 0, 0);
      if (k->size <= 15 || k->step >= 1.36f * k->size) break;
    }
    if (k->step > 1.5f * k->size) k->step = 1.5f * k->size;
  }
  wrap(96, y, m->story, k->size, 550, k->step, NORMAL);
  U level = V(0xe5ff84);
  put(put(b, u"SKILL LEVEL: "), levels[level < 5 ? level : 4]);
  text(96, 816, b, 18, 550, OVER, LEFT);
  count(816);
  board(m, e, 624, 822, 1);
  page_end();
}
void FAST moments_page(U *menu) { story(menu, V(0xbf1858)); }

// What the game's two pages call. Their own work (reading the situations, the teams, the music, the start of the game)
// stays the game's; ours comes before or after it.
#define CALL(va, menu, event) ((void (FAST *)(U *, U))(va))(menu, event)
static void open_archives(void) {
  if (archives.open) return;
  U heap = ((U (*)(void))0x38fb0)();
#define OPEN(group, file, slot, kept) ((void (FAST *)(Text, Text, U *, U, U, U))0x441b0)(group, file, slot, heap, kept, 0)
  OPEN(PHOTOS, u"moments.iff", archives.photos, KEPT_PHOTOS);
  OPEN(LOGOS, u"momlogos.iff", archives.logos, KEPT_LOGOS);
  archives.open = 1;
  archives.held = 0;
}
static void close_archives(void) {
  if (!archives.open) return;
  archives.open = 0;
  ((void (FAST *)(Text))0x432f0)(PHOTOS);
  ((void (FAST *)(Text))0x432f0)(LOGOS);
}
// The profile keeps one word of won marks, so moments 33 to 51 were forgotten when the console went off: their marks live in
// a word of the 51 moments' own (its address stands in the game's test 0x20C390, behind the byte A1). They now travel in the
// bits 1 to 19 of the profile's word +0x1254, which held only 0 or 1; its reader and writer are made to leave them alone.
#define LATER 0x7ffffu
static U *later(void) { return *(unsigned char *)0x20c3a3 == 0xa1 ? *(U **)0x20c3a4 : 0; }
static U *kept(void) { U p = V(0xe5fe60); return p ? (U *)(p + 0x1254) : 0; }
static void keep_later(void) { U *a = later(), *b = kept(); if (a && b) *b |= (*a & LATER) << 1; }
static void read_later(void) { U *a = later(), *b = kept(); if (a && b) *a = *b >> 1 & LATER; }
// The match is over (the game's own call that marks a moment as won): keep the score for the page after it.
void FAST match_over(int home, int away) {
  if (V(0xe5ff80) == 8 && !V(0xe6014c)) { archives.over = 1; archives.points[0] = away; archives.points[1] = home; }
  ((void (FAST *)(int, int))0x20c670)(home, away);
  keep_later();
}
// A match of this mode begins, also after REMATCH: the result kept from the one before is over. Stands where the game fetches
// the situation for the kickoff (0x20C6E0 = where the chosen record lies); like that one it changes no register but eax.
U match_starts(void) { archives.over = 0; return 0xbf185c; }
void FAST list_enter(U *menu, U event) { CALL(0x20c250, menu, event); read_later(); open_archives(); }
// After a match the game comes back to the page before it (seen in the running game 12/24): that page shows the result. Won: A
// goes to the list, as B does. Not won: A plays the moment once more. The result is gone as soon as the list is on the screen.
void FAST list_select(U *menu, U event) { archives.over = 0; CALL(0x20cb30, menu, event); }
void FAST list_back(U *menu, U event) { close_archives(); CALL(0x20c320, menu, event); }
void FAST page_enter(U *menu, U event) { CALL(0x20c400, menu, event); open_archives(); }
void FAST page_play(U *menu, U event) {
  int mine = archives.points[V(0xbf1880) != 0], theirs = archives.points[!V(0xbf1880)];
  if (archives.over && mine > theirs) { ((void (FAST *)(U *))0x6e400)(menu); return; }      // the engine's own way back
  close_archives();
  CALL(0x20c5c0, menu, event);
}
// The page engines, without their drawing (7) and their line of buttons (8).
U FAST list_engine(U *menu, U event) {
  if (event == 7 || event == 8) return 1;
  return ((U (FAST *)(U *, U))0xf40f0)(menu, event);
}
U FAST page_engine(U *menu, U event) { return event == 7 || event == 8 ? 1 : ((U (FAST *)(U *, U))0xf3da0)(menu, event); }
