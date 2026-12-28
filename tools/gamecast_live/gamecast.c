// GameCast Live, the page MyNFL shows while a game is being simulated. The simulation, its tabs, its list, its cursor and
// its buttons stay the game's; this only draws, from the game's own values. 16:9 builds; a 4:3 build keeps the old page.
//
// How the page is reached: its descriptor (0x51C460) has the handler 0xF40F0 for every event and, for event 8, the
// function 0xEC550 (old scorebar, field and bars). gamecast_event stands in for both, see mod_editor/core/nfl2k5_gamecast_live.py.
#include "../menu_look/menu.h"
#include "../menu_look/week.h"
#pragma GCC diagnostic ignored "-Wunused-variable"
#include "../menu_look/bar_colors.h"
typedef U (*Get)(void);
typedef float (*GetF)(void);
typedef U (FAST *One)(U);
typedef float (FAST *OneF)(U);
typedef U (FAST *Two)(U, U);
typedef U (FAST *Words)(W *, U);
#define F(a) (*(volatile float *)(a))

// The simulation. 0x61C60 = the visitors, they move to the right; 0x61C50 = the home club.
#define AWAY    ((Get)0x61c60)()
#define HOME    ((Get)0x61c50)()
#define FIRST_CLUB V(0xa96b68)                         // the club whose points are 0x105470; 0x105490 = the other's
#define POINTS(k) ((Get)((k) ? 0x105490 : 0x105470))()
#define OFFENSE ((Get)0x105450)()
#define DEFENSE ((Get)0x105460)()
#define SECONDS ((int (*)(void))0x1054b0)()
#define QUARTER ((int (*)(void))0x1054e0)()
#define DOWN    ((int (*)(void))0x1054f0)()
#define TO_GO   ((GetF)0x105500)()
#define BALL    ((GetF)0x105510)()                     // yards to the goal line
#define KICKOFF (((Get)0x105520)() || ((Get)0x105540)())
#define TRY     ((Get)0x105530)()
#define OVER_NOW ((Get)0xec210)()
// A game on the field instead of a simulation: the game's own question in its statistics pages (0x279190).
#define PLAYED  (((Get)0x64bf0)() == 1)
// The page.
#define LIVE_TAB V(0xb9c270)                           // 0 current, 1 to 4 quarters, 5 overtime, 6 scoring
#define TAB     kept.view
#define TABLE   V(0xb9c238)
#define ROW_NOW kept.line
#define ROWS(t) ((int (FAST *)(U))0x27a870)(t)
#define CLOCK_CELL(t, r) ((Text (FAST *)(U, U))0x27a910)(t, r)
#define WORDS_CELL(t, r) ((Text (FAST *)(U, U))0x27aa00)(t, r)
#define SIGN_ON V(0xb9c268)                            // TOUCHDOWN and so on: on, which, whose
#define SIGN    ((Text)V(0xa905cc + 4 * V(0xb9c260)))
#define SIGN_OF V(0xb9c264)
#define LAST    ((int)V(0xb9c278))                     // the play the card tells about, -1 = none
// The log: plays of 20 bytes, drives of 4.
#define PLAY(i)  (0xe53874 + (i) % 0x300 * 20)
#define DRIVE_NOW ((int)V(0xe53800))
#define FIRST_PLAY(d) ((int (FAST *)(U))0xbbdb0)(d)
#define END_PLAY(d)   ((int (FAST *)(U))0xbbdd0)(d)
#define DRIVE_HOME(d) (!((One)0xbbe30)(d))
#define RESULT(d)     ((One)0xbbea0)(d)                // 0 = no points, 6 = the DEFENSE scored: its way back is a bar of its own
#define FROM(d)       ((OneF)0xbbe50)(d)
#define GAIN(d)       ((OneF)0xbc810)(d)
#define RETURNED(d)   ((int (FAST *)(U))0xbbfb0)(d)
#define SPANS(d)      ((One)0xbd710)(d)
#define ENDED(d)      ((One)0xbbe80)(d)                // how it ended, see ending()
#define LASTED(d)     ((OneF)0xbca10)(d)               // seconds
#define PLAYS_OF(d)   ((int (FAST *)(U))0xbd770)(d)
#define QUARTER_LONG ((int)V(0xe6000c) * 60)
#define NICK(t) ((Text)V((t) + 0x104))
#define ABBR(t) ((Text)V((t) + 0x13c))
#define LEAGUE V(0xe576a0)                             // 0 = no season is open: a single game, nobody has a record
#define SEASON_GAME (LEAGUE && (!PLAYED || V(0xe5ff80) - 6 < 2))   // the scorebar's rule for records
#define SEASON (*(volatile unsigned char *)0x5151c4)

enum { SHOWN = 5, BARS = 9 };                          // rows of the list, bars on the field
typedef struct { U tab; int first; unsigned char won[2][3]; U view, line, log; int play; } Kept;   // play: the chosen one of Play By Play, -1 = a whole drive or none
Kept gamecast_state;
#define kept gamecast_state

// A game that is played works on copies of the two clubs (0x61730), so an address says nothing: the name's place does.
static U club_is(U a, U b) { return a == b || (a && b && V(a + 0x104) == V(b + 0x104)); }

// WHERE THE BALL REALLY WAS. The log of a simulated game holds the yards a man is CREDITED with. In the original they are the yards
// the ball moved. Our step "Simulated season realism" credits fewer for a completed pass (0x10921A, 0x1094E4: times 0.91, cut)
// and one fewer for a sack (0x1085BD), after the ball has moved. The game's list adds the credits up, so over a drive it fell
// behind the board: nine yards before a touchdown (a game of 170 plays, 12/25). gamecast_note stands at the end of the function
// that begins a play's record (0x1022E1) and keeps, here and not in the log, where the ball lay and where the first down was.
// Everything these pages say about a simulated play is counted from the two, both cut down as the game cuts the start of a
// drive. The line does not move within four downs, so spot, yards and distance add up. Statistics and score are not touched.
// A play the simulation did not log (a game on the field) keeps the log's word.
typedef struct { U key[0x300]; unsigned char spot[0x300], line[0x300]; } Truth;
Truth gamecast_truth;
#define KEY(at) (V(at) & 0x7fffff0)                    // down, drive and time
#define LOGGED  ((int)V(0xe53804))
static int cut_yards(float v) { return v < 0 ? 0 : (int)(v + 1 / 64.f); }          // 35 that has become 34.99999 stays 35
static __attribute__((used)) void FAST gamecast_keep(U at) {
  U i = (at - 0xe53874) / 20;
  if (i >= 0x300) return;                              // another log than the game's own
  int spot = cut_yards(F(0xa97200)), line = cut_yards(F(0xa97200) - F(0xa971fc));
  gamecast_truth.key[i] = KEY(at);
  gamecast_truth.spot[i] = spot < 1 ? 1 : spot > 99 ? 99 : spot;
  gamecast_truth.line[i] = line > 99 ? 99 : line;
}
__asm__(".globl gamecast_note\ngamecast_note: xorl %eax,%ecx\n movl %ecx,(%esi)\n pushal\n movl %esi,%ecx\n call gamecast_keep\n popal\n popl %ecx\n ret\n");
static U down_of(int i) { return V(PLAY(i)) >> 4 & 7; }
static U true_play(int i) {                            // a play from scrimmage whose real spot is known
  return i >= 0 && i < LOGGED && LOGGED - i <= 0x300 && down_of(i) - 1 < 4 && gamecast_truth.key[i % 0x300] == KEY(PLAY(i));
}
#define TRUE_SPOT(i) ((int)gamecast_truth.spot[(i) % 0x300])
#define TRUE_LINE(i) ((int)gamecast_truth.line[(i) % 0x300])
static int spot_of(int i) { return true_play(i) ? TRUE_SPOT(i) : ((int (FAST *)(U))0xbcd50)(i); }
// The yards the ball moved, from the play's spot to the next one's or to the goal line. Further off than the credit can be
// (a completed pass of 99 yards: 9 and the cut) = something else happened, the log's word.
static int yards_of(int i) {
  U at = PLAY(i), kind = V(at) & 15, d = V(at) >> 7 & 127;
  int logged = kind == 5 ? *(signed char *)(at + 16) : *(signed char *)(at + 4), next;
  if (!true_play(i)) return logged;
  if (V(at) & 1 << 28 && kind < 3 && logged >= 0) next = 0;                         // a touchdown
  else if (true_play(i + 1) && (V(PLAY(i + 1)) >> 7 & 127) == d) next = TRUE_SPOT(i + 1);
  else if (i + 1 == LOGGED && (int)d == (DRIVE_NOW & 127) && !PLAYED && !OVER_NOW && !KICKOFF && !TRY && (U)DOWN < 4 && club_is(OFFENSE, DRIVE_HOME(d) ? HOME : AWAY)) {
    next = cut_yards(BALL); if (next < 1) next = 1;
  } else return logged;
  next = TRUE_SPOT(i) - next;
  int more = next - logged;
  return more < -1 || more > (kind == 2 ? 2 + logged / 5 : 1) ? logged : next;
}
// The yards of a drive: from its first spot to where its last play left the ball.
static int drive_yards(int d) {
  int from = FROM(d), i = END_PLAY(d) - 1, first = FIRST_PLAY(d);
  while (i >= first && !true_play(i)) i--;
  if (i < first) return (int)GAIN(d);
  if (ENDED(d) == 1 && RESULT(d) == 1) return from;
  U kind = V(PLAY(i)) & 15;
  return from - TRUE_SPOT(i) + (kind == 1 || kind == 2 || kind == 6 || kind == 10 ? yards_of(i) : 0);
}

typedef U (FAST *Man)(unsigned char);
#define MAN(at, k) ((Man)0xbba60)(*(unsigned char *)((at) + (k)))
static float hold(float v) { return v < 0 ? 0 : v > 100 ? 100 : v; }
static U same(Text s, const char *p) { while (*p) if (*s++ != (unsigned char)*p++) return 0; return 1; }
static U darker(U c, U n) { return 0xff000000 | ((c & 0xff00ff) * n >> 8 & 0xff00ff) | ((c & 0xff00) * n >> 8 & 0xff00); }
static W *nth(W *at, int n) { return put(put_number(at, n), n == 1 ? u"ST" : n == 2 ? u"ND" : n == 3 ? u"RD" : u"TH"); }

// Here bars of both clubs lie over each other, so two reds that still work at the ends of a box are too close. On the whole
// page the visitors then take their second colour, or the home club its own, or the visitors silver.
static U apart(U a, U b) {
  int sum = 0;
  for (int i = 0; i < 24; i += 8) { int d = (int)(a >> i & 255) - (int)(b >> i & 255); sum += d < 0 ? -d : d; }
  return sum >= 80;
}
static U second(U team) { U k = art_code(team); return k < sizeof bar_colors / sizeof *bar_colors ? bar_colors[k].wing2 : 0; }
static void colours(const U *team, Sides *c) {
  sides(team[0], team[1], c);
  if (apart(c->wing[0], c->wing[1])) return;
  U first[] = {wing_colour(team[0]), wing_colour(team[1])};
  for (U i = 0; i < 2; i++) {
    U two = second(team[i]);
    if (two && apart(two, first[!i])) { c->wing[i] = two; c->wing[!i] = first[!i]; return; }
  }
  c->wing[0] = 0xffc3cad2; c->wing[1] = first[1];
}

// Wins, losses and ties before this game, from the season's own table: the weeks before this one. Counted for every picture (a few
// thousand steps): a loaded league can have the same two clubs in the same week with another record.
static void records(const U *team) {
  for (U i = 0; i < 2; i++) for (U k = 0; k < 3; k++) kept.won[i][k] = 0;
  if (!SEASON_GAME) return;
  for (U w = 0, now = league_week(); w < SEASON && w < now; w++) for (U g = 0; g < 17; g++) {
    const unsigned char *d = (const unsigned char *)(0xe57c40 + (w * 17 + g) * 8);
    if (d[0] != 3 || d[1] >= 32 || d[2] >= 32) continue;
    for (U side = 0; side < 2; side++) for (U c = 0; c < 2; c++) if (club_is(V(0xe5786c + 4 * d[1 + side]), team[c])) {
      int s[] = {(int)((Two)0xc5110)(w, g), (int)((Two)0xc5150)(w, g)};
      kept.won[c][s[side] > s[!side] ? 0 : s[side] < s[!side] ? 1 : 2]++;
    }
  }
}

// Where the game stands. The simulation has its own clock, down and points; a game on the field has others (the scorebar's).
typedef struct { int quarter, seconds, down, go, inches, ball, points[2]; U offense, kick, extra, over; } Moment;   // offense: 0, 1, 2 = nobody
Moment gamecast_moment;                                // the last one shown by the pages of the statistics
static void simulated(const U *team, Moment *m, U over) {
  m->quarter = QUARTER; m->seconds = SECONDS; m->down = DOWN;
  int first = cut_yards(BALL - TO_GO);                 // cut as the list's plays are, see gamecast_truth
  m->ball = cut_yards(BALL); if (m->ball < 1) m->ball = 1;
  m->go = m->ball - first; m->inches = first <= 0;
  m->kick = KICKOFF; m->extra = TRY; m->over = over;
  m->offense = club_is(OFFENSE, team[0]) ? 0 : club_is(OFFENSE, team[1]) ? 1 : 2;
  for (U i = 0; i < 2; i++) m->points[i] = (int)POINTS(club_is(FIRST_CLUB, team[i]) ? 0 : 1);
}
static void played(const U *team, Moment *m) {
  U clock = V(0xe6028c), side = V(0xe60280), spot = V(0xe602ec), kind = V(0xe602b4);
  m->over = !clock; m->quarter = (int)V(0xe602c4) - 1; m->seconds = clock ? (int)F(clock + 16) : 0;
  if (m->quarter < 0) m->quarter = 0;
  m->offense = side == 0xe5fc60 ? 0 : side == 0xe5fc20 ? 1 : 2;
  m->kick = kind < 3; m->extra = kind == 3; m->down = -1; m->ball = m->go = 0; m->inches = 0;
  if (spot && m->offense < 2 && V(side + 8) && V(V(side + 8) + 12)) {
    float way = F(V(V(side + 8) + 12) + 4) > 0 ? 1 / 91.44f : -1 / 91.44f, at = F(spot + 0x18) * way, first = F(spot + 0x28) * way;
    m->down = (int)V(spot + 4) - 1;
    m->ball = (int)(50 - at + .9f); m->go = (int)(first - at + .9f); m->inches = first >= 49.9f;
  }
  for (U i = 0; i < 2; i++) m->points[i] = (int)((float (FAST *)(U, U, U))0xcb2d0)(team[i], 0x5b, 0);
}

// 1. Score, clock, down and ball.
static void score(const U *team, const Sides *c, const Moment *at) {
  float l = 72, r = page_w - 72, mid = page_w / 2;
  W b[48], *e;
  U over = at->over, kick = at->kick, extra = at->extra;
  glass(l, 110, r, 250, c->wing[0], c->wing[1]);
  if (!over) {
    e = at->quarter > 3 ? put(b, u"OT") : nth(b, at->quarter + 1);
    int s = at->seconds; if (s < 0) s = 0;
    *e++ = ' '; e = put_number(e, s / 60); *e++ = ':'; *e++ = '0' + s % 60 / 10; *e++ = '0' + s % 10; *e = 0;
    holder(mid, 111, 200, 46, 0, b, 24);
  }
  int down = at->down, ball = at->ball, go = at->go;
  U known = !over && !kick && !extra && down >= 0 && down < 4;
  if (over) put(b, u"FINAL");
  else if (kick) put(b, u"KICKOFF");
  else if (extra) put(b, u"EXTRA POINT");
  else if (known) {
    e = put(nth(b, down + 1), u" & ");
    if (at->inches) put(e, u"GOAL"); else if (go < 1) put(e, u"INCHES"); else put_number(e, go);
  } else *b = 0;
  if (*b) capsule(mid, 190, 210, 46, b, 26);
  if (known) {                                         // as the game says it: midfield, else the side the ball is on
    if (ball < 0) ball = 0;
    if (ball > 100) ball = 100;
    if (ball == 50) put(b, u"BALL AT MIDFIELD");
    else if (at->offense < 2) { e = put(put(b, u"BALL ON "), ABBR(team[ball < 50 ? !at->offense : at->offense])); *e++ = ' '; put_number(e, ball < 50 ? ball : 100 - ball); }
    else *b = 0;
    text(mid, 231, b, 19, 240, NORMAL, MIDDLE);
  }
  for (U i = 0; i < 2; i++) {
    float way = i ? -1 : 1, edge = i ? r : l, x = edge + way * 88;
    U side = i ? RIGHT : LEFT;
    logo(team[i], x, 180, 124);
    x = edge + way * 172;
    float w = text_width(NICK(team[i]), 42);            // a long name gets smaller, not narrower
    text(x, 164, NICK(team[i]), w > 296 ? 42 * 296 / w : 42, 300, NOW, side);
    e = put_number(b, kept.won[i][0]); *e++ = '-'; e = put_number(e, kept.won[i][1]);
    if (kept.won[i][2]) { *e++ = '-'; put_number(e, kept.won[i][2]); }
    w = SEASON_GAME ? text(x, 212, b, 24, 200, NORMAL, side) : -26;
    number(mid - way * 136, 180, at->points[i], 84, NOW, i ? LEFT : RIGHT);
    if (!over && at->offense == i) {                 // who has the ball, beside the record
      x += way * (w + 26);
      arrow(x, 212, way, 0, 0xffecce4a);
      text(x + way * 18, 212, u"BALL", 18, 0, 0xffecce4a, side);
    }
  }
}

// 2. The field with the plays of this drive, the drives of a quarter or the drive of a score.
typedef struct { float x0, x1, top, y, step; } Field;
static float yard(const Field *f, float v) { return f->x0 + (f->x1 - f->x0) * hold(v) / 100; }
enum { RUN, PASS, PENALTY };
static void bar(Field *f, U home, float from, float to, U kind, U colour, U lit) {
  if (home) { from = 100 - from; to = 100 - to; }     // the visitors move to the right
  float a = yard(f, 100 - from), b = yard(f, 100 - to), l = a < b ? a : b, r = a < b ? b : a, t = f->y + 3, u = f->y + f->step - 3;
  if (kind == PENALTY) colour = 0xffd8a800;
  if (r - l > 1) {
    fill(l, t, r, u, colour, darker(colour, 176));
    if (kind == PASS) for (float x = l + 5; x + 20 < r; x += 20) slant(x, x + 8, t, u, 0x90ffffff);
    if (lit) { fill(l, t, r, t + 3, ~0u, ~0u); fill(l, u - 3, r, u, ~0u, ~0u); }
  }
  float way = b > a + 1 ? 1 : b < a - 1 ? -1 : home ? -1 : 1;      // lost yards point back
  arrow(b + way * 6, (t + u) / 2, way, 0, 0xffecedef);
  f->y += f->step;
}
static U drive(Field *f, int d, const Sides *c, U lit) {      // 1 = it runs over the end of a quarter
  U home = DRIVE_HOME(d);
  float from = FROM(d), y = f->y;
  bar(f, home, from, from - drive_yards(d), RUN, c->wing[home], lit);
  U spans = SPANS(d) != 0;
  if (spans) {
    float v = home ? from : 100 - from, x = yard(f, v);
    tick(x + (home ? 8 : -12), y + 4, y + f->step - 4);
  }
  if (RESULT(d) == 6) bar(f, !home, RETURNED(d), 0, RUN, c->wing[!home], lit);
  return spans;
}
static float sign(float x, float y, U kind, U colour, Text words) {
  if (kind == PENALTY) colour = 0xffd8a800;
  fill(x, y - 9, x + 44, y + 9, colour, darker(colour, 176));
  if (kind == PASS) for (int i = 0; i < 2; i++) slant(x + 4 + 20 * i, x + 12 + 20 * i, y - 9, y + 9, 0x90ffffff);
  return x + 54 + text(x + 54, y, words, 18, 0, NORMAL, LEFT) + 30;
}
static float line(float x, float y, U colour, Text words) {
  fill(x, y - 11, x + 4, y + 11, colour, colour);
  return x + 14 + text(x + 14, y, words, 18, 0, NORMAL, LEFT) + 30;
}
#define BALL_LINE 0xff78beff
#define FIRST_LINE 0xffffd628
static void field(const U *team, const Sides *c, float x0, float y0, float x1, float y1) {
  U tab = TAB, row = ROW_NOW, offense = club_is(OFFENSE, team[1]);
  float t = y0 + 14, b = y1 - 74, a = x0 + 14, z = x1 - 14, zone = 74;
  Field f = {a + zone, z - zone, t, t + 6, 0};
  U spans = 0;
  f.step = (b - t - 12) / BARS;
  glass(x0, y0, x1, y1, 0, 0);
  fill(f.x0, t, f.x1, b, 0xff2c4a30, 0xff1c3221);
  for (int i = 0; i < 10; i += 2) fill(yard(&f, i * 10), t, yard(&f, i * 10 + 10), b, 0x0affffff, 0x0affffff);
  U live = tab == 0 && !OVER_NOW && !KICKOFF && !TRY && DOWN >= 0 && DOWN < 4;
  float ball = cut_yards(BALL), first = 100 - cut_yards(BALL - TO_GO);                 // the lines stand where the words say
  ball = 100 - (ball < 1 ? 1 : ball);
  if (offense) { ball = 100 - ball; first = 100 - first; }
  if (live) { float l = yard(&f, ball), r = yard(&f, first); if (l > r) { float k = l; l = r; r = k; } fill(l, t, r, b, 0x28ffd628, 0x28ffd628); }
  for (int i = 0; i <= 10; i++) { float x = yard(&f, i * 10); U g = i % 5 ? 0x60ffffff : 0xb0ffffff; fill(x - 1, t, x + 1, b, g, g); }
  for (U i = 0; i < 2; i++) {
    U w = c->wing[i] == wing_colour(team[i]) ? wall_colour(team[i]) : c->wing[i];
    float l = i ? f.x1 : a, r = i ? z : f.x0;
    fill(l, t, r, b, darker(w, 226), darker(w, 130));
    logo(team[i], (l + r) / 2, (t + b) / 2, 64);
  }
  logo_faded(team[1], (f.x0 + f.x1) / 2, (t + b) / 2, 150);
  for (int i = 0; i <= 10; i++) {
    int n = i < 5 ? i * 10 : 100 - i * 10;
    if (n) number(yard(&f, i * 10), b + 18, n, 19, NORMAL, MIDDLE); else text(yard(&f, i * 10), b + 18, u"G", 19, 0, NORMAL, MIDDLE);
  }
  U was = in_front(1);                                // bars and lines stand over the logo in the middle
  int one = kept.log ? kept.play : -1;                // Play By Play: the drive of the chosen play, up to it and what fits after it
  if (one >= 0 || (tab == 0 && DRIVE_NOW >= 0)) {
    int d = one >= 0 ? (int)(V(PLAY(one)) >> 7 & 127) : DRIVE_NOW, end = END_PLAY(d), i = end - BARS;
    if (one >= 0 && i > one) i = one;
    if (i < FIRST_PLAY(d)) i = FIRST_PLAY(d);
    if (end > i + BARS) end = i + BARS;
    for (; i < end; i++) {
      U at = PLAY(i), kind = V(at) & 15, home = DRIVE_HOME(d);
      int from = spot_of(i), gain = yards_of(i);
      int back = (int)V(at + 12) << 2 >> 24;
      if (kind == 8) bar(&f, home, from + back, from, RUN, c->wing[home], i == one);
      else bar(&f, home, from, from - gain, kind == 2 || kind == 4 ? PASS : kind == 10 ? PENALTY : RUN, c->wing[home], i == one);
    }
  } else if (tab >= 1 && tab <= 5) {
    int chosen = ((int (FAST *)(U, U))0x27abf0)(tab, row);
    if (chosen >= 0) {
      int from = ((int (FAST *)(U))0xbbd50)(tab), last = ((int (FAST *)(U))0xbbd80)(tab), n = 0, d = chosen;
      for (; d >= from; d--) { n += 1 + (RESULT(d) == 6); if (n > BARS) break; }     // the chosen drive stays in sight
      n = 0;
      for (d++; d <= last && n < BARS; d++) {
        n += 1 + (RESULT(d) == 6);
        if (n > BARS) break;
        spans |= drive(&f, d, c, d == chosen);
      }
    }
  } else if (tab == 6) {
    int d = 0, k = row / 4;
    for (; d <= DRIVE_NOW; d++) if (RESULT(d) && !k--) { f.y = (t + b - f.step) / 2; spans = drive(&f, d, c, 0); break; }
  }
  if (live) {
    float l = yard(&f, ball), r = yard(&f, first);
    fill(l - 2, t, l + 2, b, BALL_LINE, BALL_LINE);
    fill(r - 2, t, r + 2, b, FIRST_LINE, FIRST_LINE);
  }
  if (SIGN_ON && !kept.log) {
    U whose = SIGN_OF, side = club_is(whose, team[1]);
    float m = (f.x0 + f.x1) / 2, h = (t + b) / 2;
    in_front(2);
    glass(m - 270, h - 68, m + 270, h + 68, whose ? c->wing[side] : 0, whose ? c->wing[side] : 0);
    text(m, whose ? h - 16 : h, SIGN, 48, 480, NOW, MIDDLE);
    if (whose) text(m, h + 38, NICK(whose), 26, 400, NORMAL, MIDDLE);
  }
  in_front(was);
  float x = x0 + 20, y = y1 - 27;
  if (tab == 0 || one >= 0) {
    U own = c->wing[one >= 0 ? DRIVE_HOME((int)(V(PLAY(one)) >> 7 & 127)) : offense];
    x = sign(x, y, RUN, own, u"RUN"); x = sign(x, y, PASS, own, u"PASS"); x = sign(x, y, PENALTY, 0, u"PENALTY");
    if (live) { x = line(x, y, BALL_LINE, u"BALL"); line(x, y, FIRST_LINE, u"FIRST DOWN"); }
  } else {
    x = sign(x, y, RUN, c->wing[0], NICK(team[0])); x = sign(x, y, RUN, c->wing[1], NICK(team[1]));
    if (spans) line(x, y, ESPN_RED, u"DRIVE SPANS QUARTERS");
  }
}

static int in_front_of(U tab, U row, U *head) {        // the play of a row as 0x27ACA0 finds it; a club's row: the first play under it
  int from, end;
  *head = 0;
  ((void (FAST *)(U, int *, int *))0x240b20)(tab, &from, &end);
  U before = ~0u, k = 0;
  for (int i = from; i < end; i++) {
    U d = V(PLAY(i)) >> 7 & 127;
    if (d != before) { if (k == row) { *head = 1; return i; } before = d; k++; }
    if (k++ == row) return i;
  }
  return -1;
}
// Words of a play without the start "1-10 at MIA 32. "; what stood there goes to down and spot.
static Text cut(Text s, W *down, W *spot) {
  *down = *spot = 0;
  if (s[0] < '1' || s[0] > '4' || s[1] != '-') return s;
  Text p = s + 2;
  W *e = put(nth(down, s[0] - '0'), u" & ");
  if (*p == 'G') { put(e, u"GOAL"); p++; }
  else if (same(p, "in.")) { put(e, u"INCHES"); p += 3; }
  else { while (*p && *p != ' ' && e < down + 20) *e++ = *p++; *e = 0; }
  if (!same(p, " at ")) { *down = 0; return s; }
  p += 4;
  e = spot;
  while (*p && *p != '.' && e < spot + 20) *e++ = *p++;
  *e = 0;
  if (*p != '.') { *down = *spot = 0; return s; }
  p++;
  while (*p == ' ') p++;
  return p;
}
// The same without the man's own name in front, "Malik Willis (MIA) ran ...": it stands right above.
static Text without(Text s, U man) {
  Text p = s;
  if (!man) return s;
  for (U k = 0; k < 2; k++) {
    Text name = (Text)V(man + 0x10 + 4 * k);
    while (*name && *name == *p) { name++; p++; }
    if (*name || *p != ' ') return s;
    p++;
  }
  if (*p != '(') return s;
  while (*p && *p != ')') p++;
  return *p && p[1] == ' ' && p[2] ? p + 2 : s;
}
static float wide(Text s, float h) {                    // text_width() looks at 63 letters at most
  float sum = 0;
  while (*s) {
    W part[56];
    U n = 0;
    while (n < 55 && *s) part[n++] = *s++;
    part[n] = 0;
    sum += text_width(part, h);
  }
  return sum;
}
// One sentence on at most `most` lines; the last line gets narrower when that is not enough. Returns the lines used.
static U lines(float x, float y, Text s, float h, float room, U most, float step, U colour, U centred) {
  W b[300], *at[4];                                    // most is 4 at the most
  U n = 0, i = 0;
  while (*s && i < 298) {
    while (*s == ' ') s++;
    W *from = at[n] = b + i;
    U good = i;
    Text rest = s;
    while (*s && i < 298) {
      while (*s && *s != ' ' && i < 298) b[i++] = *s++;
      b[i] = 0;
      if (good != (U)(from - b) && n + 1 < most && wide(from, h) > room) break;
      good = i; rest = s;
      if (*s == ' ') { while (*s == ' ') s++; if (*s) b[i++] = ' '; }
    }
    s = rest; i = good; b[i++] = 0;
    if (++n == most) break;
  }
  for (U k = 0; k < n; k++) text(x, y + (centred ? (k - (n - 1) / 2.f) : k) * step, at[k], h, room, colour, LEFT);
  return n;
}

// 3. The man of a play: who made it. The game's own choice (0x150400) is the runner, the receiver of a completed pass, the passer of
// an incomplete one and the man who intercepted. Different here: a sack is the tackler's (the game shows the passer), a punt the
// punter's, a kickoff the kicker's unless it was returned, and a penalty the flagged club's (the game reads two numbers as men).
static U man_of(U at) {
  U kind = V(at) & 15, m;
  if (kind == 10 || kind == 11) return 0;
  if (kind == 6 && (m = MAN(at, 5))) return m;
  if (kind == 7) return MAN(at, 12);
  if (kind == 8) return !(V(at) & 1 << 27) && (m = MAN(at, 13)) ? m : MAN(at, 12);
  return ((One)0x150400)(at);
}
static U club_of(int i, U man) {
  U at = PLAY(i), kind = V(at) & 15, side = *(unsigned char *)(at + 14) & 3;
  if (man) return *(char *)(man + 0x34) == 1 ? HOME : AWAY;
  if (kind == 10 || kind == 11) return side > 1 ? 0 : side ? AWAY : HOME;      // 2 = both clubs were flagged
  return ((One)0x150680)(i);
}
// The number k of his line in this game: the word or the figure. 0 = he has no more.
typedef struct { Text word; U id; } Figure;
static U figure(int i, U man, U k, U word, W *b) {
  static const Figure sack[] = {{u"TKL", 0x32}, {u"SACKS", 0xb8}, {u"INT", 0x17}}, punt[] = {{u"PUNTS", 0x2b}, {u"LNG", 0x20}},
                      kick[] = {{u"FG", 0xc8}, {u"ATT", 0xc7}, {u"LNG", 0x1c}, {u"PA", 0x58}};
  U at = PLAY(i), kind = V(at) & 15;
  const Figure *f = kind == 6 ? sack : kind == 7 ? punt : kind == 8 && man == MAN(at, 12) ? kick : 0;
  *b = 0;
  if (!f) { ((void (FAST *)(W *, U, U, U))0x150490)(b, i, word, k); return *b; }
  if (k >= (kind == 6 ? 3 : kind == 7 ? 2 : 4)) return 0;
  int twice = (int)(((float (FAST *)(U, U, U))0xcb240)(man, f[k].id, 0) * 2 + .5f);     // sacks come in halves
  if (word) {
    W *e = put(b, f[k].word);
    if (twice == 2 && e[-1] == 'S') e[-1] = 0;                                          // 1 SACK, 1 PUNT
    return 1;
  }
  W *e = put_number(b, twice / 2);
  if (twice & 1) put(e, u".5");
  return 1;
}
// The log calls a kick through the end zone out of bounds. After a kick that really went out the drive starts at the 40.
static Text mended(Text s, int i, W *b) {
  U at = PLAY(i), what = V(at) & 15;
  int yards = yards_of(i);
  if (true_play(i) && (what == 1 || what == 2 || what == 6 || what == 10) && yards != *(signed char *)(at + 4)) {
    // "for 3 yards", "for loss of 1 yard", "for a loss of 7 yards", "10 yard penalty": the number alone is another one
    U k = 0, from = 0, n = yards < 0 ? -yards : yards;
    if (what != 10) {
      while (s[k] && k < 150 && !(same(s + k, " for ") && (same(s + k + 5, "loss of ") || same(s + k + 5, "a loss of ") || (s[k + 5] >= '0' && s[k + 5] <= '9') || s[k + 5] == '-'))) { b[k] = s[k]; k++; }
      if (!s[k] || k >= 150) return s;
      from = k + 5;
      if (same(s + from, "a ")) from += 2;
      if (same(s + from, "loss of ")) from += 8;
    }
    if (s[from] == '-') from++;
    if (s[from] < '0' || s[from] > '9') return s;
    while (s[from] >= '0' && s[from] <= '9') from++;
    W *e = b + k;
    if (what != 10) e = put(e, yards >= 0 ? u" for " : what == 6 ? u" for a loss of " : u" for loss of ");
    e = put_number(e, n);
    if (what != 10 && same(s + from, " yard")) {
      from += 5;
      if (s[from] == 's') from++;
      e = put(e, n == 1 ? u" yard" : u" yards");
    }
    for (U j = 0; s[from] && j < 150; j++) *e++ = s[from++];
    *e = 0;
    return b;
  }
  if ((V(at) & 15) != 8 || *(unsigned char *)(at + 13)) return s;
  int from = FROM(V(at) >> 7 & 127);
  if (from != 65 && from != 70 && from != 80) return s;
  for (U k = 0; s[k] && k < 80; k++) {
    if (same(s + k, " kickoff out of bounds")) { put(b + k, u" kickoff, touchback"); return b; }
    b[k] = s[k];
  }
  return s;
}
static void club_face(float x, float y, float side, U club) {
  U c = wall_colour(club);
  fill(x, y, x + side, y + side, darker(c, 226), darker(c, 110));
  logo(club, x + side / 2, y + side / 2, side - 24);
  fill(x + side, y, x + side + 5, y + side, ESPN_RED, ESPN_RED);
}
static void one_play(int i, Text title, float x0, float y0, float x1, float y1) {
  float side = 168;
  W b[0x200];
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 22, x1 - 22, y0 + 30, title);
  if (i < 0) { Area a = {x0, y0, x1, y1}; empty(&a, u"NO PLAYS YET"); return; }
  U man = man_of(PLAY(i)), whose = club_of(i, man);
  float y = y0 + 54;
  if (man) {
    Area face = {x0 + 20, y, x0 + 20 + side, y + side};
    photo(&face, man, whose);
    fill(face.x1, face.y0, face.x1 + 5, face.y1, ESPN_RED, ESPN_RED);
    float x = face.x1 + 28, room = x1 - 24 - x;
    text(x, y + 14, (Text)V(man + 0x10), 26, room, NORMAL, LEFT);
    text(x, y + 52, (Text)V(man + 0x14), 40, room, NOW, LEFT);
    // His numbers in this game, as the game picks them for this kind of play.
    for (U k = 0; k < 4; k++) {
      if (!figure(i, man, k, 0, b)) break;
      float cx = x + (k & 1) * room / 2, cy = y + 104 + (k >> 1) * 42, w = text(cx, cy, b, 27, 80, NOW, LEFT);
      figure(i, man, k, 1, b);
      text(cx + w + 7, cy + 2, b, 19, room / 2 - w - 18, NORMAL, LEFT);
    }
  } else if (whose && (V(PLAY(i)) & 15) - 10 < 2) {     // a flag: the club it was thrown against
    float x = x0 + 20 + side + 33, room = x1 - 24 - x;
    int yards = *(signed char *)(PLAY(i) + 12);
    club_face(x0 + 20, y, side, whose);
    text(x, y + 14, NICK(whose), 26, room, NORMAL, LEFT);
    text(x, y + 52, u"PENALTY", 40, room, NOW, LEFT);
    put_number(b, yards < 0 ? -yards : yards);
    float w = text(x, y + 104, b, 27, 80, NOW, LEFT);
    text(x + w + 7, y + 106, yards == 1 ? u"YARD" : u"YARDS", 19, room - w - 12, NORMAL, LEFT);
  } else if (whose) logo(whose, (x0 + x1) / 2, y + side / 2, side);
  ((Words)0x150620)(b, i);
  W down[24], spot[24], better[330];
  Text s = mended(cut(b, down, spot), i, better);
  // The names of the tacklers at the end stand in the list below; a club in brackets has a second capital and stays.
  W *e = (W *)s;
  while (*e) e++;
  if (e - s > 4 && e[-1] == ')' && (V(PLAY(i)) & 15) != 6) {   // a sack keeps them, the card is about one of them
    W *o = e - 1;
    while (o > s && *o != '(') o--;
    if (o > s + 1 && o[1] < 'a' && o[2] >= 'a') o[-1] = 0;   // (Warner), but not (declined)
  }
  s = without(s, man);
  float room = x1 - x0 - 40;
  float w = wide(s, 22);
  U most = w < room * 1.15f ? 1 : w < room * 3 ? 3 : 4;
  float h = w < room * 1.8f ? 22 : most == 3 ? 18 : 17;
  lines(x0 + 20, y + side + (most == 4 ? 23 : 32 - (22 - h)), s, h, room, most, most == 4 ? 21 : h + 6, NOW, 0);
}

// The drive that begins with a club's row of the list.
static W *moment(W *e, int t, U end) {                  // the log's seconds: "2ND 7:45"
  int whole = QUARTER_LONG, q, s;
  if (whole < 60) whole = 60;
  q = t / whole; s = whole - t % whole;
  if (end && s == whole && q) { q--; s = 0; }
  e = q > 3 ? put(e, u"OT") : nth(e, q + 1);
  *e++ = ' ';
  e = put_number(e, s / 60); *e++ = ':'; *e++ = '0' + s % 60 / 10; *e++ = '0' + s % 60 % 10; *e = 0;
  return e;
}
static W *place(W *e, const U *team, U home, int v) {   // yards to the goal line: "NYG 35", as the list says it
  e = put(e, ABBR(team[v > 50 ? home : !home])); *e++ = ' ';
  return put_number(e, v > 50 ? 100 - v : v);
}
// Down, distance and spot of a simulated play as they really were, over what cut() took from the sentence. A game on the field
// logs its own right spots, but a distance a yard short of the goal line ("1-2 at CIN 3"): a first down inside the ten is & GOAL.
static void really(int i, const U *team, W *down, W *spot) {
  if (!*down) return;
  if (!true_play(i)) {
    int j = i, d = V(PLAY(i)) >> 7 & 127, first = FIRST_PLAY(d);
    while (j > first && down_of(j) != 1) j--;
    if (down_of(j) == 1 && spot_of(j) <= 10) put(put(nth(down, down_of(i)), u" & "), u"GOAL");
    return;
  }
  int at = TRUE_SPOT(i), go = at - TRUE_LINE(i);
  W *e = put(nth(down, down_of(i)), u" & ");
  if (!TRUE_LINE(i)) put(e, u"GOAL"); else if (go < 1) put(e, u"INCHES"); else put_number(e, go);
  place(spot, team, DRIVE_HOME(V(PLAY(i)) >> 7 & 127), at);
}
// "8 plays, 66 yards, 1 min. 32 sec." below a score: the yards the drive really went.
static Text summed(Text s, int score, W *b) {
  int d = 0;
  U k = 0;
  for (; d <= DRIVE_NOW; d++) if (RESULT(d) && !score--) break;
  if (d > DRIVE_NOW) return s;
  while (s[k] && k < 40 && !same(s + k, ", ")) { b[k] = s[k]; k++; }
  U n = k + 2, less = s[k] && s[k + 1] && s[n] == '-';
  if (!same(s + k, ", ") || s[n + less] < '0' || s[n + less] > '9' || s[0] < '0' || s[0] > '9') return s;
  int yards = drive_yards(d);
  W *e = put(b + k, yards < 0 ? u", -" : u", ");
  e = put_number(e, yards < 0 ? -yards : yards);
  for (k = n + less; s[k] >= '0' && s[k] <= '9'; k++) ;
  if (!same(s + k, " yard")) return s;
  k += 5;
  if (s[k] == 's') k++;
  e = put(e, yards == 1 || yards == -1 ? u" yard" : u" yards");
  for (U j = 0; s[k] && j < 60; j++) *e++ = s[k++];
  *e = 0;
  return b;
}
static Text ending(int d, U over) {                     // 0xCD2F0 logs it, 0xCB9D0 finds out about the ball
  static const Text how[] = {0, u"TOUCHDOWN", u"PUNT BLOCKED", u"KICK BLOCKED", u"FUMBLE LOST", u"INTERCEPTION", u"ON DOWNS", u"PUNT",
                             u"MISSED KICK", u"END OF HALF", u"SAFETY", u"KICK RETURN TD"};
  U k = ENDED(d), points = RESULT(d);
  if (k == 1 && points == 2) return u"FIELD GOAL";
  if (k == 11 && points != 1) return u"SAFETY";
  if (k == 9 && (int)(V(PLAY(END_PLAY(d) - 1)) >> 14 & 0x1fff) >= 2 * QUARTER_LONG) return ROWS(5) > 0 && d != DRIVE_NOW ? u"END OF 4TH" : u"END OF GAME";
  if (k && k < 12) return how[k];
  return d != DRIVE_NOW ? u"" : over ? u"END OF GAME" : u"IN PROGRESS";
}
static void one_drive(int d, const U *team, U over, float x0, float y0, float x1, float y1) {
  U home = DRIVE_HOME(d), k = ENDED(d);
  float y = y0 + 54, side = 168, x = x0 + 20 + side + 33, room = x1 - 24 - x;
  int i = FIRST_PLAY(d), end = END_PLAY(d), from = FROM(d), to = from - drive_yards(d), t;
  W b[80], *e;
  while (i + 1 < end && (V(PLAY(i)) & 15) == 8) i++;    // the kickoff is no play of the drive
  t = V(PLAY(i)) >> 14 & 0x1fff;
  int kicked = V(PLAY(FIRST_PLAY(d))) >> 14 & 0x1fff;   // the time with the ball counts from the kickoff
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 22, x1 - 22, y0 + 30, u"THIS DRIVE");
  club_face(x0 + 20, y, side, team[home]);
  text(x, y + 14, NICK(team[home]), 26, room, NORMAL, LEFT);
  text(x, y + 52, ending(d, over), 40, room, NOW, LEFT);
  const Moment *now = &gamecast_moment;
  U open = d == DRIVE_NOW && !over && !k;               // still on the field: the head's own clock and ball
  int seconds = LASTED(d), n[] = {PLAYS_OF(d), drive_yards(d)};
  static const Text unit[2][2] = {{u"PLAYS", u"YARDS"}, {u"PLAY", u"YARD"}};
  for (U j = 0; j < 2; j++) {
    float cx = x + j * room / 2, w;
    put_number(b, n[j] < 0 ? -n[j] : n[j]);
    if (n[j] < 0) { b[0] = '-'; put_number(b + 1, -n[j]); }
    w = text(cx, y + 104, b, 27, 80, NOW, LEFT);
    text(cx + w + 7, y + 106, unit[n[j] == 1][j], 19, room / 2 - w - 12, NORMAL, LEFT);
  }
  e = put_number(b, seconds / 60); *e++ = ':'; *e++ = '0' + seconds % 60 / 10; *e++ = '0' + seconds % 60 % 10; *e = 0;
  float w = text(x, y + 146, b, 27, 90, NOW, LEFT);
  text(x + w + 7, y + 148, u"WITH THE BALL", 19, room - w - 12, NORMAL, LEFT);
  for (U j = 0; j < 2; j++) {
    float m = y0 + 254 + 46 * j;
    if (j) fill(x0 + 22, m - 23, x1 - 22, m - 22, 0x30ffffff, 0x30ffffff);
    text(x0 + 22, m, !j ? u"START" : open ? u"NOW" : u"END", 19, 0, NORMAL, LEFT);
    if (j && open) { to = now->ball; e = moment(b, QUARTER_LONG * (now->quarter + 1) - now->seconds, 1); }
    else if (j && k == 9) e = put(b, ending(d, over)[7] == 'H' ? u"2ND 0:00" : ending(d, over)[7] == '4' ? u"4TH 0:00" : ROWS(5) > 0 ? u"OT 0:00" : u"4TH 0:00");
    else e = moment(b, j ? kicked + seconds : t, j);
    if (!j ? from > 0 : to > 0 && to < 100 && (k == 1 ? RESULT(d) == 2 : k == 2 || k == 3 || k == 6 || k == 7 || k == 8 || !k)) {
      e = put(e, u" AT ");
      place(e, team, home, j ? to : from);
    }
    if (j && RESULT(d) == 6) { e = put(b, u"RETURNED "); e = put_number(e, RETURNED(d)); put(e, u" YARDS FOR A TD"); }
    text(x0 + 130, m, b, 25, x1 - x0 - 152, NOW, LEFT);
  }
}

// 4. The list: the game's own rows, clock and sentence.
static U ended(void) { return PLAYED ? !V(0xe6028c) : kept.log ? ((Get)0x105550)() : OVER_NOW; }
static void plays(const U *team, float y0, float y1) {
  U tab = TAB;
  int n = ROWS(tab), now = (int)ROW_NOW, lit = now;
  float l = 72, r = page_w - 72, h = kept.log ? 47 : (y1 - y0 - 12) / SHOWN;    // the table pages' rows, or the approved ones
  glass(l, y0, r, y1, 0, 0);
  if (n <= 0) { Area a = {l, y0, r, y1}; empty(&a, tab == 6 ? u"NO SCORES YET" : tab == 5 && ended() ? u"NO OVERTIME" : tab ? u"NOT PLAYED YET" : u"WAITING FOR THE KICKOFF"); return; }
  if (kept.tab != tab) { kept.tab = tab; kept.first = 0; }
  if (now < kept.first) kept.first = now;
  if (now >= kept.first + SHOWN) kept.first = now - SHOWN + 1;
  if (kept.first > n - SHOWN) kept.first = n - SHOWN;
  if (kept.first < 0) kept.first = 0;
  if (tab == 6 && lit > 0 && lit < n) { Text s = WORDS_CELL(tab, lit); if (!s || !*s || (*s == ' ' && !s[1])) lit--; }   // the gap below a score belongs to it
  U more = n > SHOWN;
  for (int k = 0; k < SHOWN && kept.first + k < n; k++) {
    int i = kept.first + k;
    float y = y0 + 6 + h * k, m = y + h / 2;
    W clock[20], down[24], spot[24], *w = clock;
    Text s = CLOCK_CELL(tab, i);
    if (s && same(s, "Qtr") && s[3] > '0' && s[3] < '6') {        // the scoring sheet: "Qtr1 10:55"
      w = s[3] == '5' ? put(w, u"OT") : nth(w, s[3] - '0');
      s += 4;
    }
    while (s && *s == ' ' && w == clock) s++;
    while (s && *s && w < clock + 15) *w++ = *s++;
    while (w > clock && w[-1] == ' ') w--;
    *w = 0;
    s = WORDS_CELL(tab, i);
    U head;
    int p = tab == 6 ? -1 : tab ? in_front_of(tab, i, &head) : FIRST_PLAY(DRIVE_NOW) + i;
    Row look = row(l, r - (more && !kept.log ? 24 : 0), y, y + h, ROW_COMING, i == lit);
    if (!kept.log && i != lit && k && i - 1 != lit) fill(l + 24, y, r - 48, y + 1, 0x20ffffff, 0x20ffffff);
    if (!s || !*s) continue;
    if (!*clock) {                                     // a club's name over its drive
      U side = 2;
      for (U t = 0; t < 2; t++) { Text q = NICK(team[t]); U j = 0; while (q[j] && (q[j] | 32) == (s[j] | 32)) j++; if (!q[j] && !s[j]) side = t; }
      if (side < 2) { logo(team[side], l + 46, m, h - 8); text(l + 84, m, s, 24, 600, i == lit ? INK : NOW, LEFT); continue; }
    }
    text(l + 28, m, clock, 24, tab == 6 ? 150 : 100, look.text, LEFT);
    s = cut(s, down, spot);
    W better[330];
    if (tab == 6 && (i & 3) == 2) s = summed(s, i / 4, better);
    if (p >= 0) { s = mended(s, p, better); really(p, team, down, spot); }
    float x = l + (tab == 6 ? 190 : 128);
    if (*down) {
      text(x + 8, m, down, 19, 140, look.soft == OVER ? NORMAL : look.soft, LEFT);
      text(x + 164, m, spot, 19, 104, look.soft == OVER ? NORMAL : look.soft, LEFT);
      x += 272;
    }
    float room = r - 48 - x;
    U two = wide(s, 20) > room;
    lines(x, m, s, two ? 17 : 20, room, two ? 2 : 1, kept.log ? 20 : 24, look.text, 1);
  }
  if (kept.log) { Body b; b.strip = (Area){l + 24, y1 - 25, r - 24, y1}; more_rows(&b, kept.first, n > kept.first + SHOWN ? n - SHOWN - kept.first : 0); }
  else if (more) {                                     // where in the list this is
    float a = y0 + 12, z = y1 - 12, top = a + (z - a) * kept.first / n;
    fill(r - 15, a, r - 10, z, 0x30ffffff, 0x30ffffff);
    fill(r - 15, top, r - 10, top + (z - a) * SHOWN / n, 0xffecedef, 0xffecedef);
  }
}

static void tabs(void) {
  static const Text names[] = {u"CURRENT", u"1ST", u"2ND", u"3RD", u"4TH", u"OT", u"SCORING"};
  float x = page_w - 72;
  for (int k = 6; k >= (int)kept.log; k--) {           // Play By Play has no sheet for the current drive
    float w = text_width(names[k], 21) + 32;
    U on = (U)k == TAB;
    x -= w;
    if (on) plate(x + 2, 26, x + w - 2, 72, 6, 0xfff4f5f7);
    text(x + w / 2, 49, names[k], 21, 0, on ? INK : NORMAL, MIDDLE);
  }
}

// The score head alone, y 110 to 250, for the pages Play By Play, Team Stats and Player Stats of a game that is being played.
// Call it between page() and page_end(). Returns 0 and draws nothing if no two clubs are there. The clubs come from the two
// functions those pages use themselves.
U gamecast_head(void) {
  U team[] = {((Get)0x2791b0)(), ((Get)0x279190)()};
  Sides c;
  if (!team[0] || !team[1]) return 0;
  records(team);
  colours(team, &c);
  Moment *m = &gamecast_moment;
  if (PLAYED) played(team, m); else simulated(team, m, ((Get)0x105550)());   // its own word; OVER_NOW lingers after a simulation
  score(team, &c, m);
  return 1;
}

// PLAY BY PLAY (0x54D7B8), "GameCast Stats" of the pause menu and after a game: six sheets of the game's log. The sheet's number
// (1 to 5 the quarters, 6 the scoring) stands at +0x64 of the open list, its cursor at +0xBC.
#define OPEN_LIST ((Get)0xf31b0)()
static int scored_by(U row) {                          // the drive of a row of the scoring sheet; the game passes the row in EAX
  int d;
  __asm__ volatile("call *%1" : "=a"(d) : "r"(0x27a5e0), "0"(row) : "ecx", "edx", "memory", "cc");
  return d;
}
U FAST play_by_play(U *menu) {
  U team[] = {((Get)0x2791b0)(), ((Get)0x279190)()}, list = OPEN_LIST;
  Sides c;
  if (!team[0] || !team[1] || !list) return 0;
  kept.log = 1; kept.view = V(list + 0x64); kept.line = V(list + 0xbc);
  if (kept.view < 1 || kept.view > 6) return 0;
  records(team);
  colours(team, &c);
  Page p = {u"NFL GAMECAST", 0, u"", 0, PAGE_OWN_LIST, u"PLAY BY PLAY", 0, 0};      // one set with Team Stats and Player Stats
  page(menu, &p);
  tabs();
  gamecast_head();
  float cut_at = page_w - 72 - 500;
  U tab = kept.view, row = kept.line, head = 0;
  int d = -1, i = -1;
  if (ROWS(tab) > 0) {
    if (tab == 6) { d = scored_by(row); if (d >= 0) i = ((int (FAST *)(U))0xbbee0)(d); }
    else i = in_front_of(tab, row, &head);
  }
  kept.play = head ? -1 : i;
  field(team, &c, 72, 262, i < 0 ? page_w - 72 : cut_at - 12, 602);      // nothing to tell yet: the field alone
  if (head) {                                          // a club's row: the drive that begins here
    one_drive(((int (FAST *)(U, U))0x27abf0)(tab, row), team, gamecast_moment.over, cut_at, 262, page_w - 72, 602);
  } else if (i >= 0) one_play(i, tab == 6 ? u"SCORING PLAY" : u"THIS PLAY", cut_at, 262, page_w - 72, 602);
  plays(team, 614, 880);
  prompt(B_PAD, u"BROWSE PLAYS");
  U beside = menu[0x10c / 4] ? V(menu[0x10c / 4] + 0xa80) : 0;                  // Play By Play, Team Stats, Player Stats: white the next one (0xF2840), black the one before
  // The page step swaps the pairs when the word at +0x64C is set: then the triggers change the page.
  if (beside && V(beside + 4) > 1) prompt(menu[0x10c / 4] && V(menu[0x10c / 4] + 0x64c) ? B_TRIGGERS : B_WHITE_BLACK, u"CHANGE PAGE");
  page_end();
  return 1;
}

U FAST gamecast(U *menu) {
  U team[] = {AWAY, HOME};
  W week[24];
  Sides c;
  if (!team[0] || !team[1]) return 0;
  week_put(week, league_week());
  records(team);
  colours(team, &c);
  kept.view = LIVE_TAB; kept.line = V(TABLE + 0xbc); kept.log = 0;
  Page p = {u"NFL GAMECAST", 0, u"", 0, PAGE_OWN_LIST, week, 0, 0};
  page(menu, &p);
  tabs();
  Moment m;
  simulated(team, &m, OVER_NOW);
  score(team, &c, &m);
  float cut_at = page_w - 72 - 500;
  field(team, &c, 72, 262, cut_at - 12, 602);
  one_play(LAST, u"LAST PLAY", cut_at, 262, page_w - 72, 602);
  plays(team, 614, 880);
  // What the buttons do here (events 11, 12, 14 and 0xEC6A0): START or A the pause box, the right trigger the next play
  // when the simulation goes play by play, left and right the tabs. B and X do nothing.
  prompt(B_START, u"PAUSE");
  prompt(B_RT, V(0xe60200) ? u"" : u"NEXT PLAY");
  prompt(B_PAD, u"BROWSE PLAYS");
  prompt(B_A, u""); prompt(B_B, u""); prompt(B_X, u"");
  page_end();
  return 1;
}

// Stands in for the page's handler 0xF40F0 (every event) ...
U FAST gamecast_event(U *menu, U event) {
  if (event == 7 || event == 8) return 1;              // the old scene, the old list and the old button line are not drawn
  return ((U (FAST *)(U *, U))0xf40f0)(menu, event);
}
// ... and for 0xEC550, the page's own part of event 8.
void FAST gamecast_draw(U *menu) { gamecast(menu); }
// Play By Play: its handler 0xF40F0. The page's own list for event 9 runs BEFORE the handler and does not end there (0x6E4E0),
// so the old drawing in it (0x279E00: lettering, quarter table, field words) is replaced by nothing at all.
void FAST play_by_play_old(U *menu) { (void)menu; }
U FAST play_by_play_event(U *menu, U event) {
  if (event == 7 || event == 8) return 1;
  if (event == 9) { play_by_play(menu); return 1; }
  return ((U (FAST *)(U *, U))0xf40f0)(menu, event);
}
