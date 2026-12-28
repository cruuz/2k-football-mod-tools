// MyNFL's table pages that had an art of their own in the original: injuries, transactions, the ESPN.com rookie pages, the
// training choices. The core's large class draws their tables with the game's own rows, columns, sorting and buttons; the
// rookie pages get the lit prospect's card beside the list, where the old page showed four small numbers.
#include "league.h"
enum { INJURIES = 0x52d478, TRANSACTIONS = 0x5623c0, BIG_BOARD = 0x53be3c, REPORT = 0x53c7f4, COMBINE = 0x53c9f4, MOCK = 0x53cc1c, RECAP = 0x56060c,
       GROUPS = 0x520648, SCHEDULE = 0x52071c, WHO = 0x55373c, PROGRESS = 0x551800, PREPARED = 0x551a40, EXERCISE = 0x520d7c };
#define LIT_PROSPECT V(0xcc0f50)                              // kept by the game for its own number table (0x35FAF0)
typedef float (FAST *Real)(U, U);
// The Big Board: the 25 best prospects, in the original of all positions only. The game's own list maker (0x35F140) takes a
// position too, so the triggers go through them, in the order of the Rookie Report's sheets (17 = all). Opening the page sets it to all.
#define BOARD_AT V(0xcc0d44)
#define SHEET_AT(i) V(V(0x53b65c + 4 * (i)) + 0x20)
static void board_turns(U *menu) {
  U keys = 0, at = 17;
  for (U pad = 4; pad--;) keys |= ((U (FAST *)(U *, U, U))0xf3780)(menu, pad, 0);
  if (!(keys & 0xc000)) return;                             // LT, RT
  while (at-- && SHEET_AT(at) != BOARD_AT) ;
  BOARD_AT = SHEET_AT((at + (keys & 0x8000 ? 1 : 16)) % 17);
  ((void (*)(void))0x35f140)();
  V(menu[0x10c / 4] + 0x65c + 0xbc) = 0;                      // the best of them is lit
  ((One)0x174c70)(menu[0x10c / 4] + 0x65c);                  // the table reads its rows again
}
static U rookies(U d) { return d == BIG_BOARD || d == REPORT || d == COMBINE || d == MOCK || d == RECAP; }
// For the common own_page(): 1 = ours.
U mynfl_table(U d, Page *p) {
  switch (d) {
    case COMBINE: p->foot = p->flags & PAGE_TICKER ? 656 : 700; return 1;
    case MOCK: p->foot = 880; p->sub = u"ROUND 1";       // fallthrough
    case BIG_BOARD: p->sub = BOARD_AT < 17 ? spot(BOARD_AT) : u"ALL POSITIONS";      // fallthrough
    case REPORT: case RECAP: p->flags |= PAGE_SIDE | PAGE_OWN_SIDE; return 1;
    case PROGRESS: case PREPARED: p->flags = (p->flags & ~(page_w > 1500 ? (U)PAGE_STRIP : 0u)) | PAGE_SIDE | PAGE_OWN_SIDE; return 1;
    case EXERCISE: p->flags |= PAGE_SIDE | PAGE_OWN_SIDE; return 1;
    case INJURIES: case TRANSACTIONS: case GROUPS: case SCHEDULE: case WHO: return 1;
  }
  return 0;
}
static W *decimal(W *at, float v, U ten) {                    // 4.36, 39.5
  int n = (int)(v * ten + .5f);
  at = put_number(at, n / (int)ten); *at++ = '.';
  if (ten == 100) *at++ = '0' + n / 10 % 10;
  *at++ = '0' + n % 10; *at = 0;
  return at;
}
static void measured(W *s, U man, U what) {
  switch (what) {
    case 0: decimal(s, ((Real)0x31d0e0)(man, 0), 100); break;
    case 1: put_number(s, ((One)0x31d110)(man)); break;
    case 2: decimal(s, ((Real)0x31d180)(man, 0), 10); break;
    case 3: decimal(s, ((Real)0x31d210)(man, 0), 100); break;
    case 4: put(put_number(s, ((One)0x31d240)(man)), u" OF 5"); break;
    default: decimal(s, ((Real)0x31d2d0)(man, 0), 10);
  }
}
static void size_of(W *s, U man) {
  W *e = put_number(s, B(man + 0x2b) / 12); *e++ = '-';
  put(put_number(put(put_number(e, B(man + 0x2b) % 12), u", "), B(man + 0x2a) + 150), u" LB");
}
static Text school(U man) { return V(man) ? (Text)V(V(man)) : u""; }
static void career(U man, float x0, float x1, float y) {      // the four numbers his position is measured by, with the game's own words
  float w = (x1 - x0) / 4;
  (void)man;
  for (U i = 0; i < 4; i++) {
    float m = x0 + (i + .5f) * w;
    text(m, y, ((Text (FAST *)(U))0x35fb40)(i), 32, w - 12, NOW, MIDDLE);
    text(m, y + 38, ((Text (FAST *)(U))0x35fb20)(i), 18, w - 12, OVER, MIDDLE);
  }
}
// Mel's Mock Draft: the first round, two lines a pick, the club that picks and what Mel says about the man.
#define PICKED(i) V(0xcc00d0 + 4 * (i))
#define PICKER(i) V(0xcc06c4 + 4 * (i))
static void mock(const Body *b, U t) {
  U n = V(t + 0xa4), cursor = V(t + 0xbc);
  float step = 84, y = b->list.y0 + 8, x1 = b->list.x1;
  U fit = (U)((b->list.y1 - y) / step), first = n <= fit || cursor <= fit / 2 ? 0 : cursor - fit / 2;
  W s[64];
  if (!n) { empty(&b->list, u"NO MOCK DRAFT YET"); return; }
  if (n > fit && first > n - fit) first = n - fit;
  for (U i = first; i < n && i < first + fit; i++, y += step) {
    U on = i == cursor, man = PICKED(i), who = PICKER(i);
    if (!man || !who) continue;
    Row look = row(72, x1, y, y + step, ROW_COMING, on);
    if (i > first && !on && i != cursor + 1) rule(96, x1 - 24, y);
    number(128, y + step / 2, i + 1, 28, look.text, RIGHT);
    logo(who, 186, y + step / 2, 64);
    text(236, y + 28, (Text)((One)0x145be0)(man), 27, x1 - 236 - 250, look.text, LEFT);
    put(put(put(s, spot(B(man + 0x35))), u", "), school(man));
    text(x1 - 26, y + 28, s, 20, 220, look.soft, RIGHT);
    text(236, y + 59, (Text)((Pair)0x31d900)(man, ~0u), 19, x1 - 236 - 26, look.soft, LEFT);
  }
  more_rows(b, first, n - first > fit ? n - first - fit : 0);
}
// Player Progress and the training's Preparation Results: on the left the men of one position and how far each has moved, beside
// them the chosen man with all his ratings at once, where the old page had three lines of numbers and six columns to page through.
// Every number is the page's own answer (0x365B20: 0 = before, 1 = now), so also what our Player Progress keeps week by week.
enum { VALUES = 27, MEN = 20 };                               // his overall and the 26 ratings, in the order of the position's own sheet
#define VALUE(menu, what, i) ((int (FAST *)(U, U, U, U, U))0x365b20)(menu, 0, what, i, 0)
static int value_now(U man, U sheet, U i) {                   // the same number for a rookie, whom the page answers with 0 throughout
  U a = sheet;
  __asm__ volatile("call *%3" : "+a"(a), "+c"(man), "+d"(i) : "r"(0x365b00) : "memory", "cc");
  return a;
}
static Text weeks_ago(void) {                                 // the third line's word when our Player Progress stands on a stored week
  U at = 0x365e39 + V(0x365e35), word;
  if (B(0x365e34) != 0xe8) return 0;
  __asm__ volatile("call *%1" : "=d"(word), "+r"(at) : : "eax", "ecx", "memory", "cc");
  return word == 0xeb92d8 ? 0 : (Text)word;
}
// Asked once a man, two men a picture: the training's old values cost 200,000 instructions each time. The game empties its own
// note of the last man (0xCC23FC) when the page opens; with it, the week and our weekly view ours starts anew.
typedef struct { U man; unsigned char was[VALUES], now[VALUES], first; } Moved;
static struct { U key; Moved men[MEN]; } moved;
static void as_he_was(U man, const U *whole) { for (U k = 0; k < 21; k++) if (V(man + 4 * k) != whole[k]) V(man + 4 * k) = whole[k]; }
static Moved *moved_of(U *menu, U d, U i, U *left) {
  U t = menu[0x10c / 4] + 0x65c, man = V(V(t + 0x40) + 4 * i), sheet = V(t + 0x64), cursor = V(t + 0xbc);
  Moved *m = moved.men + i % MEN;
  if (m->man == man) return m;
  if (!*left) return 0;
  --*left;
  m->man = man;
  V(t + 0xbc) = i;
  // The game turns the man back into who he was and forth again; at the ends of the scale (99, 0) that loses a point for good, one
  // for every look at him, and the next answer is off by it. His record is put back after each question.
  U whole[21];
  for (U k = 0; k < 21; k++) whole[k] = V(man + 4 * k);
  // Asked as a healthy man (no injury, word +0x28, bits 0 to 9): an injury is no fall of his rating, the red cross tells it, and
  // every other page shows the healthy number too (shown_overall).
  U injury = whole[10] & 0x3ff;
  whole[10] -= injury;
  as_he_was(man, whole);
  m->first = !(V(man + 0x24) >> 8 & 31) && !VALUE((U)menu, 1, 0);         // a rookie: nothing to compare with
  if (d == PREPARED && !m->first) {                           // the page's own two steps round its question, once for all 27
    for (U k = 0; k < VALUES; k++) m->now[k] = value_now(man, sheet, k);
    ((void (FAST *)(U, U, U))0x2abe60)(man, CLUB, 0);
    for (U k = 0; k < VALUES; k++) m->was[k] = value_now(man, sheet, k);
    ((void (FAST *)(U, U, U))0x2ab8f0)(man, CLUB, 0);
  } else for (U k = 0; k < VALUES; k++) {
    m->now[k] = m->first ? value_now(man, sheet, k) : VALUE((U)menu, 1, k);
    as_he_was(man, whole);
    m->was[k] = m->first ? m->now[k] : VALUE((U)menu, 0, k);
    as_he_was(man, whole);
  }
  whole[10] += injury;
  as_he_was(man, whole);
  // The weekly record keeps the overall of its day, the lower one when he was hurt then. Without any other change it has not moved.
  U same = 1;
  for (U k = 1; k < VALUES; k++) same &= m->was[k] == m->now[k];
  if (same) m->was[0] = m->now[0];
  V(t + 0xbc) = cursor;
  return m;
}
static void in_years(W *at, U man) {
  U years = V(man + 0x24) >> 8 & 31;
  if (years) put(put_number(at, years), years == 1 ? u" YEAR IN THE LEAGUE" : u" YEARS IN THE LEAGUE"); else put(at, u"ROOKIE");
}
static Text *spelled(U t) { return V(t + 0x4c) ? (Text *)V(t + 0x4c) : (Text *)V(t + 0x48); }
// How far a rating moved, its right edge at x. A fall has a small red arrow, so that it is told apart at a glance.
static void change(float x, float y, int by, float h, U c) {
  W s[8];
  if (!by) { text(x, y, u"-", h, 0, c, RIGHT); return; }
  put_number(put(s, by > 0 ? u"+" : u"-"), by > 0 ? by : -by);
  text(x, y, s, h, 0, c, RIGHT);
  if (by < 0) arrow(x - text_width(s, h) - 15, y, 0, 1, ESPN_RED);
}
static void progress(U *menu, U d, const Body *b) {
  U t = menu[0x10c / 4] + 0x65c, n = V(t + 0xa4), at = V(t + 0xbc), man = at < n ? V(V(t + 0x40) + 4 * at) : 0;
  float l = PANE_X0 + 28, r = PANE_X1 - 28, half = (r - l - 44) / 2, end = b->list.y1;
  W s[64], *e;
  if (!man) { pane(110, end, wing_colour(CLUB), 0); logo(CLUB, PANE_MID, (110 + end) / 2, 240); return; }
  U lit = V(t + 0xc0), kept = B(0x365b20) != 0x53;       // kept: our Player Progress answers
  Text since = d == PREPARED ? u"FROM THIS WEEK'S TRAINING" : kept ? weeks_ago() : 0;
  if (!since) since = kept && PHASE - 8 < 2 ? u"SINCE THE SEASON BEGAN" : u"SINCE LAST SEASON";
  U one = 1, up = 0, down = 0;
  const Moved *his = moved_of(menu, d, at, &one);
  const unsigned char *was = his->was, *now = his->now;
  for (U i = 1; i < VALUES; i++) { up += now[i] > was[i]; down += now[i] < was[i]; }
  pane(110, 306, wing_colour(CLUB), 0);
  Area face = {PANE_X0 + 14, 122, PANE_X0 + 186, 294};
  face_or_logo(&face, man, CLUB);
  float x = PANE_X0 + 212;
  float beside = r - x - (now[0] != was[0] ? 190 : 150);
  text(x, 146, (Text)((One)0x145be0)(man), 36, r - x - 150, NOW, LEFT);
  in_years(put(put(s, spot(B(man + 0x35))), u", "), man);
  text(x, 190, s, 22, r - x - 150, NORMAL, LEFT);
  text(x, 226, school(man), 22, r - x - 150, NORMAL, LEFT);
  if (his->first) put(s, u"NOTHING TO COMPARE YET");
  else if (!up && !down) put(s, u"NO RATING CHANGED");
  else {
    e = s;
    if (up) e = put(put_number(e, up), u" UP");
    if (up && down) e = put(e, u", ");
    if (down) put(put_number(e, down), u" DOWN");
  }
  text(x, 272, s, 24, beside, up || down ? NOW : NORMAL, LEFT);
  if (hurt(man)) {                                            // the numbers are the healthy man's (moved_of)
    fill(face.x0, face.y1 - 32, face.x1, face.y1, 0xe0101214, 0xe0101214);
    hurt_cross(PANE_X0 + 64, face.y1 - 16);
    text(PANE_X0 + 80, face.y1 - 16, ((Text (FAST *)(U))0x13e4c0)(man), 20, 98, NOW, LEFT);      // OUT, PROBABLE ... as the game says it
  }
  number(r, 176, now[0], 64, NOW, RIGHT);
  text(r, 230, u"OVERALL", 18, 0, OVER, RIGHT);
  if (now[0] != was[0]) {
    put_number(put(put_number(put(s, now[0] > was[0] ? u"+" : u"-"), now[0] > was[0] ? now[0] - was[0] : was[0] - now[0]), u" FROM "), was[0]);
    text(r, 272, s, 20, 0, NORMAL, RIGHT);
  }
  pane(318, end, 0, 0);
  heading(l, r, 346, u"RATINGS");
  text(r, 346, since, 18, 0, NORMAL, RIGHT);
  if (kept && d == PROGRESS) button(B_NEXT_SUB, r - text_width(since, 18) - 42, 346, 26);       // its button goes back week by week
  heads_line(l, r, 366);
  float y = 370, step = (end - 8 - y) / 13;
  for (U i = 1; i < VALUES; i++) {
    U k = i - 1, on = i + 1 == lit;
    float x0 = k < 13 ? l : l + half + 44, x1 = x0 + half, y0 = y + k % 13 * step, m = y0 + step / 2;
    int by = now[i] - was[i];
    if (k % 13) rule(x0, x1, y0);
    if (on) plate(x0 - 14, m - 10, x0 - 9, m + 10, 0, ESPN_RED);
    text(x0, m, spelled(t)[i + 1], 18, half - 136, on || by ? NOW : NORMAL, LEFT);
    if (by) change(x1 - 56, m, by, 20, NOW);
    number(x1, m, now[i], 25, on || by ? NOW : NORMAL, RIGHT);
  }
}
// The men of the position: overall and how far it moved, and the rating the cursor stands on.
static void movers(U *menu, U d, const Body *b) {
  U t = menu[0x10c / 4] + 0x65c, n = V(t + 0xa4), cursor = V(t + 0xbc), lit = V(t + 0xc0);
  float x0 = b->list.x0 + 30, x1 = b->list.x1 - 30, y = b->list.y0 + 54, step = n ? (b->list.y1 - 8 - y) / n : 0;
  if (!n) { empty(&b->list, u"NOBODY AT THIS POSITION"); return; }
  U key = V(t + 0x64) ^ (U)weeks_ago() ^ V(0xe576b4) << 8 ^ PHASE << 16 ^ CLUB, left = 1;
  if (moved.key != key || !V(0xcc23fc)) { moved.key = key; for (U i = 0; i < MEN; i++) moved.men[i].man = 0; }
  moved_of(menu, d, cursor, &left);
  left = 1;
  U large = n <= 5;                                           // few men: their faces and years beside the names
  step = step > (large ? 150 : 84) ? large ? 150 : 84 : step < 48 ? 48 : step;
  U fit = (U)((b->list.y1 - y) / step), first = n <= fit || cursor <= fit / 2 ? 0 : cursor - fit / 2, more = lit > 1 && lit <= VALUES;
  if (n > fit && first > n - fit) first = n - fit;
  float at = more ? x1 - 300 : x1 - 90;
  text(x0, b->list.y0 + 30, u"PLAYER", 18, 0, OVER, LEFT);
  text(at, b->list.y0 + 30, u"OVERALL", 18, 0, lit == 1 ? NOW : OVER, RIGHT);
  if (more) text(x1 - 84, b->list.y0 + 30, spelled(t)[lit], 18, 210, NOW, RIGHT);
  prompt(B_PAD, u"RATING");
  heads_line(x0, x1, b->list.y0 + 50);
  for (U i = first; i < n && i < first + fit; i++, y += step) {
    U on = i == cursor;
    float m = y + step / 2;
    const Moved *his = moved_of(menu, d, i, &left);
    Row look = row(b->list.x0 + 6, b->list.x1 - 6, y, y + step, ROW_COMING, on);
    if (i > first && !on && i != cursor + 1) rule(x0, x1, y);
    U man = V(V(t + 0x40) + 4 * i);
    float x = x0;
    if (large) { Area face = {x0 - 10, y + 10, x0 + step - 30, y + step - 10}; face_or_logo(&face, man, CLUB); x = x0 + step - 8; }
    text(x, large ? m - 16 : m, (Text)((One)0x145be0)(man), large ? 30 : 28, at - 120 - x, look.text, LEFT);
    if (hurt(man)) hurt_cross(at - 92, m);
    if (large) { W s[48]; in_years(s, man); text(x, m + 24, s, 20, at - 90 - x, look.soft, LEFT); }
    if (!his) continue;
    number(at, m, his->now[0], 34, look.text, RIGHT);
    change(at + 78, m, his->now[0] - his->was[0], 24, his->now[0] == his->was[0] ? look.soft : look.text);
    if (more) {
      int now = his->now[lit - 1], by = now - his->was[lit - 1];
      number(x1 - 84, m, now, 30, look.text, RIGHT);
      change(x1 - 4, m, by, 24, by ? look.text : look.soft);
    }
  }
  more_rows(b, first, n - first > fit ? n - first - fit : 0);
}
// ---- Define Exercise ----------------------------------------------------------------------------------------------------
// Left the settings, under them the day (its hours, 0x2AA850 / 0x2AAA10: the game refuses an exercise that does not fit).
// Right what the exercise trains (the drill's own mask, 0x51D358 + 0x14, a bit a rating as in 0xACD764) and the men it is for.
#define DRILL_KIND V(0xc8b22c)
#define DRILL_CHOICE V(0xc8b230)
#define DRILL_GROUP V(0xc8b250)
const struct { unsigned char at; const W *name; } trained[28] = {
  {0x36, u"SPEED"}, {0x37, u"AGILITY"}, {0x3c, u"STRENGTH"}, {0x3d, u"JUMPING"}, {0x44, u"CATCH"}, {0x42, u"PASS ACCURACY"}, {0x38, u"PASS ARM STRENGTH"},
  {0x3a, u"KICK POWER"}, {0x4a, u"KICK ACCURACY"}, {0x39, u"STAMINA"}, {0x47, u"SECURE BALL"}, {0x3b, u"DURABILITY"}, {0x41, u"BREAK TACKLE"},
  {0x43, u"PASS READ COVERAGE"}, {0x3f, u"RUN ROUTE"}, {0x45, u"RUN BLOCKING"}, {0x46, u"PASS BLOCKING"}, {0x40, u"TACKLE"}, {0x48, u"PASS RUSH"},
  {0x49, u"RUN DEFENSE"}, {0x3e, u"COVERAGE"}, {0x4e, u"COMPOSURE"}, {0x50, u"CONSISTENCY"}, {0x4c, u"LEADERSHIP"}, {0, 0}, {0x4f, u"SCRAMBLE"},
  {0, 0}, {0x51, u"AGGRESSIVENESS"}};
static U drill_of(U cursor) {                                 // coaches' films, press and meetings: every row has an exercise of its own
  U k = DRILL_KIND, many = k == 5 || k > 9, at = V(many ? 0xc8b238 + 4 * (cursor < 5 ? cursor : 0) : 0xc8b234);
  return at ? V(at) & 0x1ff : 0;
}
static U trains(U drill, U *bits) {                           // the ratings with a name, most of them two
  U mask = drill < 173 ? V(0x51d36c + 32 * drill) : 0, n = 0;
  if (drill && DRILL_KIND == 0) mask |= 4;                    // weights always give strength (0x2A9440), aerobics stamina (0x2AAB90)
  if (drill && DRILL_KIND == 1) mask |= 0x200;
  U own = DRILL_GROUP < 17 ? V(0x51e8f8 + 4 * DRILL_GROUP) : 0;       // first the ratings that count for the group's position, in the game's own list
  for (U pass = 0; pass < 2; pass++) for (U i = 0; i < 28 && n < 6; i++) if (mask >> i & 1 && trained[i].name && (own >> i & 1) != pass) bits[n++] = i;
  return n;
}
static U joins(U man) {                                       // the game's own rule, asked, not copied: our build changes it (safeties join the cornerbacks)
  U k = DRILL_KIND, at = V(0xc8b234), yes = 0x2ab610;
  if (k == 3 && !hurt(man)) return 0;                         // rehabilitation only does something for them (0x2AA290)
  if (!at || (k > 4 && k != 6)) return 0;
  if (k < 5 && DRILL_GROUP < 17) return B(man + 0x35) == DRILL_GROUP;       // the group is written into the plan only when it is assigned
  __asm__ volatile("push %1; call *%0" : "+a"(yes) : "r"(CLUB), "b"(at), "D"(man) : "ecx", "edx", "memory", "cc");
  return yes & 0xff;
}
// The old page's two arrows, -1 to 1 over the whole team, worked out by the game when the page opens (0x2B04F0). The same pair stands on
// Training Results (week.c, FOCUS): the first follows the last result and rises with praise, so it is morale, the second focus.
static void meter(float l, float r, float y, Text name, float v) {
  float x = l + 250;
  v = v < -1 ? -1 : v > 1 ? 1 : v;
  text(l, y, name, 24, 230, NOW, LEFT);
  plate(x, y - 5, r, y + 5, 5, 0xff33373d);
  float at = x + 10 + (r - x - 20) * (v + 1) / 2;
  plate(at - 8, y - 14, at + 8, y + 14, 5, wing_colour(CLUB));
}
static void the_day(const Body *b, float top, float low) {
  U me = ((U (*)(void))0x13ec70)(), day = V(0xc8b1f8);
  typedef int (FAST *Hours)(U, U);
  int all = ((Hours)0x2aa850)(me, day), used = ((Hours)0x2aaa10)(me, day);
  float l = b->list.x0 + 30, r = b->list.x1 - 30;
  W s[32];
  float step = (low - top - 144) / 2;
  if (step > 124) step = 124;
  glass(b->list.x0, top, b->list.x1, low, 0, 0);
  meter(l, r, top + 84 + step, u"TEAM MORALE", F(0xc8b2dc));
  meter(l, r, top + 84 + 2 * step, u"TEAM FOCUS", F(0xc8b2e0));
  text(l + 250, top + 84 + 2 * step + 34, u"POOR", 18, 0, OVER, LEFT);
  text(r, top + 84 + 2 * step + 34, u"GOOD", 18, 0, OVER, RIGHT);
  heading(l, r, top + 32, u"HOURS OF THE DAY");
  if (!all) { text(l, top + 84, u"DAY OFF", 30, 0, NOW, LEFT); return; }
  float x = l + 250, part = used < all ? (float)used / all : 1;
  put(put_number(put(put_number(s, used), u" OF "), all), u" USED");
  text(l, top + 84, s, 30, 230, NOW, LEFT);
  fill(x, top + 80, r, top + 88, 0xff33373d, 0xff33373d);
  fill(x, top + 80, x + (r - x) * part, top + 88, used > all ? ESPN_RED : NOW, used > all ? ESPN_RED : NOW);
}
static void exercise(U *menu, const Body *b) {
  U t = menu[0x10c / 4] + 0x65c, bits[6], n = trains(drill_of(V(t + 0xbc)), bits);
  float l = PANE_X0 + 28, r = PANE_X1 - 28, end = b->panel.y1;
  the_day(b, b->list.y1 + 12, end);
  float low = 110 + 60 + (n > 2 ? (n + 1) / 2 : 1) * 46 + 12;
  pane(110, low, wing_colour(CLUB), 0);
  heading(l, r, 144, u"WHAT IT TRAINS");
  if (!n) text(l, 193, DRILL_KIND == 3 ? u"SHORTENS INJURIES" : DRILL_KIND > 9 ? u"THE TEAM'S MOOD" : DRILL_KIND == 9 ? u"THE TEAM RESTS" : u"NO SINGLE RATING", 28, 0, NOW, LEFT);
  for (U i = 0; i < n; i++) text(i & 1 ? (l + r) / 2 + 10 : l, 193 + i / 2 * 46, trained[bits[i]].name, 28, (r - l) / 2 - 20, NOW, LEFT);
  pane(low + 12, end, 0, 0);
  heading(l, r, low + 46, DRILL_KIND == 3 ? u"THE INJURED" : DRILL_KIND == 9 ? u"WHO RESTS" : u"WHO TRAINS");
  float y = low + 74, step = 62, c1 = r - 130, c2 = r;
  U count = B(CLUB + 0x11c), rows = 0, more = 0, shown = n > 2 ? 2 : n;
  for (U i = 0; i < count; i++) rows += joins(V(CLUB + 4 * i));
  U k = DRILL_KIND, c = DRILL_CHOICE;
  if (rows) { W s[24]; put(put_number(s, rows), rows == 1 ? u" PLAYER" : u" PLAYERS"); text(r, low + 46, s, 18, 0, NORMAL, RIGHT); }
  if (!rows && k == 3) { text(l, low + 104, u"NOBODY IS HURT", 28, 0, NORMAL, LEFT); return; }
  if (!rows) {
    text(l, low + 104, k == 7 ? u"EVERYONE BUT THE LINEMEN" : k == 8 ? c == 15 ? u"THE 1ST TEAM" : c == 16 ? u"THE 2ND TEAM" : u"THE 3RD TEAM" : k > 4 ? u"THE WHOLE TEAM" : u"NOBODY CHOSEN YET", 28, r - l, NOW, LEFT);
    logo(CLUB, PANE_MID, (low + 130 + end) / 2, end - low - 180 < 260 ? end - low - 180 : 260);
    return;
  }
  if (shown) y += 22;
  for (U j = 0; j < shown; j++) text(j ? c2 : shown > 1 ? c1 : c2, low + 76, trained[bits[j]].name, 16, 122, OVER, RIGHT);
  U fit = (U)((end - 10 - y) / 46);
  step = (end - 10 - y) / (rows < fit ? rows : fit);
  if (step > 62) step = 62;
  for (U i = 0; i < count; i++) {
    U man = V(CLUB + 4 * i);
    if (!joins(man)) continue;
    if (more == fit) break;
    if (more++) rule(l, r, y);
    float m = y + step / 2;
    text(l, m, (Text)((One)0x145be0)(man), 26, c1 - 150 - l, NOW, LEFT);
    if (hurt(man)) hurt_cross(c1 - 120, m);
    for (U j = 0; j < shown; j++) { int v = B(man + trained[bits[j]].at); number(j ? c2 : shown > 1 ? c1 : c2, m, v > 99 ? 99 : v, 28, NOW, RIGHT); }
    y += step;
  }
}
// The areas of the page's tables, and what stands beside them. 0 = the core lays the tables out as the old page did.
U mynfl_parts(U *menu, U d, const Body *b, Area *part) {
  U man = LIT_PROSPECT;
  W s[64];
  if (page_w > 1500 && (d == PROGRESS || d == PREPARED)) { part[0].x1 = part[0].x0; movers(menu, d, b); return 1; }
  if (d == SCHEDULE && page_w > 1500) {                       // one day's drills; the hours they take stand under them
    the_day(b, 594, b->panel.y1);                            // the list's pane ends at 580, see own_page()
    prompt(B_Y, u"WEEKLY ON / OFF");
    return 0;
  }
  if (d == BIG_BOARD) { board_turns(menu); man = LIT_PROSPECT; prompt(B_TRIGGERS, u"POSITION"); }
  if (!rookies(d) || V(menu[0x10c / 4] + 0x658) < 2) return 0;
  part[1].x1 = part[1].x0;                                    // the small number table: its numbers stand on the card
  if (man) prompt(B_RIGHT_CLICK, u"PLAYER CARD");
  if (d == MOCK) { part[0].x1 = part[0].x0; mock(b, menu[0x10c / 4] + 0x65c); }
  if (d == COMBINE) {                                         // wide list, the man in one lit line under it
    float y1 = b->panel.y1, y0 = y1 - 166, l = 96;
    glass(72, y0, page_w - 72, y1, wing_colour(CLUB), 0);
    if (!man) return 1;
    text(l, y0 + 52, (Text)((One)0x145be0)(man), 38, 640, NOW, LEFT);
    put(put(put(s, spot(B(man + 0x35))), u", "), school(man)); text(l, y0 + 96, s, 22, 640, NORMAL, LEFT);
    size_of(s, man); text(l, y0 + 132, s, 20, 0, OVER, LEFT);
    text(page_w - 100, y0 + 30, u"COLLEGE CAREER", 18, 0, OVER, RIGHT);
    career(man, page_w - 72 - 720, page_w - 90, y0 + 84);
    return 1;
  }
  if (b->panel.x1 <= b->panel.x0) return 1;
  float l = PANE_X0 + 28, r = PANE_X1 - 28, half = (r - l - 48) / 2, end = b->panel.y1;
  pane(110, 330, wing_colour(CLUB), 0);
  pane(342, 610, 0, 0);
  pane(622, end, 0, 0);
  heading(l, r, 374, u"MEASURED");
  heading(l, r, 654, u"COLLEGE CAREER");
  if (!man) { logo(CLUB, PANE_MID, 220, 170); return 1; }
  float x0 = l;
  if (photographed(man)) { Area face = {PANE_X0 + 14, 122, PANE_X0 + 210, 318}; photo(&face, man, CLUB); x0 = PANE_X0 + 232; }
  text(x0, 172, (Text)((One)0x145be0)(man), 44, r - x0, NOW, LEFT);
  put(put(put(s, spot(B(man + 0x35))), u", "), school(man)); text(x0, 234, s, 26, r - x0, NORMAL, LEFT);
  size_of(s, man); text(x0, 286, s, 22, 0, OVER, LEFT);
  for (U i = 0; i < 6; i++) {
    static const Text names[] = {u"40 YARD", u"BENCH", u"JUMP", u"SHUTTLE", u"HANDS", u"GPA"};
    float x = i & 1 ? l + half + 48 : l, y = 430 + i / 2 * 60;
    measured(s, man, i);
    text(x, y, names[i], 20, 0, OVER, LEFT);
    text(x + half, y, s, 26, 0, NORMAL, RIGHT);
    if (i < 4) rule(x, x + half, y + 30);
  }
  career(man, l - 10, r + 10, 654 + (end - 654) * .42f);
  return 1;
}
void own_side(U *menu, U d, const Body *b) { if (d == PROGRESS || d == PREPARED) progress(menu, d, b); if (d == EXERCISE && page_w > 1500) exercise(menu, b); }
#ifndef COMMON_OWN_PAGE                                        // until the common one calls ours
U own_page(U *menu, U d, Page *p) {
  if (d == EXERCISE && page_w > 1500) p->foot = 126 + V(menu[0x10c / 4] + 0x65c + 0xa4) * 78;
  if (d == SCHEDULE) {
    // "W" was the box for "Add/Remove from weekly regimen"; the table belongs to the open page, the words of the disc stay as they are.
    static const Text heads[] = {u"WEEKLY", u"DRILL", u"SETS", u"WHO", u"DETAILS"}, days[] = {u"MONDAY", u"TUESDAY", u"WEDNESDAY", u"THURSDAY", u"FRIDAY"};
    U t = menu[0x10c / 4] + 0x65c;
    // The table's list of headings is the game's own memory, given back when the page closes (0x170802): only its words change, never its address.
    if (V(t + 0xa0) == 5 && V(t + 0x48)) for (U i = 0; i < 5; i++) V(V(t + 0x48) + 4 * i) = (U)heads[i];
    if (V(0xc8b1f8) < 5) p->sub = days[V(0xc8b1f8)];
    if (page_w > 1500) p->foot = 580;
  }
  if (d == EXERCISE) p->sub = (Text)V(menu[0x10c / 4] + 0x59c);           // the group that trains, where the old page wrote it (0x2B04D0)
  return mynfl_table(d, p);
}
U own_parts(U *menu, U d, const Body *b, Area *part) { return mynfl_parts(menu, d, b, part); }
#endif
