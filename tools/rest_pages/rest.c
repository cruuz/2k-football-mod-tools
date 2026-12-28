// The last pages of the game that still had art of 2004: tree, awards, league set-up and so on. The game keeps every
// value, cursor and button; this handler stands in for its page handler 0xF3DA0 and draws the picture itself.
#include "rest.h"
typedef struct { U page; void (*draw)(U *menu); } Entry;
static const Entry entry[] = {{0x589ad8, playoff_tree}, {0x561750, awards}, {0x52abe0, customize_league}, {0x52c6fc, controller_setup},
  {0x55d2c8, lineup}, {0x55d4b8, lineup}, {0x55d6a8, lineup}, {0x53c5f0, rookie_card},
  {0x52a5b0, bracket}, {0x57d070, bracket}, {0x57cea8, bracket}, {0x533230, chart_card},
  {0x583b18, books}, {0x583ce0, book_page}, {0x583950, credits},
  {0x585048, coach_matchup}, {0x5852d8, coach_matchup}};

// The game writes names as in a book, the pages in capitals; end = last place in the buffer.
W *upper(W *at, Text s, const W *end) {
  for (; s && *s && at < end; s++) *at++ = *s >= 'a' && *s <= 'z' ? *s - 32 : *s;
  *at = 0;
  return at;
}
// The number of this season's Super Bowl, in the league's own numerals. The first season stands in the program (0x3204AD,
// eleven more than it), the seasons since then at 0xE576B8; Super Bowl I closed the season of 1966.
W *super_bowl(W *at) {
  static const unsigned char value[] = {100, 90, 50, 40, 10, 9, 5, 4, 1};
  static const Text sign[] = {u"C", u"XC", u"L", u"XL", u"X", u"IX", u"V", u"IV", u"I"};
  int n = (int)V(0x3204ad) - 11 + (int)V(0xe576b8) - 1965;
  *at = 0;
  if (n < 1 || n > 300) return at;
  for (U i = 0; i < 9; i++) while (n >= value[i]) { at = put(at, sign[i]); n -= value[i]; }
  return at;
}
// A mark at its full 256 points. LOGOS is open on every menu page and keeps 14 of them; the core's own logo() takes the 64
// point ones in MyNFL, right for rows and far too small for a wall. Nothing until it has come from the disc.
#define SX (640 / page_w)
#define SY (448.f / 960)
extern void crest(U, float, float, float, float, U);
void big_mark(Text code, float x, float y, float h) {
  W name[24];
  if (!code) return;
  put(put(put(name, u"logo_"), code), u"_0");
  U t = ((U (FAST *)(Text, U, Text))0x449e0)(u"LOGOS", 0x52545854, name);
  if (t) crest(t, (x - h / 2) * SX, (x + h / 2) * SX, (y - h / 2) * SY, (y + h / 2) * SY, ~0u);
}
void big_logo(U team, float x, float y, float h) { if (team) big_mark((Text)V(team + 0x10c), x, y, h); }
// The mark of this season's Super Bowl: the real one, our own design up to LXX, after that the league's without a number.
void bowl_mark(float x, float y, float h) {
  W n[16];
  super_bowl(n);
  int k = (int)V(0x3204ad) - 11 + (int)V(0xe576b8) - 1965;
  big_mark(k >= 61 && k <= 70 ? n : u"SB", x, y, h);
}
U FAST nothing(U a, U b) { (void)a; (void)b; return 1; }
U FAST rest_page(U *menu, U message) {
  U page = menu[2 * menu[64]];
  if (message == 7 || message == 9) return 1;            // the old title bar and scene
  if (message != 8) {
    U r = ((U (FAST *)(U *, U))0xf3da0)(menu, message);
    if (message == 6 && page == 0x561750 && menu[2 * menu[64]] == page) awards_keys(menu);
    return r;
  }
  for (U i = 0; i < sizeof entry / sizeof *entry; i++) if (entry[i].page == page) entry[i].draw(menu);
  return 1;
}
