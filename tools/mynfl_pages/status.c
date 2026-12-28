// MyNFL Status: what the owner wants this season, how each goal stands, how long the coach's contract still runs.
// Goals, their state and the owner's mood are the game's own (0x2BA230 to 0x2BA590); the page only says them larger.
#include "league.h"
#define GOALS (0xe42160 + 4 * index_of(CLUB))
#define MOOD V(0xcc2640)                           // 0 to 3, worked out by the game when the page opens
#define THIRD_GOAL V(0xcc2644)
// The second goal is a place in a ranking, and the game adds up the statistics of the whole league for it, seconds of work: asked
// once when the page opens or comes back, never in a picture (12/24, seen in the running game: the page stood still).
static struct { U asked, met; } second_goal;
static float fact_line(float l, float r, float y, Text name, Text value) {
  text(l, y, name, 20, 0, OVER, LEFT);
  text(r, y, value, 24, (r - l) * .62f, NORMAL, RIGHT);
  if (y < 780) rule(l, r, y + 27);
  return y + 54;
}
static void status(U *menu) {
  static const Text moods[] = {u"YOU'D BETTER SHAPE UP", u"GET YOUR GOALS DONE", u"YOU'RE ON TRACK, KEEP IT UP", u"YOU'RE DOING GREAT"};
  static const Text states[] = {u"NOT YET", u"ON TRACK", u"DONE"};
  U me = CLUB, mine = index_of(me), goals = GOALS;
  if (mine == NONE) return;
  if (second_goal.asked != me) { second_goal.asked = me; second_goal.met = ((Pair)0x2ba3a0)(goals, me) != 0; }
  Records all;
  More more[32];
  W rec[48], fact[48], s[80], *e;
  count(&all); look(more); where(fact);
  e = put(rec, NICK(me)); *e++ = ' '; *e++ = ' '; title_record(e, mine);
  Page p = {u"MyNFL STATUS", me, fact, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER, rec};
  Body b = page(menu, &p);
  float l = 96, r = b.list.x1 - 24, y = 144;
  heading(l, r, y, u"WHAT THE OWNER SAYS");
  text(l, y + 62, V(0xe576b4) < 3 && PHASE > 6 ? u"IT IS EARLY. GO AND WIN GAMES." : moods[MOOD & 3], 40, r - l, NOW, LEFT);
  y = 284;
  heading(l, r, y, PHASE < 7 ? u"HIS GOALS FOR NEXT SEASON" : u"HIS GOALS FOR THIS SEASON");
  heads_line(l, r, y + 22);
  y += 24;
  for (U i = 0; i < 3; i++, y += 98) {
    U state = i == 0 ? ((One)0x2ba230)(me) ? 2 : 0 : i == 1 ? second_goal.met : THIRD_GOAL != 0;
    // 0x2BA620 sets the new goals the moment a season ends. The game goes on measuring them by the finished one until the next begins.
    if (PHASE < 7) state = 0;
    if (state == 1 && PHASE == 9) state = 2;       // the season's numbers are final then
    if (i) rule(l, r, y);
    static const Text better[] = {u"BETTER PASSING OFFENSE", u"BETTER RUSHING OFFENSE", u"BETTER PASSING DEFENSE", u"BETTER RUSHING DEFENSE"};
    if (i == 2) put(put_number(put(s, u"RANK NO. "), V(goals) >> 17 & 127), u" OR BETTER IN THE LEAGUE");
    else put(s, i ? better[V(goals) & 3] : (Text)((One)0x2ba580)(goals));
    for (e = s; *e; e++) ;
    if (e > s && e[-1] == '.') e[-1] = 0;
    text(l, y + 49, s, 26, r - l - 190, NORMAL, LEFT);
    text(r, y + 49, states[state], 24, 0, state == 2 ? NOW : state ? NORMAL : OVER, RIGHT);
  }
  y += 36;
  heading(l, r, y, u"YOUR CONTRACT");
  U left = B(goals + 3);
  e = put_number(s, left);
  put(e, left == 1 ? u" YEAR LEFT" : u" YEARS LEFT");
  text(l, y + 58, left ? s : PHASE < 7 ? u"RUNS OUT AFTER NEXT SEASON" : u"RUNS OUT AFTER THIS SEASON", 34, r - l, NORMAL, LEFT);
  if (b.panel.x1 > b.panel.x0) {
    float x0 = PANE_X0 + 28, x1 = PANE_X1 - 28;
    const More *m = more + mine;
    pane(110, 344, wing_colour(me), 0);
    logo(me, PANE_X0 + 122, 227, 176);
    record_and_place(x0 + 230, &all, me);
    pane(356, b.list.y1, 0, 0);
    heading(x0, x1, 390, PHASE < 7 ? u"LAST SEASON" : u"THIS SEASON");
    y = 440;
    U rank = 1;
    for (U i = 0; i < 32; i++) rank += F(0xe41bdc + 4 * i) > F(0xe41bdc + 4 * mine);
    put_number(s, rank); y = fact_line(x0, x1, y, u"POWER RANKING", s);
    put_number(put(put_number(s, m->points), u" TO "), m->against); y = fact_line(x0, x1, y, u"POINTS", s);
    three(s, m->home); y = fact_line(x0, x1, y, u"AT HOME", s);
    three(s, m->road); y = fact_line(x0, x1, y, u"ON THE ROAD", s);
    three(s, m->division); y = fact_line(x0, x1, y, u"IN THE DIVISION", s);
    if (m->streak) { s[0] = m->streak > 0 ? 'W' : 'L'; put_number(s + 1, m->streak > 0 ? m->streak : -m->streak); } else put(s, u"-");
    y = fact_line(x0, x1, y, u"STREAK", s);
    y = fact_line(x0, x1, y, u"LAST GAME", last_result(me));
  }
  prompt(B_A, u"");
  prompt(B_B, u"BACK");                                // nothing to choose here
  page_end();
}
U FAST status_page(U *menu, U msg) {
  if (msg == 1 || msg == 3) second_goal.asked = 0;
  if (msg == 7) { ((Pair)0x14d310)((U)menu, msg); status(menu); return 1; }
  if (msg == 8) return 1;
  return ((Pair)0xf3da0)((U)menu, msg);
}
