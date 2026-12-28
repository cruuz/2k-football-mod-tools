// The game's own Create Player and Edit Player: 43 pages, one table engine (page handler 0xF40F0). The game keeps rows, values,
// cursor, buttons, sounds and the live player; only the drawing event is ours. The build puts create_native into the 43 pages.
#include "create.h"
#include "../menu_look/positions.h"
#define RECORD V(0xcb8b14)
#define EDITING V(0xcb8ba0)
#define ROWS 0x5624a0u                      // 31 rows, 0xB0 each, then the ratings
#define RATINGS 0x5639f0u
#define TOP(menu) V((U)(menu) + 8 * V((U)(menu) + 0x100))

static const struct { unsigned char row; Text words; } hints[] = {
  {3, u"A OPENS THE KEYBOARD"}, {4, u"A NAME THE ANNOUNCERS KNOW IS SAID IN THE GAME"}, {5, u"DECIDES THE ORDER OF HIS RATINGS"},
  {8, u"HOLD LEFT OR RIGHT TO GO FASTER"}, {9, u"THE HAND HE THROWS WITH"}, {13, u"SKINNY, NORMAL, LARGE OR EXTRA LARGE"},
  {17, u"THE GAME'S OWN FACES"}, {14, u"OLDER OR MODERN SHELL"}, {2, u"0 GOES AROUND TACKLERS, 99 GOES THROUGH THEM"},
};
// Room for a live player: his camera gets a free side of our page instead of the small box of the old one, in front of the
// page. x, y: how much of the whole picture the game's own box has; the whole is worked out from it, once.
#define F(a) (*(volatile float *)(a))
void live_room(U camera, const Area *w, float unit, float x, float y) {
  float wide = w->x1 - w->x0, high = w->y1 - w->y0;
  char room[0x30];
  float *v = (float *)(((U)room + 15) & ~15u);
  if (F(camera + 0x268) == .5f) {                      // as the game sets it up
    room_state.wide = (F(camera + 0x260) - F(camera + 0x250)) / x;
    room_state.high = (F(camera + 0x264) - F(camera + 0x254)) / y;
  }
  float sx = room_state.wide / page_w, sy = room_state.high / 960;
  F(camera + 0x270) = 2 * unit / wide;                 // unit: pixels of our sheet for one unit at distance 1
  v[0] = -wide; v[1] = high; v[2] = -50; v[3] = 0; v[4] = wide; v[5] = -high; v[6] = -100000;
  *(U *)&v[7] = 0x454e4f4e;                            // a true picture already: the wide build leaves it alone
  ((void (FAST *)(U, float *))0x2bad0)(camera, v);
  v[0] = w->x0 * sx; v[1] = w->y0 * sy; v[2] = v[3] = 0; v[4] = w->x1 * sx; v[5] = w->y1 * sy; v[6] = .02f; v[7] = 0;
  ((void (FAST *)(U, float *))0x2bb00)(camera, v);
}
// The creator's man: same view of him, a third larger. The game still decides which part of him the camera looks at.
void create_room(void) {
  Area w = create_player;
  w.x0 += 2; w.y0 += 48; w.x1 -= 2; w.y1 -= 2;          // his head stays under the holder
  live_room(0xcb8860, &w, 930, F(0x5578d8), F(0x5578d4));
}
// The words of the player card for the same ratings.
const Text rating_names[] = {u"SPEED", u"AGILITY", u"ACCURACY", u"ARM STRENGTH", u"READ COVERAGE", u"BREAK TACKLE", u"BALL SECURITY", u"CATCH",
  u"RUN BLOCK", u"PASS BLOCK", u"ROUTE RUNNING", u"RUN DEFENSE", u"PASS RUSH", u"TACKLE", u"COVERAGE", u"KICK POWER", u"KICK ACCURACY", u"STAMINA",
  u"DURABILITY", u"LEADERSHIP", u"SCRAMBLE", u"COMPOSURE", u"STRENGTH", u"JUMPING", u"CONSISTENCY", u"AGGRESSIVENESS"};
static U step_of(U page) {
  if (page >= 0x56a560 && page < 0x56e960) return 3;
  if (page == 0x56ed80 || page == 0x56f410 || page == 0x56faa0) return 1;
  if (page == 0x56eba0 || page == 0x56f230 || page == 0x56f8c0) return 2;
  return 0;
}
static void draw(U *menu) {
  static const Text steps[] = {u"PLAYER", u"BODY", u"EQUIPMENT", u"RATINGS"};
  U *live = (U *)((U (FAST *)(U *))0x6e2d0)(menu), t = (U)live + 0x65c, at = step_of(TOP(menu)), n = 0;
  const U *list = (const U *)(*(U *)V(t + 0x5c) + 0x9c);
  Line lines[32];
  W words[32][26], name[80], *e;
  for (; n < 32 && list[n]; n++) {
    U r = list[n];
    U k = (r - RATINGS) / 0xb0;
    lines[n].name = k < 26 ? rating_names[k] : r == ROWS + 0x160 ? u"POWER RUNNING" : (Text)V(r + 0x70);
    lines[n].note = 0;
    lines[n].off = at == 3 && n >= 8 ? 2 : 0;
    lines[n].value = words[n];              // copied: the birth date rows all print into one and the same place
    if (V(r) == 5) put_number(words[n], ((int (*)(void))V(r + 8))());
    else {
      Text s = ((Text (*)(void))V(r + 8))();
      U i = 0;
      for (; s && s[i] && i < 25; i++) words[n][i] = s[i];
      words[n][i] = 0;
    }
  }
  U man = RECORD, cursor = V(t + 0xbc), pos = *(unsigned char *)(man + 0x35), club = V(0xcb8b10), rate = ((int (FAST *)(U, U))0x246d90)(man, 0);
  W white[24];
  put(put_number(white, rate), u" OVR");
  Text first = V(man + 0x10) ? (Text)V(man + 0x10) : u"", last = V(man + 0x14) ? (Text)V(man + 0x14) : u"", place = position_long(pos);
  e = put(name, first);
  if (e != name) *e++ = ' ';
  e = put(e, last);
  View v = {.title = EDITING ? u"EDIT PLAYER" : u"CREATE PLAYER", .sub = name, .tabs = steps, .tab_count = 4, .tab = at,
            .lines = lines, .count = n, .cursor = cursor, .choose = 1, .columns = at == 3 ? 2 : 1, .team = club, .held = place, .white = at == 2 || !rate ? 0 : white};        // equipment: he stands too near for the capsule; a new man has no rating before his type is set
  if (!*name) v.sub = u"NEW PLAYER";
  if (cursor < n) for (U i = 0; i < sizeof hints / sizeof *hints; i++)
    if (list[cursor] == ROWS + 0xb0 * hints[i].row) v.hint = hints[i].words;
  // A new player's ready-made types, three for each position ("Pocket QB"): the triggers change them and set all ratings.
  Text type = at == 3 ? ((Text (*)(void))0x343fa0)() : 0;
  U more = type && V(0x5561b8 + 0x74 * 3 * pos) != V(0x5561b8 + 0x74 * (3 * pos + 1));   // the game's table; a kicker's and a punter's three are one and the same
  if (type) { v.held = type; if (more && !v.hint) v.hint = u"L AND R: ANOTHER TYPE, SETS ALL RATINGS"; }
  if (cursor < n && (list[cursor] == ROWS + 0xb0 * 3 || list[cursor] == ROWS + 0xb0 * 4)) v.choose = 0;
  create_page(menu, &v);
  if (more) {
    float mid = (create_player.x0 + create_player.x1) / 2, half = text_width(type, 24) / 2 + 62;
    U was = in_front(2);
    button(B_LT, mid - half - 32, create_player.y0 + 24, 32); button(B_RT, mid + half, create_player.y0 + 24, 32);
    in_front(was);
  }
  prompt(B_TRIGGERS, more ? u"TYPE" : u"");
  U typed = cursor < n && !v.choose;
  prompt(B_A, typed ? u"TYPE" : at == 3 ? u"MORE" : u"CHANGE");
  prompt(B_Y, at == 3 ? u"LESS" : u"");
  prompt(B_X, u"HELP");
  prompt(B_START, at == 3 ? u"FINISH" : u"NEXT");
  prompt(B_B, u"BACK");
  page_end();
}
// The list of the players one has made: 0xBFF00 gives the man in a place, 0 = free.
#define PLAYER_LIST 0x56e9c4u
static W *name_of(W *e, U man) {
  Text first = (Text)V(man + 0x10), last = (Text)V(man + 0x14);
  *e = 0;
  if (first && *first) { e = put(e, first); *e++ = ' '; *e = 0; }
  return last ? put(e, last) : e;
}
Text position_in_full(U code) { return position_long(code); }          // for the MyCareer creator (career.c)
static Text position(U man) { return position_long(*(unsigned char *)(man + 0x35)); }
static int overall(U man) { return ((int (FAST *)(U, U))0x246d90)(man, 0); }
static void list(U *menu) {
  U t = (U)((U (FAST *)(U *))0x6e2d0)(menu) + 0x65c, n = V(t + 0xa4), at = V(t + 0xbc), first = at > 8 ? at - 8 : 0;
  U (FAST *place)(U) = (U (FAST *)(U))0xbff00;
  U man = place(at);
  float left = 72, right = create_player.x0 - 16, end = right - 24, x = (create_player.x0 + create_player.x1) / 2, y = 176;
  W s[64], white[24];
  Body b = choices(menu, EDITING ? u"EDIT PLAYER" : u"CREATE PLAYER", u"YOUR PLAYERS", 0);
  if (man) put(put_number(white, overall(man)), u" OVR");
  hero_card(0, 0, 0, man ? white : 0);
  shield(x, 356, 330);                                    // a made man has no club yet: the league stands for him
  if (man) {
    name_of(s, man);
    text(x, 600, s, 46, 560, NOW, MIDDLE);
    W *e = put(s, position(man));
    *e++ = ' '; *e++ = '#';
    put_number(e, V(man + 0x20) >> 3 & 127);
    text(x, 662, s, 28, 560, NORMAL, MIDDLE);
  } else {
    text(x, 600, u"NEW PLAYER", 46, 540, NOW, MIDDLE);
    text(x, 662, u"NAME, BODY, EQUIPMENT, RATINGS", 24, 540, NORMAL, MIDDLE);
  }
  text(100, 138, u"PLAYER", 20, 0, OVER, LEFT);
  text(end - 100, 138, u"POSITION", 20, 0, OVER, RIGHT);
  text(end, 138, u"OVR", 20, 0, OVER, RIGHT);
  heads_line(left, right, 164);
  for (U i = first; i < n && i < first + 10; i++, y += 66) {
    U other = place(i), on = i == at;
    Row look = row(left, right, y, y + 66, other ? ROW_COMING : ROW_DONE, on);
    if (on) tick(left + 13, y + 9, y + 57);
    number(136, y + 33, i + 1, 24, look.soft, RIGHT);
    if (!other) { text(164, y + 33, u"NEW PLAYER", 28, 0, look.text, LEFT); continue; }
    name_of(s, other);
    text(164, y + 33, s, 28, 420, look.text, LEFT);
    text(end - 100, y + 33, position(other), 20, 240, on ? look.soft : NORMAL, RIGHT);
    number(end, y + 33, overall(other), 26, look.text, RIGHT);
  }
  more_rows(&b, first, n > first + 10 ? n - first - 10 : 0);
  prompt(B_A, man ? u"EDIT" : u"CREATE");
  if (!man) prompt(B_Y, u"");
  prompt(B_B, u"BACK");
  page_end();
}
// Every page handler, MyCareer's too, calls 0x14D310 first with each event. A look there tells us as early as possible that
// the MyCareer creator has opened; from the next event on its pages are ours (career.c). All registers stay as they were.
extern void create_career_hook(void) __attribute__((weak));     // career.c, only in a build with MyCareer
__asm__(".globl page_event\npage_event:\n pusha\n call create_career_hook\n popa\n mov 0xaa26b4, %eax\n push $0x14d315\n ret\n");
U FAST create_native(U *menu, U event) {
  U listing = TOP(menu) == PLAYER_LIST;
  if (event != 7 && event != 8) return ((U (FAST *)(U *, U))0xf40f0)(menu, event);
  if (event == 8 && !listing) create_room();                          // the player follows by the page's own list, after us
  ((void (FAST *)(U))0x14d310)(event);
  if (event == 8) return 1;                               // all the old handler does here is its line of buttons
  if (listing) list(menu); else draw(menu);
  ((void (FAST *)(U *))0xf2f70)(menu);                    // the game's help box, over the page
  return 1;
}
