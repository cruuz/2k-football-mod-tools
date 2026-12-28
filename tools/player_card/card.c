// The player card, full screen: who he is on top, his live figure on the left, one of six views on the right.
#include "player.h"
#include "shown.h"
#include "positions.h"
#include "week.h"

typedef const signed char *Bytes;
#define BYTE(p, o) (*(volatile unsigned char *)((p) + (o)))
#define RATING(p, o) (*(volatile signed char *)((p) + (o)))
#define CALL0(a) (((U (*)(void))(a))())
#define CALL1(a, x) (((U (FAST *)(U))(a))((U)(x)))
#define CALL2(a, x, y) (((U (FAST *)(U, U))(a))((U)(x), (U)(y)))
#define SOFT  NORMAL
#define FAINT OVER
#define OFF   0xff4c5159                          // a view without anything in it

enum { RATINGS, SEASON, CAREER, AWARDS, CONTRACT, PROGRESS, VIEWS };
#define YEARS 26
#define ROWS 256
#define FIELDS 11
typedef struct { short year, club, games, won, folded, used; int v[FIELDS]; } Year;             // one season of his
typedef struct {
  U man, team, view, count, row, missing;
  U live;                                        // his record in the running game, or 0: today's numbers and health
  U scroll, open, more;
  float foot, since;                             // where the body ends; seconds since he stands there
  U rows[ROWS];                                  // the list the card was opened from
  short rank[8], among;                          // overall, the six ratings of his position, his pay
  int years;                                     // seasons kept in year[], the newest first
  Year year[YEARS], total;
  U alike;                                       // the list holds only his position
  float rate[YEARS + 1];                         // a passer's rating of each season and of the career, by the game
} Card;
_Static_assert(sizeof(Card) <= CARD_STATE_SIZE, "build.py: WORDS");
extern Card card_state;
#define C card_state
extern unsigned char card_page[];

// ---- what the game knows ------------------------------------------------------------------------------------------
static U pos_of(U man) { U p = BYTE(man, 0x35); return p < 17 ? p : 16; }
#define overall shown_overall                    // without his injury, like every page of the menus
static U team_of(U man) {                        // his club, then the all-star and other teams; 0 = nobody's
  U n = CALL0(0xc0960);
  for (U i = 0; i < n; i++) {
    U t = CALL1(0xc09b0, i);
    if (t && CALL2(0xc4060, t, man)) return t;
  }
  // A man on injured reserve or a practice squad is on no roster: that module answers at the end of the game's own search.
  // With a game loaded (or its loading flag set) the search says the visitors for everybody it does not find, so not there.
  return GAME_LOADED() || V(0xb9c28c) ? 0 : CALL1(0x241d10, man);
}
// In a game the two clubs are copies: 65 records a side at 0xB30C4C and 0xB321A0, in the order of the real club's list
// (0xE5FE68, 0xE5FE6C). The pages of the pause menu hand over such a copy or the man himself.
static U in_game(U man, U *real) {
  *real = man;
  if (V(0xa83a10)) for (U s = 0; s < 2; s++) {
    U first = s ? 0xb321a0 : 0xb30c4c, club = V(0xe5fe68 + 4 * s), i = (man - first) / 84;
    if (!club) continue;
    if (man >= first && i < 65) { if (V(club + 4 * i)) *real = V(club + 4 * i); return man; }
    for (i = 0; i < BYTE(club, 0x11c) && i < 65; i++) if (V(club + 4 * i) == man) return first + 84 * i;
  }
  return 0;
}
// The record of his club the shared marks know: in a game the one of the two clubs on the field with the same mark.
static U marked(U team) {
  if (team && V(0xa83a10)) for (U s = 0; s < 2; s++) {
    U club = V(0xe5fe68 + 4 * s);
    if (club && V(club + 0x10c) == V(team + 0x10c)) return club;
  }
  return team;
}
static int season_year(void) { return *(int *)0x3204ad - 11 + (int)CALL0(0xc4eb0); }   // the old card's own year base
static int years_pro(U man) { return V(man + 0x24) >> 8 & 31; }
static int age(U man) {                          // on September 1 of the season, the same on every page
  U b = V(man + 0x18);
  int now = season_year(), y = (b >> 21 & 127) + 1900, m = b >> 12 & 15;
  while (y + 100 <= now) y += 100;
  y = now - y - (m > 9 || (m == 9 && (b >> 16 & 31) > 1));
  return y;
}

// The six ratings that count for a position, then everybody else's in one fixed order. Offsets in the player record.
static const unsigned char kind[] = {0, 6, 6, 2, 5, 5, 5, 1, 1, 2, 7, 7, 3, 3, 3, 4, 4};
static const unsigned char first[8][6] = {
  {0x42, 0x38, 0x43, 0x4e, 0x36, 0x4f}, {0x36, 0x37, 0x41, 0x47, 0x44, 0x3c}, {0x36, 0x37, 0x44, 0x3f, 0x3d, 0x3c},
  {0x45, 0x46, 0x3c, 0x37, 0x36, 0x4e}, {0x48, 0x49, 0x40, 0x3c, 0x36, 0x3e}, {0x3e, 0x36, 0x37, 0x3d, 0x40, 0x44},
  {0x3a, 0x4a, 0x4e, 0x4c, 0x39, 0x3b}, {0x40, 0x49, 0x36, 0x3e, 0x48, 0x3c}};
static const unsigned char all[] = {0x36, 0x37, 0x3c, 0x3d, 0x42, 0x38, 0x43, 0x4e, 0x4c, 0x50, 0x4f, 0x41, 0x47, 0x4d,
  0x44, 0x3f, 0x45, 0x46, 0x40, 0x48, 0x49, 0x3e, 0x51, 0x39, 0x3b, 0x3a, 0x4a};
static const Text name[] = {u"SPEED", u"AGILITY", u"ARM STRENGTH", u"STAMINA", u"KICK POWER", u"DURABILITY", u"STRENGTH",
  u"JUMPING", u"COVERAGE", u"ROUTE RUNNING", u"TACKLE", u"BREAK TACKLE", u"ACCURACY", u"READ COVERAGE", u"CATCH",
  u"RUN BLOCK", u"PASS BLOCK", u"BALL SECURITY", u"PASS RUSH", u"RUN DEFENSE", u"KICK ACCURACY", 0, u"LEADERSHIP",
  u"POWER RUNNING", u"COMPOSURE", u"SCRAMBLE", u"CONSISTENCY", u"AGGRESSIVENESS"};

// His pay in one year of the contract (0 = its first), the way the game counts it: the yearly part of the kind of
// contract and an even share of the bonus.
static int pay_in(U m, int year) {
  U w = V(m + 0x24), length = w >> 24 & 15, bonus = w >> 20 & 15, total = *(unsigned short *)(m + 0xa);
  if (!length) return 0;
  return ((int (FAST *)(U, U, U, U, U))0xe6040)(total, w >> 16 & 15, bonus, year, length) +
         ((int (FAST *)(U, U, U))0xe6020)(total, bonus, length);
}
static int pay(U m) { U w = V(m + 0x24); return pay_in(m, (w >> 24 & 15) - (w & 15)); }

static void rank_him(void) {
  U p = pos_of(C.man);
  const unsigned char *key = first[kind[p]];
  int mine = overall(C.man), paid = pay(C.man);
  for (int k = 0; k < 8; k++) C.rank[k] = 1;
  C.among = 0;
  for (U i = 0; i < 32; i++) {
    U t = CALL1(0xc09b0, i);
    for (U n = t ? BYTE(t, 0x11c) : 0, k = 0; k < n; k++) {
      U m = V(t + 4 * k);
      if (!m || pos_of(m) != p) continue;
      C.among++;
      C.rank[0] += overall(m) > mine;
      C.rank[7] += pay(m) > paid;
      for (int r = 0; r < 6; r++) C.rank[r + 1] += RATING(m, key[r]) > RATING(C.man, key[r]);
    }
  }
}

// His history: one word a value (season of his career, field, value); the last word has the top bit.
enum { H_GAMES = 0, H_CLUB = 87, H_AWARD = 96, AWARD_COUNT = 10, H_RATING = 207, H_TRY = 59 };
enum { T_QB, T_RUN, T_CATCH, T_DEF, T_KICK, T_PUNT, T_LINE };
static const unsigned char table_of[] = {T_QB, T_KICK, T_PUNT, T_CATCH, T_DEF, T_DEF, T_DEF, T_RUN, T_RUN, T_CATCH, T_DEF, T_DEF,
  T_LINE, T_LINE, T_LINE, T_DEF, T_DEF};
static const unsigned char fields[][FIELDS] = {
  {7, 6, 8, 9, 10, 1, 2, 3}, {1, 2, 3, 12, 13, 14, 50, 39, 42, 23}, {12, 13, 14, 1, 2, 3, 50, 39, 42, 23},      // 39, 42, 23: touchdowns of returns and defense
  {18, 19, 106, 107, 21, 20, 55},
  {61, 63, 65, 67, 62, 64, 66, 68, 25, 26}, {32, 33, 34, 71}, {108, 109, 110}};
static const unsigned char field_count[] = {8, 10, 10, 7, 10, 4, 3};
enum { SUM, PERCENT, EACH, PASSER, HALVES, MADE, TRIED, GOOD, PAIR, LATE, SCORED };
// How a column comes from the fields a and b. LATE: only counted since this league began, before that there is no number.
typedef struct { unsigned char a, b, how, bright; Text head; } Col;
static const Col col_qb[] = {{0, 0, SUM, 0, u"COM"}, {1, 0, SUM, 0, u"ATT"}, {0, 1, PERCENT, 0, u"PCT"}, {2, 0, SUM, 1, u"YDS"},
  {2, 1, EACH, 0, u"AVG"}, {3, 0, SUM, 1, u"TD"}, {4, 0, SUM, 0, u"INT"}, {0, 0, PASSER, 0, u"RATE"},
  {5, 0, SUM, 0, u"ATT"}, {6, 0, SUM, 1, u"YDS"}, {6, 5, EACH, 0, u"AVG"}, {7, 0, SUM, 1, u"TD"}};
static const Col col_run[] = {{0, 0, SUM, 0, u"ATT"}, {1, 0, SUM, 1, u"YDS"}, {1, 0, EACH, 0, u"AVG"}, {2, 0, SUM, 1, u"TD"},
  {6, 3, LATE, 0, u"TGT"}, {3, 0, SUM, 0, u"REC"}, {4, 0, SUM, 1, u"YDS"}, {4, 3, EACH, 0, u"AVG"}, {5, 0, SUM, 1, u"TD"}};
static const Col col_catch[] = {{6, 0, LATE, 0, u"TGT"}, {0, 0, SUM, 0, u"REC"}, {1, 0, SUM, 1, u"YDS"}, {1, 0, EACH, 0, u"AVG"}, {2, 0, SUM, 1, u"TD"},
  {3, 0, SUM, 0, u"ATT"}, {4, 0, SUM, 1, u"YDS"}, {4, 3, EACH, 0, u"AVG"}, {5, 0, SUM, 1, u"TD"}};
static const Col col_def[] = {{0, 0, SUM, 1, u"TACKLES"}, {1, 0, HALVES, 1, u"SACKS"}, {3, 3, LATE, 0, u"QB HITS"},
  {2, 2, LATE, 0, u"PRESSURES"}, {4, 0, SUM, 0, u"FF"}, {5, 0, SUM, 1, u"INT"}, {6, 0, SUM, 0, u"YDS"}, {6, 5, EACH, 0, u"AVG"}};
static const Col col_kick[] = {{0, 0, MADE, 1, u"FGM"}, {4, 0, TRIED, 0, u"FGA"}, {0, 4, GOOD, 1, u"PCT"}, {0, 4, PAIR, 0, u"1-29"},
  {1, 5, PAIR, 0, u"30-39"}, {2, 6, PAIR, 0, u"40-49"}, {3, 7, PAIR, 0, u"50+"}, {8, 0, SUM, 0, u"XPM"}, {9, 0, SUM, 0, u"XPA"}};
static const Col col_punt[] = {{0, 0, SUM, 0, u"PUNTS"}, {1, 0, SUM, 1, u"YARDS"}, {1, 0, EACH, 1, u"AVERAGE"},
  {2, 0, SUM, 0, u"INSIDE 20"}, {3, 0, SUM, 0, u"TOUCHBACKS"}};
static const Col col_line[] = {{0, 0, LATE, 0, u"PRESSURES ALLOWED"}, {1, 1, LATE, 0, u"HITS ALLOWED"}, {2, 2, LATE, 1, u"SACKS ALLOWED"}};
static const struct { const Col *c; int n, split; Text left, right; } tables[] = {
  {col_qb, 12, 8, u"PASSING", u"RUSHING"}, {col_run, 9, 4, u"RUSHING", u"RECEIVING"}, {col_catch, 9, 5, u"RECEIVING", u"RUSHING"},
  {col_def, 8, 0, 0, 0}, {col_kick, 9, 0, 0, 0}, {col_punt, 5, 0, 0, 0}, {col_line, 3, 0, 0, 0}};

// Returned two-point tries, the column our option "defensive try" adds to the old card; here only for a man who has one.
static const Col col_try = {FIELDS - 1, 0, SUM, 0, u"D2PT"};
// All touchdowns a back or receiver scored, as the game's own total (0xD6) adds them: a number of SEASON, no column.
static const Col col_scored = {2, 5, SCORED, 1, 0};
static int tries(U group) { return group != T_KICK && group != T_QB && C.total.v[FIELDS - 1]; }

// Set by the build, 0 = option off: the word that points at the footer; the progress record; the running game's pressures.
extern const U card_links[3];
static void history(void) {
  U at = V(C.man + 0x2c), group = table_of[pos_of(C.man)];
  int n = years_pro(C.man), now = season_year();
  for (U i = 0; i < sizeof(C.year) / 4; i++) ((U *)C.year)[i] = 0;
  for (U i = 0; i < sizeof(Year) / 4; i++) ((U *)&C.total)[i] = 0;
  if (at) for (U w = 0, k = 0; !(w & 0x80000000) && k < 2000; k++, at += 4) {
    w = V(at);
    U field = w >> 16 & 127;
    int back = n - (int)(w >> 23 & 31), value = (short)w;
    if (w & 0x30000000 || back < 0 || back >= YEARS) continue;           // taken out, or a playoff value
    Year *y = &C.year[back];
    if (w & 0x40000000) y->folded = 1;                                   // many early seasons in one row
    if (field == H_CLUB) y->club = value;
    else if (field >= H_AWARD && field < H_AWARD + AWARD_COUNT) y->won |= 1 << (field - H_AWARD);
    else if (field == H_GAMES) { y->games = value; y->used |= value != 0; C.total.games += value; }
    else if (field == H_TRY && group != T_KICK) { y->v[FIELDS - 1] = value; y->used |= value != 0; C.total.v[FIELDS - 1] += value; }
    else for (int i = 0; i < field_count[group]; i++) if (fields[group][i] == field) {
      y->v[i] = value; y->used |= value != 0; C.total.v[i] += value;
    }
  }
  // In a game the stored numbers lack today's. The game's own function adds them, to this season and to the career.
  // Pressures and the linemen's numbers are our own (nfl2k5_pass_rush_stats): five bytes a man, until the game is over.
  if (C.live && CALL1(0xca7e0, C.live)) for (U s = 0; s < 0xb7; s++) {
    U field = V(0xa8a510 + 28 * s + 12);
    short *now_ = 0;
    int i = -1;
    if (field == H_GAMES) now_ = &C.year[0].games;
    else for (i = 0; i < field_count[group] && fields[group][i] != field; i++);
    if (!now_ && i >= field_count[group]) continue;
    int today = (int)((float (FAST *)(U, U, U))0xcb240)(C.live, s, 11), all = (int)((float (FAST *)(U, U, U))0xcb240)(C.live, s, 9);
    if (now_) { *now_ = today; C.total.games = all; } else { C.year[0].v[i] = today; C.total.v[i] = all; }
    C.year[0].used |= today != 0;
    if (!C.year[0].club) C.year[0].club = C.team ? (C.team - CALL1(0xc09b0, 0)) / 500 + 1 : 0;
  }
  U hook = 0xcb240;                               // that option asks this function for a number of its own, 0x4000; without it: no such number
  if (BYTE(hook, 0) == 0xe9) hook += 5 + V(hook + 1);
  if (C.live && group != T_KICK && V(hook) == 0x00fa819c && V(hook + 4) << 8 == 0x00004000) {
    int today = (int)((float (FAST *)(U, U, U))0xcb240)(C.live, 0x4000, 11);
    C.year[0].v[FIELDS - 1] = today; C.year[0].used |= today != 0;
    C.total.v[FIELDS - 1] = (int)((float (FAST *)(U, U, U))0xcb240)(C.live, 0x4000, 9);
  }
  U code = C.live && card_links[2] ? CALL1(0xbbaa0, C.live) & 255 : 0;
  if (code && code < 136) for (int i = 0; i < field_count[group]; i++) if (fields[group][i] >= 106) {
    int n = BYTE(card_links[2] + 5 * code, fields[group][i] - 106);
    C.year[0].v[i] += n; C.total.v[i] += n; C.year[0].used |= n != 0;
  }
  // Seasons with games move together, the newest first; the others stay only for the awards.
  C.years = 0;
  for (int i = 0; i < YEARS; i++) {
    C.year[i].year = now - i;
    if (C.year[i].used) C.years++;
  }
  _Static_assert(__builtin_offsetof(Card, total) == __builtin_offsetof(Card, year) + sizeof C.year, "rate[] goes by the place of the season");
  for (int i = 0; i <= YEARS; i++) {              // row 11 is this season in the game's own function, 9 the career; asked once a man
    const Year *y = i == YEARS ? &C.total : &C.year[i];
    C.rate[i] = y->v[1] && !group ? ((float (FAST *)(U, U, U))0xcb240)(C.live ? C.live : C.man, H_RATING, i == YEARS ? 9 : 11 + i) : 0;
  }
}
static int awards_of(void) { int n = 0; for (int i = 0; i < YEARS; i++) n |= C.year[i].won; return n; }

// ---- drawing ------------------------------------------------------------------------------------------------------
#define LEFT_X  96.f
#define RIGHT_X (page_w - 706)
#define TOP 418.f
static float body_end(void) { return C.foot - 24; }
static W *tenth(W *at, int n) {                  // 74 -> 7.4
  if (n < 0) { *at++ = '-'; n = -n; }
  at = put_number(at, n / 10); *at++ = '.'; return put_number(at, n % 10);
}
// One width of letters on the whole page: a text that is too long gets smaller, never narrower.
static float fits(Text s, float h, float room) {
  float w = text_width(s, h);
  return room > 0 && w > room ? h * room / w : h;
}
static float words(float x, float y, Text s, float h, float room, U colour, U align) {
  return text(x, y, s, fits(s, h, room), 0, colour, align);
}
static W *nth(W *at, int n) {
  int t = n % 100, u = n % 10;
  at = put_number(at, n);
  return put(at, t >= 11 && t <= 13 ? u"TH" : u == 1 ? u"ST" : u == 2 ? u"ND" : u == 3 ? u"RD" : u"TH");
}
static W *of_all(W *at, int rank) { at = nth(at, rank); at = put(at, u" OF "); return put_number(at, C.among); }
extern void strip(U *);
extern void crest(U, float, float, float, float, U);
// The club's 256 x 256 mark behind him, in the menus only: LOGOS reads one mark at a time from the disc, 0 until it is there.
static U big_logo(U team) {
  W name[24];
  if (!team || !V(team + 0x10c)) return 0;
  put(put(put(name, u"logo_"), (Text)V(team + 0x10c)), u"_0");
  return ((U (FAST *)(Text, U, Text))0x449e0)(u"LOGOS", 0x52545854, name);
}
// The core's scale (core.c, SX and SY).
#define SX (640 / page_w)
#define SY (448.f / 960)
static void put_mark(U picture, float x, float y, float h, U tint) {
  if (picture) crest(picture, (x - h / 2) * SX, (x + h / 2) * SX, (y - h / 2) * SY, (y + h / 2) * SY, tint);
}
// A club in a table: its mark, or its short name in a game, where only the marks of the two clubs on the field are open.
static void sign(U team, float x, float y, float size, float high) {
  if (GAME_LOADED()) text(x, y, (Text)V(team + 0x108), size, 60, QUIET, MIDDLE);
  else logo(team, x, y, high);
}
static void ratings(void) {
  const unsigned char *key = first[kind[pos_of(C.man)]];
  float wide = (RIGHT_X - LEFT_X + 36) / 3;
  const int keys = 6;
  W b[40];
  float size = 18;                               // the six names alike: the longest one sets the size
  for (int i = 0; i < keys; i++) {               // the room each number leaves: 100 needs more than 99
    put_number(b, RATING(C.man, key[i]));
    size = fits(name[key[i] - 0x36], size, wide - 52 - text_width(b, 54));
  }
  for (int i = 0; i < keys; i++) {
    float x = LEFT_X + wide * (i % 3), y = TOP + 104 * (i / 3);
    if (i % 3) fill(x - 18, y + 16, x - 17, y + 86, 0x38ffffff, 0x38ffffff);
    float w = number(x, y + 51, RATING(C.man, key[i]), 54, WHITE, LEFT);
    text(x + w + 16, y + 35, name[key[i] - 0x36], size, 0, QUIET, LEFT);
    of_all(b, C.rank[i + 1]);
    text(x + w + 16, y + 65, b, size < 17 ? 14 : 16, 0, FAINT, LEFT);
  }
  int n = 0, rows = (sizeof all - keys + 2) / 3;
  float y = TOP + 216, step = (body_end() - y) / rows;
  for (U i = 0; i < sizeof all; i++) {
    int own = 0;
    for (int k = 0; k < keys; k++) own |= key[k] == all[i];
    if (own) continue;
    float x = LEFT_X + wide * (n / rows), m = y + step * (n % rows) + step / 2;
    int v = RATING(C.man, all[i]);
    words(x, m, name[all[i] - 0x36], 15, wide - 90, v >= 70 ? SOFT : FAINT, LEFT);
    number(x + wide - 36, m, v, 18, v >= 70 ? QUIET : FAINT, RIGHT);
    n++;
  }
}

static U uncounted(const Year *y, int value) {   // the rule of the old card's own columns (pass rush stats)
  int back = y - C.year, elapsed = V(0xe576b8);
  if (y != &C.total) return (!value && back > elapsed) || y->folded;
  int counted = value;                           // a sum without his seasons before this league would be untrue
  for (int i = 0; i < YEARS; i++) if (C.year[i].used) {
    if ((C.year[i].folded || i > elapsed) && years_pro(C.man) > elapsed + 1) return 1;
    if (i <= elapsed) counted = 1;
  }
  return !counted;
}
// One decimal by the game's own printer (0x4A400, "%.1f", a list of floats): 7.95 is 7.9 or 8.0 exactly where the old card says so.
static void printed(W *b, float v) { ((void (FAST *)(W *, Text, const float *))0x4a400)(b, u"%.1f", &v); }
void FAST cell(W *b, const Year *y, const Col *c) {
  const int *v = y->v;
  int a = v[c->a], d = v[c->b];
  if (c->how == MADE || c->how == TRIED) a = v[c->a] + v[c->a + 1] + v[c->a + 2] + v[c->a + 3];
  if (c->how == SCORED) a = v[2] + v[5] + v[7] + v[8] + v[9];
  if (c->how == GOOD) { a = v[0] + v[1] + v[2] + v[3]; d = v[4] + v[5] + v[6] + v[7]; }
  if ((c->how == PERCENT || c->how == EACH || c->how == GOOD) && !d) { put(b, u"-"); return; }
  if (c->how == LATE && (uncounted(y, a) || a < d)) { put(b, u"-"); return; }
  if (c->how == PAIR) { W *e = put_number(b, a); *e++ = '/'; put_number(e, d); return; }
  if (c->how == PERCENT || c->how == GOOD) { volatile float part = (float)a / d; printed(b, part * 100); }
  else if (c->how == EACH) printed(b, (float)a / d);
  else if (c->how == HALVES) { if (a & 1) tenth(b, a * 5); else put_number(b, a / 2); }
  else if (c->how == PASSER) {
    if (!v[1]) { put(b, u"-"); return; }           // the game's own rating of that season (rows 11 to 26, 9 the career)
    printed(b, 100 * C.rate[y - C.year]);          // the career lies behind the last season
  } else put_number(b, a);
}
#define SHOWN 9
static void career(void) {
  U group = table_of[pos_of(C.man)];
  const Col *c = tables[group].c;
  int n = tables[group].n, split = tables[group].split, rows = C.years < SHOWN ? C.years : SHOWN;
  C.more = C.years - rows;
  if (!C.years) { text((LEFT_X + RIGHT_X) / 2, 600, years_pro(C.man) > 1 ? u"NO CAREER STATS ON FILE" : u"NO NFL GAMES YET", 28, 0, QUIET, MIDDLE); return; }
  if (group == T_LINE && !(C.total.v[0] | C.total.v[1] | C.total.v[2])) n = 0;
  const int plain = n;
  if (tries(group)) n++;
#define COL(i) ((i) < plain ? &c[i] : &col_try)
  // The columns take the measure of the total row; a share or an average can be longer in a single season (100.0 over 90.1).
  // The letters get smaller until there is air between the columns.
  float h = 19, small = 15, used, gap, wide[12], right[12], x, y = split ? TOP : TOP - 14;
  W b[24];
  do {
    h -= 1;
    used = text_width(u"2025", h) + 60 + text_width(u"126", h);
    for (int i = 0; i < n; i++) {
      U how = COL(i)->how;
      float v = 0, w = text_width(COL(i)->head, small), t;
      for (int k = how == PERCENT || how == EACH || how == PASSER || how == GOOD ? 0 : YEARS; k <= YEARS; k++) {
        if (k < YEARS && !C.year[k].used) continue;
        cell(b, k < YEARS ? &C.year[k] : &C.total, COL(i));
        if ((t = text_width(b, h)) > v) v = t;
      }
      used += wide[i] = v > w ? v : w;
    }
    gap = (RIGHT_X - LEFT_X - used) / (n + 2);
  } while (gap < 13 && h > 15);
  if (gap > 60) gap = 60;
  float club = LEFT_X + text_width(u"2025", h) + gap, games = club + 60 + gap + text_width(u"126", h);
  x = games;
  for (int i = 0; i < n; i++) right[i] = x += gap + wide[i];
  if (split) {
    float l = right[0] - wide[0], r = right[split] - wide[split];
    float w = text(l, y + 8, tables[group].left, small, 0, SOFT, LEFT);
    fill(l + w + 10, y + 8, right[split - 1], y + 9, RULE, RULE);
    w = text(r, y + 8, tables[group].right, small, 0, SOFT, LEFT);
    fill(r + w + 10, y + 8, right[plain - 1], y + 9, RULE, RULE);
  }
  text(LEFT_X, y + 32, u"YEAR", small, 0, FAINT, LEFT);
  text(club + 30, y + 32, u"TEAM", small, 0, FAINT, MIDDLE);
  text(games, y + 32, u"G", small, 0, FAINT, RIGHT);
  for (int i = 0; i < n; i++) text(right[i], y + 32, COL(i)->head, small, 0, FAINT, RIGHT);
  y += 48;
  float step = (body_end() - y) / (rows + 1);
  if (step > 44) step = 44;
  int skip = C.scroll, k = 0;
  for (int i = 0; i <= YEARS && k <= rows; i++) {
    const Year *z = i == YEARS || k == rows ? &C.total : &C.year[i];
    U all_ = z == &C.total;
    if (!all_ && (!z->used || skip-- > 0)) continue;
    float m = y + step * k + step / 2;
    if (all_) { fill(LEFT_X, m - step / 2, RIGHT_X, m - step / 2 + 1, 0x40ffffff, 0x40ffffff); text(LEFT_X, m, u"TOTAL", h, 0, WHITE, LEFT); }
    else {
      rule(LEFT_X, RIGHT_X, m - step / 2);
      if (z->folded) text(LEFT_X, m - h * .72f, u"UP TO", h * .55f, 0, FAINT, LEFT);
      number(LEFT_X, z->folded ? m + h * .34f : m, z->year, h, QUIET, LEFT);
      U t = z->club > 0 && z->club <= 32 ? CALL1(0xc09b0, z->club - 1) : 0;
      if (t) sign(t, club + 30, m, h, 30);
    }
    number(games, m, z->games, h, all_ ? WHITE : SOFT, RIGHT);
    for (int j = 0; j < n; j++) {
      cell(b, z, COL(j));
      text(right[j], m, b, h, 0, all_ ? COL(j)->bright ? WHITE : QUIET : COL(j)->bright ? QUIET : 0xff969ba3, RIGHT);
    }
    k++;
  }
}

static void check(float x, float y) {            // one white band of six corners; a career can hold thirty of them
  static const float at[] = {-8.4f, 2.4f, -5.6f, -.4f, -1.4f, 8.9f, -1.6f, 3.1f, 11.f, -5.7f, 8.f, -8.3f};
  U mat[40];
  strip(mat);
  for (int i = 0; i < 12; i += 2) {
    float p[] = {(x + at[i]) * (640.f / page_w), (y + at[i + 1]) * (448.f / 960), 30, 1};
    ((void (FAST *)(U))0x2cbe0)(WHITE);
    ((void (FAST *)(float *))0x2ca70)(p);
  }
  ((void (*)(void))0x2ca00)();
}
static void awards(void) {
  static const Text what[] = {u"NFL MVP", u"OFFENSIVE PLAYER OF THE YEAR", u"DEFENSIVE PLAYER OF THE YEAR", u"OFFENSIVE ROOKIE OF THE YEAR",
    u"DEFENSIVE ROOKIE OF THE YEAR", u"SUPER BOWL CHAMPION", u"SUPER BOWL MVP", u"PRO BOWL", u"ALL-PRO", u"RUSHING TITLE"};
  static const unsigned char order[] = {0, 1, 2, 3, 4, 5, 6, 8, 7, 9};
  unsigned char col[12];
  int any = awards_of(), n = 0, rows = 0, span = years_pro(C.man), won[AWARD_COUNT] = {0};
  float count = 50;                              // the counts end here; two digits need more room
  // Every veteran of the 32 clubs (1,626) and every free agent was looked up (data/nfl2k5_honors_2026.json); only the
  // four players and seven guests of 2004 who are still in the file were not, all of them over fifty.
  if (!any) {
    text((LEFT_X + RIGHT_X) / 2, 600, span <= 1 ? u"NO AWARDS YET" : age(C.man) > 45 ? u"NO AWARDS ON FILE" : u"NO AWARDS", 28, 0, QUIET, MIDDLE);
    return;
  }
  if (span < 1) span = 1;
  if (span > YEARS) span = YEARS;
  // Every season of a career up to ten years; of a longer one only the seasons he won something in.
  for (int i = 0; i < span && n < 12; i++) if (span <= 10 || C.year[i].won) col[n++] = i;
  for (int i = 0; i < AWARD_COUNT; i++) {
    rows += any >> i & 1;
    for (int k = 0; k < YEARS; k++) won[i] += C.year[k].won >> i & 1;
    if (won[i] > 9) count = 84;
  }
  float l = LEFT_X + 456, r = RIGHT_X - 22, step = n > 1 ? (r - l) / (n - 1) : 0, y = TOP;
  if (step > 90) { step = 90; l = r - step * (n - 1); }
  text(LEFT_X, y + 14, u"SEASON", 15, 0, FAINT, LEFT);
  for (int i = 0; i < n; i++) {
    W b[4] = {'0' + C.year[col[i]].year / 10 % 10, '0' + C.year[col[i]].year % 10, 0};
    text(r - step * i, y + 14, b, 17, 0, C.year[col[i]].won ? QUIET : FAINT, MIDDLE);
  }
  y += 32;
  float size = 24;                               // all lines alike: the longest one sets it
  for (int i = 0; i < AWARD_COUNT; i++) if (any >> i & 1) size = fits(what[i], size, l - 56 - LEFT_X - count);
  float high = (body_end() - y) / (rows > 6 ? rows : rows > 3 ? 6 : 4);        // a few awards may stand large
  for (int k = 0; k < AWARD_COUNT; k++) {
    int a = order[k];
    if (!(any >> a & 1)) continue;
    float m = y + high / 2;
    rule(LEFT_X, RIGHT_X, y);
    number(LEFT_X + count, m, won[a], high > 80 ? 60 : high > 50 ? 42 : 32, WHITE, RIGHT);
    text(LEFT_X + count + 22, m, what[a], size, 0, QUIET, LEFT);
    for (int i = 0; i < n; i++) if (C.year[col[i]].won >> a & 1) check(r - step * i, m);
    y += high;
  }
}

static W *money(W *at, int thousand) {          // the game's own writing, "49.37M"
  if (!thousand) return put(at, u"NONE");
  *at++ = '$';
  ((void (FAST *)(int, W *))0x31e580)(thousand, at);
  while (*at) at++;
  return at;
}
static void contract(void) {
  U m = C.man, w = V(m + 0x24);
  int length = w >> 24 & 15, left = w & 15, now = season_year(), most = 1;
  float wide = (RIGHT_X - LEFT_X) / 3, y = TOP + 24;
  W b[40];
  if (!C.team || !length) { text((LEFT_X + RIGHT_X) / 2, 600, C.team ? u"NOT SIGNED" : u"FREE AGENT, NO CONTRACT", 28, 0, QUIET, MIDDLE); return; }
  static const Text head[] = {u"THIS SEASON", u"TOTAL VALUE", u"YEARS LEFT"};
  for (int i = 0; i < 3; i++) {
    float x = LEFT_X + wide * i;
    if (i) fill(x - 18, y - 8, x - 17, y + 107, 0x38ffffff, 0x38ffffff);
    text(x, y, head[i], 18, 0, SOFT, LEFT);
    if (i == 2) put_number(b, left); else money(b, i ? (int)CALL1(0xe5fe0, m) : pay(m));
    words(x, y + 48, b, 50, wide - 40, WHITE, LEFT);
    if (i == 0) of_all(b, C.rank[7]);
    else if (i == 1) put(put_number(b, length), length == 1 ? u" YEAR" : u" YEARS");
    else {                                     // the order of the game's own status column (0x2B9E00)
      U pick = CALL1(0x323060, m);
      put(b, pick && !(V(pick + 8) & 0x1c000000) ? u"NOT SIGNED" : BYTE(m, 8) & 8 ? u"RETIRING" : left > 1 ? u"SIGNED" : left ? u"LAST YEAR" : u"EXPIRING");
    }
    words(x, y + 97, b, 16, wide - 40, FAINT, LEFT);
  }
  // Every season still to come, this one bright.
  y += 158;
  text(LEFT_X, y, u"PAY BY SEASON", 18, 0, SOFT, LEFT);
  rule(LEFT_X, RIGHT_X, y + 20);
  int n = left < 1 ? 1 : left;
  float step = (RIGHT_X - LEFT_X) / (n > 6 ? n : 6), foot = body_end() - 88, high = foot - y - 66;
  for (int i = 0; i < n; i++) { int v = pay_in(m, length - left + i); if (v > most) most = v; }
  for (int i = 0; i < n; i++) {
    int v = pay_in(m, length - left + i);
    float x = LEFT_X + step * i, tall = high * v / most;
    fill(x, foot - tall, x + step - 14, foot, i ? 0x46ffffff : WHITE, i ? 0x46ffffff : WHITE);
    money(b, v);
    words(x + (step - 14) / 2, foot - tall - 18, b, n > 8 ? 16 : 20, step - 8, i ? QUIET : WHITE, MIDDLE);
    number(x + (step - 14) / 2, foot + 20, now + i, 16, i ? FAINT : QUIET, MIDDLE);
  }
  text(LEFT_X, body_end() - 16, u"COST IF RELEASED", 18, 0, SOFT, LEFT);
  money(b, (int)CALL1(0x13ed00, m));
  text(LEFT_X + 290, body_end() - 16, b, 22, 0, QUIET, LEFT);
}

// The games of this season the league file keeps (block 6 of the footer, nfl2k5_history_screen): only those of your own team.
#define GAMES 24
static int games_of(const unsigned char **game, const unsigned char **line, int most) {
  U root = V(0xb72918), at = card_links[0] ? V(card_links[0]) : 0, link, off;
  int n = 0;
  if (V(0xe576a0) != 2 || at < 0x10000 || at >= 0x8000000 || at & 3 || V(at) != 0x354b32 + ((U)'X' << 24) || !root) return 0;
  link = (C.man - V(root + 4)) / 0x54;
  if (link >= V(root) || V(at + 0x40 + 16 * 5) << 16 != 6 << 16) return 0;
  off = V(at + 0x44 + 16 * 5);
  if (off < 0x200 || off + V(at + 0x48 + 16 * 5) > V(at + 12)) return 0;
  const unsigned char *b = (const unsigned char *)(at + off);
  if (*(const unsigned short *)b != season_year() || b[2] > GAMES) return 0;
  for (int week = 0; week < 32; week++) for (int g = 0; g < b[2] && n < most; g++) {
    const unsigned char *e = b + 16 + 512 * g;
    if (!(e[7] & 1) || e[8] > 23 || e[0] != week) continue;
    for (int i = 0; i < e[8]; i++) if (*(const unsigned short *)(e + 144 + 16 * i) == link) {
      game[n] = e; line[n++] = e + 144 + 16 * i;
      break;
    }
  }
  return n;
}
static W *line_text(W *at, U what, const short *v) {     // kinds and values as the league file writes them
  static const Text word[5][5] = {{u"/", u"  ", u" YDS  ", u" TD  ", u" INT"}, {u" CAR  ", u" YDS  ", u" TD"}, {u" REC  ", u" YDS  ", u" TD"},
    {u" TACKLES  ", u" SACKS  ", u" INT  ", u" FF"}, {u" / ", u" FG  ", u" / ", u" XP"}};
  static const unsigned char many[] = {5, 3, 3, 4, 4};
  for (int i = 0; i < many[what]; i++) {
    if (what == 3 && i == 1) { at = v[1] & 1 ? tenth(at, v[1] * 5) : put_number(at, v[1] / 2); }
    else at = put_number(at, v[i]);
    at = put(at, what == 3 && i < 2 && v[i] == 1 + i ? i ? u" SACK  " : u" TACKLE  " : word[what][i]);   // v[1] counts half sacks
  }
  return at;
}
static void season(void) {
  static const unsigned char big[][6] = {{3, 5, 6, 7, 2, 9}, {1, 0, 2, 3, 5, 6}, {1, 2, 3, 4, 0, 6}, {0, 1, 5, 2, 3, 4},
    {0, 1, 2, 6, 7, 8}, {0, 1, 2, 3, 4, 99}, {0, 1, 2, 99, 99, 99}};
  static const Text qb[] = {u"PASSING YARDS", u"TOUCHDOWN PASSES", u"INTERCEPTIONS", u"PASSER RATING", u"COMPLETION PCT", u"RUSHING YARDS"};
  static const Text run[] = {u"RUSHING YARDS", u"CARRIES", u"YARDS PER CARRY", u"TOUCHDOWNS", u"CATCHES", u"RECEIVING YARDS"};
  static const Text get[] = {u"CATCHES", u"RECEIVING YARDS", u"YARDS PER CATCH", u"TOUCHDOWNS", u"TARGETS", u"RUSHING YARDS"};
  static const Text def[] = {u"TACKLES", u"SACKS", u"INTERCEPTIONS", u"QB HITS", u"PRESSURES", u"FORCED FUMBLES"};
  static const Text kick[] = {u"FIELD GOALS", u"ATTEMPTS", u"FIELD GOAL PCT", u"FROM 50 AND OUT", u"EXTRA POINTS", u"ATTEMPTS"};
  static const Text punt[] = {u"PUNTS", u"YARDS", u"YARDS PER PUNT", u"INSIDE THE 20", u"TOUCHBACKS"};
  static const Text line_[] = {u"PRESSURES ALLOWED", u"HITS ALLOWED", u"SACKS ALLOWED"};
  static const Text *const names[] = {qb, run, get, def, kick, punt, line_};
  const unsigned char *game[GAMES], *mine[GAMES];
  U group = table_of[pos_of(C.man)];
  float wide = (RIGHT_X - LEFT_X) / 3;
  W b[96];
  for (int i = 0; i < 6 && big[group][i] != 99; i++) {
    const Col *c = i == 3 && (group == T_RUN || group == T_CATCH) ? &col_scored : &tables[group].c[big[group][i]];
    float x = LEFT_X + wide * (i % 3), y = TOP + 104 * (i / 3);
    if (i % 3) fill(x - 18, y + 16, x - 17, y + 86, 0x38ffffff, 0x38ffffff);
    cell(b, &C.year[0], c);
    float w = words(x, y + 34, b, 46, 170, WHITE, LEFT);
    words(x, y + 78, names[group][i], 18, wide - 40, QUIET, LEFT);
    if (C.year[1].used) {
      number(x + w + 16, y + 22, season_year() - 1, 16, FAINT, LEFT);
      cell(b, &C.year[1], c);
      text(x + w + 16, y + 44, b, 20, 0, QUIET, LEFT);
    }
  }
  int n = games_of(game, mine, GAMES), shown = n < 5 ? n : 5, from = n - shown - C.scroll;
  float y = TOP + 226;
  C.more = n - shown;
  if (!n) return;
  heading(LEFT_X, RIGHT_X, y, u"GAME LOG");
  y += 22;
  float step = (body_end() - y) / 5;
  for (int i = 0; i < shown; i++) {
    const unsigned char *g = game[from + shown - 1 - i], *l = mine[from + shown - 1 - i];
    U away = g[6] & 1, them = away ? g[2] : g[3], us = away ? g[5] : g[4], theirs = away ? g[4] : g[5];
    float m = y + step * i + step / 2;
    rule(LEFT_X, RIGHT_X, m - step / 2);
    week_put(b, g[0]);
    text(LEFT_X, m, b, 17, 0, SOFT, LEFT);
    text(LEFT_X + 176, m, away ? week_between(g[0]) : u"VS", 16, 0, FAINT, RIGHT);
    sign(CALL1(0xc09b0, them), LEFT_X + 206, m, 17, 32);
    put_number(put(put_number(put(b, us > theirs ? u"W  " : us < theirs ? u"L  " : u"T  "), us), u" - "), theirs);
    text(LEFT_X + 244, m, b, 17, 0, QUIET, LEFT);
    line_text(b, l[3] >= 1 && l[3] <= 5 ? l[3] - 1 : 0, (const short *)(l + 4));
    words(RIGHT_X, m, b, 17, 520, QUIET, RIGHT);
  }
}

// Player Progress (nfl2k5_player_progression): ratings at the start of the season and after each week, only your own team in MyNFL.
static const unsigned char *progress_of(void) {
  const unsigned char *p = (const unsigned char *)card_links[1];
  U team = V(0xe576cc);
  if (!p || V(0xe576a0) != 2 || *(const U *)p != 0x33475050 || *(const unsigned short *)(p + 6) != (V(0xe576b8) & 0xffff))      // the season counted from 0, as that module writes it
      return 0;
  if (!team || !CALL2(0xc4060, team, C.man)) return 0;
  for (int i = 0; i < 65; i++) {
    const unsigned char *s = p + 32 + 527 * i;
    if ((s[4] & 3) == 3 && *(const unsigned short *)s == *(const unsigned short *)(C.man + 4) && s[2] == BYTE(C.man, 0x35)
        && (s[3] & 127) == (V(C.man + 0x20) >> 3 & 127)) return s;
  }
  return 0;
}
static W *signed_number(W *at, int n) { if (n > 0) *at++ = '+'; return put_number(at, n); }
// His overall with those 28 ratings and without an injury: the module's own number after a game is the lowered one of a hurt man.
static int overall_with(const unsigned char *ratings) {
  U copy[21];
  for (U i = 0; i < 21; i++) copy[i] = V(C.man + 4 * i);
  for (U i = 0; i < 28; i++) ((unsigned char *)copy)[0x36 + i] = ratings[i];
  copy[10] &= ~0x3ffu;
  return overall_now((U)copy);
}
static void progress(void) {
  const unsigned char *s = progress_of(), *p = (const unsigned char *)card_links[1], *key = first[kind[pos_of(C.man)]];
  if (!s) return;
  int now = overall(C.man), then = overall_with(s + 6), count = p[10] < 17 ? p[10] : 17, n = 0;
  float x = LEFT_X, wide = (RIGHT_X - LEFT_X) / 3;
  W b[16];
  float w = number(x, TOP + 51, now, 54, WHITE, LEFT);
  text(x + w + 18, TOP + 35, u"OVERALL NOW", 18, 0, QUIET, LEFT);
  if (now == then) put(b, u"NO CHANGE"); else signed_number(b, now - then);
  text(x + w + 18, TOP + 67, b, 16, 0, now > then ? WHITE : FAINT, LEFT);
  w = number(x + wide + 70, TOP + 51, then, 54, QUIET, LEFT);      // 70: room for a man at 100
  text(x + wide + 70 + w + 18, TOP + 35, u"SEASON START", 18, 0, SOFT, LEFT);
  // The overall after each of his club's games, the oldest first. The record keeps 17: with the first playoff game their numbers are not known.
  int numbered = count < 17 || p[9] < 18;
  float y = TOP + 112, step = (RIGHT_X - LEFT_X - 130) / 17;
  rule(LEFT_X, RIGHT_X, y - 8);
  text(x, y + 10, numbered ? u"GAME" : u"LAST 17 GAMES", 15, 0, FAINT, LEFT);
  text(x, y + 44, u"OVERALL", 15, 0, FAINT, LEFT);
  float letter = 19;                             // 100 beside 100 touches at 19
  for (int i = 0; i < count; i++) if (overall_with(s + 34 + 29 * ((p[11] + 17 - count + i) % 17)) > 99) letter = 15;
  for (int i = 0; i < count; i++) {
    int at = (p[11] + 17 - count + i) % 17;
    float m = x + 130 + step * i + step / 2;
    if (numbered) number(m, y + 10, i + 1, 15, FAINT, MIDDLE);
    number(m, y + 44, overall_with(s + 34 + 29 * at), letter, i == count - 1 ? WHITE : SOFT, MIDDLE);
  }
  y = TOP + 214;
  heading(LEFT_X, RIGHT_X, y, u"RATINGS CHANGED SINCE THE SEASON BEGAN");
  y += 24;
  int many = 0;
  float size = 17;                               // all 27 have room; the longest name sets the size
  for (U i = 0; i < sizeof all; i++) if (RATING(C.man, all[i]) != (signed char)s[6 + all[i] - 0x36]) {
    many++;
    size = fits(name[all[i] - 0x36], size, wide - 130);
  }
  int rows = many > 15 ? 9 : 5;
  float high = (body_end() - y) / rows;
  for (int k = 0; k < 2; k++) for (U i = 0; i < sizeof all; i++) {   // the six that count come first
    int own = 0, v = RATING(C.man, all[i]), old = (signed char)s[6 + all[i] - 0x36];
    for (int j = 0; j < 6; j++) own |= key[j] == all[i];
    if (own == k || v == old) continue;
    float at = LEFT_X + wide * (n / rows), m = y + high * (n % rows) + high / 2;
    text(at, m, name[all[i] - 0x36], size, 0, own ? QUIET : SOFT, LEFT);
    signed_number(b, v - old);
    text(at + wide - 84, m, b, 17, 0, v > old ? WHITE : FAINT, RIGHT);
    number(at + wide - 36, m, v, 19, QUIET, RIGHT);
    n++;
  }
  if (!n) text(LEFT_X, y + 30, u"NO RATING HAS CHANGED YET", 20, 0, SOFT, LEFT);
}

// ---- the page -----------------------------------------------------------------------------------------------------
// Three panels of the core's black glass: who he is, one view of him, and his own with the club's light and its mark.
// He stands before the last one and reaches out of it, into the title bar.
#define HERO_X0   (page_w - 664)
#define HERO_X1   (page_w - 72)
#define HERO_X    ((HERO_X0 + HERO_X1) / 2)
#define FACE      272.f                          // his headshot in a game, 128 x 128 on the disc
#define HERO_TOP  30.f                           // top of his helmet
static const Text tab[] = {u"RATINGS", u"SEASON", u"CAREER", u"AWARDS", u"CONTRACT", u"PROGRESS"};
static U filled(U view) {                        // has he anything to show there
  if (view == CAREER) return C.years != 0;
  if (view == AWARDS) return awards_of() != 0;
  if (view == SEASON) return C.year[0].used;
  if (view == PROGRESS) return progress_of() != 0;
  return view == RATINGS || view == CONTRACT;
}
static void head(void) {
  U m = C.man;
  W b[48], *e;
  glass(72, 110, RIGHT_X + 24, 344, club_colour(C.team), 0);
  U game = GAME_LOADED();                        // then his picture stands large in his own panel
  Area f = {LEFT_X, 126, LEFT_X + 142, 268};
  if (!game) photo(&f, m, C.team);
  float x = LEFT_X + (game ? 0 : 164), r = RIGHT_X - 78, room = r - 100 - x, total = 0, gap, h, wide[7], k = LEFT_X;
  U body = C.live ? C.live : m;
  int today = can_play_hurt(body) ? overall_now(body) : -1;
  rating_ring(r, 196, 74, overall(m), today);
  h = 21;
  words(x, 143, (Text)V(m + 0x10), 26, room, SOFT, LEFT);
  words(x, 196, (Text)V(m + 0x14), 62, room, WHITE, LEFT);
  *b = '#';
  e = put(put_number(b + 1, V(m + 0x20) >> 3 & 127), u"   ");
  put(e, position_long(pos_of(m)));
  float after = x + words(x, 252, b, 24, room, QUIET, LEFT) + 22;
  room = r - 106 - after;                                    // down here the ring is narrower than at its middle
  e = of_all(b, C.rank[0]);
  put(put(e, u" "), position_few(pos_of(m)));
  if (text_width(b, 15) > room) *e = 0;                      // DEFENSIVE TACKLE leaves no room to say his position a second time
  h = fits(b, 17, room);
  float w = text_width(b, h) + 30;
  if (C.team) capsule(after + w / 2, 252, w, 31, b, h);       // a free agent: the title says so
  h = 21;
  // The facts share the line evenly; the line gets smaller for a long college or injury, never narrower.
  Text what[] = {u"AGE", u"BORN", u"HEIGHT", u"WEIGHT", u"COLLEGE", u"SEASON", u"HEALTH"};
  W v[7][24];
  int high = BYTE(m, 0x2b), pro = years_pro(m), weeks = V(body + 0x20) >> 22 & 255;
  U born = V(m + 0x18), ill = hurt(body);
  put_number(v[0], age(m));
  e = put_number(v[1], born >> 12 & 15); *e++ = '/'; e = put_number(e, born >> 16 & 31); *e++ = '/';
  put_number(e, season_year() - age(m) - ((born >> 12 & 15) > 9 || ((born >> 12 & 15) == 9 && (born >> 16 & 31) > 1)));
  e = put_number(v[2], high / 12); *e++ = '-'; put_number(e, high % 12);
  put(put_number(v[3], BYTE(m, 0x2a) + 150), u" LB");
  if (pro <= 1) put(v[5], u"ROOKIE"); else nth(v[5], pro);
  if (!ill) put(v[6], u"HEALTHY");
  else if (today >= 0) put(put_number(put(v[6], u"HURT, "), today), u" NOW");
  else put(put_number(put(v[6], u"OUT "), weeks), weeks == 1 ? u" WEEK" : u" WEEKS");
  if (ill) what[6] = injury_name(body);
  Text value[] = {v[0], v[1], v[2], v[3], V(m) ? (Text)V(V(m)) : u"-", v[5], v[6]};
  for (;; h -= 1) {
    total = 0;
    for (int i = 0; i < 7; i++) {
      float w = text_width(value[i], h), l = text_width(what[i], h * .76f) + (i == 6 && ill ? 20 : 0);
      total += wide[i] = w > l ? w : l;
    }
    gap = (RIGHT_X - LEFT_X - total) / 6;
    if (gap >= 20 || h < 16) break;
  }
  if (gap > 44) gap = 44;
  for (int i = 0; i < 7; i++) {
    text(k + (i == 6 && ill ? 20 : 0), 291, what[i], h * .76f, 0, FAINT, LEFT);
    if (i == 6 && ill) hurt_cross(k + 7, 291);
    text(k, 317, value[i], h, 0, i == 6 && ill ? WHITE : QUIET, LEFT);
    k += wide[i] + gap;
  }
}
static void tabs(void) {
  float used = 0, h = 20, x = LEFT_X + 40, room = RIGHT_X - 40 - x, y = 379;
  U n = 0, last = filled(PROGRESS) ? VIEWS : PROGRESS;      // most men have no progress record at all: no tab then
  button(B_LT, LEFT_X - 2, y, 32);
  button(B_RT, RIGHT_X - 30, y, 32);
  for (;; h -= 1) {
    used = n = 0;
    for (U i = 0; i < last; i++) used += text_width(tab[i], h), n++;
    if (h < 17 || used + 24 * n <= room) break;
  }
  float gap = (room - used) / n;
  for (U i = 0; i < last; i++) {
    float w = text_width(tab[i], h);
    if (i == C.view) row(x - 8, x + w + gap + 8, y - 21, y + 21, ROW_COMING, 1);
    text(x + gap / 2, y + .5f, tab[i], h, 0, i == C.view ? INK : filled(i) ? SOFT : OFF, LEFT);
    x += w + gap;
  }
  heads_line(72, RIGHT_X + 24, 405);
}
static void draw(U *menu) {
  W place[64];
  W *e = put(place, C.team ? (Text)V(C.team + 0x104) : u"FREE AGENT");
  if (C.count > 1) {                             // what is counted: his position if the list holds nothing else
    e = put(e, u"   ");
    e = put(put(e, C.alike ? (Text)V(0x4f26d0 + 4 * pos_of(C.man)) : u"PLAYER"), u" ");
    put_number(put(put_number(e, C.row + 1), u" OF "), C.count);
  }
  Page p = {u"PLAYER CARD", marked(C.team), 0, 0, V(0xe576a0) && !GAME_LOADED() ? PAGE_TICKER : 0, place, RIGHT_X + 24};
  Body body = page(menu, &p);
  prompt(B_B, u"BACK");
  if (!GAME_LOADED()) prompt(B_Y, u"HELMET");
  if (!GAME_LOADED()) prompt(B_RIGHT_STICK, u"TURN");
  prompt(B_TRIGGERS, filled(AWARDS) ? u"STATS / AWARDS" : u"VIEW");      // the way from his numbers to his awards, named on every tab
  if (C.count > 1) prompt(B_WHITE_BLACK, u"PLAYER");
  if (C.more) prompt(B_PAD, C.view == SEASON ? u"MORE GAMES" : u"MORE YEARS");
  U club = club_colour(C.team);          // the band's colour: the light strip of the scorebar turns pink on a field this large
  float low = body.list.y1;
  C.foot = low + 10;
  float t = C.since < .7f ? 1 - C.since / .7f : 0, late = t * t;
  glass(HERO_X0, 110, HERO_X1, low, club, club);
  fill(HERO_X0 + 2, 118, HERO_X1 - 2, low - 8, (club & 0xffffff) | 0xb0000000, (club & 0xffffff) | 0x18000000);
  U game = GAME_LOADED();                // the players on the field own the models: his headshot in a frame, under the club's mark
  float wide = HERO_X1 - HERO_X0 - 24, top = low - 40 - FACE;
  if (!game) put_mark(big_logo(C.team), HERO_X, (110 + low) / 2, wide * (1 - .12f * late), 0xffc4c4c4);     // one step behind him
  else {                                 // no larger than their 128 pixels stay sharp
    Area f = {HERO_X - FACE / 2, top, HERO_X + FACE / 2, top + FACE};
    logo(p.team, HERO_X, (110 + top) / 2 + 4, 300);
    glass(f.x0 - 6, f.y0 - 6, f.x1 + 6, f.y1 + 6, club, club);
    photo(&f, C.man, C.team);
  }
  C.more = 0;
  head();
  tabs();
  if (C.view == RATINGS) ratings();
  else if (C.view == CAREER) career();
  else if (C.view == AWARDS) awards();
  else if (C.view == CONTRACT) contract();
  else if (C.view == SEASON) season();
  else progress();
}

// ---- what a person can do -----------------------------------------------------------------------------------------
static void take(U man) {
  C.live = in_game(man, &C.man);
  V(0xc90248) = man;                             // the game's own "player of the card"
  C.team = team_of(C.man);
  CALL1(0x69e60, C.team);
  C.scroll = 0;
  C.since = 0;
  rank_him();
  history();
  if (!filled(C.view)) C.view = RATINGS;
}
static void sound(void) { CALL1(0x14d390, 0xe6bb80); }                    // "Ambient: Menu Move Cursor"
static void turn_page(int by) {
  do C.view = (C.view + VIEWS + by) % VIEWS; while (!filled(C.view));
  C.scroll = 0;
  sound();
}
static void next_man(int by) {
  if (C.count < 2) return;
  U r = C.row;
  do r = (r + C.count + by) % C.count; while (!C.rows[r] && r != C.row);
  if (r == C.row) return;
  C.row = r;
  V(0xc902a4 + 0x10) = r;                        // the list opens again at the man seen last
  take(C.rows[r]);
  sound();
}
static void input(U manager, float dt) {
  float best = 0;
  U hit = 0;
  for (U i = 0; i < 8; i++) if (CALL2(0x709b0, i, 0)) {
    hit |= CALL2(0x70a30, i, 0);
    float v = ((float (FAST *)(U, U, U))0x70af0)(i, 0, 10);
    if (v > .25f || v < -.25f) best = v;
  }
  (void)manager;
  player_pose.yaw += best * dt * 3.6f;
  // One press, one step: used up until he lets go. Only the rows of a long table go on while he holds.
  if (hit & 0xfc00) for (U i = 0; i < 8; i++) ((void (FAST *)(U, U, U))0x70a50)(i, 0, 0xfc00);
  if (hit & 0x8000) turn_page(1);
  else if (hit & 0x4000) turn_page(-1);
  else if (hit & 0x1000) next_man(1);
  else if (hit & 0x2000) next_man(-1);
  else if (hit & 0x800 && !GAME_LOADED()) {
    player_pose.bare ^= 1;
    sound();
  }
  else if (hit & 0x2000000 && C.scroll < C.more) { C.scroll++; sound(); }
  else if (hit & 0x1000000 && C.scroll) { C.scroll--; sound(); }
}

// Stands in for the seven calls that open the old page of a position (0x320BB9 and on). The player is in 0xC90248.
void FAST card_open(U menu, U old_page) {
  (void)old_page;
  U list = CALL1(0xf31b0, menu), man = V(0xc90248);
  C.count = C.row = 0;
  if (list && V(list + 0xa4) <= ROWS && V(list + 0xa4)) {
    U n = V(list + 0xa4), r = V(list + 0xbc), rows = V(list + 0x40);
    if (rows && r < n && V(rows + 4 * r) == man) {
      for (U i = 0; i < n; i++) C.rows[i] = V(rows + 4 * i);
      C.count = n;
      C.alike = 1;
      for (U i = 0; i < n; i++) if (C.rows[i] && pos_of(C.rows[i]) != pos_of(man)) C.alike = 0;
      C.row = r;
    }
  }
  C.view = RATINGS;
  C.open = 1;
  player_pose.yaw = 0;
  player_pose.bare = player_pose.moving = 0;
  take(man);
  CALL2(0x6e390, menu, card_page);
}
static void leave(U menu) { CALL1(0x320d30, menu); }
U FAST card_handler(U menu, U event) {
  U *m = (U *)menu;
  if (event == 7) { draw(m); return 1; }
  if (event == 8) {
    // Some stances need room (seen in the running game): the receiver's hands, the punter's and the tight end's height, the
    // wide feet of center, tackle and edge rusher. {position, size in percent, to the left, down}; the offset turns with him.
    // Nobody stands taller than 6-3: the league goes up to 6-9, and the frame does not grow.
    static const signed char room[][4] = {{2, 96, 0, 0}, {3, 86, 0, 52}, {9, 90, 0, 0}, {11, 100, 0, -18}, {12, 96, -16, 0},
      {14, 90, 21, 0}, {15, 96, 6, -36}, {16, 90, 72, 0}};
    float t = C.since < .7f ? 1 - C.since / .7f : 0, yaw = player_pose.yaw, size = 1, side = 0, down = 0, turned;
    for (U i = 0; i < sizeof room / 4; i++) if (room[i][0] == (int)pos_of(C.man)) { size = room[i][1] * .01f; side = room[i][2]; down = room[i][3]; }
    if (BYTE(C.man, 0x2b) > 75) size *= 75.f / BYTE(C.man, 0x2b);
    player_pose.yaw -= .9f * t * t;              // he turns to the front when he comes in
    __asm__("fcos" : "=t"(turned) : "0"(player_pose.yaw));
    Place spot = {{HERO_X0, 0, page_w, C.foot}, C.foot - 26 + down, (C.foot - 26 - HERO_TOP) * size, HERO_X - side * turned,
      pos_of(C.man) == 2 ? .52f : 0};             // the punter 30 degrees to the right: from the front his ball shows its tip, round like a basketball
    player_draw(&spot);
    player_pose.yaw = yaw;
    page_end();
    return 1;
  }
  if (event == 10) { V(V(menu + 0x10c) + 0xa84) = 1; leave(menu); return 1; }
  if (event == 18) { leave(menu); return 1; }
  if (event == 2) { player_stop(); C.open = 0; return 1; }
  float dt = *(float *)(menu + 0x104);
  if (event == 6 && C.open) input(menu, dt);     // before the game's own step: that one uses X up for its line of help (0xF3CB5)
  CALL2(0xf3da0, menu, event);
  if (event == 6 && C.open) {
    player_show(C.man, C.team);
    player_frame(dt);
    if (player_pose.state == 2) C.since += dt; else C.since = 0;
  }
  return 1;
}
