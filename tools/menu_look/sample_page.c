// The smallest page in the shared look: one list, one side panel. Copy it, don't copy the core.
#include "menu.h"
U FAST sample_page(U *menu) {
  static const Text names[] = {u"FIRST ROW", u"CHOSEN ROW", u"ROW THAT COUNTS NOW", u"ROW THAT IS OVER"};
  U team = V(0xe576cc);
  Page p = {u"PAGE TITLE", team, u"ONE FACT", 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER | PAGE_STRIP, u"SUBTITLE", 0, 0};
  Body b = page(menu, &p);                                  // title band, ground, glass of the list
  float x0 = b.list.x0, x1 = b.list.x1, y = 154;            // list = the glass, edge to edge
  text(96, 130, u"COLUMN HEAD", 18, 0, OVER, LEFT);
  heads_line(x0, x1, 148);
  for (U i = 0; i < 4; i++, y += 48) {
    U chosen = i == 1;
    Row r = row(x0, x1, y, y + 48, i == 2 ? ROW_NEXT : i == 3 ? ROW_DONE : ROW_COMING, chosen);
    text(96, y + 24, names[i], 24, 500, r.text, LEFT);      // letters in the colours row() gives back
    number(x1 - 16, y + 24, 90 - i, 24, r.soft, RIGHT);
  }
  if (b.panel.x1 > b.panel.x0) {                            // no side panel on a 4:3 build
    float l = b.panel.x0, r = b.panel.x1, mid = (l + r) / 2;
    glass(l, 110, r, 344, wing_colour(team), 0);            // light only at the club's end; 0 = none
    holder(mid, 111, 156, 44, team, u"HOLDER", 20);
    capsule(mid, 196, 150, 46, u"CAPSULE", 24);
    logo(team, l + 122, 190, 144);
    glass(l, 356, r, b.panel.y1, 0, 0);
    heading(l + 28, r - 28, 388, u"SECTION");
  }
  prompt(B_A, u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
  return 1;
}
