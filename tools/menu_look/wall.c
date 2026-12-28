// The studio wall before a game: both clubs' light in the wall's own palette, and the word LOADING in the menus' letters.
#include "menu.h"
#define KIND  V(0xA9288C)              // 1, 2 = studio, 3 = the two clubs' scene, 4 = First Person Football, 5, 6 = buttons
#define SCENE V(0xA92890)
#define HOME  V(0xE5FE68)              // helmet on the right (0xF47F0)
#define AWAY  V(0xE5FE6C)              // helmet on the left
enum { LIGHT = 72 };                   // entries of each club: 0-71 left, 72-143 right (tools/loading_show/art.py)
enum { LIFT = 20 };                    // the game shows a picture's value less 20 (measured on its own stills, 12/24)
extern U wall_colour(U team);
extern U club_colour(U team);
static U bright(U c, U by) {                // every part times by / 256, never over full
  U v = 0xff000000;
  for (U i = 0; i < 24; i += 8) { U k = (c >> i & 255) * by >> 8; v |= (k > 255 ? 255 : k) << i; }
  return v;
}
// The light of a club on the wall. Dark green clubs (Green Bay, the Jets, Philadelphia) keep their own deep green, lit up:
// the scorebar's glow is a pale mint on a surface as large as this. A gold second colour is bright gold, not brown.
static U light(U team, U c, U second) {
  if (second) return (c >> 16 & 255) > (c >> 8 & 255) && (c >> 8 & 255) > (c & 255) * 2 ? bright(c, 256 * 255 / (c >> 16 & 255)) : c;
  U own = club_colour(team), r = own >> 16 & 255, g = own >> 8 & 255, b = own & 255;
  return g < 0x60 && g > r * 2 && g * 5 > b * 4 ? bright(own, 400) : wall_colour(team);
}
U club_light(U team) { return light(team, 0, 0); }
// Where the foot of the wall is on the screen, in every shot. The game's own sum (0x2AB40) with the camera that draws the room;
// its viewport stands in the same block. Two points of the wall: the middle of the foot, and the lettering above it for the size.
extern char state[];                       // the core's own block of 512 bytes; its last 64 are the wall's
#define FOOT ((float *)(state + 448))      // middle of the foot x, y, and how large the wall is against the close shot
static void foot(void) {
  static const float at[2][3] = {{-344.66f, 49, -293.62f}, {-344.66f, 197.65f, -293.62f}};
  const float *view = (const float *)(0xA6AFC0 + 0x250);        // left, top, , , right, bottom, in points of the picture (at 0x230 is the room's own window)
  float p[2][4];
  for (U i = 0; i < 2; i++) {
    ((float FAST (*)(U, const float *, float *))0x2AB40)(0xA6AFC0, at[i], p[i]);   // gives a number back on the x87 stack: never void
    p[i][0] = (p[i][0] - view[0]) / (view[4] - view[0]) * page_w;
    p[i][1] = (p[i][1] - view[1]) / (view[5] - view[1]) * 960;
  }
  float x = p[0][0], y = p[0][1], by = (y - p[1][1]) / 708;
  U good = by > .25f && by < 1.4f && x > 100 && x < page_w - 100 && y > 400 && y < 920;
  FOOT[0] = good ? x : page_w / 2; FOOT[1] = good ? y : 850; FOOT[2] = good ? by : 1;     // no sense in it: the close shot's place
}
// The helmets are pictures of their own. The game hangs them on the wall when it moves the room on (0xF49B8), and it draws the
// room once before that: the first picture after the cut had a white wall (seen 12/24 and 12/25). Hung here as well, so that
// picture has them too; dark glass while one is missing. The game's stand-in (0xE6BD8C) is none.
static void helmets(U material) {
  U none = ((U FAST (*)(U, U, U))0x449E0)(0, 0x52545854, 0xE6BD8C);
  for (U k = 0; k < 2; k++) {                                   // bermanlogoa, bermanlogob
    U own = V(0xA94AE4 - 4 * k);
    material += 128;
    V(material + 0x18) = 0xff1c1d20;
    if (own && own != none) V(material + 0x18) = -1, V(material + 0x30) = own;
  }
}
// Called instead of the scene's drawing (0xF4C82), every picture: the same numbers again cost nothing.
void FAST wall_lights(U scene) {
  U material = V(scene + 0x20), picture = material ? V(material + 0x30) : 0, palette = picture ? V(picture + 8) : 0;
  if (!palette || V(palette + 4 * 255) != 0xff4c4157) return;   // not our wall (last entry = our mark)
  helmets(material);
  foot();
  Sides s;
  sides(AWAY, HOME, &s);
  for (U k = 0; k < 2; k++) {
    U team = k ? HOME : AWAY, c = light(team, s.wing[k], s.wing[k] != wing_colour(team));
    for (U i = 0; i < LIGHT; i++) {
      U v = 0xff000000, t = i * 256 / (LIGHT - 1);
      static const unsigned char glass[] = {14, 11, 10};
      for (U j = 0; j < 3; j++) { U part = ((glass[j] * (256 - t) + (c >> 8 * j & 255) * t) >> 8) + LIFT; v |= (part > 255 ? 255 : part) << 8 * j; }
      V(palette + 4 * (k * LIGHT + i)) = v;
    }
  }
}
U skip_ready(void) { return V(0xA92880) == 2 && !((U (*)(void))0x63CA0)(); }
// Instead of the game's label (0xF4EB5): on the wall in our letters, on the pages of buttons the page has its own.
U FAST loading_word(U label, Text words) {
  U kind = KIND;
  if (kind == 5 || kind == 6) return 1;
  if (kind != 1 && kind != 2) return 0;
  whole_picture();
  float x = FOOT[0], y = FOOT[1], by = FOOT[2] < .68f ? .68f : FOOT[2] > 1 ? 1 : FOOT[2];
  if (skip_ready()) {
    button(B_A, x - 62 * by, y, 34 * by);
    text(x - 18 * by, y, u"SKIP", 32 * by, 0, NOW, LEFT);
  } else text(x, y, u"LOADING", 32 * by, 0, NOW, MIDDLE);
  usual_camera();
  return 1;
}
