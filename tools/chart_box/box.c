/* The number on a field of the passing or the running chart (0x112F00), in the look of the pop-ups: dark glass, one thin light
   rim, bold white figures; a touchdown stands below in ESPN's red. Retail drew a flat black box with grey, narrow figures.
   Same place, same calls, same length at most. Nothing of its own is used by address, but the constants behind it: build.py links it at its place. */
typedef unsigned U;
typedef const unsigned short *Text;
#define FAST __attribute__((fastcall))
#define REGS(n) __attribute__((regparm(n)))
#define CALL(type, at) ((type)(at))

static void line(U *, Text, float, float, U, U);

__attribute__((regparm(1), stdcall, force_align_arg_pointer)) void box(void *spot, Text count, Text touchdowns) {
  float place[16] __attribute__((aligned(16))), at[4] __attribute__((aligned(16))), seen[4] __attribute__((aligned(16)));
  U font[32] __attribute__((aligned(16)));
  CALL(void REGS(3) (*)(float *, U, void *), 0x112420)(place, 0, spot);
  CALL(void REGS(3) (*)(float *, U, float *), 0x1116F0)(place, 0x4F8D40, at);
  CALL(float (FAST *)(U, float *, float *), 0x2AB40)(0xA97AE0, at, seen);
  U alpha = CALL(U REGS(1) (*)(void *), 0x111C20)(spot) >> 24;
  CALL(void (FAST *)(U *), 0x46920)(font);
  CALL(void (FAST *)(U *, U), 0x469B0)(font, CALL(U (FAST *)(U), 0xEF850)(7));
  if (*touchdowns) {
    line(font, touchdowns, seen[0], seen[1] + 12.5f, alpha, 0xA00C18);
    seen[1] -= 12.5f;
  }
  line(font, count, seen[0], seen[1], alpha, 0x101317);
}

static float wide(U *font, Text s) {                          /* in units of the font's own picture */
  return CALL(float (FAST *)(U *, Text, U), 0xF1C90)(font, s, 0);
}

static void line(U *font, Text s, float x, float y, U alpha, U ground) {
  float size = .60f, across = size * .585f, half = wide(font, s) * across * .5f;
  float m[16] __attribute__((aligned(16)));
  for (int i = 0; i < 3; i++) {                               /* the rim, then the glass one point inside it; corners cut */
    float in = i ? .55f : 0, w = half + 6.5f - in, h = 11.5f - in * 1.33f;
    if (i == 1) { w -= .9f; h += 1.2f; }
    CALL(void (FAST *)(U, U, float, float, float, float, float), 0x6BBE0)
        (i ? alpha * 3 / 4 << 24 | ground : alpha / 2 << 24 | 0xD8DCE2, 0, x - w, y - h, 1, 2 * w, 2 * h);
  }
  __builtin_memset(m, 0, sizeof m);
  m[0] = across; m[5] = size; m[10] = m[15] = 1;
  m[12] = x; m[13] = y - 17 * size; m[14] = 1;
  font[8] = alpha << 24 | 0xFFFFFF;
  font[24] = (U)m;
  font[25] = 3;                                               /* in the middle */
  font[5] = 0;                                                /* the pen: 0x47476 leaves it one line lower after every text */
  CALL(void (FAST *)(U *, Text), 0xF1C70)(font, s);
}
