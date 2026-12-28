// The desk, the front office and ESPN.com as full pages. The game keeps the list, the cursor, the buttons and what a row
// opens; only its page function (0xF3E90) is asked before the drawing. Left: its own rows. Right: what the club needs to
// know today, all from the league's own data.
#include "league.h"
#define DESK 0x522190
#define OFFICE 0x52533c
#define ESPN_COM 0x525664
// Weekly preparation: its home (scouting and the seven days), one day, coaching, the reports, the opponent.
enum { DESK_PAGE, OFFICE_PAGE, ESPN_PAGE, WEEK_PAGE, DAY_PAGE, FOCUS_PAGE, REPORT_PAGE, ANALYSIS_PAGE, KINDS };
static const U pages[KINDS] = {DESK, OFFICE, ESPN_COM, 0x51fee4, 0x5203c4, 0x52054c, 0x51fce4, 0x51fadc};

// Kept between pictures: what goes through the whole roster or league is looked up once a second.
typedef struct { U key, age, n, out[4], outs, ending[5], endings, over; short grade[6]; unsigned char rank[32]; U ranked; } Hub;
Hub hub;
#include "scout.h"
Scout scout;

typedef struct { const char *in; Text name, line; } Word;
// First match counts. in: the game's name, any case. name 0 = the game's own. Every row that is not here keeps its name.
static const Word desk_words[] = {
  {"off-season sch", u"OFFSEASON", u"WHAT COMES NEXT, STEP BY STEP"}, {"playoff sch", 0, u"PLAY OR SIMULATE THE PLAYOFFS"},
  {"super bowl sch", u"SUPER BOWL", u"PLAY OR SIMULATE THE GAME"}, {"schedule", 0, u"PLAY OR SIMULATE THE NEXT GAME"},
  {"practice", 0, u"RUN PLAYS ON THE PRACTICE FIELD"}, {"front office", 0, u"CONTRACTS, TRADES AND THE SALARY CAP"}, {"gameplan", 0, u"DEPTH CHART, PLAYBOOKS AND COACHING"},
  {"espn.com", 0, u"NEWS, STANDINGS AND STATISTICS"}, {"trophy", 0, u"YOUR MILESTONES AND REWARDS"},
  {"the crib", 0, u"YOUR MILESTONES AND REWARDS"}, {"features", 0, u"VIP, CELEBRATIONS AND STADIUM MUSIC"}, {"options", 0, u"DIFFICULTY, PENALTIES, SAVE AND LOAD"}, {0, 0, 0}};
static const Word office_words[] = {
  {"franchise status", u"MyNFL STATUS", u"HOW THE OWNER SEES YOUR SEASON"}, {"mynfl status", 0, u"HOW THE OWNER SEES YOUR SEASON"},
  {"contracts", u"ROSTER & CONTRACTS", u"SIGN, EXTEND AND RELEASE PLAYERS"}, {"roster &", 0, u"SIGN, EXTEND AND RELEASE PLAYERS"},   // the roster table's switch renames it itself
  {"injured res", 0, u"INJURED PLAYERS OFF THE ACTIVE ROSTER"}, {"practice sq", 0, u"PLAYERS YOU CAN CALL UP"}, {"trades", 0, u"MAKE A DEAL WITH ANOTHER TEAM"},
  {"cap man", 0, u"WHERE THE MONEY GOES"},
  {"team needs", 0, u"WHERE THE ROSTER IS THIN"}, {"trading block", 0, u"WHO IS UP FOR TRADE"},
  {"player prog", 0, u"WHO GOT BETTER, WHO GOT WORSE"}, {0, 0, 0}};
static const Word espn_words[] = {{"e-mail", u"INBOX", 0}, {0, 0, 0}};

static const Word week_words[] = {{"scouting", 0, u"HOW THE NEXT OPPONENT PLAYS"}, {0, 0, 0}};
static const Word day_words[] = {{"coaches films", u"COACHES' FILM", 0}, {"alternate", u"OTHER TRAINING", 0}, {"injury reports", u"INJURY REPORT", 0}, {0, 0, 0}};
static const Word focus_words[] = {{0, 0, 0}};
static const Word report_words[] = {{"opponent match", u"MATCHUP", u"UNIT AGAINST UNIT"}, {"opponent ana", 0, u"RUN AND PASS ON BOTH SIDES"},
  {"primetime", u"PLAYMAKERS", u"THEIR FOUR BEST PLAYERS"}, {"pass off", u"PASSING OFFENSE", 0}, {"rush off", u"RUSHING OFFENSE", 0}, {"pass def", u"PASSING DEFENSE", 0}, {"rush def", u"RUSHING DEFENSE", 0}, {"injury", u"INJURY REPORT", u"WHO IS OUT ON BOTH TEAMS"}, {0, 0, 0}};

static const char *const day_starts[] = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"};
static U starts(Text s, const char *w) {
  while (*w) { U c = *s++; if (c - 'A' < 26) c += 32; if (c != (U)*w++) return 0; }
  return 1;
}
static const Word *word(const Word *w, Text s) { while (w->in && !starts(s, w->in)) w++; return w; }

// ---- looked up once a second -------------------------------------------------------------------------------------------
static U left_of(U p) { return V(p + 0x24) & 15; }
static int weight(U p) { return shown_overall(p) + (can_play_hurt(p) ? 0 : 1000); }
static U put_out(U p, U *out, U n) {                 // four of the hurt: who is out before who can play, the best first
  int v = weight(p);
  U k = n < 4 ? n : v > weight(out[3]) ? 3 : 4;
  if (k == 4) return n;
  for (; k && v > weight(out[k - 1]); k--) out[k] = out[k - 1];
  out[k] = p;
  return n < 4 ? n + 1 : n;
}
static void look_up(U club) {
  U n = B(club + 0x11c), end = 1;
  hub.n = n; hub.outs = hub.endings = 0;
  for (U i = 0; i < n; i++) if (!left_of(V(club + 4 * i))) end = 0;      // "expiring" in the game's words
  hub.over = !end;
  for (U i = 0; i < n; i++) {
    U p = V(club + 4 * i);
    if (hurt(p)) hub.outs = put_out(p, hub.out, hub.outs);
    if (left_of(p) != end) continue;
    int v = shown_overall(p);
    U k = hub.endings < 5 ? hub.endings++ : v > hub.grade[4] ? 4 : 5;
    if (k == 5) continue;
    for (; k && v > hub.grade[k - 1]; k--) { hub.ending[k] = hub.ending[k - 1]; hub.grade[k] = hub.grade[k - 1]; }
    hub.ending[k] = p; hub.grade[k] = v;
  }
  // The ranking as the game sorts it (0x341CC0), without touching the game's own list.
  hub.ranked = 0;
  for (U i = 0; i < 32; i++) {
    U k = i;
    float v = F(0xe41bdc + 4 * i);
    if (v != F(0xe41bdc)) hub.ranked = 1;
    for (; k && v > F(0xe41bdc + 4 * hub.rank[k - 1]); k--) hub.rank[k] = hub.rank[k - 1];
    hub.rank[k] = i;
  }
}

// ---- right side --------------------------------------------------------------------------------------------------------
#define L (PANE_X0 + 28)
#define R (PANE_X1 - 28)
static float heads(float y, const Text *s, const float *x, U n) {
  for (U i = 0; i < n; i++) text(i ? R - x[i] : L + x[i], y, s[i], 18, 0, OVER, i ? RIGHT : LEFT);
  heads_line(L, R, y + 16);
  return y + 18;
}
U next_game(U me, U *g) {
  for (U w = 0; w < 22; w++) { *g = FIND(me, w); if (*g != NONE && !PLAYED(w, *g) && KNOWN(w, *g)) return w; }
  return NONE;
}
static U last_game(U me, U *g) {
  for (U w = 22; w--;) { *g = FIND(me, w); if (*g != NONE && PLAYED(w, *g)) return w; }
  return NONE;
}
// No open game with two known teams: is this team out, or does it only wait? Before the bracket stands, the game has marked
// the playoff teams itself (0x134D40, once every week is played; the standings show the same marks). After that its last place
// in the bracket says it. Not the game's own question (0x2476C0): that takes an empty place for the first team of the league.
static U stage_over(void);
static Text waiting(U me, Text *more) {
  static const Text rounds[] = {u"DIVISIONAL ROUND", u"CHAMPIONSHIP GAME", u"SUPER BOWL"};
  U g = NONE, w = 4;
  // The season is still to come then: on 12/26 the 49ers read YOUR SEASON IS OVER before week 1. START on Schedule begins it.
  if (PHASE == 7) {
    U all = stage_over();
    *more = all ? u"NEXT: START THE SEASON" : u"OTHER GAMES STILL TO PLAY";
    return all ? u"PRESEASON OVER" : u"YOUR PRESEASON IS OVER";
  }
  *more = u"OPPONENT TO BE DECIDED";
  if (PHASE == 8 && V(me + 0x1ea)) { if (B(me + 0x1ec)) *more = u"FIRST-ROUND BYE"; return u"IN THE PLAYOFFS"; }
  // His last game of the season is played, another one isn't: no team is marked yet, so nobody can say.
  if (PHASE == 8 && !((One)0xc6e00)(SEASON_WEEKS - 1)) { *more = u"OTHER GAMES STILL TO PLAY"; return u"YOUR SCHEDULE IS COMPLETE"; }
  if (PHASE == 9) while (g == NONE && w) g = FIND(me, SEASON_WEEKS + --w);
  if (g != NONE) {                                  // w: 0 = wild card
    U row = SEASON_WEEKS + w;
    int by = (int)SCORE_H(row, g) - (int)SCORE_A(row, g);
    if (!PLAYED(row, g)) return w == 1 && FIND(me, SEASON_WEEKS) == NONE ? u"FIRST-ROUND BYE" : rounds[w - 1];
    if (HOME(row, g) == me ? by > 0 : by < 0) {
      if (w < 3) return rounds[w];
      *more = 0;
      return u"SUPER BOWL CHAMPIONS";
    }
  }
  *more = 0;
  return u"YOUR SEASON IS OVER";
}
static float division(const Records *all, U me, float y) {
  static const Text h[] = {u"TEAM", u"W", u"L", u"T", u"PCT"};
  static const float x[] = {80, 262, 198, 134, 0};
  U mine = index_of(me), d = mine < 32 ? DIVISION(mine) : 8, club[4], n;
  if (d > 7) return y;
  heading(L, R, y, (Text)V(0x4f0fc0 + 4 * d));
  y = heads(y + 36, h, x, 5);
  n = division_in_order(d, club);
  for (U k = 0; k < n; k++, y += 44) {
    U i = index_of(club[k]), c = i == mine ? NOW : NORMAL;
    const unsigned char *v = all->n[i];
    W s[8];
    if (k) rule(L, R, y);
    number(L + 14, y + 22, k + 1, 20, c, LEFT);
    club_name(TEAM(i), L + 36, y + 22, 230, c);
    for (U j = 0; j < 3; j++) number(R - x[j + 1], y + 22, v[j], 22, c, RIGHT);
    percent(s, v);
    text(R, y + 22, s, 22, 0, c, RIGHT);
  }
  return y;
}
static Text place_of(U p) { return spot(B(p + 0x35)); }
Text name_of(U p, W *to) {                  // first and last name
  put(put(put(to, (Text)V(p + 0x10)), u" "), (Text)V(p + 0x14));
  return to;
}
static void out_list(float y, float end, Text head, const U *out, U outs) {
  U fit = (U)((end - y - 16) / 36);
  W s[48], *e;
  heading(L, R, y, head);
  y += 38;
  if (!outs) { text(L, y, u"EVERYBODY IS HEALTHY", 22, 0, NORMAL, LEFT); return; }
  for (U i = 0; i < outs && i < fit; i++, y += 36) {
    U p = out[i];
    text(L, y, place_of(p), 20, 66, OVER, LEFT);
    text(L + 76, y, name_of(p, s), 20, 318, NORMAL, LEFT);
    if (can_play_hurt(p)) put(s, u"CAN PLAY HURT");
    else { e = put_number(s, weeks_out(p)); put(e, weeks_out(p) == 1 ? u" WEEK" : u" WEEKS"); }
    text(R, y, s, 20, 0, OVER, RIGHT);
  }
}
static float steps(float y) {
  heading(L, R, y, u"OFFSEASON");
  y += 24;
  for (U i = 1; i < 7; i++, y += 46) {
    Row look = row(L, R, y, y + 46, i < PHASE ? ROW_DONE : i == PHASE ? ROW_NEXT : ROW_COMING, 0);
    if (i > 1) rule(L, R, y);
    text(L + 20, y + 23, (Text)V(0xac6044 + 12 * (i - 1) + 4), 24, 0, look.text, LEFT);
    if (i <= PHASE) text(R, y + 23, i == PHASE ? u"NOW" : u"DONE", 20, 0, i == PHASE ? NORMAL : OVER, RIGHT);
  }
  return y;
}
static int cap_room(U club, int *cap) {
  *cap = ((int (FAST *)(U, U, U))0x13eca0)(club, 1, 0);
  return *cap - (int)V(club + 0x124);
}
static void money_line(float x0, float x1, float y, Text name, int v) {
  W s[24];
  s[0] = '$';
  MONEY(v, s + 1);
  text(x0, y, name, 18, 0, OVER, LEFT);
  text(x1, y, s, 18, 0, NORMAL, RIGHT);
}
// The cap as a scorebar: the club at the lit end, the one number, what it is made of.
static void cap_block(U me, float y) {
  W s[24];
  int cap, room = cap_room(me, &cap);
  float x = PANE_X0 + 392, r = PANE_X1 - 24;
  pane(y, y + 150, wing_colour(me), 0);
  logo(me, PANE_X0 + 80, y + 75, 108);
  s[0] = '$';
  MONEY(room < 0 ? -room : room, s + 1);
  text(PANE_X0 + 150, y + 58, s, 40, 212, NOW, LEFT);
  text(PANE_X0 + 150, y + 106, room < 0 ? u"OVER THE CAP" : u"CAP ROOM", 20, 236, NORMAL, LEFT);
  money_line(x, r, y + 34, u"PAYROLL", V(me + 0x124));
  rule(x, r, y + 54);
  money_line(x, r, y + 75, u"CAP", cap);
  rule(x, r, y + 96);
  text(x, y + 117, u"PLAYERS", 18, 0, OVER, LEFT);
  number(r, y + 117, hub.n, 20, NORMAL, RIGHT);
}
int year_costs(U man, int at);                     // cap.c
static float ending(float y) {
  static const Text now[] = {u"PLAYER", u"POS", u"OVERALL", u"SALARY"}, past[] = {u"PLAYER", u"POS", u"OVERALL", u"LAST PAY"};
  const Text *h = hub.over ? past : now;
  static const float x[] = {0, 268, 136, 0};
  heading(L, R, y, hub.over ? u"CONTRACTS THAT HAVE RUN OUT" : u"LAST YEAR OF THE CONTRACT");
  if (!hub.endings) { text(L, y + 38, u"NOBODY", 22, 0, NORMAL, LEFT); return y + 60; }
  y = heads(y + 36, h, x, 4);
  for (U i = 0; i < hub.endings; i++, y += 54) {
    U p = hub.ending[i], cell[11];
    W s[48];
    if (i) rule(L, R, y);
    text(L, y + 27, name_of(p, s), 22, 270, NORMAL, LEFT);
    text(R - x[1], y + 27, place_of(p), 20, 0, OVER, RIGHT);
    number(R - x[2], y + 27, hub.grade[i], 22, NORMAL, RIGHT);
    Text pay;
    if (hub.over) {                                // the game's own column is zero once a contract has run out: what its last year cost
      MONEY(year_costs(p, -1), s);
      pay = s;
    } else pay = (Text)((Three)V(0x540c58 + 8))(p, CLUB, (U)cell);
    text(R, y + 27, pay, 22, 0, NORMAL, RIGHT);
  }
  return y;
}
// Where the club has fewer than the old Team Needs page asks for.
static void needs(U me, float y) {
  U best[3], miss[3], n = 0;
  int have[17], want[17];
  for (U i = 0; i < 17; i++) { have[i] = held(me, i); want[i] = needed(i); }
  for (U i = 0; i < 17; i++) {
    int m = want[i] - have[i];
    if (m <= 0) continue;
    U k = n < 3 ? n++ : (int)miss[2] < m ? 2 : 3;
    if (k == 3) continue;
    for (; k && (int)miss[k - 1] < m; k--) { miss[k] = miss[k - 1]; best[k] = best[k - 1]; }
    miss[k] = m; best[k] = i;
  }
  heading(L, R, y, u"TOO FEW PLAYERS");
  if (!n) { text(L, y + 40, u"EVERY POSITION IS FULL", 22, 0, NORMAL, LEFT); return; }
  for (U k = 0; k < n; k++) {
    float x = L + k * (R - L) / 3;
    W s[32];
    text(x, y + 54, spot(best[k]), 32, 0, NORMAL, LEFT);
    put_number(put(put_number(put(s, u"HAVE "), have[best[k]]), u", NEED "), want[best[k]]);
    text(x, y + 92, s, 18, (R - L) / 3 - 16, OVER, LEFT);
  }
}
static void ranking(const Body *b, const Records *all, U me, float y) {
  static const Text h[] = {u"TEAM", u"RECORD", u"LAST WEEK"};
  static const float x[] = {92, 190, 0};
  U mine = index_of(me), at = 0, rows = (U)((b->panel.y1 - y - 54) / 46);
  if (!hub.ranked) { division(all, me, y); return; }
  while (at < 32 && hub.rank[at] != mine) at++;
  heading(L, R, y, u"POWER RANKINGS");
  y = heads(y + 36, h, x, 3);
  for (U k = 0; k < rows; k++, y += 46) {
    U r = k + 1 == rows && at < 32 && at >= rows ? at : k, i = hub.rank[r], c = i == mine ? NOW : NORMAL, was = V(0xe41c5c + 4 * i);
    W s[16];
    if (k) rule(L, R, y);
    number(L + 40, y + 23, r + 1, 22, c, RIGHT);
    club_name(TEAM(i), L + 48, y + 23, 230, c);
    record(s, all, i);
    text(R - x[1], y + 23, s, 22, 0, c, RIGHT);
    if (was) number(R, y + 23, was, 22, c, RIGHT); else text(R, y + 23, u"NEW", 20, 0, OVER, RIGHT);
  }
}

// ---- the week's preparation --------------------------------------------------------------------------------------------
#define DAY V(0xc8b1f8)                            // 0 = Monday, set by the row the person opened
static const Text days[] = {u"MONDAY", u"TUESDAY", u"WEDNESDAY", u"THURSDAY", u"FRIDAY", u"SATURDAY", u"SUNDAY"};
// The club's plan: 500 words, exercise in bits 0 to 8 (0 = free), day in bits 28 to 30 (0x2AA550, 0x2ACE50).
static U planned(U club, U day, unsigned char *kinds) {
  U n = 0;
  for (U i = 0; i < 500 && club < 32; i++) {
    U v = V(0xe42460 + (club * 500 + i) * 4), what = v & 511;
    if (!what || what > 172 || (v >> 28 & 7) != day) continue;
    n++;
    U kind = V(0x51d35c + 32 * what);
    if (kinds && kind < 12) kinds[kind]++;
  }
  return n;
}
#define TRAINED(club) (V(0xe51e60 + 4 * (club)) == 2)      // this week's training has run (0x2AAB00): Monday to Friday are closed, the weekend open
static void sessions(W *to, U n) { if (n) put(put_number(to, n), n == 1 ? u" SESSION PLANNED" : u" SESSIONS PLANNED"); else put(to, u"NOTHING PLANNED"); }
static void day_plan(U club, float y, float end) {
  static const Text names[] = {u"WEIGHT TRAINING", u"AEROBIC TRAINING", u"OTHER TRAINING", u"REHABILITATION", u"FILM ROOM", u"COACHES' FILM", u"POSITION DRILLS",
                               u"7-ON-7 DRILLS", u"FULL SCRIMMAGE", u"DAY OFF", u"PRESS CONFERENCE", u"TEAM MEETING"};
  W s[40];
  for (U d = DAY < 7 ? DAY : 0, now = d; d < 5; d++) {        // the day itself, below it the days after as far as there is room
    unsigned char kinds[12] = {0};
    U n = planned(club, d, kinds), first = 1, lines = 0;
    for (U i = 0; i < 12; i++) lines += !!kinds[i];
    if (d != now && y + 24 + (n ? lines : 1) * 46 > end - 8) return;
    put(d == now ? put(s, u"PLANNED FOR ") : s, days[d]);
    heading(L, R, y, s);
    y += 24;
    if (!n) { text(L, y + 23, u"NOTHING YET", 22, 0, OVER, LEFT); y += 46; }
    for (U i = 0; i < 12 && y + 46 < end; i++) {
      if (!kinds[i]) continue;
      if (!first) rule(L, R, y);
      first = 0;
      text(L, y + 23, names[i], 22, 0, d == now ? NOW : NORMAL, LEFT);
      if (kinds[i] > 1) { put(put_number(s, kinds[i]), u" SESSIONS"); text(R, y + 23, s, 20, 0, OVER, RIGHT); }
      y += 46;
    }
    y += 28;
  }
}
// The whole week in one line: how much is planned on each day, this day lit.
static void whole_week(U club, float x0, float x1, float y0, float y1) {
  float wide = (x1 - x0 - 24) / 5, x = x0 + 12;
  glass(x0, y0, x1, y1, 0, 0);
  heading(x0 + 24, x1 - 24, y0 + 32, u"SESSIONS THIS WEEK");
  float top = y0 + 104, floor = y1 - 56;
  U most = 4;
  for (U d = 0; d < 5; d++) { U n = planned(club, d, 0); if (n > most) most = n; }
  heads_line(x0 + 24, x1 - 24, floor + 4);
  for (U d = 0; d < 5; d++, x += wide) {
    U on = d == DAY, n = planned(club, d, 0);
    float m = x + wide / 2, high = (floor - top) * n / most;
    if (n) plate(m - 40, floor - high, m + 40, floor, 6, on ? wing_colour(TEAM(club)) : 0xff3a3f47);
    number(m, floor - high - 22, n, 28, on ? NOW : n ? NORMAL : DONE, MIDDLE);
    text(m, y1 - 28, days[d], 18, wide - 12, on ? NOW : OVER, MIDDLE);
  }
}
typedef float (FAST *Rate)(U);
static U plays_ball(U p) { U c = B(p + 0x35); return c && (c - 1 < 2 || c - 12 < 3) ? 0 : 1; }      // no kicker, punter or lineman
static const U units[] = {0xc4790, 0xc47b0, 0xc47d0, 0xc47f0};
void look_at(U them) {
  if (scout.club != them || !(scout.turn & 63)) {                 // again every second: a trade, a new man, a man back
    scout.club = them; scout.outs = 0;
    for (U i = 0; i < 7; i++) scout.best[i] = 0;
    for (U i = 0; i < B(them + 0x11c); i++) {
      U p = V(them + 4 * i), k = 7;
      if (hurt(p)) scout.outs = put_out(p, scout.out, scout.outs);
      if (!plays_ball(p) || (hurt(p) && !can_play_hurt(p))) continue;                  // who is out will not play on Sunday
      for (; k && (!scout.best[k - 1] || shown_overall(p) > shown_overall(scout.best[k - 1])); k--) if (k < 7) scout.best[k] = scout.best[k - 1];
      if (k < 7) scout.best[k] = p;
    }
  }
  // Two clubs a picture until all 32 stand, then one: the places follow every change within half a second.
  for (U n = scout.done < 32 ? 2 : 1; n; n--) {
    U i = scout.turn++ & 31;
    for (U u = 0; u < 4; u++) scout.rate[i][u] = (short)(((Rate)units[u])(TEAM(i)) * 1000);
    if (scout.kind) group_rates(TEAM(i), scout.kind - 1, scout.rate[i] + 4);
    if (scout.done < 32) scout.done++;
  }
}
U unit_place(U club, U u) {
  U i = index_of(club), place = 1;
  if (i >= 32 || scout.done < 32) return 0;
  for (U k = 0; k < 32; k++) place += scout.rate[k][u] > scout.rate[i][u];
  return place;
}
W *place_word(W *at, U n) {
  at = put_number(at, n);
  return put(at, n % 100 - 11 < 3 ? u"TH" : n % 10 == 1 ? u"ST" : n % 10 == 2 ? u"ND" : n % 10 == 3 ? u"RD" : u"TH");
}
// Their four units: where each stands among the 32 clubs. The ratings behind it run on four different scales, so only the place is said.
static void unit_places(U them, U lit, float y) {
  static const Text names[] = {u"PASSING OFFENSE", u"RUSHING OFFENSE", u"PASSING DEFENSE", u"RUSHING DEFENSE"};
  W s[48];
  put(put(s, u"THE "), NICK(them));
  heading(L, R, y, s);
  text(R, y, u"NFL RANK", 18, 0, OVER, RIGHT);
  heads_line(L, R, y + 20);
  y += 26;
  for (U u = 0; u < 4; u++, y += 92) {
    U place = unit_place(them, u), on = u == lit;
    if (u) rule(L, R, y);
    if (on) tick(PANE_X0 + 14, y + 22, y + 70);
    text(L, y + 34, names[u], 26, 400, on ? NOW : NORMAL, LEFT);
    if (!place) continue;
    place_word(s, place);
    text(R, y + 46, s, 38, 0, on || lit > 3 ? NOW : NORMAL, RIGHT);
    plate(L, y + 60, R - 150, y + 70, 5, 0xff2a2d33);
    plate(L, y + 60, L + (R - 150 - L) * (33 - place) / 32, y + 70, 5, wing_colour(them));
  }
}
static void best_players(float y) {
  heading(L, R, y, u"THEIR PLAYMAKERS");
  text(R, y, u"OVERALL", 18, 0, OVER, RIGHT);
  heads_line(L, R, y + 20);
  y += 26;
  for (U i = 0; i < 7 && scout.best[i]; i++, y += 56) {
    U p = scout.best[i];
    W s[48];
    if (i) rule(L, R, y);
    text(L, y + 28, name_of(p, s), 24, 400, NORMAL, LEFT);
    text(R - 130, y + 28, place_of(p), 20, 0, OVER, RIGHT);
    number(R, y + 28, shown_overall(p), 26, NORMAL, RIGHT);
  }
}
// The man to stop, in his club's light.
static void man_to_watch(U them, float x0, float x1, float y0, float y1) {
  U p = scout.best[0];
  if (!p) return;
  W s[64], *e;
  float side = y1 - y0 - 16;
  if (side > 300) side = 300;
  Area face = {x0 + 20, y1 - 8 - side, x0 + 20 + side, y1 - 8};
  glass(x0, y0, x1, y1, wing_colour(them), 0);
  if (photographed(p)) photo(&face, p, them); else logo(them, x0 + 20 + side / 2, (y0 + y1) / 2, side * .8f);
  float x = x0 + side + 44, m = (y0 + y1) / 2;
  text(x, m - 58, u"PLAYER TO WATCH", 18, 0, OVER, LEFT);
  text(x, m - 14, name_of(p, s), 36, x1 - x - 172, NOW, LEFT);
  e = put(put(s, place_of(p)), u", ");
  U pro = V(p + 0x24) >> 8 & 31;
  if (pro == 1) put(e, u"ROOKIE"); else put(put_number(e, pro), u" YEARS IN THE LEAGUE");
  text(x, m + 34, s, 20, x1 - x - 172, NORMAL, LEFT);
  number(x1 - 28, m - 8, shown_overall(p), 58, NOW, RIGHT);
  text(x1 - 28, m + 42, u"OVERALL", 18, 0, OVER, RIGHT);
}
// Unit against unit with the game's own numbers (0xC4790 to 0xC47F0, the ones behind its match-up page; its fifth, kicking, is 45 for all clubs). Better = bright.
static void matchup(U me, U them, float y) {
  static const Text left[] = {u"PASSING OFFENSE", u"RUSHING OFFENSE", u"PASSING DEFENSE", u"RUSHING DEFENSE"}, right[] = {u"PASSING DEFENSE", u"RUSHING DEFENSE", u"PASSING OFFENSE", u"RUSHING OFFENSE"};
  float mid = (L + R) / 2;
  heading(L, R, y, u"MATCHUP");
  text(R, y, u"NFL RANK", 18, 0, OVER, RIGHT);
  text(L, y + 44, NICK(me), 20, 260, NORMAL, LEFT);
  text(R, y + 44, NICK(them), 20, 260, NORMAL, RIGHT);
  heads_line(L, R, y + 64);
  y += 68;
  for (U i = 0; i < 4; i++, y += 90) {
    U a = unit_place(me, i), b = unit_place(them, i ^ 2);
    float m = y + 45;
    W s[8];
    if (i) rule(L, R, y);
    text(L, m - 21, left[i], 18, 0, a <= b ? NORMAL : DONE, LEFT);
    text(R, m - 21, right[i], 18, 0, b <= a ? NORMAL : DONE, RIGHT);
    if (a) { place_word(s, a); text(L, m + 13, s, 36, 0, a <= b ? NOW : DONE, LEFT); place_word(s, b); text(R, m + 13, s, 36, 0, b <= a ? NOW : DONE, RIGHT); }
    text(mid, m, u"VS", 16, 0, OVER, MIDDLE);
  }
}

// ---- the page ----------------------------------------------------------------------------------------------------------
// Every game of the running stage is played: START on the Schedule page begins the next one. The same test as its button (next_stage() in
// menu_look/schedule.c); a round of the playoffs without its games yet counts as over in the game's own answer, so the Super Bowl is asked itself.
static U stage_over(void) {
  U s = PHASE, last = WEEK_LENGTH + (s == 8 ? 0 : 4);
  if (s - 7 > 2) return 0;
  for (U w = s == 9 ? WEEK_LENGTH : 0; w < last; w++) if (!((One)0xc6e00)(w)) return 0;
  return s != 9 || B(0xe57c40 + (last - 1) * 17 * 8) == 3;
}
static void list(const Body *b, U live, U cursor, const Word *words, U plan) {
  U n = V(live + 8), shown = 0, seen = 0, at = 0, first;
  for (U i = 0; i < n; i++) if (!V(live + 0x10 + i * 0x2c + 8)) { if (i == cursor) at = shown; shown++; }
  if (!shown) return;
  float top = 118, height = (b->list.y1 - top - 6) / shown, edge = b->list.x1;
  if (height > 90) height = 90;
  if (height < 48) height = 48;
  U fit = (U)((b->list.y1 - top - 6) / height + .01f), lines = height >= 70;
  first = shown <= fit || at < fit / 2 ? 0 : at - fit / 2;
  if (shown > fit && first > shown - fit) first = shown - fit;
  float y = top;
  for (U i = 0; i < n; i++) {
    U item = live + 0x10 + i * 0x2c, k = seen;
    if (V(item + 8)) continue;
    seen++;
    if (k < first || k >= first + fit) continue;
    Text own = (Text)V(item + 0x28);
    if (!own) own = u"";
    const Word *w = word(words, own);
    U on = i == cursor;
    Row look = row(72, edge, y, y + height, V(item + 0xc) ? ROW_DONE : ROW_COMING, on);
    if (k > first && k != at && k != at + 1) rule(96, edge - 24, y);
    if (on && V(item + 0xc)) look.text = look.soft;
    float m = y + height / 2;
    Text under = w->line;
    W s[32];
    for (U d = 0; plan < 32 && d < 7; d++) if (V(item + 0x28) && starts(own, day_starts[d])) {
      U n = planned(plan, d, 0), done = TRAINED(plan);
      if (d > 4) under = !done ? u"OPENS AFTER THE WEEK'S TRAINING" : d == 5 ? u"WHAT THE TRAINING BROUGHT" : u"READY TO PLAY";
      else if (done && n) { put(put_number(s, n), n == 1 ? u" SESSION DONE" : u" SESSIONS DONE"); under = s; }
      else if (done) under = u"NO TRAINING"; else { sessions(s, n); under = s; }
    }
    if (words == desk_words && (starts(own, "schedule") || starts(own, "super bowl")) && stage_over())
      under = PHASE == 7 ? u"START THE SEASON" : PHASE == 8 ? u"START THE PLAYOFFS" : u"START THE OFFSEASON";
    U line = lines && under;
    text(96, line ? m - 13 : m, w->name ? w->name : own, lines ? 28 : 26, edge - 130, look.text, LEFT);
    if (line) text(96, m + 18, under, 18, edge - 130, look.soft, LEFT);
    y += height;
  }
  if (shown > fit) more_rows(b, first, shown - first - fit);
}
static U draw(U *menu, U kind) {
  U me = CLUB, live = V((U)menu + 0x10c), g, w;
  if (!me || !live || index_of(me) == NONE) return 0;
  Records all;
  W rec[48], fact[48], *e;
  U key = me ^ PHASE << 8 ^ WEEK << 16 ^ B(me + 0x11c) << 24 ^ V(me + 0x124);
  if (hub.key != key || ++hub.age > 60) { hub.key = key; hub.age = 0; look_up(me); }
  count(&all);
  e = put(rec, NICK(me)); *e++ = ' '; *e++ = ' ';
  title_record(e, index_of(me));
  if (PHASE - 1 < 6) put(fact, (Text)V(0xac6044 + 12 * (PHASE - 1) + 4));
  else week_put(fact, WEEK);
  static const Text titles[] = {u"MyNFL", u"FRONT OFFICE", u"ESPN.COM", u"WEEKLY PREPARATION", 0, 0, u"SCOUTING REPORT", u"OPPONENT ANALYSIS"};
  static const Word *const words[] = {desk_words, office_words, espn_words, week_words, day_words, focus_words, report_words, report_words};
  Text title = kind == DAY_PAGE ? days[DAY < 7 ? DAY : 0] : titles[kind];
  W site[48];
  if (kind == 2) espn_title(site, u".COM");
  if (kind == FOCUS_PAGE) put(put(site, u"ADD TO "), days[DAY < 7 ? DAY : 0]);      // which kind of work, for the day the person opened
  Page p = {kind == 2 || kind == FOCUS_PAGE ? site : title, kind == 2 ? 0 : me, fact, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER, rec};
  U rows = 0, them = 0, cursor = V(((One)0x6e630)((U)menu) + 4);
  if (kind >= WEEK_PAGE) {                          // short lists: the week or the opponent stands under them
    for (U i = 0; i < V(live + 8); i++) rows += !V(live + 0x10 + i * 0x2c + 8);
    float foot = 118 + rows * 90 + 8;
    if (kind > WEEK_PAGE && rows && foot < 640) p.foot = foot;
    w = next_game(me, &g);
    scout_for(0);
    if (w != NONE) look_at(them = AWAY(w, g) == me ? HOME(w, g) : AWAY(w, g));
  }
  Body body = page(menu, &p), *b = &body;
  if (kind == 2) espn_mark();
  prompt(B_A, u"SELECT");
  if (((U (*)(void))0x13ec40)() > 1) prompt(B_TRIGGERS, kind ? 0 : u"CHANGE TEAM");     // several clubs in one MyNFL
  if (kind == WEEK_PAGE) prompt(B_START, TRAINED(index_of(me)) ? u"READY TO PLAY" : u"RUN THE WEEK'S TRAINING");     // its own list: 0x2ACBE0 asks first
  prompt(B_B, V(menu[2 * menu[0x100 / 4]] + 0x28) & 0x10 ? u"BACK" : u"");     // the desk doesn't listen to B (0xF3A53): its way out is QUIT
  list(b, live, cursor, words[kind], kind == WEEK_PAGE ? index_of(me) : NONE);
  if (p.foot) {
    if (kind == DAY_PAGE || kind == FOCUS_PAGE) whole_week(index_of(me), 72, b->list.x1, p.foot + 12, b->panel.y1);
    else if (them) man_to_watch(them, 72, b->list.x1, p.foot + 12, b->panel.y1);
  }
  if (b->panel.x1 > b->panel.x0) {
    U off = PHASE - 1 < 6;
    float end = b->panel.y1;
    if (kind == 1) {
      cap_block(me, 110);
      pane(272, end, 0, 0);
      needs(me, ending(304) + 44);
    } else if (kind == 0 && off) {
      pane(110, 466, 0, 0);
      steps(142);
      cap_block(me, 478);
      pane(640, end, 0, 0);
      needs(me, 676);
    } else if (kind > ESPN_PAGE) {
      w = next_game(me, &g);
      if (w != NONE) game_card(&all, w, g, u"NEXT GAME");
      else { pane(110, 344, wing_colour(me), 0); logo(me, PANE_X0 + 122, 226, 160); text(PANE_X0 + 250, 226, u"NO GAME TO PREPARE FOR", 32, 400, NOW, LEFT); }
      pane(356, end, 0, 0);
      if ((kind == DAY_PAGE && DAY < 5) || kind == FOCUS_PAGE || w == NONE) day_plan(index_of(me), 388, end);
      else if (kind == ANALYSIS_PAGE) unit_places(them, cursor, 388);
      else if (kind == REPORT_PAGE && cursor == 1) unit_places(them, NONE, 388);
      else if (kind == REPORT_PAGE && cursor == 2) best_players(388);
      else if (kind == REPORT_PAGE && cursor == 3) {
        out_list(388, 596, NICK(them), scout.out, scout.outs);
        out_list(620, end, NICK(me), hub.out, hub.outs);
      } else matchup(me, AWAY(w, g) == me ? HOME(w, g) : AWAY(w, g), 388);
    } else {
      w = kind ? last_game(me, &g) : next_game(me, &g);
      Text label = kind && w != NONE ? u"LAST GAME" : u"NEXT GAME";
      if (kind && w == NONE) w = next_game(me, &g);
      if (w != NONE) game_card(&all, w, g, label);
      else {
        Text more, what = waiting(me, &more);
        pane(110, 344, wing_colour(me), 0); logo(me, PANE_X0 + 122, 226, 160);
        text(PANE_X0 + 250, more ? 210 : 226, what, 32, 400, NOW, LEFT);
        if (more) text(PANE_X0 + 250, 250, more, 22, 400, NORMAL, LEFT);
      }
      pane(356, end, 0, 0);
      if (kind) ranking(b, &all, me, 388);
      else out_list(division(&all, me, 388) + 36, b->panel.y1, u"INJURIES", hub.out, hub.outs);
    }
  }
  page_end();
  return 1;
}

extern void boards_again(void);                    // boards.c
// Stands in the page definitions in place of 0xF3E90.
U FAST hub_page(U *menu, U msg) {
  // Opened or come back to: a trade, a signing or a release shows in the first picture, here, of the next opponent and in the draft
  // room, which has no way in but over the desk (a loaded league too).
  if (msg == 1 || msg == 3) { hub.key = scout.club = 0; boards_again(); }
  U def = V((U)menu + 8 * V((U)menu + 0x100)), kind = 0;
  while (kind < KINDS && pages[kind] != def) kind++;
  if (kind < KINDS) {
    if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); if (draw(menu, kind)) return 1; }
    if (msg == 8 && CLUB) return 1;                // the old line of buttons
  }
  return ((Pair)0xf3e90)((U)menu, msg);
}
