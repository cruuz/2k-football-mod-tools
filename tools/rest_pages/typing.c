// Behind the keyboard where the game has no page to leave standing (its own menu with the page 0x536D24 "Edit Text"): jersey number,
// code and clip name. Stands in for the 2004 wallpaper (0x249F40 -> 0x6C080); the keyboard itself (create_pages) comes right after
// it and covers all below 246. For a jersey number the strip above tells what the game only says after FINISH: which are free.
#include "rest.h"
#define ASKED  V(0xac5940)
#define TYPED  ((const volatile W *)V(0xac5730))
#define NUMBER 0xe99648u                      // "Jersey Number"
#define TEAM   V(0xe3c0a0)                    // the team whose roster is open, the one the game's own check walks (0x2B8993)
static U wears(U man) { return V(man + 0x20) >> 3 & 127; }
void FAST typing_behind(U *menu) {           // in ECX, as the wallpaper it stands in for
  W title[32];
  title[0] = 0;
  upper(title, ASKED ? (Text)ASKED : u"NAME", (const W *)((U)title + 60));
  Page p = {title, 0, 0, 0, PAGE_OWN_LIST, 0, 0, 0};
  page(menu, &p);
  U team = TEAM;
  if (ASKED == NUMBER && team) {
    U men = *(const volatile unsigned char *)(team + 0x11c), typed = 0, digits = 0, who = 0, left = 100;
    unsigned char taken[100];
    for (U i = 0; i < 100; i++) taken[i] = 0;
    for (; TYPED && digits < 2 && TYPED[digits] >= '0' && TYPED[digits] <= '9'; digits++) typed = typed * 10 + TYPED[digits] - '0';
    for (U i = 0; i < men; i++) {
      U man = V(team + 4 * i), n = man ? wears(man) : 100;
      if (n > 99) continue;
      if (!taken[n]) left--;
      taken[n] = 1;
      if (digits && n == typed && !who) who = man;
    }
    text(100, 119, u"FREE NUMBERS", 22, 0, OVER, LEFT);
    if (digits) {
      W s[80], *e = put_number(put(s, u"NO. "), typed);
      if (who) {
        e = put(e, u" IS WORN BY ");
        for (U k = 0; k < 2; k++) { Text n = (Text)V(who + 0x10 + 4 * k); if (k) *e++ = ' '; if (n) e = upper(e, n, s + 76); }
        *e = 0;
      } else put(e, u" IS FREE");
      text(page_w - 100, 119, s, 22, 900, NOW, RIGHT);
    }
    // Three lines of the same number of figures, in columns.
    U a_line = (left + 2) / 3, at = 0;
    if (a_line < 20) a_line = 20;
    float pitch = (page_w - 200) / a_line;
    for (U n = 0; n < 100; n++)
      if (!taken[n]) { number(100 + pitch * (at % a_line), 162 + 34 * (at / a_line), n, 22, NOW, LEFT); at++; }
  }
  page_end();
}
