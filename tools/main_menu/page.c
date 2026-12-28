// The main menu as one page over the film: a full height side of the look's glass with the game's own rows, the film in
// the rest of the picture. The game's page handler keeps rows, focus, sounds, rules and every way into the other pages;
// only events 7 and 8 (drawing) are ours, 3, 5 and 6 also open, close and feed the film. Part of tools/menu_look.
#include "../menu_look/menu.h"
typedef struct { U descriptor, focus; } Frame;
typedef struct { Frame frames[32]; U depth; float dt; U changed; U *list; } Menu;
typedef struct { U unused, source, hidden, disabled, data[6]; Text text; } Entry;
#define ROWS 0x5154c0                         // the game's own seven entries, 52 bytes each
#define EDGE 640.f
void film_open(void), film_close(void), film_step(void), film_draw(float);
U film_light(void);
void picture_part(U, float, float, float, float, U, float, float, float, float, float);
#define SX(x) ((x) * 640.f / page_w)
#define SY(y) ((y) * 448.f / 960)

static void menu_draw(Menu *m) {
  static const Text about[] = {u"TWO TEAMS, ONE GAME, RIGHT AWAY", u"MyNFL, MyCareer, PRACTICE, TOURNAMENT", u"EVERYTHING YOU HAVE WON",
                               u"ROSTERS, HISTORIC TEAMS, CREATE A TEAM", u"GAME, SOUND AND CONTROLLER", u"COMING SOON", u"CREDITS AND MORE"};
  Page p = {u"NFL", 0, 0, 0, PAGE_BARE, 0, 0, 0};
  page((U *)m, &p);
  fill(0, 0, page_w, 960, 0xff14161a, 0xff0a0b0e);
  film_draw(m->dt);
  glass(-14, -14, EDGE, 974, film_light(), 0);
  U *list = m->list, focus = m->frames[m->depth & 31].focus;
  Entry *e = (Entry *)(list + 4);
  float y = 214;
  Text under = 0;
  for (U i = 0; i < list[2] && i < 9; i++, e++) {
    if (e->hidden) continue;
    U id = (e->source - ROWS) / 52, on = i == focus;
    Row r = row(60, EDGE - 24, y, y + 74, ROW_COMING, on);
    if (on && id < 7) under = about[id];
    text(96, y + 37.5f, e->text, 36, 460, e->disabled ? DONE : r.text, LEFT);
    y += 78;
  }
  U title = ((U (FAST *)(U, U, Text))0x449e0)(0, 0x52545854, u"menutitle");
  // 256x64 points of the 720x480 frame from point (37,24): one texture point on one point of the frame
  if (title) picture_part(title, 32.889f, 32.889f + (page_w > 1500 ? 227.556f : 303.407f), 28.f, 87.733f, ~0u, 0, 1, 0, 1, 20);
  else text(96, 124, u"ESPN  SOFTDRINK 2K28", 26, 480, NOW, LEFT);
  rule(96, EDGE - 36, 806);
  text(96, 838, under, 18, 470, NORMAL, LEFT);
  prompt(B_A, u"SELECT");
  page_end();
}

U FAST main_page(U *menu, U event) {
  if (event == 7) menu_draw((Menu *)menu);
  if (event == 7 || event == 8) return 1;
  if (event == 3) film_open();
  if (event == 5) film_close();
  if (event == 6) film_step();
  return ((U (FAST *)(U *, U))0xf3e90)(menu, event);
}
