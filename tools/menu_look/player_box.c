// The lit box with one player: club light from both ends, the club's logo, his photo, name large, position in the
// holder, his overall as the one big number. Height 150 to 240, width from 1100 on (a 4:3 page has 1136).
#include "positions.h"
#include "shown.h"
typedef U (FAST *F1)(U);
#define B(a) (*(volatile unsigned char *)(a))

#define LEAGUE_BLUE 0xff2f7bf0

Text spelled(Text s) { return position_spelled(s); }      // the game's short position, in words for the holder
W *feet(W *b, U p) {
  U inches = B(p + 0x2b);
  b = put_number(b, inches / 12); *b++ = '-';
  return put_number(b, inches % 12);
}

// Does the game's archive of photos hold his? Its own question (0xE7240), so that every number counts: the real headshots begin at
// 30000, the rookies' faces at 10000. Number 0 is nobody's: the disc has a picture "0000", some man's of 2004. 0 also while the archive
// is not open.
static U photographed(U man) { return man && *(volatile unsigned short *)(man + 6) ? ((U (FAST *)(U, U))0xe7240)(0xe6a3a0, man) : 0; }
void person_box(const Area *a, const Person *who, Area *facts) {
  float high = a->y1 - a->y0, wide = a->x1 - a->x0, s = high / 178;           // sizes for 178
  U p = who->player, team = who->team, light = team ? wing_colour(team) : LEAGUE_BLUE;
  W b[64], *e;
  glass(a->x0, a->y0, a->x1, a->y1, light, light);
  float x = a->x0 + 24, mid = (a->y0 + a->y1) / 2;
  if (wide > 1300) {
    if (team) logo(team, x + 66 * s, mid, 136 * s); else shield(x + 58 * s, mid, 128 * s);
    x += 150 * s;
  }
  Area face = {x, a->y0 + 10 * s, x + high - 20 * s, a->y1 - 10 * s};
  if (photographed(p)) { photo(&face, p, team); x = face.x1 + 28; }
  else if (wide > 1300) x += 14 * s;                          // no picture of him, or a page without the game's photos: the logo stands there already
  else { if (team) logo(team, (face.x0 + face.x1) / 2, mid, 136 * s); else shield((face.x0 + face.x1) / 2, mid, 128 * s); x = face.x1 + 28; }

  float end = a->x1 - 24, middle = end - 118;                 // his number, under the holder with his position
  Text place = who->above ? who->above : spelled((Text)((F1)0xe5fc0)(p)), below = who->below;
  if (team) holder(middle, a->y0 + 1, 232, 38 * s, team, place, 18);
  else holder_in(middle, a->y0 + 1, 232, 38 * s, 0xff123a86, place, 18);
#ifdef PERSON_RING                 // his overall as the ring (menu.h 6a); any other number, or a disc without the ring, as before
  U ring = who->big >= 0 && who->big_word && *who->big_word == 'O' && RING_THERE;
  if (ring) rating_ring(middle, a->y0 + (below ? 82 : 108) * s, (below ? 41 : 61) * s, who->big, can_play_hurt(p) ? overall_now(p) : -1);
  else
#endif
  if (who->big >= 0) {
    number(middle, a->y0 + (below ? 84 : 90) * s, who->big, (below ? 52 : 60) * s, NOW, MIDDLE);
    if (!below) text(middle, a->y1 - 26 * s, who->big_word, 18, 0, NORMAL, MIDDLE);
  }
  if (below) capsule(middle, who->big >= 0 ? a->y1 - 32 * s : mid + 12 * s, 200, 40 * s, below, 19);

  e = b;
  for (int k = 0; k < 2; k++) {
    if (k) *e++ = ' ';
    for (Text n = (Text)V(p + 0x10 + 4 * k); n && *n && e < b + 60; n++) *e++ = *n >= 'a' && *n <= 'z' ? *n - 32 : *n;
  }
  *e = 0;
  end = middle - 150;
  float h = 33 * s, most = wide > 1300 ? 460 : end - x;      // the page may put figures right of it; a long name gets smaller, not narrower
  while (h > 20 && text_width(b, h) > most) h -= 1;
  text(x, a->y0 + 40 * s, b, h, 0, NOW, LEFT);
  float m = a->y0 + 83 * s;
  e = put_number(put(b, u"NO. "), V(p + 0x20) >> 3 & 127);
  float at = x, gap = who->more ? 17 : 28;                    // five things in the line stand closer
  if (who->big >= 0 && V(p + 0x20) >> 3 & 127) at += text(x, m, b, 18, 0, NORMAL, LEFT) + gap;
  feet(b, p);
  at += text(at, m, b, 18, 0, NORMAL, LEFT) + gap;
  put(put_number(b, B(p + 0x2a) + 150), u" LB");
  at += text(at, m, b, 18, 0, NORMAL, LEFT) + gap;
  U year = V(p + 0x24) >> 8 & 31;
  if (who->big < 0) *b = 0; else if (year == 1) put(b, u"ROOKIE"); else if (year) put_number(put(b, u"YEAR "), year); else *b = 0;
  at += text(at, m, b, 18, 0, NORMAL, LEFT) + (*b ? gap : 0);
  if (who->more) text(at, m, who->more, 18, 0, NOW, LEFT);
  if (facts) *facts = (Area){x, a->y0 + 106 * s, end, a->y1 - 12 * s};
}
void player_box(const Area *a, U p, U team, Text above, Text below, Area *facts) {
  Person who = {p, team, above, below, shown_overall(p), u"OVERALL", 0};
  person_box(a, &who, facts);
}
