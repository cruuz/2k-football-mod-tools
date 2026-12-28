// Two pages the game's own servers left behind. Part of profile.c. The menu rows and B stay the game's.
//   0x5406D8 was Game Registration (an address of 2004): GET THE MOD, where this version comes from.
//   0x525FCC was the Xbox Live sign-in: ONLINE, COMING SOON. Its own action list is silent (nfl2k5_profile_pages.py), so nothing
//   is asked, loaded or signed in, and no page behind it can be reached.
#include "qr.h"
#define ONLINE 0x525fcc
#define REGISTRATION 0x5406d8
#define TROPHY_ROOM 0x524fa0           // crib.c draws it, here only its old button line ends
extern void quads(U *);

static void corner(float x, float y) {
  float v[] = {x * (640.f / page_w), y * (448.f / 960), 30, 1};
  ((void (FAST *)(float *))0x2ca70)(v);
}

static void online_page(U *menu) {
  Page p = {u"ONLINE", 0, 0, 0, PAGE_TICKER, 0, 0, 0};
  page(menu, &p);
  float mid = (X0 + S1) / 2;
  shield(mid, 326, 220);
  text(mid, 536, u"COMING SOON", 76, S1 - X0 - 200, NOW, MIDDLE);
  fill(mid - 60, 606, mid + 60, 610, ESPN_RED, ESPN_RED);
  prompt(B_A, u"");
  prompt(B_START, u"");
  prompt(B_B, u"BACK");
  page_end();
}

// The address as a square a phone reads: black on white, four modules of white around it.
static void square(float x, float y, float m) {
  fill(x, y, x + (QR_SIDE + 8) * m, y + (QR_SIDE + 8) * m, 0xffffffff, 0xffffffff);
  x += 4 * m;
  y += 4 * m;
  for (U row = 0; row < QR_SIDE; row += 4) {
    U mat[40];
    quads(mat);
    ((void (FAST *)(U))0x2cbe0)(lift(0xff000000));
    for (U r = row; r < row + 4 && r < QR_SIDE; r++) for (U c = 0; c < QR_SIDE; c++) {
      U from = c;
      while (c < QR_SIDE && qr_rows[r][c >> 5] >> (c & 31) & 1) c++;
      if (c == from) continue;
      float x0 = x + from * m, x1 = x + c * m, y0 = y + r * m, y1 = y0 + m;
      corner(x0, y0); corner(x1, y0); corner(x1, y1); corner(x0, y1);
    }
    ((void (*)(void))0x2ca00)();
  }
}

static void registration_page(U *menu) {
  static const Text there[] = {u"NEW VERSIONS", u"THE EDITOR", u"HELP"};
  Page p = {u"GET THE MOD", 0, 0, 0, PAGE_TICKER, 0, 0, 0};
  page(menu, &p);
  float m = 12, side = (QR_SIDE + 8) * m, x = X0 + 56, qx = S1 - 56 - side, room = qx - 64 - x;
  shield(x + 92, 284, 212);
  text(x + 220, 248, u"SOFTDRINK 2K28", 72, room - 220, NOW, LEFT);
  text(x + 220, 334, u"THE FREE MOD FOR ESPN NFL 2K5", 30, room - 220, NORMAL, LEFT);
  rule(x, x + room, 436);
  text(x, 492, u"GITHUB.COM/CRUUZ/", 54, room, NOW, LEFT);
  text(x, 574, u"2K-FOOTBALL-MOD-TOOLS", 54, room, NOW, LEFT);
  rule(x, x + room, 646);
  for (U i = 0; i < 3; i++) {
    float at = x + room * (i ? i == 1 ? .37f : .69f : 0);
    fill(at, 690, at + 6, 726, ESPN_RED, ESPN_RED);
    text(at + 24, 708, there[i], 26, room / 3 - 30, NORMAL, LEFT);
  }
  square(qx, 200, m);
  text(qx + side / 2, 200 + side + 42, u"SCAN WITH YOUR PHONE", 24, side, NORMAL, MIDDLE);
  prompt(B_B, u"BACK");
  page_end();
}
