// Create Team: slots, logo, stadium, playbook. The names in between are asked by the game's keyboard (keyboard.c).
#include "create.h"
extern void crest(U, float, float, float, float, U);
#define TEAM V(0xc8f7ec)
#define SPLIT 1000.f                          // the glass of the choices ends here
#define END (SPLIT - 24)
#define TOP(menu) V((U)(menu) + 8 * V((U)(menu) + 0x100))
enum { SLOTS = 0x57173c, NAMES = 0x571bd8, LOGO = 0x571ab0, STADIUM = 0x571f90 };
static const Text steps[] = {u"LOGO", u"NAMES", u"STADIUM", u"PLAYERS"};
static U *live(U *menu) { return ((U *(FAST *)(U *))0x6e2d0)(menu); }
static W *full_name(W *e, U team) {
  if (V(team + 0x138)) { e = put(e, (Text)V(team + 0x138)); *e++ = ' '; *e = 0; }
  return V(team + 0x104) ? put(e, (Text)V(team + 0x104)) : e;
}
static Body open_page(U *menu, U step, Text sub, U team, float mark_size, Text held, Text white) {
  View v = {.tabs = steps, .tab_count = 4, .tab = step};
  Body b = choices(menu, u"CREATE TEAM", sub, team);
  hero_card(team, mark_size, held, white);
  if (step < 4) tabs(&v);
  b.strip.x0 = 100;
  return b;
}
// The places for own teams: the chosen one's mark fills the right side.
static void slots(U *menu) {
  U t = (U)live(menu) + 0x65c, n = V(t + 0xa4), at = V(t + 0xbc), team = ((U (FAST *)(U, U))0xc0010)(at, 1);
  U first = at > 8 ? at - 8 : 0;
  W s[64], men[24];
  if (team) put(put_number(men, *(unsigned char *)(team + 0x11c)), u" PLAYERS");
  Body b = open_page(menu, 4, u"YOUR TEAMS", team, 560, team ? (Text)V(team + 0x104) : 0, team ? men : 0);
  float y = 176;
  text(100, 138, u"TEAM", 20, 0, OVER, LEFT);
  text(END, 138, u"STADIUM", 20, 0, OVER, RIGHT);
  heads_line(72, SPLIT, 164);
  if (!team) {
    float x = (create_player.x0 + create_player.x1) / 2;
    text(x, 440, u"NEW TEAM", 58, 540, NOW, MIDDLE);
    text(x, 520, u"LOGO, NAME, STADIUM, PLAYERS", 24, 540, NORMAL, MIDDLE);
  }
  for (U i = first; i < n && i < first + 10; i++, y += 66) {
    U other = ((U (FAST *)(U, U))0xc0010)(i, 1), on = i == at;
    Row look = row(72, SPLIT, y, y + 66, other ? ROW_COMING : ROW_DONE, on);
    if (on) tick(85, y + 9, y + 57);
    number(136, y + 33, i + 1, 24, look.soft, RIGHT);
    if (!other) { text(232, y + 33, u"NEW TEAM", 28, 0, look.text, LEFT); continue; }
    full_name(s, other);
    if (on) plate(156, y + 6, 214, y + 60, 4, 0xff16181b);
    big_mark((Text)V(other + 0x10c), 185, y + 33, 52, ~0u);
    text(232, y + 33, s, 28, 440, look.text, LEFT);
    if (V(other + 0x114)) text(END, y + 33, (Text)V(V(other + 0x114) + 0x10), 20, 270, on ? look.soft : NORMAL, RIGHT);
  }
  more_rows(&b, first, n > first + 10 ? n - first - 10 : 0);
}
// Behind the keyboard, which covers everything from y 246 down: the step, and the name as far as it is written.
static void names(U *menu) {
  Page p = {u"CREATE TEAM", TEAM, 0, 0, 0, u"NEW TEAM", 0, 0};
  View v = {.tabs = steps, .tab_count = 4, .tab = 1, .wide = 1};
  W s[64];
  page(menu, &p);
  big_mark((Text)V(TEAM + 0x10c), 134, 49, 84, ~0u);
  tabs(&v);
  *s = 0;
  full_name(s, TEAM);
  text(100, 206, s, 46, page_w - 200, NOW, LEFT);
}
// 34 logos, four across as the game's cursor walks; on the right the live player in the kit that comes with it.
#define LOGOS 0xae1198u                       // name, file, number, picture
static void logos(U *menu) {
  U at = V(0xc8f624), n = 34, rows = (n + 3) / 4, first = at / 4 ? at / 4 - 1 : 0, chosen[0x110 / 4];
  if (first > rows - 3) first = rows - 3;
  chosen[0x10c / 4] = V(LOGOS + 16 * at + 4);            // all the card asks of a team
  Body b = open_page(menu, 0, u"CHOOSE A LOGO", (U)chosen, 560, (Text)V(LOGOS + 16 * at), 0);
  float w = (SPLIT - 72 - 16) / 4, high = 218, y0 = 174;
  for (U i = first * 4; i < n && i < first * 4 + 12; i++) {
    float x = 80 + w * (i % 4), y = y0 + high * (i / 4 - first);
    if (i == at) {
      plate(x + 4, y + 4, x + w - 4, y + high - 4, 10, PAPER);
      plate(x + 10, y + 10, x + w - 10, y + high - 10, 6, 0xff1b1d20);
    }
    big_mark((Text)V(LOGOS + 16 * i + 4), x + w / 2, y + high / 2, 184, ~0u);
  }
  more_rows(&b, first, rows - first - 3);
}
// His light, chosen in the running game from six: the menus' own (0x4E7B90) leaves him dark on this panel, the player card's
// takes every fold out of white pants. The game's form: see studio in ../player_card/player.c.
typedef struct { float colour[4], way[4], strength, rest[7]; } Light;
static const struct { float colour[4], strength; int count, rest[2]; Light each[4]; } studio = {
  {1, .96f, .90f, 1}, .42f, 4, {0}, {{{1, .97f, .92f, 1}, {.3f, .7f, .65f}, .62f, {0}}, {{1, 1, 1, 1}, {-.8f, .2f, .55f}, .1f, {0}},
    {{1, 1, 1, 1}, {.866f, .6f, -.5f}, .3f, {0}}, {{1, 1, 1, 1}, {-.866f, .6f, -.5f}, .3f, {0}}}};
#define LAMPS(set) ((void (FAST *)(const void *))0xf2360)(set)
// The live player in the kit of the chosen logo, instead of the old small window and its scroll bar (0x31A580).
extern void live_room(U camera, const Area *w, float unit, float x, float y);
void create_team_man(void) {
  enum { CAMERA = 0xcbfd90 };
  if (!V(0xc8f650)) return;                              // his kit is still on its way
  Area w = create_player;
  w.x0 += 2; w.y0 += 2; w.x1 -= 2; w.y1 -= 2;
  char room[0x30];
  float *eye = (float *)(((U)room + 15) & ~15u), *to = eye + 4, size = 630 / 56.f;      // 56 units tall, soles at -30; his helmet stays under the holder
  live_room(CAMERA, &w, size * 260, 1, 1);
  to[0] = 0; to[2] = 0; to[1] = -30 + (866 - (w.y0 + w.y1) / 2) / size; to[3] = 1;
  eye[0] = to[0]; eye[1] = to[1] + 6; eye[2] = 260; eye[3] = 1;
  ((void (FAST *)(U, float *, float *))0x2bdf0)(CAMERA, eye, to);
  V(0xcc004c) = 0x3e99999a;                              // his scale, .3; the wide card stretched him
  if (V(0xc8f650) == 1) {                                // a new kit: the game has just made its shine for the old light
    ((void (FAST *)(const void *))0xfdbc0)(&studio);
    V(0xc8f650) = 2;                                     // the game only asks whether it is 0
  }
  volatile unsigned char *captain = (volatile unsigned char *)(V(0xc8f7e8) + 0x0d), kept = *captain;
  *captain = kept | 0xf0;                                // no captain's C on a made team's shirt, for this one drawing only
  LAMPS(&studio);
  ((void (*)(void))0x35b9c0)();
  LAMPS((const void *)0x4e7b90);
  *captain = kept;
}
// Who wears the new kit. The game looks for Terrell Owens by name and falls back to the first record of all players, an empty
// one since he is gone: nobody stood there. Now the best wide receiver of the 32 clubs, whoever that is on the roster in use;
// the clubs come from the roster itself, the league's own list of them is empty as long as no league is open; the rest of 0x31A420 (its way in with a chosen man) dresses him in the team's own kit as before.
void create_team_star(void) {
  enum { RECEIVER = 3 };
  U best = 0;
  int top = -1;
  for (U i = 0; i < 32; i++) {
    U team = V(V(0xb72918) + 0x1c) + 500 * i, n = *(unsigned char *)(team + 0x11c);
    for (U k = 0; k < n; k++) {
      U man = V(team + 4 * k);
      if (!man || *(unsigned char *)(man + 0x35) != RECEIVER) continue;
      int rate = ((int (FAST *)(U, U))0x246d90)(man, 0);
      if (rate > top) { top = rate; best = man; }
    }
  }
  if (!best) { ((void (*)(void))0x31a420)(); return; }
  V(0xc8f7e8) = best;
  __asm__ volatile("push %%esi; push $1f; push %%esi; push $0x31a4b8; ret; 1: pop %%esi" : "+c"(best) : : "eax", "edx", "memory", "cc");      // he is taken from ecx there
}
// All stadiums as a list (up and down work here besides the game's left and right), the chosen one's facts beside it.
static U places(void) { return *(unsigned char *)0x31a9ff; }     // 67, or as many as the build has
static U place(U n) { U r; __asm__ volatile("call *%1" : "=a"(r) : "r"(0x3191b0), "a"(n) : "ecx", "edx", "memory", "cc"); return r; }
static void stadiums(U *menu) {
  static const Text months[] = {u"AUG", u"SEP", u"OCT", u"NOV", u"DEC", u"JAN", u"FEB"};
  U at = V(0xc8f7f0), n = places(), s = place(at), fit = 9, first = at > 4 ? at - 4 : 0;
  W seats[24];
  U many = s ? V(s + 4) : 0;
  if (many > 999) {
    W *e = put_number(seats, many / 1000);
    *e++ = ','; *e++ = '0' + many / 100 % 10; *e++ = '0' + many / 10 % 10; *e++ = '0' + many % 10;
    put(e, u" SEATS");
  }
  Body b = open_page(menu, 2, (Text)V(TEAM + 0x104), TEAM, 440, s ? (Text)V(s + 8) : 0, many > 999 ? seats : 0);
  if (first > n - fit) first = n - fit;
  if (s) {                                               // the usual day of every month, in Fahrenheit
    const float *day = (const float *)(s + 0x28);
    U roof = V(s + 0x18);
    float step = (END - 100) / 7;
    text(100, 206, (Text)V(s + 0x10), 44, 610, NOW, LEFT);
    text(END, 206, roof ? V(s + 0x1c) ? u"DOME   GRASS" : u"DOME   TURF" : V(s + 0x1c) ? u"OPEN AIR   GRASS" : u"OPEN AIR   TURF", 21, 240, NORMAL, RIGHT);
    if (roof) text(100, 266, u"INDOORS, NO WEATHER", 21, 0, OVER, LEFT);
    else for (U i = 0; i < 7; i++) {
      float l = text(100 + step * i, 266, months[i], 18, 0, OVER, LEFT);
      number(100 + step * i + l + 12, 266, (int)(day[i] + .5f), 24, NORMAL, LEFT);
    }
    heads_line(72, SPLIT, 296);
  }
  for (U i = 0; i < fit; i++) {
    U p = place(first + i), on = first + i == at;
    float y = 304 + 59 * i;
    Row look = row(72, SPLIT, y, y + 59, ROW_COMING, on);
    if (on) tick(85, y + 9, y + 50);
    if (!p) continue;
    text(100, y + 30, (Text)V(p + 0x10), 26, 540, look.text, LEFT);
    text(END, y + 30, (Text)V(p + 8), 20, 300, look.soft, RIGHT);
  }
  more_rows(&b, first, n - first - fit);
}
U FAST create_team(U *menu, U event) {
  U at = TOP(menu);
  U (FAST *old)(U *, U) = (U (FAST *)(U *, U))(at == SLOTS ? 0xf40f0 : 0xf3da0);
  if (at == STADIUM && event == 6) for (U i = 0; i < 4; i++) {
    if (!((U (FAST *)(U, U))0x709b0)(i, 0)) continue;
    U k = ((U (FAST *)(U *, U, U))0xf3780)(menu, i, 0), n = places(), v = V(0xc8f7f0);
    if (!(k & 0x3000000)) continue;
    V(0xc8f7f0) = k & 0x2000000 ? (v + 1) % n : (v + n - 1) % n;
    ((void (*)(void))0x3192e0)();
    V(0xc8f644) = 1;
  }
  if (event == 8) { ((void (FAST *)(U))0x14d310)(event); return 1; }      // the old line of buttons
  if (event != 7) return old(menu, event);
  ((void (FAST *)(U))0x14d310)(event);
  if (at == SLOTS) slots(menu); else if (at == NAMES) names(menu); else if (at == LOGO) logos(menu); else if (at == STADIUM) stadiums(menu); else return old(menu, event);
  if (at == LOGO || at == STADIUM) prompt(B_A, u"CHOOSE");
  if (at == SLOTS && !((U (FAST *)(U, U))0xc0010)(V((U)live(menu) + 0x65c + 0xbc), 1)) { prompt(B_A, u"CREATE"); prompt(B_Y, u""); }      // a free place: nothing to edit or delete
  prompt(B_B, u"BACK");
  page_end();
  ((void (FAST *)(U *))0xf2f70)(menu);
  return 1;
}
// Stands in for the scene drawing (0x6C080) of these pages: nothing of the 2004 picture comes back over ours.
void FAST create_team_scene(U *menu) { (void)menu; }
