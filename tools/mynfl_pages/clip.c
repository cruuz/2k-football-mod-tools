// Stadium Music, a new clip: where it starts (0x52FD04) and where it ends (0x52FE64). The game drew an amplifier of 2004 with a
// row of prompts on it (0x359680, a picture and nothing else); its steps, its preview and its keys stay as they are.
#include "league.h"
enum { SOUNDTRACK = 0xaea100, TRACK = 0xaea104, START_AT = 0xaea108, END_AT = 0xaea10c, FROM = 0xaea110, UNTIL = 0xaea114, LENGTH = 0xaea118, PLAYING = 0xaea11c };
static void glass_at(float x0, float y0, float x1, float y1) { glass(x0, y0, x1, y1, 0, 0); }
static void minutes(W *s, U ms) {
  U sec = ms / 1000;
  s = put_number(s, sec / 60);
  *s++ = ':'; *s++ = '0' + sec % 60 / 10; *s++ = '0' + sec % 10; *s = 0;
}
// A time under its word; the one the person moves is lit.
static void time_box(float x0, float x1, Text word, U ms, U on) {
  W s[12];
  minutes(s, ms);
  if (on) plate(x0, 638, x1, 822, 8, NOW); else glass_at(x0, 638, x1, 822);
  text((x0 + x1) / 2, 680, word, 24, x1 - x0 - 30, on ? 0xff30363c : OVER, MIDDLE);
  text((x0 + x1) / 2, 754, s, 70, x1 - x0 - 30, on ? 0xff101214 : NOW, MIDDLE);
}
void FAST clip_page(U *menu) {
  U last = menu[2 * menu[0x100 / 4]] == 0x52fe64, now = V(PLAYING), song[5];
  W s[96];
  U a = V(START_AT), z = V(END_AT), all = V(LENGTH), here = 0;
  if (!all) all = 1;
  Page p = {u"CREATE CLIP", 0, 0, 0, PAGE_OWN_LIST, last ? u"SELECT END POINT" : u"SELECT START POINT", 0, 0};
  page(menu, &p);
  float l = 130, r = page_w - 130;
  glass_at(72, 110, page_w - 72, 326);
  Text album = ((Text (FAST *)(U))0x27f460)(V(SOUNDTRACK));
  ((void (FAST *)(U, U, U *))0x27ff20)(V(SOUNDTRACK), V(TRACK), song);
  Text name = ((Text (FAST *)(U *))0x27f9a0)(song);
  text(l, 160, u"TRACK", 22, 0, OVER, LEFT);
  text(l, 210, name ? name : u"", 48, r - l - 260, NOW, LEFT);
  put(put(s, u"SOUNDTRACK: "), album ? album : u"");
  text(l, 276, s, 26, r - l - 260, NORMAL, LEFT);
  text(r, 160, u"TRACK LENGTH", 22, 0, OVER, RIGHT);
  minutes(s, all); text(r, 210, s, 48, 0, NOW, RIGHT);

  glass_at(72, 342, page_w - 72, 622);
  float per = (r - l) / all, x0 = l + a * per, x1 = l + z * per, top = 440, low = 530;
  if (x1 > r) x1 = r;
  if (x1 < x0 + 4) x1 = x0 + 4;
  fill(l, top, r, low, 0xff343a40, 0xff23282d);
  fill(x0, top, x1, low, ESPN_RED, ESPN_RED);
  for (U i = 0, step = all > 240000 ? 60000 : 30000; i * step <= all; i++) {        // the track's own minutes under the bar
    float x = l + i * step * per;
    fill(x - 1, low + 8, x + 1, low + 20, OVER, OVER);
    if (x > r - 40 && i * step != all) continue;
    minutes(s, i * step); text(x, low + 40, s, 20, 0, OVER, MIDDLE);
  }
  for (U k = 0; k < 2; k++) {                                                     // its two ends: the lit one stands higher and has its word
    float x = k ? x1 : x0;
    U on = k == last;
    fill(x - 4, top - (on ? 26 : 10), x + 4, low + (on ? 10 : 6), on ? NOW : NORMAL, on ? NOW : NORMAL);
    if (on) {
      float half = 66, m = x < l + half ? l + half : x > r - half ? r - half : x;
      plate(m - half, top - 64, m + half, top - 26, 6, NOW);
      text(m, top - 45, k ? u"END" : u"START", 22, 0, 0xff101214, MIDDLE);
    }
  }
  if (now) {                                                                      // the game's own two conditions (0x35978D)
    here = ((U (*)(void))0x255000)();
    if (here >= V(FROM) && here <= V(UNTIL) && here <= all) fill(l + here * per - 2, top, l + here * per + 2, low, NOW, NOW); else here = 0;
  }
  float w = (page_w - 144 - 32) / 3;
  time_box(72, 72 + w, u"START", a, !last);
  time_box(88 + w, 88 + 2 * w, u"END", z, last);
  if (here) time_box(104 + 2 * w, page_w - 72, u"PREVIEW", here, 0); else time_box(104 + 2 * w, page_w - 72, u"CLIP LENGTH", z > a ? z - a : 0, 0);
  // The game writes its own prompts one after the other over every picture ("Press A to advance to selecting end point"): the words
  // of the page's table, laid into the menu when the page opens. Ours stand in the foot bar.
  for (U i = 0; i < 19; i++) V(menu[0x10c / 4] + 0x5ac + 4 * i) = 0;
  prompt(B_A, last ? u"NAME CLIP" : u"SET START");
  prompt(B_Y, now ? u"STOP" : u"PREVIEW");
  prompt(B_PAD, last ? u"MOVE END" : u"MOVE START");
  prompt(B_B, u"BACK");
  page_end();
}
