// MyCareer's pages (tools/mycareer_mode, tools/mycareer_home): only what they look like. Their rows, actions, buttons, saves and
// every step of a career stay MyCareer's own; each message but the drawing goes on to its handler unchanged. The pages live
// in memory that MyCareer fills when it opens and are taken over there (career_take): the disc keeps MyCareer's bytes.
#include "rest.h"
#include "../menu_look/positions.h"
#include "../menu_look/shown.h"
#include "../common/team_need.h"
typedef struct { U unused, source, hidden, disabled, data[6]; Text text; } Entry;
#define TOP(m) ((m)[2 * (m)[64]])
#define FOCUS(m) ((m)[2 * (m)[64] + 1])
#define B(a) (*(volatile unsigned char *)(a))
// Addresses of the installed MyCareer; build.py lists the names, the module puts them in.
extern unsigned char mc_state[], mc_m3[], mc_apartment[], mc_entry_menu[], mc_team_menu[], mc_club_menu[], mc_m3_progress_menu[], mc_m3_prep_menu[],
  mc_m3_draft_menu[], mc_m3_upgrade_menu[], mc_m3_settings_menu[], mc_home_classic[], mc_home_options[], mc_home_schedule[], mc_home_league[],
  mc_home_moves[], mc_home_offers[], mc_home_clubs[], mc_home_offer[], mc_home_offer_count[], mc_career_loaded[], mc_m3_fields[], mc_m3_capmask[],
  mc_mode_handler[], mc_home_handler[], mc_mode_play_row[], mc_home_play_open[], mc_home_schedule_open[], mc_mode_practice[],
  mc_home_practice_open[], mc_mode_card[], mc_m3_upgrade_open[], mc_home_moves_open[], mc_home_options_open[], mc_mode_settings_open[], mc_mode_save_menu[],
  mc_mode_sim_appearance[], mc_mode_start[], mc_home_look_open[], mc_home_classic_open[], mc_m3_back[], mc_mode_quit[], mc_mode_draft[], mc_mode_undrafted[],
  mc_mode_load[], mc_mode_prospect_toggle[], mc_m3_begin_draft[], mc_mode_team_open[], mc_mode_sign[], mc_home_trade_open[], mc_home_release_open[],
  mc_home_back[], mc_m3_upgrade_previous[], mc_m3_upgrade_next[], mc_m3_upgrade_buy[], mc_mode_settings_toggle[], mc_m3_sign_limit[];
extern const unsigned char mc_save_extension[];                // the word with the address of the save's own blocks (nfl2k5_franchise_footer)
extern U mc_primary(void), mc_mode_next_fixture(void);
static int ppr_points(unsigned, int, unsigned) __attribute__((unused));      // only its text is needed here
#include "../fantasy_leaders/points.h"
#define S(n) V((U)mc_state + (n))
#define M(n) V((U)mc_m3 + (n))
#define STAGE V(0xe576a4)                                    // 4 Senior Bowl, 5 draft, 7 preseason, 8 season, 9 playoffs
#define SEASON B(0x5151c4)
#define CLUB(i) V(0xe5786c + 4 * (i))
// The league's own table is empty until a league has begun; a new player chooses his team before that. The roster has the same teams.
static U club_or_roster(U i) {
  U root = V(0xb72918);
  return i > 31 ? 0 : CLUB(i) ? CLUB(i) : root && V(root + 0x18) >= 32 ? V(root + 0x1c) + 500 * i : 0;
}
#define NICK(t) ((Text)V((t) + 0x104))
#define RATE(p) ((int)GAME2(0x246d90, p, 0))                   // the number MyCareer's own pages show
extern void match_box(const Area *p, U week, U game, U whole);  // menu_look/schedule.c

// What needs a walk through the whole league is looked up once when the page opens, not in every picture.
static struct { Follow row, league, won; U leader, rank, page; float low, up; U tally[3]; } kept;

static W *name_of(W *at, U p) {
  const W *end = at + 40;
  if (*(Text)V(p + 16)) { at = upper(at, (Text)V(p + 16), end); *at++ = ' '; }
  return upper(at, (Text)V(p + 20), end);
}
static W *short_name(W *at, U p) {
  const W *end = at + 32;
  if (*(Text)V(p + 16)) { *at++ = *(Text)V(p + 16); *at++ = '.'; *at++ = ' '; }
  return upper(at, (Text)V(p + 20), end);
}
static W *place(W *at, U p, U n) { return put_number(put(at, position_short(B(p + 0x35))), n + 1); }
// His rank in the depth chart. The second chain holds a second starter only at the positions the game lines up twice (WR, CB, OLB, ILB,
// G, T, DT, DE); for the others it says nothing (Career Home's own rule, bench() in tools/mycareer_home/home.c).
static U first_chain(U p) { return B(p + 41) >> 2 & 7; }
static U starts(U p) { return !first_chain(p) || (0x1ec18 >> (B(p + 0x35) & 31) & 1 && !(B(p + 41) >> 5 & 7)); }
// The year (0xE576B8) and the numbers turn over when the season ends, before the first step of the offseason. Until the preseason the
// page speaks of the season just played: period 12 = the season before, 11 = this one.
#define AGO ((U)(STAGE < 7))
static int stat(U p, U what) { return (int)((float (FAST *)(U, U, U))0xcb240)(p, what, 11 + AGO); }
static W *won_lost(W *at, U won, U lost, U ties) {
  at = put_number(at, won); *at++ = '-'; at = put_number(at, lost);
  if (ties) { *at++ = '-'; at = put_number(at, ties); }
  *at = 0;
  return at;
}
// The last game a club has played: its place in the league's table, 374 = none.
static U last_of(U club) {
  U at = 374;
  for (U i = 0; i < 374; i++) { const volatile unsigned char *c = (const volatile unsigned char *)(0xe57c40 + 8 * i); if (c[0] == 3 && (c[1] == club || c[2] == club)) at = i; }
  return at;
}
// The game's own count of one week (0xC75A0 wins, 0xC7620 losses, 0xC76A0 ties), over the season's weeks. Its sums for the whole year
// (0xC7720, 0xC7750, 0xC7780) go on into the playoffs: a 13-4 team that lost in January stood as 13-5.
U FAST season_count(U team, U what) {
  U n = 0;
  for (U w = 0; w < SEASON; w++) n += GAME2(0xc75a0 + 0x80 * what, team, w);
  return n;
}
// Each of the three walks through the whole schedule with all its scores; they are asked again when the page opens and after his team's next game.
static W *record(W *at, U team) {
  U club = 0;
  while (club < 32 && CLUB(club) != team) club++;
  follow(&kept.won, team ^ last_of(club) << 12 ^ V(0xe576b4) << 23 ^ STAGE << 28);
  if (!kept.won.rested) for (U k = 0; k < 3; k++) kept.tally[k] = season_count(team, k);
  return won_lost(at, kept.tally[0], kept.tally[1], kept.tally[2]);
}
// Each of the three walks through the whole schedule, so a list of teams asks once: every other page's picture forgets it.
static unsigned char tally[32][3], tally_known;
static W *record_of(W *at, U i) {
  if (!tally_known) for (U k = 0; k < 96; k++) tally[k / 3][k % 3] = season_count(CLUB(k / 3), k % 3);
  tally_known = 1;
  return i < 32 ? won_lost(at, tally[i][0], tally[i][1], tally[i][2]) : at;
}
// MyCareer's own words with their wide gaps closed, in two parts: what stands before the colon and what behind it.
static Text parts(W *at, Text s) {
  Text value = 0;
  while (*s) {
    W c = *s++;
    if (c == 0x7f) c = ' ';
    if (c == ':' && !value) { *at++ = 0; value = at; while (*s == ' ') s++; continue; }
    if (c == ' ' && *s == ' ') continue;
    *at++ = c;
  }
  *at = 0;
  return value;
}
static U the_team(void) { return (S(24) == 3 || S(24) == 5) && S(56) < 32 ? S(2588) : 0; }
static U rows_of(U *menu, const Entry **e) { U *live = (U *)menu[67]; *e = (const Entry *)(live + 4); return live[2]; }
static U action_of(const Entry *e) {                           // what a row does: a function, or the page it opens
  const U *r = (const U *)e->source;
  return !r ? 0 : r[0] == 9 ? r[10] : r[2];
}

// One line about every row, for the box beside the lists.
static void FAST open_history(U *menu);
static void FAST open_fantasy(U *menu);
typedef struct { const void *action; const char *words; } Line;
static const Line lines[] = {
  {mc_mode_draft, "Play the season before, then wait for your name in the NFL Draft."},
  {mc_mode_undrafted, "Skip the draft and sign with any club."},
  {mc_mode_load, "Go on with a career you saved."},
  {mc_mode_prospect_toggle, "How good you are when you enter the league. A changes it."},
  {mc_mode_settings_open, "First Person Football, SuperSim, your star, the stat line and who calls the plays."},
  {mc_mode_save_menu, "Save your career."},
  {mc_mode_sim_appearance, "Simulate the next game up to your first snaps."},
  {mc_mode_start, "Put yourself first on the depth chart."},
  {mc_home_look_open, "Face, hair, helmet and equipment, whenever you like."},
  {mc_home_league, "Rosters, leaders, news and history."},
  {(void *)0x5557c0, "Every team's players."},
  {(void *)0x54a910, "The best of the league in every statistic."},
  {(void *)0x5623c0, "Trades, signings, releases and injuries of all teams."},
  {open_history, "Seasons, records, leaders, awards and the Hall of Fame."},
  {open_fantasy, "Fantasy points of this season and of the real ones since 1999."},
  {mc_mode_quit, "Leave MyCareer. The game asks first."},
  {mc_m3_begin_draft, "Go on to the NFL Draft."},
  {mc_mode_card, "Your player card: ratings, career and awards."},
  {mc_mode_play_row, "Play your team's next game."}, {mc_home_play_open, "Play your team's next game."},
  {mc_mode_practice, "Practice with your team."}, {mc_home_practice_open, "Practice with your team."},
  {mc_home_schedule_open, "Every week of your team's season."},
  {mc_m3_upgrade_open, "Spend your XP on better ratings."},
  {mc_home_moves_open, "Ask for a trade, or be released and sign where you like."},
  {mc_home_options_open, "Settings, your save, your look."},
  {mc_home_trade_open, "Teams where you would start make an offer for you."},
  {mc_home_release_open, "Your team lets you go and you sign with any team."},
  {mc_home_back, "Back to MyCareer Hub."}, {mc_m3_back, "Back to the page before."},
  {mc_mode_team_open, "Look at all 32 teams and pick one."},
  {mc_mode_sign, "Sign with the team you picked."},
};
static Text wide(W *out, const char *s) { W *at = out; while (s && *s) *at++ = (unsigned char)*s++; *at = 0; return out; }
static Text about(const Entry *e, W *out) {
  U a = action_of(e);
  if (a == (U)mc_home_play_open && (!the_team() || STAGE < 7)) return wide(out, the_team() ? "Advance the offseason." : "Sign with a team.");
  for (U i = 0; i < sizeof lines / sizeof *lines; i++) if ((U)lines[i].action == a) return wide(out, lines[i].words);
  return wide(out, 0);
}
static const char *const switches[] = {"See the game through your player's eyes.", "What happens while you are not on the field.",
  "Mark your player as a star of the league.", "Your numbers of the day in the corner of the picture.", "Who picks the play in the huddle.", "How long a quarter is, played and simulated."};
static Text line(Text s, W *out, float h, float room) {
  int n = 0, cut = 0;
  while (*s == ' ') s++;
  while (s[n] && n < 62) {
    if (s[n] == ' ') cut = n;
    out[n] = s[n]; out[n + 1] = 0;
    if (cut && text_width(out, h) > room) { n = cut; break; }
    n++;
  }
  out[n] = 0;
  return s + n;
}
float in_lines(float x, float y, float room, Text s, float h, U colour) {       // broken into lines; returns where the next would stand
  W out[64];
  while (s && *s) { s = line(s, out, h, room); text(x, y, out, h, room, colour, LEFT); y += h * 1.55f; }
  return y;
}
// The page's own rows as the game holds them, with the game's cursor. A value behind a colon stands at the right edge.
static float menu_rows(U *menu, float x0, float x1, float y, float step) {
  const Entry *e;
  U n = rows_of(menu, &e), settings = TOP(menu) == (U)mc_m3_settings_menu;
  for (U i = 0; i < n; i++) {
    if (e[i].hidden || !e[i].text) continue;
    W s[96];
    Text value = parts(s, e[i].text), name = s;
    if (settings && i == 4) { value = s; name = u"PLAY CALLING"; }                     // the one switch whose words are the value alone
    Row look = row(x0, x1, y, y + step, e[i].disabled ? ROW_DONE : ROW_COMING, i == FOCUS(menu));
    float used = value ? text(x1 - 28, y + step / 2, value, 24, (x1 - x0) * .55f, look.text, RIGHT) + 30 : 0;
    text(x0 + 32, y + step / 2, name, 26, x1 - x0 - 60 - used, value ? look.soft : look.text, LEFT);
    y += step;
  }
  return y;
}
static float pair(float x, float y, Text name, Text value) {
  x += text(x, y, name, 18, 0, OVER, LEFT) + 10;
  return x + text(x, y, value, 21, 0, NORMAL, LEFT) + 34;
}
// The week in the title is the league's, as on MyNFL's desk: after his own game the others of that week are still to come (Play Next
// Game simulates them first), and in a bye week it is that week. His next game's week stands on the game's own box.
static void now_name(W *at) {
  U s = STAGE;
  if (s >= 7 && s <= 9) week_put(at, league_week());
  else put(at, s == 4 ? u"SENIOR BOWL" : s == 5 ? u"NFL DRAFT" : u"OFFSEASON");
}

// His next game. The career's own search takes a playoff club that isn't known yet for number 0, the 49ers: on from there to a
// game he really has.
static U his_next(void) {
  U slot = mc_mode_next_fixture();
  while (slot < 374 && (PLAYOFF_GAME(slot / 17, slot % 17, 0) > 1 || !playoff_side(S(56), slot / 17, slot % 17))) slot++;
  return slot;
}
// Every page: opens it and says how far down the glass goes. A running league has the ticker at the foot, as on MyNFL's pages.
static Body begin(U *menu, Page *p, U neutral) {
  U run = !neutral && S(24) >= 3 && STAGE >= 7 && STAGE <= 9;
  if (run) p->flags |= PAGE_TICKER;
  kept.low = run ? 836 : 880;
  kept.up = kept.low - 194;                                   // above his box at the foot
  if (neutral) two_clubs[0] = two_clubs[1] = 0xff2f7bf0;        // nobody's ground; career_event takes it back
  return page(menu, p);
}

// ---- the man at the foot of the page
static void his_box(U p, U team, U early) {
  Area foot = {72, kept.up + 14, page_w - 72, kept.low}, *a = &foot;
  W role[24], left[16], *e;
  U state = early ? 2 : S(24);
  if (team && state == 3) { e = put(role, starts(p) ? u"STARTER, " : u"BACKUP, "); place(e, p, first_chain(p)); }
  else put(role, state == 2 ? u"PROSPECT" : state == 5 ? u"PRACTICE SQUAD" : u"FREE AGENT");
  Person who = {p, team, role, 0, RATE(p), u"OVERALL", position_long(B(p + 0x35))};
  Area in;
  person_box(a, &who, &in);
  float x = in.x0, y = in.y0 + (a->y1 - a->y0 < 190 ? 8 : 16);
  if (V(p) && V(V(p))) pair(x, y, u"COLLEGE", (Text)V(V(p)));
  y += 38;
  U years = V(p + 0x24) & 15;
  if (team) { put(put_number(left, years), years == 1 ? u" YEAR LEFT" : u" YEARS LEFT"); x = pair(x, y, u"CONTRACT", left); }
  pair(x, y, u"HEALTH", ((Text (FAST *)(U))0x13e4c0)(p));
  if (state >= 3) {                                           // his other number, left of the overall
    float at = a->x1 - 400;
    number(at, a->y0 + 101, (int)S(64), 46, NORMAL, MIDDLE);
    text(at, a->y1 - 29, u"XP", 18, 0, NORMAL, MIDDLE);
  }
}

// ---- his numbers and goals
typedef struct { Text name; unsigned char what, half; } Number;
static const Number passer[] = {{u"YARDS", 76, 0}, {u"TOUCHDOWNS", 64, 0}, {u"COMPLETIONS", 4, 0}, {u"INTERCEPTIONS", 22, 0}},
  runner[] = {{u"RUSHING YARDS", 80, 0}, {u"TOUCHDOWNS", 0xd6, 0}, {u"CARRIES", 3, 0}, {u"RECEIVING YARDS", 79, 0}},
  catcher[] = {{u"YARDS", 79, 0}, {u"TOUCHDOWNS", 62, 0}, {u"CATCHES", 46, 0}, {u"YARDS PER CATCH", 197, 0}},
  kicker[] = {{u"FIELD GOALS", 0, 0}, {u"EXTRA POINTS", 88, 0}}, punter[] = {{u"PUNTS", 43, 0}, {u"YARDS", 78, 0}},
  lineman[] = {{u"GAMES", 99, 0}}, defender[] = {{u"TACKLES", 50, 0}, {u"SACKS", 47, 1}, {u"INTERCEPTIONS", 23, 0}, {u"FORCED FUMBLES", 17, 0}};
static const Number *numbers_of(U pos, U *n) {
  *n = pos == 1 || pos == 2 ? 2 : pos >= 12 && pos <= 14 ? 1 : 4;
  return pos == 0 ? passer : pos == 1 ? kicker : pos == 2 ? punter : pos == 7 || pos == 8 ? runner : pos == 3 || pos == 9 ? catcher : *n == 1 ? lineman : defender;
}
static int kicks(U p, U from) { int v = 0; for (U i = 0; i < 4; i++) v += stat(p, from + i); return v; }
static int value_of(U p, const Number *n) { return n->what ? stat(p, n->what) : kicks(p, 173); }
static W *value_text(W *at, U p, const Number *n) {
  if (n->what == 197) {                                       // the game's own Yards Per Reception, with its tenth
    U v = stat(p, 46) ? (U)(((float (FAST *)(U, U, U))0xcb240)(p, 197, 11 + AGO) * 10 + .5f) : 0;
    at = put_number(at, v / 10); *at++ = '.'; return put_number(at, v % 10);
  }
  int v = value_of(p, n);
  at = put_number(at, n->half ? v / 2 : v);
  if (n->half && v & 1) at = put(at, u".5");
  if (!n->what || n->what == 88 || n->what == 4) { *at++ = '/'; at = put_number(at, !n->what ? kicks(p, 169) : stat(p, n->what == 88 ? 89 : 35)); }
  return at;
}
// 1 TOUCHDOWN, 1 CATCH: one of a kind has no S; 8/9 and 16.6 keep theirs.
static Text word_for(W *at, U p, const Number *n) {
  if (!n->what || n->what == 88 || n->what == 4 || n->what == 197 || value_of(p, n) != 1 + n->half) return n->name;
  W *e = put(at, n->name);
  e[n->what == 46 ? -2 : -1] = 0;                              // CATCHES
  return at;
}
static void season_box(const Area *a, U p) {
  U n;
  const Number *v = numbers_of(B(p + 0x35), &n);
  W s[32];
  U any = 0;
  for (U i = 0; i < n; i++) if (value_of(p, v + i)) any = 1;
  glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
  put(put_number(s, (int)*(volatile unsigned short *)0x247ac7 + (int)V(0xe576b8) - (int)(any ? AGO : 0)), u" SEASON");      // a new man has no season before
  heading(a->x0 + 24, a->x1 - 24, a->y0 + 30, s);
  float w = (a->x1 - a->x0) / 2, y = a->y0 + (n > 2 ? 78 : 122);
  for (U i = 0; i < n; i++) {
    float x = a->x0 + 26 + (i & 1) * w, m = y + (i >> 1) * 88;
    value_text(s, p, v + i);
    text(x, m, s, i ? 34 : 42, w - 40, i ? NORMAL : NOW, LEFT);
    text(x, m + 38, word_for(s, p, v + i), 18, w - 40, OVER, LEFT);
  }
}
// Who stands between him and the job. MyCareer's team keeps the depth chart it has (the game sorts only the teams it runs itself), so
// a rating alone moves nobody: the starter with the lowest rating is the one to pass, or for a starter the best man behind him.
static U rival(U team, U p) {
  U lead = starts(p), found = 0;
  for (U i = 0; i < B(team + 0x11c) && i < 65; i++) {
    U q = V(team + 4 * i);
    if (!q || q == p || B(q + 0x35) != B(p + 0x35) || starts(q) == lead) continue;
    if (!found || (lead ? RATE(q) > RATE(found) : RATE(q) < RATE(found))) found = q;
  }
  return found;
}
// The number a player at his position leads the league in: interceptions in the secondary, sacks on the line, tackles for linebackers.
static const Number *aim(U pos) {
  U n;
  return numbers_of(pos, &n) + (pos >= 4 && pos <= 6 ? 2 : pos > 14 ? 1 : 0);
}
static void league_lookup(U p, const Number *n) {                  // the whole league, whatever the others play
  U kick = B(p + 0x35) == 1 || B(p + 0x35) == 2;
  int mine = value_of(p, n), top = mine;
  kept.leader = p; kept.rank = 1;
  for (U t = 0; t < 32; t++) {
    U team = CLUB(t);
    if (team) for (U i = 0; i < B(team + 0x11c); i++) {
      U q = V(team + 4 * i);
      if (!q || q == p || (kick ? B(q + 0x35) != B(p + 0x35) : B(q + 0x35) - 12u < 3 || B(q + 0x35) - 1u < 2)) continue;
      int v = value_of(q, n);
      if (v > mine) kept.rank++;
      if (v > top) { top = v; kept.leader = q; }
    }
  }
}
static int cost(int v) { return v < 70 ? 10 : v < 80 ? 15 : v < 90 ? 25 : v < 95 ? 40 : v < 99 ? 60 : 0; }
static int cap(U i) { U m = V((U)mc_m3_capmask + 4 * i); return m >> 31 ? (m >> B((U)mc_state + 149) & 1 ? 99 : 75) : 90; }
static int price(U p, U i) { int v = B(p + B((U)mc_m3_fields + i)); return v < cap(i) ? cost(v) : 0; }      // of one point more, 0 = none to be had
static Text rating_word(U i) {                                   // as on the player card; i = place in MyCareer's own list
  static const Text name[] = {u"SPEED", u"AGILITY", u"ARM STRENGTH", u"STAMINA", u"KICK POWER", u"DURABILITY", u"STRENGTH", u"JUMPING", u"COVERAGE",
    u"ROUTE RUNNING", u"TACKLE", u"BREAK TACKLE", u"ACCURACY", u"READ COVERAGE", u"CATCH", u"RUN BLOCK", u"PASS BLOCK", u"BALL SECURITY", u"PASS RUSH",
    u"RUN DEFENSE", u"KICK ACCURACY", 0, u"LEADERSHIP", 0, u"COMPOSURE", 0, u"CONSISTENCY", u"AGGRESSIVENESS"};
  U at = B((U)mc_m3_fields + i) - 0x36;
  return at < sizeof name / sizeof *name && name[at] ? name[at] : u"RATING";
}
static float goal(float x0, float x1, float y, Text what, Text now, Text next) {
  float used = text(x1, y, now, 24, 150, NORMAL, RIGHT);
  text(x0, y, what, 24, x1 - x0 - used - 24, NOW, LEFT);
  text(x0, y + 32, next, 19, x1 - x0, OVER, LEFT);
  return y + 78;
}
static W *ordinal(W *at, U n) {
  U ten = n / 10 % 10, one = n % 10;
  return put(put_number(at, n), ten == 1 || one > 3 || !one ? u"TH" : one == 1 ? u"ST" : one == 2 ? u"ND" : u"RD");
}
static void goals_box(const Area *a, U p, U team) {
  float x0 = a->x0 + 26, x1 = a->x1 - 24, y = a->y0 + 72;
  W s[80], t[80], *e;
  U able = 0;
  const Number *v = aim(B(p + 0x35));
  glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
  heading(a->x0 + 24, x1, a->y0 + 30, u"GOALS");
  if (team && S(24) == 3) {
    U lead = starts(p), at = first_chain(p), q = rival(team, p);
    if (!q) put(t, lead ? u"NOBODY IS BEHIND YOU" : u"START MyPlayer PUTS YOU FIRST");
    else if (!lead && RATE(p) > RATE(q)) { e = put(t, u"YOU ARE BETTER THAN "); e = short_name(e, q); *e++ = ','; *e++ = ' '; put_number(e, RATE(q)); }
    else { e = put(short_name(t, q), lead ? u" IS BEHIND YOU, " : u" HAS IT NOW, "); put_number(e, RATE(q)); }
    place(s, p, at);
    y = goal(x0, x1, y, lead ? u"KEEP YOUR STARTING JOB" : u"WIN A STARTING JOB", s, t);
  } else y = goal(x0, x1, y, u"WIN A STARTING JOB", u"", u"FIRST YOU NEED A TEAM");
  int mine = value_of(p, v), best;
  if (B(p + 0x35) >= 12 && B(p + 0x35) <= 14) y = goal(x0, x1, y, u"PLAY EVERY GAME", u"", u"THE LINE HAS NO NUMBERS OF ITS OWN");
  else {
    follow(&kept.league, p ^ mine * 31 ^ V(0xe576b4) << 20 ^ STAGE << 27 ^ B(p + 0x35) << 10 ^ 1);
    if (!kept.league.rested) league_lookup(p, v);
    best = value_of(kept.leader, v);
    put(put(s, u"LEAD THE NFL IN "), v->name);
    if (!best) put(t, AGO ? u"THE NEXT SEASON DECIDES" : u"NO NUMBERS YET THIS SEASON");
    else if (kept.leader == p) put(t, AGO ? u"NOBODY HAD MORE LAST SEASON" : u"NOBODY HAS MORE THAN YOU");
    else { e = put(short_name(t, kept.leader), AGO ? u" LED LAST SEASON WITH " : u" LEADS WITH "); value_text(e, kept.leader, v); }
    W r[12];
    if (mine) ordinal(r, kept.rank); else *r = 0;
    y = goal(x0, x1, y, s, r, t);
  }
  int xp = (int)S(64), least = 0;
  for (U i = 0; i < 25; i++) { int c = price(p, i); if (c && (!least || c < least)) least = c; if (c && c <= xp) able++; }
  put(put_number(s, xp), u" XP");
  if (!least) put(t, u"EVERY RATING IS AT ITS TOP");
  else if (able) put(put_number(t, (int)able), u" OF 25 RATINGS CAN GO UP NOW");
  else put(put_number(t, least - xp), u" MORE XP FOR THE NEXT POINT");
  goal(x0, x1, y, u"RAISE YOUR RATINGS", s, t);
}
// His fantasy points of that game, in fiftieths. They are counted when the game is booked and kept in the save beside its box score
// (nfl2k5_history, block 6): +9 = 1 kept, he played; +10 his place among the players; +12 the points. No line for anybody else.
#define NO_POINTS (-32768)
static int game_points(U week, U slot) {
  U p = mc_primary(), word = (U)mc_save_extension;                // 0 on a disc whose saves keep no history
  __asm__("" : "+r"(word));
  U body = word ? V(word) : 0, off = body >= 0x10000 && body < 0x8000000 && !(body & 3) && V(body) == 0x58354b32 && V(body + 4) == 0x31444e54 ? V(body + 0x94) : 0;
  if (!p || off < 0x200 || (V(body + 0x90) & 0x1ffffff) != 0x1010006 || off + V(body + 0x98) > V(body + 12)) return NO_POINTS;
  if (B(p + 0x35) > 9 || !(1 << B(p + 0x35) & (1 << 0 | 1 << 3 | 1 << 7 | 1 << 8 | 1 << 9))) return NO_POINTS;      // QB, WR, RB, FB, TE
  const volatile unsigned char *b = (const volatile unsigned char *)(body + off), *g = b + 16;
  if (*(const volatile unsigned short *)b != *(volatile unsigned short *)0x247ac7 + V(0xe576b8) - AGO) return NO_POINTS;      // last season's stay until the first new game
  for (U i = 0; i < b[2] && i < 24; i++, g += 512)
    if (g[0] == week && g[1] == slot && g[9] == 1 && *(const volatile unsigned short *)(g + 10) == S(28)) return *(const volatile short *)(g + 12);
  return NO_POINTS;
}
// The last game his club has played, from the league's own table, as one line; his fantasy points under it.
static void last_game(const Area *a, U club) {
  const volatile unsigned char *c;
  U at = last_of(club);
  W s[64], *e;
  glass(a->x0, a->y0, a->x1, a->y1, 0, 0);
  int points = at < 374 ? game_points(at / 17, at % 17) : NO_POINTS;
  float m = (a->y0 + a->y1) / 2 - (points != NO_POINTS ? 16 : 0), x = a->x0 + 26;
  if (points != NO_POINTS) {
    *ppr_text(s, points) = 0;
    float w = text(x, m + 34, s, 24, 0, NOW, LEFT) + 12;
    text(x + w, m + 34, u"FANTASY PTS", 18, 0, OVER, LEFT);
  }
  x += text(x, m, u"LAST GAME", 18, 0, OVER, LEFT) + 20;
  if (at == 374) { text(x, m, u"NONE YET", 22, 0, NORMAL, LEFT); return; }
  c = (const volatile unsigned char *)(0xe57c40 + 8 * at);
  int h = (int)GAME2(0xc5110, at / 17, at % 17), v = (int)GAME2(0xc5150, at / 17, at % 17), home = c[1] == club, mine = home ? h : v, his = home ? v : h;
  U other = CLUB(home ? c[2] : c[1]);
  e = put(s, mine > his ? u"WON " : mine < his ? u"LOST " : u"TIED ");
  e = put_number(e, mine); *e++ = '-'; e = put_number(e, his);
  x += text(x, m, s, 24, 0, NOW, LEFT) + 14;
  x += text(x, m, home ? u"VS" : week_between(at / 17), 18, 0, OVER, LEFT) + 18;
  logo(other, (x + a->x1 - 14) / 2, (a->y0 + a->y1) / 2, 66);                    // no room for the longest names beside a two-digit score: the logo says it
}

static Page plain(U *menu, U team, Text sub, Text fact, W *title) {
  if (TOP(menu) == (U)mc_home_options) put(title, u"SETTINGS + SAVE"); else parts(title, (Text)V(TOP(menu)));
  return (Page){title, team, fact, 0, PAGE_OWN_LIST | PAGE_OWN_SIDE | PAGE_STRIP, sub, 0, 0};
}
#define LIST_X1 532.f
#define MID_X0 548.f
#define MID_X1 1074.f
#define RIGHT_X0 1090.f
#define FAR (page_w - 72)

static void career_home(U *menu) {
  U p = mc_primary(), team = the_team(), slot = his_next();
  const Entry *e;
  U n = rows_of(menu, &e), at = FOCUS(menu);
  W title[40], sub[64], now[32], about_it[96], *w;
  now_name(now);
  if (team) { w = upper(sub, NICK(team), sub + 40); *w++ = ' '; *w++ = ' '; record(week_record(w), team); } else put(sub, u"NO TEAM");
  Page pg = plain(menu, team, sub, now, title);
  pg.flags &= ~PAGE_STRIP;
  begin(menu, &pg, 0);
  glass(72, 110, LIST_X1, kept.up, 0, 0);
  float y = menu_rows(menu, 72, LIST_X1, 118, 51);          // the three lines of help under them must fit
  rule(96, LIST_X1 - 24, y + 14);
  if (at < n) in_lines(104, y + 38, LIST_X1 - 72 - 60, !at && team && slot < 374 && slot / 17 > league_week() ? u"THIS WEEK'S OTHER GAMES ARE SIMULATED FIRST." : about(e + at, about_it), 20, NORMAL);
  if (p) {
    Area season = {MID_X0, 110, MID_X1, 344}, goals = {MID_X0, 356, MID_X1, kept.up};
    season_box(&season, p);
    goals_box(&goals, p, team);
    his_box(p, team, 0);
  } else {
    Area none = {MID_X0, 110, MID_X1, kept.up};
    glass(none.x0, none.y0, none.x1, none.y1, 0, 0);
    empty(&none, u"YOU HAVE NO TEAM YET");
  }
  Area next = {RIGHT_X0, 110, FAR, 540}, last = {RIGHT_X0, 552, FAR, kept.up};
  if (slot < 374) match_box(&next, slot / 17, slot % 17, 0);
  else {
    glass(next.x0, next.y0, next.x1, next.y1, team ? wing_colour(team) : 0, 0);
    if (team) logo(team, (next.x0 + next.x1) / 2, 280, 220); else shield((next.x0 + next.x1) / 2, 280, 200);
    text((next.x0 + next.x1) / 2, 450, u"NO GAME SCHEDULED", 28, 0, NOW, MIDDLE);
    text((next.x0 + next.x1) / 2, 492, !team ? u"PLAY NEXT GAME LETS YOU SIGN" : STAGE < 7 ? u"PLAY NEXT GAME ADVANCES THE OFFSEASON" : u"PLAY NEXT GAME ADVANCES TO THE NEXT WEEK", 19, next.x1 - next.x0 - 50, NORMAL, MIDDLE);
  }
  last_game(&last, team ? S(56) : 99);
  prompt(B_A, u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- the rows of our own. MyCareer's tables stay as they are; the page records in memory are pointed at these.
typedef struct { U kind; Text text; const void *page; U no[7]; const void *action; U end[2]; } Source;      // kind 0 opens a page, 9 calls, 3 ends
#define CALLS(words, what) {9, words, 0, {0}, what, {0}}
#define OPENS(words, what) {0, words, (const void *)(what), {0}, 0, {0}}
#define LAST {3, 0, 0, {0}, 0, {0}}
static const Source home_rows[] = {CALLS(u"PLAY NEXT GAME", mc_home_play_open), CALLS(u"SCHEDULE", mc_home_schedule_open), CALLS(u"PRACTICE", mc_home_practice_open),
  CALLS(u"MyPlayer", mc_mode_card), CALLS(u"UPGRADES", mc_m3_upgrade_open), CALLS(u"TRADE + RELEASE", mc_home_moves_open),
  OPENS(u"AROUND THE LEAGUE", mc_home_league), CALLS(u"SETTINGS + SAVE", mc_home_options_open), LAST};
static const Source option_rows[] = {CALLS(u"SETTINGS", mc_mode_settings_open), CALLS(u"SAVE", mc_mode_save_menu), CALLS(u"SIM TO NEXT APPEARANCE", mc_mode_sim_appearance),
  CALLS(u"START MyPlayer", mc_mode_start), CALLS(u"CHANGE HIS LOOK", mc_home_look_open), CALLS(u"QUIT TO MENU", mc_mode_quit), LAST};
// The league's pages. The last two belong to options of their own: they are found in ESPN.com's rows, and without them there is no row.
static U same(Text a, const char *b) {                         // the letters alone: the menus set their gaps differently
  for (;;) {
    while (*a == ' ') a++;
    while (*b == ' ') b++;
    if (!*a || !*b) return !*a && !*b;
    if ((*a >= 'a' && *a <= 'z' ? *a - 32 : *a) != *b) return 0;
    a++; b++;
  }
}
static U espn_page(const char *name) {
  const Source *e = (const Source *)V(0x525674);
  for (U i = 0; i < 24 && e[i].kind != 3; i++) if (!e[i].kind && e[i].text && same(e[i].text, name)) return (U)e[i].page;
  return 0;
}
static void espn_open(U *menu, const char *name) {
  U page_ = espn_page(name);
  if (page_) ((void (FAST *)(U *, U))0x6e390)(menu, page_);
}
static void FAST open_history(U *menu) { espn_open(menu, "TEAM HISTORY"); }
static void FAST open_fantasy(U *menu) { espn_open(menu, "FANTASY LEADERS"); }
#define THREE OPENS(u"TEAM ROSTERS", 0x5557c0), OPENS(u"LEAGUE LEADERS", 0x54a910), OPENS(u"TRANSACTIONS", 0x5623c0)
#define PAST CALLS(u"LEAGUE HISTORY", open_history)
#define FANS CALLS(u"FANTASY LEADERS", open_fantasy)
static const Source league_rows[4][6] = {{THREE, LAST}, {THREE, PAST, LAST}, {THREE, FANS, LAST}, {THREE, PAST, FANS, LAST}};

// ---- the season
#define WEEKS (SEASON + 4u > 22 ? 22 : SEASON + 4u)
// As many weeks as the league has games for: four in the preseason, the rounds of the playoffs once they are drawn.
static U weeks_known(void) {
  U n = 1;
  for (U r = 0; r < WEEKS; r++) if (B(0xe57c40 + 136 * r) != 7) n = r + 1;
  return n;
}
static void season_schedule(U *menu) {
  U team = the_team(), club = S(56), n = weeks_known(), at = FOCUS(menu), slot = his_next(), next = slot < 374 ? slot / 17 : 99, dates = 0, results = 0;
  W title[40], sub[64], s[48], *w;
  if (team) { w = upper(sub, NICK(team), sub + 40); *w++ = ' '; *w++ = ' '; record(week_record(w), team); } else put(sub, u"NO TEAM");
  now_name(s);
  Page pg = plain(menu, team, sub, s, title);
  pg.flags = PAGE_SIDE | PAGE_OWN_SIDE | PAGE_STRIP;
  Body b = begin(menu, &pg, 0);
  float edge = b.list.x1 - 24, wide = b.list.x1, y = 154;
  Text none = 0;                                                  // why the chosen row has no game
  U fit = (U)((b.list.y1 - 154) / 48), first = n <= fit || at <= fit / 2 ? 0 : at - fit / 2, game = 374, year = 0, month = 0;
  if (n > fit && first > n - fit) first = n - fit;
  text(96, 130, u"WEEK", 18, 0, OVER, LEFT);
  text(320, 130, u"OPPONENT", 18, 0, OVER, LEFT);
  for (U r = 0; r < n; r++) {
    const volatile unsigned char *c = (const volatile unsigned char *)(0xe57c40 + 136 * r), *f = 0;
    U games = 0, g = 0;
    for (U k = 0; k < 17 && c[0] != 7; k++, c += 8) { games++; if (club < 32 && playoff_side(club, r, k)) { f = c; g = k; } }
    if (f) { if (f[5]) year = 2000 + f[5]; else if (f[3] < month) year++; month = f[3]; if (r == at) game = r * 17 + g; }
    if (r < first || r >= first + fit) continue;
    U on = r == at, played = f && f[0] == 3;
    float m = y + 24;
    Row look = row(72, wide, y, y + 48, r == next ? ROW_NEXT : played || (!f && games && r < next) ? ROW_DONE : ROW_COMING, on);
    if (week_round(r)) week_put(s, r); else week_short(s, r);
    text(96, m, s, r >= SEASON ? 20 : 24, 170, on ? INK : r == next ? NOW : look.soft, LEFT);
    y += 48;
    if (!f) {
      Text why = !games ? u"TO BE DECIDED" : STAGE == 7 ? u"NO GAME" : r < SEASON ? u"BYE WEEK" : club < 32 ? playoff_row(club, r) : u"NO GAME";
      text(320, m, why, 22, 0, on ? INK : look.soft, LEFT);
      if (r == at) none = why;
      continue;
    }
    U home = playoff_side(club, r, g) == 1, other = CLUB(home ? f[2] : f[1]), open = !PLAYOFF_KNOWN(r, g, home);      // open = nobody knows the opponent yet
    if (open) text(320, m, playoff_unknown(r, g, home), 22, 330, look.text, LEFT);
    else {
    if (on) plate(312, y - 43, 364, y - 5, 4, 0xff111316);
    (look.faded ? logo_faded : logo)(other, 338, m, 34);
    text(378, m, home ? u"VS" : week_between(r), 18, 0, look.soft, LEFT);
    text(424, m, NICK(other), 24, 230, look.text, LEFT);
    }
    if (played) {
      int h = (int)GAME2(0xc5110, r, g), v = (int)GAME2(0xc5150, r, g), mine = home ? h : v, his = home ? v : h;
      w = put_number(s, mine); *w++ = '-'; put_number(w, his);
      text(edge, m, s, 24, 0, look.text, RIGHT);
      text(edge - 124, m, mine > his ? u"W" : mine < his ? u"L" : u"T", 24, 0, on ? INK : mine > his ? NORMAL : DONE, MIDDLE);
      results = 1;
    } else {
      w = f[3] - 1u < 12 ? put(s, (Text)V(0xac6084 + 4 * f[3])) : s;
      *w++ = ' '; w = put_number(w, f[4]);
      if (f[6]) { *w++ = ' '; *w++ = ' '; w = put_number(w, f[6]); *w++ = ':'; if (f[7] < 10) *w++ = '0'; put_number(w, f[7]); }
      text(edge, m, s, 22, 200, look.text, RIGHT);
      dates = 1;
    }
  }
  (void)year;
  if (STAGE == 7 && n < 8) text(96, y + 34, u"THE REGULAR SEASON IS SET AFTER THE PRESEASON", 19, wide - 130, OVER, LEFT);
  text(edge, 130, !results ? u"DATE" : dates ? u"DATE / RESULT" : u"RESULT", 18, 0, OVER, RIGHT);
  heads_line(72, wide, 148);
  if (game < 374) match_box(&b.panel, game / 17, game % 17, 2);
  else {
    glass(b.panel.x0, b.panel.y0, b.panel.x1, b.panel.y1, 0, 0);
    float mid = (b.panel.x0 + b.panel.x1) / 2;
    if (team) logo(team, mid, 380, 220);
    text(mid, 540, B(0xe57c40 + 136 * at) == 7 ? u"NOT DECIDED YET" : none && at >= SEASON && STAGE != 7 ? none : u"NO GAME THIS WEEK", 28, 0, NOW, MIDDLE);
  }
  more_rows(&b, first, n - first > fit ? n - first - fit : 0);
  prompt(B_A, u"");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- plain lists with what the row does beside them
static void say_box(float x0, float x1, float y0, float y1, U team, Text head, Text s) {
  float mid = (x0 + x1) / 2;
  glass(x0, y0, x1, y1, team ? wing_colour(team) : 0xff2f7bf0, 0);
  W h[64];
  parts(h, head);
  heading(x0 + 32, x1 - 32, y0 + 46, h);
  float y = in_lines(x0 + 32, y0 + 104, x1 - x0 - 70, s, 28, NOW), high = y1 - y - 30;
  if (high > 300) high = 300;
  if (high > 90) { if (team) logo(team, mid, (y + y1) / 2 - 8, high * .85f); else shield(mid, (y + y1) / 2 - 8, high * .85f); }
}
static void career_list(U *menu) {
  U p = mc_primary(), team = p ? the_team() : 0, at = FOCUS(menu), settings = TOP(menu) == (U)mc_m3_settings_menu;
  const Entry *e;
  U n = rows_of(menu, &e);
  W title[40], now[32];
  now_name(now);
  U start = TOP(menu) == (U)mc_entry_menu;
  if (start) team = 0;
  Page pg = plain(menu, team, p ? 0 : u"ONE PLAYER, ONE CAREER", p && !start ? now : 0, title);
  pg.flags &= ~PAGE_STRIP;
  begin(menu, &pg, start);
  float step = n > 8 ? 46 : 62, end = 126 + n * step, foot = p ? kept.up : kept.low, edge = settings ? 900 : 760;
  if (end < foot) end = p ? foot : end < 480 ? 480 : end;
  if (end > foot) end = foot;
  glass(72, 110, edge, end, 0, 0);
  menu_rows(menu, 72, edge, 118, step);
  W head[96], s[96];
  if (at < n && settings && at < 6) wide(s, switches[at]); else if (at < n) about(e + at, s);
  if (at < n) {
    if (settings && at == 4) put(head, u"PLAY CALLING"); else parts(head, e[at].text);
    say_box(edge + 16, FAR, 110, end, team, head, s);
  }
  if (p) his_box(p, team, start);
  prompt(B_A, settings && at < 5 ? u"CHANGE" : start && at == 4 ? u"CHANGE" : u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
}

static float fact(float x0, float x1, float y, Text what, Text now) {
  text(x0, y, what, 20, 0, OVER, LEFT);
  text(x1, y, now, 24, (x1 - x0) * .7f, NOW, RIGHT);
  rule(x0, x1, y + 29);
  return y + 58;
}
// ---- upgrades: every rating, the ones his position lives on first; the pad moves through them, A buys a point
static U sorted(U p, unsigned char *out) {                     // MyCareer's 25 fields in our order; returns how many are his position's
  static const unsigned char field[] = {0x36, 0x37, 0x3d, 0x44, 0x3c, 0x42, 0x38, 0x3a, 0x4a, 0x39, 0x47, 0x3b, 0x41, 0x43, 0x3f, 0x45, 0x46, 0x40, 0x48, 0x49,
    0x3e, 0x4e, 0x50, 0x4c, 0x4d, 0x4b, 0x51};                // what the player card's functions read, 0xE4E20 on, 0x60 bytes each
  U n = 0, used = 0, own;
  for (U i = 0; i < 12; i++) {                                // the player card's own twelve for a position, best first (0x4F55B8)
    U at = (V(0x4f55b8 + 4 * (B(p + 0x35) * 12 + i)) - 0xe4e20) / 0x60;
    if (at < sizeof field) for (U k = 0; k < 25; k++) if (B((U)mc_m3_fields + k) == field[at] && !(used >> k & 1)) { used |= 1u << k; out[n++] = k; }
  }
  own = n;
  for (U k = 0; k < 25; k++) if (!(used >> k & 1)) out[n++] = k;
  return own;
}
static void choose(U *menu, U to) {                            // by MyCareer's own step: NEXT ATTRIBUTE until it is there
  for (U i = 0; i < 25 && M(72) != to; i++) ((void (FAST *)(U *))(U)mc_m3_upgrade_next)(menu);
}
static void upgrade_pad(U *menu) {
  U p = mc_primary(), keys = 0, at = 0;
  if (!p) return;
  for (U pad = 0; pad < 8; pad++) if (GAME2(0x709b0, pad, 0)) keys |= ((U (FAST *)(U *, U, U))0xf3780)(menu, pad, 0);
  U down = keys & 0x2001000, up = keys & 0x1002000, side = keys & 0xc00c000;
  if (!(down || up || side)) return;
  unsigned char list[25];
  U own = sorted(p, list);
  while (at < 24 && list[at] != M(72)) at++;
  U right = at >= own, first = right ? own : 0, n = right ? 25 - own : own, i = at - first;
  if (side) { U m = 25 - n; at = (right ? 0 : own) + (i < m ? i : m - 1); ((void (FAST *)(U))0x14d390)(0xe6bb80); }
  else at = first + (down ? i + 1 < n ? i + 1 : 0 : i ? i - 1 : n - 1);     // the game's own step makes the sound for up and down
  choose(menu, list[at]);
}
static void upgrades(U *menu) {
  U p = mc_primary(), team = the_team(), sel = M(72);
  W title[40], s[64], xp[24], *w;
  put(put_number(xp, (int)S(64)), u" XP");
  if (p) name_of(s, p); else *s = 0;
  Page pg = plain(menu, team, p ? s : 0, xp, title);
  pg.flags &= ~PAGE_STRIP;
  begin(menu, &pg, 0);
  int have = (int)S(64), can = 0;
  glass(72, 110, 500, kept.low, team ? wing_colour(team) : 0, 0);
  if (p && sel < 25) {
    int v = B(p + B((U)mc_m3_fields + sel)), c = price(p, sel), top = cap(sel);
    float mid = 286;
    can = c && have >= c && S(24) == 3;
    text(mid, 170, rating_word(sel), 34, 380, NOW, MIDDLE);
    if (c) {
      number(mid - 44, 280, v, 84, NORMAL, RIGHT);
      arrow(mid, 280, 1, 0, NOW);
      number(mid + 44, 280, v + 1, 84, NOW, LEFT);
    } else number(mid, 280, v, 84, NOW, MIDDLE);
    fill(110, 366, 462, 380, 0xff2a2d33, 0xff2a2d33);
    fill(110, 366, 110 + 3.52f * v, 380, NORMAL, NORMAL);
    fill(110 + 3.52f * top - 2, 357, 110 + 3.52f * top + 2, 389, ESPN_RED, ESPN_RED);
    put_number(put(s, u"XP CAN RAISE IT UP TO "), top);
    text(mid, 416, s, 19, 380, OVER, MIDDLE);
    if (c) put(put_number(s, c), u" XP"); else put(s, u"DONE");
    float y = fact(110, 462, 476, u"ONE POINT", s);
    y = fact(110, 462, y, u"YOU HAVE", xp);
    put_number(s, RATE(p));
    fact(110, 462, y, u"OVERALL", s);
    if (c && !can) put(put_number(s, c - have), u" MORE XP NEEDED"); else put(s, c ? u"READY TO BUY" : u"NOTHING MORE TO BUY HERE");
    text(mid, 662, s, 22, 380, can ? NOW : NORMAL, MIDDLE);
    if (team) logo(team, mid, (684 + kept.low) / 2, 110);
  }
  glass(516, 110, FAR, kept.low, 0, 0);
  if (p) {
    unsigned char list[25];
    U own = sorted(p, list);
    put(put(s, position_long(B(p + 0x35))), u" RATINGS");
    heading(540, 1050, 140, s);
    heading(1096, FAR - 24, 140, u"OTHER RATINGS");
    for (U n = 0; n < 25; n++) {
      U i = list[n], other = n >= own, on = i == sel;
      float x0 = 524 + other * 556.f, x1 = x0 + 540, y = 166 + (other ? n - own : n) * 47, m = y + 23.5f;
      int v = B(p + B((U)mc_m3_fields + i)), top = cap(i), c = price(p, i);
      Row look = row(x0, x1, y, y + 47, other ? ROW_DONE : ROW_COMING, on);
      text(x0 + 24, m, rating_word(i), 21, 208, look.text, LEFT);
      number(x0 + 298, m, v, 25, look.text, RIGHT);
      fill(x0 + 318, m - 5, x0 + 426, m + 5, on ? 0x30000000 : 0xff2a2d33, on ? 0x30000000 : 0xff2a2d33);
      fill(x0 + 318, m - 5, x0 + 318 + 1.08f * v, m + 5, look.soft, look.soft);
      fill(x0 + 318 + 1.08f * top - 1, m - 8, x0 + 318 + 1.08f * top + 1, m + 8, ESPN_RED, ESPN_RED);
      if (c) { w = put_number(s, c); put(w, u" XP"); } else put(s, u"TOP");
      text(x1 - 22, m, s, 20, 0, c && c <= have && !on ? NOW : look.soft, RIGHT);
    }
  }
  prompt(B_A, can ? u"BUY ONE POINT" : u"");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- teams: which one, and what he would find there
static U pool(U p) { U k = B(p + 0x35); return k < 17 ? TN_POOL[k] : 16; }
static U rivals(U team, U p, U *best) {                        // men at his position who are better; *best = the best of all but him
  U n = 0;
  int mine = RATE(p), top = -1;
  *best = 0;
  for (U i = 0; i < B(team + 0x11c) && i < 65; i++) {
    U q = V(team + 4 * i);
    if (!q || q == p || pool(q) != pool(p) || !tn_present((const unsigned char *)q)) continue;
    int v = RATE(q);
    if (v >= mine) n++;
    if (v > top) { top = v; *best = q; }
  }
  return n;
}
static U limit_of(U team) { U v; __asm__ volatile("call mc_m3_sign_limit" : "=a"(v) : "a"(team) : "ecx", "edx", "memory", "cc"); return v; }
static W *rated(W *at, U q) { at = put(at, position_short(B(q + 0x35))); *at++ = ' '; at = short_name(at, q); *at++ = ','; *at++ = ' '; return put_number(at, RATE(q)); }
static float team_head(const Area *a, U team) {
  W s[64], *w;
  float mid = (a->x0 + a->x1) / 2;
  glass(a->x0, a->y0, a->x1, a->y1, wing_colour(team), 0);
  logo(team, a->x0 + 150, a->y0 + 116, 190);
  w = upper(s, (Text)V(team + 0x138), s + 30);
  text(a->x0 + 280, a->y0 + 70, s, 24, a->x1 - a->x0 - 310, NORMAL, LEFT);
  text(a->x0 + 280, a->y0 + 116, NICK(team), 44, a->x1 - a->x0 - 310, NOW, LEFT);
  if (!S(2676)) {                                              // a new player chooses before the league begins: no record yet
    w = put(s, u"RECORD ");
    record(w, team);
    text(a->x0 + 280, a->y0 + 164, s, 22, 0, NORMAL, LEFT);
  }
  (void)mid;
  return a->y0 + 262;
}
static void there(W *s, U team, U p, U *better) {               // his place on that team's chart: his own team's is the real one
  U best, n = team == S(2588) ? first_chain(p) : rivals(team, p, &best), first = team == S(2588) ? starts(p) : n < TN_SEATS[pool(p)];
  place(put(s, first ? u"STARTER, " : u"BACKUP, "), p, n);
  *better = n;
}
static W *pick_text(W *at, U pick, U from) {
  U other = pick >> 6 & 63;
  if (STAGE >= 7) at = put_number(at, (int)*(volatile unsigned short *)0x247ac7 + (int)V(0xe576b8) + 1 + (int)(pick >> 12)); else at = put(at, u"FUTURE");
  at = put_number(put(at, u" ROUND "), pick & 63);
  at = put(at, u" PICK");
  if (other != from && other < 32) { at = put(at, u" ("); at = upper(at, NICK(CLUB(other)), at + 30); *at++ = ')'; *at = 0; }
  return at;
}
// The players at his position there with him among them: where he would stand, best first. On his own team it is the depth
// chart as it is, with its own numbers and the injured on it.
static int order(U q, U p, U own) { return own ? 7 - (int)first_chain(q) : 2 * RATE(q) - (q == p); }
static float ladder(float x0, float x1, float y, float y1, U team, U p) {
  U man[16], n = 0, count = 0, own = team == S(2588);
  W s[64];
  for (U i = 0; i < B(team + 0x11c) + 1u && i < 66; i++) {
    U q = i ? V(team + 4 * (i - 1)) : p;
    if (!q || (i && q == p) || (own ? B(q + 0x35) != B(p + 0x35) : pool(q) != pool(p) || (i && !tn_present((const unsigned char *)q)))) continue;
    int v = order(q, p, own);
    U k = count < 16 ? count++ : 15;
    for (; k && order(man[k - 1], p, own) < v; k--) man[k] = man[k - 1];
    man[k] = q;
  }
  if (y1 - y < 130) return y;
  heading(x0, x1, y + 8, position_many(B(p + 0x35)));
  y += 34;
  U fit = (U)((y1 - 14 - y) / 46), first = 0, at = 0;
  for (; at < count && man[at] != p; at++) ;
  if (fit > count) fit = count;
  if (at >= fit) first = at + 1 - fit;
  for (n = first; n < first + fit; n++, y += 46) {
    U q = man[n], him = q == p;
    float m = y + 23;
    if (him) plate(x0 - 6, y + 3, x1 + 8, y + 43, 5, 0xff3a3d43);
    number(x0 + 42, m, own ? (int)first_chain(q) + 1 : (int)n + 1, 22, him ? NOW : OVER, RIGHT);
    name_of(s, q);
    text(x0 + 66, m, s, 23, 460, him ? NOW : NORMAL, LEFT);
    if (him) text(x1 - 90, m, u"YOU", 20, 0, NOW, RIGHT);
    else if (own && V(q + 0x20) >> 31) text(x1 - 90, m, u"OUT", 20, 0, 0xffff5a5a, RIGHT);
    number(x1 - 6, m, RATE(q), 26, him ? NOW : NORMAL, RIGHT);
  }
  return y;
}
// All 32 teams (Choose Your Club, Choose team), or the few that make an offer.
static void teams(U *menu) {
  U p = S(2676) ? S(2676) : mc_primary(), page_ = TOP(menu), offers = page_ == (U)mc_home_offers, at = FOCUS(menu), better, best;
  const Entry *e;
  U n = rows_of(menu, &e), own = the_team();
  W title[40], s[96], *w;
  Page pg = plain(menu, own, offers ? u"TEAMS WHERE YOU WOULD START" : u"ALL 32 TEAMS", 0, title);
  pg.edge = 700;
  if (!offers) pg.title = u"CHOOSE YOUR TEAM";
  pg.flags = PAGE_STRIP | PAGE_OWN_SIDE;
  Body b = begin(menu, &pg, 0);
  float step = 50, y = b.list.y0 + 8, x0 = 730, x1 = FAR - 32;
  U fit = (U)((b.list.y1 - y) / step), first = n <= fit || at <= fit / 2 ? 0 : at - fit / 2;
  if (n > fit && first > n - fit) first = n - fit;
  for (U i = first; i < n && i < first + fit; i++, y += step) {
    U which = !offers ? i : i < V(mc_home_offer_count) ? V((U)mc_home_offer + 24 * i) : 32, team = club_or_roster(which);
    Row look = row(72, 700, y, y + step, ROW_COMING, i == at);
    if (team) {
      if (i == at) plate(92, y + 5, 146, y + 45, 4, 0xff111316);
      logo(team, 119, y + 25, 36);
      text(166, y + 25, NICK(team), 24, 280, look.text, LEFT);
      if (!S(2676)) { record_of(s, which); text(560, y + 25, s, 22, 0, look.soft, RIGHT); }      // no league yet, no record
      if (team == own) text(676, y + 25, u"NOW", 18, 0, look.soft, RIGHT);
    } else { parts(s, e[i].text); text(166, y + 25, s, 24, 400, look.text, LEFT); }
  }
  more_rows(&b, first, n - first > fit ? n - first - fit : 0);
  U deal = offers && at < V(mc_home_offer_count) ? (U)mc_home_offer + 24 * at : 0, team = deal ? CLUB(V(deal)) : !offers ? club_or_roster(at) : 0;
  Area side = {716, 110, FAR, kept.low};
  if (team && p) {
    y = team_head(&side, team) + 20;
    x0 += 20;
    if (!deal || team != own) {
      rivals(team, p, &best);
      if (offers || team == own) { there(s, team, p, &better); y = fact(x0, x1, y, u"DEPTH CHART", s); }
      if (team != own) { if (best) rated(s, best); else put(s, u"NOBODY"); y = fact(x0, x1, y, u"BEST AT YOUR POSITION NOW", s); }
    }
    w = put_number(s, B(team + 0x11c));
    put(w, team == own ? u", YOUR TEAM NOW" : B(team + 0x11c) >= limit_of(team) ? u", ONE IS CUT FOR YOU" : u", ROOM FOR YOU");
    if (!deal) y = fact(x0, x1, y, u"PLAYERS", s);
    if (deal) {
      y += 14;
      w = own ? upper(s, NICK(own), s + 40) : s;
      put(w, u" GET");
      heading(x0, x1, y, s);
      y += 48;
      for (U k = 0; k < 5; k++) {
        U v = k < 2 ? V(deal + 4 + 4 * k) : *(volatile unsigned short *)(deal + 12 + 2 * (k - 2));
        if (k < 2 ? !v : !(v & 63)) continue;
        if (k < 2) rated(s, v); else pick_text(s, v, V(deal));
        text(x0 + 18, y, s, 24, x1 - x0 - 30, NOW, LEFT);
        y += 44;
      }
      y += 6;
    }
    ladder(x0, x1, y + 10, kept.low, team, p);
  } else {
    glass(side.x0, side.y0, side.x1, side.y1, 0, 0);
    if (own) logo(own, (side.x0 + side.x1) / 2, 460, 260);
  }
  prompt(B_A, offers ? team ? u"ASK FOR TRADE" : u"SELECT" : u"SIGN");
  if (page_ == (U)mc_club_menu) prompt(B_A, u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
}
// Trade + Release, and Choose team before a contract: the rows, and the team they are about.
static void one_team(U *menu) {
  U moves = TOP(menu) == (U)mc_home_moves, p = S(2676) ? S(2676) : mc_primary(), team = moves ? the_team() : club_or_roster(S(2684)), at = FOCUS(menu), better;
  const Entry *e;
  U n = rows_of(menu, &e);
  W title[40], s[80], *w;
  now_name(s);
  Page pg = plain(menu, team, 0, S(2676) ? 0 : s, title);
  pg.flags &= ~PAGE_STRIP;
  begin(menu, &pg, 0);
  float end = 118 + n * 62 + 8;
  glass(72, 110, 700, end, 0, 0);
  menu_rows(menu, 72, 700, 118, 62);
  if (at < n) { W h[48], t[96]; about(e + at, t); parts(h, e[at].text); say_box(72, 700, end + 14, p ? kept.up : kept.low, 0, h, t); }
  Area side = {716, 110, FAR, p ? kept.up : kept.low};
  if (team) {
    float y = team_head(&side, team) + 10, x0 = 750, x1 = FAR - 32;
    if (p) {
      if (moves) {
        U years = V(p + 0x24) & 15;
        put(put_number(s, years), years == 1 ? u" YEAR LEFT" : u" YEARS LEFT");
        y = fact(x0, x1, y, u"CONTRACT", s);
        there(s, team, p, &better);
        y = fact(x0, x1, y, u"DEPTH CHART", s);
        y = fact(x0, x1, y, u"TRADES", GAME2(0x247d10, 0, 0) ? u"OPEN" : u"CLOSED UNTIL AFTER THE SEASON");
        text(x0, y, u"NOTHING CHANGES BEFORE YOU SAY YES TO A TEAM", 18, x1 - x0, OVER, LEFT);
      } else {
        w = put_number(s, B(team + 0x11c));
        put(w, B(team + 0x11c) >= limit_of(team) ? u", ONE IS CUT FOR YOU" : u", ROOM FOR YOU");
        y = fact(x0, x1, y, u"PLAYERS", s);
        ladder(x0, x1, y + 10, side.y1, team, p);
      }
    }
  } else { glass(side.x0, side.y0, side.x1, side.y1, 0, 0); empty(&side, u"NO TEAM CHOSEN YET"); }
  if (p) his_box(p, moves ? team : the_team(), 0);
  prompt(B_A, u"SELECT");
  prompt(B_B, u"BACK");
  page_end();
}

// ---- before he is in the league: the season before his, Senior Bowl week, the draft
// MyCareer made one pick in every picture: 30 or 60 clubs a second flew by, and on after his own pick. Until he is picked each club of
// round 1 now has 3/4 second and a later pick 1/12, by the menu's own clock; the picks themselves stay MyCareer's.
#define ROUND M(88)
#define ON_CLOCK M(92)
#define NIGHT M(100)                                         // the menu whose step runs now: the game's own work inside it shows this page too
#define HIS M(104)                                           // a team has taken him, as long as the draft lasts
static U draft_pace(U *menu) {                               // 1: no pick in this picture
  U p = mc_primary();
  if (STAGE != 5 || !p || !(B(p + 8) & 16) || V(0xe3c0a8) > 6) return 0;
  ROUND = V(0xe3c0a8); M(96) = V(0xe3c0a4); ON_CLOCK = GAME1(0x3254d0, 0);
  float now = *(float *)(menu[67] + 12), *last = (float *)((U)mc_m3 + 84), gone = now - *last;
  if (gone >= 0 && gone < (ROUND ? .08f : .75f)) return 1;
  *last = now;
  return 0;
}
static void draft_days(U *menu) {
  U top = TOP(menu), p = mc_primary(), drafting = top == (U)mc_m3_draft_menu, at = FOCUS(menu), team = 0;
  const Entry *e;
  U n = rows_of(menu, &e);
  W title[40], s[64], *w;
  if (!p) p = S(2676);
  Page pg = plain(menu, 0, 0, 0, title);
  pg.flags &= ~PAGE_STRIP;
  begin(menu, &pg, 1);
  float end = 126 + n * 62, mid = (716 + FAR) / 2, foot = p ? kept.up : kept.low;
  if (n) { glass(72, 110, 700, end, 0, 0); menu_rows(menu, 72, 700, 118, 62); }
  else end = 96;
  if (at < n) { W h[48], t[96]; about(e + at, t); parts(h, e[at].text); say_box(72, 700, end + 14, foot, 0, h, t); }
  if (drafting) {
    // Round 1 shows every club, the later rounds only count; when he is picked his club stays, however fast the rest goes on (draft_pace).
    U his = STAGE == 5 && p ? HIS = !(B(p + 8) & 16) : HIS;     // the league's work after the last pick changes that flag
    if (his || !ROUND) team = ON_CLOCK;
    glass(716, 110, FAR, foot, team ? wing_colour(team) : 0, team ? wing_colour(team) : 0);
    w = put_number(put(s, u"ROUND "), ROUND + 1);
    put_number(put(w, u", PICK "), M(96) + 1);
    text(mid, 170, his ? u"YOU WERE DRAFTED" : s, 40, 800, NOW, MIDDLE);
    if (team) {
      text(mid, 224, his ? s : u"ON THE CLOCK", 22, 0, OVER, MIDDLE);
      logo(team, mid, 390, 260);
      text(mid, 560, NICK(team), 40, 800, NOW, MIDDLE);
    } else shield(mid, 390, 260);
    text(mid, 622, his ? u"THE OTHER TEAMS FINISH THE DRAFT" : u"TEAMS DRAFT BY RATINGS AND NEED", 20, 0, NORMAL, MIDDLE);
  } else {
    U prep = top == (U)mc_m3_prep_menu;
    glass(716, 110, FAR, foot, 0xff2f7bf0, 0);
    shield(mid, 320, 260);
    text(mid, 500, prep ? u"YOU ARE IN THE DRAFT CLASS" : u"THE SEASON BEFORE YOURS", 36, 800, NOW, MIDDLE);
    if (!prep && STAGE >= 7 && STAGE <= 9) { week_put(s, league_week()); text(mid, 556, s, 26, 0, NORMAL, MIDDLE); }
    text(mid, 610, prep ? u"THE SENIOR BOWL CANNOT BE PLAYED YET" : u"THE LEAGUE PLAYS IT NOW, THEN COMES YOUR DRAFT", 20, 800, NORMAL, MIDDLE);
  }
  if (p) his_box(p, 0, 1);
  prompt(B_A, n ? u"SELECT" : u"");
  prompt(B_B, u"");
  page_end();
}

// The season before his (Enter the Draft): MyCareer plays it on a bare menu of its own, m3 + 3600, without rows or buttons. Everything that
// draws a menu goes through the game's 0x6E6E0; ours stands at its start and takes that one menu: behind the pictures the game shows while it
// simulates (0x177990, call at 0x177A36, then the band with the words at the foot) and behind every window that comes up meanwhile (the
// champion at the season's end). Between two weeks stands one picture of MyCareer's real menu: the same page and band, so nothing blinks.
#define PLAYING (M(0) == 1)
#define BAND_WORDS ((W *)(mc_m3 + 3936))                    // 80 letters behind that bare menu, MyCareer's own and empty
static Text *words_of_band(void) {                         // where the band takes its words from: the look's own mov [x], edx at the call at 0x1779A5
  U f = 0x1779aa + V(0x1779a6);
  return V(f) << 16 == 0x15890000 ? (Text *)V(f + 2) : 0;
}
static void season_before(void) {
  backdrop();
  if (!PLAYING) return;                                     // the league's short work before the draft: the wall and the band
  U total = WEEK_LENGTH + 4, step = V(0xe576b8) ? total + STAGE : STAGE > 7 ? V(0xe576b4) : 0;       // the year turns after the Super Bowl, then stages 1 to 4
  float mid = page_w / 2, x0 = mid - 450, x1 = mid + 450, l = x0 + 60, r = x1 - 60;
  glass(x0, 350, x1, 598, 0, 0);
  text(mid, 414, u"PREPARING THE PRIOR SEASON", 36, 780, NOW, MIDDLE);
  text(mid, 474, u"THE YEAR BEFORE YOUR ROOKIE SEASON.", 20, 780, NORMAL, MIDDLE);
  text(mid, 508, u"THIS TAKES A FEW MINUTES.", 20, 780, NORMAL, MIDDLE);
  fill(l, 550, r, 556, RULE, RULE);
  if (step) fill(l, 550, l + (r - l) * (step < total + 4 ? step : total + 4) / (total + 4), 556, NOW, NOW);
}
extern void FAST band_again(U *menu, U look);
__asm__("band_again:\n push %ebx\n push %ebp\n mov %ecx,%ebx\n push $0\n lea -8(%esp),%ebp\n call *%edx\n pop %eax\n pop %ebp\n pop %ebx\n ret\n");
static void with_band(U *menu) {
  Text *words = words_of_band();
  season_before();
  if (words && PLAYING) { *words = BAND_WORDS; band_again(menu, 0x177a40 + V(0x177a3c)); }
  usual_camera();
}
__attribute__((used)) U FAST bare_menu(U *menu, U from) {
  char camera[0x2c0];
  void *kept_camera = (void *)(((U)camera + 15) & ~15u);
  Text *words = words_of_band();
  ((void (FAST *)(void *))0x2ad80)(kept_camera);
  usual_camera();
  if (NIGHT) {                                              // the draft's long work stands behind his page, without the band
    draft_days((U *)NIGHT);
    if (from == 0x177a3b) ((volatile U *)__builtin_frame_address(0))[1] = 0x177a40;
  } else if (from == 0x177a3b) {                                   // the band and its words follow; at any other time that sentence is gone from the stack
    if (words && *words) for (U i = 0; i < 79 && ((BAND_WORDS[i] = (*words)[i])); i++);
    season_before();
  } else with_band(menu);
  ((void (FAST *)(void *))0x2ac80)(kept_camera);
  return 1;
}
__asm__(".globl menu_picture\nmenu_picture:\n cmp $mc_m3+3600,%ecx\n je 1f\n push %ebp\n mov %esp,%ebp\n and $-16,%esp\n push $0x6e6e6\n ret\n1: mov (%esp),%edx\n jmp bare_menu\n");

typedef struct { unsigned char *page; void (*draw)(U *); U home; } CareerPage;
static const CareerPage pages[] = {{mc_apartment, career_home, 1}, {mc_home_schedule, season_schedule, 1}, {mc_home_options, career_list, 1},
  {mc_home_league, career_list, 1}, {mc_home_classic, career_list, 1}, {mc_home_moves, one_team, 1}, {mc_home_offers, teams, 1}, {mc_home_clubs, teams, 1},
  {mc_entry_menu, career_list, 0}, {mc_m3_settings_menu, career_list, 0}, {mc_m3_upgrade_menu, upgrades, 0}, {mc_team_menu, one_team, 0}, {mc_club_menu, teams, 0},
  {mc_m3_progress_menu, draft_days, 0}, {mc_m3_prep_menu, draft_days, 0}, {mc_m3_draft_menu, draft_days, 0}};
#define PAGES (sizeof pages / sizeof *pages)

// Stands at the place MyCareer enters its handler by number too, the same entries as home_handler (tools/mycareer_home/home.S): + 5 opens
// the player creator, + 10 is asked in a live game, + 15 draws his line of numbers in a game.
extern U FAST career_page(U *, U);
__asm__(".globl career_page\ncareer_page:\n .byte 0xeb,1f-career_page-2,0x90,0x90,0x90\n .byte 0xe9\n .long mc_creator_open-.-4\n .byte 0xe9\n .long mc_home_target-.-4\n .byte 0xe9\n .long mc_home_line-.-4\n1: jmp career_event\n");
__attribute__((used)) U FAST career_event(U *menu, U event) {
  U top = TOP(menu);
  for (U i = 0; i < PAGES; i++) if ((U)pages[i].page == top) {
    if (event == 8) { GAME1(0x14d310, event); return 1; }          // the old line of buttons
    if (event != 7) {
      U buying = top == (U)mc_m3_upgrade_menu, weeks = top == (U)mc_home_schedule, was = FOCUS(menu);
      if (buying && event == 6) upgrade_pad(menu);
      // While the season before plays, A or START in the one picture a week asked him to leave (his unseen row Quit): the menu's own lock.
      volatile U *lock = event == 6 && top == (U)mc_m3_progress_menu && PLAYING && menu[67] ? (volatile U *)(menu[67] + 0xa88) : 0;
      U was_locked = lock ? *lock : 0;
      if (lock) *lock = 1;
      U night = event == 6 && top == (U)mc_m3_draft_menu, wait = night && draft_pace(menu);
      if (night) NIGHT = (U)menu;
      if (wait) M(80) = 1;                                      // MyCareer's own word for "no pick now"; it sets it itself behind its window
      U said = ((U (FAST *)(U *, U))(U)(pages[i].home ? mc_home_handler : mc_mode_handler))(menu, event);
      if (lock) *lock = was_locked;
      NIGHT = 0;
      if (wait) M(80) = 0;
      if (event == 3 || TOP(menu) != top) kept.page = 0;        // it opens or closes: ask the league again
      if (TOP(menu) != top) return said;
      // MyCareer's four rows stay where they are, unseen, and A runs the lit one: always BUY. On the first one, PREVIOUS ATTRIBUTE, A
      // stepped back in MyCareer's own list before the question came, and the point went to that neighbour.
      if (buying) {
        FOCUS(menu) = 2;
        unsigned char list[25];
        U p = mc_primary();
        if (event == 3 && p) { sorted(p, list); choose(menu, list[0]); }
      }
      if (weeks && event == 6) {                               // only the weeks there are
        U n = weeks_known();
        if (FOCUS(menu) >= n) FOCUS(menu) = was ? 0 : n - 1;
      }
      return said;
    }
    GAME1(0x14d310, event);
    if (top == (U)mc_m3_progress_menu && PLAYING) { with_band(menu); return 1; }
    if (pages[i].home && S(24) == 3 && S(2588)) GAME1(0x69e60, S(2588));      // the menus' club: MyCareer sets it in every picture
    if (pages[i].draw != teams) tally_known = 0;
    if (kept.page != top) { kept.page = top; kept.league.key = kept.won.key = 0; }      // another page or a loaded save lies between
    pages[i].draw(menu);
    two_clubs[0] = two_clubs[1] = 0;
    ((void (FAST *)(U *))0xf2f70)(menu);                    // the game's help box, over the page
    return 1;
  }
  return 1;
}
// Every handler asks 0x14D310 first with each message. MyCareer writes its pages anew whenever one opens; from the next message on
// they are ours again.
__attribute__((used)) void career_take(void) {
  if (!V(mc_career_loaded)) return;                          // users of its section: 0 = MyCareer is not in memory
  *(U *)(mc_apartment + 16) = (U)home_rows;
  *(U *)(mc_home_options + 16) = (U)option_rows;
  *(U *)(mc_home_league + 16) = (U)league_rows[(espn_page("TEAM HISTORY") ? 1 : 0) + (espn_page("FANTASY LEADERS") ? 2 : 0)];
  for (U i = 0; i < PAGES; i++) {
    U *h = (U *)(pages[i].page + 8);
    if (*h == (U)(pages[i].home ? mc_home_handler : mc_mode_handler)) *h = (U)career_page;
  }
}
__asm__(".globl career_look\ncareer_look:\n pusha\n call career_take\n popa\n test %eax,%eax\n je 1f\n lea -10(%ecx),%eax\n push $0x14d31c\n ret\n1: push $0x14d365\n ret\n");
