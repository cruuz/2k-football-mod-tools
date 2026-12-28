// The draft room's other three views as full pages: the round's board (the stage), the club's needs (left screen) and the
// men our scouts have looked at (right screen). The game keeps cursor, buttons and lists; only the picture is ours.
#include "league.h"
typedef float (FAST *Real)(U, U);
enum { ROUND = 0xe3c0a8, PICK = 0xe3c0a4, ROSTER = 0xb72918, PROSPECT = 0x10, TAKEN = 0x20 };
#define TABLE(view) (0xc90fb4 + 0xa8c * (view) + 0x65c)       // the room's five tables
extern void draft_head(void), draft_buttons(void);
#define VALUE(p) ((Real)0x31d8f0)(p, 0)                       // what the game's own player list is sorted by

// Looked up once: the round's picks, the best men left at a position, a man's place on the list.
typedef struct { U key, age, picks, man[44]; unsigned char club[44]; U best_key, best[3], ranks[3], who, rank; Follow face; } Boards;
Boards boards;
void boards_again(void) { boards.key = boards.best_key = boards.who = 0; }   // another draft, or the same one after a while: nothing looked up holds

// OVERALL in the lists of Player Progress and Preparation Results: the game's column record 0x540BA8, but it asks for the healthy
// rating, the one the page shows. Else a hurt 92 stands under a 74. All other pages keep the game's record.
static int FAST healthy(U man) { return shown_overall(man); }
const U healthy_column[44] = {5, 3, (U)healthy, 0x1000a, [20] = 0x42600000, [26] = 0x27ccd0, 0x10000, 0xea5adc, [32] = 0x27ccd0, 0x10000, 0xea5ae4};

static U on_clock(void) { return ((U (*)(void))0x3254d0)(); }
static Text school(U man) { U c = V(man); return c && V(c) ? (Text)V(c) : u""; }
static W *hundredths(W *at, float v) {
  int n = (int)(v * 100 + .5f);
  at = put_number(at, n / 100);
  *at++ = '.'; *at++ = '0' + n / 10 % 10; *at++ = '0' + n % 10; *at = 0;
  return at;
}
static W *tenths(W *at, float v) {                          // GPA and jump, as the game writes them
  int n = (int)(v * 10 + .5f);
  at = put_number(at, n / 10);
  *at++ = '.'; *at++ = '0' + n % 10; *at = 0;
  return at;
}
static U place_on_list(U man) {
  U *r = (U *)V(ROSTER), p = r[1], place = 1;
  float v = VALUE(man);
  for (U n = r[0]; n; n--, p += 0x54) place += B(p + 8) & PROSPECT && VALUE(p) > v;
  return place;
}
static Body open(U *menu, Text title, U team, Text sub, U flags) {
  Page p = {title, team, u" ", 0, flags | PAGE_TICKER, sub, 0, 0};
  Body b = page(menu, &p);
  draft_head();
  return b;
}

// ---- the round ---------------------------------------------------------------------------------------------------------
static void look_round(void) {
  U round = V(ROUND), pick = V(PICK), key = (round << 8 | pick) + 1;
  if (boards.key == key && ++boards.age < 30) return;         // a trade can move a pick at any time
  U all = ((U (*)(void))(0x325a5b + V(0x325a57)))();          // picks in this round, our compensatory ones too
  boards.key = key; boards.age = 0;
  boards.picks = all < 44 ? all : 44;
  for (U i = 0; i < boards.picks; i++) {
    V(PICK) = i;
    boards.club[i] = index_of(on_clock());
    boards.man[i] = 0;
  }
  V(PICK) = pick;
  U n = V(0xe3f06c), left = pick;                             // the league's list of moves, newest first
  for (U i = 0; i < 600 && left; i++) {
    U r = 0xe3f070 + 12 * ((n + 599 - i) % 600), k = V(r) >> 21 & 0x3ff;
    if ((V(r) & 31) != 4 || (V(r) >> 5 & 0xffff) != round || k >= pick || k >= 44 || boards.man[k]) continue;
    boards.man[k] = V(r + 4);
    if (index_of(V(r + 8)) < 32) boards.club[k] = index_of(V(r + 8));
    left--;
  }
}
void draft_board(U *menu) {
  look_round();
  W round[16];
  put_number(put(round, u"ROUND "), V(ROUND) + 1);
  open(menu, u"NFL DRAFT BOARD", 0, round, PAGE_OWN_LIST);
  U columns = page_w > 1500 ? 4 : 3, rows = (boards.picks + columns - 1) / columns;
  if (rows < 8) rows = 8;
  float wide = (page_w - 144 - 14 * (columns - 1)) / columns, high = (836.f - 110 - 12) / rows;
  for (U c = 0; c < columns; c++) glass(72 + c * (wide + 14), 110, 72 + c * (wide + 14) + wide, 836, 0, 0);
  for (U i = 0; i < boards.picks; i++) {
    float x = 72 + i / rows * (wide + 14), y = 116 + i % rows * high, m = y + high / 2;
    U team = boards.club[i] < 32 ? TEAM(boards.club[i]) : 0, now = i == V(PICK), man = boards.man[i];
    U mine = team && ((One)0xc4d50)(team), c = now || mine ? NOW : man ? NORMAL : DONE;
    if (now) glass(x + 4, y + 2, x + wide - 4, y + high - 2, team ? wing_colour(team) : 0, team ? wing_colour(team) : 0);
    else if (i % rows && i != V(PICK) + 1) rule(x + 20, x + wide - 20, y);
    if (mine && !now) tick(x + 8, m - 20, m + 20);
    number(x + 50, m, i + 1, 22, now ? NOW : OVER, RIGHT);
    if (!team) continue;
    logo(team, x + 88, m, high * .62f);
    float t = x + 122, room = wide - 136;
    if (man) {
      W s[64];
      text(t, m - 13, (Text)((One)0x145be0)(man), 20, room, mine ? NOW : NORMAL, LEFT);
      put(put(put(s, spot(B(man + 0x35))), u", "), school(man));
      text(t, m + 16, s, 16, room, OVER, LEFT);
    } else if (now) {
      text(t, m - 13, NICK(team), 22, room, NOW, LEFT);
      text(t, m + 16, u"ON THE CLOCK", 16, room, NORMAL, LEFT);
    } else text(t, m, NICK(team), 20, room, c, LEFT);
  }
  draft_buttons();
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- needs -------------------------------------------------------------------------------------------------------------
Text group(U c) { return position_many(c); }
static void look_best(U code) {
  U key = (V(ROUND) << 8 | V(PICK)) << 8 | code | 1u << 31;
  if (boards.best_key == key) return;
  boards.best_key = key;
  float mark[3] = {-1e9f, -1e9f, -1e9f};
  U *r = (U *)V(ROSTER), p = r[1];
  for (U i = 0; i < 3; i++) boards.best[i] = 0;
  for (U n = r[0]; n; n--, p += 0x54) {
    if (!(B(p + 8) & PROSPECT) || B(p + 0x35) != code) continue;
    float v = VALUE(p);
    U k = 3;
    for (; k && v > mark[k - 1]; k--) if (k < 3) { mark[k] = mark[k - 1]; boards.best[k] = boards.best[k - 1]; }
    if (k < 3) { mark[k] = v; boards.best[k] = p; }
  }
  for (U i = 0; i < 3; i++) boards.ranks[i] = boards.best[i] ? place_on_list(boards.best[i]) : 0;
}
void draft_needs(U *menu) {
  U me = CLUB, t = TABLE(2), sheet = V(t + 0x5c) ? V(V(t + 0x5c)) : 0, code = sheet ? V(sheet + 0x20) : 0, order[17], n = V(t + 0xa4), cursor = V(t + 0xbc);
  const U *men = (const U *)V(t + 0x40);
  if (code > 16) code = 0;
  Body body = open(menu, u"TEAM NEEDS", me, NICK(me), PAGE_SIDE | PAGE_OWN_SIDE), *b = &body;
  // Left: every position, the biggest need first, in the game's own order.
  ((void (FAST *)(U, U, U, U *))0x31dea0)(me, V(ROUND) < 7 ? V(ROUND) : 6, V(PICK), order);
  float edge = b->list.x1, y = 164, step = (b->list.y1 - y - 6) / (ONE_KIND_OF_LB ? 16 : 17);
  U have = 0, want = 0, place = 0, line = 0;
  text(150, 142, u"POSITION", 18, 0, OVER, LEFT);
  text(edge - 270, 142, u"PLAYERS", 18, 0, OVER, RIGHT);
  text(edge - 150, 142, u"NEEDED", 18, 0, OVER, RIGHT);
  text(edge - 28, 142, u"BEST", 18, 0, OVER, RIGHT);
  heads_line(96, edge - 24, 158);
  for (U i = 0; i < 17; i++) {
    U c = order[i] < 17 ? order[i] : 0, on = c == code;
    int h = held(me, c), w = needed(c), best = 0;
    if (!h && !w && !on) continue;                             // both kinds of linebacker stand together on our discs
    for (U k = 0; k < B(me + 0x11c); k++) { U p = V(me + 4 * k); if (B(p + 0x35) == c) { int v = shown_overall(p); if (v > best) best = v; } }
    Row look = row(72, edge, y, y + step, ROW_COMING, on);
    if (on) { have = h; want = w; place = line + 1; }
    float m = y + step / 2;
    y += step;
    number(126, m, ++line, 18, look.soft, RIGHT);
    text(150, m, group(c), 21, edge - 560, look.text, LEFT);
    number(edge - 270, m, h, 21, look.text, RIGHT);
    number(edge - 150, m, w, 21, look.soft, RIGHT);
    if (best) number(edge - 28, m, best, 21, look.text, RIGHT); else text(edge - 28, m, u"-", 21, 0, look.soft, RIGHT);
  }
  if (b->panel.x1 > b->panel.x0) {
    float l = PANE_X0 + 28, r = PANE_X1 - 28, end = b->list.y1;
    W s[48];
    pane(110, 262, wing_colour(me), 0);
    logo(me, PANE_X0 + 84, 186, 120);
    text(PANE_X0 + 164, 166, group(code), 32, r - PANE_X0 - 170, NOW, LEFT);
    put_number(put(put_number(put(s, u"HAVE "), have), u", NEED "), want);
    text(PANE_X0 + 164, 210, s, 20, 0, NORMAL, LEFT);
    put_number(put(s, u"NEED NO. "), place);
    text(r, 210, s, 20, 0, NORMAL, RIGHT);
    pane(274, 620, 0, 0);
    heading(l, r, 306, u"ON THE ROSTER");
    text(r - 260, 306, u"SALARY", 18, 0, OVER, RIGHT);
    text(r - 130, 306, u"OVERALL", 18, 0, OVER, RIGHT);
    text(r, 306, u"YEARS", 18, 0, OVER, RIGHT);
    heads_line(l, r, 326);
    if (!n || !men) text(l, 366, u"NOBODY AT THIS POSITION", 22, 0, NORMAL, LEFT);
    U first = cursor > 5 && n > 6 ? cursor - 5 : 0;
    y = 332;
    for (U i = first; men && i < n && i < first + 6; i++, y += 47) {
      U p = men[i], on = i == cursor, cell[11];
      if (!p) continue;
      Row look = row(PANE_X0 + 6, PANE_X1 - 6, y, y + 47, ROW_COMING, on);
      put(put(put(s, (Text)V(p + 0x10)), u" "), (Text)V(p + 0x14));
      text(l, y + 23, s, 22, r - l - 390, look.text, LEFT);
      if (hurt(p)) hurt_cross(l + 14 + text_width(s, 22), y + 23);
      text(r - 260, y + 23, (Text)((Three)V(0x540c58 + 8))(p, me, (U)cell), 20, 0, look.soft, RIGHT);
      number(r - 130, y + 23, shown_overall(p), 22, look.text, RIGHT);
      number(r, y + 23, V(p + 0x24) & 15, 20, look.soft, RIGHT);
    }
    pane(632, end, 0, 0);
    heading(l, r, 664, u"BEST LEFT IN THE DRAFT");
    heads_line(l, r, 684);
    look_best(code);
    y = 690;
    if (!boards.best[0]) text(l, 726, u"NOBODY LEFT AT THIS POSITION", 22, 0, NORMAL, LEFT);
    for (U i = 0; i < 3 && boards.best[i]; i++, y += 47) {
      U p = boards.best[i];
      if (i) rule(l, r, y);
      put(put(put(s, (Text)V(p + 0x10)), u" "), (Text)V(p + 0x14));
      text(l, y + 23, s, 22, 270, NORMAL, LEFT);
      text(l + 290, y + 23, school(p), 18, 210, OVER, LEFT);
      put_number(put(s, u"NO. "), boards.ranks[i]);
      text(r, y + 23, s, 20, 0, NORMAL, RIGHT);
    }
  }
  draft_buttons();
  prompt(B_A, u"");
  prompt(B_TRIGGERS, u"POSITION");
  prompt(B_RIGHT_CLICK, n ? u"PLAYER CARD" : u"");
  page_end();
}

// ---- scouted men -------------------------------------------------------------------------------------------------------
static float fact(float x, float y, Text name, Text value, float wide) {
  text(x, y, name, 17, 0, OVER, LEFT);
  return text(x + wide, y, value, 22, 0, NORMAL, RIGHT);
}
static void scouted(U man, U sheet) {
  static const Text words[] = {u"POOR", u"AVERAGE", u"GOOD", u"EXCELLENT"};
  float x0 = PANE_X0, x1 = PANE_X1, l = x0 + 28, r = x1 - 28, half = (r - l - 48) / 2;
  U level = *(volatile W *)(sheet + 4);
  W s[64], *e;
  Area face = {x0 + 20, 118, x0 + 232, 330};
  pane(110, 332, wing_colour(CLUB), 0);
  face_or_logo(&face, man, CLUB);
  holder(x1 - 128, 111, 180, 40, CLUB, u"OUR BOARD", 18);
  if (boards.who != man) { boards.who = man; boards.rank = place_on_list(man); }
  put_number(put(s, u"NO. "), boards.rank);
  capsule(x1 - 128, 184, 140, 42, s, 22);
  text(x0 + 256, 232, (Text)((One)0x145be0)(man), 32, r - x0 - 256, NOW, LEFT);
  put(put(put(s, spot(B(man + 0x35))), u", "), school(man));
  text(x0 + 256, 272, s, 20, r - x0 - 256, NORMAL, LEFT);
  e = put_number(s, B(man + 0x2b) / 12); *e++ = '-';
  put(put_number(put(put_number(e, B(man + 0x2b) % 12), u", "), B(man + 0x2a) + 150), u" LB");
  text(x0 + 256, 304, s, 18, 0, OVER, LEFT);
  pane(344, 836, 0, 0);
  for (U i = 0; i < 6; i++) {
    static const Text names[] = {u"40 YARD", u"BENCH", u"JUMP", u"SHUTTLE", u"HANDS", u"GPA"};
    switch (i) {
      case 0: hundredths(s, ((Real)0x31d0e0)(man, 0)); break;
      case 1: put_number(s, ((One)0x31d110)(man)); break;
      case 2: tenths(s, ((Real)0x31d180)(man, 0)); break;
      case 3: hundredths(s, ((Real)0x31d210)(man, 0)); break;
      case 4: put(put_number(s, ((One)0x31d240)(man)), u" OF 5"); break;
      default: tenths(s, ((Real)0x31d2d0)(man, 0));
    }
    float x = i & 1 ? l + half + 48 : l, y = 370 + i / 2 * 42;
    fact(x, y, names[i], s, half);
    if (i < 4 && !(i & 1)) rule(l, r, y + 21);
  }
  heading(l, r, 508, level > 2 ? u"SCOUTS' RATINGS" : u"SCOUTS' OPINION");
  if (level < 2) text(l, 552, u"MORE SCOUTING TIME NEEDED FOR RATINGS", 20, r - l, NORMAL, LEFT);
  else for (U i = 0; i < (level > 2 ? 12 : 3); i++) {
    U what = ((Pair)0x31d0c0)(man, i);
    int v = ((Three)0x31cfb0)(man, what, 0);
    float w = (r - l) / (level > 2 ? 4 : 3), x = l + (level > 2 ? i % 4 : i) * w, y = 552 + (level > 2 ? i / 4 * 38 : 0);
    if (level > 2) {
      text(x, y, (Text)((Pair)0x31d0a0)(what, 1), 18, 0, i < 3 ? NORMAL : OVER, LEFT);
      number(x + w - 40, y, v, 22, v >= 90 ? NOW : NORMAL, RIGHT);
    } else {
      text(x, y, (Text)((Pair)0x31d0a0)(what, 0), 18, w - 16, OVER, LEFT);
      text(x, y + 34, words[v < 50 ? 0 : v < 70 ? 1 : v < 90 ? 2 : 3], 24, 0, NORMAL, LEFT);
    }
  }
  float y = 724;
  U written = 0;
  for (U i = 0; level && i < 3; i++) {
    Text note = (Text)((Pair)0x31d900)(man, i);
    if (!note || !*note) continue;
    if (!written++) heading(l, r, 684, u"SCOUTS' NOTES");
    text(l, y, note, 19, r - l, NORMAL, LEFT);
    y += 36;
  }
  if (written) return;
  // Nothing written about him: who plays there for us today.
  U best[3] = {0, 0, 0}, code = B(man + 0x35) < 17 ? B(man + 0x35) : 0;
  for (U k = 0; k < B(CLUB + 0x11c); k++) {
    U p = V(CLUB + 4 * k), at = 3;
    if (!p || B(p + 0x35) != code) continue;
    for (; at && (!best[at - 1] || shown_overall(p) > shown_overall(best[at - 1])); at--) if (at < 3) best[at] = best[at - 1];
    if (at < 3) best[at] = p;
  }
  put(put(s, u"OUR "), group(code));
  y = level > 2 ? 684 : 644;                                   // under three lines of ratings there is room for two men
  heading(l, r, y, s);
  text(r, y, u"OVERALL", 18, 0, OVER, RIGHT);
  heads_line(l, r, y + 20);
  y += 26;
  if (!best[0]) text(l, y + 30, u"NOBODY YET", 22, 0, NORMAL, LEFT);
  for (U i = 0; i < (level > 2 ? 2 : 3) && best[i]; i++, y += 47) {
    if (i) rule(l, r, y);
    text(l, y + 23, (Text)((One)0x145be0)(best[i]), 22, r - l - 120, NORMAL, LEFT);
    number(r, y + 23, shown_overall(best[i]), 22, NORMAL, RIGHT);
  }
}
void draft_targets(U *menu, U mine) {
  U t = TABLE(3), n = V(t + 0xa4), cursor = V(t + 0xbc);
  const U *men = (const U *)V(t + 0x40);
  if (!men) n = 0;
  Body body = open(menu, u"SCOUTED PLAYERS", CLUB, NICK(CLUB), PAGE_SIDE | PAGE_OWN_SIDE), *b = &body;
  float edge = b->list.x1, y = 164;
  U fit = (U)((b->list.y1 - y - 6) / 48), first = n <= fit || cursor < fit / 2 ? 0 : cursor - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  if (!n) empty(&b->list, u"YOUR SCOUTS HAVE NOT WATCHED ANYBODY");
  else {
    text(96, 142, u"PLAYER", 18, 0, OVER, LEFT);
    text(edge - 400, 142, u"POS", 18, 0, OVER, RIGHT);
    text(edge - 370, 142, u"SCHOOL", 18, 0, OVER, LEFT);
    text(edge - 28, 142, u"SCOUTED", 18, 0, OVER, RIGHT);
    heads_line(96, edge - 24, 158);
  }
  for (U i = first; i < n && i < first + fit; i++, y += 48) {
    U p = men[i], on = i == cursor, sheet = p ? ((One)0x31ce40)(p) : 0;
    if (!p) continue;
    Row look = row(72, edge, y, y + 48, ROW_COMING, on);
    if (i > first && !on && i != cursor + 1) rule(96, edge - 24, y);
    float m = y + 24;
    text(96, m, (Text)((One)0x145be0)(p), 22, edge - 560, look.text, LEFT);
    text(edge - 400, m, spot(B(p + 0x35)), 20, 0, look.text, RIGHT);
    text(edge - 370, m, school(p), 18, 230, look.soft, LEFT);
    U level = sheet ? *(volatile W *)(sheet + 4) : 0;
    for (U k = 0; k < 3; k++) fill(edge - 100 + k * 25, m - 6, edge - 80 + k * 25, m + 6, k < level ? look.text : on ? 0x30000000 : RULE, k < level ? look.text : on ? 0x30000000 : RULE);
  }
  U man = cursor < n ? men[cursor] : 0, sheet = man ? ((One)0x31ce40)(man) : 0;
  if (b->panel.x1 > b->panel.x0) {
    if (sheet) scouted(man, sheet);
    else { pane(110, 836, wing_colour(CLUB), 0); logo(CLUB, PANE_MID, 472, 340); }
  }
  draft_buttons();
  prompt(B_A, mine && man ? u"DRAFT" : u"");
  prompt(B_RIGHT_CLICK, man ? u"PLAYER CARD" : u"");
  page_end();
}
