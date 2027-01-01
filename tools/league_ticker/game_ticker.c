// The same strip in a league game, as on TV: it slides in along the bottom edge while the scorebar glides up by the height
// it needs, both in one movement of a third of a second; the same way back after one round of the week's games. Then it
// rests for eight plays. It stays during a play, but nothing moves up or down between the snap and the whistle.
// It takes the place of the game's own ticker (0x100EA0), which took the scorebar away, and keeps its rules: which
// games are known by now and how far (0x100580), and when it may come up (0x100370: between plays, never in the red zone).
// Three calls of the running game lead here: 0x64DD4 (every frame), 0x646BA (before the scorebar is drawn), 0x646E2 (after).
#define GAME_ON
#define MENUS 0
#define TODAY V(0xe576b4)                          // the week of the game on the field
#define SCORES_OF TODAY
#define NEXT_FROM (TODAY + 1)
#define MARKS 0xe613f4                             // the file with the small club marks: "MINI", opened with every game
#include "ticker.c"
#define F(a) (*(volatile float *)(a))
#define BAR_CAMERA 0xa95530                        // only the scorebar is drawn with it: its texts, tab and flag go along
#define LIFT 45.f                                  // of 960: the scorebar's foot goes from 937 to 892, the strip starts at 900
typedef struct {
  float lift, base[2];                             // 0 down to 1 up; the camera's own window
  U on, lifted, turn, rest;                        // rest = snaps since the last round
  unsigned char up, over, play, rounds;            // up = where it glides to; over = the round is told
  Run run;
  U mark;                                          // 1 + how the corner mark was set, while the strip has it put away
} Game;
extern Game game_state;
#define G game_state

#define SCORES_A_ROUND 4                           // one or two games a play, so a round takes about five plays
#define REST 8                                     // plays without the strip after a round, and before the first one
static U start(U kind, U most) {                   // goes on where the category stopped last time; from the top after its last
  U i = find(kind, T.next[kind]);
  if (i == NONE) i = find(kind, 0);
  if (i == NONE) return 0;
  Run r = {kind, i, 0, page_w, most};
  G.run = r;
  return 1;
}
static U aside(void) {                             // one short thing after the scores, another one every time
  static const unsigned char turn[] = {STANDINGS, INJURIES, COMING, PLAYOFFS};
  for (U k = 0; k < 4; k++) { U kind = turn[G.turn++ & 3]; if (start(kind, 4)) return 1; }
  return 0;
}

static U calls(U a) { return ((U (*)(void))a)(); }
static U free_picture(void) {                      // nothing on that hangs on the scorebar's place or covers the strip
  U state = V(0xe5ff80);
  return (state == 6 || state == 7) && !V(0xba5d98) && V(0xa95520) && V(0xa95524) && (int)V(0xa83a14) <= 0
    && !(V(0xb641b4) && V(0xb641b0)) && !calls(0xbace0) && !calls(0xabe90) && !((One)0xff340)(1) && !calls(0x8aa10);
}

// The last two minutes of a half belong to the game, and so does overtime.
static U late(void) {
  U quarter = V(0xe602c4), clock = V(0xe6028c);
  return quarter > 4 || (!(quarter & 1) && clock && F(clock + 0x10) <= 120);
}
enum { AT_THE_LINE = 12, SET = 13, PLAY = 14, PLAY2 = 15 };      // of 0xE602B8; 18 = after the whistle, 11 = the call screen

// A game of a franchise's week (0xE5FF80: 7 the season, 6 the playoffs) with others in it. The original counts them only
// from the second quarter on.
static U league(void) { return V(0xe576a0) == 2 && V(0xe5ff80) - 6 < 2 && TODAY < 22 && ((One)0xc4f20)(TODAY) > 1; }

// The ESPN NFL mark at the top right is a piece of the scorebar's model, so the camera takes it along and the picture's edge
// would cut it. The strip has its own ESPN mark: while it is up, the one in the corner is set to what the scorebar's own
// program leaves away (tools/scorebug_sprite/runtime.c, Brand.mode 2), and back to what it was when the scorebar is down.
#define NO_MARK 2
static void corner_mark(U away) {
  U model = V(0xa95528) - 256, *head = (U *)(model + 16512);
  if (V(0xa95528) && V(model + 0x60) == 0x35525053 && V(model + 0x64) == 16512) {      // the scorebar of 2026
    U *part = (U *)(model + head[5]);              // its first corner, tint, material, and for the mark alone its two pictures
    for (U i = 0; i < head[4]; i++, part += 4) {
      if (!part[3]) continue;
      U *mode = (U *)(model + part[3]);
      if (away && (!G.mark || *mode != NO_MARK)) { G.mark = *mode + 1; *mode = NO_MARK; }
      if (!away && G.mark && *mode == NO_MARK) *mode = G.mark - 1;                     // a model just loaded has its own
      break;
    }
  }
  if (!away) G.mark = 0;
}

// The field messages (tools/nfl2k5_caption_look.s) stand right above the scorebar and are drawn with another camera. They
// take the height from their own words; the game's old messages have another program there and stay as they are.
#define MESSAGES 0x14f5d0
static float glide(void) { return G.lift * G.lift * (3 - 2 * G.lift); }
static void with_the_bar(void) {
  corner_mark(G.lift > 0);
  if (V(MESSAGES) == 0x00000de8) *(unsigned char *)0xbd7ff1 = (int)(LIFT / 2 * glide() + .5f);      // of 480
}

void __attribute__((stdcall)) game_update(float dt) {
  if (!V(0xe602c4) || !league()) {                 // before the kickoff
    G.lift = 0; G.on = 0; G.rest = 0; G.rounds = 0; G.up = 0; G.over = 0; T.tick = 0;
    for (U i = 0; i < KINDS; i++) T.next[i] = 0;
    with_the_bar();
    return;
  }
  places();
  U play = V(0xe602b8), live = play == PLAY || play == PLAY2;
  if (live && !G.play) G.rest++;
  G.play = live;
  if (!live) {
    if (G.over && play != AT_THE_LINE && play != SET) { G.over = 0; G.on = 0; G.rest = 0; }
    U up = free_picture() && !late();
    if (up && !G.up) up = play == AT_THE_LINE && calls(0x100370);      // it comes when the teams walk to the line
    if (up && !G.on && !G.lift && G.rest >= REST) { G.on = start(SCORES, SCORES_A_ROUND) || aside(); G.rounds++; }
    G.up = up && G.on;
  }                                                // a glide that has begun before the snap goes to its end
  if (G.lift == 1 && G.on && (int)V(0xa83a14) <= 0) G.run.x -= dt * SPEED;
  G.lift += G.up ? dt * 3 : dt * -3;
  if (G.lift > 1) G.lift = 1;
  if (G.lift < 0) G.lift = 0;
  with_the_bar();
}

static void window(float up, U back) {             // moves what the scorebar's camera sees
  float room[12], *r = (float *)(((U)room + 15) & ~15u);
  volatile float *own_window = (volatile float *)(BAR_CAMERA + 0x230);
  for (int i = 0; i < 8; i++) r[i] = own_window[i];
  if (back) { r[1] = G.base[0]; r[5] = G.base[1]; }
  else { float d = (r[1] - r[5]) * up; G.base[0] = r[1]; G.base[1] = r[5]; r[1] -= d; r[5] -= d; }
  G.lifted = !back;
  ((void (FAST *)(U, float *))0x2bad0)(BAR_CAMERA, r);
}
void game_draw(void) {
  if (G.lift <= 0) return;
  float t = glide(), y = 960 - 60 * t;
  char room[0x2c0], room2[0x2c0];
  U *before = (U *)(((U)room + 15) & ~15u), *flat = (U *)(((U)room2 + 15) & ~15u);
  U *menu = (U *)calls(0x69180);
  ((void (FAST *)(U *))0x2ad80)(before);
  for (int i = 0; i < 0x2b0 / 4; i++) flat[i] = menu[i];
  flat[0x24c / 4] = 0x454e4f4e;                    // the wide build cuts a flat camera at 4:3 without this word
  ((void (FAST *)(U *))0x2ac80)(flat);
  Area a = {206, y + 1, page_w, y + 60};
  run(&a, &G.run);
  U was = in_front(2);
  mark(140, y + 28, 22);
  in_front(was);
  if (G.run.at == NONE || G.run.shown >= G.run.most) {
    T.next[G.run.kind] = G.run.at == NONE ? 0 : G.run.at;
    if (G.run.kind != SCORES) G.over = 1;          // the round is told: down after the next whistle, until then more scores
    if (G.over ? !start(SCORES, 1) : !aside() && !start(SCORES, 1)) G.on = 0;
  }
  ((void (FAST *)(U *))0x2ac80)(before);
  window(LIFT / 960 * t, 0);
}
U game_after(void) {                               // stands in for the call of 0xABE90 right after the scorebar
  if (G.lifted) window(0, 1);
  return calls(0xabe90);
}

// ---- the games of the same minute -------------------------------------------------------------------------------------
// The program goes through a week's games by their numbers and stops at the person's own one: a game behind it in the list
// is played afterwards, even if both kick off at the same minute, and then the strip has nothing to tell about it. So once
// it has stopped there, those that kick off no later than his are played too, with the program's own routine for one game
// (0xC7A20). The list stays as it is and the number goes back to his game; later the program passes over what is played.
// Is his the first of the list, it stays as it was: the page before a game clears the week's best men then. The last number
// of the week waits too (weeks 1 and 12: the Wednesday opener), because the program closes the week with it (0x73921).
#define NUMBER V(0xe576bc)
// The same routine runs when the person jumps into his game from GameCast (0xEBC2F): his game is then under way in the
// program's one simulation, which the playing of another game would overwrite, and the game he is put into would be that
// other one (hotfix 81.1: "loads you into a random game"). Then the week stays as the program leaves it. The menu passed in
// is the list of open pages (+0x100 how many, page k at +8k, at most 32); GameCast's page (0x51C460) is in it then, and
// never when the week's own Play starts a game (0x135B8A).
#define GAMECAST_PAGE 0x51c460
static U gamecast(U menu) {
  const U *list = (const U *)menu;
  for (U k = 1; k <= list[0x40] && k <= 32; k++) if (list[2 * k] == GAMECAST_PAGE) return 1;
  return 0;
}
typedef U (FAST *Game_of)(U, U);
static U kickoff(U w, U g) {                       // date and minute; the league writes 1:00, 8:20 and 9:30 without am and pm
  const unsigned char *d = GAME(w, g);
  return ((d[5] * 12 + d[3]) * 32 + d[4]) << 11 | (d[6] + (d[6] < 9 ? 12 : 0)) * 60 + d[7];
}
__attribute__((used)) void FAST same_minute(U menu) {
  U w = TODAY, his = NUMBER;
  if (V(0xe576a0) != 2 || STAGE != 8 || w >= LAST || !his || his > 16 || played(w, his) || !((Game_of)0xc6d10)(w, his)
      || gamecast(menu)) return;
  U last = ((One)0xc4f20)(w) - 1;
  for (U g = his + 1; g < last; g++) {
    if (GAME(w, g)[0] || kickoff(w, g) > kickoff(w, his)) continue;
    NUMBER = g;
    if (!((Game_of)0xc6d10)(w, g) && !((U (FAST *)(U, U, U))0xc7a20)(w, g, menu)) break;
  }
  NUMBER = his;
}
// Stands in for the call of 0xC8350, which plays up to the person's game and takes the menu it shows its progress in from EDI.
__asm__(".text\n.globl game_week\ngame_week:\n mov $0xc8350, %eax\n call *%eax\n test %eax, %eax\n je 1f\n push %eax\n"
        " mov %edi, %ecx\n call same_minute\n pop %eax\n1: ret\n");
