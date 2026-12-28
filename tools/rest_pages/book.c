// Reference Guide (Extras): the four books (0x583B18) and the reading page (0x583CE0). Words, pages and play drawings are the
// disc's own (reference.iff, reference-pb.iff); the game counts the pages and turns them.
#include "rest.h"
#include "../menu_look/positions.h"
#define HOT 0xffffea00                         // the call screen's yellow: the first choice
typedef struct { Text title, play, formation, package, words; U kind, page; } Entry;       // kind 0 to 2 = with a drawing, 5 = page end
#define BOOK    V(0xcc39c0)
#define AT(b)   V(0xcc39c4 + 4 * (b))          // first entry of the open page
#define PAGES(b) V(0xcc39d4 + 4 * (b))
#define ENTRIES(b) ((const volatile Entry *)V(0xc8f0dc + 4 * (b)))
#define COUNT(b) V(0xc8f0ec + 4 * (b))
#define PLAYS   V(0xcc3a44)
#define PAPER_WHITE 0xfff4f5f7
static const Text names[] = {u"PLAY TERMS", u"PLAY ART", u"JARGON", u"TIPS"};
static U is(Text s) { return s && *s; }
// The words of 2004 that the game does not use any more. Everything else in the books stays as it was written.
static void ours(W *s) {
  const Text old[] = {u"HALF" u"BACK", u"WILLIE"}, now[] = {position_long(7), u"WILL"};       // in two parts: the word test looks for it on our pages
  for (; *s; s++) for (U i = 0; i < 2; i++) {
    U k = 0;
    while (old[i][k] && (s[k] & 0xffdf) == old[i][k]) k++;
    if (old[i][k]) continue;
    W rest[40];
    put(rest, s + k);
    s = put(put(s, now[i]), rest) - 1;
    return;
  }
}
static void title(W *b, Text t) {              // in capitals, without the colon some of them end with
  W *e = b;
  upper(b, t, b + 60);
  while (*e) e++;
  while (e > b && (e[-1] == ' ' || e[-1] == ':')) *--e = 0;
  ours(b);
}
// Words in lines. Returns the middle of the next line; draws only down to `low`.
static float flow(float x, float y, Text s, float h, float width, float pitch, float low, U color) {
  W line[160], *e = line;
  float used = 0, gap = text_width(u"N N", h) - text_width(u"NN", h);
  if (s[0] == '-' && s[1] == ' ') { fill(x, y - 5, x + 10, y + 5, ESPN_RED, ESPN_RED); s += 2; x += 26; width -= 26; }
  while (*s) {
    W word[40], *w = word;
    while (*s == ' ') s++;
    while (*s && *s != ' ' && w < word + 38) *w++ = *s++;
    *w = 0;
    ours(word);
    if (w == word) break;
    float wide = text_width(word, h);
    if (e != line && (used + gap + wide > width || e + (w - word) > line + 150)) {
      if (y < low) text(x, y, line, h, width, color, LEFT);
      y += pitch; e = line; used = 0;
    }
    if (e != line) { *e++ = ' '; used += gap; }
    e = put(e, word);
    used += wide;
  }
  if (e != line) { if (y < low) text(x, y, line, h, width, color, LEFT); y += pitch; }
  return y;
}
static void loading(const Area *a) { glass(a->x0, a->y0, a->x1, a->y1, 0, 0); empty(a, u"LOADING THE GUIDE"); }
void books(U *menu) {
  Page p = {u"REFERENCE GUIDE", 0, 0, 0, PAGE_OWN_LIST, 0, 0, 0};
  Body o = page(menu, &p);
  if (!V(0xc8f0dc)) loading(&o.list);
  else {
    float w = (o.list.x1 - o.list.x0 - 54) / 4, low = o.list.y1 - 176;
    for (U b = 0; b < 4; b++) {
      float x = o.list.x0 + (w + 18) * (float)b, r = x + w, y = o.list.y0, l = x + 24, room = w - 48;
      const volatile Entry *e = ENTRIES(b);
      U chosen = b == BOOK, n = COUNT(b), all = 0, shown = 0;
      W s[64], *q;
      if (chosen) plate(x - 5, y - 5, r + 5, low + 5, 14, PAPER_WHITE), plate(x, y, r, low, 10, 0xff101114);
      else glass(x, y, r, low, 0, 0);
      text(l, y + 50, names[b], 34, room, chosen ? NOW : NORMAL, LEFT);
      put(put_number(s, (int)PAGES(b)), u" PAGES");
      text(l, y + 88, s, 20, room, OVER, LEFT);
      fill(l, y + 112, r - 24, y + 114, chosen ? ESPN_RED : RULE, chosen ? ESPN_RED : RULE);
      y += 142;
      for (U i = 0; i < n; i++) all += e[i].page > 1 && is(e[i].title);
      for (U i = 0; i < n && y < low - 56; i++) if (e[i].page > 1 && is(e[i].title)) {
        title(s, e[i].title);
        text(l, y, s, 20, room, chosen ? NORMAL : OVER, LEFT);
        y += 34; shown++;
      }
      if (all > shown) { q = put(s, u"AND "); q = put_number(q, (int)(all - shown)); put(q, u" MORE"); text(l, low - 26, s, 18, room, OVER, LEFT); }
    }
    // what the chosen book says about itself on its first page
    const volatile Entry *e = ENTRIES(BOOK & 3);
    float y = low + 38;
    glass(o.list.x0, low + 18, o.list.x1, o.list.y1, 0, 0);
    for (U i = 0; i < COUNT(BOOK & 3) && e[i].page == 1; i++) if (is(e[i].words)) y = flow(o.list.x0 + 28, y, e[i].words, 20, o.list.x1 - o.list.x0 - 56, 27.5f, o.list.y1 - 8, NORMAL);
  }
  prompt(B_A, u"OPEN BOOK");
  prompt(B_PAD, u"CHOOSE BOOK");
  prompt(B_B, u"BACK");
  page_end();
}
static void field(const Area *a, float line, float yards, float out) {    // out = the sidelines from the middle
  float mid = (a->x0 + a->x1) / 2 - (out < 1e5f ? 8 : 0), side = out < (a->x1 - a->x0) / 2 - 8 ? out : 0, x0 = side ? mid - side : a->x0, x1 = side ? mid + side : a->x1;
  plate(a->x0, a->y0, a->x1, a->y1, 10, 0xff16201c);
  if (side) fill(x0 - 3, a->y0, x0, a->y1, 0x70ffffff, 0x70ffffff), fill(x1, a->y0, x1 + 3, a->y1, 0x70ffffff, 0x70ffffff);
  for (int i = -9; i < 10; i++) {
    float y = line - yards * (float)i;
    U c = i ? 0x30ffffff : 0xff4a8fe0;
    if (y > a->y0 + 8 && y < a->y1 - 8) fill(x0, y - 1, x1, y + 1, c, c);
  }
}
// The game's own drawing of a play (0x144BA0, as in the play call screen), in its own true proportion on a dark field. Its camera
// (0xBD7120) has three stands, measured in the program: the line of scrimmage 0.564 down the pane for an offense, 0.694 for a
// defense, 0.0375 for a formation without a play, which it shows 2.24 times as large.
typedef U (__attribute__((regparm(1), stdcall)) *Drawing)(const float *, const float *, const float *, const float *, U, U, U, U, const U *, U, U, U, U, int, U,
                                                          float, const int *, float);
static U play_drawing(const Area *a, U package, U formation, U play) {
  // The colors of the call screen's play art (tools/playcall_look/diagram.c: YELLOW, GREY, RED), so the book teaches what one sees there:
  // the chosen route, blocks, blocks of the line, shadow (none), men who may catch, the others, unused, chosen defender; size of a man
  static const U colours[9] = {HOT, 0xffe2e9ef, 0xff969fa8, 0, 0xffffffff, 0xff969fa8, 0xff969fa8, 0xffff4038, 7};
  static const int nobody[2] = {-1, -1};
  U men[11];
  for (U i = 0; i < 11; i++) men[i] = 0;
  float k = 640 / page_w, v = 448.f / 960;
  U defense = *(volatile unsigned char *)(formation + 5) & 0xc0;
  float high = a->y1 - a->y0, down = play && defense ? 40 : 0;                   // a defense: room for the deep men's way back
  field(a, a->y0 + down + high * (!play ? .0375f : defense ? .694f : .564f), high * (play ? .0843f : .1887f), play ? .45f * (a->x1 - a->x0 - 20) : 1e4f);
  float l = (a->x0 + 2) * k, r = (a->x1 - 18) * k, top = (a->y0 + down) * v, low = (a->y1 + down) * v;
  float from[4] = {l, top, 0, 1}, to[4] = {r, low, 0, 1}, in[4] = {l, top, 0, 1};       // it writes into them
  usual_camera();
  ((void (FAST *)(const U *))0x165740)(colours);
  ((Drawing)0x144ba0)(from, in, to, in, PLAYS, package, formation, play, men, 0, 1, 0, 3, -1, 0, 10, nobody, 10);
  whole_picture();
  return defense;
}
// A package has no places on the field, only men: signs in rows, as the original writes them.
static void men_of(U package, const Area *a) {
  const Text sign[] = {position_short(3), position_short(9), position_short(7), position_short(8), u"DL", position_short(11), u"DB"};
  static const float row[] = {.38f, .38f, .7f, .7f, .7f, .43f, .16f};
  unsigned char kind[11];
  U many[7] = {0}, ends = 0, inside = 0;
  for (U i = 0; i < 11; i++) {
    U k = *(volatile unsigned char *)(package + 5 + i) & 31;
    kind[i] = k == 9 ? 0 : k == 8 ? 1 : k == 10 ? 2 : k == 11 ? 3 : k == 12 || k == 13 ? 4 : k == 14 || k == 15 ? 5 : k > 15 ? 6 : 7;
    if (kind[i] < 7) many[kind[i]]++;
    ends += k == 12; inside += k == 13;
  }
  if (ends == 2 && inside == 3 && many[5] == 2) { many[4] -= 2; many[5] += 2; }      // 3-4: the book lists its outside linebackers as ends
  float high = a->y1 - a->y0;
  field(a, a->y0 + high * (many[4] ? .85f : .24f), high * .2f, 1e6f);
  for (U first = 0; first < 7; first++) {
    U n = many[first], pair = first == 0 || first == 2 ? many[first + 1] : 0;
    if (first == 1 || first == 3) continue;
    float step = 106, x = (a->x0 + a->x1) / 2 - step * (float)(n + pair - 1) / 2, y = a->y0 + high * row[first];
    for (U i = 0; i < n + pair; i++, x += step) {
      plate(x - 44, y - 29, x + 44, y + 29, 12, PAPER_WHITE);
      text(x, y, sign[i < n ? first : first + 1], 30, 0, INK, MIDDLE);
    }
  }
}
static float key(float x, float y, U color, Text s, float room) {          // what a colour of the drawing means
  if (color) { plate(x, y - 8, x + 16, y + 8, 8, color); x += 26; }
  return x + text(x, y, s, 18, room, OVER, LEFT) + 34;
}
static void drawing(const volatile Entry *e, const Area *a) {
  typedef U (FAST *Find)(U, Text);
  U package = is(e->package) ? ((Find)0xe09d0)(PLAYS, e->package) : 0, formation = is(e->formation) ? ((Find)0xe0b00)(PLAYS, e->formation) : 0;
  U play = is(e->play) ? ((Find)0xe0b80)(PLAYS, e->play) : 0;
  float y = a->y1 + 38, x = a->x0 + 4;
  U offense = 0;
  for (U i = 0; i < 11; i++) { U m = package ? *(volatile unsigned char *)(package + 5 + i) & 31 : 0; offense |= m > 7 && m < 12; }
  if (package && !formation) {
    men_of(package, a);
    key(x, y, 0, offense ? u"WR WIDE RECEIVER   TE TIGHT END   RB RUNNING BACK   FB FULLBACK" : u"DL DEFENSIVE LINE   LB LINEBACKER   DB DEFENSIVE BACK", a->x1 - x);
    return;
  }
  if (!formation || play_drawing(a, package, formation, play)) return;          // a defense: all its men are drawn alike
  x = key(x, y, 0xffffffff, u"BACKS AND RECEIVERS", 300);
  x = key(x, y, 0xff969fa8, u"LINE AND QUARTERBACK", 300);
  U blocks = 0;                                  // "Run Block" Art and its three neighbours: only the line's blocks are drawn
  for (Text t = e->title; *t; t++) if (t[0] == 'B' && t[1] == 'l' && t[2] == 'o' && t[3] == 'c' && t[4] == 'k' && t[5] == '"') blocks = 1;
  if (play && !blocks) key(x, y, HOT, u"PLAYER TO WATCH", 240);
}
void book_page(U *menu) {
  U b = BOOK < 4 ? BOOK : 0, n = COUNT(b), at = AT(b), first = 0, last = 0, titles = 0;
  const volatile Entry *e = ENTRIES(b);
  W s[64];
  Page p = {u"REFERENCE GUIDE", 0, 0, 0, PAGE_OWN_LIST | PAGE_STRIP, names[b], 0, 0};
  Body o = page(menu, &p);
  if (!e || !n) { loading(&o.list); prompt(B_B, u"BACK"); page_end(); return; }
  if (at >= n) at = 0;
  U now = e[at].page;
  // contents: every title; those on the open page are lit, or the last one before it when the page only goes on
  U lit = 0, k = 0;
  for (U i = 0; i < n; i++) if (is(e[i].title)) {
    if (e[i].page <= now) { last = titles; if (!lit) first = titles; }
    lit |= e[i].page == now;
    titles++;
  }
  float x0 = o.list.x0, y0 = o.list.y0, x1 = o.list.x1, y1 = o.list.y1, cut = x0 + 400, pitch = 38;
  U rows = (U)((y1 - y0 - 28) / pitch), from = first > rows / 2 ? first - rows / 2 : 0;
  if (from + rows > titles) from = titles > rows ? titles - rows : 0;
  glass(x0, y0, cut, y1, 0, 0);
  k = 0;
  for (U i = 0; i < n; i++) if (is(e[i].title)) {
    if (k >= from && k < from + rows) {
      float y = y0 + 14 + pitch * ((float)(k - from) + .5f);
      U on = k >= first && k <= last;
      if (on) fill(x0 + 6, y - pitch / 2, cut - 6, y + pitch / 2, 0xff2c3036, 0xff2c3036), fill(x0 + 6, y - pitch / 2, x0 + 11, y + pitch / 2, ESPN_RED, ESPN_RED);
      title(s, e[i].title);
      text(x0 + 26, y, s, 19, cut - x0 - 90, on ? NOW : OVER, LEFT);
      number(cut - 18, y, (int)e[i].page, 18, on ? NORMAL : DONE, RIGHT);
    }
    k++;
  }
  // the open page
  float l = cut + 18 + 34, width = x1 - l - 34, y = y0 + 46, low = y1 - 14;
  glass(cut + 18, y0, x1, y1, 0, 0);
  U letters = 0, big;                             // a page with few words and no drawing: larger ones
  for (U i = at; i < n && e[i].page == now; i++) {
    if (e[i].kind < 3) letters += 999;
    for (Text t = e[i].words; t && *t; t++) letters++;
  }
  big = letters < 750;
  if (!lit && titles) {                            // the page goes on with the entry before
    U i = 0;
    for (k = 0; i < n; i++) if (is(e[i].title) && k++ == first) break;
    title(s, e[i].title);
    for (k = 0; s[k]; k++);
    put(s + k, u", CONTINUED");
    text(l, y, s, 22, width, OVER, LEFT);
    y += 48;
  }
  for (U i = at; i < n && e[i].page == now; i++) {
    const volatile Entry *f = e + i;
    if (is(f->title)) { if (i > at) y += 16; title(s, f->title); text(l, y, s, big ? 34 : 27, width, NOW, LEFT); y += big ? 56 : 42; }
    if (f->kind < 3) {
      Area a = {l, y - 10, l + 770, y - 10 + 750 / 1.41f};
      drawing(f, &a);
      l = a.x1 + 26; width = x1 - l - 22; y += 10;
    }
    if (is(f->words)) y = flow(l, y, f->words, big ? 27 : 21, width, big ? 42 : 33, low, NORMAL) + 12;
  }
  more_columns(&o, now - 1, PAGES(b));
  prompt(B_TRIGGERS, u"TURN PAGE");
  prompt(B_PAD, u"UP, DOWN: 10 PAGES");
  prompt(B_B, u"BACK");
  page_end();
}
// The pad turns pages too, ten at a time up and down; the original listens to the shoulders only (its action for every picture was
// empty). The last step is always the game's own, with its sound.
void FAST book_pad(U *menu) {
  U keys = ((U (FAST *)(U *, U, U))0xf3780)(menu, 0, 0), b = BOOK & 3, n = COUNT(b);
  const volatile Entry *e = ENTRIES(b);
  if (!e || !n || !(keys & 0xf000000)) return;
  U on = keys & 0xa000000, at = AT(b) < n ? AT(b) : 0;
  if (keys & 0x3000000) {
    int to = (int)e[at].page + (on ? 9 : -9), last = (int)PAGES(b);
    if (to > last - 1) to = last - 1;
    if (to < 2) to = 2;
    if (on ? to > (int)e[at].page : to < (int)e[at].page) for (U i = 0; i < n; i++) if ((int)e[i].page == to) { AT(b) = i; break; }
  }
  ((void (FAST *)(U *))(on ? 0x370da0 : 0x370e10))(menu);
}
