// MyNFL's off-season: the six steps from the retirements to the rookies' contracts (view 2 of the schedule, 0x537C24).
// The game keeps the list, its cursor and every button; this draws it. schedule.c calls it for that view.
#include "../menu_look/positions.h"
#include "needs_shown.h"
typedef U (FAST *One)(U);
#define B(a) (*(volatile unsigned char *)(a))
#define TABLE 0xc177f0
#define PHASE V(0xe576a4)                       // 1 to 6 = the steps, in this order
#define SIMULATING V(0xc177e8)
#define STEPS 6
#define NICK(t) ((Text)V((t) + 0x104))
#define YOU 1                                    // what the old page's box said (0x24C080): 0 empty, 1 checked,
#define FRONT_OFFICE 2                           // 2 a MyNFL option gives the step to the front office, 3 no box: it is over
#define RED 0xffff5a4d

static struct { U key, need[3]; } off_kept;

static W *capitals(W *at, Text s) {
  for (; s && *s; s++) *at++ = *s >= 'a' && *s <= 'z' ? *s - 32 : *s;
  *at = 0;
  return at;
}
static void dollars(W *at, int n) {
  if (n < 0) { *at++ = '-'; n = -n; }
  *at++ = '$';
  *at = '0'; at[1] = 0;
  if (n) ((void (FAST *)(int, W *))0x31e580)(n, at);
}
static void fact(float l, float r, float y, Text name, Text value, U colour) {
  text(l, y, name, 20, 0, OVER, LEFT);
  text(r, y, value, 26, 0, colour, RIGHT);
}

// The game's own count of one week, over the season's weeks (17, or 18 with the longer season). Its functions for the whole
// year (0xC7720 and so on) go on into the playoffs: a 13-4 team that lost in January stood as 13-5.
static U in_season(U one_week, U team) {
  U n = 0;
  for (U w = 0; w < B(0x5151c4); w++) n += ((U (FAST *)(U, U))one_week)(team, w);
  return n;
}

// The new player tables sign one's own draft picks by themselves; their call stands at 0x325BE6.
#define PICKS_SIGN (B(0x325be6) == 0xe8)

U FAST offseason(U *menu) {
  static const Text tasks[] = {u"RETIREMENT PERIOD", u"RE-SIGNING PERIOD", u"FREE AGENCY", u"NFL COMBINE", u"NFL DRAFT", u"UNDRAFTED FREE AGENTS"};
  static const Text doors[] = {u"RETIREMENTS", u"RE-SIGNINGS", u"FREE AGENCY", u"COMBINE", u"DRAFT", u"UNDRAFTED FREE AGENTS"};
  static const Text what[][2] = {
    {u"SOME VETERANS WANT TO RETIRE.", u"ASK YOUR OWN MEN TO STAY."},
    {u"RE-SIGN PLAYERS WHOSE CONTRACTS ARE UP.", u"PLAYERS YOU DON'T RE-SIGN LEAVE."},
    {u"SIGN PLAYERS WHO ARE NOT UNDER CONTRACT.", u"OTHER TEAMS BID FOR THEM TOO."},
    {u"SEE THE PROSPECTS WORK OUT.", u"WHAT YOU SCOUT HELPS ON DRAFT DAY."},
    {u"PICK YOUR ROOKIES, SEVEN ROUNDS.", u"YOUR SCOUTS TEXT YOU THEIR FAVORITES."},
    {u"YOUR DRAFT PICKS ARE SIGNED.", u"SIGN PLAYERS NOBODY DRAFTED."}};
  if (SIMULATING) {
    // Days are going by: the old drawing moves the cursor along, and leaves for the schedule once preseason is there.
    if (PHASE == 7 || PHASE == 8) { ((One)0x24c440)((U)menu); ((One)0x24c3c0)((U)menu); return 0; }
    if (V(0xc178f8)) {
      if (PHASE - 1 < STEPS) ((U (FAST *)(U, U))0x1707c0)(TABLE, PHASE - 1);
      ((One)0x174c70)(TABLE);
    }
  }
  U me = V(0xe3c0a0), at = V(TABLE + 0xbc), now = PHASE;
  // 0xE3C0A0 = whose menus are open. The schedule's own choice (0xE576CC) is empty when a league is loaded in the offseason: seen on 12/25.
  if (!me || !V(0xc178f8) || V(TABLE + 0xa4) != STEPS || at >= STEPS || now - 1 >= STEPS) return 0;
  W s[64], sub[48], when[40], *e = put(sub, NICK(me));
  *e++ = ' '; *e++ = ' ';
  e = put_number(e, in_season(0xc75a0, me)); *e++ = '-';
  e = put_number(e, in_season(0xc7620, me)); *e++ = '-';
  U ties = in_season(0xc76a0, me);
  if (ties) put_number(e, ties); else e[-1] = 0;                                  // a tie only when there is one, as on the schedule
  e = put(when, (Text)((U (*)(void))0x247ac0)());              // "2027 RE-SIGNING PERIOD" (the game's word was "Resigning"). The game moves the year on
                                                               // when the season is over: after 2026 all six steps say 2027
  *e++ = ' ';
  put(e, tasks[now - 1]);
  Page p = {u"MyNFL OFFSEASON", me, when, 0, PAGE_SIDE | PAGE_OWN_SIDE | PAGE_TICKER, sub, 0, 0};
  Body b = page(menu, &p);
  float l = b.list.x0, r = b.list.x1, y = 154, high = (b.list.y1 - 6 - y) / STEPS;
  text(l + 84, 130, u"TASK AND STATUS", 18, 0, OVER, LEFT);
  text(r - 28, 130, u"MODE", 18, 0, OVER, RIGHT);
  heads_line(l + 24, r - 24, 148);
  U box = 3;
  for (U i = 0; i < STEPS; i++, y += high) {
    U step = i + 1, on = i == at, mode = ((One)0x24c080)(step);
    Row look = row(l + 6, r - 6, y, y + high, step < now ? ROW_DONE : step == now ? ROW_NEXT : ROW_COMING, on);
    if (i && !on && i != at + 1) rule(l + 24, r - 24, y);
    number(l + 64, y + high * .38f, step, 34, step == now && !on ? NOW : look.soft, RIGHT);
    Text who = mode == YOU ? u"YOU" : mode == FRONT_OFFICE ? u"FRONT OFFICE" : mode == 0 ? u"SIM" : u"";
    float left = r - 28;
    if (*who) left -= text(left, y + high * .38f, who, 24, 0, mode == YOU ? look.text : look.soft, RIGHT) + 24;
    text(l + 84, y + high * .38f, tasks[i], 32, left - l - 84, step == now && !on ? NOW : look.text, LEFT);
    capitals(s, (Text)((One)0x24c120)(step));                  // the game's own words: IN PROGRESS, DAY 39 OF 45
    text(l + 84, y + high * .72f, s, 20, 0, look.soft, LEFT);
    if (on) box = mode;
  }
  if (b.panel.x1 > b.panel.x0) {
    float x0 = b.panel.x0, x1 = b.panel.x1, a = x0 + 28, z = x1 - 28;
    U step = at + 1, wing = wing_colour(me);
    glass(x0, 110, x1, 384, wing, 0);
    logo(me, x1 - 118, 206, 150);
    text(a, 146, step < now ? u"DONE" : step == now ? u"NOW" : u"COMING UP", 20, 0, step == now ? NOW : NORMAL, LEFT);
    text(a, 196, tasks[at], 38, x1 - 210 - a, NOW, LEFT);
    capitals(s, (Text)((One)0x24c120)(step));
    Text tail = s;
    for (Text k = s; *k; k++) if (k[0] == ',' && k[1] == ' ') tail = k + 2;
    text(a, 246, tail, 26, x1 - 210 - a, NORMAL, LEFT);
    if (step == now && step > 2 && step < 6) {                 // how far it is, in the game's own count (0x24C120)
      float gone = step == 3 ? (46.f - B(0xe3c274)) / 45 : step == 4 ? (5.f - V(0xe3f060)) / 4 : (V(0xe3c0a8) + 1) / 7.f;
      if (gone > 1) gone = 1;
      plate(a, 328, z, 344, 8, 0xff2a2d33);
      if (gone > .03f) plate(a, 328, a + (z - a) * gone, 344, 8, wing);
    }
    glass(x0, 396, x1, 560, 0, 0);
    heading(a, z, 428, u"WHAT HAPPENS");
    text(a, 476, what[at == 5 && !PICKS_SIGN ? 2 : at][0], 22, z - a, NORMAL, LEFT);
    text(a, 520, what[at][1], 22, z - a, NORMAL, LEFT);
    glass(x0, 572, x1, b.panel.y1, 0, 0);
    heading(a, z, 604, NICK(me));
    int room = ((int (FAST *)(U, U, U))0x13eca0)(me, 1, 0) - (int)V(me + 0x124);
    dollars(s, room); fact(a, z, 654, u"CAP ROOM", s, room < 0 ? RED : NOW);
    dollars(s, V(me + 0x124)); fact(a, z, 700, u"PAYROLL", s, NORMAL);
    put_number(s, B(me + 0x11c)); fact(a, z, 746, u"PLAYERS", s, NORMAL);
    U key = me ^ V(me + 0x124) << 8 ^ B(me + 0x11c) << 1 ^ now << 28 ^ (now == 5 ? V(0xe3c0a8) << 25 : 0);
    if (off_kept.key != key) { off_kept.key = key; needs_shown(me, now == 5 ? V(0xe3c0a8) : 0, now == 5 ? V(0xe3c0a4) : 0, off_kept.need); }
    e = s;
    *e = 0;
    for (U i = 0; i < 3 && off_kept.need[i] < POSITIONS; i++) { if (i) e = put(e, u", "); e = put(e, position_short(off_kept.need[i])); }
    if (*s) fact(a, z, 792, u"DRAFT NEEDS", s, NORMAL);
  }
  // A turns the box over. START goes to the row: over steps in between it asks first, on a step that is set to SIM it asks
  // whether to skip it, and on one that is set to YOU its page opens. R and the right stick's words come from the game (0x24D1D3).
  prompt(B_A, box == 0 ? u"DO IT YOURSELF" : box == YOU ? now == 6 ? u"DONE" : u"SET TO SIM" : u"");      // the last step: SIM is the way on
  if (!at && now == 2) prompt(B_START, *doors);                 // who retired: the player tables' task_start
  else if (at + 1 < now || (at + 1 == now && box == FRONT_OFFICE)) prompt(B_START, u"");
  else { put(put(s, box == YOU ? u"GO TO " : u"SIM "), doors[at]); prompt(B_START, s); }
  if (menu[0x10c / 4] && V(menu[0x10c / 4] + 0x5ac + 4 * B_LINK)) prompt(B_LINK, u"SPORTSCENTER");     // only when there is a show
  prompt(B_B, u"BACK");
  page_end();
  return 1;
}
