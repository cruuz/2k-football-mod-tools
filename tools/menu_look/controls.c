// The two pages of buttons while a game loads. Every button is looked up in the game's own table for the setup this
// player chose (Default, Alternate A, Alternate B), so the page can never say something else than the game does.
#include "menu.h"
#define BINDINGS 0xA99EC0u            // 3 setups x 21 situations x 27 inputs, one event number each
enum { PASSER = 6, CARRIER = 10, DEFENDER = 11, ENGAGED = 16 };
typedef struct { Text words, more; unsigned char event, second; } Move;
static const Text icons[] = {u"|CROSS|", u"|CIRCLE|", u"|SQUARE|", u"|TRIANGLE|", u"|L1|", u"|R1|", u"|L2|", u"|R2|", u"|L3|", u"|R3|"};
static const Move ball[] = {{u"SPEED BURST", u"HOLD TO CHARGE", 0x16}, {u"JUKE", u"LEFT OR RIGHT", 0x21, 0x22}, {u"SPIN", 0, 0x1b, 0},
                            {u"STIFF ARM", u"LEFT OR RIGHT", 0x18, 0x19}, {u"SHOULDER CHARGE", 0, 0x23}, {u"DIVE", 0, 0x1f},
                            {u"HURDLE", u"CLICK", 0x1a}, {u"LATERAL", u"TOGETHER", 0x2d}};
static const Move after[] = {{u"SPEED BURST", u"HOLD TO CHARGE", 0x16}, {u"TACKLE", u"HIT OR WRAP", 0x04}, {u"SWITCH PLAYER", 0, 0x01},
                             {u"DEFEND PASS", 0, 0x5e}, {u"INTERCEPT", 0, 0x55}, {u"BLOCK PASS", 0, 0x5f}, {u"STRAFE", u"HOLD", 0x95}};
static const Move pass[] = {{u"PUMP FAKE", 0, 0x4a}, {u"THROW AWAY", 0, 0x4d}};
static const Move line[] = {{u"SWIM", 0, 0x12}, {u"CLUB", 0, 0x13}, {u"SPIN", 0, 0x14}, {u"RIP", 0, 0x15}};
// MyCareer: he never switches to another man, and a receiver calls for the ball (tools/mycareer_home/target.c).
static const Move call[] = {{u"CALL FOR THE BALL", 0, 0x01}};
extern const U career_state;           // the installed MyCareer's own words, 0 on a disc without it (show_hooks.s)
// 0 = no MyCareer game, 1 = one, 2 = and he is a back, receiver or tight end
static U career(void) {
  U at = career_state;
  if (!at || V(at) != 0x4251434d || V(at + 4) != 0x31303030 || V(0xe576a0) != 2 || V(at + 2580) != 2 || V(at + 24) - 2 > 4) return 0;
  U position = *(const unsigned char *)(at + 96 + 0x35);
  return position == 3 || position - 7 < 3 ? 2 : 1;
}
static int input(U setup, U situation, U event) {
  const U *row = (const U *)BINDINGS + 27 * (setup * 21 + situation);
  for (int i = 0; i < 11; i++) if (event && row[i] == event) return i;
  return -1;
}
// the black button on black glass: a light ring behind it
static void seat(float x, float y, float size) { float r = size * .43f; plate(x - r, y - r, x + r, y + r, r, 0xffa4abb4); }
// draws the button or the pair, returns 0 when this setup has none for it: then the row is left out
static U buttons(U setup, U situation, const Move *m, float x, float y, float size) {
  int a = input(setup, situation, m->event), b = input(setup, situation, m->second);
  if (a < 0) return 0;
  if (a == 10) a = 4, b = 5;           // L and R together are an input of their own
  if (a == 7) seat(x + size / 2, y, size);
  text(x + size / 2, y, icons[a], size, 0, WHITE, MIDDLE);
  if (b == 7) seat(x + size * 1.72f, y, size);
  if (b >= 0) text(x + size * 1.72f, y, icons[b], size, 0, WHITE, MIDDLE);
  return 1;
}
U skip_ready(void);
U club_light(U team);                   // wall.c: the club's own colour, lit up
static void band(void);
void crest(U picture, float x0, float x1, float y0, float y1, U tint);        // game units: x * 640 / 1706, y * 448 / 960
U FAST controls(U *menu, U defense) {
  // the first controller that plays, with its own setup and club (0xE5FE88: 1 = home, 2 = visitors); nobody plays: the home club
  U pad = 0;
  while (pad < 8 && V(0xe5fe88 + 28 * pad) - 1 > 1) pad++;
  U team = V(pad < 8 && V(0xe5fe88 + 28 * pad) == 2 ? 0xe5fe6c : 0xe5fe68), setup = pad < 8 ? V(0xe5fe90 + 28 * pad) % 3 : 0;
  static const Text setups[] = {u"DEFAULT CONTROL", u"ALTERNATE CONTROL A", u"ALTERNATE CONTROL B"};
  Page p = {defense ? u"DEFENSE" : u"OFFENSE", team, 0, 0, PAGE_SIDE | PAGE_OWN_SIDE, u"CONTROLS", 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, y = 154, l = b.panel.x0, r = b.panel.x1;
  const Move *m = defense ? after : ball;
  U n = defense ? 7 : 8, s = defense ? DEFENDER : CARRIER;
  U mine = career();
  float high = (b.list.y1 - 160) / (defense && mine ? n - 1 : n);
  text(96, 130, u"BUTTON", 18, 0, OVER, LEFT);
  text(250, 130, defense ? u"AFTER THE SNAP" : u"WITH THE BALL", 18, 0, OVER, LEFT);
  heads_line(x0, x1, 148);
  for (U i = 0; i < n; i++, y += high) {
    if (mine && m[i].event == 0x01) { y -= high; continue; }
    if (!buttons(setup, s, m + i, 96, y + high / 2, 44)) continue;
    text(250, y + high / 2, m[i].words, 30, 0, NOW, LEFT);
    text(x1 - 24, y + high / 2 + 1, m[i].more, 20, 0, OVER, RIGHT);
  }
  if (r > l) {
    float mid = (l + r) / 2, cut = b.panel.y1 - 158;
    glass(l, 110, r, cut, club_light(team), club_light(team));
    holder(mid, 111, 350, 44, team, setups[setup], 20);
    glass(l, cut + 12, r, b.panel.y1, 0, 0);
    heading(l + 28, r - 28, cut + 44, defense ? u"AGAINST A BLOCKER" : u"BEFORE THE THROW");
    U photo = ((U (FAST *)(U, U, Text))0x449e0)(0, 0x52545854, defense ? (Text)0xe6be70 : (Text)0xe6be4c);
    if (photo) crest(photo, (mid - 310) * 640 / page_w, (mid + 310) * 640 / page_w, ((155 + cut) / 2 - 272) * .466667f, ((155 + cut) / 2 + 272) * .466667f, ~0u);
    m = defense ? line : pass; n = defense ? 4 : 2; s = defense ? ENGAGED : PASSER;
    if (!defense && mine == 2) { m = call; n = 1; s = DEFENDER; }
    float x = l + 28, gap = r - l - 56;                       // the space left over, shared evenly
    for (U i = 0; i < n; i++) gap -= 50 + text_width(m[i].words, 24);
    gap = n > 2 ? gap / (n - 1) : 60;
    for (U i = 0; i < n; i++) {
      buttons(setup, s, m + i, x, cut + 104, 38);
      x += 50 + text(x + 50, cut + 104, m[i].words, 24, 0, NORMAL, LEFT) + gap;
    }
  }
  page_end();
  band();
  return 1;
}
// The foot is one band: ESPN, then LOADING, and SKIP with its button as soon as the game takes it.
static void band(void) {
  whole_picture();
  mark(140, 926, 24);
  slant(206, 213, 906, 946, ESPN_RED);
  if (skip_ready()) { button(B_A, 238, 926, 32); text(282, 926, u"SKIP", 26, 0, NOW, LEFT); }
  else text(236, 926, u"LOADING", 26, 0, NOW, LEFT);
  usual_camera();
}
U FAST defense_page(U *menu) { return controls(menu, 1); }
U FAST offense_page(U *menu) { return controls(menu, 0); }
