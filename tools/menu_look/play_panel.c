// The play beside a list: Audibles Manager, No Huddle Manager, Edit Playbook, Add Plays (eleven pages, play_page() in pages.c).
// The old pages draw a box with grass, a club's logo and their play over whatever stands there: 0x6D400, called at 0x26B99F and at
// 0x161607. Both calls come here. Men and routes are the call screen's own drawing (tools/playcall_look/diagram.c, the same
// source); this file gives it its two outlets, point() and ink(), and draws field, men and words in the look of the pages.
#include "menu.h"
#include "positions.h"
typedef struct { float x, y; } Dot;
void dot(float x, float y, float radius, U colour);                                   // ring.c
void quads(U *material);                                                              // look.s: four corners a piece
void places(U package, U formation, const Area *, Dot *, float size);                  // eleven.c, for the kicks: the whole field
int  spots(Dot *, U package, U formation, int offense);                               // diagram.c
void render(U package, U formation, U play, int offense, U team, U roster);
U    play_page(U descriptor);                                                         // pages.c
extern U page_now(void);
#define HEAD 84.f
#define HIGH 226.f                                                                    // the field in the drawing's own measure, 400 wide
// The panel's place follows from the list's right end; the field inside from the panel.
void play_field(const Area *panel, Area *field) {
  float x0 = panel->x0 + 14, x1 = panel->x1 - 14, y0 = panel->y0 + HEAD;
  *field = (Area){x0, y0, x1, y0 + (x1 - x0) * (HIGH / 400)};
}
float play_edge(U d) { return d == 0x5195f0 ? page_w * .645f : page_w * .5f; }          // the list's right end; Add Plays has the wider list
void play_place(U d, float low, Area *panel) { *panel = (Area){play_edge(d) + 30, 110, page_w - 72, low}; }
static struct { float x, y, scale; Area clip; } map;
static float held(float low, float v, float high) { return v < low ? low : v > high ? high : v; }
void ink(U colour) { ((void (FAST *)(U))0x2cbe0)(lift(colour)); }
void point(float x, float y) {
  x = held(map.clip.x0, map.x + x * map.scale, map.clip.x1);
  y = held(map.clip.y0, map.y + y * map.scale, map.clip.y1);
  float p[] = {x * (640.f / page_w), y * (448.f / 960), 14, 1};
  ((void (FAST *)(float *))0x2ca70)(p);
}
// Four corners between two ends, each with its own edge direction, from one distance to the other (look.s of the call screen).
void band(Dot a, Dot b, Dot x, Dot y, float inner, float outer, U low, U high) {
  ink(low);  point(a.x + x.x * inner, a.y + x.y * inner); point(b.x + y.x * inner, b.y + y.y * inner);
  ink(high); point(b.x + y.x * outer, b.y + y.y * outer); point(a.x + x.x * outer, a.y + x.y * outer);
}
void gold_band(Dot a, Dot b, Dot x, Dot y) {
  static const struct { float inner, outer; U low, high; } s[] = {{3, 15, 0x4affc600, 0x00ffd600}, {-3, -15, 0x4affc600, 0x00ffd600}, {0, 3.6f, 0xffffffe2, 0xffffb900}, {0, -3.6f, 0xffffffe2, 0xffffb900}};
  for (U i = 0; i < 4; i++) band(a, b, x, y, s[i].inner, s[i].outer, s[i].low, s[i].high);
}
static void field(const Area *f, float line, float step) {
  plate(f->x0, f->y0, f->x1, f->y1, 8, 0xff16201c);
  for (int i = -9; i < 10; i++) {
    float y = line + i * step;
    if (i && y > f->y0 + 8 && y < f->y1 - 8) fill(f->x0, y, f->x1, y + 1, 0x24ffffff, 0x24ffffff);
  }
}
void play_box_empty(const Area *panel) { Area f; play_field(panel, &f); field(&f, (f.y0 + f.y1) / 2, 39 * (f.x1 - f.x0) / 400); }
static void play_draw(U book, U formation, U play) {
  // a package's nineteen places as positions of the common list; both safeties read S, their packages mix them with corners
  static const unsigned char place[] = {0, 2, 1, 2, 3, 14, 12, 13, 9, 3, 7, 7, 16, 15, 10, 10, 5, 5, 4};
  U package = ((U (FAST *)(U, U))0xe1a80)(book, formation), kind = *(volatile unsigned char *)(formation + 5) & 63, offense = kind < 4;
  U turned = V(0xbdfc10), team = club();
  if (!package) return;
  Area panel, f;
  play_place(page_now(), 0, &panel);
  play_field(&panel, &f);
  map.scale = (f.x1 - f.x0) / 400;
  map.x = (f.x0 + f.x1) / 2;
  map.y = f.y0 + (offense ? 112 : kind < 8 ? 168 : 120) * map.scale;
  map.clip = (Area){f.x0 + 4, f.y0 + 4, f.x1 - 4, f.y1 - 4};
  field(&f, map.y, 39 * map.scale);
  if (kind < 8) fill(f.x0, map.y - 1, f.x1, map.y + 2, 0xff4a8fe0, 0xff4a8fe0);
  Dot p[11];
  V(0xbdfc10) = 0;                                           // the book's own side; FLIP belongs to the running game
  U fake = play && V(play + 4) & 0x1000 && (kind == 10 || kind == 12);
  if (kind < 8 || fake) spots(p, package, formation, kind < 4 || fake);
  else places(package, formation, &f, p, map.scale * .46f);
  if (play && (kind < 8 || fake)) {                          // of the kicks only the fakes have routes
    U room[44];
    quads(room);
    render(package, formation, play, offense || fake, team, 0);
    ((void (*)(void))0x2ca00)();
  }
  V(0xbdfc10) = turned;
  for (U i = 0; i < 11; i++) {
    U k = *(volatile unsigned char *)(package + 5 + i) & 31, skill = !offense || k - 8 < 4;
    float x = map.x + p[i].x * map.scale, y = map.y + p[i].y * map.scale, r = skill && kind < 8 ? 13.5f : 11.5f;
    // Two men who stand close share the room between them; nobody leaves his place.
    if (kind < 8 || fake) for (U j = 0; j < 11; j++) if (j != i) {
      float dx = p[j].x - p[i].x, dy = p[j].y - p[i].y, half = __builtin_sqrtf(dx * dx + dy * dy) / 2 - 2;
      if (half < r) r = half;
    }
    r *= map.scale;
    if (kind > 7 && !fake) x = p[i].x, y = p[i].y;
    dot(x, y, r + 2, skill ? 0xfff4f4f4 : 0xff969fa8);
    dot(x, y, r, skill && team ? wing_colour(team) : 0xff22262a);
    if (k < sizeof place) text(x, y + 1, position_short(place[k]) + (place[k] == 5), r * .82f, 2 * r - 6, NOW, MIDDLE);
  }
  // what it is called: the play large, its formation above it; a formation alone stands large
  Text name = (Text)V(formation), title = play ? (Text)V(play) : name;
  if (play) text(panel.x0 + 24, panel.y0 + 25, name, 18, panel.x1 - panel.x0 - 48, OVER, LEFT);
  else text(panel.x0 + 24, panel.y0 + 25, u"FORMATION", 18, 0, OVER, LEFT);
  if (title) text(panel.x0 + 24, panel.y0 + 56, title, 28, panel.x1 - panel.x0 - 48, NOW, LEFT);
}
typedef void (FAST *Box)(U, U, float, float, float, float, U, U, U, U, U);
void FAST play_box(U book, U colour, float x, float y, float w, float h, U formation, U play, U roster, U offense, U z) {
  if (!play_page(page_now())) { ((Box)0x6d400)(book, colour, x, y, w, h, formation, play, roster, offense, z); return; }
  if (!book || !formation) return;
  U was = in_front(1);
  whole_picture();
  play_draw(book, formation, play);
  usual_camera();
  in_front(was);
}
