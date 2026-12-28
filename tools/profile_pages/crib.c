// The Trophy Room (once "The Crib"). The room, its light, camera, buttons and trophies stay the game's; everything written over
// them is ours. The game keeps which part of the room is up in 0xAC7448 and draws it from 0x275D05: that place calls crib().
#include "shapes.h"
#define F(a) (*(volatile float *)(a))
#define STATE V(0xac7448)
#define VIP V(0xac7454)
#define KIND V(0xac8634)               // User Play, User Game, ... Menu; 7 (Timelock) is never shown
#define LIST 0x524dd8                  // START in the room: User Card, Milestone Info, Exit
#define MILESTONES 254
#define TOP 110.f
#define LOW 836.f
typedef U (FAST *Two)(U, U);
static const unsigned char first[] = {0, 28, 72, 112, 147, 182, 214, 234, 235, 254};      // 0x26FAC0

static Text kind_name(U k) { return (Text)V(0x4f7f04 + 4 * k); }
static U done(U i) { return ((U (FAST *)(U, U, U))0x192780)(VIP, i, 0); }
static void what(U i, W *s) { ((void (FAST *)(U, W *, U))0x110d90)(i, s, 1); }          // the words of one milestone
static U count(U k) { U n = 0; for (U i = first[k]; i < first[k + 1]; i++) n += done(i); return n; }
static U all_done(void) { U n = 0; for (U k = 0; k < 9; k++) if (k != 7) n += count(k); return n; }
static Text name(void) { return VIP ? (Text)(VIP + 4) : u""; }
static W *of(W *s, U a, U b) { return put_number(put(put_number(s, a), u" OF "), b); }
static W *share(W *s, U a, U b) { return put(put_number(s, b ? a * 100 / b : 0), u"%"); }      // cut off as the game does it
static Text best(U i, Text *kind) {    // 0x26E4F0: the VIP's own mark in what this group of milestones asks for
  static const U ask[] = {0x1969a0, 0x196a00, 0x196a60, 0x196ac0, 0x196b20, 0x196b80, 0x196be0, 0x194600, 0x1945a0, 0x196640,
                          0x1966a0, 0x196700, 0x196760, 0x1967c0, 0x196820, 0x196880, 0x1968e0, 0x196940, 0, 0x196280,
                          0x1962d0, 0x1964b0, 0x196500, 0x1963c0, 0x192890, 0x196550, 0x1965a0, 0x1965f0};
  static W number_[12];
  U g = ((U (FAST *)(U))0x10e7e0)(i);
  if (g > 27) return 0;
  U sort = *(volatile unsigned char *)(0x26e89c + g);
  *kind = sort == 0 ? u"LONGEST" : sort == 1 ? u"BEST" : u"TOTAL";
  if (g == 18) { put_number(number_, V(VIP + 0x1228)); return number_; }
  return ((Text (FAST *)(U))ask[g])(VIP);
}
static int zone;                       // the console's own clock against the stored time, in seconds (0x374F0), asked once a picture
static void ask_zone(void) { zone = ((int (*)(void))0x37240)() * 60 + (((U (*)(void))0x37270)() ? 3600 : 0); }
static U reached_on(U i, W *s) {       // the day the console wrote down with it, 1024 steps a second
  U year, month, day, hour, minute, second, low = V(VIP + 0x70 + 16 * i), high = V(VIP + 0x74 + 16 * i);
  if (!(low | high)) return 0;
  unsigned long long t = ((unsigned long long)high << 32 | low) + zone * 1024LL;
  ((void (FAST *)(U *, U *, U, U, U *, U *, U *, U *))0x37040)(&year, &month, (U)t, (U)(t >> 32), &day, &hour, &minute, &second);
  static const Text name_[] = {u"JAN ", u"FEB ", u"MAR ", u"APR ", u"MAY ", u"JUN ", u"JUL ", u"AUG ", u"SEP ", u"OCT ", u"NOV ", u"DEC "};
  if (month > 11) return 0;
  put_number(put(put_number(put(s, name_[month]), day + 1), u", "), year);
  return 1;
}
static U team_with(U id) {
  U league = V(0xb72918);
  for (U i = 0; league && i < V(league + 0x18); i++) { U t = V(league + 0x1c) + 500 * i; if (*(volatile W *)(t + 0x118) == id) return t; }
  return 0;
}
static void check(float x, float y, U c) { line((At){x - 9, y}, (At){x - 2, y + 7}, 4, c); line((At){x - 3, y + 7}, (At){x + 11, y - 8}, 4, c); }

// ---- the parts of the room --------------------------------------------------------------------------------------------
static void opening(U loaded) {
  float mid = page_w / 2;
  W s[32];
  glass(mid - 430, 250, mid + 430, 720, ESPN_RED, ESPN_RED);
  holder_in(mid, 251, 300, 42, ESPN_RED, u"SOFTDRINK 2K28", 20);
  text(mid, 410, u"TROPHY ROOM", 92, 780, NOW, MIDDLE);
  fill(mid - 70, 480, mid + 70, 484, ESPN_RED, ESPN_RED);
  text(mid, 540, name(), 34, 780, NOW, MIDDLE);
  put(of(s, all_done(), MILESTONES - 1), u" TROPHIES");
  text(mid, 600, s, 26, 780, NORMAL, MIDDLE);
  if (!loaded) text(mid, 664, u"LOADING", 20, 0, OVER, MIDDLE);
}
static void welcome(void) {
  float mid = page_w / 2;
  W s[32];
  glass(mid - 430, 250, mid + 430, 720, ESPN_RED, ESPN_RED);
  holder_in(mid, 251, 260, 42, ESPN_RED, u"WELCOME", 20);
  text(mid, 366, name(), 60, 780, NOW, MIDDLE);
  fill(mid - 70, 420, mid + 70, 424, ESPN_RED, ESPN_RED);
  text(mid, 486, u"EVERY MILESTONE YOU REACH ON THE FIELD", 27, 780, NORMAL, MIDDLE);
  text(mid, 526, u"PUTS A TROPHY IN THIS ROOM.", 27, 780, NORMAL, MIDDLE);
  put(put_number(s, MILESTONES - 1), u" TROPHIES TO WIN");
  text(mid, 620, s, 34, 780, NOW, MIDDLE);
}
static void card(void) {               // 0x273A20
  float cut = 1010, side = cut + 16, y = TOP + 14, step = (LOW - TOP - 28) / 8, x1 = page_w - 72;
  W s[200];
  U total = 0, chosen = KIND < 9 ? KIND : 0;
  glass(72, TOP, cut, LOW, 0, 0);
  for (U k = 0; k < 9; k++) {
    if (k == 7) continue;
    U n = count(k), max = first[k + 1] - first[k], on = k == chosen;
    float m = y + step / 2;
    Row look = row(72, cut, y, y + step, ROW_COMING, on);
    if (k && !on && k != chosen + 1 && !(k == 8 && chosen == 6)) rule(100, cut - 28, y);
    text(108, m, kind_name(k), 28, 280, look.text, LEFT);
    of(s, n, max);
    text(548, m, s, 23, 0, look.soft, RIGHT);
    fill(580, m - 7, 864, m + 7, on ? 0xffc3c7cc : 0xff24282d, on ? 0xffc3c7cc : 0xff24282d);
    if (n) fill(580, m - 7, 580 + 284.f * n / max * inside(F(0xac8778), 0, 1), m + 7, ESPN_RED, ESPN_RED);
    share(s, n, max);
    text(cut - 36, m, s, 28, 0, look.text, RIGHT);
    total += n;
    y += step;
  }
  glass(side, TOP, x1, 446, 0, 0);
  float mid = (side + x1) / 2;
  holder_in(mid, 111, 360, 42, ESPN_RED, name(), 21);
  number(mid, 222, total, 96, NOW, MIDDLE);
  put(put_number(put(s, u"OF "), MILESTONES - 1), u" TROPHIES");
  text(mid, 300, s, 24, 0, NORMAL, MIDDLE);
  rule(side + 28, x1 - 28, 332);
  float third = (x1 - side) / 3;
  Text head[] = {u"COMPLETE", u"PLAYING TIME", u"STILL TO WIN"};
  for (U i = 0; i < 3; i++) {
    float x = side + third * (i + .5f);
    if (i == 0) share(s, total, MILESTONES - 1);
    else if (i == 1) put(s, ((Text (FAST *)(U))0x192700)(VIP));
    else put_number(s, MILESTONES - 1 - total);
    text(x, 376, s, 30, third - 20, NOW, MIDDLE);
    text(x, 414, head[i], 18, third - 16, NORMAL, MIDDLE);
  }
  glass(side, 462, x1, LOW, 0, 0);
  section(side + 32, x1 - 32, 494, u"NEXT TO WIN");
  text(x1 - 32, 494, kind_name(chosen), 19, 0, NORMAL, RIGHT);
  U shown = 0;
  for (U i = first[chosen]; i < first[chosen + 1] && shown < 5; i++) {
    if (done(i)) continue;
    float at = 522 + 62 * shown++;
    if (shown > 1) rule(side + 32, x1 - 32, at);
    what(i, s);
    int end = 0;
    while (s[end]) end++;
    if (text_width(s, 22) <= x1 - side - 64) text(side + 32, at + 31, s, 22, x1 - side - 64, NOW, LEFT);
    else lines(side + 32, at + 19, 25, s, end, 19, x1 - side - 64, NOW, 2);
  }
  if (!shown) { Area a = {side, 500, x1, LOW}; empty(&a, u"ALL OF THEM WON"); }
  prompt(B_A, u"MILESTONES");
  prompt(B_B, u"BACK");
}
static void list(void) {               // 0x273EF0
  int from = V(0xac8638), low = V(0xac863c), last = V(0xac8640), groups = V(0xac8644), rows = V(0xac8648), per = groups * rows;
  if (groups < 1 || groups > 2 || rows < 1 || rows > 10) return;
  float x1 = page_w - 72, high = (LOW - TOP - 12 * (groups - 1)) / groups, y = TOP;
  W s[200], day[24];
  for (int g = 0, i = from; g < groups && i <= last; g++, y += high + 12) {
    float head = groups > 1 ? 54 : 10, step = (high - head - 10) / rows, at = y + head;
    glass(72, y, x1, y + high, 0, 0);
    if (groups > 1) {
      Text sort = 0, mark_ = best(i, &sort);
      ((void (FAST *)(U, W *))0x10e840)(i, s);
      section(108, 1100, y + 30, s);
      if (mark_ && sort) {
        float w = text(x1 - 36, y + 30, mark_, 28, 260, NOW, RIGHT);
        put(put(put(s, u"YOUR "), sort), u"");
        text(x1 - 36 - w - 16, y + 30, s, 19, 0, NORMAL, RIGHT);
      }
    }
    for (int k = 0; k < rows && i <= last; k++, i++, at += step) {
      U won = done(i);
      if (k || groups > 1) rule(100, x1 - 28, at);
      if (won) check(122, at + step / 2, ESPN_RED);
      else plate(116, at + step / 2 - 5, 126, at + step / 2 + 5, 5, 0xff3d434b);
      what(i, s);
      text(160, at + step / 2, s, 25, 1130, won ? NOW : NORMAL, LEFT);
      if (won) text(x1 - 36, at + step / 2, reached_on(i, day) ? day : u"WON", 21, 0, NOW, RIGHT);
    }
  }
  if (last - low >= per) prompt(B_TRIGGERS, u"PAGE");
  prompt(B_B, u"BACK");
}
static void info(void) {               // 0x26EA50: how each kind of milestone is reached, the game's own words
  float cut = 480, side = cut + 16, x1 = page_w - 72, y = TOP + 14, step = (LOW - TOP - 28) / 8;
  U k = KIND < 9 ? KIND : 0;
  glass(72, TOP, cut, LOW, 0, 0);
  for (U i = 0; i < 9; i++) {
    if (i == 7) continue;
    Row look = row(72, cut, y, y + step, ROW_COMING, i == k);
    if (i && i != k && i != k + 1 && !(i == 8 && k == 6)) rule(100, cut - 28, y);
    text(108, y + step / 2, kind_name(i), 28, 340, look.text, LEFT);
    y += step;
  }
  glass(side, TOP, x1, LOW, 0, 0);
  W s[32];
  section(side + 36, x1 - 36, TOP + 38, kind_name(k));
  of(s, count(k), first[k + 1] - first[k]);
  text(x1 - 36, TOP + 38, s, 24, 0, NOW, RIGHT);
  rule(side + 36, x1 - 36, TOP + 68);
  Text t = ((Text (FAST *)(U, U, U, U))0x1692d0)(V(0xac9054), 0xbd52a5c6, V(0xac9218 + 4 * k), 0);
  if (!t) return;
  int end = 0;
  while (t[end]) end++;
  float h = 28, room = x1 - side - 72, free = LOW - TOP - 100;
  while (h > 16 && lines(0, 0, 0, t, end, h, room, 0, 60) * h * 1.6f > free) h -= 1;
  lines(side + 36, TOP + 104, h * 1.6f, t, end, h, room, NORMAL, 60);
}
static void trophy(void) {             // 0x273070: his trophy turns in the middle, below it when and against whom
  if (!V(0xac85bc)) return;
  U home, away, year, month, day, hour, minute;
  W s[300];
  ((void (__attribute__((stdcall)) *)(U *, U *, U *, U *, U *, U *, U *, W *))0x2710e0)(&home, &away, &year, &month, &day, &hour, &minute, s);
  float mid = page_w / 2, x0 = mid - 560, x1 = mid + 560;
  U one = team_with(away), two = team_with(home);
  int end = 0;
  while (s[end]) end++;
  glass(x0, 640, x1, LOW, 0, 0);       // no logos: the game has their file closed in this room
  if (text_width(s, 30) <= 1040) text(mid, 694, s, 30, 1040, NOW, MIDDLE);
  else {
    float w = 0;                       // two lines, each in the middle
    int cut = 0;
    W line_[150];
    for (int i = 0; i < end && i < 149; i++) {
      line_[i] = s[i]; line_[i + 1] = 0;
      if ((w = text_width(line_, 26)) > 1020) break;
      if (s[i] == ' ') cut = i;
    }
    line_[cut] = 0;
    text(mid, 676, line_, 26, 1040, NOW, MIDDLE);
    text(mid, 712, s + cut + 1, 26, 1040, NOW, MIDDLE);
  }
  static const Text name_[] = {u"JANUARY ", u"FEBRUARY ", u"MARCH ", u"APRIL ", u"MAY ", u"JUNE ", u"JULY ", u"AUGUST ", u"SEPTEMBER ", u"OCTOBER ", u"NOVEMBER ", u"DECEMBER "};
  if (month < 12) {
    W *e = put(put_number(put(put_number(put(s, name_[month]), day + 1), u", "), year), u"   ");
    e = put(put_number(e, hour % 12 ? hour % 12 : 12), minute < 10 ? u":0" : u":");
    put(put_number(e, minute), hour > 11 ? u" PM" : u" AM");
    text(mid, 758, s, 24, 1040, NORMAL, MIDDLE);
  }
  W *e = put(s, one ? (Text)V(one + 0x104) : u"USER TEAM");
  put(put(e, u" VS. "), two ? (Text)V(two + 0x104) : u"USER TEAM");
  text(mid, 800, s, 22, 1040, NORMAL, MIDDLE);
}

static U shelf(void) {                 // the trophy the cursor stands on: its milestone, won or not
  U i, x0 = 72, x1 = page_w - 72;
  U a_, c_ = V(0xac859c), d_ = V(0xac8598);
  __asm__ volatile("call *%4" : "=a"(a_), "+c"(c_), "+d"(d_) : "S"(V(0xac8594)), "r"(0x26d790) : "memory", "cc");
  i = a_;
  if (i >= MILESTONES) return 0;
  U won = done(i);                     // four steps share one place on some shelves: the highest one won stands there
  if (!((U (FAST *)(U))0x26d830)(i)) i += ((U (__attribute__((stdcall)) *)(U))0x26fa90)(i);
  W s[200], day[24];
  glass(x0, 716, x1, LOW, 0, 0);
  what(i, s);
  if (won) check(x0 + 50, 776, ESPN_RED);
  else plate(x0 + 44, 771, x0 + 54, 781, 5, 0xff3d434b);
  text(x0 + 88, 776, s, 30, x1 - x0 - 410, won ? NOW : NORMAL, LEFT);
  text(x1 - 36, 776, won ? reached_on(i, day) ? day : u"WON" : u"NOT WON YET", 24, 240, won ? NOW : OVER, RIGHT);
  return won;
}

// Returns the state for the game to draw, 0 = drawn here.
__attribute__((used)) static U FAST crib_draw(U *menu) {
  U state = STATE, open = V((U)menu + 8 * V((U)menu + 0x100)) == LIST;
  char room[0x2c0];
  U before = ((U)room + 15) & ~15u;
  Text title = u"TROPHY ROOM", sub = name();
  if (state == 7) {                    // his 3D trophy first (it stands behind the words), without the old words
    U words = V(0xac85bc);
    V(0xac85bc) = 0;
    ((void (*)(void))0x273070)();
    V(0xac85bc) = words;
  } else if (state != 1 && state != 2 && state != 3 && state != 4 && state != 6 && state != 10 && state != 11 && state != 17 && state != 24 && state != 25) return state;
  if (!VIP) return state;
  if (state == 6 || state == 7) { U c = V(0xac8594); if (c < 5) sub = (Text)V(0x519f34 + 12 * c); }
  if (state == 4 && V(0xac8518) < 13 && V(0x51b240 + 48 * V(0xac8518))) sub = (Text)V(0x51b240 + 48 * V(0xac8518));
  if (state == 10) title = u"USER CARD";
  if (state == 11) { title = u"MILESTONES"; sub = kind_name(KIND < 9 ? KIND : 0); }
  if (state == 17) { title = u"MILESTONE INFO"; sub = 0; }
  ((void (FAST *)(U))0x2ad80)(before);
  Page p = {title, 0, 0, 0, PAGE_TICKER | PAGE_OPEN | PAGE_OWN_LIST, sub, 0, 0};
  page(menu, &p);
  prompt(B_B, u"");
  if (state == 6 || state == 11) ask_zone();
  if (state == 1) { opening(V(0xac877c)); if (V(0xac877c)) prompt(B_A, u"CONTINUE"); }
  else if (state == 2) { welcome(); prompt(B_A, u"CONTINUE"); }
  else if (state == 10) card();
  else if (state == 11) list();
  else if (state == 17) { info(); prompt(B_TRIGGERS, u"CATEGORY"); prompt(B_B, u"BACK"); }
  else if (state == 7) { trophy(); prompt(B_A, u"TURN"); prompt(B_Y, u"TURN BACK"); prompt(B_RIGHT_CLICK, V(0xac85bc) ? u"HIDE TEXT" : u"SHOW TEXT"); prompt(B_B, u"BACK"); }
  else if (state == 6) { prompt(B_PAD, u"CHOOSE"); if (shelf()) prompt(B_A, u"LOOK AT TROPHY"); prompt(B_B, u"BACK"); }
  else if (state == 3 && !open) {
    U spot = V(0x51ad40 + 20 * V(0xac8514));
    if (spot && ((U (*)(void))0x26f6f0)()) prompt(B_A, (Text)V(spot + 8));
    prompt(B_START, u"OPTIONS");
    prompt(B_PAD, u"WALK");
    prompt(B_RIGHT_STICK, u"LOOK AROUND");
    prompt(B_LT, u"ZOOM");
  } else if (open) { prompt(B_A, u"SELECT"); prompt(B_B, u"BACK"); }
  page_end();
  ((void (FAST *)(U))0x2ac80)(before);
  return 0;
}
__asm__(".globl crib\ncrib: mov %edi, %ecx\n jmp crib_draw\n");

// The room and the trophy that turns have cameras of their own (0x275BC6, 0x273106). The menus' step cuts such a camera to 4:3 as long
// as no game is loaded (0xA83A10 is 0): during this one call one counts as loaded, and it is widened like a camera on the field. The same
// way as the SportsCenter studio (tools/sportscenter_look/box.c, wide).
__asm__(".section .text.crib_wide,\"ax\"\n.globl crib_wide\ncrib_wide: incl 0xA83A10\n .byte 0xE8\n .long 0x2AC80 - . - 4\n decl 0xA83A10\n ret\n.previous\n");

// The list START opens, over the room: the rows are the game's.
U FAST crib_list(U *menu, U msg) {
  if (msg == 8) return 1;
  if (msg != 7) return ((Two)0xf3e90)((U)menu, msg);
  ((void (FAST *)(U))0x14d310)(msg);
  U live = V((U)menu + 0x10c), n = V(live + 8), cursor = V(((U (FAST *)(U))0x6e630)((U)menu) + 4), k = 0;
  char room[0x2c0];
  U before = ((U)room + 15) & ~15u;
  ((void (FAST *)(U))0x2ad80)(before);
  whole_picture();
  U was = in_front(2), seen = 0;
  for (U i = 0; i < n && i < 16; i++) seen += !V(live + 0x10 + 0x2c * i + 8);
  float step = 74, y = 180;
  plate(72, y, 560, y + 28 + seen * step, 8, 0xff0b0c0e);
  glass(72, y, 560, y + 28 + seen * step, 0, 0);
  y += 14;
  for (U i = 0; i < n && i < 16; i++) {
    U item = live + 0x10 + 0x2c * i;
    if (V(item + 8)) continue;
    Row look = row(72, 560, y, y + step, ROW_COMING, i == cursor);
    if (k++ && i != cursor && i != cursor + 1) rule(100, 532, y);
    text(110, y + step / 2, V(item + 0x28) ? (Text)V(item + 0x28) : (Text)V(V(item + 4) + 4), 30, 400, look.text, LEFT);
    y += step;
  }
  in_front(was);
  usual_camera();
  ((void (FAST *)(U))0x2ac80)(before);
  return 1;
}
