// The box under the player tables of Create Team, Team Needs, the combine and the free agents' wire: how many men the club
// has at every position and how many it should have, as the old page wrote it (0x36FCA0, 0x36FD50). Linked with the player
// tables (tools/roster_table), which draw the rest of these pages.
#include "../menu_look/menu.h"
#include "../mynfl_pages/spot.h"
typedef U (FAST *One)(U);
typedef U (FAST *Two)(U, U);
#define NEW_TEAM V(0xc8f7ec)
#define MARKED ((const U *)0xc8f658)          // the men with a check mark, not signed yet, and how many (at most 100)
#define MARKS V(0xc8f654)
U marked(U man) { for (U i = 0; i < MARKS && i < 100; i++) if (MARKED[i] == man) return 1; return 0; }
// the middle between the game's most and fewest; while the draft runs the men the club has picked count too
static U needed(U c) { return (((One)0x2bd400)(c) + ((One)0x2bd410)(c)) / 2; }
static U held(U club, U c) { return ((Two)0xc3cb0)(club, c) + (((U (*)(void))0xc4bb0)() == 5 ? ((Two)0x323090)(c, club) : 0); }
void needs_box(const Area *a, U club, U choose) {
  static const unsigned char order[] = {0, 7, 8, 3, 9, 14, 13, 12, 16, 15, 11, 10, 4, 5, 6, 1, 2};     // offense, defense, kickers
  U have[17], show[17], n = 0, men = *(volatile unsigned char *)(club + 0x11c), extra = choose ? MARKS : 0;
  W s[40];
  glass(a->x0, a->y0, a->x1, a->y1, wing_colour(club), 0);
  for (U i = 0; i < 17; i++) {
    U c = order[i];
    have[i] = held(club, c);
    for (U k = 0; k < extra && k < 100; k++) have[i] += *(volatile unsigned char *)(MARKED[k] + 0x35) == c;
    if (needed(c) || have[i]) show[n++] = i;                          // our discs keep all linebackers at one position
  }
  float x = a->x0 + 24, y = a->y0 + 26, low = a->y0 + 69;
  // the page's own two limits (0x36FD50, 0x31AD00); club + 0x11C counts the active men only, no practice squad, no injured reserve
  text(x, y, u"ROSTER", 18, 0, OVER, LEFT);
  number(x, low, men + extra, 34, men + extra < 42 || men + extra > (choose ? 54u : 53u) ? 0xffff5a5a : NOW, LEFT);
  text(x, a->y1 - 22, choose ? u"42 TO 54" : u"42 TO 53", 18, 0, OVER, LEFT);
  text(x + 150, low, u"HAVE / NEED", 18, 0, OVER, LEFT);
  float from = x + 326, step = (a->x1 - 24 - from) / n;
  for (U i = 0; i < n; i++) {
    U c = order[show[i]], h = have[show[i]], want = needed(c);
    float m = from + step * (i + .5f);
    text(m, y, spot(c), 18, step - 8, OVER, MIDDLE);
    put_number(put(put_number(s, h), u"/"), want);
    text(m, low, s, 26, step - 8, !h && want ? 0xffff5a5a : h < want ? 0xffffa3a3 : NOW, MIDDLE);
  }
}
