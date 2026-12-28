// STAND-IN for pictures only, never installed: the week's scores from the game's own table. The real ticker is a2da8's.
#include "menu.h"
typedef U (FAST *Pair)(U, U);
void ticker_draw(const Area *a, U frame) {
  U w = league_week() - 1;
  float x = a->x0 + 220, y = 929;
  (void)frame;
  slant(a->x0, a->x0 + 5, 914, 946, ESPN_RED);
  text(a->x0 + 30, y, u"SCORES", 20, 0, NORMAL, LEFT);
  for (U g = 0; g < 17 && x < a->x1; g++) {
    if (((Pair)0xc4fd0)(w, g) != 3) continue;
    U t[] = {((Pair)0xc4e20)(w, g), ((Pair)0xc4e00)(w, g)};
    int s[] = {((Pair)0xc5150)(w, g), ((Pair)0xc5110)(w, g)};
    for (int i = 0; i < 2; i++) {
      U c = s[i] >= s[!i] ? NORMAL : DONE;
      x += text(x, y, (Text)V(t[i] + 0x104), 20, 0, c, LEFT) + 12;
      x += number(x, y, s[i], 20, c, LEFT) + 22;
    }
    x += 26;
  }
}

// Only so that the pictures link without the GameCast pages.
__attribute__((weak)) U gamecast_head(void) { return 0; }
__attribute__((weak)) void look_again(void) {}     // for a viewer without schedule.c
