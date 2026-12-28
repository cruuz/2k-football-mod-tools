// The moment a person's club has picked: the whole picture for two and a half seconds, then the draft room is back.
// It reads the league's own list of moves (0xE3F070, kind 4 = a draft pick) and writes nothing. Input goes on underneath.
#include "league.h"
extern void crest(U, float, float, float, float, U);
typedef struct { U key, left; } Moment;
Moment moment;
#define PICTURES 150
#define NEWEST (0xe3f070 + 12 * ((V(0xe3f06c) + 599) % 600))      // 0xE3F06C = where the next move goes; 0xE3F068 = first of last week

static U shade(U c, U n) {                         // n of 256 of a colour
  U v = 0xff000000;
  for (int i = 0; i < 24; i += 8) { U k = (c >> i & 255) * n >> 8; v |= (k > 255 ? 255 : k) << i; }
  return v;
}
static void big_logo(U team, float x, float y, float h, U tint) {
  W name[24];
  if (!V(team + 0x10c)) return;
  put(put(put(name, u"logo_s"), (Text)V(team + 0x10c)), u"_0");
  U t = ((Three)0x449e0)(0xe89dd0, 0x52545854, (U)name);
  if (t) crest(t, (x - h / 2) * 640 / page_w, (x + h / 2) * 640 / page_w, (y - h / 2) * 448 / 960, (y + h / 2) * 448 / 960, tint);
}
static W *hundredths(W *at, float v) {
  int n = (int)(v * 100 + .5f);
  at = put_number(at, n / 100);
  *at++ = '.'; *at++ = '0' + n / 10 % 10; *at++ = '0' + n % 10; *at = 0;
  return at;
}

// 1 = the picture is taken. Called before anything else of the draft room is drawn.
U draft_moment(U *menu) {
  U r = NEWEST, man = V(r + 4), team = V(r + 8), key = V(r) ^ man;
  if ((V(r) & 31) != 4) { moment.key = 1; moment.left = 0; return 0; }
  if (moment.key != key) {                         // the pick that stood there when the room opened is not news
    U first = !moment.key;
    moment.key = key;
    moment.left = !first && man && index_of(team) != NONE && ((One)0xc4d50)(team) ? PICTURES : 0;
  }
  if (!moment.left) return 0;
  float in = PICTURES - moment.left--, slow = in < 14 ? (14 - in) * (14 - in) : 0;       // comes in, then stands still
  U c = club_colour(team), face = ((Pair)0xe7170)(0xe6a3a0, man);
  Page p = {u" ", 0, u" ", 0, PAGE_OPEN, 0};
  W s[64];
  page(menu, &p);
  fill(0, 0, page_w, 960, shade(c, 250), shade(c, 90));
  slant(-300, 420, 0, 960, 0x30000000);
  slant(900, 1230, 0, 960, 0x16ffffff);
  slant(1230, 1900, 0, 960, 0x28000000);
  big_logo(team, page_w - 430, 246, 620, 0x30ffffff);       // ends above the glass: pictures lie in front of it
  float x = page_w - 780 + slow * 3, l = 96 - slow * 5;
  // Black glass under the name, as on the scorebar, the club's light at its ends.
  glass(56, 556, page_w - 56, 848, wing_colour(team), wing_colour(team));
  if (face) crest(face, x * 640 / page_w, (x + 700) * 640 / page_w, 145.f * 448 / 960, 845.f * 448 / 960, ~0u);
  fill(0, 898, page_w, 960, 0xff060708, 0xff060708);
  mark(96 + 80, 92, 40);
  shield(312, 92, 72);
  text(356, 92, u"NFL DRAFT", 34, 0, NOW, LEFT);
  logo(team, 186 - slow * 5, 350, 200);
  put_number(put(put_number(put(s, u"ROUND "), (V(r) >> 5 & 0xffff) + 1), u", PICK "), (V(r) >> 21 & 0x3ff) + 1);
  text(320 - slow * 5, 312, s, 26, 0, NOW, LEFT);
  put(put(put(s, u"THE "), NICK(team)), u" SELECT");
  text(320 - slow * 5, 376, s, 48, 640, NOW, LEFT);
  put(put(put(s, (Text)V(man + 0x10)), u" "), (Text)V(man + 0x14));
  text(l, 636, s, 72, 860, NOW, LEFT);
  U college = V(man);
  W *e = put(s, spot(B(man + 0x35)));
  if (college && V(college)) put(put(e, u", "), (Text)V(college));
  text(l, 716, s, 32, 860, NOW, LEFT);
  static const Text names[] = {u"40 YARD", u"BENCH", u"SHUTTLE"};
  for (int i = 0; i < 3; i++, l += 48) {
    float q = l;
    if (i == 1) put_number(s, ((One)0x31d110)(man));
    else hundredths(s, ((float (FAST *)(U))(i ? 0x31d210 : 0x31d0e0))(man));
    q += text(q, 800, names[i], 22, 0, NORMAL, LEFT) + 16;
    l = q + text(q, 800, s, 32, 0, NOW, LEFT);
  }
  if (ticker_draw) { Area a = {206, 901, page_w, 960}; ticker_draw(&a, moment.left); in_front(2); mark(140, 928, 22); in_front(0); }
  ((void (FAST *)(U))0x2ac80)(((U (*)(void))0x69180)());
  return 1;
}
