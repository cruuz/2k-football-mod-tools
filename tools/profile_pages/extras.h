// Celebrations and Sound Test. Part of profile.c. The game keeps rows, cursor, buttons, his dancing and the sounds.
#define CELEBRATE 0x5755a4
#define SOUND_TEST 0x52bfa0
#define MAN_CAMERA 0xcbfd90

// ---- Celebrations: five buttons, every dance the VIP has, the player who shows it --------------------------------------
// The button of a celebration stands in the VIP's history, words 0 to 4; the icons are the game's own words (0xAF0954).
static Text dance_name(U id) { return id < 37 ? (Text)V(0x5858d4 + 8 * id) : u""; }
static U dance_of(U button) { return ((U (FAST *)(U, U))0x142380)(V(0xcc2ee4), button); }
static void man_window(const Area *w) {            // his camera gets the free side of our page (as on the other pages with a live player)
  float wide = w->x1 - w->x0, high = w->y1 - w->y0, size = 600 / 56.f, room_[12];      // 56 units tall, soles at -30
  float *v = (float *)(((U)room_ + 15) & ~15u);
  float sx = 720 / page_w, sy = 480 / 960.f;            // the whole picture of this camera (0x35B490)
  F(MAN_CAMERA + 0x270) = 2 * size * 260 / wide;
  v[0] = -wide; v[1] = high; v[2] = -50; v[3] = 0; v[4] = wide; v[5] = -high; v[6] = -100000;
  *(U *)&v[7] = 0x454e4f4e;                        // a true picture already: the wide build leaves it alone
  ((void (FAST *)(U, float *))0x2bad0)(MAN_CAMERA, v);
  v[0] = w->x0 * sx; v[1] = w->y0 * sy; v[2] = v[3] = 0; v[4] = w->x1 * sx; v[5] = w->y1 * sy; v[6] = .02f; v[7] = 0;
  ((void (FAST *)(U, float *))0x2bb00)(MAN_CAMERA, v);
  v[0] = 0; v[1] = -30 + (w->y1 - 50 - (w->y0 + w->y1) / 2) / size; v[2] = 0; v[3] = 1;
  v[4] = 0; v[5] = v[1] + 6; v[6] = 260; v[7] = 1;
  ((void (FAST *)(U, float *, float *))0x2bdf0)(MAN_CAMERA, v + 4, v);
  V(0xcc004c) = 0x3e99999a;                        // his scale, .3
}
static void celebrate_page(U *menu) {
  U live = V((U)menu + 0x10c), buttons_ = live + 0x65c, dances = live + 0x764, lists = !V(buttons_ + 0x54);
  U button_ = V(buttons_ + 0xbc), n = V(dances + 0xa4), cursor = V(dances + 0xbc), man = V(0xcbfd80);
  float cut = 790, mid = (cut + 16 + S1) / 2, y = TOP + 8, step = 50;
  if (button_ > 4) button_ = 0;
  U r = ((One)0x191d00)(V(0xcc2ee4));
  W s[64];
  Page p = {u"CELEBRATIONS", 0, 0, 0, PAGE_TICKER | PAGE_OWN_LIST, r ? (Text)(r + 4) : 0, 0, 0};
  page(menu, &p);
  glass(X0, TOP, cut, y + 5 * step + 8, 0, 0);
  for (U i = 0; i < 5; i++, y += step) {
    U on = i == button_;
    Row look = row(X0, cut, y, y + step, on && lists ? ROW_NEXT : ROW_COMING, on && !lists);
    if (i && (lists || (!on && i != button_ + 1))) rule(X0 + 28, cut - 28, y);
    text(X0 + 62, y + step / 2, (Text)V(0xaf0954 + 4 * i), 36, 0, WHITE, MIDDLE);
    text(X0 + 110, y + step / 2, dance_name(dance_of(i)), 26, cut - X0 - 146, on && lists ? NOW : look.text, LEFT);
  }
  float top = y + 20;
  glass(X0, top, cut, LOW, 0, 0);
  section(X0 + 32, cut - 32, top + 30, u"ALL CELEBRATIONS");
  y = top + 54; step = 41;
  U fit = (U)((LOW - 6 - y) / step), first = n <= fit || cursor < fit / 2 ? 0 : cursor - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  Text chosen = dance_name(dance_of(button_));
  if (n) { put_number(put(put_number(s, (lists ? cursor : 0) + 1), u" OF "), n); if (lists) text(cut - 32, top + 30, s, 19, 0, NORMAL, RIGHT); }
  for (U i = first; i < n && i < first + fit; i++, y += step) {
    Text own = ((Text (FAST *)(U))0x369ab0)(i);
    U on = i == cursor && lists;
    Row look = row(X0, cut, y, y + step, own == chosen && !on ? ROW_NEXT : ROW_COMING, on);
    if (i > first && !on && !(lists && i == cursor + 1)) rule(X0 + 28, cut - 28, y);
    text(X0 + 36, y + step / 2, own, 23, 460, own == chosen && !on ? NOW : look.text, LEFT);
    float x = cut - 50;                            // the buttons this one already sits on
    for (U k = 5; k--;) if (dance_name(dance_of(k)) == own) { text(x, y + step / 2, (Text)V(0xaf0954 + 4 * k), 28, 0, WHITE, MIDDLE); x -= 38; }
  }
  glass(cut + 16, TOP, S1, LOW, 0, 0);
  holder_in(mid, 111, 420, 42, ESPN_RED, lists && cursor < n ? ((Text (FAST *)(U))0x369ab0)(cursor) : chosen, 21);
  if (man) { put(put(put(s, (Text)V(man + 0x10)), u" "), (Text)V(man + 0x14)); text(mid, LOW - 26, s, 21, 600, NORMAL, MIDDLE); }
  Area w = {cut + 18, TOP + 44, S1 - 2, LOW - 48};
  man_window(&w);
  prompt(B_A, lists ? u"SET" : u"CHANGE");
  if (lists) prompt(B_Y, u"CANCEL");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- Sound Test: the room from above -----------------------------------------------------------------------------------
static U speaker_on(U i) { U r; __asm__ volatile("call *%1" : "=a"(r) : "D"(0x356220), "a"(i) : "ecx", "edx", "memory", "cc"); return r; }
static float speaker_level(U i) {
  float v;
  __asm__ volatile("call *%1" : "=t"(v) : "D"(0x356610), "S"(i) : "eax", "ecx", "edx", "memory", "cc");
  return v < 0 ? 0 : v > 1 ? 1 : v;
}
static U blend(U a, U b, float k) {
  U c = 0xff000000;
  for (U i = 0; i < 24; i += 8) c |= (U)((float)(a >> i & 255) * (1 - k) + (float)(b >> i & 255) * k) << i;
  return c;
}
static void sound_page(U *menu) {
  static const struct { Text name; float x, y; } box_[] = {{u"CENTER", .5f, .1f}, {u"LEFT", .12f, .13f}, {u"RIGHT", .88f, .13f},
    {u"LEFT REAR", .12f, .87f}, {u"RIGHT REAR", .88f, .87f}, {u"SUBWOOFER", .5f, .9f}};
  float cut = 798, a = 814, b = 1216, c = 1232, high = LOW - TOP, wide = cut - X0;
  U mode = V(0xcbd578), sound = V(0xcbd5b8), hand = V(0xcbd574);
  Page p = {u"SOUND TEST", 0, 0, 0, PAGE_TICKER | PAGE_OWN_LIST, hand ? u"YOU MOVE THE SOUND" : u"CROWD NOISE CIRCLES THE ROOM", 0, 0};
  page(menu, &p);
  glass(X0, TOP, cut, LOW, 0, 0);
  float mx = X0 + wide / 2, my = TOP + high / 2, l = X0 + wide * .2f, t = TOP + high * .22f, e = cut - wide * .2f, d = LOW - high * .22f;
  line((At){l, t}, (At){e, t}, 2, RULE); line((At){l, d}, (At){e, d}, 2, RULE);
  line((At){l, t}, (At){l, d}, 2, RULE); line((At){e, t}, (At){e, d}, 2, RULE);
  float x = mx + F(0xcbd5a0) * (e - l), y = my + F(0xcbd5a4) * (d - t);
  glass(a + 418, TOP, S1, LOW, 0, 0);
  section(c + 28, S1 - 28, TOP + 32, u"SPEAKERS");
  for (U i = 0; i < 6; i++) {
    U on = speaker_on(i);
    float v = on ? speaker_level(i) : 0, sx = X0 + wide * box_[i].x, sy = TOP + high * box_[i].y, m = TOP + 96 + 104 * i;
    if (on && v > .02f) line((At){x, y}, (At){sx, sy}, 1 + 5 * v, blend(0xff24282d, ESPN_RED, v));
    plate(sx - 74, sy - 26, sx + 74, sy + 26, 8, on ? blend(0xff2a2e34, 0xfffafafa, v) : 0xff15171a);
    text(sx, sy, box_[i].name, 18, 136, !on ? OVER : v > .5f ? INK : NORMAL, MIDDLE);
    if (i) rule(c + 28, S1 - 28, m - 34);
    text(c + 28, m, box_[i].name, 22, 0, on ? NORMAL : OVER, LEFT);
    if (on) { meter(c + 28, S1 - 28, m + 36, 14, v, 0xff8d949d); W s[12]; percent(s, v); text(S1 - 28, m, s, 24, 0, NORMAL, RIGHT); }
    else text(S1 - 28, m, u"NOT USED", 18, 0, OVER, RIGHT);
  }
  plate(mx - 9, my - 9, mx + 9, my + 9, 9, 0xff8d949d);
  text(mx, my + 38, u"YOU", 19, 0, NORMAL, MIDDLE);
  plate(x - 17, y - 17, x + 17, y + 17, 17, 0xfffafafa);
  plate(x - 13, y - 13, x + 13, y + 13, 13, ESPN_RED);
  if (mode > 3) mode = 0;
  glass(a, TOP, b, 462, 0, 0);
  section(a + 28, b - 28, TOP + 32, u"SOUND OUTPUT");
  for (U i = 0; i < 4; i++) {
    Row k = row(a, b, 166 + 56 * i, 222 + 56 * i, ROW_COMING, i == mode);
    if (i && i != mode && i != mode + 1) rule(a + 28, b - 28, 166 + 56 * i);
    text(a + 36, 194 + 56 * i, (Text)V(0xae9fd4 + 4 * i), 22, b - a - 72, k.text, LEFT);
  }
  text(a + 28, 426, u"SET ON THE XBOX DASHBOARD", 18, b - a - 56, NORMAL, LEFT);
  glass(a, 478, b, LOW, 0, 0);
  section(a + 28, b - 28, 510, u"TEST SOUND");
  for (U i = 0; i < 3; i++) {
    Row k = row(a, b, 540 + 64 * i, 604 + 64 * i, ROW_COMING, i == sound);
    if (i && i != sound && i != sound + 1) rule(a + 28, b - 28, 540 + 64 * i);
    text(a + 36, 572 + 64 * i, (Text)V(0x5809c0 + 8 * i), 24, b - a - 72, k.text, LEFT);
  }
  text(a + 28, 784, hand ? u"CROWD RETURNS AFTER 5 SECONDS" : u"MOVE THE STICK TO TAKE OVER", 18, b - a - 56, NORMAL, LEFT);
  prompt(B_LEFT_STICK, u"MOVE");
  prompt(B_A, u"PLAY SOUND");
  prompt(B_TRIGGERS, u"CHANGE SOUND");
  prompt(B_Y, u"PAUSE CROWD");
  prompt(B_B, u"BACK");
  page_end();
}
