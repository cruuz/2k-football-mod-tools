// Marks of earlier years that cannot be read on the ground they stand on. They are P8 pictures, so the program changes the colours of
// the copy that is loaded (as menu_look/wall.c does with the menus' ground); the disc keeps its picture. Used by the pages before a
// game (old_mark.h) and, in the game, by old_club_marks/marks.c.
//   WHITE  the Giants' blue word of 1956 to 1999: white as on their helmet, with its light and shadow
//   ANCHOR the Seamen's anchor, which has next to no red, loses the ground and the lettering around it, which have
//   GOLD   the Saints' dark lily in a uniform's file: the gold the same file of 2006 has, its white rim stays
// READABLE_BODY 0: only the names, for a program whose entry has to stand before every other function; it takes the body behind it.
#ifndef READABLE_BODY
#define READABLE_BODY 1
#endif
#ifndef COLOUR
enum { WHITE_MARK = 1, ANCHOR_MARK, GOLD_MARK };
#define COLOUR(a) (*(volatile unsigned *)(a))
static void readable(unsigned picture, unsigned how);
#endif
#if READABLE_BODY
static void readable(unsigned picture, unsigned how) {
  unsigned colours = COLOUR(picture + 8);
  if (!how || !colours || (COLOUR(picture + 12) >> 8 & 255) != 0x0b) return;
  for (unsigned at = colours; at < colours + 1024; at += 4) {
    unsigned v = COLOUR(at), red = v >> 16 & 255, blue = v & 255, light = blue * 255 / 154;
    if (how == ANCHOR_MARK) COLOUR(at) = (v & 0xffffff) | (red > 23 ? 0 : red < 9 ? 255 : (24 - red) * 16) << 24;
    else if (how == WHITE_MARK) { if (blue > red + 20 && v >> 24) COLOUR(at) = (v & 0xff000000) | (light > 255 ? 255 : light) * 0x10101; }
    else if (v >> 24 > 249 && blue >= red && red < 200) {                  // from the dark body to the white rim: from gold to white
      unsigned t = red < 24 ? 0 : red - 24;
      COLOUR(at) = (v & 0xff000000) | (209 + 46 * t / 231) << 16 | (184 + 71 * t / 231) << 8 | (131 + 124 * t / 231);
    }
  }
}
#endif
