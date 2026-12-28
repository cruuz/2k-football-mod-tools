// The way to the profiles: VIP and Manage VIP (lists of rows), Select Profile and the Stat Book (tables). Part of profile.c.
// The game keeps rows, cursor, buttons and what a row does; we draw. Words of the Stat Book: 0x1422F0 (name) and 0x142320
// (value) for the sheet in 0xBD6820; the VIP it is about is always the active one (0x77560).
#define VIP_MENU 0x574bf8
#define MANAGE 0x574af8
#define CHOOSE 0x5745f8
#define BOOK 0x5747e0
#define LEAGUE V(0xb72918)
#define ACTIVE ((U (*)(void))0x77560)()
#define PLACES 4

static U team_no(int i) { return i >= 0 && LEAGUE && i < (int)V(LEAGUE + 0x18) ? V(LEAGUE + 0x1c) + 500 * i : 0; }
static U favorite(U r) { return r ? team_no(stat(r, 0x1270)) : 0; }
static Text playbook(U r) {
  int i = stat(r, 0x1274);
  return i >= 0 && LEAGUE && i < (int)V(LEAGUE + 0x48) ? (Text)V(V(LEAGUE + 0x4c) + 8 * i) : u"TEAM DEFAULT";
}
static void fact(float x0, float x1, float y, Text name, Text value, U first) {
  if (!first) rule(x0, x1, y - 21.5f);
  float w = text(x1, y, value, 25, (x1 - x0) * .62f, NORMAL, RIGHT);
  text(x0, y, name, 20, x1 - x0 - w - 16, NORMAL, LEFT);
}
// Who a VIP is: the box on the right of all these pages. Returns its lower end.
static float who_box(float x0, float x1, U r, Text what, U whole) {
  U team = favorite(r);
  int n = games(r);
  float mid = (x0 + x1) / 2, l = x0 + 32, e = x1 - 32, y;
  W s[48];
  glass(x0, TOP, x1, whole ? LOW : 492, team ? wing_colour(team) : ESPN_RED, 0);
  holder_in(mid, 111, 210, 42, ESPN_RED, what, 20);
  if (team) logo(team, x0 + 118, 222, 150);
  float a = team ? x0 + 216 : l;
  text(a, 192, (Text)(r + 4), 50, e - a, NOW, LEFT);
  if (n) {
    tally(s, stat(r, 0x1228), stat(r, 0x122c), stat(r, 0x1230));
    capsule(a + 85, 256, 170, 44, s, 24);
    W *p = put(put_number(s, n), n == 1 ? u" GAME, " : u" GAMES, ");
    won(p, stat(r, 0x1228), n);
    text(a + 190, 257, s, 20, e - a - 190, NORMAL, LEFT);
  } else text(a, 252, u"NO GAMES PLAYED YET", 21, e - a, NORMAL, LEFT);
  y = 324;
  rule(l, e, y - 22);
  if (n) {
    tenths(s, (float)stat(r, 0xf10) / n); fact(l, e, y, u"POINTS A GAME", s, 1); y += 43;
    tenths(s, (float)(stat(r, 0xf18) + stat(r, 0xf1c)) / n); fact(l, e, y, u"YARDS A GAME", s, 0); y += 43;
  }
  fact(l, e, y, u"FAVORITE TEAM", team ? (Text)V(team + 0x104) : u"NONE", !n); y += 43;
  fact(l, e, y, u"PLAYBOOK", playbook(r), 0); y += 43;
  return y;
}
// The four places for VIPs: who is in them, who is active, whom the page is about.
static void places(float x0, float x1, U now) {
  glass(x0, 504, x1, LOW, 0, 0);
  section(x0 + 32, x1 - 32, 536, u"VIPS LOADED");
  U active = ACTIVE;
  for (U i = 0; i < PLACES; i++) {
    U r = ((One)0x191d00)(i);
    float y = 560 + 66 * i, m = y + 33;
    W s[24];
    if (i) rule(x0 + 32, x1 - 32, y);
    if (r && r == now) tick(x0 + 14, m - 20, m + 20);
    if (!r) { text(x0 + 32, m, u"EMPTY SLOT", 22, 0, OVER, LEFT); continue; }
    text(x0 + 32, m, (Text)(r + 4), 26, 330, r == now ? NOW : NORMAL, LEFT);
    if (r == active) text(x1 - 190, m, u"ACTIVE", 19, 0, r == now ? NOW : NORMAL, RIGHT);
    if (games(r)) tally(s, stat(r, 0x1228), stat(r, 0x122c), stat(r, 0x1230)); else put(s, u"NO GAMES");
    text(x1 - 32, m, s, 22, 140, NORMAL, RIGHT);
  }
}

// ---- VIP and Manage VIP ------------------------------------------------------------------------------------------------
typedef struct { const char *in; Text name, line; } Saying;
static const Saying sayings[] = {
  {"viewer", u"PROFILES", u"THE HABITS OF EVERY VIP AND OF THE NFL COACHES"}, {"stat book", 0, u"CAREER NUMBERS AND RECORDS"},
  {"manage", 0, u"NAME, FAVORITE TEAM, PLAYBOOK, LOAD AND SAVE"}, {"set active", 0, u"PLAY AS THIS VIP"},
  {"edit name", 0, u"UP TO TWELVE LETTERS"}, {"choose favorite team", u"FAVORITE TEAM", 0}, {"choose favorite playbook", u"FAVORITE PLAYBOOK", 0},
  {"create", 0, u"A NEW VIP IN THIS SLOT"}, {"load", 0, u"LOAD A SAVED VIP INTO THIS SLOT"}, {"save", 0, u"SAVE THIS VIP"}, {0, 0, 0}};
static U called(Text s, const char *w) {
  while (*w) { U c = *s++; if (c - 'A' < 26) c += 32; if (c != (U)*w++) return 0; }
  return !*s;
}
static void menu_page(U *menu, U manage) {
  U live = V((U)menu + 0x10c), cursor = V(((One)0x6e630)((U)menu) + 4), shown = 0;
  // While SELECT A PROFILE TO MANAGE is open, Manage has no rows yet and VIP's three still stand there: it stays the page he came from.
  if (manage && V(live + 8) && V(live + 0x38) && called((Text)V(live + 0x38), "viewer")) { manage = 0; cursor = 2; }
  U r = manage ? record() : ACTIVE;
  float cut = 850, top = TOP + 8, high;
  Page p = {manage ? u"MANAGE VIP" : u"VIP", 0, 0, 0, PAGE_TICKER | PAGE_OWN_LIST, r ? (Text)(r + 4) : manage ? u"EMPTY SLOT" : 0, 0, 0};
  page(menu, &p);
  for (U i = 0; i < V(live + 8); i++) shown += !V(live + 0x10 + i * 0x2c + 8);
  if (!shown) shown = 1;
  high = (LOW - 8 - top) / shown;
  if (high > 104) high = 104;
  glass(X0, TOP, cut, top + high * shown + 8, 0, 0);
  float y = top;
  for (U i = 0, k = 0; i < V(live + 8); i++) {
    U item = live + 0x10 + i * 0x2c, off = V(item + 0xc);
    if (V(item + 8)) continue;
    Text own = V(item + 0x28) ? (Text)V(item + 0x28) : u"", under;
    const Saying *w = sayings;
    while (w->in && !called(own, w->in)) w++;
    under = w->line;
    if (w->in && w->in[0] == 'c' && w->in[1] == 'h') under = !r ? 0 : w->in[16] == 't' ? favorite(r) ? (Text)V(favorite(r) + 0x104) : u"NONE" : playbook(r);
    if (off) under = u"NO VIP IN THIS SLOT";
    Row look = row(X0, cut, y, y + high, off ? ROW_DONE : ROW_COMING, i == cursor);
    if (k && i != cursor && i != cursor + 1) rule(X0 + 28, cut - 28, y);
    text(X0 + 36, y + high / 2 - (under ? 14 : 0), w->name ? w->name : own, 30, cut - X0 - 72, off && i == cursor ? look.soft : look.text, LEFT);
    if (under) text(X0 + 36, y + high / 2 + 21, under, 19, cut - X0 - 72, i == cursor ? look.soft : off ? OVER : NORMAL, LEFT);
    y += high; k++;
  }
  if (r) who_box(cut + 16, S1, r, r == ACTIVE ? u"ACTIVE VIP" : u"VIP", 0);
  else { Area a = {cut + 16, TOP, S1, 492}; glass(a.x0, a.y0, a.x1, a.y1, 0, 0); empty(&a, u"EMPTY SLOT: CREATE OR LOAD A VIP"); }
  places(cut + 16, S1, r);
  if (!manage && y + 20 < 560) {                  // under the three rows: what this VIP does with the ball
    float t = y + 20;
    glass(X0, t, cut, LOW, 0, 0);
    section(X0 + 32, cut - 32, t + 32, u"HOW THIS VIP PLAYS");
    int run = stat(r, 0xfbc), pass = stat(r, 0xfc0);
    if (!(run + pass)) { Area a = {X0, t + 40, cut, LOW}; empty(&a, no_games); }
    else {
      static const Text name[] = {u"PASSES COMPLETED", u"THIRD DOWNS CONVERTED", u"RED ZONE TRIPS SCORED"};
      float v[] = {part_of(stat(r, 0xf40), stat(r, 0xf3c)), part_of(stat(r, 0xf74), stat(r, 0xf70)), F(r + 0xf94)};
      int of_[] = {stat(r, 0xf3c), stat(r, 0xf70), stat(r, 0xf88)};
      split(X0 + 32, cut - 32, t + 118, u"RUN", u"PASS", part_of(run, run + pass), 0, 0, 0);
      for (int i = 0; i < 3; i++) {
        float m = t + 236 + 50 * i;
        W s[12];
        if (m > LOW - 20) break;
        rule(X0 + 32, cut - 32, m - 25);
        text(X0 + 32, m, name[i], 21, 340, NORMAL, LEFT);
        meter(X0 + 390, cut - 140, m, 18, of_[i] ? v[i] : 0, 0xff8d949d);
        if (of_[i]) percent(s, v[i]); else put(s, NOTHING);
        text(cut - 32, m, s, 30, 100, NORMAL, RIGHT);
      }
    }
  }
  prompt(B_A, u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- Select Profile ----------------------------------------------------------------------------------------------------
static U nth_vip(U n) { for (U i = 0; i < PLACES; i++) { U r = ((One)0x191d00)(i); if (r && !n--) return r; } return 0; }
static U coach_no(U i) { U t = ((One)0xc09b0)(i); return t ? V(t + 0x14c) : 0; }
static void coach_box(float x0, float x1, U c) {
  U team = club_of(c);
  float mid = (x0 + x1) / 2, l = x0 + 32, e = x1 - 32;
  W s[24];
  static const Mark best[] = {{0x43, u"OFFENSE"}, {0x46, u"DEFENSE"}, {0x55, u"MOTIVATION"}, {0x56, u"LEADERSHIP"}};
  glass(x0, TOP, x1, 492, team ? wing_colour(team) : 0, 0);
  holder_in(mid, 111, 210, 42, ESPN_RED, u"HEAD COACH", 20);
  if (team) logo(team, x0 + 150, 236, 190);
  float a = team ? x0 + 276 : l;
  text(a, 184, (Text)V(c), 26, e - a, NORMAL, LEFT);
  text(a, 230, (Text)V(c + 4), 46, e - a, NOW, LEFT);
  if (team) text(a, 280, (Text)V(team + 0x104), 21, e - a, NORMAL, LEFT);
  float y = 380;
  rule(l, e, 348);
  tally(s, (short)H(c + 0x20), (short)H(c + 0x22), (short)H(c + 0x24)); fact(l, e, y, u"CAREER RECORD", s, 1);
  tally(s, (short)H(c + 0x34), (short)H(c + 0x36), 0); fact(l, e, y + 42, u"PLAYOFFS", s, 0);
  tally(s, (short)H(c + 0x38), (short)H(c + 0x3a), 0); fact(l, e, y + 84, u"SUPER BOWLS", s, 0);
  glass(x0, 504, x1, LOW, 0, 0);
  section(l, e, 536, u"RATINGS");
  text(l, 590, u"OVERALL", 26, 0, NOW, LEFT);
  number(e, 590, SB(c + 0x42), 48, NOW, RIGHT);
  for (U i = 0; i < 4; i++) {
    float m = 652 + 46 * i;
    int v = SB(c + best[i].at);
    rule(l, e, m - 23);
    text(l, m, best[i].name, 21, 220, NORMAL, LEFT);
    meter(l + 236, e - 80, m, 16, v / 100.f, 0xff8d949d);
    number(e, m, v, 26, NORMAL, RIGHT);
  }
}
static void choose_page(U *menu) {
  U t = V((U)menu + 0x10c) + 0x65c, n = V(t + 0xa4), cursor = V(t + 0xbc), vips = ((One)0x191c90)(0), guest = !!V(0xba0668);
  float cut = 850, step = 44, y = 146;
  U fit = (U)((LOW - 8 - y) / step), first = n <= fit || cursor < fit / 2 ? 0 : cursor - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  W fact_[32];
  put_number(put(put_number(fact_, cursor + 1), u" OF "), n);
  Page p = {u"SELECT PROFILE", 0, n ? fact_ : 0, 0, PAGE_TICKER | PAGE_OWN_LIST, u"VIPS AND NFL COACHES", 0, 0};
  page(menu, &p);
  glass(X0, TOP, cut, LOW, 0, 0);
  text(X0 + 36, 128, u"NAME", 18, 0, OVER, LEFT);
  text(cut - 36, 128, u"PROFILE OF", 18, 0, OVER, RIGHT);
  heads_line(X0, cut, 144);
  for (U i = first; i < n && i < first + fit; i++, y += step) {
    U r = i < vips ? nth_vip(i) : 0, own = i < vips + guest, c = own ? 0 : coach_no(i - vips - guest), team = c ? club_of(c) : 0;
    float m = y + step / 2;
    Row look = row(X0, cut, y, y + step, ROW_COMING, i == cursor);
    W s[64];
    if (c) put(put(put(s, (Text)V(c)), u" "), (Text)V(c + 4)); else put(s, own ? r ? (Text)(r + 4) : (Text)0xba0680 : u"");
    if (i > first && i != cursor && i != cursor + 1) rule(X0 + 28, cut - 28, y);
    text(X0 + 36, m, s, 25, 400, look.text, LEFT);
    if (team) logo(team, cut - 60, m, 36);
    text(team ? cut - 98 : cut - 36, m, team ? (Text)V(team + 0x104) : own ? r ? r == ACTIVE ? u"ACTIVE VIP" : u"VIP" : u"GUEST VIP" : u"COACH", 20, 260, i == cursor ? look.soft : NORMAL, RIGHT);
  }
  if (cursor < vips) { U r = nth_vip(cursor); who_box(cut + 16, S1, r, r == ACTIVE ? u"ACTIVE VIP" : u"VIP", 0); places(cut + 16, S1, r); }
  else if (cursor < vips + guest) {
    Area a = {cut + 16, 260, S1, LOW};
    glass(cut + 16, TOP, S1, LOW, ESPN_RED, 0);
    holder_in((cut + 16 + S1) / 2, 111, 210, 42, ESPN_RED, u"GUEST VIP", 20);
    text((cut + 16 + S1) / 2, 220, (Text)0xba0680, 50, S1 - cut - 80, NOW, MIDDLE);
    empty(&a, u"FIVE PAGES OF HABITS, NO NUMBERS OF GAMES");
  } else { U c = coach_no(cursor - vips - guest); if (c) coach_box(cut + 16, S1, c); }
  prompt(B_A, u"OPEN PROFILE");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- Stat Book ---------------------------------------------------------------------------------------------------------
static Text book_word(Text s, W *to) {             // the game's own words, only spelled as on every other page
  static const struct { const char *in; Text out; } short_[] = {{"Redzone", u"RED ZONE"}, {"2pt", u"2-POINT"}, {"PATs", u"EXTRA POINTS"}, {"TD", u"TOUCHDOWN"}, {0, 0}};
  W *o = to;
  while (*s && o < to + 56) {
    U hit = 0;
    for (U i = 0; short_[i].in && !hit; i++) {
      U k = 0;
      while (short_[i].in[k] && s[k] == (U)short_[i].in[k]) k++;
      if (!short_[i].in[k] && (!s[k] || s[k] == ' ')) { o = put(o, short_[i].out); s += k; hit = 1; }
    }
    if (!hit) *o++ = *s++;
  }
  *o = 0;
  return to;
}
static void book_page(U *menu) {
  static const Text sheets[] = {u"CAREER", u"BEST AND WORST GAMES", u"LONGEST PLAYS"};
  U t = V((U)menu + 0x10c) + 0x65c, n = V(t + 0xa4), cursor = V(t + 0xbc), sheet = V(0xbd6820), r = ACTIVE;
  if (sheet > 2) sheet = 0;
  U two = n > 14, pages = two ? (n + 31) / 32 : 1, per = two ? (n + pages - 1) / pages : 14, page_ = cursor / per, from = page_ * per;   // equally full pages
  W s[64], fact_[32];
  put_number(put(put_number(put(fact_, u"PAGE "), page_ + 1), u" OF "), pages);
  Page p = {u"STAT BOOK", 0, pages > 1 ? fact_ : 0, 0, PAGE_TICKER | PAGE_OWN_LIST, sheets[sheet], 0, 0};
  page(menu, &p);
  U lines = two ? (per + 1) / 2 : 14;
  float step = two ? (LOW - TOP - 16) / lines : n && n < 8 ? (LOW - TOP - 16) / n : (LOW - TOP - 16) / 14, wide = two ? (X1 - X0 - 12) / 2 : X1 - X0;
  for (U k = 0; k <= two; k++) {
    float x0 = X0 + k * (wide + 12), x1 = x0 + wide;
    glass(x0, TOP, x1, two ? LOW : TOP + 16 + step * n, 0, 0);
    for (U i = 0; i < lines && from + k * lines + i < n; i++) {
      U at = from + k * lines + i;
      float y = TOP + 8 + step * i, m = y + step / 2;
      Row look = row(x0, x1, y, y + step, ROW_COMING, at == cursor);
      if (i && at != cursor && at != cursor + 1) rule(x0 + 24, x1 - 24, y);
      Text v = r ? ((Text (FAST *)(U))0x142320)(at) : u"-";
      float w = text(x1 - 28, m, v, two ? 25 : 32, 170, look.text, RIGHT);
      text(x0 + 28, m, book_word(((Text (FAST *)(U))0x1422f0)(at), s), two ? 20 : 26, wide - 72 - w, look.text, LEFT);
    }
  }
  if (r) card(0, (Text)(r + 4), u"VIP", stat(r, 0x1228), stat(r, 0x122c), stat(r, 0x1230));
  glass(S0, 344, S1, 560, 0, 0);
  section(S0 + 28, S1 - 28, 370, u"THREE BOOKS");
  for (U i = 0; i < 3; i++) {
    Row k = row(S0, S1, 392 + 52 * i, 444 + 52 * i, ROW_COMING, i == sheet);
    text(S0 + 46, 418 + 52 * i, sheets[i], 21, S1 - S0 - 80, k.text, LEFT);
  }
  U team = favorite(r);                             // below: the club of this VIP, or the league
  glass(S0, 572, S1, LOW, team ? wing_colour(team) : 0, 0);
  if (team) logo(team, (S0 + S1) / 2, 704, 200); else shield((S0 + S1) / 2, 704, 190);
  prompt(B_TRIGGERS, u"CHANGE BOOK");
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  page_end();
}
U FAST vip_rows(U *menu, U msg) {                  // stands for 0xF3E90
  U def = V((U)menu + 8 * V((U)menu + 0x100));
  if (msg == 7 && (def == VIP_MENU || def == MANAGE)) { ((void (FAST *)(U))0x14d310)(msg); menu_page(menu, def == MANAGE); return 1; }
  if (msg == 8) return 1;
  return ((U (FAST *)(U *, U))0xf3e90)(menu, msg);
}
U FAST vip_tables(U *menu, U msg) {                // stands for 0xF40F0
  U def = V((U)menu + 8 * V((U)menu + 0x100));
  if (msg == 7 && (def == CHOOSE || def == BOOK || def == CELEBRATE)) {
    ((void (FAST *)(U))0x14d310)(msg);
    if (def == CHOOSE) choose_page(menu); else if (def == BOOK) book_page(menu); else celebrate_page(menu);
    return 1;
  }
  if (msg == 8) return 1;
  return ((U (FAST *)(U *, U))0xf40f0)(menu, msg);
}
