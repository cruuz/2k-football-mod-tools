#include "shown.h"
typedef U (FAST *One)(U);
int overall_now(U p) { return ((One)0xe6660)(p); }
int shown_overall(U p) {
  // The game's function reads only the record. The copy has no injury (word +0x28, bits 0 to 9).
  U copy[21];
  for (U i = 0; i < 21; i++) copy[i] = V(p + 4 * i);
  copy[10] &= ~0x3ffu;
  return overall_now((U)copy);
}
int shown_rating(U p, U r) {
  static const unsigned char at[] = {0x36, 0x37, 0x3c, 0x3d, 0x38, 0x39, 0x51, 0x50, 0x3a, 0x4b, 0x3b, 0x3e, 0x3f, 0x40,
                                     0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4a, 0x4c, 0x4e, 0x4f};
  return *(const unsigned char *)(p + at[r]);
}
U hurt(U p) { return V(p + 0x20) >> 31; }
U can_play_hurt(U p) { return hurt(p) && (V(p + 0x24) >> 28 & 7) != 4; }
U weeks_out(U p) { return V(p + 0x20) >> 22 & 255; }
Text injury_name(U p) { return (Text)((One)0xe66f0)(p); }
void hurt_cross(float x, float y) {
  fill(x - 7, y - 2, x + 7, y + 3, ESPN_RED, ESPN_RED);
  fill(x - 2, y - 7, x + 3, y + 7, ESPN_RED, ESPN_RED);
}
