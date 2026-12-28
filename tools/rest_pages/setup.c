// Controller Setup: every button of the chosen setup, looked up in the game's own table by the same rows as the pages
// of buttons before a game (tools/menu_look/controls.c), so the two can never say different things.
#include "rest.h"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#include "../menu_look/controls.c"
// The words of the installed MyCareer; 0 on a disc without it. career() and the row CALL FOR THE BALL stand in controls.c alone:
// with "return 1;" as the last line of career() the row is gone from both pages.
__asm__(".section .rodata.career_state,\"a\"\n.align 4\n.globl career_state\ncareer_state: .long mc_state\n.text\n");      // as a word: a name the compiler takes for never 0
#define SETUP V(0xaea034)                    // 0 Default, 1 Alternate A, 2 Alternate B; belongs to the player who opened the page
#define SIDE_OF_BALL V(0xaea000)             // 0 offense, 1 defense
static U same(U setup, U situation, const Move *m) {      // the button it has in Default too
  return input(setup, situation, m->event) == input(0, situation, m->event);
}
void controller_setup(U *menu) {
  U setup = SETUP % 3, defense = SIDE_OF_BALL != 0;
  static const Text names[] = {u"DEFAULT", u"ALTERNATE A", u"ALTERNATE B"}, whole[] = {u"DEFAULT CONTROL", u"ALTERNATE CONTROL A", u"ALTERNATE CONTROL B"};
  Page p = {u"CONTROLLER SETUP", 0, ((Text (FAST *)(U))0x70b80)(V(0xaea030)), 0, PAGE_SIDE | PAGE_OWN_SIDE, defense ? u"DEFENSE" : u"OFFENSE", 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, y = 152, l = b.panel.x0, r = b.panel.x1, low = b.list.y1;
  const Move *m = defense ? after : ball;
  U n = defense ? 7 : 8, s = defense ? DEFENDER : CARRIER, mine = career();
  float high = (low - 158) / (defense && mine ? n + 1 : n + 2);
  text(96, 130, u"BUTTON", 18, 0, OVER, LEFT);
  text(250, 130, defense ? u"AFTER THE SNAP" : u"WITH THE BALL", 18, 0, OVER, LEFT);
  U changed = 0;
  for (U i = 0; i < n; i++) changed |= !same(setup, s, m + i) && !(mine && m[i].event == 0x01);
  if (changed) tick(x1 - 24 - text(x1 - 24, 130, u"NOT AS IN DEFAULT", 18, 0, OVER, RIGHT) - 14, 121, 139);
  heads_line(x0, x1, 148);
  for (U i = 0; i < n; i++, y += high) {
    if (mine && m[i].event == 0x01) { y -= high; continue; }       // his game has no other player to switch to
    if (!buttons(setup, s, m + i, 96, y + high / 2, 42)) continue;
    if (!same(setup, s, m + i)) tick(x0 + 6, y + 14, y + high - 14);
    text(250, y + high / 2, m[i].words, 29, 0, NOW, LEFT);
    text(x1 - 24, y + high / 2 + 1, m[i].more, 19, 0, OVER, RIGHT);
  }
  text(117, y + high / 2, u"|ANALOG|", 42, 0, WHITE, MIDDLE);
  text(170, y + high / 2, u"|DPAD|", 30, 0, WHITE, MIDDLE);
  text(250, y + high / 2, u"MOVE PLAYER", 29, 0, NOW, LEFT);
  y += high;
  text(130, y + high / 2, u"|START|", 36, 0, WHITE, MIDDLE);
  text(250, y + high / 2, u"PAUSE", 29, 0, NOW, LEFT);
  if (r > l) {
    float mid = (l + r) / 2, cut = low - 268, cell = (r - l - 48) / 3;
    glass(l, 110, r, cut, 0xffc0141a, 0xffc0141a);
    holder_in(mid, 111, 400, 46, 0xffb00d12, whole[setup], 21);
    U photo = V(0xaea028);
    if (photo) crest(photo, (mid - 285) * 640 / page_w, (mid + 285) * 640 / page_w, 99 * .466667f, 669 * .466667f, ~0u);
    glass(l, cut + 12, r, cut + 100, 0, 0);
    for (U i = 0; i < 3; i++) {
      float a = l + 12 + i * (cell + 12);
      if (i == setup) plate(a, cut + 24, a + cell, cut + 88, 12, 0xfff4f5f7);
      text(a + cell / 2, cut + 56, names[i], 24, cell - 20, i == setup ? INK : NORMAL, MIDDLE);
    }
    glass(l, cut + 112, r, low, 0, 0);
    heading(l + 28, r - 28, cut + 146, defense ? u"AGAINST A BLOCKER" : u"BEFORE THE THROW");
    m = defense ? line : pass; n = defense ? 4 : 2; s = defense ? ENGAGED : PASSER;
    if (!defense && mine == 2) { m = call; n = 1; s = DEFENDER; }
    float x = l + 28, gap = r - l - 56;
    for (U i = 0; i < n; i++) gap -= 50 + text_width(m[i].words, 24);
    gap = n > 2 ? gap / (n - 1) : 60;
    for (U i = 0; i < n; i++) {
      buttons(setup, s, m + i, x, cut + 206, 38);
      x += 50 + text(x + 50, cut + 206, m[i].words, 24, 0, NORMAL, LEFT) + gap;
    }
  }
  prompt(B_A, u"OFFENSE");
  prompt(B_Y, u"DEFENSE");
  prompt(B_TRIGGERS, u"OTHER SETUP");
  prompt(B_B, u"BACK");
  page_end();
}
// The page while a First Person Football game loads (entry 4 of the show's table, 0xF4ED8): MyCareer with First Person Football On.
// What the game does, not what the two old pictures say (they stand the wrong way round and name the white button):
// slow motion: right stick click during the play (0x7AB04) · normal view and back: left stick click before the snap (0x7D9D0), both
// not online (0x70870) · look at your match-up: event 0x97, or 0x7F before the snap (0x121139) · replay: event 0x98 (0x18E290).
void versus_ask(void);
U skip_ready(void) { return V(0xa92880) == 2 && !((U (*)(void))0x63ca0)(); }
static void word_row(float x1, float y, Text icon, Text words, Text when) {
  text(118, y, icon, 44, 0, WHITE, MIDDLE);
  text(180, y, words, 28, 0, NOW, LEFT);
  text(x1 - 24, y + 1, when, 20, 0, OVER, RIGHT);
}
U FAST first_person(U *menu) {
  U pad = 0, new_picture = V(0xf4edc) != 0xf4ca2, online = ((U (*)(void))0x70870)();      // the controller without words: only with the loading show
  while (pad < 8 && V(0xe5fe88 + 28 * pad) - 1 > 1) pad++;
  U team = V(pad < 8 && V(0xe5fe88 + 28 * pad) == 2 ? 0xe5fe6c : 0xe5fe68), setup = pad < 8 ? V(0xe5fe90 + 28 * pad) % 3 : 0;
  loading_logos = 1;
  versus_ask();                                          // the kickoff picture follows: both logos in time
  Page p = {u"FIRST PERSON FOOTBALL", team, 0, 0, new_picture ? PAGE_SIDE | PAGE_OWN_SIDE : 0, u"CONTROLS", 0};
  Body b = page(menu, &p);
  float x0 = b.list.x0, x1 = b.list.x1, l = b.panel.x0, r = b.panel.x1, y = 154, low = b.list.y1, high = (low - 160) / (online ? 4 : 6);
  text(96, 130, u"BUTTON", 18, 0, OVER, LEFT);
  text(x1 - 24, 130, u"WHEN", 18, 0, OVER, RIGHT);
  heads_line(x0, x1, 148);
  y += high / 2;
  word_row(x1, y, u"|RANALOG|", u"LOOK AROUND", u"ANY TIME"); y += high;
  if (!online) { word_row(x1, y, icons[9], u"SLOW MOTION", u"DURING THE PLAY"); y += high; }
  int look = input(setup, DEFENDER, 0x97);
  if (look >= 0) { word_row(x1, y, icons[look], u"SEE YOUR MATCHUP", u"HOLD, ON DEFENSE"); y += high; }
  if (!online) { word_row(x1, y, icons[8], u"NORMAL VIEW", u"BEFORE THE SNAP"); y += high; }
  word_row(x1, y, icons[9], u"REPLAY", u"AFTER THE PLAY"); y += high;
  arrow(108, y, -1, 0, NOW); arrow(128, y, 1, 0, NOW);
  text(180, y, u"ARROW AT THE SIDE", 28, 0, NOW, LEFT);
  text(x1 - 24, y + 1, u"OPPONENT CLOSE", 20, 0, OVER, RIGHT);
  if (r > l) {
    glass(l, 110, r, b.panel.y1, wall_colour(team), wall_colour(team));
    U photo = ((U (FAST *)(U, U, Text))0x449e0)(0, 0x52545854, (Text)0xe6be4c);
    float mid = (l + r) / 2, h = (110 + b.panel.y1) / 2;
    if (photo) crest(photo, (mid - 320) * 640 / page_w, (mid + 320) * 640 / page_w, (h - 281) * .466667f, (h + 281) * .466667f, ~0u);
  }
  page_end();
  band();
  loading_logos = 0;
  return 1;
}
__asm__(".text\n.globl first_person_show\n"
        "first_person_show: lea 0x10(%esp), %ecx\n mov $0x2ad80, %eax\n call *%eax\n xor %ecx, %ecx\n call first_person\n push $0xf4eba\n ret\n");
